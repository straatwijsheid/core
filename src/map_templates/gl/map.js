// The MapLibre map's script (core#45). The card, the lists and the tap card are the Leaflet page's markup; the behaviour follows
// panel.js. popup.js (inlined above) writes the tooltip and popup text of a street.
import * as maplibregl from "./assets/vendor/maplibre-gl.mjs";

const R = JSON.parse(document.getElementById("sw-settings").textContent), G = R.gemeenten;
// without WebGL2 there is no map: say so rather than leave an empty page
if (!document.createElement("canvas").getContext("webgl2")) {
  document.body.innerHTML = '<p id="sw-nomap">This browser cannot draw the map (it needs WebGL2, which may be switched off). ' +
    'More about the project: <a href="https://straatwijsheid.nl/">straatwijsheid.nl</a>.</p>';
  throw new Error("no WebGL2");
}
const P = swPopup(G, R), esc = P.esc, tpl = P.tpl;
const byId = id => G.find(g => g.id === id);
const $ = id => document.getElementById(id);
const all = selector => document.querySelectorAll(selector);

// ---- the street data -------------------------------------------------------------------------------------------------
const pm = new pmtiles.Protocol();
maplibregl.addProtocol("pmtiles", pm.tile);
const tilesUrl = new URL(R.archive, location.href).href;

function showError(text) {
  const box = $("sw-error");
  if (!box.hidden) return;                       // the first message stands: it is the more specific one
  if (text) $("sw-error-text").textContent = text;
  box.hidden = false;
}
// The archive is read with our own range requests, not the library's FetchSource: that one compares ETags, and the host's cache
// nodes give different ETags for one unchanged file. What tells a different build apart here is the file's size, which the page knows.
// The requests stay out of the browser's cache. It holds parts of the file and asks for more "only if unchanged"; after a deploy
// (or from a node with another ETag) the host then answers with the whole file, seen on staging, and a page can be left without
// streets. Within a visit the map keeps what it has read in memory. A request that fails on the network is made once more, unless
// the map itself dropped it.
async function readRange(url, range, signal) {
  const ask = async () => {
    const r = await fetch(url, {signal, cache: "no-store", headers: {Range: range}});
    if (r.status !== 206) {
      if (r.body) r.body.cancel();
      return {status: r.status};
    }
    return {status: 206, total: Number((r.headers.get("Content-Range") || "").split("/")[1]), data: await r.arrayBuffer()};
  };
  return ask().catch(async e => {
    if (signal && signal.aborted) throw e;
    console.warn(`street data ${range}: ${e.message}; asking again`);
    await new Promise(done => setTimeout(done, 500));
    return ask();
  });
}
pm.add(new pmtiles.PMTiles({
  getKey: () => tilesUrl,
  async getBytes(offset, length, signal) {
    const r = await readRange(tilesUrl, `bytes=${offset}-${offset + length - 1}`, signal);
    if (r.status !== 206) throw new Error(`street data: HTTP ${r.status}`);
    if (r.total !== R.archiveBytes) {
      showError("The map has been updated since this page was loaded.");
      throw new Error("street data: a different build");
    }
    return {data: r.data};
  }
}));

// ---- what is shown ---------------------------------------------------------------------------------------------------
const params = new URLSearchParams(location.search);
const asked = (params.get("g") || "").toLowerCase().split(",").filter(byId);          // unknown ids are ignored
const on = {};
G.forEach(g => { on[g.id] = (asked.length ? asked : R.initial).includes(g.id); });
const layers = {streets: true, buurten: true, paths: true, planned: true};
const narrow = window.matchMedia("(max-width: 699px)");
// what the last press was made with: touch has no hover, so a tap gets a card where a mouse click acts at once
let pointer = window.matchMedia("(pointer: coarse)").matches ? "touch" : "mouse";

