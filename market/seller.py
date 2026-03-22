"""
Bot vendeur intelligent — marché géré via le cache broker (pas d'appels get_offers()).
"""

import sys
import time
import threading
from api.client import GameClient
from config import TEAM_NAME

SELL_INTERVAL = 301
NUM_LOTS = 4


class SmartSeller:
    def __init__(self, client: GameClient, team_name: str = TEAM_NAME, broker=None):
        self.client     = client
        self.team_name  = team_name
        self.broker     = broker   # instance de BrokerListener (optionnel, fallback API sinon)
        self._active    = False
        self._thread    = None

    # ── Lecture du marché ──────────────────────────────────────────────────────

    def _get_offers(self) -> list[dict]:
        """Retourne les offres depuis le cache broker si dispo, sinon fallback API."""
        if self.broker and self.broker._running:
            return self.broker.get_cached_offers()
        # fallback REST uniquement si broker inactif
        try:
            return self.client.get_offers()
        except Exception:
            return []

    def get_cheapest_price(self, resource_type: str) -> int | None:
        """
        Retourne le prix le plus bas des offres concurrentes pour resource_type.
        -1  → seule notre offre est présente
        None → marché vide
        """
        offers = self._get_offers()
        prices   = []
        only_us  = True

        for o in offers:
            if o.get("resourceType") != resource_type:
                continue
            owner = (o.get("owner") or {}).get("name", "")
            if owner == self.team_name:
                continue
            only_us = False
            p = o.get("pricePerResource", 0)
            q = o.get("quantityIn", 0)
            if p > 0 and q > 0:
                prices.append(p)

        # Il y a au moins une offre de notre équipe mais aucune des autres
        if only_us and any(o.get("resourceType") == resource_type for o in offers):
            return -1

        return min(prices) if prices else None

    def _our_offer_exists(self, resource_type: str = None) -> bool:
        """Vérifie si notre offre est toujours présente dans le cache broker."""
        offers = self._get_offers()
        for o in offers:
            if (o.get("owner") or {}).get("name") != self.team_name:
                continue
            if resource_type and o.get("resourceType") != resource_type:
                continue
            return True
        return False

    # ── Vente ─────────────────────────────────────────────────────────────────

    def sell(self, resource_type: str, total_qty: int, num_lots: int = NUM_LOTS, initial_price: int = None):
        if self._active:
            print("⚠️  Une vente est déjà en cours !")
            return
        self._active = True
        self._thread = threading.Thread(
            target=self._sell_loop,
            args=(resource_type, total_qty, num_lots, initial_price),
            daemon=True,
        )
        self._thread.start()
        total_time = SELL_INTERVAL * (num_lots - 1)
        print(f"🤖 Bot vendeur lancé : {total_qty} {resource_type} en {num_lots} lots (1 lot toutes les 5min01)")
        print(f"   Durée totale estimée : {total_time // 60}min{total_time % 60:02d}s")
        if self.broker and self.broker._running:
            print("   📡 Lecture marché via broker (temps réel)")
        else:
            print("   ⚠️  Broker inactif — fallback REST pour la lecture du marché")

    def _sell_loop(self, resource_type: str, total_qty: int, num_lots: int, initial_price: int = None):
        # Buff : délai de 30s avant la première offre
        print("⏳ Buff vendeur : attente de 30s avant la première offre...")
        for sec in range(30, 0, -1):
            if not self._active:
                print("🛑 Vente annulée pendant le buff.")
                return
            sys.stdout.write(f"\r  Début de la vente dans {sec}s ")
            sys.stdout.flush()
            time.sleep(1)
        sys.stdout.write("\r" + " " * 80 + "\r")
        sys.stdout.flush()

        remaining  = total_qty
        last_price = initial_price

        for i in range(num_lots):
            if not self._active:
                print("🛑 Vente annulée.")
                return

            lot_qty    = remaining // (num_lots - i)
            remaining -= lot_qty
            if lot_qty <= 0:
                continue

            cheapest = self.get_cheapest_price(resource_type)
            if cheapest is not None and cheapest > 0:
                price  = max(1, int(cheapest) - 1)
                print(f"  📊 Lot {i+1}/{num_lots} : moins cher = {int(cheapest)} → on vend à {price}")
            elif last_price is not None:
                price  = last_price
                reason = "seule notre offre" if cheapest == -1 else "marché vide"
                print(f"  📊 Lot {i+1}/{num_lots} : {reason}, prix = {price}")
            else:
                price = initial_price if initial_price is not None else 5
                print(f"  📊 Lot {i+1}/{num_lots} : marché vide, prix = {price}")

            last_price = price
            self._delete_our_offer()

            try:
                self.client.create_offer(resource_type, lot_qty, price)
                print(f"\n  ✅ Lot {i+1}/{num_lots} : {lot_qty} {resource_type} à {price} OR/unité en vente")
                self.show_market(resource_type)
            except Exception as e:
                print(f"  ❌ Lot {i+1}/{num_lots} erreur : {e}")

            if i < num_lots - 1:
                sold_early = self._wait_with_progress(i + 1, num_lots, resource_type)
                if sold_early:
                    print(f"\n  🎉 Notre offre a été achetée ! Lancement du lot suivant...")

        self._active = False
        print("\n🏁 Vente terminée — tous les lots ont été publiés.")
        self.show_market(resource_type)

    def _wait_with_progress(self, current_lot, total_lots, resource_type: str):
        bar_len = 25
        for sec in range(SELL_INTERVAL):
            if not self._active:
                sys.stdout.write("\r" + " " * 80 + "\r")
                sys.stdout.flush()
                print("🛑 Vente annulée.")
                return False
            # Vérification toutes les 10s si notre offre a été achetée
            if sec > 0 and sec % 10 == 0:
                if not self._our_offer_exists(resource_type):
                    sys.stdout.write("\r" + " " * 80 + "\r")
                    sys.stdout.flush()
                    return True
            ratio  = (sec + 1) / SELL_INTERVAL
            filled = int(bar_len * ratio)
            bar    = "█" * filled + "░" * (bar_len - filled)
            remaining_s = SELL_INTERVAL - sec - 1
            mins, secs  = divmod(remaining_s, 60)
            sys.stdout.write(f"\r  🤖 Lot {current_lot}/{total_lots} vendu — prochain dans [{bar}] {mins}:{secs:02d} ")
            sys.stdout.flush()
            time.sleep(1)
        sys.stdout.write("\r" + " " * 80 + "\r")
        sys.stdout.flush()
        return None

    def _delete_our_offer(self):
        """Supprime notre offre existante en lisant le cache broker."""
        offers = self._get_offers()
        for o in offers:
            if (o.get("owner") or {}).get("name") == self.team_name:
                try:
                    self.client.delete_offer(o["id"])
                    print(f"  🗑️  Ancienne offre supprimée ({o['id'][:8]}...)")
                except Exception:
                    pass
                return

    def cancel(self):
        if self._active:
            self._active = False
            print("🛑 Annulation de la vente en cours...")
        else:
            print("Aucune vente en cours.")

    def status(self):
        state = "ACTIF" if self._active else "inactif"
        print(f"🤖 Bot vendeur {state}")

    def show_market(self, resource_filter: str = None):
        offers = self._get_offers()
        source = "broker" if (self.broker and self.broker._running) else "REST"
        print(f"\n=== 🏪 MARCHÉ CENTRAL ({source}) ===")
        if not offers:
            print("  Le marché est vide.")
            return
        shown = 0
        for o in offers:
            rtype = o.get("resourceType", "?")
            if resource_filter and rtype != resource_filter:
                continue
            owner  = (o.get("owner") or {}).get("name", "?")
            qty    = int(o.get("quantityIn", 0))
            price  = int(o.get("pricePerResource", 0))
            total  = qty * price
            marker = " ← NOUS" if owner == self.team_name else ""
            print(f"  [{o['id'][:8]}] {owner}: {qty} {rtype} à {price} OR/u (total {total} OR){marker}")
            shown += 1
        if shown == 0:
            print(f"  Aucune offre pour {resource_filter}.")
        print() 