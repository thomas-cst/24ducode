
# Version simplifiée : juste une fonction pour générer l'état courant de la map

import json
import os

MAP_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "map.json")

class GameMap:
    def __init__(self):
        self.ship_position = None
        self.current_cell = None
        self.visible_cells = {}
        self.all_cells = {}  # {(x, y): cell_data} — toutes les cases découvertes
        self.load()

    

    def update(self, move_response):
        """Met à jour l'état de la map en utilisant des tuples (x, y)."""
        self.visible_cells = {}
        pos = move_response.get('position')
        if pos:
            coords = (pos['x'], pos['y']) # On utilise un tuple
            self.ship_position = coords
            self.current_cell = pos
            self.visible_cells[coords] = pos
            self.all_cells[coords] = pos

        for cell in move_response.get('discoveredCells', []):
            coords = (cell['x'], cell['y'])
            self.visible_cells[coords] = cell
            self.all_cells[coords] = cell

    def save(self):
        """Sauvegarde TOUTES les cellules accumulées (historique + nouvelles)."""
        # On convertit l'intégralité de all_cells (chargées + nouvelles)
        cells_to_save = {f"{k[0]},{k[1]}": v for k, v in self.all_cells.items()}
        
        data = {
            "ship_position": self.ship_position,
            "current_cell": self.current_cell,
            "all_cells": cells_to_save
        }
        with open(MAP_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"💾 Sauvegarde réussie : {len(self.all_cells)} cases dans le registre.")

    def load(self):
        """Charge le JSON et convertit les clés strings en tuples (x, y)."""
        if not os.path.exists(MAP_FILE) or os.path.getsize(MAP_FILE) == 0:
            return

        with open(MAP_FILE, "r") as f:
            data = json.load(f)

        self.ship_position = data.get("ship_position")
        if self.ship_position:
            self.ship_position = tuple(self.ship_position) # Sécurité tuple
        self.current_cell = data.get("current_cell")
        
        # On remplit all_cells en reconvertissant "0,0" -> (0, 0)
        for key, cell_data in data.get("all_cells", {}).items():
            x, y = map(int, key.split(","))
            self.all_cells[(x, y)] = cell_data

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
        BG_YELLOW = "\033[43m"     # SAND (île)
        FG_BLACK = "\033[30m"
        FG_RED = "\033[91m"
        FG_GREEN = "\033[92m"
        FG_CYAN = "\033[96m"
        FG_MAGENTA = "\033[95m"
        FG_YELLOW = "\033[93m"
        BOLD = "\033[1m"
        DIM = "\033[2m"

        # Couleurs de zone
        ZONE_COLORS = [
            "\033[44m",   # zone 1 - bleu
            "\033[46m",   # zone 2 - cyan
            "\033[45m",   # zone 3 - magenta
            "\033[42m",   # zone 4 - vert
            "\033[41m",   # zone 5 - rouge
        ]

        # Symboles par type de terrain
        SYMBOLS = {
            "SEA":  f"{FG_CYAN} ~ {RESET}",
            "SAND": f"{BG_YELLOW}{FG_BLACK} ▓ {RESET}",
        }
        SHIP_SYMBOL   = f"{BOLD}{FG_GREEN} ⛵{RESET}"
        ENEMY_SYMBOL  = f"{BOLD}{FG_RED} ☠ {RESET}"
        UNKNOWN       = f"{DIM} · {RESET}"

        def get_sea_symbol(zone):
            """Colore la mer selon la zone."""
            idx = (zone - 1) % len(ZONE_COLORS) if zone else 0
            return f"{ZONE_COLORS[idx]}{FG_CYAN} ~ {RESET}"

        # Bornes de la grille
        all_x = [pos[0] for pos in self.all_cells]
        all_y = [pos[1] for pos in self.all_cells]
        min_x, max_x = min(all_x), max(all_x)
        min_y, max_y = min(all_y), max(all_y)

        # Zones découvertes
        zones = set()
        for cell in self.all_cells.values():
            z = cell.get("zone")
            if z:
                zones.add(z)

        # Légende
        print(f"\n{BOLD}🗺️  CARTE DU MONDE{RESET}")
        legend = f"  {SYMBOLS['SEA']} Mer  {SYMBOLS['SAND']} Île/Sable  {SHIP_SYMBOL} Toi  {ENEMY_SYMBOL} Ennemi  {UNKNOWN} Inconnu"
        print(legend)
        zone_legend = "  Zones: "
        for z in sorted(zones):
            idx = (z - 1) % len(ZONE_COLORS)
            zone_legend += f"{ZONE_COLORS[idx]}  {z}  {RESET} "
        print(zone_legend)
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
                    ships = cell.get("ships", [])
                    if ships:
                        row += ENEMY_SYMBOL
                    else:
                        cell_type = cell.get("type", "SEA")
                        if cell_type == "SAND":
                            row += SYMBOLS["SAND"]
                        else:
                            row += get_sea_symbol(cell.get("zone"))
            row += f" │{RESET}"
            print(row)

        print("     " + "───" * (max_x - min_x + 1))
        if ship_pos:
            print(f"  📍 Position: ({ship_pos[0]}, {ship_pos[1]})")
        print()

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

