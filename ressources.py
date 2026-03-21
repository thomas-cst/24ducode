import http.server
import json
import traceback
import requests
from api.client import GameClient
from config import MAP_SYNC_URL

PORT = 8888
TEAM_NAME = "CPT"

client = GameClient()

RESOURCE_LABELS = {
    "FERONIUM": {"name": "Feronium", "icon": "⛏️"},
    "BOISIUM": {"name": "Boisium", "icon": "🪵"},
    "CHARBONIUM": {"name": "Charbonium", "icon": "🔥"},
}

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Ressources</title>
<style>
  :root {
    --bg: #0f1923;
    --card: #1a2736;
    --border: #2a3f54;
    --text: #e0e6ed;
    --muted: #7a8fa0;
    --accent: #4fc3f7;
    --green: #66bb6a;
    --red: #ef5350;
    --orange: #ffa726;
  }
  * { margin:0; padding:0; box-sizing:border-box; }
  body {
    font-family: 'Segoe UI', system-ui, sans-serif;
    background: var(--bg);
    color: var(--text);
    min-height: 100vh;
    padding: 24px;
  }
  header {
    text-align: center;
    margin-bottom: 32px;
  }
  header h1 {
    font-size: 2rem;
    color: var(--accent);
    margin-bottom: 4px;
  }
  header .status {
    font-size: 0.85rem;
    color: var(--muted);
  }
  header .status .dot {
    display: inline-block;
    width: 8px; height: 8px;
    border-radius: 50%;
    background: var(--green);
    margin-right: 4px;
    animation: pulse 2s infinite;
  }
  @keyframes pulse {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.3; }
  }

  .player-bar {
    display: flex;
    justify-content: center;
    gap: 32px;
    margin-bottom: 28px;
    flex-wrap: wrap;
  }
  .player-stat {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px 24px;
    font-size: 1rem;
  }
  .player-stat span { color: var(--accent); font-weight: 700; }

  h2 {
    font-size: 1.3rem;
    margin-bottom: 16px;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: 1px;
  }

  .section { margin-bottom: 36px; }

  /* Resource cards */
  .resources-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
    gap: 16px;
  }
  .res-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 20px;
    transition: transform 0.15s;
  }
  .res-card:hover { transform: translateY(-2px); }
  .res-card .top {
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 12px;
  }
  .res-card .icon { font-size: 2rem; }
  .res-card .name { font-size: 1.1rem; font-weight: 600; }
  .res-card .qty {
    font-size: 2.4rem;
    font-weight: 700;
    color: var(--accent);
  }
  .res-card .market-info {
    margin-top: 12px;
    padding-top: 12px;
    border-top: 1px solid var(--border);
    font-size: 0.9rem;
    color: var(--muted);
  }
  .res-card .market-info .price {
    font-size: 1.2rem;
    font-weight: 700;
    color: var(--green);
  }
  .res-card .market-info .no-offer {
    color: var(--muted);
    font-style: italic;
  }

  /* Market table */
  table {
    width: 100%;
    border-collapse: collapse;
    background: var(--card);
    border-radius: 12px;
    overflow: hidden;
  }
  th {
    background: var(--border);
    text-align: left;
    padding: 12px 16px;
    font-weight: 600;
    font-size: 0.85rem;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    color: var(--muted);
  }
  td {
    padding: 10px 16px;
    border-bottom: 1px solid var(--border);
  }
  tr:last-child td { border-bottom: none; }
  tr.ours { background: rgba(79,195,247,0.07); }
  .tag {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 4px;
    font-size: 0.8rem;
    font-weight: 600;
  }
  .tag-feronium   { background: rgba(160,160,160,0.2); color: #ccc; }
  .tag-boisium    { background: rgba(139,69,19,0.2);   color: #cd853f; }
  .tag-charbonium { background: rgba(80,80,80,0.3);    color: #aaa; }
  .tag-nous       { background: rgba(79,195,247,0.15); color: var(--accent); }

  .error-banner {
    background: rgba(239,83,80,0.15);
    border: 1px solid var(--red);
    border-radius: 8px;
    padding: 12px 16px;
    color: var(--red);
    margin-bottom: 16px;
    display: none;
  }

  /* Map */
  .map-wrapper {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 16px;
    overflow: auto;
    position: relative;
  }
  .map-wrapper canvas {
    display: block;
    image-rendering: pixelated;
  }
  .map-legend {
    display: flex;
    gap: 16px;
    flex-wrap: wrap;
    margin-top: 12px;
    font-size: 0.85rem;
    color: var(--muted);
  }
  .map-legend .item {
    display: flex;
    align-items: center;
    gap: 5px;
  }
  .map-legend .swatch {
    width: 14px; height: 14px;
    border-radius: 3px;
    display: inline-block;
  }
  .map-stats {
    font-size: 0.85rem;
    color: var(--muted);
    margin-top: 8px;
  }

  @media (max-width: 600px) {
    body { padding: 12px; }
    .res-card .qty { font-size: 1.8rem; }
  }
</style>
</head>
<body>
<header>
  <h1>3036 Ressources</h1>
</header>

<div class="player-bar" id="player-bar"></div>

<div id="error-banner" class="error-banner"></div>

<div class="section">
  <h2>Map</h2>
  <div class="map-wrapper">
    <canvas id="map-canvas"></canvas>
    <div class="map-legend" id="map-legend"></div>
    <div class="map-stats" id="map-stats"></div>
  </div>
</div>

<div class="section">
  <h2>Stock de ressources</h2>
  <div class="resources-grid" id="resources-grid">
    <div class="res-card"><div class="qty">Chargement...</div></div>
  </div>
</div>

<div class="section">
  <h2>Offres du marché</h2>
  <table id="market-table">
    <thead>
      <tr>
        <th>Ressource</th>
        <th>Vendeur</th>
        <th>Quantité</th>
        <th>Prix / unité</th>
        <th>Total</th>
      </tr>
    </thead>
    <tbody id="market-body">
      <tr><td colspan="5" style="text-align:center;color:var(--muted)">Chargement...</td></tr>
    </tbody>
  </table>
</div>

<script>
const TEAM = "TEAM_NAME_PLACEHOLDER";
const RESOURCE_ORDER = ["FERONIUM", "BOISIUM", "CHARBONIUM"];
const ICONS = {FERONIUM: "⛏️", BOISIUM: "🪵", CHARBONIUM: "🔥"};
const LABELS = {FERONIUM: "Feronium", BOISIUM: "Boisium", CHARBONIUM: "Charbonium"};

function showError(msg) {
  const el = document.getElementById("error-banner");
  el.textContent = msg;
  el.style.display = msg ? "block" : "none";
}

async function fetchJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

function cheapestByResource(offers) {
  const best = {};
  for (const o of offers) {
    const rt = o.resourceType;
    const p = o.pricePerResource;
    if (p > 0 && o.quantityIn > 0) {
      if (!best[rt] || p < best[rt]) best[rt] = p;
    }
  }
  return best;
}

async function refresh() {
  try {
    const [data, player] = await Promise.all([
      fetchJSON("/api/data"),
      fetchJSON("/api/player"),
    ]);

    showError("");

    const bar = document.getElementById("player-bar");
    bar.innerHTML = `
      <div class="player-stat">Or : <span>${player.money ?? "?"} OR</span></div>
      <div class="player-stat">Quotient : <span>${player.quotient ?? "?"}</span></div>
    `;

    const resources = data.resources || {};
    const offers = data.offers || [];
    const cheapest = cheapestByResource(offers);

    // Resources qu'on possède
    const grid = document.getElementById("resources-grid");
    grid.innerHTML = "";
    for (const rt of RESOURCE_ORDER) {
      const qty = resources[rt] ?? 0;
      const cp = cheapest[rt];
      const card = document.createElement("div");
      card.className = "res-card";
      card.innerHTML = `
        <div class="top">
          <div class="icon">${ICONS[rt]}</div>
          <div class="name">${LABELS[rt]}</div>
        </div>
        <div class="qty">${qty.toLocaleString("fr-FR")}</div>
        <div class="market-info">
          Meilleur prix marché :
          ${cp ? `<span class="price">${cp} OR / u</span>` : `<span class="no-offer">aucune offre</span>`}
        </div>
      `;
      grid.appendChild(card);
    }

    // Ressources en ventes
    const tbody = document.getElementById("market-body");
    if (offers.length === 0) {
      tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--muted)">Le marché est vide.</td></tr>`;
    } else {
      // Sort: our offers first, then by resource, then by price
      const sorted = [...offers].sort((a, b) => {
        const aOurs = (a.owner?.name === TEAM) ? 0 : 1;
        const bOurs = (b.owner?.name === TEAM) ? 0 : 1;
        if (aOurs !== bOurs) return aOurs - bOurs;
        if (a.resourceType !== b.resourceType) return a.resourceType.localeCompare(b.resourceType);
        return a.pricePerResource - b.pricePerResource;
      });
      tbody.innerHTML = sorted.map(o => {
        const isOurs = o.owner?.name === TEAM;
        const rt = o.resourceType;
        const tagClass = `tag-${rt.toLowerCase()}`;
        return `<tr class="${isOurs ? 'ours' : ''}">
          <td><span class="tag ${tagClass}">${LABELS[rt] || rt}</span></td>
          <td>${o.owner?.name || "?"}${isOurs ? ' <span class="tag tag-nous">NOUS</span>' : ''}</td>
          <td>${o.quantityIn?.toLocaleString("fr-FR")}</td>
          <td>${o.pricePerResource} OR</td>
          <td>${(o.quantityIn * o.pricePerResource).toLocaleString("fr-FR")} OR</td>
        </tr>`;
      }).join("");
    }

  } catch (e) {
    showError("Erreur de connexion : " + e.message);
  }
}

// Map rendu
const CELL_SIZE = 6;
const ZONE_COLORS = [
  "#1a3a5c", // zone 1 - bleu foncé
  "#1a4a4a", // zone 2 - cyan foncé
  "#3a1a4a", // zone 3 - magenta foncé
  "#1a3a1a", // zone 4 - vert foncé
  "#4a1a1a", // zone 5 - rouge foncé
];
const ZONE_COLORS_BRIGHT = [
  "#2980b9", // zone 1
  "#16a085", // zone 2
  "#8e44ad", // zone 3
  "#27ae60", // zone 4
  "#c0392b", // zone 5
];

function renderMap(mapData) {
  const canvas = document.getElementById("map-canvas");
  if (!canvas || !mapData) return;
  const ctx = canvas.getContext("2d");

  const cells = mapData.all_cells || {};
  const shipPos = mapData.ship_position;
  const keys = Object.keys(cells);
  if (keys.length === 0) {
    canvas.width = 300; canvas.height = 40;
    ctx.fillStyle = "#7a8fa0";
    ctx.font = "14px sans-serif";
    ctx.fillText("Aucune case découverte.", 10, 25);
    return;
  }

  // Parse coords
  const coords = keys.map(k => { const [x,y] = k.split(",").map(Number); return {x,y,data:cells[k]}; });
  const xs = coords.map(c=>c.x), ys = coords.map(c=>c.y);
  const minX = Math.min(...xs), maxX = Math.max(...xs);
  const minY = Math.min(...ys), maxY = Math.max(...ys);
  const w = maxX - minX + 1, h = maxY - minY + 1;

  canvas.width = w * CELL_SIZE;
  canvas.height = h * CELL_SIZE;

  // Background (unknown)
  ctx.fillStyle = "#0a1018";
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  // Zone set for legend
  const zonesFound = new Set();
  let islandCount = 0;

  // Draw cells
  for (const c of coords) {
    const px = (c.x - minX) * CELL_SIZE;
    const py = (c.y - minY) * CELL_SIZE;
    const type = c.data.type || "SEA";
    const zone = c.data.zone || 1;
    zonesFound.add(zone);

    if (type === "SAND") {
      islandCount++;
      ctx.fillStyle = "#f1c40f"; // jaune — île
      ctx.fillRect(px, py, CELL_SIZE, CELL_SIZE);
    } else if (type === "ROCKS") {
      ctx.fillStyle = "#7f8c8d";
      ctx.fillRect(px, py, CELL_SIZE, CELL_SIZE);
    } else {
      // SEA — colored by zone
      const idx = ((zone - 1) % ZONE_COLORS.length);
      ctx.fillStyle = ZONE_COLORS[idx];
      ctx.fillRect(px, py, CELL_SIZE, CELL_SIZE);
    }
  }

  // Draw ship
  if (shipPos) {
    let sx, sy;
    if (Array.isArray(shipPos)) { sx = shipPos[0]; sy = shipPos[1]; }
    else if (shipPos.x !== undefined) { sx = shipPos.x; sy = shipPos.y; }
    else { sx = null; sy = null; }
    if (sx !== null) {
      const px = (sx - minX) * CELL_SIZE;
      const py = (sy - minY) * CELL_SIZE;
      // White dot with red ring
      const cx = px + CELL_SIZE/2, cy2 = py + CELL_SIZE/2;
      ctx.beginPath();
      ctx.arc(cx, cy2, CELL_SIZE * 1.2, 0, Math.PI*2);
      ctx.fillStyle = "#e74c3c";
      ctx.fill();
      ctx.beginPath();
      ctx.arc(cx, cy2, CELL_SIZE * 0.7, 0, Math.PI*2);
      ctx.fillStyle = "#fff";
      ctx.fill();
    }
  }

  // Legend
  const legend = document.getElementById("map-legend");
  let legendHTML = `
    <span class="item"><span class="swatch" style="background:#f1c40f"></span> Île</span>
    <span class="item"><span class="swatch" style="background:#7f8c8d"></span> Rochers</span>
    <span class="item"><span class="swatch" style="background:#e74c3c;border-radius:50%"></span> Bateau</span>
  `;
  for (const z of [...zonesFound].sort()) {
    const idx = (z-1) % ZONE_COLORS_BRIGHT.length;
    legendHTML += `<span class="item"><span class="swatch" style="background:${ZONE_COLORS_BRIGHT[idx]}"></span> Zone ${z}</span>`;
  }
  legend.innerHTML = legendHTML;

  // Stats
  const stats = document.getElementById("map-stats");
  let posText = "";
  if (shipPos) {
    const spx = Array.isArray(shipPos) ? shipPos[0] : shipPos.x;
    const spy = Array.isArray(shipPos) ? shipPos[1] : shipPos.y;
    if (spx !== undefined) posText = ` | Position: (${spx}, ${spy})`;
  }
  stats.textContent = `${keys.length} cases découvertes | ${w}×${h}${posText}`;
}

async function refreshMap() {
  try {
    const mapData = await fetchJSON("/api/map");
    renderMap(mapData);
  } catch (e) {
    
  }
}

refresh();
refreshMap();
setInterval(refresh, 5000);
setInterval(refreshMap, 5000);
</script>
</body>
</html>
""".replace("TEAM_NAME_PLACEHOLDER", TEAM_NAME)


class DashboardHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # Silence les logs HTTP

    def _json_response(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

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
                resources_raw = client.get_resources()
                offers = client.get_offers()

                stock = {}
                if isinstance(resources_raw, list):
                    for r in resources_raw:
                        stock[r.get("type", r.get("resourceType", "?"))] = r.get("quantity", r.get("amount", 0))
                elif isinstance(resources_raw, dict):
                    stock = resources_raw

                self._json_response({"resources": stock, "offers": offers})
            except Exception as e:
                traceback.print_exc()
                self._json_response({"error": str(e)}, 500)

        elif self.path == "/api/player":
            try:
                player = client.get_player_details()
                self._json_response(player)
            except Exception as e:
                traceback.print_exc()
                self._json_response({"error": str(e)}, 500)

        elif self.path == "/api/map":
            try:
                r = requests.get(MAP_SYNC_URL, timeout=3)
                if r.status_code == 200:
                    self._json_response(r.json())
                else:
                    self._json_response({"error": f"map server {r.status_code}"}, 502)
            except Exception as e:
                self._json_response({"error": str(e)}, 502)

        else:
            self.send_response(404)
            self.end_headers()


if __name__ == "__main__":
    server = http.server.HTTPServer(("", PORT), DashboardHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
