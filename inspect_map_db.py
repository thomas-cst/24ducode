import sqlite3
import json

DB_FILE = "map.db"

def print_cells():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    print("--- CELLS ---")
    for x, y, data in c.execute("SELECT x, y, data FROM cells ORDER BY y, x"):
        print(f"({x},{y}): {json.dumps(json.loads(data), ensure_ascii=False)}")
    conn.close()

def print_meta():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    print("--- META ---")
    for key, value in c.execute("SELECT key, value FROM meta"):
        print(f"{key}: {json.dumps(json.loads(value), ensure_ascii=False)}")
    conn.close()

if __name__ == "__main__":
    print_cells()
    print_meta()