// streets are drawn in three parts so the panel can switch paths and planned roads on and off:
// p.w is absent for streets, "p" for paths (footway, cycleway, track...), "c" for roads under construction
const PARTS = {streets: "", paths: "p", planned: "c"};
const STREET_ZOOM = R.streetZoom;             // the archive holds no streets below this
const selected = () => G.filter(g => on[g.id]);
function streetFilter(w, coloured) {
  return ["all", ["in", ["get", "gm"], ["literal", selected().map(g => g.id)]],
          w ? ["==", ["get", "w"], w] : ["!", ["has", "w"]], coloured ? ["has", "col"] : ["!", ["has", "col"]]];
}
const GREY_LAYERS = Object.keys(PARTS).map(k => `grey-${k}`), COLOUR_LAYERS = Object.keys(PARTS).map(k => `col-${k}`);

// the layers are part of the style from the start, so the streets do not wait for the basemap's tiles
const buurtLayer = (id, type, more) => ({id, type, source: "sw", "source-layer": "buurten", ...more});
const streetLayers = [false, true].flatMap(coloured => Object.entries(PARTS).map(([k, w]) => ({   // every grey one under every coloured one
  id: `${coloured ? "col" : "grey"}-${k}`, type: "line", source: "sw", "source-layer": "streets", minzoom: STREET_ZOOM, filter: streetFilter(w, coloured),
  paint: coloured ? {"line-color": ["get", "col"], "line-width": 3, "line-opacity": 0.8} : {"line-color": "#9ca3af", "line-width": 1, "line-opacity": 0.5},
})));
const hadHash = location.hash.length > 1;      // read before the map is made: it writes the hash itself
const map = new maplibregl.Map({
  container: "map", center: [5.4515, 51.451], zoom: STREET_ZOOM, hash: true, attributionControl: false,
  dragRotate: false, pitchWithRotate: false,
  style: {
    version: 8,
    sources: {
      osm: {type: "raster", tiles: [R.basemap.url], tileSize: 256, maxzoom: 19, attribution: R.basemap.credit},
      sw: {type: "vector", url: "pmtiles://" + tilesUrl},
    },
    layers: [
      {id: "osm", type: "raster", source: "osm"},
      buurtLayer("buurt-fill", "fill", {paint: {"fill-color": ["case", ["has", "t"], ["get", "c"], "#000000"], "fill-opacity": ["case", ["has", "t"], 0.15, 0]}}),
      buurtLayer("buurt-line", "line", {filter: ["has", "t"], paint: {"line-color": ["get", "c"], "line-width": 1}}),
      buurtLayer("buurt-line-none", "line", {filter: ["!", ["has", "t"]], paint: {"line-color": "#6b7280", "line-width": 1, "line-dasharray": [4, 4]}}),
      ...streetLayers,
      {id: "found", type: "line", source: "sw", "source-layer": "streets", filter: ["==", ["get", "gm"], ""],   // the street a search led to
       paint: {"line-color": "#facc15", "line-width": 7, "line-opacity": 0.9}},
    ],
  },
});
map.touchZoomRotate.disableRotation();
map.keyboard.disableRotation();
// ?embed=1 is for a page that shows the map in a frame. MapLibre cleans the attribution's HTML (an id does not survive), so the
// link is found again by its text.
const EMBED = params.get("embed") === "1", FULL_MAP = "Open full map";
map.addControl(new maplibregl.AttributionControl({compact: false,
  customAttribution: EMBED ? `<a href="${esc(location.pathname)}" target="_blank" rel="noopener">${FULL_MAP}</a>` : undefined}), "bottom-right");
map.addControl(new maplibregl.NavigationControl({showCompass: false}), "bottom-right");
// never an empty map without a word: say so when the street data fails (basemap tile failures are left alone)
map.on("error", e => {
  console.error(e.error || e);
  if (e.sourceId === "sw") showError();
});
$("sw-reload").addEventListener("click", () => location.reload());

