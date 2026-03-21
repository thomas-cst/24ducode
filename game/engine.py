from api.client import GameClient
from game.map import GameMap
from game.navigator import Navigator

class GameEngine:
    def __init__(self):
        self.client = GameClient()
        self.navigator = Navigator(self.client)
        self.home_pos = None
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

        # On extrait la position de l'île de départ (Home) [cite: 63]
        # Dans l'OAS, home contient 'name' et potentiellement les coordonnées
        # Si x et y ne sont pas dans 'home', on utilise (0, 0) par défaut pour le début
        hx = details.get('home', {}).get('x', 0)
        hy = details.get('home', {}).get('y', 0)
        self.home_pos = (hx, hy)

        print("=== Infos Joueur ===")
        print(f"Nom: {details['name']}")
        print(f"Argent: {details['money']}")
        print(f"Quotient: {details['quotient']}")
        print(f"Île: {details['home']['name']}")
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

        while True:
            # Demande de direction via Navigator
            direction = self.navigator.get_manual_move()
            
            if not direction: 
                break

            try:
                # Envoi du mouvement 
                res = self.client.move(direction)
                cur_pos = res["position"]
                energy = res["energy"]

                # CALCUL DE LA SÉCURITÉ
                # Distance de Manhattan : |x1 - x2| + |y1 - y2|
                dist_back = abs(cur_pos['x'] - self.home_pos[0]) + abs(cur_pos['y'] - self.home_pos[1])
                
                print(f"\nPosition actuelle : ({cur_pos['x']}, {cur_pos['y']})")
                print(f"Énergie restante : {energy}")
                print(f" Distance pour rentrer à la base : {dist_back}")

                if energy <= dist_back:
                    print("ALERTE : ÉNERGIE CRITIQUE ! Rentrez immédiatement !")
                elif energy <= (dist_back + 10):
                    print("ATTENTION : Ne vous éloignez plus, le retour va consommer beaucoup.")

                # DÉTECTION D'ÎLES 
                discovered = res.get("discoveredCells", [])
                for cell in discovered:
                    if cell["type"] == "SAND":
                        print(f"ÎLE DÉTECTÉE en ({cell['x']}, {cell['y']}) !") 

            except Exception as e:
                print(f"Erreur de mouvement : {e}")
        
        self.game_map.display()
