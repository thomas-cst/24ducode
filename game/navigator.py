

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
        print("Marché : 'm': voir offres | 'sell': bot vendre | 'cancel': annuler vente | 'i': acheter | 'buy': bot acheter")
        print("Broker : 'broker': activer/désactiver le broker")
        print("Infos : 'r': ressources | 'or': argent | 'map': carte")
        print("Commandes : 'u': upgrade entrepôt | 'b': upgrade bateau | 'pay': taxes | 'exit': quitter")
  
        
        while True:
            touche = input("Action : ").lower().strip()
            if touche == "exit": return None
            if touche == "pay": return "PAY"
            if touche == "u": return "UPGRADE_STORAGE"
            if touche == "b": return "UPGRADE_SHIP"
            if touche == "m": return "MARKET_VIEW"
            if touche == "v": return "MARKET_SELL"
            if touche == "sell": return "SMART_SELL"
            if touche == "cancel": return "CANCEL_SELL"
            if touche == "i": return "MARKET_BUY"
            if touche == "buy": return "SMART_BUY"
            if touche == "broker": return "BROKER_TOGGLE"
            if touche == "r": return "SHOW_RESOURCES"
            if touche == "or": return "SHOW_GOLD"
            if touche == "map": return "SHOW_MAP"
            if touche == "auto": return "AUTO_EXPLORE"  # <-- NOUVELLE LIGNE
            if touche.startswith("bot "): return touche.upper()

            if touche in self.key_map:
                return self.key_map[touche]
            print("Touche invalide !")