let ready = false;                            // layers can be changed once the style is in
function apply(refit) {
  if (ready) {
    for (const [k, w] of Object.entries(PARTS)) {
      for (const [prefix, coloured] of [["grey", false], ["col", true]]) {
        map.setFilter(`${prefix}-${k}`, streetFilter(w, coloured));
        map.setLayoutProperty(`${prefix}-${k}`, "visibility", layers[k] ? "visible" : "none");
      }
    }
    for (const id of ["buurt-fill", "buurt-line", "buurt-line-none"]) map.setLayoutProperty(id, "visibility", layers.buurten ? "visible" : "none");
  }
  renderChips();
  hint();
  if (refit) fitSelection();
}
map.once("style.load", () => { ready = true; apply(false); });

// room to leave at the top left so that what we move to is not under the card
function clearOfCard() {
  const card = $("gm-panel").getBoundingClientRect();
  return narrow.matches ? [12, Math.min(card.bottom + 8, map.getContainer().clientHeight / 3)] : [card.right + 8, 20];
}
function boundsOf(gemeenten) {
  const b = new maplibregl.LngLatBounds();
  gemeenten.forEach(g => { b.extend([g.bounds[0][1], g.bounds[0][0]]); b.extend([g.bounds[1][1], g.bounds[1][0]]); });
  return b;
}
// the view follows the selected gemeenten' streets (the whole region if none are selected)
function fitSelection() {
  // on a wide screen the card covers one corner only: fit to the whole map there; on a narrow one it spans the top, so stay below it
  const top = narrow.matches ? clearOfCard()[1] : 20;
  map.fitBounds(boundsOf(selected().length ? selected() : G), {padding: {top, left: narrow.matches ? 12 : 20, right: 20, bottom: 40}, animate: false});
}
// the first view: the selection, but never so far out that its streets are not drawn (a phone fits a city below that)
function land() {
  fitSelection();
  if (map.getZoom() >= STREET_ZOOM || !selected().length) return;
  map.jumpTo({center: boundsOf([selected()[0]]).getCenter(), zoom: STREET_ZOOM});
}
// further out there are no streets to draw: say so, with the way back
function hint() {
  const button = $("sw-zoomin");
  button.hidden = !(selected().length && map.getZoom() < STREET_ZOOM);
  document.body.classList.toggle("sw-far", !button.hidden);
  button.style.top = narrow.matches ? `${$("gm-panel").getBoundingClientRect().bottom + 8}px` : "";   // the card's height follows its tags
}
map.on("zoom", hint);
map.on("resize", hint);
$("sw-zoomin").addEventListener("click", () => map.easeTo({zoom: STREET_ZOOM}));

// ---- tags and the list -----------------------------------------------------------------------------------------------
function sync() {
  all(".gm-check").forEach(c => { c.checked = on[c.dataset.g]; });
}
// one tag per shown gemeente, the most recently added ones first in line; the rest are counted and live in the full list
let recent = [];
const CHIPS = 3;
function renderChips() {
  recent = recent.filter(id => on[id]);
  selected().forEach(g => { if (!recent.includes(g.id)) recent.push(g.id); });
  const shown = recent.slice(-CHIPS), more = recent.length - shown.length;
  let html = shown.map(id => {
    const name = esc(byId(id).name);
    return `<button type="button" class="sw-chip" data-g="${esc(id)}" aria-label="Remove ${name}" title="Remove ${name}">${name} <span aria-hidden="true">✕</span></button>`;
  }).join("");
  if (more > 0) html += `<button type="button" class="sw-chip sw-chip-more" data-more="1">+${Number(more)} more</button>`;
  if (!recent.length) html = '<span class="sw-muted">No gemeente shown</span>';
  const box = $("gm-chips");
  if (box.innerHTML !== html) box.innerHTML = html;
}
const fold = t => String(t).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

