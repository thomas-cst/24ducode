CELL_SYMBOLS = {
    "SEA": "~",
    "SAND": "░",
    "ROCKS": "#",
}


class GameMap:
    def __init__(self):
        self.cells = {}          # {(x, y): cell_data}
        self.ship_pos = None     # (x, y)

    def update(self, move_response):
        """Met à jour la carte avec la réponse de /ship/move."""
        for cell in move_response.get("discoveredCells", []):
            key = (cell["x"], cell["y"])
            self.cells[key] = cell

        pos = move_response.get("position")
        if pos:
            self.ship_pos = (pos["x"], pos["y"])
            self.cells[self.ship_pos] = pos

    def add_cell(self, cell):
        self.cells[(cell["x"], cell["y"])] = cell

    def display(self, energy=None):
        """Affiche la carte en ASCII dans le terminal."""
        if not self.cells:
            print("Carte vide — aucune cellule découverte.")
            return
    def save(self, filename="map.json"):
        import json
        with open(filename, "w") as f:
            json.dump({"cells": list(self.cells.values()), "ship_pos": self.ship_pos}, f)

    def load(self, filename="map.json"):
        import json
        try:
            with open(filename) as f:
                data = json.load(f)
                self.cells = {(c["x"], c["y"]): c for c in data["cells"]}
                self.ship_pos = tuple(data["ship_pos"]) if data["ship_pos"] else None
        except FileNotFoundError:
            pass

        xs = [pos[0] for pos in self.cells]
        ys = [pos[1] for pos in self.cells]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)

        # En-tête avec coordonnées X
        header = "     "
        for x in range(min_x, max_x + 1):
            header += f"{x:>4}"
        print(header)

        # Lignes (y croissant vers le bas)
        for y in range(min_y, max_y + 1):
            row = f"{y:>4} "
            for x in range(min_x, max_x + 1):
                if self.ship_pos and (x, y) == self.ship_pos:
                    row += "  ⛵"
                elif (x, y) in self.cells:
                    cell_type = self.cells[(x, y)].get("type", "?")
                    symbol = CELL_SYMBOLS.get(cell_type, "?")
                    row += f"   {symbol}"
                else:
                    row += "   ."
            print(row)

        # Infos
        print(f"\nPosition: {self.ship_pos}")
        if energy is not None:
            print(f"Énergie: {energy}")
        print(f"Cellules découvertes: {len(self.cells)}")
        print(f"  ~ = SEA   ░ = SAND   # = ROCKS   ⛵ = bateau")
