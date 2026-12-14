/* Falmouth, Woods Hole, Bourne & Mashpee Health & Wellness Map — static front end */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const qs = (sel, el) => (el || document).querySelector(sel);
  const qsa = (sel, el) => [...(el || document).querySelectorAll(sel)];
  const DEBUG = /(?:\?|&)debug=1(?:&|$)/.test(location.search);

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

  let CONFIG, BUSINESSES, CAT, PINS;
  let town = "Falmouth";
  let mode = "board"; // board | street
  let boardId = "falmouth-downtown";
  let activeCats = new Set();
  let query = "";
  let sortBy = "name";
  let selectedId = null;

  let map, pinLayer, gridLayer, highlightLayer, streetTiles;
  let markers = {};

  const Board = {
    scale: 1, tx: 0, ty: 0, min: 1, max: 6,
    baseW: 0, baseH: 0, fittedX: 0, fittedY: 0,
    dragging: false, lastX: 0, lastY: 0, pointers: new Map()
  };

  function board() {
    return CONFIG.boards.find((b) => b.id === boardId);
  }
  function catOf(id) {
    return CAT[id] || { id, label: id, color: "#61636c" };
  }
  function boardForTown(t) {
    if (t === "Woods Hole") return "woods-hole-zoom";
    if (t === "Bourne") return "bourne-downtown";
    if (t === "Mashpee") return "mashpee-commons";
    return "falmouth-downtown";
  }
  // street-grid fallback for places off the current board: each town family has its own grid
  function townGrid(biz) {
    if (biz && biz.town === "Bourne") return CONFIG.greaterBourne;
    if (biz && biz.town === "Mashpee" && CONFIG.greaterMashpee) return CONFIG.greaterMashpee;
    return CONFIG.greaterFalmouth;
  }
  function pinRec(biz, b) {
    const rec = PINS && PINS.boards && PINS.boards[b.id] && PINS.boards[b.id].pins
      ? PINS.boards[b.id].pins[biz.id]
      : null;
    return rec || null;
  }
  function boardMapRect(b) {
    const pb = PINS && PINS.boards && PINS.boards[b.id];
    return (pb && pb.mapRect) || b.mapRect;
  }
  function slotRect(b, slot) {
    if (b.extraSlots && b.extraSlots[slot]) return b.extraSlots[slot];
    return CONFIG.slots[slot];
  }

  /* ---------- grid math ---------- */
  function codeFromFrac(fx, fy, cols, rows) {
    if (fx < 0 || fx > 1 || fy < 0 || fy > 1 || Number.isNaN(fx) || Number.isNaN(fy)) return null;
    const c = Math.min(cols - 1, Math.max(0, Math.floor(fx * cols)));
    const r = Math.min(rows - 1, Math.max(0, Math.floor(fy * rows)));
    return letters(cols)[c] + (r + 1);
  }
  function streetGridFor(lat, lon, g) {
    if (lat == null || lon == null || !g) return null;
    const fx = (lon - g.west) / (g.east - g.west);
    const fy = (g.north - lat) / (g.north - g.south);
    return codeFromFrac(fx, fy, g.cols, g.rows);
  }
  function boardGridFor(biz, b) {
    const rec = pinRec(biz, b);
    if (!rec || !rec.on || rec.x == null) return null;
    const r = boardMapRect(b);
    const fx = (rec.x - r[0]) / (r[2] - r[0]);
    const fy = (rec.y - r[1]) / (r[3] - r[1]);
    return codeFromFrac(fx, fy, b.grid.cols, b.grid.rows);
  }
  function displayCode(biz) {
    if (mode === "board") {
      const b = board();
      const c = boardGridFor(biz, b);
      if (c) return { code: c, label: b.label, on: true };
      const sc = streetGridFor(biz.lat, biz.lon, townGrid(biz))
        || streetGridFor(biz.lat, biz.lon, b.street);
      if (sc) return { code: sc, label: "Off this board · street grid", on: false };
      if (biz.ads && biz.ads[b.id]) return { code: "—", label: "Off this board · ad", on: false, ad: true };
      return { code: "—", label: "Off this board", on: false };
    }
    const b = board();
    const c = streetGridFor(biz.lat, biz.lon, b.street)
      || streetGridFor(biz.lat, biz.lon, townGrid(biz));
    if (c) return { code: c, label: "Street grid", on: true };
    return { code: "—", label: "No map pin", on: false };
  }

  /* ---------- filters ---------- */
  function matches(biz) {
    if (town !== "all" && biz.town !== town) return false;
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
        <div class="code">${esc(g.code)}<small>${esc(g.ad ? "ad" : (g.on ? "" : "off"))}</small></div>
        <div>
          <div class="name">${esc(biz.name)}</div>
          <div class="meta"><span class="cat" style="background:${c.color}">${esc(c.label)}</span> ${esc(biz.address || biz.town)}</div>
        </div>
      </div>`;
    }).join("");
  }

  /* ---------- detail panel ---------- */
  function onThisBoard(biz, b) {
    if (biz.ads && biz.ads[b.id]) return true;
    const rec = pinRec(biz, b);
    return !!(rec && rec.on);
  }
  function ensureViewFor(biz) {
    if (mode === "board" && onThisBoard(biz, board()) && (town === "all" || biz.town === town || biz.town === "Mashpee")) {
      return false;
    }
    if (mode === "street" && (town === "all" || biz.town === town)) {
      return false;
    }
    const sameTown = CONFIG.boards.filter((b) => b.town === biz.town && onThisBoard(biz, b));
    const home = sameTown.find((b) => b.id === "woods-hole-zoom")
      || sameTown.find((b) => b.id === "falmouth-downtown")
      || sameTown.find((b) => b.id === "bourne-downtown")
      || sameTown.find((b) => b.id === "mashpee-commons")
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
      if (town !== "all" && (biz.town === "Falmouth" || biz.town === "Woods Hole" || biz.town === "Bourne" || biz.town === "Mashpee")) town = biz.town;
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
    const streetBtn = (mode === "board" && biz.lat != null)
      ? `<button type="button" class="btn ghost" id="showStreet">Show on street map</button>`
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
      <p class="kicker" style="color:${c.color}">${esc(c.label)}${biz.subcategory ? " · " + esc(biz.subcategory) : ""} · ${esc(biz.town)}${biz.print_no ? " · Print map no. " + esc(biz.print_no) : ""}</p>
      <h2 id="sheetTitle">${esc(biz.name)}</h2>
      <span class="grid-badge">${esc(g.code)}</span>
      <span style="font-size:.8rem;color:var(--muted)">${esc(g.label)}</span>
      <dl class="facts">${addr}${phone}${offers}${hours}${specials}</dl>
      <div class="btn-row">${webBtn}${mapsBtn}${streetBtn}</div>
      ${embed}
      ${note}
    `;
    $("sheet").hidden = false;
    $("sheetBackdrop").hidden = false;
    const sb = $("showStreet");
    if (sb) sb.addEventListener("click", () => {
      mode = "street";
      syncToggles();
      renderList();
      showMap(true);
      openBiz(biz.id, true);
    });

    if (mode === "street" && biz.lat != null && map) {
      map.setView([biz.lat, biz.lon], Math.max(map.getZoom() || 14, 16), { animate: true });
    }
    highlightCell(biz);
    styleBoardPins();
  }
  function closeSheet() {
    selectedId = null;
    $("sheet").hidden = true;
    $("sheetBackdrop").hidden = true;
    renderList();
    styleMarkers();
    styleBoardPins();
    if (highlightLayer) highlightLayer.clearLayers();
    const hl = $("boardHighlight");
    if (hl) hl.innerHTML = "";
  }

  /* ---------- aspect-locked board ---------- */
  function boardEls() {
    return {
      wrap: $("boardWrap"),
      viewport: $("boardViewport"),
      world: $("boardWorld"),
      img: $("boardImg"),
      grid: $("boardGrid"),
      ads: $("boardAds"),
      pins: $("boardPins"),
      hl: $("boardHighlight")
    };
  }
  function applyBoardTransform() {
    const { world, viewport } = boardEls();
    // Keep the fitted letterbox origin, then pan/zoom around it
    const x = Board.fittedX + Board.tx;
    const y = Board.fittedY + Board.ty;
    world.style.transform = `translate(${x}px, ${y}px) scale(${Board.scale})`;
  }
  function fitBoard() {
    const { viewport, world } = boardEls();
    const vw = viewport.clientWidth, vh = viewport.clientHeight;
    const ww = world.offsetWidth, wh = world.offsetHeight;
    Board.baseW = ww; Board.baseH = wh;
    Board.fittedX = (vw - ww) / 2;
    Board.fittedY = (vh - wh) / 2;
    Board.scale = 1;
    Board.tx = 0; Board.ty = 0;
    applyBoardTransform();
  }
  function zoomBoard(factor, cx, cy) {
    const { viewport } = boardEls();
    const rect = viewport.getBoundingClientRect();
    const px = (cx == null ? rect.width / 2 : cx - rect.left);
    const py = (cy == null ? rect.height / 2 : cy - rect.top);
    const prev = Board.scale;
    const next = Math.min(Board.max, Math.max(Board.min, prev * factor));
    if (next === prev) return;
    // Keep the point under the cursor stationary
    const originX = Board.fittedX + Board.tx;
    const originY = Board.fittedY + Board.ty;
    const k = next / prev;
    Board.tx = px - Board.fittedX - (px - originX) * k;
    Board.ty = py - Board.fittedY - (py - originY) * k;
    Board.scale = next;
    applyBoardTransform();
  }
  function bindBoardGestures() {
    const { viewport, wrap } = boardEls();
    if (wrap.dataset.bound) return;
    wrap.dataset.bound = "1";
    viewport.addEventListener("wheel", (e) => {
      e.preventDefault();
      zoomBoard(e.deltaY < 0 ? 1.12 : 1 / 1.12, e.clientX, e.clientY);
    }, { passive: false });
    viewport.addEventListener("pointerdown", (e) => {
      viewport.setPointerCapture(e.pointerId);
      Board.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (Board.pointers.size === 1) {
        Board.dragging = true;
        Board.lastX = e.clientX; Board.lastY = e.clientY;
        viewport.classList.add("dragging");
      }
    });
    viewport.addEventListener("pointermove", (e) => {
      if (!Board.pointers.has(e.pointerId)) return;
      const prev = Board.pointers.get(e.pointerId);
      Board.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (Board.pointers.size === 2) {
        const pts = [...Board.pointers.values()];
        const dNow = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
        if (Board._pinchD && dNow > 0) {
          const midX = (pts[0].x + pts[1].x) / 2;
          const midY = (pts[0].y + pts[1].y) / 2;
          zoomBoard(dNow / Board._pinchD, midX, midY);
        }
        Board._pinchD = dNow;
        return;
      }
      if (Board.dragging) {
        Board.tx += e.clientX - Board.lastX;
        Board.ty += e.clientY - Board.lastY;
        Board.lastX = e.clientX; Board.lastY = e.clientY;
        applyBoardTransform();
      }
    });
    const end = (e) => {
      Board.pointers.delete(e.pointerId);
      if (Board.pointers.size < 2) Board._pinchD = 0;
      if (Board.pointers.size === 0) {
        Board.dragging = false;
        viewport.classList.remove("dragging");
      }
    };
    viewport.addEventListener("pointerup", end);
    viewport.addEventListener("pointercancel", end);
    $("boardZoomIn").addEventListener("click", () => zoomBoard(1.25));
    $("boardZoomOut").addEventListener("click", () => zoomBoard(1 / 1.25));
    $("boardZoomReset").addEventListener("click", fitBoard);
    window.addEventListener("resize", () => { if (mode === "board") fitBoard(); });
  }
  function drawBoardGrid(b) {
    const svg = $("boardGrid");
    const r = boardMapRect(b);
    const cols = b.grid.cols, rows = b.grid.rows;
    const x0 = r[0] * 1000, y0 = r[1] * 1000;
    const x1 = r[2] * 1000, y1 = r[3] * 1000;
    let g = "";
    for (let i = 0; i <= cols; i++) {
      const x = x0 + (x1 - x0) * (i / cols);
      g += `<line x1="${x}" y1="${y0}" x2="${x}" y2="${y1}" />`;
    }
    for (let j = 0; j <= rows; j++) {
      const y = y0 + (y1 - y0) * (j / rows);
      g += `<line x1="${x0}" y1="${y}" x2="${x1}" y2="${y}" />`;
    }
    letters(cols).forEach((Ltr, i) => {
      const x = x0 + (x1 - x0) * ((i + 0.5) / cols);
      g += `<text x="${x}" y="${y0 + 14}" text-anchor="middle">${Ltr}</text>`;
      g += `<text x="${x}" y="${y1 - 6}" text-anchor="middle">${Ltr}</text>`;
    });
    for (let j = 0; j < rows; j++) {
      const y = y0 + (y1 - y0) * ((j + 0.5) / rows);
      g += `<text x="${x0 + 10}" y="${y + 4}" text-anchor="middle">${j + 1}</text>`;
      g += `<text x="${x1 - 10}" y="${y + 4}" text-anchor="middle">${j + 1}</text>`;
    }
    svg.innerHTML = `<g stroke="rgba(28,46,94,.28)" stroke-width="1.2" stroke-dasharray="6 8" fill="none">${g.replace(/<text /g, '<text fill="#1c2e5e" stroke="none" font-size="11" font-weight="800" ')}</g>`;
  }
  function drawBoardAds(b) {
    const box = $("boardAds");
    box.innerHTML = "";
    BUSINESSES.forEach((biz) => {
      const slot = biz.ads && biz.ads[b.id];
      const s = slot && slotRect(b, slot);
      if (!s) return;
      const [l, t, w, h] = s;
      const el = document.createElement("button");
      el.type = "button";
      el.className = "board-ad" + (biz.id === selectedId ? " on" : "");
      el.style.setProperty("--l", l);
      el.style.setProperty("--t", t);
      el.style.setProperty("--w", w);
      el.style.setProperty("--h", h);
      el.style.setProperty("--c", catOf(biz.category).color);
      el.title = biz.name;
      el.setAttribute("aria-label", biz.name + " ad");
      el.addEventListener("click", (e) => { e.stopPropagation(); openBiz(biz.id, true); });
      box.appendChild(el);
    });
  }
  function drawBoardPins(b) {
    const box = $("boardPins");
    box.innerHTML = "";
    visibleList().forEach((biz) => {
      const rec = pinRec(biz, b);
      if (!rec || !rec.on || rec.x == null) return;
      const c = catOf(biz.category);
      const g = displayCode(biz);
      const drawn = true; // centered on the projected/snapped point so teardrops cannot overlap ads
      const el = document.createElement("button");
      el.type = "button";
      el.className = "board-pin drawn" + (biz.id === selectedId ? " on" : "") + (DEBUG ? " debug" : "");
      el.style.setProperty("--x", rec.x);
      el.style.setProperty("--y", rec.y);
      el.style.setProperty("--c", c.color);
      el.dataset.id = biz.id;
      el.title = biz.name;
      el.setAttribute("aria-label", biz.name);
      el.innerHTML = `<div class="wpin${biz.id === selectedId ? " on" : ""}" style="background:${drawn ? "transparent" : c.color};--c:${c.color}"><span>${esc(g.on ? g.code : "•")}</span></div>`;
      if (DEBUG) {
        const cross = document.createElement("i");
        cross.className = "board-debug-cross";
        cross.style.setProperty("--x", rec.x);
        cross.style.setProperty("--y", rec.y);
        box.appendChild(cross);
      }
      el.addEventListener("click", (e) => { e.stopPropagation(); openBiz(biz.id, true); });
      box.appendChild(el);
    });
  }
  function styleBoardPins() {
    qsa(".board-pin").forEach((el) => {
      const on = el.dataset.id === selectedId;
      el.classList.toggle("on", on);
      const pin = el.querySelector(".wpin");
      if (pin) pin.classList.toggle("on", on);
    });
    qsa(".board-ad").forEach((el) => {
      // title holds the name; match by aria
    });
    drawBoardAds(board());
  }
  function showBoard(b, fit) {
    $("boardWrap").hidden = false;
    $("map").hidden = true;
    const { img } = boardEls();
    const src = b.image + (b.image.includes("?") ? "&" : "?") + "v=20261214";
    const needFit = fit !== false || img.getAttribute("src") !== src;
    if (img.getAttribute("src") !== src) {
      img.onload = () => { fitBoard(); };
      img.src = src;
      img.alt = b.label;
    }
    drawBoardGrid(b);
    drawBoardAds(b);
    drawBoardPins(b);
    if (needFit && img.complete) fitBoard();
    bindBoardGestures();
  }

  /* ---------- street (Leaflet) ---------- */
  function resetStreetLayers() {
    if (pinLayer) pinLayer.clearLayers();
    if (gridLayer) gridLayer.clearLayers();
    if (highlightLayer) highlightLayer.clearLayers();
    markers = {};
    if (streetTiles && map) {
      map.removeLayer(streetTiles);
      streetTiles = null;
    }
  }
  function createStreetMap() {
    if (map) return;
    map = L.map($("map"), { minZoom: 11, maxZoom: 19, zoomSnap: 0.5 });
    pinLayer = L.layerGroup().addTo(map);
    gridLayer = L.layerGroup().addTo(map);
    highlightLayer = L.layerGroup().addTo(map);
  }
  function gridIcon(text) {
    return L.divIcon({ className: "", html: `<span class="grid-label">${esc(text)}</span>`, iconSize: [18, 14], iconAnchor: [9, 7] });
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
  function highlightCell(biz) {
    const hl = $("boardHighlight");
    if (hl) hl.innerHTML = "";
    if (highlightLayer) highlightLayer.clearLayers();
    if (!biz) return;
    if (mode === "board") {
      const b = board();
      const rec = pinRec(biz, b);
      const c = catOf(biz.category);
      if (rec && rec.on) {
        const r = boardMapRect(b);
        const cols = b.grid.cols, rows = b.grid.rows;
        const fx = (rec.x - r[0]) / (r[2] - r[0]);
        const fy = (rec.y - r[1]) / (r[3] - r[1]);
        const ci = Math.min(cols - 1, Math.max(0, Math.floor(fx * cols)));
        const ri = Math.min(rows - 1, Math.max(0, Math.floor(fy * rows)));
        const cw = (r[2] - r[0]) / cols, rh = (r[3] - r[1]) / rows;
        const el = document.createElement("div");
        el.className = "board-hl";
        el.style.setProperty("--l", r[0] + ci * cw);
        el.style.setProperty("--t", r[1] + ri * rh);
        el.style.setProperty("--w", cw);
        el.style.setProperty("--h", rh);
        el.style.setProperty("--c", c.color);
        hl.appendChild(el);
      } else if (biz.ads && biz.ads[b.id]) {
        const s = slotRect(b, biz.ads[b.id]);
        if (s) {
          const el = document.createElement("div");
          el.className = "board-hl";
          el.style.setProperty("--l", s[0]);
          el.style.setProperty("--t", s[1]);
          el.style.setProperty("--w", s[2]);
          el.style.setProperty("--h", s[3]);
          el.style.setProperty("--c", c.color);
          hl.appendChild(el);
        }
      }
    } else if (biz.lat != null && map) {
      const b = board();
      const g = streetGridFor(biz.lat, biz.lon, b.street) ? b.street : townGrid(biz);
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
  function showStreet(b, fit) {
    $("boardWrap").hidden = true;
    $("map").hidden = false;
    createStreetMap();
    resetStreetLayers();
    streetTiles = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19
    }).addTo(map);
    drawStreetGrid(b);
    drawStreetPins(b);
    if (fit !== false) fitStreet(b);
    setTimeout(() => map.invalidateSize(), 60);
    styleMarkers();
  }

  function showMap(fit) {
    const b = board();
    if (mode === "board") showBoard(b, fit);
    else showStreet(b, fit);
    if (selectedId) highlightCell(BUSINESSES.find((x) => x.id === selectedId));
    $("legendGrid").textContent = mode === "board"
      ? `On this board, letters A–${letters(b.grid.cols).slice(-1)[0]} run left to right, numbers 1–${b.grid.rows} run top to bottom, over the illustrated map. Off-board places use the street-map grid.`
      : `Letters run west to east, numbers run north to south, over the ${b.town} street view.`;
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
      if (mode === "board") drawBoardPins(board());
      else { pinLayer.clearLayers(); markers = {}; drawStreetPins(board()); styleMarkers(); }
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
    fetch("data/config.json?v=20261214").then((r) => r.json()),
    fetch("data/businesses.json?v=20261214").then((r) => r.json()),
    fetch("data/pins.json?v=20261214").then((r) => r.json())
  ]).then(([cfg, data, pins]) => {
    CONFIG = cfg;
    BUSINESSES = data.businesses;
    PINS = pins;
    CAT = Object.fromEntries(cfg.categories.map((c) => [c.id, c]));
    // deep links from the printed QR codes: ?town=bourne&cat=fitness (cat may be a comma list)
    const params = new URLSearchParams(location.search);
    const TOWNS = { "falmouth": "Falmouth", "woods-hole": "Woods Hole", "woodshole": "Woods Hole", "woods hole": "Woods Hole", "bourne": "Bourne", "mashpee": "Mashpee", "all": "all" };
    const tp = (params.get("town") || "").trim().toLowerCase();
    if (TOWNS[tp]) {
      town = TOWNS[tp];
      boardId = boardForTown(town === "all" ? "Falmouth" : town);
    }
    (params.get("cat") || "").toLowerCase().split(",").map((x) => x.trim()).filter((x) => CAT[x]).forEach((x) => activeCats.add(x));
    bind();
    renderChips();
    syncToggles();
    renderList();
    showMap(true);
    const boot = (location.hash || "").replace(/^#/, "");
    if (boot) {
      const biz = BUSINESSES.find((b) => b.id === boot);
      if (biz) {
        if (biz.town) town = biz.town;
        if (biz.town === "Woods Hole") boardId = "woods-hole-zoom";
        if (biz.town === "Bourne") {
          const hb = CONFIG.boards.find((b) => b.town === "Bourne" && onThisBoard(biz, b));
          boardId = hb ? hb.id : "bourne-downtown";
        }
        if (biz.town === "Mashpee") {
          const mb = CONFIG.boards.find((b) => b.town === "Mashpee" && onThisBoard(biz, b));
          boardId = mb ? mb.id : "mashpee-commons";
        }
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
