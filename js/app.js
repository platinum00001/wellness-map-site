/* Falmouth & Woods Hole Health & Wellness Map — static front end */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const qs = (sel, el) => (el || document).querySelector(sel);
  const qsa = (sel, el) => [...(el || document).querySelectorAll(sel)];

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[c]));
  }
  function telHref(p) {
    return "tel:" + String(p).replace(/[^\d+]/g, "");
  }
  function letters(n) {
    return Array.from({ length: n }, (_, i) => String.fromCharCode(65 + i));
  }

  let CONFIG, BUSINESSES, CAT;
  let town = "Falmouth";
  let mode = "board"; // board | street
  let boardId = "falmouth-downtown";
  let activeCats = new Set(); // empty = all
  let query = "";
  let sortBy = "name";
  let selectedId = null;

  let map, imageOverlay, pinLayer, gridLayer, adLayer, highlightLayer;
  let streetTiles;
  let markers = {}; // id -> marker

  function board() {
    return CONFIG.boards.find((b) => b.id === boardId);
  }
  function catOf(id) {
    return CAT[id] || { id, label: id, color: "#61636c" };
  }
  function boardForTown(t) {
    if (t === "Woods Hole") return "woods-hole-zoom";
    return "falmouth-downtown";
  }

  /* ---------- grid math ---------- */
  function codeFromFrac(fx, fy, cols, rows) {
    if (fx < 0 || fx > 1 || fy < 0 || fy > 1 || Number.isNaN(fx) || Number.isNaN(fy)) return null;
    const c = Math.min(cols - 1, Math.max(0, Math.floor(fx * cols)));
    const r = Math.min(rows - 1, Math.max(0, Math.floor(fy * rows)));
    return letters(cols)[c] + (r + 1);
  }
  function fracFromCode(code, cols, rows) {
    const m = /^([A-Z]+)(\d+)$/i.exec(code);
    if (!m) return null;
    const c = m[1].toUpperCase().charCodeAt(0) - 65;
    const r = parseInt(m[2], 10) - 1;
    if (c < 0 || c >= cols || r < 0 || r >= rows) return null;
    return { fx: (c + 0.5) / cols, fy: (r + 0.5) / rows, c, r };
  }
  function projectToBoard(lat, lon, b) {
    if (lat == null || lon == null || !b) return null;
    const g = b.geo;
    const fx = (lon - g.west) / (g.east - g.west);
    const fy = (g.north - lat) / (g.north - g.south);
    if (fx < -0.02 || fx > 1.02 || fy < -0.02 || fy > 1.02) return null;
    const r = b.mapRect;
    return {
      x: r[0] + fx * (r[2] - r[0]),
      y: r[1] + fy * (r[3] - r[1]),
      fx, fy
    };
  }
  function streetGridFor(lat, lon, b) {
    if (lat == null || lon == null) return null;
    const g = (b && b.street) || CONFIG.greaterFalmouth;
    const fx = (lon - g.west) / (g.east - g.west);
    const fy = (g.north - lat) / (g.north - g.south);
    return codeFromFrac(fx, fy, g.cols, g.rows);
  }
  function boardGridFor(biz, b) {
    const p = projectToBoard(biz.lat, biz.lon, b);
    if (!p) return null;
    return codeFromFrac(p.fx, p.fy, b.grid.cols, b.grid.rows);
  }
  function displayCode(biz) {
    if (mode === "board") {
      const b = board();
      const c = boardGridFor(biz, b);
      if (c) return { code: c, label: b.label, on: true };
      if (biz.ads && biz.ads[b.id]) return { code: biz.ads[b.id], label: "Ad tile", on: false, ad: true };
      return { code: "—", label: "Off this board", on: false };
    }
    const b = board();
    const c = streetGridFor(biz.lat, biz.lon, b);
    if (c) return { code: c, label: "Street grid", on: true };
    const g = streetGridFor(biz.lat, biz.lon, { street: CONFIG.greaterFalmouth });
    if (g) return { code: g, label: "Wider map", on: true };
    return { code: "—", label: "No map pin", on: false };
  }

  /* ---------- filters ---------- */
  function matches(biz) {
    if (town !== "all" && biz.town !== town) {
      // Mashpee neighbor only in All
      return false;
    }
    if (activeCats.size && !activeCats.has(biz.category)) return false;
    if (query) {
      const g = displayCode(biz);
      const hay = [biz.name, biz.address, biz.subcategory, biz.offers, biz.phone, g.code, biz.town]
        .join(" ").toLowerCase();
      if (!hay.includes(query)) return false;
    }
    return true;
  }
  function visibleList() {
    const rows = BUSINESSES.filter(matches);
    rows.sort((a, b) => {
      if (sortBy === "category") {
        const d = (CAT[a.category]?.label || "").localeCompare(CAT[b.category]?.label || "");
        if (d) return d;
      }
      if (sortBy === "grid") {
        const ca = displayCode(a).code;
        const cb = displayCode(b).code;
        const d = ca.localeCompare(cb, undefined, { numeric: true });
        if (d) return d;
      }
      return a.name.localeCompare(b.name);
    });
    return rows;
  }

  /* ---------- list UI ---------- */
  function renderChips() {
    const box = $("chips");
    box.innerHTML = "";
    const all = document.createElement("button");
    all.className = "chip all";
    all.type = "button";
    all.textContent = "All categories";
    all.dataset.on = activeCats.size === 0 ? "1" : "0";
    all.onclick = () => { activeCats = new Set(); refresh(); };
    box.appendChild(all);
    CONFIG.categories.forEach((c) => {
      const b = document.createElement("button");
      b.className = "chip";
      b.type = "button";
      b.style.background = c.color;
      b.style.color = "#fff";
      b.textContent = c.label;
      b.dataset.on = activeCats.has(c.id) ? "1" : "0";
      b.onclick = () => {
        if (activeCats.has(c.id)) activeCats.delete(c.id);
        else activeCats.add(c.id);
        refresh();
      };
      box.appendChild(b);
    });
  }
  function renderBoardSelect() {
    const sel = $("boardSelect");
    const boards = CONFIG.boards.filter((b) => town === "all" || b.town === town);
    sel.innerHTML = boards.map((b) =>
      `<option value="${esc(b.id)}"${b.id === boardId ? " selected" : ""}>${esc(b.label)}</option>`
    ).join("");
    sel.disabled = mode !== "board";
  }
  function renderList() {
    const rows = visibleList();
    $("listCount").textContent = rows.length + (rows.length === 1 ? " place" : " places");
    const box = $("list");
    if (!rows.length) {
      box.innerHTML = `<p class="empty">No places match those filters. Try another category or clear the search.</p>`;
      return;
    }
    box.innerHTML = rows.map((biz) => {
      const c = catOf(biz.category);
      const g = displayCode(biz);
      const off = g.on ? "" : " off-board";
      const on = biz.id === selectedId ? " on" : "";
      return `<div class="row${off}${on}" role="listitem" tabindex="0" data-id="${esc(biz.id)}">
        <div class="code">${esc(g.code)}<small>${esc(g.ad ? "ad" : (g.on ? "" : g.label))}</small></div>
        <div>
          <div class="name">${esc(biz.name)}</div>
          <div class="meta"><span class="cat" style="background:${c.color}">${esc(c.label)}</span> ${esc(biz.address || biz.town)}</div>
        </div>
      </div>`;
    }).join("");
  }

  /* ---------- detail panel ---------- */

  function ensureViewFor(biz) {
    const onBoard = (b) => (biz.ads && biz.ads[b.id]) || projectToBoard(biz.lat, biz.lon, b);
    if (mode === "board" && onBoard(board()) && (town === "all" || biz.town === town || biz.town === "Mashpee")) {
      return false;
    }
    if (mode === "street" && (town === "all" || biz.town === town)) {
      return false;
    }
    const sameTown = CONFIG.boards.filter((b) => b.town === biz.town && onBoard(b));
    const home = sameTown.find((b) => b.id === "woods-hole-zoom")
      || sameTown.find((b) => b.id === "falmouth-downtown")
      || sameTown[0]
      || CONFIG.boards.find((b) => biz.ads && biz.ads[b.id])
      || CONFIG.boards.find((b) => b.town === biz.town);
    if (home) {
      if (town !== "all") town = home.town;
      boardId = home.id;
      mode = "board";
      syncToggles();
      renderList();
      return true;
    }
    if (biz.lat != null) {
      if (town !== "all" && (biz.town === "Falmouth" || biz.town === "Woods Hole")) town = biz.town;
      boardId = boardForTown(town === "all" ? "Falmouth" : town);
      mode = "street";
      syncToggles();
      renderList();
      return true;
    }
    return false;
  }

  function openBiz(id, fromMap) {
    const biz = BUSINESSES.find((b) => b.id === id);
    if (!biz) return;
    selectedId = id;
    if (location.hash.replace(/^#/, "") !== id) history.replaceState(null, "", "#" + id);
    renderList();
    styleMarkers();

    // If the place isn't on the current view, jump to a board or street that can show it
    if (!fromMap) {
      const moved = ensureViewFor(biz);
      if (moved) showMap(false);
    }

    const c = catOf(biz.category);
    const g = displayCode(biz);
    const phone = biz.phone
      ? `<dt>Phone</dt><dd><a href="${esc(telHref(biz.phone))}">${esc(biz.phone)}</a></dd>`
      : "";
    const addr = biz.address
      ? `<dt>Address</dt><dd>${esc(biz.address)}</dd>`
      : "";
    const offers = biz.offers
      ? `<dt>What they offer</dt><dd>${esc(biz.offers)}</dd>`
      : `<dt>What they offer</dt><dd>See the website for current services.</dd>`;
    const hours = biz.hours ? `<dt>Hours</dt><dd>${esc(biz.hours)}</dd>` : "";
    const specials = biz.specials ? `<dt>Specials</dt><dd>${esc(biz.specials)}</dd>` : "";
    const note = biz.notes_public ? `<p class="note">${esc(biz.notes_public)}</p>` : "";
    const webBtn = biz.website
      ? `<a class="btn" href="${esc(biz.website)}" target="_blank" rel="noopener">Open website</a>`
      : "";
    const mapsBtn = biz.lat != null
      ? `<a class="btn ghost" href="https://www.google.com/maps/search/?api=1&query=${encodeURIComponent((biz.address || biz.name) + "")}" target="_blank" rel="noopener">Directions</a>`
      : "";

    let embed = "";
    if (biz.website) {
      if (biz.embeddable === "no") {
        embed = `<div class="embed-wrap"><div class="embed-fallback">This site doesn’t allow a preview to be embedded here.<br><a href="${esc(biz.website)}" target="_blank" rel="noopener">Open ${esc(biz.name)} in a new tab</a></div></div>`;
      } else {
        const hint = biz.embeddable === "unknown"
          ? `<p class="note">If the preview is blank, the site is blocking embeds — use the button above.</p>`
          : "";
        embed = `<div class="embed-wrap"><iframe src="${esc(biz.website)}" title="${esc(biz.name)} website preview" loading="lazy" referrerpolicy="no-referrer-when-downgrade" sandbox="allow-scripts allow-same-origin allow-popups allow-forms"></iframe></div>${hint}`;
      }
    }

    $("sheetBody").innerHTML = `
      <p class="kicker" style="color:${c.color}">${esc(c.label)}${biz.subcategory ? " · " + esc(biz.subcategory) : ""} · ${esc(biz.town)}</p>
      <h2 id="sheetTitle">${esc(biz.name)}</h2>
      <span class="grid-badge">${esc(g.code)}</span>
      <span style="font-size:.8rem;color:var(--muted)">${esc(g.label)}</span>
      <dl class="facts">${addr}${phone}${offers}${hours}${specials}</dl>
      <div class="btn-row">${webBtn}${mapsBtn}</div>
      ${embed}
      ${note}
    `;
    $("sheet").hidden = false;
    $("sheetBackdrop").hidden = false;

    if (mode === "street" && biz.lat != null && map) {
      map.setView([biz.lat, biz.lon], Math.max(map.getZoom(), 16), { animate: true });
    } else if (mode === "board" && map && biz.lat != null) {
      const p = projectToBoard(biz.lat, biz.lon, board());
      if (p) {
        const b = board();
        map.panTo([p.y * b.height, p.x * b.width], { animate: true });
      }
    }
    highlightCell(biz);
  }
  function closeSheet() {
    selectedId = null;
    $("sheet").hidden = true;
    $("sheetBackdrop").hidden = true;
    renderList();
    styleMarkers();
    if (highlightLayer) highlightLayer.clearLayers();
  }

  /* ---------- map ---------- */
  function resetLayers() {
    if (pinLayer) pinLayer.clearLayers();
    if (gridLayer) gridLayer.clearLayers();
    if (adLayer) adLayer.clearLayers();
    if (highlightLayer) highlightLayer.clearLayers();
    markers = {};
    if (imageOverlay) {
      map.removeLayer(imageOverlay);
      imageOverlay = null;
    }
    if (streetTiles) {
      map.removeLayer(streetTiles);
      streetTiles = null;
    }
  }

  function showMap(fit) {
    const b = board();
    resetLayers();
    if (mode === "board") {
      const bounds = L.latLngBounds([0, 0], [b.height, b.width]);
      if (map.options.crs !== L.CRS.Simple) {
        map.remove();
        createMap("board");
      }
      imageOverlay = L.imageOverlay(b.image, bounds, { opacity: 1, interactive: false }).addTo(map);
      if (fit !== false) map.fitBounds(bounds, { padding: [8, 8], animate: false });
      drawBoardGrid(b);
      drawAds(b);
      drawBoardPins(b);
    } else {
      if (map.options.crs === L.CRS.Simple) {
        map.remove();
        createMap("street");
      }
      streetTiles = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "&copy; OpenStreetMap contributors",
        maxZoom: 19
      }).addTo(map);
      drawStreetGrid(b);
      drawStreetPins(b);
      if (fit !== false) fitStreet(b);
    }
    styleMarkers();
    if (selectedId) highlightCell(BUSINESSES.find((x) => x.id === selectedId));
    $("legendGrid").textContent = mode === "board"
      ? `On this board, letters A–${letters(b.grid.cols).slice(-1)[0]} run left to right, numbers 1–${b.grid.rows} run top to bottom, over the illustrated map.`
      : `Letters run west to east, numbers run north to south, over the ${b.town} street view.`;
  }

  function createMap(kind) {
    const el = $("map");
    if (kind === "board") {
      map = L.map(el, {
        crs: L.CRS.Simple,
        minZoom: -2,
        maxZoom: 3,
        zoomSnap: 0.25,
        attributionControl: false
      });
    } else {
      map = L.map(el, { minZoom: 11, maxZoom: 19, zoomSnap: 0.5 });
    }
    pinLayer = L.layerGroup().addTo(map);
    gridLayer = L.layerGroup().addTo(map);
    adLayer = L.layerGroup().addTo(map);
    highlightLayer = L.layerGroup().addTo(map);
    map.on("click", (e) => {
      // clicks on empty board don't close; backdrop does
    });
  }

  function drawBoardGrid(b) {
    const r = b.mapRect;
    const x0 = r[0] * b.width, y0 = r[1] * b.height;
    const x1 = r[2] * b.width, y1 = r[3] * b.height;
    const cols = b.grid.cols, rows = b.grid.rows;
    const style = { color: "rgba(28,46,94,.28)", weight: 1, dashArray: "4 6", interactive: false };
    for (let i = 0; i <= cols; i++) {
      const x = x0 + (x1 - x0) * (i / cols);
      L.polyline([[y0, x], [y1, x]], style).addTo(gridLayer);
    }
    for (let j = 0; j <= rows; j++) {
      const y = y0 + (y1 - y0) * (j / rows);
      L.polyline([[y, x0], [y, x1]], style).addTo(gridLayer);
    }
    letters(cols).forEach((Ltr, i) => {
      const x = x0 + (x1 - x0) * ((i + 0.5) / cols);
      L.marker([y0 + 8, x], { icon: gridIcon(Ltr), interactive: false }).addTo(gridLayer);
      L.marker([y1 - 8, x], { icon: gridIcon(Ltr), interactive: false }).addTo(gridLayer);
    });
    for (let j = 0; j < rows; j++) {
      const y = y0 + (y1 - y0) * ((j + 0.5) / rows);
      L.marker([y, x0 + 12], { icon: gridIcon(String(j + 1)), interactive: false }).addTo(gridLayer);
      L.marker([y, x1 - 12], { icon: gridIcon(String(j + 1)), interactive: false }).addTo(gridLayer);
    }
  }
  function gridIcon(text) {
    return L.divIcon({ className: "", html: `<span class="grid-label">${esc(text)}</span>`, iconSize: [18, 14], iconAnchor: [9, 7] });
  }
  function drawStreetGrid(b) {
    const g = b.street;
    const style = { color: "rgba(28,46,94,.35)", weight: 1, dashArray: "4 6", interactive: false };
    for (let i = 0; i <= g.cols; i++) {
      const lon = g.west + (g.east - g.west) * (i / g.cols);
      L.polyline([[g.south, lon], [g.north, lon]], style).addTo(gridLayer);
    }
    for (let j = 0; j <= g.rows; j++) {
      const lat = g.north - (g.north - g.south) * (j / g.rows);
      L.polyline([[lat, g.west], [lat, g.east]], style).addTo(gridLayer);
    }
    letters(g.cols).forEach((Ltr, i) => {
      const lon = g.west + (g.east - g.west) * ((i + 0.5) / g.cols);
      L.marker([g.north, lon], { icon: gridIcon(Ltr), interactive: false }).addTo(gridLayer);
    });
    for (let j = 0; j < g.rows; j++) {
      const lat = g.north - (g.north - g.south) * ((j + 0.5) / g.rows);
      L.marker([lat, g.west], { icon: gridIcon(String(j + 1)), interactive: false }).addTo(gridLayer);
    }
  }

  function pinIcon(biz, on) {
    const c = catOf(biz.category);
    const g = displayCode(biz);
    const label = g.on ? g.code : "•";
    return L.divIcon({
      className: "",
      html: `<div class="wpin${on ? " on" : ""}" style="background:${c.color}"><span>${esc(label)}</span></div>`,
      iconSize: [32, 32],
      iconAnchor: [16, 32],
      popupAnchor: [0, -32]
    });
  }
  function drawBoardPins(b) {
    visibleList().forEach((biz) => {
      if (biz.lat == null) return;
      const p = projectToBoard(biz.lat, biz.lon, b);
      if (!p) return;
      // skip pins that land outside the illustrated map (or deep in a side panel)
      if (p.x < b.mapRect[0] || p.x > b.mapRect[2] || p.y < b.mapRect[1] || p.y > b.mapRect[3]) return;
      const m = L.marker([p.y * b.height, p.x * b.width], { icon: pinIcon(biz, biz.id === selectedId), zIndexOffset: biz.featured ? 200 : 0 });
      m.on("click", () => openBiz(biz.id, true));
      m.addTo(pinLayer);
      markers[biz.id] = m;
    });
  }
  function drawStreetPins(b) {
    visibleList().forEach((biz) => {
      if (biz.lat == null) return;
      const m = L.marker([biz.lat, biz.lon], { icon: pinIcon(biz, biz.id === selectedId), zIndexOffset: biz.featured ? 200 : 0 });
      m.on("click", () => openBiz(biz.id, true));
      m.addTo(pinLayer);
      markers[biz.id] = m;
    });
  }
  function styleMarkers() {
    Object.keys(markers).forEach((id) => {
      const biz = BUSINESSES.find((b) => b.id === id);
      if (biz) markers[id].setIcon(pinIcon(biz, id === selectedId));
    });
  }
  function drawAds(b) {
    const slots = CONFIG.slots;
    BUSINESSES.forEach((biz) => {
      const slot = biz.ads && biz.ads[b.id];
      if (!slot || !slots[slot]) return;
      const [l, t, w, h] = slots[slot];
      const bounds = L.latLngBounds([t * b.height, l * b.width], [(t + h) * b.height, (l + w) * b.width]);
      const rect = L.rectangle(bounds, {
        color: catOf(biz.category).color,
        weight: 2,
        opacity: 0,
        fillOpacity: 0,
        className: "ad-hit"
      });
      rect.on("mouseover", () => rect.setStyle({ opacity: 1, fillOpacity: 0.12, weight: 3 }));
      rect.on("mouseout", () => rect.setStyle({ opacity: 0, fillOpacity: 0 }));
      rect.on("click", () => openBiz(biz.id, true));
      rect.addTo(adLayer);
    });
  }
  function highlightCell(biz) {
    if (highlightLayer) highlightLayer.clearLayers();
    if (!biz) return;
    if (mode === "board") {
      const b = board();
      const p = projectToBoard(biz.lat, biz.lon, b);
      if (!p) return;
      const cols = b.grid.cols, rows = b.grid.rows;
      const c = Math.min(cols - 1, Math.max(0, Math.floor(p.fx * cols)));
      const r = Math.min(rows - 1, Math.max(0, Math.floor(p.fy * rows)));
      const x0 = b.mapRect[0] * b.width, y0 = b.mapRect[1] * b.height;
      const cw = (b.mapRect[2] - b.mapRect[0]) * b.width / cols;
      const rh = (b.mapRect[3] - b.mapRect[1]) * b.height / rows;
      L.rectangle([[y0 + r * rh, x0 + c * cw], [y0 + (r + 1) * rh, x0 + (c + 1) * cw]], {
        color: catOf(biz.category).color, weight: 3, fillOpacity: 0.14, interactive: false
      }).addTo(highlightLayer);
    } else if (biz.lat != null) {
      const b = board();
      const g = b.street;
      const fx = (biz.lon - g.west) / (g.east - g.west);
      const fy = (g.north - biz.lat) / (g.north - g.south);
      if (fx < 0 || fx > 1 || fy < 0 || fy > 1) return;
      const c = Math.floor(fx * g.cols), r = Math.floor(fy * g.rows);
      const west = g.west + (g.east - g.west) * (c / g.cols);
      const east = g.west + (g.east - g.west) * ((c + 1) / g.cols);
      const north = g.north - (g.north - g.south) * (r / g.rows);
      const south = g.north - (g.north - g.south) * ((r + 1) / g.rows);
      L.rectangle([[south, west], [north, east]], {
        color: catOf(biz.category).color, weight: 3, fillOpacity: 0.14, interactive: false
      }).addTo(highlightLayer);
    }
  }
  function fitStreet(b) {
    const g = b.street;
    map.fitBounds([[g.south, g.west], [g.north, g.east]], { padding: [20, 20], animate: false, maxZoom: 16 });
  }

  function syncToggles() {
    qsa("[data-town]").forEach((btn) => {
      const on = btn.dataset.town === town;
      btn.classList.toggle("on", on);
      btn.setAttribute("aria-pressed", on ? "true" : "false");
    });
    qsa("[data-mode]").forEach((btn) => {
      const on = btn.dataset.mode === mode;
      btn.classList.toggle("on", on);
      btn.setAttribute("aria-pressed", on ? "true" : "false");
    });
    renderBoardSelect();
  }

  function refresh() {
    renderChips();
    renderBoardSelect();
    renderList();
    showMap(false);
  }

  /* ---------- events ---------- */
  function bind() {
    qsa("[data-town]").forEach((btn) => {
      btn.addEventListener("click", () => {
        town = btn.dataset.town;
        const allowed = CONFIG.boards.filter((b) => town === "all" || b.town === town);
        if (!allowed.some((b) => b.id === boardId)) boardId = boardForTown(town === "all" ? "Falmouth" : town);
        syncToggles();
        renderList();
        showMap(true);
      });
    });
    qsa("[data-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        mode = btn.dataset.mode;
        syncToggles();
        renderList();
        showMap(true);
      });
    });
    $("boardSelect").addEventListener("change", (e) => {
      boardId = e.target.value;
      renderList();
      showMap(true);
    });
    $("q").addEventListener("input", (e) => {
      query = e.target.value.trim().toLowerCase();
      renderList();
      // re-pin to honor search
      if (mode === "board") { pinLayer.clearLayers(); markers = {}; drawBoardPins(board()); }
      else { pinLayer.clearLayers(); markers = {}; drawStreetPins(board()); }
      styleMarkers();
    });
    $("sort").addEventListener("change", (e) => { sortBy = e.target.value; renderList(); });
    $("list").addEventListener("click", (e) => {
      const row = e.target.closest("[data-id]");
      if (row) openBiz(row.dataset.id);
    });
    $("list").addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        const row = e.target.closest("[data-id]");
        if (row) { e.preventDefault(); openBiz(row.dataset.id); }
      }
    });
    $("sheetClose").addEventListener("click", closeSheet);
    $("sheetBackdrop").addEventListener("click", closeSheet);
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSheet(); });
  }

  /* ---------- init ---------- */
  Promise.all([
    fetch("data/config.json").then((r) => r.json()),
    fetch("data/businesses.json").then((r) => r.json())
  ]).then(([cfg, data]) => {
    CONFIG = cfg;
    BUSINESSES = data.businesses;
    CAT = Object.fromEntries(cfg.categories.map((c) => [c.id, c]));
    bind();
    renderChips();
    syncToggles();
    createMap("board");
    renderList();
    showMap(true);
    const boot = (location.hash || "").replace(/^#/, "");
    if (boot) {
      const biz = BUSINESSES.find((b) => b.id === boot);
      if (biz) {
        if (biz.town && biz.town !== "Mashpee") town = biz.town;
        if (biz.town === "Woods Hole") boardId = "woods-hole-zoom";
        syncToggles();
        renderList();
        showMap(true);
        setTimeout(() => openBiz(biz.id), 400);
      }
    }
    window.addEventListener("hashchange", () => {
      const id = location.hash.replace(/^#/, "");
      if (id) openBiz(id);
    });
  }).catch((err) => {
    document.body.insertAdjacentHTML("afterbegin", `<p style="padding:20px">Could not load the map data. ${esc(err.message)}</p>`);
  });
})();