// ---- panels: the gemeente list, layers and legend open on request, one at a time -------------------------------------
let opener = null;
function closePanels(refocus) {
  all(".sw-pop").forEach(el => { el.hidden = true; });
  all("[data-panel]").forEach(b => b.setAttribute("aria-expanded", "false"));
  document.body.classList.remove("sw-open");
  if (refocus && opener && opener.isConnected) opener.focus();
}
function openPanel(id, from) {
  const el = $(id), wasOpen = !el.hidden;
  closePanels(); closeTap();
  if (wasOpen) return;
  opener = from; el.hidden = false; document.body.classList.add("sw-open");
  all(`[data-panel="${id}"]`).forEach(b => b.setAttribute("aria-expanded", "true"));
  // focus the close button, not the filter: on a phone, focusing a text box would open the keyboard over the list
  el.querySelector(".sw-close").focus();
}
all("[data-panel]").forEach(b => b.addEventListener("click", () => openPanel(b.dataset.panel, b)));
all(".sw-close").forEach(b => b.addEventListener("click", () => closePanels(true)));
$("gm-chips").addEventListener("click", e => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.more) return openPanel("gm-list", $("gm-all"));
  on[b.dataset.g] = false; sync(); apply(false);                 // removing a tag leaves the view where it is
});
$("gm-filter").addEventListener("input", function () {
  const q = fold(this.value.trim());
  all("#gm-list .gm-row").forEach(row => { row.hidden = !!q && !fold(byId(row.querySelector(".gm-check").dataset.g).name).includes(q); });
});
all(".gm-check").forEach(c => c.addEventListener("change", () => { on[c.dataset.g] = c.checked; apply(true); }));
all(".gm-only").forEach(a => a.addEventListener("click", e => {
  e.preventDefault();
  G.forEach(g => { on[g.id] = g.id === a.dataset.g; });
  sync(); apply(false); land();                 // "only" is a request to see that gemeente's streets
}));
all(".ly-check").forEach(c => c.addEventListener("change", () => { layers[c.dataset.l] = c.checked; apply(false); }));

// ---- the tap card: what a buurt of a gemeente that is not shown is, and the button that shows it ----------------------
let tapped = null;
const tap = $("sw-tap");
const noTheme = p => p.o ? "No naming theme (no named streets here)." : "Naming theme not yet analysed.";
function showTap(p) {
  const g = byId(p.gm);
  closePanels(); tapped = p.gm;
  tap.querySelector(".sw-tap-name b").textContent = p.n;
  tap.querySelector(".sw-tap-name span").textContent = g.name;
  tap.querySelector(".sw-tap-text").textContent = p.t !== undefined ? p.t : noTheme(p);
  $("sw-tap-add").textContent = `Show the ${g.streets.toLocaleString("en")} streets of ${g.name}`;
  tap.hidden = false; document.body.classList.add("sw-tapping");
}
function closeTap() { tap.hidden = true; tapped = null; document.body.classList.remove("sw-tapping"); }
// a click on a buurt of a gemeente that is not shown adds it to the selection; the view stays where the user is looking
function addGemeente(id) {
  if (on[id] === false) { on[id] = true; sync(); apply(false); }
}
$("sw-tap-add").addEventListener("click", () => { const id = tapped; closeTap(); addGemeente(id); });
$("sw-tap-close").addEventListener("click", closeTap);
document.addEventListener("keydown", e => { if (e.key === "Escape") { closePanels(true); closeTap(); closePopup(); tip.remove(); } });

// ---- pointing at the map ---------------------------------------------------------------------------------------------
// The visible line is thin; what can be pointed at is wider. An identified (coloured) street wins within 5 px, so a grey one
// running alongside never takes it; otherwise any street within 7 px.
function around(point, r, layerIds) {
  if (!ready || map.getZoom() < STREET_ZOOM) return null;
  const box = [[point.x - r, point.y - r], [point.x + r, point.y + r]];
  return map.queryRenderedFeatures(box, {layers: layerIds})[0] || null;
}
const streetAt = point => around(point, 5, COLOUR_LAYERS) || around(point, 7, GREY_LAYERS) || around(point, 7, COLOUR_LAYERS);
function buurtAt(point) {
  if (!ready || !layers.buurten) return null;
  const f = map.queryRenderedFeatures(point, {layers: ["buurt-fill"]})[0];
  return f ? f.properties : null;
}
const asStreet = f => ({properties: {...f.properties, g: f.properties.gm}});       // popup.js knows a street's gemeente as `g`

