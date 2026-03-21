from api.client import GameClient
from game.map import GameMap

class GameEngine:
    def __init__(self):
        self.client = GameClient()
        self.game_map = GameMap()

    def init_ship_vision(self):
        """
        Effectue un mouvement N puis S pour charger les cellules visibles dans la map.
        """
        print("Initialisation de la vision (Aller-Retour N/S)...")
        try:
            # 1. Aller au Nord
            res_n = self.client.move("N")
            self.game_map.update(res_n)
            
            # 2. Revenir au Sud (Position initiale)
            res_s = self.client.move("S")
            self.game_map.update(res_s)
            
            print("Vision initialisée.")
        except Exception as e:
            print(f"Erreur lors du mouvement d'initialisation : {e}")

    def run(self):
        # Affichage des infos joueur
        details = self.client.get_player_details()
        print(f"=== Joueur: {details['name']} | Argent: {details['money']} ===")

        # Initialisation du mouvement pour voir les cases
        self.init_ship_vision()

        # Affichage final demandé : position + cellules visibles
        print("\n=== État actuel du bateau et cellules découvertes ===")
        self.game_map.print_state()
        print("\n=== État des stocks généraux ===")
        res = self.client.get_resources()
        for r in res:
            print(f"  {r['type']}: {r['quantity']}")
        
        self.game_map.display()
