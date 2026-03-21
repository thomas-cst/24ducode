import sqlite3
import json

DB_FILE = "map.db"
MAP_JSON = "map.json"

def fill_db_from_json():
    with open(MAP_JSON, "r", encoding="utf-8") as f:
        data = json.load(f)
    all_cells = data.get("all_cells", {})
    ship_position = data.get("ship_position")
    current_cell = data.get("current_cell")
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    # Créer les tables si besoin
    c.execute('''CREATE TABLE IF NOT EXISTS cells (
        x INTEGER,
        y INTEGER,
        data TEXT,
        PRIMARY KEY (x, y)
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS meta (
        key TEXT PRIMARY KEY,
        value TEXT
    )''')
    # Vider les tables
    c.execute("DELETE FROM cells")
    c.execute("DELETE FROM meta")
    # Remplir les cases
    for key, cell_data in all_cells.items():
        x, y = map(int, key.split(","))
        c.execute("INSERT OR REPLACE INTO cells (x, y, data) VALUES (?, ?, ?)", (x, y, json.dumps(cell_data)))
    # Remplir meta
    if ship_position is not None:
        c.execute("INSERT INTO meta (key, value) VALUES (?, ?)", ("ship_position", json.dumps(ship_position)))
    if current_cell is not None:
        c.execute("INSERT INTO meta (key, value) VALUES (?, ?)", ("current_cell", json.dumps(current_cell)))
    conn.commit()
    conn.close()
    print(f"Remplissage terminé : {len(all_cells)} cases, meta ok.")

if __name__ == "__main__":
    fill_db_from_json()
