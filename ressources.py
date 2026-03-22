import http.server
import json
import traceback
import requests
import time
import threading
from api.client import GameClient
from broker.listener import BrokerListener
from config import MAP_SYNC_URL, TEAM_NAME
import os

PORT = 4200

client = GameClient()

# ── Broker partagé ─────────────────────────────────────────────────────────────
broker = BrokerListener(verbose=False)
broker.start()
# Boucle de retry sur le seed du cache marché
while True:
  time.sleep(2)
  try:
    initial_offers = client.get_offers()
    broker.seed_cache(initial_offers)
    print("✅ Seed cache marché réussi.")
    break
  except Exception as e:
    print(f"⚠️  Seed cache échoué : {e}")
    print("   Nouvelle tentative dans 15s...")
    for sec in range(15, 0, -1):
      bar_len = 20
      ratio = (15 - sec + 1) / 15
      filled = int(bar_len * ratio)
      bar = '█' * filled + '░' * (bar_len - filled)
      print(f"\r  [{bar}] {sec}s avant retry ", end="", flush=True)
      time.sleep(1)
    print("\r" + " " * 80 + "\r", end="", flush=True)

# ── Cache énergie (mis à jour à chaque move) ────────────────────────────────────
_energy_cache = {"energy": None, "maxEnergy": None}

# ── Cache ressources/joueur pour éviter le rate-limit REST (TTL 45s) ───────────
_cache_lock = threading.Lock()
_resources_cache = {"data": None, "ts": 0}
_player_cache    = {"data": None, "ts": 0}
_CACHE_TTL = 45  # secondes


def _get_resources_cached():
    now = time.time()
    with _cache_lock:
        if _resources_cache["data"] is None or (now - _resources_cache["ts"]) > _CACHE_TTL:
            raw = client.get_resources()
            stock = {}
            if isinstance(raw, list):
                for r in raw:
                    stock[r.get("type", r.get("resourceType", "?"))] = r.get("quantity", r.get("amount", 0))
            elif isinstance(raw, dict):
                stock = raw
            _resources_cache["data"] = stock
            _resources_cache["ts"]   = now
        return dict(_resources_cache["data"])


def _get_player_cached():
    now = time.time()
    with _cache_lock:
        if _player_cache["data"] is None or (now - _player_cache["ts"]) > _CACHE_TTL:
            player = client.get_player_details()
            _player_cache["data"] = player
            _player_cache["ts"]   = now
            # Met à jour le cache énergie aussi
            if "energy" in player and player["energy"] is not None:
                _energy_cache["energy"] = player["energy"]
            if "maxEnergy" in player and player["maxEnergy"] is not None:
                _energy_cache["maxEnergy"] = player["maxEnergy"]
        return dict(_player_cache["data"])


def _invalidate_caches():
    with _cache_lock:
        _resources_cache["ts"] = 0
        _player_cache["ts"]    = 0


# ── Bot auto-explore ────────────────────────────────────────────────────────────
_auto_state = {
    "running": False,
    "thread":  None,
    "log":     [],
}


def _auto_log(msg):
    _auto_state["log"].append(msg)
    if len(_auto_state["log"]) > 100:
        _auto_state["log"] = _auto_state["log"][-100:]
    print(f"[AUTO] {msg}")


def _is_navigable(all_cells, x, y):
    if (x, y) not in all_cells:
        return True  # brouillard = navigable
    t = all_cells[(x, y)].get("type", "")
    return t in ("SEA", "OCEAN", "SAND", "PORT", "")


def _get_island_positions(all_cells):
    return [(x, y) for (x, y), c in all_cells.items() if c.get("type") == "SAND"]


def _bfs_nearest(all_cells, sx, sy, target_type="UNKNOWN", max_dist=80):
    from collections import deque
    import random
    island_pos = set(_get_island_positions(all_cells)) if target_type == "ISLAND" else None
    queue   = deque([(sx, sy, 0)])
    visited = {(sx, sy)}
    while queue:
        cx, cy, dist = queue.popleft()
        if dist > max_dist:
            continue
        if target_type == "UNKNOWN" and (cx, cy) not in all_cells:
            return cx, cy, dist
        if target_type == "ISLAND" and island_pos and (cx, cy) in island_pos:
            return cx, cy, dist
        dirs = [(0,-1),(0,1),(1,0),(-1,0),(-1,-1),(1,-1),(-1,1),(1,1)]
        if target_type == "UNKNOWN":
            random.shuffle(dirs)
        for dx, dy in dirs:
            nx, ny = cx + dx, cy + dy
            if (nx, ny) not in visited and _is_navigable(all_cells, nx, ny):
                visited.add((nx, ny))
                queue.append((nx, ny, dist + 1))
    return None, None, 999


def _bfs_next_step(all_cells, sx, sy, tx, ty):
    from collections import deque
    if sx == tx and sy == ty:
        return "E"
    dirs = {"N":(0,-1),"S":(0,1),"E":(1,0),"W":(-1,0),
            "NE":(1,-1),"NW":(-1,-1),"SE":(1,1),"SW":(-1,1)}
    queue   = deque([((sx, sy), [])])
    visited = {(sx, sy)}
    while queue:
        (cx, cy), path = queue.popleft()
        if cx == tx and cy == ty:
            return path[0] if path else "E"
        for name, (dx, dy) in dirs.items():
            nx, ny = cx + dx, cy + dy
            if (nx, ny) not in visited and _is_navigable(all_cells, nx, ny):
                visited.add((nx, ny))
                queue.append(((nx, ny), path + [name]))
    return "E"


def _sync_map_get():
    try:
        r = requests.get(MAP_SYNC_URL, timeout=3)
        if r.status_code == 200:
            d = r.json()
            raw = d.get("all_cells", {})
            cells = {}
            for k, v in raw.items():
                try:
                    x, y = map(int, k.split(","))
                    cells[(x, y)] = v
                except Exception:
                    pass
            sp = d.get("ship_position")
            return cells, sp
    except Exception:
        pass
    return {}, None


