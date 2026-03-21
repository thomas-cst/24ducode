"""
Bot acheteur intelligent via broker AMQP.
Écoute les nouvelles offres en temps réel et achète automatiquement
toute offre d'une ressource donnée en dessous d'un prix max.
"""

import json
import ssl
import threading
import pika
from api.client import GameClient

BROKER_HOST  = "b-a5095b9b-3c4d-4fe7-8df1-8031e8808618.mq.eu-west-3.on.aws"
BROKER_PORT  = 5671
BROKER_USER  = "CPT"
BROKER_PASS  = "f03f7428-8364-44e2-b7b1-356658b5c9f4"
BROKER_QUEUE = "user.f03f7428-8364-44e2-b7b1-356658b5c9f4"


class SmartBuyer:
    def __init__(self, client: GameClient, team_name: str = "CPT"):
        self.client = client
        self.team_name = team_name
        self._active = False
        self._thread = None
        self._connection = None
        self._resource_type = None
        self._max_price = 0
        self._remaining_qty = 0
        self._total_qty = 0
        self._total_spent = 0
        self._lock = threading.Lock()  # évite les double-achats si messages simultanés

    def buy(self, resource_type: str, total_qty: int, max_price: int):
        if self._active:
            print("⚠️  Un achat est déjà en cours !")
            return

        self._resource_type = resource_type.upper()
        self._max_price = max_price
        self._remaining_qty = total_qty
        self._total_qty = total_qty
        self._total_spent = 0
        self._active = True

        print(f"\n🛒 Bot acheteur lancé : {total_qty} {self._resource_type} à max {max_price} OR/u")
        self._scan_existing_offers()

        if self._remaining_qty <= 0:
            print(f"\n🎉 Objectif atteint ! {self._total_qty} {self._resource_type} achetés pour {self._total_spent} OR")
            self._active = False
            return

        self._thread = threading.Thread(target=self._listen_broker, daemon=True)
        self._thread.start()
        print(f"📡 Écoute AMQP active — achat auto dès qu'une offre ≤ {max_price} OR/u apparaît")

    def _scan_existing_offers(self):
        try:
            offers = self.client.get_offers()
            matching = sorted(
                [o for o in offers
                 if o.get("resourceType") == self._resource_type
                 and float(o.get("pricePerResource", 0)) <= self._max_price
                 and float(o.get("pricePerResource", 0)) > 0
                 and int(o.get("quantityIn", 0)) > 0
                 and (o.get("owner") or {}).get("name") != self.team_name],
                key=lambda o: float(o.get("pricePerResource", 0))
            )
            for offer in matching:
                if self._remaining_qty <= 0:
                    break
                self._try_buy_offer(offer)
        except Exception as e:
            print(f"  ❌ Erreur scan marché : {e}")

    def _try_buy_offer(self, offer: dict) -> bool:
        with self._lock:
            if self._remaining_qty <= 0 or not self._active:
                return False

            offer_id = offer.get("id", "")
            price    = float(offer.get("pricePerResource", 0))
            available = int(offer.get("quantityIn", 0))
            owner    = (offer.get("owner") or {}).get("name", "?")

            if price <= 0 or price > self._max_price or available <= 0 or owner == self.team_name:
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
                    self._active = False
                return True
            except Exception as e:
                print(f"  ❌ Échec achat [{offer_id[:8]}] : {e}")
                return False

    def _listen_broker(self):
        try:
            credentials = pika.PlainCredentials(BROKER_USER, BROKER_PASS)
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            ssl_options = pika.SSLOptions(ctx, BROKER_HOST)

            params = pika.ConnectionParameters(
                host=BROKER_HOST,
                port=BROKER_PORT,
                virtual_host="/",
                credentials=credentials,
                ssl_options=ssl_options,
                heartbeat=30,
                blocked_connection_timeout=10,
            )

            self._connection = pika.BlockingConnection(params)
            channel = self._connection.channel()
            print("📡 Broker connecté !")

            def on_message(ch, method, properties, body):
                if not self._active or self._remaining_qty <= 0:
                    ch.stop_consuming()
                    return
                try:
                    data = json.loads(body)
                except Exception:
                    return

                msg_type = data.get("type")

                # Achat direct sur événement OFFRE — 0 appel HTTP supplémentaire
                if msg_type == "OFFRE":
                    offer = data.get("message", {})
                    resource = offer.get("resourceType")
                    price    = float(offer.get("pricePerResource", 0))
                    qty      = int(offer.get("quantityIn", 0))
                    offer_id = offer.get("id")

                    if (resource == self._resource_type
                            and price <= self._max_price
                            and qty > 0
                            and offer_id):
                        print(f"\n⚡ Offre broker : {qty} {resource} à {price} OR/u — achat immédiat !")
                        self._try_buy_offer(offer)

            channel.basic_consume(queue=BROKER_QUEUE, on_message_callback=on_message, auto_ack=True)
            channel.start_consuming()

        except Exception as e:
            print(f"  ⚠️  Broker AMQP indisponible ({e}), fallback sur polling...")
            self._poll_fallback()

    def _poll_fallback(self):
        import time
        print("  🔄 Polling toutes les 1s...")
        while self._active and self._remaining_qty > 0:
            time.sleep(1)
            if not self._active:
                break
            self._scan_existing_offers()

    def cancel(self):
        if self._active:
            self._active = False
            if self._connection and self._connection.is_open:
                try:
                    self._connection.close()
                except Exception:
                    pass
            bought = self._total_qty - self._remaining_qty
            print(f"🛑 Bot arrêté — {bought}/{self._total_qty} {self._resource_type}, {self._total_spent} OR dépensés")
        else:
            print("Aucun achat en cours.")

    def status(self):
        if self._active:
            bought = self._total_qty - self._remaining_qty
            print(f"🛒 ACTIF : {bought}/{self._total_qty} {self._resource_type} (max {self._max_price} OR/u, dépensé {self._total_spent} OR)")
        else:
            print("🛒 Bot acheteur inactif")