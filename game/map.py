class GameMap:
    def __init__(self):
        self.ship_position = None
        self.current_cell = None
        self.visible_cells = {}
        self.all_cells = {}  # {(x, y): cell_data} — toutes les cases découvertes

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