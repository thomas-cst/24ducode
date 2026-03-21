import http.server
import json
import traceback
import requests
import time
from api.client import GameClient
from broker.listener import BrokerListener
from config import MAP_SYNC_URL, TEAM_NAME
import os

PORT = 4200

client = GameClient()

# ── Broker partagé ─────────────────────────────────────────────────────────────
broker = BrokerListener(verbose=False)
broker.start()
time.sleep(2)
try:
    initial_offers = client.get_offers()
    broker.seed_cache(initial_offers)
except Exception as e:
    print(f"⚠️  Seed cache échoué : {e} — se remplira via broker.")

RESOURCE_LABELS = {
    "FERONIUM":   {"name": "Feronium"},
    "BOISIUM":    {"name": "Boisium"},
    "CHARBONIUM": {"name": "Charbonium"},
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

  .map-wrapper {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 0;
    overflow: hidden;
    position: relative;
    display: inline-block;
  }
  .map-wrapper canvas {
    position: absolute;
    top: 0;
    left: 0;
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
  .map-legend .item { display: flex; align-items: center; gap: 5px; }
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
  .map-controls {
    display: flex;
    gap: 8px;
    align-items: center;
    margin-bottom: 10px;
  }
  .map-controls button {
    padding: 6px 14px;
    border: 1px solid var(--border);
    border-radius: 6px;
    background: var(--card);
    color: var(--text);
    font-size: 1.1rem;
    font-weight: 700;
    cursor: pointer;
    transition: background 0.12s;
  }
  .map-controls button:hover { background: var(--border); }
  .map-controls .zoom-level {
    font-size: 0.85rem;
    color: var(--muted);
    min-width: 40px;
    text-align: center;
  }
  .map-wrapper canvas {
    cursor: grab;
  }
  .map-wrapper canvas:active {
    cursor: grabbing;
  }

  .upgrade-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 24px;
  }
  .upgrade-card .ship-name {
    font-size: 1.4rem;
    font-weight: 700;
    color: var(--accent);
    margin-bottom: 16px;
  }
  .upgrade-costs {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 12px;
  }
  .cost-item {
    background: rgba(255,255,255,0.03);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 14px;
  }
  .cost-item .cost-label { font-size: 0.85rem; color: var(--muted); margin-bottom: 6px; }
  .cost-item .cost-values { display: flex; align-items: baseline; gap: 8px; }
  .cost-item .cost-need { font-size: 1.5rem; font-weight: 700; }
  .cost-item .cost-have { font-size: 0.9rem; color: var(--muted); }
  .cost-ok { color: var(--green); }
  .cost-missing { color: var(--red); }

  .move-row { display: flex; gap: 8px; align-items: center; }
  .move-input {
    flex: 1;
    padding: 10px 14px;
    border: 1px solid var(--border);
    border-radius: 8px;
    background: var(--card);
    color: var(--text);
    font-size: 1rem;
    outline: none;
  }
  .move-input:focus { border-color: var(--accent); }
  .move-input::placeholder { color: var(--muted); }
  .move-send {
    padding: 10px 18px;
    border: none;
    border-radius: 8px;
    background: var(--accent);
    color: var(--bg);
    font-weight: 700;
    font-size: 0.95rem;
    cursor: pointer;
    transition: opacity 0.12s;
  }
  .move-send:hover { opacity: 0.85; }
  .move-send:disabled { opacity: 0.4; cursor: default; }
  .move-feedback {
    padding: 8px 14px;
    border-radius: 8px;
    font-size: 0.9rem;
    min-height: 36px;
    display: flex;
    align-items: center;
    margin-top: 8px;
  }
  .move-feedback.ok  { background: rgba(102,187,106,0.1); color: var(--green); }
  .move-feedback.err { background: rgba(239,83,80,0.1);   color: var(--red); }
  .move-feedback.idle { background: rgba(255,255,255,0.03); color: var(--muted); }

  /* Trade forms */
  .sell-form {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 20px;
    margin-bottom: 16px;
    display: flex;
    gap: 12px;
    align-items: flex-end;
    flex-wrap: wrap;
  }
  .sell-form .field {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .sell-form label {
    font-size: 0.8rem;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: 0.5px;
  }
  .sell-form select,
  .sell-form input {
    padding: 8px 12px;
    border: 1px solid var(--border);
    border-radius: 6px;
    background: var(--bg);
    color: var(--text);
    font-size: 0.95rem;
  }
  .sell-form select:focus,
  .sell-form input:focus { border-color: var(--accent); outline: none; }
  .btn {
    padding: 8px 16px;
    border: none;
    border-radius: 6px;
    font-weight: 600;
    font-size: 0.85rem;
    cursor: pointer;
    transition: opacity 0.12s;
  }
  .btn:hover { opacity: 0.85; }
  .btn:disabled { opacity: 0.4; cursor: default; }
  .btn-sell { background: var(--orange); color: var(--bg); }
  .btn-buy { background: var(--green); color: var(--bg); }
  .btn-delete { background: var(--red); color: #fff; }
  .btn-sm { padding: 4px 10px; font-size: 0.8rem; }
  .trade-feedback {
    font-size: 0.85rem;
    min-height: 24px;
    margin-top: 8px;
  }
  .trade-feedback.ok { color: var(--green); }
  .trade-feedback.err { color: var(--red); }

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
  <div class="map-controls">
    <button id="zoom-out" title="Dézoomer">−</button>
    <span class="zoom-level" id="zoom-level">×10</span>
    <button id="zoom-in" title="Zoomer">+</button>
    <button id="zoom-reset" title="Réinitialiser">Reset</button>
  </div>
  <div class="map-wrapper" id="map-viewport">
    <canvas id="map-canvas"></canvas>
  </div>
  <div style="display:flex;gap:24px;flex-wrap:wrap;margin-top:10px">
    <div class="map-legend" id="map-legend"></div>
    <div class="map-stats" id="map-stats"></div>
  </div>
  <div style="margin-top:16px">
    <div class="move-row">
      <input class="move-input" id="move-input" type="text" placeholder="Tape une direction : z, q, s, d, a, e, w, c" autocomplete="off" />
      <button class="move-send" id="move-send">Envoyer</button>
    </div>
    <div class="move-feedback idle" id="move-feedback">En attente de déplacement...</div>
  </div>
</div>

<div class="section">
  <h2>Stock de ressources</h2>
  <div class="resources-grid" id="resources-grid">
    <div class="res-card"><div class="qty">Chargement...</div></div>
  </div>
</div>

<div class="section">
  <h2>Amélioration du bateau</h2>
  <div class="upgrade-card" id="ship-upgrade">
    <div style="color:var(--muted)">Chargement...</div>
  </div>
</div>

<div class="section">
  <h2>Vendre une ressource</h2>
  <div class="sell-form">
    <div class="field">
      <label>Ressource</label>
      <select id="sell-resource">
        <option value="FERONIUM">Feronium</option>
        <option value="BOISIUM">Boisium</option>
        <option value="CHARBONIUM">Charbonium</option>
      </select>
    </div>
    <div class="field">
      <label>Quantité</label>
      <input id="sell-qty" type="number" min="1" value="1" style="width:90px">
    </div>
    <div class="field">
      <label>Prix / unité</label>
      <input id="sell-price" type="number" min="1" value="1" style="width:90px">
    </div>
    <button class="btn btn-sell" id="sell-btn">Mettre en vente</button>
  </div>
  <div class="trade-feedback" id="sell-feedback"></div>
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
        <th>Action</th>
      </tr>
    </thead>
    <tbody id="market-body">
      <tr><td colspan="6" style="text-align:center;color:var(--muted)">Chargement...</td></tr>
    </tbody>
  </table>
</div>

<script>
const TEAM = "TEAM_NAME_PLACEHOLDER";
const RESOURCE_ORDER = ["FERONIUM", "BOISIUM", "CHARBONIUM"];
const ICONS  = {FERONIUM: "⛏️", BOISIUM: "🪵", CHARBONIUM: "🔥"};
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
    const p  = o.pricePerResource;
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
    const offers    = data.offers    || [];
    const cheapest  = cheapestByResource(offers);

    const grid = document.getElementById("resources-grid");
    grid.innerHTML = "";
    for (const rt of RESOURCE_ORDER) {
      const qty = resources[rt] ?? 0;
      const cp  = cheapest[rt];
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

    const tbody = document.getElementById("market-body");
    if (offers.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;color:var(--muted)">Le march\u00e9 est vide.</td></tr>`;
    } else {
      const sorted = [...offers].sort((a, b) => {
        const aOurs = (a.owner?.name === TEAM) ? 0 : 1;
        const bOurs = (b.owner?.name === TEAM) ? 0 : 1;
        if (aOurs !== bOurs) return aOurs - bOurs;
        if (a.resourceType !== b.resourceType) return a.resourceType.localeCompare(b.resourceType);
        return a.pricePerResource - b.pricePerResource;
      });
      tbody.innerHTML = sorted.map(o => {
        const isOurs   = o.owner?.name === TEAM;
        const rt       = o.resourceType;
        const tagClass = `tag-${rt.toLowerCase()}`;
        let actionBtn = '';
        if (isOurs) {
          actionBtn = `<button class="btn btn-delete btn-sm" onclick="deleteOffer('${o.id}')">Supprimer</button>`;
        } else {
          actionBtn = `<button class="btn btn-buy btn-sm" onclick="buyOffer('${o.id}', ${o.quantityIn}, '${rt}')">Acheter</button>`;
        }
        return `<tr class="${isOurs ? 'ours' : ''}">
          <td><span class="tag ${tagClass}">${LABELS[rt] || rt}</span></td>
          <td>${o.owner?.name || "?"}${isOurs ? ' <span class="tag tag-nous">NOUS</span>' : ''}</td>
          <td>${o.quantityIn?.toLocaleString("fr-FR")}</td>
          <td>${o.pricePerResource} OR</td>
          <td>${(o.quantityIn * o.pricePerResource).toLocaleString("fr-FR")} OR</td>
          <td>${actionBtn}</td>
        </tr>`;
      }).join("");
    }

    try {
      const ship = await fetchJSON("/api/ship");
      const el   = document.getElementById("ship-upgrade");
      if (ship.error) {
        el.innerHTML = `<div style="color:var(--muted)">${ship.error}</div>`;
      } else {
        const levelInfo = ship.level || ship;
        const id   = levelInfo.id ?? "?";
        const cost = ship.costResources || {};
        let costsHTML = "";
        for (const rt of RESOURCE_ORDER) {
          const need = cost[rt] || 0;
          if (need === 0) continue;
          const have = resources[rt] ?? 0;
          const ok   = have >= need;
          costsHTML += `
            <div class="cost-item">
              <div class="cost-label">${ICONS[rt]} ${LABELS[rt]}</div>
              <div class="cost-values">
                <span class="cost-need ${ok ? 'cost-ok' : 'cost-missing'}">${need.toLocaleString("fr-FR")}</span>
              </div>
            </div>`;
        }
        el.innerHTML = `
          <div class="ship-name">Niveau ${id}</div>
          <div class="upgrade-costs">${costsHTML || '<div style="color:var(--muted)">Aucun coût en ressources</div>'}</div>
        `;
      }
    } catch (e) { /* ignore */ }

  } catch (e) {
    showError("Erreur de connexion : " + e.message);
  }
}

// Map rendu
let cellSize = 10;
const CELL_SIZE_MIN = 2;
const CELL_SIZE_MAX = 24;
let CELL_SIZE_DEFAULT = 10;
let lastMapData = null;

// Pan state
let panX = 0, panY = 0;
let isPanning = false, panStartX = 0, panStartY = 0;

function clampPan() {
  const canvas = document.getElementById("map-canvas");
  const vp = document.getElementById("map-viewport");
  if (!canvas || !vp) return;
  const vpW = vp.clientWidth, vpH = vp.clientHeight;
  const cW = canvas.width, cH = canvas.height;
  if (cW <= vpW) { panX = Math.max(0, Math.min(panX, vpW - cW)); }
  else { panX = Math.max(vpW - cW, Math.min(panX, 0)); }
  if (cH <= vpH) { panY = Math.max(0, Math.min(panY, vpH - cH)); }
  else { panY = Math.max(vpH - cH, Math.min(panY, 0)); }
}
const ZONE_COLORS = [
  "#1a3a5c",
  "#1a4a4a",
  "#3a1a4a",
  "#1a3a1a",
  "#4a1a1a",
];
const ZONE_COLORS_BRIGHT = [
  "#2980b9",
  "#16a085",
  "#8e44ad",
  "#27ae60",
  "#c0392b",
];

function renderMap(mapData) {
  if (mapData) lastMapData = mapData;
  else mapData = lastMapData;
  const canvas = document.getElementById("map-canvas");
  if (!canvas || !mapData) return;
  const ctx  = canvas.getContext("2d");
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
  const coords = keys.map(k => { const [x,y] = k.split(",").map(Number); return {x,y,data:cells[k]}; });
  const xs = coords.map(c=>c.x), ys = coords.map(c=>c.y);
  const minX = Math.min(...xs), maxX = Math.max(...xs);
  const minY = Math.min(...ys), maxY = Math.max(...ys);
  const w = maxX - minX + 1, h = maxY - minY + 1;

  // Wrapper: auto-fit cell size to fill parent width (only on first render)
  const vp = document.getElementById("map-viewport");
  if (!vp.dataset.locked) {
    vp.style.width  = "100%";
    const vpW = vp.clientWidth;
    const fitCS = vpW / w;
    CELL_SIZE_DEFAULT = fitCS;
    if (cellSize < fitCS) { cellSize = fitCS; updateZoomLabel(); }
    vp.dataset.locked = "1";
    vp.dataset.fixedW = vp.clientWidth;
  }
  const CS = cellSize;

  canvas.width = Math.ceil(w * CS);
  canvas.height = Math.ceil(h * CS);

  // Keep wrapper at fixed size
  vp.style.width  = vp.dataset.fixedW + "px";
  vp.style.height = "800px";

  clampPan();
  canvas.style.transform = `translate(${panX}px, ${panY}px)`;

  ctx.fillStyle = "#0a1018";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  const zonesFound = new Set();
  for (const c of coords) {
    const px = (c.x - minX) * CS;
    const py = (c.y - minY) * CS;
    const type = c.data.type || "SEA";
    const zone = c.data.zone || 1;
    zonesFound.add(zone);

    if (type === "SAND") {
      ctx.fillStyle = "#f1c40f";
      ctx.fillRect(px, py, CS, CS);
    } else if (type === "ROCKS") {
      ctx.fillStyle = "#7f8c8d";
      ctx.fillRect(px, py, CS, CS);
    } else {
      const idx = ((zone - 1) % ZONE_COLORS.length);
      ctx.fillStyle = ZONE_COLORS[idx];
      ctx.fillRect(px, py, CS, CS);
    }
  }
  if (shipPos) {
    let sx, sy;
    if (Array.isArray(shipPos)) { sx = shipPos[0]; sy = shipPos[1]; }
    else if (shipPos.x !== undefined) { sx = shipPos.x; sy = shipPos.y; }
    else { sx = null; sy = null; }
    if (sx !== null) {
      const px = (sx - minX) * CS;
      const py = (sy - minY) * CS;
      const cx = px + CS/2, cy2 = py + CS/2;
      ctx.beginPath();
      ctx.arc(cx, cy2, CS * 1.2, 0, Math.PI*2);
      ctx.fillStyle = "#e74c3c";
      ctx.fill();
      ctx.beginPath();
      ctx.arc(cx, cy2, CS * 0.7, 0, Math.PI*2);
      ctx.fillStyle = "#fff";
      ctx.fill();
    }
  }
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
  } catch (e) {}
}

// ── Movement ──────────────────────────────────────────────────────────────────
const KEY_TO_DIR  = {z:"N",s:"S",d:"E",q:"W",a:"NW",e:"NE",w:"SW",c:"SE"};
const DIR_LABELS  = {N:"Nord",S:"Sud",E:"Est",W:"Ouest",NW:"Nord-Ouest",NE:"Nord-Est",SW:"Sud-Ouest",SE:"Sud-Est"};
let moving = false;

async function doMove(dir) {
  if (moving) return;
  moving = true;
  const fb  = document.getElementById("move-feedback");
  const inp = document.getElementById("move-input");
  const btn = document.getElementById("move-send");
  fb.className = "move-feedback idle";
  fb.textContent = `Déplacement ${DIR_LABELS[dir] || dir}...`;
  btn.disabled = true;
  try {
    const r = await fetch("/api/move", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({direction: dir})
    });
    const data = await r.json();
    if (data.error) {
      fb.className = "move-feedback err";
      fb.textContent = data.error;
    } else {
      const pos = data.position || {};
      fb.className = "move-feedback ok";
      fb.textContent = `Déplacé ${DIR_LABELS[dir]} → (${pos.x}, ${pos.y}) | ⚡ ${data.energy ?? "?"}/${data.maxEnergy ?? "?"}`;
      refreshMap();
      refresh();
    }
  } catch (e) {
    fb.className = "move-feedback err";
    fb.textContent = "Erreur : " + e.message;
  }
  btn.disabled = false;
  inp.value = "";
  inp.focus();
  moving = false;
}

