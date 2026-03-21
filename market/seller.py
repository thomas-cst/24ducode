"""
Bot vendeur intelligent.
Divise la quantité en N lots et vend sur une durée donnée,
en undercut de 1 OR vs le moins cher du marché (hors notre offre).
"""

import time
import threading
from api.client import GameClient


class SmartSeller:
    def __init__(self, client: GameClient, team_name: str = "CPT"):
        self.client = client
        self.team_name = team_name
        self._active = False
        self._thread = None

    def get_cheapest_price(self, resource_type: str) -> int | None:
        """Trouve le prix le plus bas sur le marché pour une ressource, en ignorant notre propre offre."""
        offers = self.client.get_offers()
        prices = []
        for o in offers:
            if o.get("resourceType") != resource_type:
                continue
            owner = o.get("owner", {}).get("name", "")
            if owner == self.team_name:
                continue  # Ignorer notre propre offre
            prices.append(o["pricePerResource"])
        return min(prices) if prices else None

    def sell(self, resource_type: str, total_qty: int, num_lots: int = 4, duration_sec: int = 300):
        """
        Lance la vente en arrière-plan.
        - resource_type : FERONIUM, BOISIUM, CHARBONIUM
        - total_qty : quantité totale à vendre
        - num_lots : nombre de lots (défaut 4)
        - duration_sec : durée totale en secondes (défaut 300 = 5 min)
        """
        if self._active:
            print("⚠️  Une vente est déjà en cours !")
            return

        self._active = True
        self._thread = threading.Thread(
            target=self._sell_loop,
            args=(resource_type, total_qty, num_lots, duration_sec),
            daemon=True,
        )
        self._thread.start()
        print(f"🤖 Bot vendeur lancé : {total_qty} {resource_type} en {num_lots} lots sur {duration_sec}s")

    def _sell_loop(self, resource_type: str, total_qty: int, num_lots: int, duration_sec: int):
        interval = duration_sec / num_lots
        remaining = total_qty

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

            if cheapest is None:
                price = 5  # prix par défaut si marché vide
                print(f"  📊 Lot {i+1}/{num_lots} : marché vide, prix fixé à {price}")
            else:
                price = max(1, cheapest - 1)  # undercut de 1, minimum 1
                print(f"  📊 Lot {i+1}/{num_lots} : moins cher = {cheapest} → on vend à {price}")

            # Supprimer notre offre existante si besoin (on ne peut avoir qu'une seule offre)
            self._delete_our_offer()

            # Créer l'offre
            try:
                result = self.client.create_offer(resource_type, lot_qty, price)
                print(f"\n  ✅ Lot {i+1}/{num_lots} : {lot_qty} {resource_type} à {price} OR/unité en vente")
                self.show_market(resource_type)
            except Exception as e:
                print(f"  ❌ Lot {i+1}/{num_lots} erreur : {e}")

            # Attendre avant le prochain lot (sauf le dernier)
            if i < num_lots - 1:
                print(f"  ⏳ Prochain lot dans {interval:.0f}s...")
                # Attente interruptible
                for _ in range(int(interval)):
                    if not self._active:
                        print("🛑 Vente annulée.")
                        return
                    time.sleep(1)

        self._active = False
        print("\n🏁 Vente terminée — tous les lots ont été publiés.")
        self.show_market(resource_type)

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
            qty = o.get("quantityIn", 0)
            price = o.get("pricePerResource", 0)
            total = qty * price
            marker = " ← NOUS" if owner == self.team_name else ""
            print(f"  [{o['id'][:8]}] {owner}: {qty} {rtype} à {price} OR/u (total {total} OR){marker}")
        print()