def _sync_map_push(cells_dict, move_res):
    try:
        r = requests.get(MAP_SYNC_URL, timeout=2)
        map_data = r.json() if r.status_code == 200 else {"all_cells": {}}
    except Exception:
        map_data = {"all_cells": {}}
    raw = map_data.get("all_cells", {})
    pos = move_res.get("position")
    if pos:
        key    = f"{pos['x']},{pos['y']}"
        merged = {**raw.get(key, {}), **pos}
        merged.pop("ships", None)
        if merged.get("type") == "SAND":
            merged["visited"] = True
        raw[key] = merged
        map_data["ship_position"] = [pos["x"], pos["y"]]
        map_data["current_cell"]  = pos
    for cell in move_res.get("discoveredCells", []):
        key    = f"{cell['x']},{cell['y']}"
        merged = {**raw.get(key, {}), **cell}
        merged.pop("ships", None)
        if merged.get("type") == "SAND":
            merged["visited"] = True
        raw[key] = merged
    map_data["all_cells"] = raw
    try:
        requests.post(MAP_SYNC_URL, json=map_data, timeout=2)
    except Exception:
        pass


def _auto_explore_loop(margin: int = 8):
    _auto_log("🚀 Démarrage exploration automatique")
    all_cells, ship_pos = _sync_map_get()

    while _auto_state["running"]:
        if ship_pos is None:
            _auto_log("❌ Position inconnue, arrêt")
            break

        sp = ship_pos
        cx = sp[0] if isinstance(sp, list) else sp.get("x", 0)
        cy = sp[1] if isinstance(sp, list) else sp.get("y", 0)
        energy = _energy_cache.get("energy") or 999

        # Distance de retour à l'île la plus proche
        ix, iy, dist_back = _bfs_nearest(all_cells, cx, cy, target_type="ISLAND", max_dist=120)
        if ix is None:
            dist_back = 50

        # Choisir la cible
        if energy <= dist_back + margin:
            if ix is None:
                _auto_log("⚠️ Aucune île connue, direction Est par défaut")
                tx, ty = cx + 5, cy
            else:
                _auto_log(f"⚠️ SURVIE → île ({ix},{iy}) dist={dist_back} énergie={energy}")
                tx, ty = ix, iy
        else:
            nx, ny, dist_fog = _bfs_nearest(all_cells, cx, cy, target_type="UNKNOWN", max_dist=80)
            if nx is None:
                _auto_log("🗺️ Plus de brouillard accessible, arrêt")
                break
            tx, ty = nx, ny
            _auto_log(f"🔎 EXPLORATION ({tx},{ty}) fog={dist_fog} énergie={energy} retour~{dist_back}")

        direction = _bfs_next_step(all_cells, cx, cy, tx, ty)

        # Cooldown 5.2s entre moves (limite serveur)
        for _ in range(52):
            if not _auto_state["running"]:
                break
            time.sleep(0.1)

        if not _auto_state["running"]:
            break

        try:
            res = client.move(direction)
        except Exception as e:
            _auto_log(f"❌ Move error: {e}")
            time.sleep(10)
            continue

        new_energy = res.get("energy")
        if new_energy is not None:
            _energy_cache["energy"]    = new_energy
            _energy_cache["maxEnergy"] = res.get("maxEnergy")

        pos = res.get("position")
        if pos:
            ship_pos = [pos["x"], pos["y"]]
            cell_data = {k: v for k, v in pos.items() if k != "ships"}
            if cell_data.get("type") == "SAND":
                cell_data["visited"] = True
            all_cells[(pos["x"], pos["y"])] = cell_data
        for cell in res.get("discoveredCells", []):
            cd = {k: v for k, v in cell.items() if k != "ships"}
            if cd.get("type") == "SAND":
                cd["visited"] = True
            all_cells[(cell["x"], cell["y"])] = cd

        _sync_map_push(all_cells, res)
        _invalidate_caches()

        if pos:
            _auto_log(f"📍 ({pos['x']},{pos['y']}) →{direction} ⚡{new_energy} retour~{dist_back}")

    _auto_state["running"] = False
    _auto_log("🏁 Bot arrêté")