const tip = new maplibregl.Popup({closeButton: false, closeOnClick: false, focusAfterOpen: false, className: "street-tip", maxWidth: "340px", offset: 10});
let popup = null;
function closePopup() { if (popup) { popup.remove(); popup = null; } }
// A popup opens upwards, as on the Leaflet page, and the map then moves just far enough to show all of it, clear of the card.
// (Left to choose its own side, MapLibre keeps inside the map but not out from under the card.)
function openPopup(at, html) {
  closePopup(); tip.remove();
  popup = new maplibregl.Popup({maxWidth: "320px", focusAfterOpen: false, anchor: "bottom"}).setLngLat(at).setHTML(html).addTo(map);
  keepInView(popup);
}
function keepInView(p) {
  if (map.isMoving()) return map.once("moveend", () => { if (p === popup) keepInView(p); });   // a search is still on its way there
  const el = p.getElement().getBoundingClientRect(), box = map.getContainer().getBoundingClientRect();
  const card = $("gm-panel").getBoundingClientRect(), edge = 8, floor = box.bottom - 36;      // 36: the credit and footer lines
  let dx = Math.max(0, box.left + edge - el.left) || Math.min(0, box.right - edge - el.right);   // how far the popup has to move
  let dy = Math.max(0, box.top + edge - el.top) || Math.min(0, floor - el.bottom);
  if (el.left + dx < card.right + edge && el.right + dx > card.left && el.top + dy < card.bottom + edge) {
    const right = card.right + edge - el.left, down = card.bottom + edge - el.top;
    if (!narrow.matches && right < down && el.right + right <= box.right - edge) dx = right;
    else dy = down;
  }
  if (dx || dy) map.panBy([-dx, -dy], {duration: 250});
}
function buurtTip(p) {
  const text = p.t !== undefined ? `${esc(p.n)}: ${esc(p.t)}`
    : `${esc(p.n)} (${esc(p.w)}): ${p.o ? "no theme assigned (no named streets here)" : "naming theme not yet analyzed"}`;
  return on[p.gm] ? text : `${text}<br><small>Click to also show the streets of ${esc(byId(p.gm).name)}</small>`;
}
map.getCanvasContainer().addEventListener("pointerdown", e => { pointer = e.pointerType || pointer; }, true);
map.on("mousemove", e => {
  if (pointer !== "mouse" && !window.matchMedia("(hover: hover)").matches) return;     // a tap also fires mouse events
  const street = streetAt(e.point), buurt = street ? null : buurtAt(e.point);
  map.getCanvas().style.cursor = street || buurt ? "pointer" : "";
  if (street) tip.setLngLat(e.lngLat).setHTML(tpl(asStreet(street), true)).addTo(map);
  else if (buurt) tip.setLngLat(e.lngLat).setHTML(buurtTip(buurt)).addTo(map);
  else tip.remove();
});
map.on("mouseout", () => tip.remove());
map.on("movestart", () => tip.remove());
map.on("click", e => {
  chosen++; closePanels(); closeTap(); tip.remove(); clearFound();
  const street = streetAt(e.point);
  if (street) return openPopup(e.lngLat, tpl(asStreet(street)));
  closePopup();
  const p = buurtAt(e.point);
  if (!p) return;
  if (on[p.gm] === false) return pointer === "mouse" ? addGemeente(p.gm) : showTap(p);
  if (p.t !== undefined) openPopup(e.lngLat, `<b>${esc(p.n)}</b> (${esc(p.w)})<br>${esc(p.t)}<br>confidence: ${esc(p.f)}`);
});

