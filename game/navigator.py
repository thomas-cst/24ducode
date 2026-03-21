

class Navigator:
    def __init__(self, client):
        self.client = client
        # Mapping des touches vers les directions OAS
        self.key_map = {
            "z": "N",
            "s": "S",
            "d": "E",
            "q": "W",
            "a": "NW",
            "e": "NE",
            "w": "SW",
            "c": "SE",
        }

    def get_manual_move(self):
        print("\nPILOTAGE MANUEL (Z,Q,S,D | A,E,W,C)")
        print("Commandes : 'u': upgrade entrepôt | 'b': upgrade bateau | 'pay': taxes | 'exit': quitter")
        print("Marché : 'm': voir offres | 'v': vendre | 'a': acheter")
        
        while True:
            touche = input("Action : ").lower().strip()
            if touche == "exit": return None
            if touche == "pay": return "PAY"
            if touche == "u": return "UPGRADE_STORAGE" # Nouvelle commande
            if touche == "b": return "UPGRADE_SHIP"
            if touche == "m": return "MARKET_VIEW"
            if touche == "v": return "MARKET_SELL"
            if touche == "a": return "MARKET_BUY"
            if touche in self.key_map:
                return self.key_map[touche]
            print("Touche invalide !")