# ── HTML ────────────────────────────────────────────────────────────────────────
HTML_PAGE = (r"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>3026 Dashboard</title>
<style>
  :root{--bg:#0f1923;--card:#1a2736;--border:#2a3f54;--text:#e0e6ed;--muted:#7a8fa0;--accent:#4fc3f7;--green:#66bb6a;--red:#ef5350;--orange:#ffa726;}
  *{margin:0;padding:0;box-sizing:border-box;}
  body{font-family:'Segoe UI',system-ui,sans-serif;background:var(--bg);color:var(--text);min-height:100vh;padding:24px;}
  header{text-align:center;margin-bottom:28px;}
  header h1{font-size:2rem;color:var(--accent);}
  .player-bar{display:flex;justify-content:center;gap:16px;margin-bottom:24px;flex-wrap:wrap;}
  .player-stat{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:12px 20px;font-size:1rem;}
  .player-stat span{color:var(--accent);font-weight:700;}
  .energy-bar{height:6px;border-radius:3px;background:var(--border);margin-top:6px;overflow:hidden;}
  .energy-fill{height:100%;border-radius:3px;transition:width .4s;}
  h2{font-size:1.1rem;margin-bottom:12px;color:var(--muted);text-transform:uppercase;letter-spacing:1px;}
  .section{margin-bottom:32px;}
  .resources-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;}
  .res-card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:16px;}
  .res-card .top{display:flex;align-items:center;gap:8px;margin-bottom:8px;}
  .res-card .icon{font-size:1.6rem;}.res-card .name{font-size:.95rem;font-weight:600;}
  .res-card .qty{font-size:2rem;font-weight:700;color:var(--accent);}
  .res-card .market-info{margin-top:8px;padding-top:8px;border-top:1px solid var(--border);font-size:.82rem;color:var(--muted);}
  .res-card .price{font-size:1rem;font-weight:700;color:var(--green);}
  /* MAP */
  .map-controls{display:flex;gap:8px;align-items:center;margin-bottom:8px;flex-wrap:wrap;}
  .map-controls button{padding:5px 12px;border:1px solid var(--border);border-radius:6px;background:var(--card);color:var(--text);font-size:.95rem;font-weight:700;cursor:pointer;}
  .map-controls button:hover{background:var(--border);}
  .zoom-level{font-size:.82rem;color:var(--muted);min-width:44px;text-align:center;}
  .map-viewport{width:100%;height:580px;background:var(--card);border:1px solid var(--border);border-radius:12px;overflow:hidden;position:relative;cursor:grab;}
  .map-viewport:active{cursor:grabbing;}
  #map-canvas{position:absolute;top:0;left:0;image-rendering:pixelated;}
  .map-legend{display:flex;gap:12px;flex-wrap:wrap;margin-top:8px;font-size:.8rem;color:var(--muted);}
  .map-legend .item{display:flex;align-items:center;gap:4px;}
  .map-legend .swatch{width:12px;height:12px;border-radius:2px;display:inline-block;}
  .map-stats{font-size:.8rem;color:var(--muted);margin-top:4px;}
  .move-row{display:flex;gap:8px;align-items:center;}
  .move-input{flex:1;padding:9px 12px;border:1px solid var(--border);border-radius:8px;background:var(--card);color:var(--text);font-size:.95rem;outline:none;}
  .move-input:focus{border-color:var(--accent);}
  .move-input::placeholder{color:var(--muted);}
  .move-send{padding:9px 16px;border:none;border-radius:8px;background:var(--accent);color:var(--bg);font-weight:700;cursor:pointer;}
  .move-send:disabled{opacity:.4;cursor:default;}
  .move-feedback{padding:7px 12px;border-radius:8px;font-size:.88rem;min-height:34px;display:flex;align-items:center;margin-top:6px;}
  .move-feedback.ok{background:rgba(102,187,106,.1);color:var(--green);}
  .move-feedback.err{background:rgba(239,83,80,.1);color:var(--red);}
  .move-feedback.idle{background:rgba(255,255,255,.03);color:var(--muted);}
  /* BOT */
  .bot-panel{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:16px;}
  .bot-controls{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:10px;}
  .bot-log{background:rgba(0,0,0,.3);border-radius:8px;padding:10px;font-size:.8rem;font-family:monospace;color:var(--muted);max-height:140px;overflow-y:auto;}
  .bot-log .entry{padding:2px 0;}
  /* TRADE */
  table{width:100%;border-collapse:collapse;background:var(--card);border-radius:12px;overflow:hidden;}
  th{background:var(--border);text-align:left;padding:10px 14px;font-weight:600;font-size:.8rem;text-transform:uppercase;letter-spacing:.5px;color:var(--muted);}
  td{padding:9px 14px;border-bottom:1px solid var(--border);}
  tr:last-child td{border-bottom:none;}
  tr.ours{background:rgba(79,195,247,.06);}
  .tag{display:inline-block;padding:2px 7px;border-radius:4px;font-size:.76rem;font-weight:600;}
  .tag-feronium{background:rgba(160,160,160,.2);color:#ccc;}
  .tag-boisium{background:rgba(139,69,19,.2);color:#cd853f;}
  .tag-charbonium{background:rgba(80,80,80,.3);color:#aaa;}
  .tag-nous{background:rgba(79,195,247,.15);color:var(--accent);}
  .sell-form{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:16px;margin-bottom:10px;display:flex;gap:10px;align-items:flex-end;flex-wrap:wrap;}
  .sell-form .field{display:flex;flex-direction:column;gap:4px;}
  .sell-form label{font-size:.76rem;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;}
  .sell-form select,.sell-form input{padding:7px 10px;border:1px solid var(--border);border-radius:6px;background:var(--bg);color:var(--text);font-size:.9rem;}
  .sell-form select:focus,.sell-form input:focus{border-color:var(--accent);outline:none;}
  .btn{padding:7px 14px;border:none;border-radius:6px;font-weight:600;font-size:.82rem;cursor:pointer;transition:opacity .12s;}
  .btn:hover{opacity:.85;}.btn:disabled{opacity:.4;cursor:default;}
  .btn-sell{background:var(--orange);color:var(--bg);}
  .btn-buy{background:var(--green);color:var(--bg);}
  .btn-delete{background:var(--red);color:#fff;}
  .btn-sm{padding:3px 9px;font-size:.76rem;}
  .btn-green{background:var(--green);color:var(--bg);}
  .btn-red{background:var(--red);color:#fff;}
  .trade-feedback{font-size:.82rem;min-height:20px;margin-top:6px;}
  .trade-feedback.ok{color:var(--green);}.trade-feedback.err{color:var(--red);}
  .upgrade-card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:18px;}
  .upgrade-card .ship-name{font-size:1.2rem;font-weight:700;color:var(--accent);margin-bottom:12px;}
  .upgrade-costs{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;}
  .cost-item{background:rgba(255,255,255,.03);border:1px solid var(--border);border-radius:8px;padding:10px;}
  .cost-item .cost-label{font-size:.8rem;color:var(--muted);margin-bottom:4px;}
  .cost-need{font-size:1.3rem;font-weight:700;}
  .cost-ok{color:var(--green);}.cost-missing{color:var(--red);}
  .error-banner{background:rgba(239,83,80,.15);border:1px solid var(--red);border-radius:8px;padding:9px 12px;color:var(--red);margin-bottom:12px;display:none;}
</style>
</head>
<body>
<header><h1>⚓ 3026 Dashboard</h1></header>
<div id="error-banner" class="error-banner"></div>
<div class="player-bar" id="player-bar"></div>

<div class="section">
  <h2>🗺️ Map</h2>
  <div class="map-controls">
    <button id="zoom-out">−</button>
    <span class="zoom-level" id="zoom-level">×10</span>
    <button id="zoom-in">+</button>
    <button id="zoom-reset">Reset</button>
    <button id="center-ship">🚢 Centrer</button>
  </div>
  <div class="map-viewport" id="map-viewport"><canvas id="map-canvas"></canvas></div>
  <div style="display:flex;gap:20px;flex-wrap:wrap;margin-top:8px">
    <div class="map-legend" id="map-legend"></div>
    <div class="map-stats"  id="map-stats"></div>
  </div>
  <div style="margin-top:12px">
    <div class="move-row">
      <input class="move-input" id="move-input" type="text" placeholder="z q s d  |  a e w c" autocomplete="off"/>
      <button class="move-send" id="move-send">Envoyer</button>
    </div>
    <div class="move-feedback idle" id="move-feedback">En attente...</div>
    <button id="btn-pay-tax" class="btn btn-sell" style="margin:10px 0 0 0">💸 Payer la taxe</button>
  </div>
</div>

<div class="section">
  <h2>🤖 Bot Exploration Auto</h2>
  <div class="bot-panel">
    <div class="bot-controls">
      <button class="btn btn-green" id="auto-start-btn">▶ Lancer</button>
      <button class="btn btn-red"   id="auto-stop-btn" disabled>⏹ Arrêter</button>
      <span id="auto-status" style="font-size:.82rem;color:var(--muted)">Inactif</span>
      <label style="font-size:.8rem;color:var(--muted);margin-left:10px">
        Marge énergie :
        <input id="auto-margin" type="number" min="3" max="30" value="8"
          style="width:55px;padding:3px 7px;border:1px solid var(--border);border-radius:4px;background:var(--bg);color:var(--text)">
      </label>
    </div>
    <div class="bot-log" id="bot-log"><div class="entry" style="color:var(--muted)">Logs ici...</div></div>
  </div>
</div>

<div class="section">
  <h2>📦 Stock de ressources</h2>
  <div class="resources-grid" id="resources-grid">
    <div class="res-card"><div class="qty">...</div></div>
  </div>
</div>

<div class="section">
  <h2>🚢 Amélioration du bateau</h2>
  <div class="upgrade-card" id="ship-upgrade"><div style="color:var(--muted)">Chargement...</div></div>
</div>

<div class="section">
  <h2>💰 Vendre une ressource</h2>
  <div class="sell-form">
    <div class="field"><label>Ressource</label>
      <select id="sell-resource">
        <option value="FERONIUM">Feronium</option>
        <option value="BOISIUM">Boisium</option>
        <option value="CHARBONIUM">Charbonium</option>
      </select>
    </div>
    <div class="field"><label>Quantité</label><input id="sell-qty" type="number" min="1" value="1" style="width:85px"></div>
    <div class="field"><label>Prix/u</label><input id="sell-price" type="number" min="1" value="1" style="width:85px"></div>
    <button class="btn btn-sell" id="sell-btn">Mettre en vente</button>
  </div>
  <div class="trade-feedback" id="sell-feedback"></div>
</div>

<div class="section">
  <h2>🏪 Offres du marché</h2>
  <table>
    <thead><tr><th>Ressource</th><th>Vendeur</th><th>Qté</th><th>Prix/u</th><th>Total</th><th>Action</th></tr></thead>
    <tbody id="market-body"><tr><td colspan="6" style="text-align:center;color:var(--muted)">Chargement...</td></tr></tbody>
  </table>
</div>

<script>
const TEAM = "TEAM_NAME_PLACEHOLDER";
const RESOURCE_ORDER = ["FERONIUM","BOISIUM","CHARBONIUM"];
const ICONS  = {FERONIUM:"⛏️",BOISIUM:"🪵",CHARBONIUM:"🔥"};
const LABELS = {FERONIUM:"Feronium",BOISIUM:"Boisium",CHARBONIUM:"Charbonium"};

function showError(msg){const el=document.getElementById("error-banner");el.textContent=msg;el.style.display=msg?"block":"none";}
async function fetchJSON(url){const r=await fetch(url);if(!r.ok)throw new Error("HTTP "+r.status);return r.json();}

function cheapestByResource(offers){
  const best={};
  for(const o of offers){const rt=o.resourceType,p=o.pricePerResource;if(p>0&&o.quantityIn>0&&(!best[rt]||p<best[rt]))best[rt]=p;}
  return best;
}

let _lastResources={};

async function refresh(){
  try{
    const [data, player, ship] = await Promise.all([
      fetchJSON("/api/data"),
      fetchJSON("/api/player"),
      fetchJSON("/api/ship")
    ]);
    showError("");
    const e = player.energy, me = player.maxEnergy;
    const ePct = (e != null && me > 0) ? Math.round(e / me * 100) : null;
    const eCol = ePct != null ? (ePct < 25 ? "var(--red)" : ePct < 50 ? "var(--orange)" : "var(--accent)") : "var(--accent)";
    document.getElementById("player-bar").innerHTML = `
      <div class="player-stat">💰 Or : <span>${player.money ?? "?"}</span></div>
      <div class="player-stat">📊 Quotient : <span>${player.quotient ?? "?"}</span></div>
      <div class="player-stat">⚡ Énergie : <span style="color:${eCol}">${e ?? "?"}</span>
        ${ePct != null ? `<div class="energy-bar"><div class="energy-fill" style="width:${ePct}%;background:${eCol}"></div></div>` : ""}</div>`;
    const resources = data.resources || {};
    _lastResources = resources;
    const offers = data.offers || [];
    const cheapest = cheapestByResource(offers);
    const grid = document.getElementById("resources-grid");
    grid.innerHTML = "";
    const missingDetail = (ship && ship.missingResourcesDetail) ? ship.missingResourcesDetail : {};
    for (const rt of RESOURCE_ORDER) {
      const qty = resources[rt] ?? 0, cp = cheapest[rt];
      const manque = missingDetail[rt] ?? 0;
      const c = document.createElement("div");
      c.className = "res-card";
      c.innerHTML = `<div class="top"><div class="icon">${ICONS[rt]}</div><div class="name">${LABELS[rt]}</div></div>
        <div class="qty">${qty.toLocaleString("fr-FR")}</div>
        <div class="market-info">Marché : ${cp ? `<span class="price">${cp} OR/u</span>` : `<span style="font-style:italic">aucune offre</span>`}</div>
        ${manque > 0 ? `<div style="color:var(--red);font-size:.95em;margin-top:6px">Manque : ${manque.toLocaleString("fr-FR")}</div>` : ""}`;
      grid.appendChild(c);
    }
    const tbody=document.getElementById("market-body");
    if(!offers.length){tbody.innerHTML=`<tr><td colspan="6" style="text-align:center;color:var(--muted)">Marché vide.</td></tr>`;}
    else{
      const sorted=[...offers].sort((a,b)=>{
        const aO=(a.owner?.name===TEAM)?0:1,bO=(b.owner?.name===TEAM)?0:1;
        if(aO!==bO)return aO-bO;
        if(a.resourceType!==b.resourceType)return a.resourceType.localeCompare(b.resourceType);
        return a.pricePerResource-b.pricePerResource;
      });
      tbody.innerHTML=sorted.map(o=>{
        const isOurs=o.owner?.name===TEAM,rt=o.resourceType;
        const action=isOurs
          ?`<button class="btn btn-delete btn-sm" onclick="deleteOffer('${o.id}')">Supprimer</button>`
          :`<button class="btn btn-buy btn-sm" onclick="buyOffer('${o.id}',${o.quantityIn},'${rt}')">Acheter</button>`;
        return`<tr class="${isOurs?"ours":""}"><td><span class="tag tag-${rt.toLowerCase()}">${LABELS[rt]||rt}</span></td>
          <td>${o.owner?.name||"?"}${isOurs?` <span class="tag tag-nous">NOUS</span>`:""}</td>
          <td>${o.quantityIn?.toLocaleString("fr-FR")}</td><td>${o.pricePerResource} OR</td>
          <td>${(o.quantityIn*o.pricePerResource).toLocaleString("fr-FR")} OR</td><td>${action}</td></tr>`;
      }).join("");
    }
    try{
      const ship=await fetchJSON("/api/ship");
      const el=document.getElementById("ship-upgrade");
      if(ship.error){el.innerHTML=`<div style="color:var(--muted)">${ship.error}</div>`;}
      else{
        const li=ship.level||ship,id=li.id??"?",cost=ship.costResources||{};
        let ch="";
        for(const rt of RESOURCE_ORDER){
          const need=cost[rt]||0;if(!need)continue;
          const have=resources[rt]??0,ok=have>=need;
          ch+=`<div class="cost-item"><div class="cost-label">${ICONS[rt]} ${LABELS[rt]}</div>
            <span class="cost-need ${ok?"cost-ok":"cost-missing"}">${need.toLocaleString("fr-FR")}</span>
            <span style="font-size:.78rem;color:var(--muted)"> / ${have.toLocaleString("fr-FR")}</span></div>`;
        }
        el.innerHTML=`<div class="ship-name">Niveau suivant : ${id}</div><div class="upgrade-costs">${ch||'<span style="color:var(--muted)">Aucun coût</span>'}</div>`;
      }
    }catch(e){}
  }catch(e){showError("Erreur : "+e.message);}
}

/* ─── MAP ──────────────────────────────────────────────────────── */
let cellSize=10,CELL_SIZE_DEFAULT=10;
const CS_MIN=2,CS_MAX=40;
let lastMapData=null,panX=0,panY=0,isPanning=false,panStartX=0,panStartY=0;
const ZONE_COLORS=["#1a3a5c","#1a4a4a","#3a1a4a","#1a3a1a","#4a1a1a"];
const ZONE_BRIGHT=["#2980b9","#16a085","#8e44ad","#27ae60","#c0392b"];

function clampPan(){
  const vp=document.getElementById("map-viewport"),canvas=document.getElementById("map-canvas");
  if(!vp||!canvas)return;
  const vpW=vp.clientWidth,vpH=vp.clientHeight,cW=canvas.width,cH=canvas.height;
  if(cW<=vpW){panX=Math.max(0,Math.min(panX,vpW-cW));}
  else{panX=Math.max(vpW-cW,Math.min(panX,0));}
  if(cH<=vpH){panY=Math.max(0,Math.min(panY,vpH-cH));}
  else{panY=Math.max(vpH-cH,Math.min(panY,0));}
}
function applyPan(){const c=document.getElementById("map-canvas");if(c)c.style.transform=`translate(${panX}px,${panY}px)`;}

function renderMap(mapData){
  if(mapData)lastMapData=mapData;else mapData=lastMapData;
  const canvas=document.getElementById("map-canvas");
  if(!canvas||!mapData)return;
  const ctx=canvas.getContext("2d");
  const cells=mapData.all_cells||{},shipPos=mapData.ship_position;
  const keys=Object.keys(cells);
  if(!keys.length){canvas.width=300;canvas.height=40;ctx.fillStyle="#7a8fa0";ctx.font="14px sans-serif";ctx.fillText("Aucune case découverte.",10,25);return;}
  const coords=keys.map(k=>{const[x,y]=k.split(",").map(Number);return{x,y,data:cells[k]};});
  const xs=coords.map(c=>c.x),ys=coords.map(c=>c.y);
  const minX=Math.min(...xs),maxX=Math.max(...xs),minY=Math.min(...ys),maxY=Math.max(...ys);
  const w=maxX-minX+1,h=maxY-minY+1;
  const vp=document.getElementById("map-viewport");
  if(!vp._locked){
    const vpW=vp.clientWidth;
    const vpH=vp.clientHeight;
    const fit=Math.max(CS_MIN,Math.min(Math.floor(vpW/w),Math.floor(vpH/h)));
    CELL_SIZE_DEFAULT=fit;cellSize=fit;updateZoomLabel();vp._locked=true;
    // Centrer sur le bateau dès le premier rendu
    if(shipPos){
      const sx=Array.isArray(shipPos)?shipPos[0]:shipPos.x;
      const sy=Array.isArray(shipPos)?shipPos[1]:shipPos.y;
      if(sx!==undefined){
        panX=vp.clientWidth/2-(sx-minX)*cellSize-cellSize/2;
        panY=vp.clientHeight/2-(sy-minY)*cellSize-cellSize/2;
      }
    }
  }
  const CS=cellSize;
  canvas.width=Math.ceil(w*CS);canvas.height=Math.ceil(h*CS);
  clampPan();applyPan();
  ctx.fillStyle="#0a1018";ctx.fillRect(0,0,canvas.width,canvas.height);
  const zonesFound=new Set();
  for(const c of coords){
    const px=(c.x-minX)*CS,py=(c.y-minY)*CS;
    const type=c.data.type||"SEA",zone=c.data.zone||1;
    zonesFound.add(zone);
    if(type==="SAND"){
      // Visited islands in green, unvisited in yellow (from file 1)
      ctx.fillStyle=c.data.visited?"#27ae60":"#f1c40f";
    } else if(type==="ROCKS"){
      ctx.fillStyle="#7f8c8d";
    } else {
      ctx.fillStyle=ZONE_COLORS[(zone-1)%ZONE_COLORS.length];
    }
    ctx.fillRect(px,py,CS,CS);
    if(CS>=5){ctx.strokeStyle="rgba(0,0,0,0.18)";ctx.strokeRect(px,py,CS,CS);}
  }
  if(shipPos){
    const sx=Array.isArray(shipPos)?shipPos[0]:shipPos.x;
    const sy=Array.isArray(shipPos)?shipPos[1]:shipPos.y;
    if(sx!==undefined){
      const px=(sx-minX)*CS,py=(sy-minY)*CS,cx2=px+CS/2,cy2=py+CS/2;
      ctx.beginPath();ctx.arc(cx2,cy2,Math.max(CS*1.2,4),0,Math.PI*2);ctx.fillStyle="#e74c3c";ctx.fill();
      ctx.beginPath();ctx.arc(cx2,cy2,Math.max(CS*.55,2),0,Math.PI*2);ctx.fillStyle="#fff";ctx.fill();
    }
  }
  let leg=`<span class="item"><span class="swatch" style="background:#27ae60"></span>Île visitée</span>
    <span class="item"><span class="swatch" style="background:#f1c40f"></span>Île non visitée</span>
    <span class="item"><span class="swatch" style="background:#7f8c8d"></span>Rochers</span>
    <span class="item"><span class="swatch" style="background:#e74c3c;border-radius:50%"></span>Bateau</span>`;
  for(const z of[...zonesFound].sort())leg+=`<span class="item"><span class="swatch" style="background:${ZONE_BRIGHT[(z-1)%ZONE_BRIGHT.length]}"></span>Zone ${z}</span>`;
  document.getElementById("map-legend").innerHTML=leg;
  let posText="";
  if(shipPos){const spx=Array.isArray(shipPos)?shipPos[0]:shipPos.x,spy=Array.isArray(shipPos)?shipPos[1]:shipPos.y;if(spx!==undefined)posText=` | Pos:(${spx},${spy})`;}
  document.getElementById("map-stats").textContent=`${keys.length} cases | ${w}×${h}${posText}`;
}

async function refreshMap(){try{renderMap(await fetchJSON("/api/map"));}catch(e){}}

function centerOnShip(){
  const data=lastMapData;if(!data?.ship_position)return;
  const sp=data.ship_position,sx=Array.isArray(sp)?sp[0]:sp.x,sy=Array.isArray(sp)?sp[1]:sp.y;
  if(sx===undefined)return;
  const keys=Object.keys(data.all_cells||{});if(!keys.length)return;
  const allX=keys.map(k=>+k.split(",")[0]),allY=keys.map(k=>+k.split(",")[1]);
  const minX=Math.min(...allX),minY=Math.min(...allY);
  const vp=document.getElementById("map-viewport");
  panX=vp.clientWidth/2-(sx-minX)*cellSize-cellSize/2;
  panY=vp.clientHeight/2-(sy-minY)*cellSize-cellSize/2;
  clampPan();applyPan();
}

function updateZoomLabel(){document.getElementById("zoom-level").textContent="×"+Math.round(cellSize);}
function zoomIn(){if(cellSize<CS_MAX){cellSize=Math.min(CS_MAX,cellSize+1);updateZoomLabel();renderMap();}}
function zoomOut(){if(cellSize>CS_MIN){cellSize=Math.max(CS_MIN,cellSize-1);updateZoomLabel();renderMap();}}
function zoomReset(){const vp=document.getElementById("map-viewport");vp._locked=false;cellSize=CELL_SIZE_DEFAULT;panX=0;panY=0;updateZoomLabel();renderMap();}

document.getElementById("zoom-in").addEventListener("click",zoomIn);
document.getElementById("zoom-out").addEventListener("click",zoomOut);
document.getElementById("zoom-reset").addEventListener("click",zoomReset);
document.getElementById("center-ship").addEventListener("click",centerOnShip);

// Scroll wheel to zoom, centered on cursor
document.getElementById("map-viewport").addEventListener("wheel",e=>{
  e.preventDefault();
  const delta=e.deltaY<0?1:-1;
  const newCS=Math.max(CS_MIN,Math.min(CS_MAX,cellSize+delta));
  if(newCS===cellSize)return;
  const vp=document.getElementById("map-viewport"),rect=vp.getBoundingClientRect();
  const mx=e.clientX-rect.left,my=e.clientY-rect.top;
  panX=mx-(mx-panX)*newCS/cellSize;
  panY=my-(my-panY)*newCS/cellSize;
  cellSize=newCS;updateZoomLabel();clampPan();renderMap();
},{passive:false});

// Drag to pan
const mapVP=document.getElementById("map-viewport");
mapVP.addEventListener("mousedown",e=>{
  if(e.target.tagName==="BUTTON")return;
  isPanning=true;panStartX=e.clientX-panX;panStartY=e.clientY-panY;e.preventDefault();
});
window.addEventListener("mousemove",e=>{if(!isPanning)return;panX=e.clientX-panStartX;panY=e.clientY-panStartY;clampPan();applyPan();});
window.addEventListener("mouseup",()=>{isPanning=false;});
// Touch
mapVP.addEventListener("touchstart",e=>{if(e.touches.length===1){isPanning=true;panStartX=e.touches[0].clientX-panX;panStartY=e.touches[0].clientY-panY;}},{passive:true});
window.addEventListener("touchmove",e=>{if(!isPanning||e.touches.length!==1)return;panX=e.touches[0].clientX-panStartX;panY=e.touches[0].clientY-panStartY;clampPan();applyPan();},{passive:true});
window.addEventListener("touchend",()=>{isPanning=false;});

/* ─── MOVEMENT ─────────────────────────────────────────────────── */
const KEY_TO_DIR={z:"N",s:"S",d:"E",q:"W",a:"NW",e:"NE",w:"SW",c:"SE"};
const DIR_LABELS={N:"Nord",S:"Sud",E:"Est",W:"Ouest",NW:"Nord-Ouest",NE:"Nord-Est",SW:"Sud-Ouest",SE:"Sud-Est"};
let moving=false;

async function doMove(dir){
  if(moving)return;moving=true;
  const fb=document.getElementById("move-feedback"),inp=document.getElementById("move-input"),btn=document.getElementById("move-send");
  fb.className="move-feedback idle";fb.textContent=`${DIR_LABELS[dir]||dir}...`;btn.disabled=true;
  try{
    const r=await fetch("/api/move",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({direction:dir})});
    const data=await r.json();
    if(data.error){fb.className="move-feedback err";fb.textContent=data.error;}
    else{
      const pos=data.position||{};
      fb.className="move-feedback ok";
      fb.textContent=`✓ (${pos.x},${pos.y}) | ⚡ ${data.energy??"?"}/${data.maxEnergy??"?"}`;
      refreshMap();refresh();
    }
  }catch(e){fb.className="move-feedback err";fb.textContent="Erreur : "+e.message;}
  btn.disabled=false;inp.value="";inp.focus();moving=false;
}

function submitMove(){const val=document.getElementById("move-input").value.trim().toLowerCase();if(!val)return;doMove(KEY_TO_DIR[val]||val.toUpperCase());}
document.getElementById("move-send").addEventListener("click",submitMove);
document.getElementById("move-input").addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();submitMove();}});
document.addEventListener("keydown",e=>{
  const active=document.activeElement;
  if(active&&(active.tagName==="INPUT"||active.tagName==="SELECT"||active.tagName==="TEXTAREA"))return;
  const dir=KEY_TO_DIR[e.key.toLowerCase()];
  if(dir){e.preventDefault();doMove(dir);}
});

