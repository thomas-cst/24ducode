import http.server
import socketserver
import sqlite3
import json
import os

PORT = 8080
DB_FILE = "map.db"

# --- Initialisation de la base si besoin ---
def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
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
    conn.commit()
    conn.close()

class MapDBHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/map.json":
            conn = sqlite3.connect(DB_FILE)
            c = conn.cursor()
            c.execute("SELECT x, y, data FROM cells")
            cells = {f"{x},{y}": json.loads(data) for x, y, data in c.fetchall()}
            # Charger meta
            c.execute("SELECT key, value FROM meta")
            meta = {k: json.loads(v) for k, v in c.fetchall()}
            conn.close()
            result = {"all_cells": cells}
            result.update(meta)
            self.send_response(200)
            self.send_header("Content-type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path == "/map.json":
            content_length = int(self.headers.get('Content-Length', 0))
            if content_length == 0:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b"No data received.")
                return
            data = self.rfile.read(content_length)
            try:
                payload = json.loads(data.decode("utf-8"))
                # Compatibilité : si c'est juste un dict de cases, on l'accepte
                if "all_cells" in payload:
                    cells = payload.get("all_cells", {})
                    ship_position = payload.get("ship_position")
                    current_cell = payload.get("current_cell")
                else:
                    cells = payload
                    ship_position = None
                    current_cell = None
                conn = sqlite3.connect(DB_FILE)
                c = conn.cursor()
                # Mettre à jour les cases
                for key, cell_data in cells.items():
                    x, y = map(int, key.split(","))
                    c.execute("INSERT OR REPLACE INTO cells (x, y, data) VALUES (?, ?, ?)", (x, y, json.dumps(cell_data)))
                # Mettre à jour meta
                c.execute("DELETE FROM meta")
                if ship_position is not None:
                    c.execute("INSERT INTO meta (key, value) VALUES (?, ?)", ("ship_position", json.dumps(ship_position)))
                if current_cell is not None:
                    c.execute("INSERT INTO meta (key, value) VALUES (?, ?)", ("current_cell", json.dumps(current_cell)))
                conn.commit()
                conn.close()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"DB updated.")
            except Exception as e:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(f"Error: {e}".encode())
        else:
            self.send_response(404)
            self.end_headers()

if __name__ == "__main__":
    init_db()
    print(f"Serving map.db as /map.json on http://0.0.0.0:{PORT}/map.json")
    with socketserver.TCPServer(("", PORT), MapDBHandler) as httpd:
        httpd.serve_forever()
