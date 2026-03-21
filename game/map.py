
# Version simplifiée : juste une fonction pour générer l'état courant de la map


import json
import config

class GameMap:
    def __init__(self):
        self.ship_position = None
        self.current_cell = None
        self.visible_cells = {}
        self.all_cells = {}  # {(x, y): cell_data} — toutes les cases découvertes
        self.load()

    def _merge_cell(self, key, new_data):
        """Fusionne les données d'une cellule sans perdre les champs existants (ex: island).
        Supprime toujours les ships (ennemis) pour ne garder que le terrain."""
        existing = self.all_cells.get(key, {})
        merged = {**existing, **new_data}
        merged.pop('ships', None)
        self.all_cells[key] = merged
        return merged

    def update(self, move_response):
        """Met à jour l'état de la map en utilisant des tuples (x, y)."""
        # Recharger depuis le serveur pour intégrer les découvertes du collègue
        self.reload()
        self.visible_cells = {}
        pos = move_response.get('position')
        if pos:
            coords = (pos['x'], pos['y']) # On utilise un tuple
            self.ship_position = coords
            self.current_cell = pos
            key = (pos['x'], pos['y'])
            merged = self._merge_cell(key, pos)
            self.visible_cells[key] = merged
        for cell in move_response.get('discoveredCells', []):
            key = (cell['x'], cell['y'])
            merged = self._merge_cell(key, cell)
            self.visible_cells[key] = merged
        self.save()

    def save(self):
        """
        Sauvegarde la map sur le serveur (POST /map.json), incluant la position du bateau et la cellule courante.
        """
        import requests
        sync_url = getattr(config, "MAP_SYNC_URL", None)
        if not sync_url:
            print("[SYNC] MAP_SYNC_URL non défini dans config.py ! Impossible de sauvegarder.")
            return
        # On envoie all_cells + ship_position + current_cell
        saved_cells = {f"{x},{y}": cell_data for (x, y), cell_data in self.all_cells.items()}
        data = {
            "all_cells": saved_cells,
            "ship_position": self.ship_position,
            "current_cell": self.current_cell
        }
        try:
            print(f"[SYNC] POST map.json vers {sync_url} ...")
            r = requests.post(sync_url, data=json.dumps(data, ensure_ascii=False).encode("utf-8"), headers={"Content-Type": "application/json"}, timeout=2)
            print(f"[SYNC] Réponse serveur: {r.status_code}")
            if r.status_code == 200:
                print("Synchronisation map OK !")
            else:
                print(f"Erreur synchronisation serveur: {r.status_code}")
        except requests.Timeout:
            print("[SYNC] Timeout: le serveur n'a pas répondu (2s)")
        except Exception as e:
            print(f"Erreur lors de la synchronisation: {e}")

    def load(self):
        """Charge la map depuis le serveur (GET /map.json) et convertit les clés en tuples (x, y)."""
        import requests
        sync_url = getattr(config, "MAP_SYNC_URL", None)
        if not sync_url:
            print("[SYNC] MAP_SYNC_URL non défini dans config.py ! Impossible de charger.")
            return
        try:
            print(f"[SYNC] GET map.json depuis {sync_url} ...")
            r = requests.get(sync_url, timeout=2)
            if r.status_code == 200:
                data = r.json()
                # Compatibilité : si le serveur ne renvoie qu'un dict de cases, on l'accepte
                if "all_cells" in data:
                    cells = data.get("all_cells", {})
                    self.ship_position = data.get("ship_position")
                    self.current_cell = data.get("current_cell")
                else:
                    cells = data
                    self.ship_position = None
                    self.current_cell = None
                self.all_cells = {}
                for key, cell_data in cells.items():
                    x, y = map(int, key.split(","))
                    self.all_cells[(x, y)] = cell_data
                print(f"[SYNC] {len(self.all_cells)} cases chargées depuis le serveur.")
            else:
                print(f"Erreur lors du chargement de la map: {r.status_code}")
        except requests.Timeout:
            print("[SYNC] Timeout: le serveur n'a pas répondu (2s)")
        except Exception as e:
            print(f"Erreur lors du chargement de la map: {e}")

    def reload(self):
        """Recharge la map depuis le serveur (silencieux)."""
        import requests
        sync_url = getattr(config, "MAP_SYNC_URL", None)
        if not sync_url:
            return
        try:
            r = requests.get(sync_url, timeout=2)
            if r.status_code == 200:
                data = r.json()
                if "all_cells" in data:
                    cells = data.get("all_cells", {})
                else:
                    cells = data
                # Remplacer toutes les cases par celles du serveur
                self.all_cells = {}
                for key, cell_data in cells.items():
                    x, y = map(int, key.split(","))
                    cell_data.pop('ships', None)
                    self.all_cells[(x, y)] = cell_data
        except Exception:
            pass

    def display(self, known_islands=None):
        """
        Affiche la map complète dans le terminal avec des symboles.
        known_islands: set de noms d'îles validées (KNOWN) qui rechargent l'énergie.
        """
        if known_islands is None:
            known_islands = set()

        if not self.all_cells:
            print("🗺️  Aucune case découverte.")
            return

        # Couleurs ANSI
        RESET = "\033[0m"
        BG_YELLOW = "\033[43m"     # SAND (île vue/non validée)
        BG_GREEN = "\033[42m"      # SAND (île KNOWN/validée)
        FG_BLACK = "\033[30m"
        FG_GREEN = "\033[92m"
        FG_CYAN = "\033[96m"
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

        SAND_KNOWN   = f"{BG_GREEN}{FG_BLACK} ▲ {RESET}"   # île validée (recharge)
        SAND_SEEN    = f"{BG_YELLOW}{FG_BLACK} △ {RESET}"  # île vue mais pas validée
        SHIP_SYMBOL  = f"{BOLD}{FG_GREEN} ⛵{RESET}"
        UNKNOWN      = f"{DIM} · {RESET}"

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
        legend = f"  {FG_CYAN} ~ {RESET} Mer  {SAND_KNOWN} Île KNOWN (⚡recharge)  {SAND_SEEN} Île vue  {SHIP_SYMBOL} Toi  {UNKNOWN} Inconnu"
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
                    cell_type = cell.get("type", "SEA")
                    if cell_type == "SAND":
                        island = cell.get("island", {})
                        island_name = island.get("name", "") if island else ""
                        if island_name in known_islands:
                            row += SAND_KNOWN
                        else:
                            row += SAND_SEEN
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

