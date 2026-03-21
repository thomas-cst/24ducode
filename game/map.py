<<<<<<< HEAD
=======

# Version simplifiée : juste une fonction pour générer l'état courant de la map

import json
import os

MAP_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "map.json")

>>>>>>> 42fa6dbb5340d560e9356e456d569099e6a1b38f
class GameMap:
    def __init__(self):
        self.ship_position = None
        self.current_cell = None
        self.visible_cells = {}
        self.all_cells = {}  # {(x, y): cell_data} — toutes les cases découvertes
        self.load()

    def update(self, move_response):
        """
        Met à jour l'état de la map à partir de la réponse de /ship/move.
        """
        self.visible_cells = {}
        pos = move_response.get('position')
        if pos:
            self.ship_position = (pos['x'], pos['y'])
            self.current_cell = pos
            self.visible_cells[(pos['x'], pos['y'])] = pos
            self.all_cells[(pos['x'], pos['y'])] = pos
        for cell in move_response.get('discoveredCells', []):
            key = (cell['x'], cell['y'])
            self.visible_cells[key] = cell
            self.all_cells[key] = cell

    def get_state(self):
        """
        Retourne l'état courant sous forme de dictionnaire.
        """
        return {
            'ship_position': self.ship_position,
            'current_cell': self.current_cell,
            'visible_cells': self.visible_cells
        }

    def get_all_cells(self):
        """
        Retourne toutes les cases découvertes sous forme de dictionnaire {(x, y): cell_data}
        """
        return self.all_cells

    def print_state(self):
        import json
        state = self.get_state()
        # On convertit les clés tuples (x, y) en strings "x,y" pour le JSON
        state['visible_cells'] = {f"{k[0]},{k[1]}": v for k, v in state['visible_cells'].items()}
        print(json.dumps(state, indent=2, ensure_ascii=False))
    def save(self):
        """
        Sauvegarde la map dans map.json en fusionnant avec les données existantes.
        """
        existing = {}
        if os.path.exists(MAP_FILE):
            with open(MAP_FILE, "r") as f:
                existing = json.load(f)

        # Fusionner all_cells (clé = "x,y" en string pour JSON)
        saved_cells = existing.get("all_cells", {})
        for (x, y), cell_data in self.all_cells.items():
            saved_cells[f"{x},{y}"] = cell_data
        
        data = {
            "ship_position": self.ship_position,
            "current_cell": self.current_cell,
            "all_cells": saved_cells
        }

        with open(MAP_FILE, "w") as f:
            json.dump(data, f, indent=2)

    def load(self):
        """
        Charge la map depuis map.json si le fichier existe.
        """
        if not os.path.exists(MAP_FILE):
            return

        with open(MAP_FILE, "r") as f:
            content = f.read().strip()
            if not content:
                return
            data = json.loads(content)

        self.ship_position = data.get("ship_position")
        self.current_cell = data.get("current_cell")
        for key, cell_data in data.get("all_cells", {}).items():
            x, y = key.split(",")
            self.all_cells[(int(x), int(y))] = cell_data

    def display(self):
        """
        Affiche la map complète dans le terminal avec des symboles.
        """
        if not self.all_cells:
            print("🗺️  Aucune case découverte.")
            return

        # Couleurs ANSI
        RESET = "\033[0m"
        BG_BLUE = "\033[44m"       # SEA
        BG_YELLOW = "\033[43m"     # SAND
        BG_WHITE = "\033[47m"      # ROCKS
        FG_BLACK = "\033[30m"
        FG_RED = "\033[91m"
        FG_GREEN = "\033[92m"
        FG_CYAN = "\033[96m"
        FG_MAGENTA = "\033[95m"
        BOLD = "\033[1m"

        # Symboles par type de terrain
        SYMBOLS = {
            "SEA":   f"{BG_BLUE}{FG_CYAN} ≈ {RESET}",
            "SAND":  f"{BG_YELLOW}{FG_BLACK} ░ {RESET}",
            "ROCKS": f"{BG_WHITE}{FG_BLACK} ▲ {RESET}",
        }
        SHIP_SYMBOL  = f"{BG_BLUE}{BOLD}{FG_GREEN} ⛵{RESET}"
        ENEMY_SYMBOL = f"{BG_BLUE}{BOLD}{FG_RED} ☠ {RESET}"
        UNKNOWN      = "\033[40m\033[90m · \033[0m"

        # Bornes de la grille
        all_x = [pos[0] for pos in self.all_cells]
        all_y = [pos[1] for pos in self.all_cells]
        min_x, max_x = min(all_x), max(all_x)
        min_y, max_y = min(all_y), max(all_y)

        # Légende
        print(f"\n{BOLD}🗺️  CARTE DU MONDE{RESET}")
        print(f"  {SYMBOLS['SEA']} Mer  {SYMBOLS['SAND']} Sable  {SYMBOLS['ROCKS']} Rochers  {SHIP_SYMBOL} Toi  {ENEMY_SYMBOL} Ennemi  {UNKNOWN} Inconnu")
        print(f"  Taille: {max_x - min_x + 1}x{max_y - min_y + 1} | Cases découvertes: {len(self.all_cells)}\n")

        # En-tête colonnes (X)
        header = "     "
        for x in range(min_x, max_x + 1):
            header += f"{x:>3}"
        print(header)
        print("     " + "───" * (max_x - min_x + 1))

        # Affichage ligne par ligne (Y croissant vers le bas)
        ship_pos = tuple(self.ship_position) if self.ship_position else None

        for y in range(min_y, max_y + 1):
            row = f"{y:>3} │"
            for x in range(min_x, max_x + 1):
                cell = self.all_cells.get((x, y))
                if cell is None:
                    row += UNKNOWN
                elif ship_pos and (x, y) == ship_pos:
                    row += SHIP_SYMBOL
                else:
                    # Vérifier s'il y a des bateaux ennemis
                    ships = cell.get("ships", [])
                    if ships:
                        row += ENEMY_SYMBOL
                    else:
                        cell_type = cell.get("type", "SEA")
                        row += SYMBOLS.get(cell_type, UNKNOWN)
            row += f" │{RESET}"
            print(row)

        print("     " + "───" * (max_x - min_x + 1))
        if ship_pos:
            print(f"  📍 Position: ({ship_pos[0]}, {ship_pos[1]})")
        print()
