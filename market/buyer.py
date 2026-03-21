"""
Bot acheteur intelligent via broker AMQP.
Écoute les nouvelles offres en temps réel et achète automatiquement
toute offre d'une ressource donnée en dessous d'un prix max.
"""

import json
import threading
import pika
from api.client import GameClient

BROKER_HOST = "b-a50959bb-3c4d-4fe7-8df1-8031e8808618.mq.eu-west-3.on.aws"
BROKER_PORT = 5672
BROKER_USER = "CPT"
BROKER_PASS = "2a6219a4-9897-4fcb-9849-0fb765262358"
BROKER_QUEUE = "user.2a6219a4-9897-4fcb-9849-0fb765262358"


class SmartBuyer:
    def __init__(self, client: GameClient, team_name: str = "CPT"):
        self.client = client
        self.team_name = team_name
        self._active = False
        self._thread = None
        self._connection = None
        # Paramètres d'achat (configurés via buy())
        self._resource_type = None
        self._max_price = 0
        self._remaining_qty = 0
        self._total_qty = 0
        self._total_spent = 0

    def buy(self, resource_type: str, total_qty: int, max_price: int):
        """Lance le bot acheteur."""
        if self._active:
            print("⚠️  Un achat est déjà en cours !")
            return

        self._resource_type = resource_type.upper()
        self._max_price = max_price
        self._remaining_qty = total_qty
        self._total_qty = total_qty
        self._total_spent = 0
        self._active = True

        # D'abord scanner les offres existantes
        print(f"\n🛒 Bot acheteur lancé : {total_qty} {self._resource_type} à max {max_price} OR/u")
        bought_existing = self._scan_existing_offers()

        if self._remaining_qty <= 0:
            print(f"\n🎉 Objectif atteint ! {self._total_qty} {self._resource_type} achetés pour {self._total_spent} OR")
            self._active = False
            return

        if bought_existing:
            print(f"   Reste à acheter : {self._remaining_qty} {self._resource_type}")

        # Lancer l'écoute AMQP pour les nouvelles offres
        self._thread = threading.Thread(target=self._listen_broker, daemon=True)
        self._thread.start()
        print(f"📡 Écoute AMQP active — achat auto dès qu'une offre ≤ {max_price} OR/u apparaît")

    def _scan_existing_offers(self) -> bool:
        """Scanne et achète les offres existantes sous le prix max. Retourne True si au moins un achat."""
        bought_any = False
        try:
            offers = self.client.get_offers()
            # Trier par prix croissant pour acheter les moins chères d'abord
            matching = [
                o for o in offers
                if o.get("resourceType") == self._resource_type
                and o.get("owner", {}).get("name") != self.team_name
                and int(o.get("pricePerResource", 0)) <= self._max_price
                and int(o.get("pricePerResource", 0)) > 0
                and int(o.get("quantityIn", 0)) > 0
            ]
            matching.sort(key=lambda o: o.get("pricePerResource", 0))

            for offer in matching:
                if self._remaining_qty <= 0:
                    break
                bought_any |= self._try_buy_offer(offer)
        except Exception as e:
            print(f"  ❌ Erreur scan marché : {e}")
        return bought_any

    def _try_buy_offer(self, offer: dict) -> bool:
        """Tente d'acheter une offre. Retourne True si achat réussi."""
        if self._remaining_qty <= 0 or not self._active:
            return False

        offer_id = offer.get("id", "")
        price = int(offer.get("pricePerResource", 0))
        available = int(offer.get("quantityIn", 0))
        owner = offer.get("owner", {}).get("name", "?")

        if price <= 0 or price > self._max_price or available <= 0:
            return False
        if owner == self.team_name:
            return False

        qty_to_buy = min(available, self._remaining_qty)
        cost = qty_to_buy * price

        try:
            self.client.buy_offer(offer_id, qty_to_buy)
            self._remaining_qty -= qty_to_buy
            self._total_spent += cost
            print(f"  ✅ Acheté {qty_to_buy} {self._resource_type} à {price} OR/u de {owner} (coût: {cost} OR)")
            print(f"     Progression : {self._total_qty - self._remaining_qty}/{self._total_qty} — dépensé : {self._total_spent} OR")

            if self._remaining_qty <= 0:
                print(f"\n🎉 Objectif atteint ! {self._total_qty} {self._resource_type} achetés pour {self._total_spent} OR")
                self.cancel()
            return True
        except Exception as e:
            print(f"  ❌ Échec achat [{offer_id[:8]}] : {e}")
            return False

    def _listen_broker(self):
        """Écoute le broker AMQP pour les nouvelles offres."""
        try:
            credentials = pika.PlainCredentials(BROKER_USER, BROKER_PASS)
            params = pika.ConnectionParameters(
                host=BROKER_HOST,
                port=BROKER_PORT,
                credentials=credentials,
                heartbeat=30,
                blocked_connection_timeout=10,
            )

            self._connection = pika.BlockingConnection(params)
            channel = self._connection.channel()

            # Utiliser la queue nommée attribuée par le serveur
            queue_name = BROKER_QUEUE

            def on_message(ch, method, properties, body):
                if not self._active or self._remaining_qty <= 0:
                    ch.stop_consuming()
                    return
                try:
                    data = json.loads(body)
                except Exception:
                    return
                self._handle_broker_event(method.routing_key, data)

            channel.basic_consume(queue=queue_name, on_message_callback=on_message, auto_ack=True)
            channel.start_consuming()

        except Exception as e:
            print(f"  ⚠️  Broker AMQP indisponible ({e}), fallback sur polling...")
            self._poll_fallback()

    def _handle_broker_event(self, routing_key, data):
        """Traite un événement du broker — vérifie si c'est une offre intéressante."""
        # Tenter d'extraire une offre depuis le message
        # Le format exact dépend du serveur, on essaie plusieurs structures
        offer = None
        if isinstance(data, dict):
            if "resourceType" in data:
                offer = data
            elif "offer" in data:
                offer = data["offer"]
            elif "data" in data and isinstance(data["data"], dict):
                offer = data["data"]

        if offer and offer.get("resourceType") == self._resource_type:
            price = offer.get("pricePerResource", 0)
            if price and int(price) <= self._max_price:
                print(f"\n  📨 Nouvelle offre détectée via broker !")
                # Re-scanner le marché pour avoir les données fraîches
                self._scan_existing_offers()
        else:
            # Événement quelconque — re-scanner quand même au cas où
            self._scan_existing_offers()

    def _poll_fallback(self):
        """Fallback : polling du marché toutes les 10s si le broker ne marche pas."""
        import time
        print(f"  🔄 Polling toutes les 1s...")
        while self._active and self._remaining_qty > 0:
            time.sleep(1)
            if not self._active:
                break
            self._scan_existing_offers()

    def cancel(self):
        """Arrête le bot acheteur."""
        if self._active:
            self._active = False
            if self._connection and self._connection.is_open:
                try:
                    self._connection.close()
                except Exception:
                    pass
            bought = self._total_qty - self._remaining_qty
            print(f"🛑 Bot acheteur arrêté — {bought}/{self._total_qty} {self._resource_type} achetés, {self._total_spent} OR dépensés")
        else:
            print("Aucun achat en cours.")

    def status(self):
        """Affiche l'état du bot acheteur."""
        if self._active:
            bought = self._total_qty - self._remaining_qty
            print(f"🛒 Bot acheteur ACTIF : {bought}/{self._total_qty} {self._resource_type} (max {self._max_price} OR/u, dépensé {self._total_spent} OR)")
        else:
            print("🛒 Bot acheteur inactif")
