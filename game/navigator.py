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
        print("\nPILOTAGE MANUEL (Z: Nord, S: Sud, D: Est, Q: Ouest)")
        print("Diagonales : A, E, W, C | 'pay': payer amendes | 'exit': quitter")
        
        while True:
            touche = input("Direction : ").lower()
            if touche == "exit":
                return None
            if touche == "pay":
                return "PAY"
            if touche in self.key_map:
                return self.key_map[touche]
            print("Touche invalide ! Utilisez Z, Q, S, D...")
