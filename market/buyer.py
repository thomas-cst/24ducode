"""
Bot acheteur intelligent via broker AMQP.
"""

import json
import ssl
import threading
import pika
from api.client import GameClient
from config import BROKER_HOST, BROKER_PORT, BROKER_USER, BROKER_PASS, BROKER_QUEUE, TEAM_NAME


class SmartBuyer:
    def __init__(self, client: GameClient, team_name: str = TEAM_NAME, broker=None):
        self.client           = client
        self.team_name        = team_name
        self.broker           = broker   # instance de BrokerListener partagée
        self._active          = False
        self._thread          = None
        self._connection      = None
        self._resource_type   = None
        self._max_price       = 0
        self._remaining_qty   = 0
        self._total_qty       = 0
        self._total_spent     = 0
        self._lock            = threading.Lock()

    # ── Lecture du marché ──────────────────────────────────────────────────────

    def _get_offers(self) -> list[dict]:
        """Cache broker si dispo, sinon fallback REST."""
        if self.broker and self.broker._running:
            return self.broker.get_cached_offers()
        try:
            return self.client.get_offers()
        except Exception:
            return []

    # ── Achat ─────────────────────────────────────────────────────────────────

    def buy(self, resource_type: str, total_qty: int, max_price: int):
        if self._active:
            print("⚠️  Un achat est déjà en cours !")
            return

        self._resource_type = resource_type.upper()
        self._max_price     = max_price
        self._remaining_qty = total_qty
        self._total_qty     = total_qty
        self._total_spent   = 0
        self._active        = True

        print(f"\n🛒 Bot acheteur lancé : {total_qty} {self._resource_type} à max {max_price} OR/u")
        if self.broker and self.broker._running:
            print("   📡 Lecture marché via broker (temps réel)")
        else:
            print("   ⚠️  Broker inactif — fallback REST + polling")

        self._scan_existing_offers()

        if self._remaining_qty <= 0:
            print(f"\n🎉 Objectif atteint ! {self._total_qty} {self._resource_type} achetés pour {self._total_spent} OR")
            self._active = False
            return

        # Si broker partagé actif → on pose un callback dessus
        if self.broker and self.broker._running:
            original_cb = self.broker.on_message

            def broker_buy_hook(routing_key: str, data: dict):
                original_cb(routing_key, data)
                if not self._active or self._remaining_qty <= 0:
                    return
                if data.get("type") == "OFFRE":
                    offer = data.get("message", {})
                    if (offer.get("resourceType") == self._resource_type
                            and float(offer.get("pricePerResource", 0)) <= self._max_price
                            and int(offer.get("quantityIn", 0)) > 0):
                        print(f"\n⚡ Offre broker : {offer.get('quantityIn')} {self._resource_type} "
                              f"à {offer.get('pricePerResource')} OR/u — achat immédiat !")
                        self._try_buy_offer(offer)
                        if self._remaining_qty <= 0:
                            # Restaurer le callback original
                            self.broker.on_message = original_cb

            self.broker.on_message = broker_buy_hook
            print(f"📡 Hook broker actif — achat auto dès qu'une offre ≤ {max_price} OR/u apparaît")
        else:
            # Broker non dispo → thread AMQP dédié ou polling
            self._thread = threading.Thread(target=self._listen_broker, daemon=True)
            self._thread.start()
            print(f"📡 Écoute AMQP propre — achat auto dès qu'une offre ≤ {max_price} OR/u apparaît")

    def _scan_existing_offers(self):
        """Parcourt le cache (ou REST) pour acheter les offres déjà disponibles."""
        offers = self._get_offers()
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

    def _try_buy_offer(self, offer: dict) -> bool:
        with self._lock:
            if self._remaining_qty <= 0 or not self._active:
                return False

            offer_id  = offer.get("id", "")
            price     = float(offer.get("pricePerResource", 0))
            available = int(offer.get("quantityIn", 0))
            owner     = (offer.get("owner") or {}).get("name", "?")

            if price <= 0 or price > self._max_price or available <= 0 or owner == self.team_name:
                return False

            qty_to_buy = min(available, self._remaining_qty)
            cost       = qty_to_buy * price

            try:
                self.client.buy_offer(offer_id, qty_to_buy)
                self._remaining_qty -= qty_to_buy
                self._total_spent   += cost
                print(f"  ✅ Acheté {qty_to_buy} {self._resource_type} à {price} OR/u de {owner} (coût: {cost} OR)")
                print(f"     Progression : {self._total_qty - self._remaining_qty}/{self._total_qty}"
                      f" — dépensé : {self._total_spent} OR")
                if self._remaining_qty <= 0:
                    print(f"\n🎉 Objectif atteint ! {self._total_qty} {self._resource_type}"
                          f" achetés pour {self._total_spent} OR")
                    self._active = False
                return True
            except Exception as e:
                print(f"  ❌ Échec achat [{offer_id[:8]}] : {e}")
                return False

    # ── AMQP dédié (fallback si broker partagé absent) ─────────────────────────

    def _listen_broker(self):
        try:
            credentials = pika.PlainCredentials(BROKER_USER, BROKER_PASS)
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode    = ssl.CERT_NONE
            ssl_options = pika.SSLOptions(ctx, BROKER_HOST)

            params = pika.ConnectionParameters(
                host=BROKER_HOST,
                port=int(BROKER_PORT),
                virtual_host="/",
                credentials=credentials,
                ssl_options=ssl_options,
                heartbeat=30,
                blocked_connection_timeout=10,
            )

            self._connection = pika.BlockingConnection(params)
            channel = self._connection.channel()
            print("📡 Broker dédié connecté !")

            def on_message(ch, method, properties, body):
                if not self._active or self._remaining_qty <= 0:
                    ch.stop_consuming()
                    return
                try:
                    data = json.loads(body)
                except Exception:
                    return

                if data.get("type") == "OFFRE":
                    offer = data.get("message", {})
                    if (offer.get("resourceType") == self._resource_type
                            and float(offer.get("pricePerResource", 0)) <= self._max_price
                            and int(offer.get("quantityIn", 0)) > 0
                            and offer.get("id")):
                        print(f"\n⚡ Offre broker : {offer.get('quantityIn')} {self._resource_type} "
                              f"à {offer.get('pricePerResource')} OR/u — achat immédiat !")
                        self._try_buy_offer(offer)

            channel.basic_consume(queue=BROKER_QUEUE, on_message_callback=on_message, auto_ack=True)
            channel.start_consuming()

        except Exception as e:
            print(f"  ⚠️  Broker AMQP indisponible ({e}), fallback sur polling...")
            self._poll_fallback()

    def _poll_fallback(self):
        import time
        print("  🔄 Polling toutes les 10s (REST)...")
        while self._active and self._remaining_qty > 0:
            time.sleep(10)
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
            print(f"🛒 ACTIF : {bought}/{self._total_qty} {self._resource_type}"
                  f" (max {self._max_price} OR/u, dépensé {self._total_spent} OR)")
        else:
            print("🛒 Bot acheteur inactif")