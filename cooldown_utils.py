import sqlite3
import time

DB_FILE = "map.db"
COOLDOWN_KEY = "last_run_time"
COOLDOWN_DURATION = 180  # secondes (3min)

def get_cooldown_remaining():
    """Retourne le temps restant avant 2min depuis la dernière exécution (0 si OK)."""
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
        c.execute("SELECT value FROM meta WHERE key=?", (COOLDOWN_KEY,))
        row = c.fetchone()
        conn.close()
        now = time.time()
        if not row:
            return 0
        last_run = float(row[0])
        elapsed = now - last_run
        return max(0, int(COOLDOWN_DURATION - elapsed))
    except Exception:
        return 0

def set_cooldown():
    """Enregistre l'heure de la dernière exécution (maintenant)."""
    try:
        now = time.time()
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
        c.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (COOLDOWN_KEY, str(now)))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"[Cooldown] Erreur lors de l'écriture du cooldown: {e}")