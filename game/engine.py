from api.client import GameClient
from game.map import GameMap

class GameEngine:
    def __init__(self):
        self.client = GameClient()
        self.game_map = GameMap()

    def display_player_info(self, details):
        """Affiche les statistiques générales du joueur."""
        print("\n" + "="*30)
        print(f"👤 JOUEUR : {details.get('name')}")
        print(f"💰 ARGENT : {details.get('money')} OR")
        print(f"📈 QUOTIENT : {details.get('quotient')}")
        if details.get('home'):
            print(f"🏝️  ÎLE DE DÉPART : {details['home'].get('name')}")
        print("="*30)

    def display_resources(self, resources):
        """Affiche l'état des stocks de ressources."""
        print("\n📦 STOCKS DE RESSOURCES :")
        if not resources:
            print("  (Aucune ressource en stock)")
        for res in resources:
            # On gère le format liste (OAS) ou dictionnaire (PlayerDetails)
            rtype = res.get('type')
            qty = res.get('quantity')
            print(f"  • {rtype:<12} : {qty:>5}")

