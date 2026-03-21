"""
Listener broker AMQP pour les événements du jeu 3026.
Se connecte au broker RabbitMQ et affiche les événements (nouvelles offres, etc.)
"""

import threading
import ssl
import pika
from config import API_KEY


# Broker config
BROKER_HOST = "b-a50959bb-3c4d-4fe7-8df1-8031e8808618.mq.eu-west-3.on.aws"
BROKER_PORT = 5671
BROKER_USER = "CPT"  # Espaces → underscores
BROKER_PASS = "f03f7428-8364-44e2-b7b1-356658b5c9f4"  # id_equipe


class BrokerListener:
    def __init__(self, on_message_callback=None):
        """
        on_message_callback: fonction(routing_key, body_dict) appelée à chaque message.
        """
        self.on_message = on_message_callback or self._default_handler
        self._thread = None
        self._connection = None
        self._running = False

    def start(self):
        """Lance le listener en arrière-plan."""
        if self._running:
            print("⚠️  Broker déjà connecté.")
            return
        self._running = True
        self._thread = threading.Thread(target=self._listen, daemon=True)
        self._thread.start()
        print("📡 Broker AMQP connecté — écoute des événements...")

    def stop(self):
        """Arrête le listener."""
        self._running = False
        if self._connection and self._connection.is_open:
            try:
                self._connection.close()
            except Exception:
                pass
        print("📡 Broker déconnecté.")

    def _listen(self):
        try:
            ssl_context = ssl.create_default_context()
            ssl_options = pika.SSLOptions(ssl_context, BROKER_HOST)

            credentials = pika.PlainCredentials(BROKER_USER, BROKER_PASS)
            params = pika.ConnectionParameters(
                host=BROKER_HOST,
                port=BROKER_PORT,
                credentials=credentials,
                ssl_options=ssl_options,
                heartbeat=30,
                blocked_connection_timeout=10,
            )

            self._connection = pika.BlockingConnection(params)
            channel = self._connection.channel()

            # Déclarer une queue exclusive temporaire
            result = channel.queue_declare(queue='', exclusive=True)
            queue_name = result.method.queue

            # S'abonner à tous les événements (topic exchange)
            # On essaie les exchanges courants
            for exchange in ['amq.topic', 'events', 'game']:
                try:
                    channel.queue_bind(exchange=exchange, queue=queue_name, routing_key='#')
                    print(f"  ✓ Abonné à l'exchange '{exchange}'")
                except Exception:
                    pass

            def callback(ch, method, properties, body):
                import json
                try:
                    data = json.loads(body)
                except Exception:
                    data = {"raw": body.decode("utf-8", errors="replace")}
                self.on_message(method.routing_key, data)

            channel.basic_consume(queue=queue_name, on_message_callback=callback, auto_ack=True)
            channel.start_consuming()

        except Exception as e:
            print(f"❌ Broker erreur : {e}")
            self._running = False

    @staticmethod
    def _default_handler(routing_key, data):
        """Handler par défaut : affiche tous les événements."""
        print(f"\n📨 [{routing_key}] {data}")
