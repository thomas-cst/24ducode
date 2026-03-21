"""
Bot vendeur intelligent.
Divise la quantité en N lots et vend sur une durée donnée,
en undercut de 1 OR vs le moins cher du marché (hors notre offre).
"""

import time
import sys
import threading
from api.client import GameClient

SELL_INTERVAL = 301  # 5 minutes + 1 seconde de sécurité
NUM_LOTS = 4


class SmartSeller:
    def __init__(self, client: GameClient, team_name: str = "CPT"):
        self.client = client
        self.team_name = team_name
        self._active = False
        self._thread = None

    def get_cheapest_price(self, resource_type: str) -> int | None:
        """Trouve le prix le plus bas sur le marché pour une ressource,
        en ignorant notre propre offre et les offres avec prix ou quantité <= 0."""
        offers = self.client.get_offers()
        prices = []
        only_us = True
        for o in offers:
            if o.get("resourceType") != resource_type:
                continue
            owner = o.get("owner", {}).get("name", "")
            if owner == self.team_name:
                continue  # Ignorer notre propre offre
            only_us = False
            p = o.get("pricePerResource", 0)
            q = o.get("quantityIn", 0)
            if p > 0 and q > 0:
                prices.append(p)
        if only_us and any(o.get("resourceType") == resource_type for o in offers):
            return -1  # Signal: seule notre offre existe
        return min(prices) if prices else None

    def sell(self, resource_type: str, total_qty: int, num_lots: int = NUM_LOTS, initial_price: int = None):
        """
        Lance la vente en arrière-plan.
        Toujours 4 lots espacés de 5min01 chacun.
        initial_price: prix fixé par l'utilisateur (quand le marché est vide/seul).
        """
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
        print(f"🤖 Bot vendeur lancé : {total_qty} FERONIUM en {num_lots} lots (1 lot toutes les 5min01)")
        print(f"   Durée totale estimée : {total_time // 60}min{total_time % 60:02d}s")

    def _sell_loop(self, resource_type: str, total_qty: int, num_lots: int, initial_price: int = None):
        remaining = total_qty
        last_price = initial_price  # Prix donné par l'utilisateur avant le lancement

        for i in range(num_lots):
            if not self._active:
                print("🛑 Vente annulée.")
                return

            lot_qty = remaining // (num_lots - i)  # répartition équitable du restant
            remaining -= lot_qty

            if lot_qty <= 0:
                continue

            # Analyser le marché
            cheapest = self.get_cheapest_price(resource_type)

            if cheapest is not None and cheapest > 0:
                price = max(1, int(cheapest) - 1)  # undercut de 1, minimum 1
                print(f"  📊 Lot {i+1}/{num_lots} : moins cher = {int(cheapest)} → on vend à {price}")
            elif last_price is not None:
                price = last_price
                reason = "seule notre offre" if cheapest == -1 else "marché vide"
                print(f"  📊 Lot {i+1}/{num_lots} : {reason}, prix = {price}")
            else:
                price = 5
                print(f"  📊 Lot {i+1}/{num_lots} : pas de référence, prix par défaut = {price}")

            last_price = price

            # Supprimer notre offre existante si besoin (on ne peut avoir qu'une seule offre)
            self._delete_our_offer()

            # Créer l'offre
            try:
                result = self.client.create_offer(resource_type, lot_qty, price)
                print(f"\n  ✅ Lot {i+1}/{num_lots} : {lot_qty} {resource_type} à {price} OR/unité en vente")
                self.show_market(resource_type)
            except Exception as e:
                print(f"  ❌ Lot {i+1}/{num_lots} erreur : {e}")

            # Attendre 5min01 avant le prochain lot (sauf le dernier)
            # Si notre offre est achetée, on lance le lot suivant immédiatement
            if i < num_lots - 1:
                sold_early = self._wait_with_progress(i + 1, num_lots)
                if sold_early:
                    print(f"\n  🎉 Notre offre a été achetée ! Lancement du lot suivant...")

        self._active = False
        print("\n🏁 Vente terminée — tous les lots ont été publiés.")
        self.show_market(resource_type)

    def _our_offer_exists(self):
        """Vérifie si notre offre est encore sur le marché."""
        try:
            offers = self.client.get_offers()
            return any(o.get("owner", {}).get("name") == self.team_name for o in offers)
        except Exception:
            return True  # En cas d'erreur, on suppose qu'elle existe encore

    def _wait_with_progress(self, current_lot, total_lots):
        """Barre de progression pendant l'attente de 5min01 entre les lots.
        Vérifie toutes les 10s si notre offre a été achetée.
        Retourne True si l'offre a été achetée (sold early), False si annulé, None si timeout normal."""
        bar_len = 25
        for sec in range(SELL_INTERVAL):
            if not self._active:
                sys.stdout.write("\r" + " " * 80 + "\r")
                sys.stdout.flush()
                print("🛑 Vente annulée.")
                return False
            # Vérifier toutes les 10s si notre offre est encore là
            if sec > 0 and sec % 10 == 0:
                if not self._our_offer_exists():
                    sys.stdout.write("\r" + " " * 80 + "\r")
                    sys.stdout.flush()
                    return True  # Offre achetée, on relance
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
        return None  # Timeout normal

    def _delete_our_offer(self):
        """Supprime notre offre en cours si elle existe."""
        try:
            offers = self.client.get_offers()
            for o in offers:
                if o.get("owner", {}).get("name") == self.team_name:
                    self.client.delete_offer(o["id"])
                    print(f"  🗑️  Ancienne offre supprimée ({o['id'][:8]}...)")
                    return
        except Exception:
            pass  # Pas d'offre à supprimer

    def cancel(self):
        """Annule la vente en cours."""
        if self._active:
            self._active = False
            print("🛑 Annulation de la vente en cours...")
        else:
            print("Aucune vente en cours.")

    def status(self):
        """Affiche l'état du bot."""
        if self._active:
            print("🤖 Bot vendeur ACTIF")
        else:
            print("🤖 Bot vendeur inactif")

    def show_market(self, resource_filter: str = None):
        """Affiche les offres du marché."""
        offers = self.client.get_offers()
        print("\n=== 🏪 MARCHÉ CENTRAL ===")
        if not offers:
            print("  Le marché est vide.")
            return

        for o in offers:
            rtype = o.get("resourceType", "?")
            if resource_filter and rtype != resource_filter:
                continue
            owner = o.get("owner", {}).get("name", "?")
            qty = int(o.get("quantityIn", 0))
            price = int(o.get("pricePerResource", 0))
            total = qty * price
            marker = " ← NOUS" if owner == self.team_name else ""
            print(f"  [{o['id'][:8]}] {owner}: {qty} {rtype} à {price} OR/u (total {total} OR){marker}")
        print()