// ---- search: gemeente (from the settings), buurt and street -------------------------------------------------------------
// The names are read the first time the box is used; where a name is, when a result is chosen (map_gl.search_files has the format).
// A row is {name, g, i (its place in that gemeente's file), way, f (folded name)}.
let index = null, indexLoading = false, hits = [], act = -1;
const qbox = $("gm-q"), results = $("gm-results");
const note = text => { results.innerHTML = `<div class="gm-none">${text}</div>`; hint(); };
async function loadSearch() {
  if (index || indexLoading) return;
  indexLoading = true;
  try {
    const r = await fetch(R.search);
    if (!r.ok) throw new Error(`search index: HTTP ${r.status}`);
    const data = {s: [], b: [], v: {}};
    for (const [g, v, streets, ways, buurten] of await r.json()) {
      data.v[g] = v;
      if (streets) streets.split("\n").forEach((name, i) => data.s.push({name, g, i, way: ways[i] === "-" ? "" : ways[i], f: fold(name)}));
      if (buurten) buurten.split("\n").forEach((name, i) => data.b.push({name, g, i, f: fold(name)}));
    }
    index = data;
    runSearch();
  } catch (e) {
    console.error(e);
    note("search index failed to load");
  }
  indexLoading = false;                           // after a failure the next keystroke tries again
}
// prefix matches first, then matches inside a word; shorter names first within each
function find(list, q, max, name) {
  const first = [], inside = [];
  for (const item of list) {
    const k = name(item).indexOf(q);
    if (k === 0) first.push(item); else if (k > 0) inside.push(item);
  }
  const shorter = (a, b) => name(a).length - name(b).length;
  return [...first.sort(shorter), ...inside.sort(shorter)].slice(0, max);
}
const boxFiles = {};                               // gemeente id -> a promise of its search/<id>.json
function boxes(g) {
  if (!boxFiles[g]) {
    boxFiles[g] = fetch(R.search.replace(/search\.json.*/, `search/${g}.json?v=${index.v[g]}`)).then(r => {
      if (!r.ok) throw new Error(`search places of ${g}: HTTP ${r.status}`);
      return r.json();
    });
    boxFiles[g].catch(() => { delete boxFiles[g]; });     // after a failure the next choice tries again
  }
  return boxFiles[g];
}
const where = r => `<small>${esc(byId(r.g).name)}${r.way === "p" ? ", path" : r.way === "c" ? ", under construction" : ""}</small>`;
function runSearch() {
  const q = fold(qbox.value.trim());
  hits = []; act = -1;
  if (q.length < 2) { results.innerHTML = ""; return hint(); }
  if (!index) { note("loading…"); return loadSearch(); }
  for (const g of find(G, q, 5, g => fold(g.name))) hits.push({kind: "Gemeente", label: esc(g.name), g: g.id, bounds: boundsOf([g])});
  for (const r of find(index.b, q, 8, r => r.f)) hits.push({kind: "Buurt", label: `${esc(r.name)} ${where(r)}`, g: r.g, i: r.i});
  for (const r of find(index.s, q, 12, r => r.f)) hits.push({kind: "Street", label: `${esc(r.name)} ${where(r)}`, g: r.g, i: r.i, name: r.name, way: r.way});
  let html = "", last = "";
  hits.forEach((x, i) => {
    if (x.kind !== last) { html += `<div class="gm-grp">${x.kind}</div>`; last = x.kind; }
    html += `<div class="gm-hit" data-i="${i}">${x.label}</div>`;
  });
  if (!html) return note("nothing found");
  results.innerHTML = html;
  hint();                                         // on a phone the hint sits under the card, which just changed height
}