/* ─── PAY TAX ───────────────────────────────────────────────────── */
document.getElementById("btn-pay-tax").addEventListener("click", async () => {
  const btn = document.getElementById("btn-pay-tax");
  btn.disabled = true;
  try {
    const r = await fetch("/api/pay-tax", {method: "POST"});
    const data = await r.json();
    if (data.error) { alert("❌ " + data.error); }
    else { alert("✅ Taxe payée !"); refresh(); }
  } catch(e) { alert("Erreur: " + e.message); }
  btn.disabled = false;
});

/* ─── BOT AUTO ──────────────────────────────────────────────────── */
let botPoll=null;
async function startBot(){
  const margin=parseInt(document.getElementById("auto-margin").value)||8;
  const r=await fetch("/api/auto/start",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({margin})});
  const d=await r.json();
  if(d.error){alert("❌ "+d.error);return;}
  document.getElementById("auto-start-btn").disabled=true;
  document.getElementById("auto-stop-btn").disabled=false;
  document.getElementById("auto-status").textContent="🟢 Bot actif";
  document.getElementById("auto-status").style.color="var(--green)";
  startBotPoll();
}
async function stopBot(){
  await fetch("/api/auto/stop",{method:"POST"});
  document.getElementById("auto-stop-btn").disabled=true;
  document.getElementById("auto-status").textContent="⏳ Arrêt...";
  document.getElementById("auto-status").style.color="var(--orange)";
}
function startBotPoll(){
  if(botPoll)clearInterval(botPoll);
  botPoll=setInterval(async()=>{
    try{
      const d=await fetchJSON("/api/auto/status");
      const logEl=document.getElementById("bot-log");
      if(d.log&&d.log.length)logEl.innerHTML=d.log.slice().reverse().map(l=>`<div class="entry">${l}</div>`).join("");
      if(!d.running){
        clearInterval(botPoll);
        document.getElementById("auto-start-btn").disabled=false;
        document.getElementById("auto-stop-btn").disabled=true;
        document.getElementById("auto-status").textContent="Bot arrêté";
        document.getElementById("auto-status").style.color="var(--muted)";
        refresh();refreshMap();
      }
    }catch(e){}
  },3000);
}
document.getElementById("auto-start-btn").addEventListener("click",startBot);
document.getElementById("auto-stop-btn").addEventListener("click",stopBot);