function submitMove() {
  const inp = document.getElementById("move-input");
  const val = inp.value.trim().toLowerCase();
  if (!val) return;
  const dir = KEY_TO_DIR[val] || val.toUpperCase();
  doMove(dir);
}

document.getElementById("move-send").addEventListener("click", submitMove);
document.getElementById("move-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter") { e.preventDefault(); submitMove(); }
});

// Zoom — simple, no recentering
function updateZoomLabel() {
  document.getElementById("zoom-level").textContent = "×" + cellSize;
}
function zoomIn()  { if (cellSize < CELL_SIZE_MAX) { cellSize++; updateZoomLabel(); renderMap(); } }
function zoomOut() {
  if (cellSize <= CELL_SIZE_MIN) return;
  cellSize--;
  updateZoomLabel();
  renderMap();
}
function zoomReset() { cellSize = CELL_SIZE_DEFAULT; panX = 0; panY = 0; updateZoomLabel(); renderMap(); }

document.getElementById("zoom-in").addEventListener("click", zoomIn);
document.getElementById("zoom-out").addEventListener("click", zoomOut);
document.getElementById("zoom-reset").addEventListener("click", zoomReset);

// Drag to pan
const mapViewport = document.getElementById("map-viewport");
mapViewport.addEventListener("mousedown", (e) => {
  isPanning = true;
  panStartX = e.clientX - panX;
  panStartY = e.clientY - panY;
  e.preventDefault();
});
window.addEventListener("mousemove", (e) => {
  if (!isPanning) return;
  panX = e.clientX - panStartX;
  panY = e.clientY - panStartY;
  clampPan();
  const canvas = document.getElementById("map-canvas");
  if (canvas) canvas.style.transform = `translate(${panX}px, ${panY}px)`;
});
window.addEventListener("mouseup", () => { isPanning = false; });

