"""
Listener broker AMQP pour les événements du jeu 3026.
Se connecte au broker Amazon MQ (RabbitMQ) et dispatche les événements.
Maintient un cache des offres du marché en temps réel.
"""

import json
import threading
import traceback

import pika

# ── Broker config ──────────────────────────────────────────────────────────────
BROKER_HOST  = "b-a5095b9b-3c4d-4fe7-8df1-8031e8808618.mq.eu-west-3.on.aws"
BROKER_PORT  = 5671
BROKER_VHOST = "/"
BROKER_USER  = "CPT"
BROKER_PASS  = "f03f7428-8364-44e2-b7b1-356658b5c9f4"
BROKER_QUEUE = "user.f03f7428-8364-44e2-b7b1-356658b5c9f4"


class BrokerListener:
    def __init__(self, on_message_callback=None, verbose=False):
        """
        on_message_callback: fonction(routing_key: str, body: dict) appelée à chaque message.
        """
        self.on_message  = on_message_callback or self._default_handler
        self.verbose     = verbose
        self._thread     = None
        self._connection = None
        self._running    = False

        # ── Cache marché ──────────────────────────────────────────────
        self.offers_cache: dict[str, dict] = {}
        self._cache_lock  = threading.Lock()

    @staticmethod
    def _default_handler(routing_key: str, data: dict):
        pass  # silencieux par défaut

    # ── API publique ───────────────────────────────────────────────────────────

    def start(self):
        """Lance le listener en arrière-plan (thread daemon)."""
        if self._running:
            print("⚠️  Broker déjà connecté.")
            return
        self._running = True
        self._thread  = threading.Thread(target=self._listen, daemon=True)
        self._thread.start()
        print("📡 Broker AMQP démarré — écoute des événements...")

    def stop(self):
        """Arrête proprement le listener."""
        self._running = False
        if self._connection and self._connection.is_open:
            try:
                self._connection.close()
            except Exception:
                pass
        print("📡 Broker déconnecté.")

    def get_cached_offers(self) -> list[dict]:
        """Retourne une copie de la liste des offres actuellement connues."""
        with self._cache_lock:
            return list(self.offers_cache.values())

    # ── Boucle interne ─────────────────────────────────────────────────────────

    def _listen(self):
        try:
            credentials = pika.PlainCredentials(BROKER_USER, BROKER_PASS)

            import ssl
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode    = ssl.CERT_NONE
            ssl_options = pika.SSLOptions(ctx, BROKER_HOST)

            params = pika.ConnectionParameters(
                host=BROKER_HOST,
                port=BROKER_PORT,
                virtual_host=BROKER_VHOST,
                credentials=credentials,
                ssl_options=ssl_options,
                heartbeat=30,
                blocked_connection_timeout=10,
                connection_attempts=3,
                retry_delay=2,
            )

            self._connection = pika.BlockingConnection(params)
            channel = self._connection.channel()

            def callback(ch, method, properties, body):
                try:
                    data = json.loads(body)
                except Exception:
                    data = {"raw": body.decode("utf-8", errors="replace")}

                self._update_cache(data)

                if self.verbose:
                    self.on_message(method.routing_key, data)

            channel.basic_consume(
                queue=BROKER_QUEUE,
                on_message_callback=callback,
                auto_ack=True,
            )
            print(f"✅ Connecté à la queue '{BROKER_QUEUE}' — en attente de messages.")
            channel.start_consuming()

        except Exception as e:
            print(f"❌ Broker erreur : {e}")
            traceback.print_exc()
            self._running = False

    # ── Mise à jour du cache ───────────────────────────────────────────────────

    def _update_cache(self, data: dict):
        """
        Met à jour le cache des offres selon le type de message :
          - OFFRE          → ajout / mise à jour d'une offre
          - OFFRE_DELETED  → suppression d'une offre
          - ACHAT          → diminution ou suppression selon quantité restante
        """
        msg_type = data.get("type", "")
        message  = data.get("message", {})

        with self._cache_lock:
            if msg_type == "OFFRE":
                offer_id = message.get("id")
                if offer_id:
                    self.offers_cache[offer_id] = message

            elif msg_type == "OFFRE_DELETED":
                offer_id = message.get("id")
                if offer_id:
                    self.offers_cache.pop(offer_id, None)

            elif msg_type == "ACHAT":
                # L'offre peut encore exister avec moins de stock
                offer_id      = message.get("offerId") or message.get("id")
                qty_remaining = message.get("quantityRemaining")
                if offer_id:
                    if qty_remaining is not None and int(qty_remaining) > 0:
                        if offer_id in self.offers_cache:
                            self.offers_cache[offer_id]["quantityIn"] = int(qty_remaining)
                    else:
                        self.offers_cache.pop(offer_id, None)

    # ── Handler par défaut ─────────────────────────────────────────────────────

    @staticmethod
    def _default_handler(routing_key: str, data: dict):
        """Affiche tous les événements reçus."""
        print(f"\n📨 [{routing_key}] {data}")


# ── Test rapide ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import time

    listener = BrokerListener()
    listener.start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        listener.stop()