from api.client import GameClient
from game.map import GameMap
#from game.navigator import navigator

class GameEngine:
    def __init__(self):
        self.client = GameClient()
        self.game_map = GameMap()
        #self.navigator = Navigator(self.client)

    def run(self):
        """details = self.client.get_player_details()
        print("=== Infos Joueur ===")
        print(f"Nom: {details['name']}")
        print(f"Argent: {details['money']}")
        print(f"Quotient: {details['quotient']}")
        print(f"Île: {details['home']['name']}")

        print("\nRessources du joueur:")
        for r in details.get("resources", []):
            print(f"  {r['type']}: {r['quantity']}")

        print("\n=== État des stocks généraux ===")
        res = self.client.get_resources()
        for r in res:
            print(f"  {r['type']}: {r['quantity']}")"""
        
        self.game_map.display()