/* ─── SELL ─────────────────────────────────────────────────────── */
document.getElementById("sell-btn").addEventListener("click",async()=>{
  const fb=document.getElementById("sell-feedback"),btn=document.getElementById("sell-btn");
  const rt=document.getElementById("sell-resource").value;
  const qty=parseInt(document.getElementById("sell-qty").value);
  const price=parseInt(document.getElementById("sell-price").value);
  if(!qty||qty<1||!price||price<1){fb.className="trade-feedback err";fb.textContent="Quantité et prix >= 1";return;}
  btn.disabled=true;fb.className="trade-feedback";fb.textContent="Mise en vente...";
  try{
    const r=await fetch("/api/sell",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({resourceType:rt,quantity:qty,price:price})});
    const data=await r.json();
    if(data.error){fb.className="trade-feedback err";fb.textContent=data.error;}
    else{fb.className="trade-feedback ok";fb.textContent=`✅ ${qty} ${LABELS[rt]} à ${price} OR/u`;refresh();}
  }catch(e){fb.className="trade-feedback err";fb.textContent="Erreur: "+e.message;}
  btn.disabled=false;
});

/* ─── BUY ───────────────────────────────────────────────────────── */
async function buyOffer(offerId,maxQty,rt){
  const qty=prompt(`Combien de ${LABELS[rt]||rt} ? (max ${maxQty})`,maxQty);
  if(!qty)return;const n=parseInt(qty);if(!n||n<1)return;
  try{
    const r=await fetch("/api/buy",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({offerId,quantity:n})});
    const data=await r.json();
    if(data.error)alert("❌ "+data.error);else{alert("✅ Achat réussi !");refresh();}
  }catch(e){alert("Erreur: "+e.message);}
}