// Center map on ship initially
function centerOnShip() {
  const data = lastMapData;
  if (!data || !data.ship_position) return;
  const sp = data.ship_position;
  const sx = Array.isArray(sp) ? sp[0] : sp.x;
  const sy = Array.isArray(sp) ? sp[1] : sp.y;
  if (sx === undefined) return;
  const cells = data.all_cells || {};
  const keys = Object.keys(cells);
  if (!keys.length) return;
  const allX = keys.map(k => +k.split(",")[0]);
  const allY = keys.map(k => +k.split(",")[1]);
  const minX = Math.min(...allX), minY = Math.min(...allY);
  const vp = document.getElementById("map-viewport");
  const vpW = vp.clientWidth, vpH = vp.clientHeight;
  panX = vpW / 2 - (sx - minX) * cellSize - cellSize / 2;
  panY = vpH / 2 - (sy - minY) * cellSize - cellSize / 2;
  clampPan();
}

const _origRefreshMap = refreshMap;
refreshMap = async function() {
  await _origRefreshMap();
};

// ===== SELL =====
document.getElementById("sell-btn").addEventListener("click", async () => {
  const fb = document.getElementById("sell-feedback");
  const btn = document.getElementById("sell-btn");
  const rt = document.getElementById("sell-resource").value;
  const qty = parseInt(document.getElementById("sell-qty").value);
  const price = parseInt(document.getElementById("sell-price").value);
  if (!qty || qty < 1 || !price || price < 1) { fb.className="trade-feedback err"; fb.textContent="Quantit\u00e9 et prix doivent \u00eatre >= 1"; return; }
  btn.disabled = true;
  fb.className = "trade-feedback"; fb.textContent = "Mise en vente...";
  try {
    const r = await fetch("/api/sell", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({resourceType:rt, quantity:qty, price:price})});
    const data = await r.json();
    if (data.error) { fb.className="trade-feedback err"; fb.textContent=data.error; }
    else { fb.className="trade-feedback ok"; fb.textContent=`Offre cr\u00e9\u00e9e : ${qty} ${LABELS[rt]} \u00e0 ${price} OR/u`; refresh(); }
  } catch(e) { fb.className="trade-feedback err"; fb.textContent="Erreur: "+e.message; }
  btn.disabled = false;
});