// the found street is drawn over in yellow and its popup opens once its tile has arrived
let waiting = null;
function clearFound() {
  if (waiting) { map.off("render", waiting); waiting = null; }
  if (ready) map.setFilter("found", ["==", ["get", "gm"], ""]);
}
function showFound(x) {
  const filter = ["all", ["==", ["get", "gm"], x.g], ["==", ["get", "n"], x.name], x.way ? ["==", ["get", "w"], x.way] : ["!", ["has", "w"]]];
  if (ready) map.setFilter("found", filter);
  const at = new maplibregl.LngLatBounds(x.bounds[0], x.bounds[1]).getCenter();
  waiting = () => {
    const f = map.querySourceFeatures("sw", {sourceLayer: "streets", filter})[0];
    if (!f) return;
    map.off("render", waiting); waiting = null;
    openPopup(at, tpl(asStreet(f)));
  };
  map.on("render", waiting);
  map.triggerRepaint();
}
function setLayer(name, show) {
  layers[name] = show;
  all(`.ly-check[data-l="${name}"]`).forEach(c => { c.checked = show; });
}
let chosen = 0;                                    // counts choices and map clicks, so that a slow one cannot arrive after a later one
async function go(x) {
  const mine = ++chosen;
  if (!x.bounds) {                                // a buurt or a street: its place is in the gemeente's own file
    let b;
    try {
      const places = await boxes(x.g);
      b = places[x.kind === "Street" ? "s" : "b"][x.i];
    } catch (e) {
      console.error(e);
      if (mine === chosen) note("search index failed to load");
      return;
    }
    if (mine !== chosen) return;
    x = {...x, bounds: [[b[1], b[0]], [b[3], b[2]]]};
  }
  clearFound(); closeTap(); closePanels(); closePopup();
  on[x.g] = true; sync();                         // the result's gemeente joins those shown ("only" in the list replaces)
  if (x.kind === "Buurt") setLayer("buurten", true);
  if (x.kind === "Street") setLayer(Object.keys(PARTS).find(k => PARTS[k] === x.way), true);   // a found street is always shown
  results.innerHTML = "";
  if (x.kind === "Gemeente") qbox.value = "";
  apply(false);
  if (narrow.matches) qbox.blur();                // puts the phone keyboard away
  const [left, top] = clearOfCard();
  // one zoom level less than the Leaflet page's numbers: MapLibre counts tiles of twice the size
  const camera = map.cameraForBounds(x.bounds, {padding: {left: left + 30, top: top + 30, right: 40, bottom: 60}, maxZoom: x.kind === "Street" ? 16 : 14});
  if (!camera) return;
  camera.zoom = Math.max(camera.zoom, STREET_ZOOM);   // never so far out that the streets are not drawn (a long street, a large gemeente)
  map.easeTo(camera);
  if (x.kind === "Street") showFound(x);
}
qbox.addEventListener("focus", loadSearch);
qbox.addEventListener("input", runSearch);
qbox.addEventListener("keydown", e => {
  const items = results.querySelectorAll(".gm-hit");
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    if (!items.length) return;
    act = (act + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
    items.forEach((item, i) => item.classList.toggle("act", i === act));
    items[act].scrollIntoView({block: "nearest"});
  } else if (e.key === "Enter" && hits.length) {
    e.preventDefault();
    go(hits[Math.max(act, 0)]);
  } else if (e.key === "Escape") {
    qbox.value = ""; results.innerHTML = ""; clearFound(); hint();
  }
});
results.addEventListener("click", e => {
  const el = e.target.closest(".gm-hit");
  if (el) go(hits[Number(el.dataset.i)]);
});

if (EMBED) {
  document.body.classList.add("sw-embed");
  $("sw-home").target = "_blank";                 // not inside the frame
  map.getContainer().addEventListener("click", e => {       // the full map opens with the same gemeenten
    const a = e.target.closest(".maplibregl-ctrl-attrib a");
    if (a && a.textContent === FULL_MAP) a.href = location.pathname + (recent.length ? "?g=" + recent.join(",") : "");
  }, true);
}

// ---- start -----------------------------------------------------------------------------------------------------------
const foot = document.querySelector(".sw-foot");
if (foot) $("sw-credits").textContent = foot.textContent;
sync();
all(".ly-check").forEach(c => { c.checked = layers[c.dataset.l]; });
renderChips();
if (!hadHash) land();                        // a shared or reloaded view (#zoom/lat/lon) is kept as it is
hint();
window.swMap = map;                          // for checks in the browser console
