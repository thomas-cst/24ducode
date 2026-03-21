"""
Bot vendeur intelligent.
"""

import sys
import time
import threading
from api.client import GameClient
from config import TEAM_NAME

SELL_INTERVAL = 301
NUM_LOTS = 4


class SmartSeller:
    def __init__(self, client: GameClient, team_name: str = TEAM_NAME):
        self.client = client
        self.team_name = team_name
        self._active = False
        self._thread = None

    def get_cheapest_price(self, resource_type: str) -> int | None:
        try:
            offers = self.client.get_offers()
        except Exception:
            return None
        prices = []
        only_us = True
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
        if only_us and any(o.get("resourceType") == resource_type for o in offers):
            return -1
        return min(prices) if prices else None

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

    def _sell_loop(self, resource_type: str, total_qty: int, num_lots: int, initial_price: int = None):
        remaining = total_qty
        last_price = initial_price

        for i in range(num_lots):
            if not self._active:
                print("🛑 Vente annulée.")
                return

            lot_qty = remaining // (num_lots - i)
            remaining -= lot_qty
            if lot_qty <= 0:
                continue

            cheapest = self.get_cheapest_price(resource_type)
            if cheapest is not None and cheapest > 0:
                price = max(1, int(cheapest) - 1)
                print(f"  📊 Lot {i+1}/{num_lots} : moins cher = {int(cheapest)} → on vend à {price}")
            elif last_price is not None:
                price = last_price
                reason = "seule notre offre" if cheapest == -1 else "marché vide"
                print(f"  📊 Lot {i+1}/{num_lots} : {reason}, prix = {price}")
            else:
                price = 5
                print(f"  📊 Lot {i+1}/{num_lots} : pas de référence, prix par défaut = {price}")

            last_price = price
            self._delete_our_offer()

            try:
                self.client.create_offer(resource_type, lot_qty, price)
                print(f"\n  ✅ Lot {i+1}/{num_lots} : {lot_qty} {resource_type} à {price} OR/unité en vente")
                self.show_market(resource_type)
            except Exception as e:
                print(f"  ❌ Lot {i+1}/{num_lots} erreur : {e}")

            if i < num_lots - 1:
                sold_early = self._wait_with_progress(i + 1, num_lots)
                if sold_early:
                    print(f"\n  🎉 Notre offre a été achetée ! Lancement du lot suivant...")

        self._active = False
        print("\n🏁 Vente terminée — tous les lots ont été publiés.")
        self.show_market(resource_type)

    def _our_offer_exists(self):
        try:
            offers = self.client.get_offers()
            return any((o.get("owner") or {}).get("name") == self.team_name for o in offers)
        except Exception:
            return True

    def _wait_with_progress(self, current_lot, total_lots):
        bar_len = 25
        for sec in range(SELL_INTERVAL):
            if not self._active:
                sys.stdout.write("\r" + " " * 80 + "\r")
                sys.stdout.flush()
                print("🛑 Vente annulée.")
                return False
            if sec > 0 and sec % 10 == 0:
                if not self._our_offer_exists():
                    sys.stdout.write("\r" + " " * 80 + "\r")
                    sys.stdout.flush()
                    return True
            ratio = (sec + 1) / SELL_INTERVAL
            filled = int(bar_len * ratio)
            bar = "█" * filled + "░" * (bar_len - filled)
            remaining = SELL_INTERVAL - sec - 1
            mins, secs = divmod(remaining, 60)
            sys.stdout.write(f"\r  🤖 Lot {current_lot}/{total_lots} vendu — prochain dans [{bar}] {mins}:{secs:02d} ")
            sys.stdout.flush()
            time.sleep(1)
        sys.stdout.write("\r" + " " * 80 + "\r")
        sys.stdout.flush()
        return None

    def _delete_our_offer(self):
        try:
            offers = self.client.get_offers()
            for o in offers:
                if (o.get("owner") or {}).get("name") == self.team_name:
                    self.client.delete_offer(o["id"])
                    print(f"  🗑️  Ancienne offre supprimée ({o['id'][:8]}...)")
                    return
        except Exception:
            pass

    def cancel(self):
        if self._active:
            self._active = False
            print("🛑 Annulation de la vente en cours...")
        else:
            print("Aucune vente en cours.")

    def status(self):
        if self._active:
            print("🤖 Bot vendeur ACTIF")
        else:
            print("🤖 Bot vendeur inactif")

    def show_market(self, resource_filter: str = None):
        try:
            offers = self.client.get_offers()
        except Exception as e:
            print(f"  ❌ Marché inaccessible : {e}")
            return
        print("\n=== 🏪 MARCHÉ CENTRAL ===")
        if not offers:
            print("  Le marché est vide.")
            return
        for o in offers:
            rtype = o.get("resourceType", "?")
            if resource_filter and rtype != resource_filter:
                continue
            owner = (o.get("owner") or {}).get("name", "?")
            qty   = int(o.get("quantityIn", 0))
            price = int(o.get("pricePerResource", 0))
            total = qty * price
            marker = " ← NOUS" if owner == self.team_name else ""
            print(f"  [{o['id'][:8]}] {owner}: {qty} {rtype} à {price} OR/u (total {total} OR){marker}")
        print()