/* ─── DELETE ────────────────────────────────────────────────────── */
async function deleteOffer(offerId){
  if(!confirm("Supprimer cette offre ?"))return;
  try{
    const r=await fetch("/api/delete-offer",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({offerId})});
    const data=await r.json();
    if(data.error)alert("❌ "+data.error);else refresh();
  }catch(e){alert("Erreur: "+e.message);}
}

/* ─── INIT ─────────────────────────────────────────────────────── */
refresh();
refreshMap();
setInterval(refresh,5000);
setInterval(async()=>{await refreshMap();centerOnShip();},2000);
// Vérifier si bot déjà actif
(async()=>{try{const d=await fetchJSON("/api/auto/status");if(d.running){document.getElementById("auto-start-btn").disabled=true;document.getElementById("auto-stop-btn").disabled=false;document.getElementById("auto-status").textContent="🟢 Bot actif";document.getElementById("auto-status").style.color="var(--green)";startBotPoll();}}catch(e){}})();
</script>
</body>
</html>
""").replace("TEAM_NAME_PLACEHOLDER", TEAM_NAME)


class DashboardHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _json_response(self, data, status=200):
      try:
          self.send_response(status)
          self.send_header("Content-type", "application/json")
          self.send_header("Access-Control-Allow-Origin", "*")
          self.end_headers()
          body = json.dumps(data).encode("utf-8")
          self.wfile.write(body)
      except (ConnectionResetError, BrokenPipeError):
          # Le client a coupé la connexion, on ignore l'erreur silencieusement
          pass
      except Exception as e:
          print(f"Erreur réponse JSON : {e}")

    def _html_response(self, html, status=200):
        body = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            self._html_response(HTML_PAGE)

        elif self.path == "/api/data":
            try:
                self._json_response({"resources": _get_resources_cached(), "offers": broker.get_cached_offers()})
            except Exception as e:
                traceback.print_exc(); self._json_response({"error": str(e)}, 500)

        elif self.path == "/api/player":
          try:
              player = _get_player_cached()
              # Énergie depuis les infos du bateau (source principale)
              ship_energy    = player.get("ship", {}).get("availableMove")
              ship_max       = player.get("ship", {}).get("level", {}).get("maxMovement")
              # Mise à jour du cache énergie si on a des valeurs fraîches
              if ship_energy is not None:
                  _energy_cache["energy"]    = ship_energy
              if ship_max is not None:
                  _energy_cache["maxEnergy"] = ship_max
              # Toujours exposer l'énergie la plus récente connue
              player["energy"]    = _energy_cache["energy"]
              player["maxEnergy"] = _energy_cache["maxEnergy"]
              self._json_response(player)
          except Exception as e:
              traceback.print_exc(); self._json_response({"error": str(e)}, 500)

        elif self.path == "/api/ship":
          try:
            ship = client.get_ship_next_level()
            # Ajout du calcul du manque total de ressources
            resources = _get_resources_cached()
            cost = ship.get("costResources", {})
            missing = 0
            missing_detail = {}
            for rt, need in cost.items():
              have = resources.get(rt, 0)
              if have < need:
                manque = need - have
                missing += manque
                missing_detail[rt] = manque
            ship["missingResourcesTotal"] = missing
            ship["missingResourcesDetail"] = missing_detail
            self._json_response(ship)
          except Exception as e:
            self._json_response({"error": str(e)}, 200)

        elif self.path == "/api/map":
          try:
              # Ajoute timeout=2 pour ne pas bloquer le serveur
              r = requests.get(MAP_SYNC_URL, timeout=2) 
              self._json_response(r.json() if r.status_code == 200 else {"error": f"map server {r.status_code}"})
          except Exception as e:
              # Si ça timeout ou crash, on renvoie une erreur propre sans crash serveur
              self._json_response({"error": str(e)}, 502)

        elif self.path == "/api/auto/status":
            self._json_response({"running": _auto_state["running"], "log": _auto_state["log"][-30:]})

        else:
            self.send_response(404); self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        try:
            body = json.loads(self.rfile.read(length)) if length else {}
        except Exception:
            body = {}

        if self.path == "/api/move":
            try:
                direction = body.get("direction", "")
                if direction not in {"N","S","E","W","NW","NE","SW","SE"}:
                    self._json_response({"error": f"Direction invalide: {direction}"}, 400); return
                res = client.move(direction)
                if "energy" in res:
                    _energy_cache["energy"]    = res.get("energy")
                    _energy_cache["maxEnergy"] = res.get("maxEnergy")
                _invalidate_caches()
                # Sync map avec flag visited sur les cases SAND
                try:
                    map_raw  = requests.get(MAP_SYNC_URL, timeout=2)
                    map_data = map_raw.json() if map_raw.status_code == 200 else {"all_cells": {}}
                except Exception:
                    map_data = {"all_cells": {}}
                cells = map_data.get("all_cells", {})
                pos = res.get("position")
                if pos:
                    key = f"{pos['x']},{pos['y']}"
                    merged = {**cells.get(key, {}), **pos}; merged.pop("ships", None)
                    if merged.get("type") == "SAND":
                        merged["visited"] = True
                    cells[key] = merged
                    map_data["ship_position"] = [pos["x"], pos["y"]]
                    map_data["current_cell"]  = pos
                for cell in res.get("discoveredCells", []):
                    key = f"{cell['x']},{cell['y']}"
                    merged = {**cells.get(key, {}), **cell}; merged.pop("ships", None)
                    if merged.get("type") == "SAND":
                        merged["visited"] = True
                    cells[key] = merged
                map_data["all_cells"] = cells
                try: requests.post(MAP_SYNC_URL, json=map_data, timeout=2)
                except Exception: pass
                self._json_response(res)
            except Exception as e:
                traceback.print_exc(); self._json_response({"error": str(e)}, 500)

        elif self.path == "/api/pay-tax":
            try:
                res = client.pay_tax()
                _invalidate_caches()
                self._json_response(res if isinstance(res, dict) else {"ok": True})
            except Exception as e:
                traceback.print_exc(); self._json_response({"error": str(e)}, 500)

        elif self.path == "/api/sell":
            try:
                rt, qty, price = body.get("resourceType",""), int(body.get("quantity",0)), int(body.get("price",0))
                if rt not in ("FERONIUM","BOISIUM","CHARBONIUM"):
                    self._json_response({"error": f"Ressource invalide: {rt}"}, 400); return
                if qty < 1 or price < 1:
                    self._json_response({"error": "Quantité et prix >= 1"}, 400); return
                self._json_response(client.create_offer(rt, qty, price))
            except Exception as e:
                traceback.print_exc(); self._json_response({"error": str(e)}, 500)

        elif self.path == "/api/buy":
            try:
                offer_id, qty = body.get("offerId",""), int(body.get("quantity",0))
                if not offer_id or qty < 1:
                    self._json_response({"error": "offerId et quantity requis"}, 400); return
                
                res = client.buy_offer(offer_id, qty)
                
                if isinstance(res, dict) and res.get("error"):
                    self._json_response(res, 400)
                else:
                    # ─── MISE À JOUR MANUELLE DU CACHE DU BROKER ───
                    # On n'attend pas le message AMQP pour nettoyer l'affichage
                    with broker._cache_lock:
                        if offer_id in broker.offers_cache:
                            current_offer = broker.offers_cache[offer_id]
                            # On récupère la quantité actuelle (par défaut 0 si absent)
                            current_qty = int(current_offer.get("quantityIn", 0))
                            
                            new_qty = current_qty - qty
                            
                            if new_qty <= 0:
                                # Si tout est acheté, on supprime l'offre du cache
                                broker.offers_cache.pop(offer_id, None)
                            else:
                                # Sinon on met à jour la quantité restante
                                broker.offers_cache[offer_id]["quantityIn"] = new_qty

                    _invalidate_caches()
                    self._json_response({"ok": True, "purchase": res})
            except Exception as e:
                traceback.print_exc(); self._json_response({"error": str(e)}, 500)

        elif self.path == "/api/delete-offer":
          try:
            offer_id = body.get("offerId","")
            if not offer_id:
                self._json_response({"error": "offerId requis"}, 400); return
            client.delete_offer(offer_id)
            
            with broker._cache_lock:
                broker.offers_cache.pop(offer_id, None)
                
            self._json_response({"ok": True})
          except Exception as e:
            traceback.print_exc(); self._json_response({"error": str(e)}, 500)

        elif self.path == "/api/auto/start":
            try:
                if _auto_state["running"]:
                    self._json_response({"ok": True, "message": "Déjà actif"}); return
                margin = int(body.get("margin", 8))
                _auto_state["running"] = True
                _auto_state["log"]     = []
                t = threading.Thread(target=_auto_explore_loop, args=(margin,), daemon=True)
                _auto_state["thread"] = t
                t.start()
                self._json_response({"ok": True, "margin": margin})
            except Exception as e:
                traceback.print_exc(); self._json_response({"error": str(e)}, 500)

        elif self.path == "/api/auto/stop":
            _auto_state["running"] = False
            self._json_response({"ok": True})

        else:
            self.send_response(404); self.end_headers()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", PORT))
    server = http.server.HTTPServer(("", port), DashboardHandler)
    print(f"🌐 Dashboard sur http://localhost:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        _auto_state["running"] = False
        broker.stop()
        server.server_close()