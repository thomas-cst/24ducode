"""
Listener broker AMQP pour les événements du jeu 3026.
Se connecte au broker Amazon MQ (RabbitMQ) et dispatche les événements.
"""

import json
import threading
import traceback

import pika

# ── Broker config ──────────────────────────────────────────────────────────────
BROKER_HOST  = "b-a5095b9b-3c4d-4fe7-8df1-8031e8808618.mq.eu-west-3.on.aws"  # ← UUID corrigé
BROKER_PORT  = 5672          # AMQP non-sécurisé (confirmé par les orgas)
BROKER_VHOST = "/"           # virtual host par défaut Amazon MQ — à changer si besoin
BROKER_USER  = "CPT"
BROKER_PASS  = "f03f7428-8364-44e2-b7b1-356658b5c9f4"
BROKER_QUEUE = "user.f03f7428-8364-44e2-b7b1-356658b5c9f4"


class BrokerListener:
    def __init__(self, on_message_callback=None):
        """
        on_message_callback: fonction(routing_key: str, body: dict) appelée à chaque message.
        """
        self.on_message = on_message_callback or self._default_handler
        self._thread     = None
        self._connection = None
        self._running    = False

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

    # ── Boucle interne ─────────────────────────────────────────────────────────

    def _listen(self):
        try:
            credentials = pika.PlainCredentials(BROKER_USER, BROKER_PASS)

            import ssl
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode   = ssl.CERT_NONE
            ssl_options = pika.SSLOptions(ctx, BROKER_HOST)

            params = pika.ConnectionParameters(
                host=BROKER_HOST,
                port=5671,               # ← AMQPS avec TLS
                virtual_host=BROKER_VHOST,
                credentials=credentials,
                ssl_options=ssl_options, # ← ajout SSL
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
            traceback.print_exc()   # affiche la cause exacte pour déboguer
            self._running = False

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