// ===== BUY =====
async function buyOffer(offerId, maxQty, rt) {
  const qty = prompt(`Combien de ${LABELS[rt] || rt} acheter ? (max ${maxQty})`, maxQty);
  if (!qty) return;
  const n = parseInt(qty);
  if (!n || n < 1) return;
  try {
    const r = await fetch("/api/buy", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({offerId, quantity:n})});
    const data = await r.json();
    if (data.error) { alert("Erreur: " + data.error); }
    else { alert(`Achat r\u00e9ussi !`); refresh(); }
  } catch(e) { alert("Erreur: "+e.message); }
}

// ===== DELETE OFFER =====
async function deleteOffer(offerId) {
  if (!confirm("Supprimer cette offre ?")) return;
  try {
    const r = await fetch("/api/delete-offer", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({offerId})});
    const data = await r.json();
    if (data.error) { alert("Erreur: " + data.error); }
    else { refresh(); }
  } catch(e) { alert("Erreur: "+e.message); }
}

refresh();
refreshMap();
setInterval(refresh, 15000);
setInterval(refreshMap, 15000);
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

                # ── Offres via cache broker (zéro appel REST) ──────────────
                offers = broker.get_cached_offers()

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

        elif self.path == "/api/ship":
            try:
                data = client.get_ship_next_level()
                self._json_response(data)
            except Exception as e:
                self._json_response({"error": str(e)}, 200)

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

    def do_POST(self):
        if self.path == "/api/move":
            try:
                length    = int(self.headers.get("Content-Length", 0))
                body      = json.loads(self.rfile.read(length)) if length else {}
                direction = body.get("direction", "")
                valid     = {"N","S","E","W","NW","NE","SW","SE"}
                if direction not in valid:
                    self._json_response({"error": f"Direction invalide: {direction}"}, 400)
                    return
                res = client.move(direction)
                try:
                    map_raw = requests.get(MAP_SYNC_URL, timeout=2)
                    map_data = map_raw.json() if map_raw.status_code == 200 else {"all_cells": {}}
                except Exception:
                    map_data = {"all_cells": {}}
                cells = map_data.get("all_cells", {})
                pos = res.get("position")
                if pos:
                    key = f"{pos['x']},{pos['y']}"
                    merged = {**cells.get(key, {}), **pos}
                    merged.pop("ships", None)
                    cells[key] = merged
                    map_data["ship_position"]  = [pos["x"], pos["y"]]
                    map_data["current_cell"]   = pos
                for cell in res.get("discoveredCells", []):
                    key = f"{cell['x']},{cell['y']}"
                    merged = {**cells.get(key, {}), **cell}
                    merged.pop("ships", None)
                    cells[key] = merged
                map_data["all_cells"] = cells
                try:
                    requests.post(MAP_SYNC_URL, json=map_data, timeout=2)
                except Exception:
                    pass
                self._json_response(res)
            except Exception as e:
                traceback.print_exc()
                self._json_response({"error": str(e)}, 500)
        elif self.path == "/api/sell":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length)) if length else {}
                rt = body.get("resourceType", "")
                qty = int(body.get("quantity", 0))
                price = int(body.get("price", 0))
                if rt not in ("FERONIUM", "BOISIUM", "CHARBONIUM"):
                    self._json_response({"error": f"Ressource invalide: {rt}"}, 400)
                    return
                if qty < 1 or price < 1:
                    self._json_response({"error": "Quantit\u00e9 et prix doivent \u00eatre >= 1"}, 400)
                    return
                res = client.create_offer(rt, qty, price)
                self._json_response(res)
            except Exception as e:
                traceback.print_exc()
                self._json_response({"error": str(e)}, 500)

        elif self.path == "/api/buy":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length)) if length else {}
                offer_id = body.get("offerId", "")
                qty = int(body.get("quantity", 0))
                if not offer_id or qty < 1:
                    self._json_response({"error": "offerId et quantity requis"}, 400)
                    return
                res = client.buy_offer(offer_id, qty)
                self._json_response(res)
            except Exception as e:
                traceback.print_exc()
                self._json_response({"error": str(e)}, 500)

        elif self.path == "/api/delete-offer":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length)) if length else {}
                offer_id = body.get("offerId", "")
                if not offer_id:
                    self._json_response({"error": "offerId requis"}, 400)
                    return
                client.delete_offer(offer_id)
                self._json_response({"ok": True})
            except Exception as e:
                traceback.print_exc()
                self._json_response({"error": str(e)}, 500)

        else:
            self.send_response(404)
            self.end_headers()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", PORT))
    server = http.server.HTTPServer(("", port), DashboardHandler)
    print(f"🌐 Dashboard sur http://localhost:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        broker.stop()
        server.server_close()