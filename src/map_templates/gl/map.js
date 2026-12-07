import * as maplibregl from "./assets/vendor/maplibre-gl.mjs";

const reg = JSON.parse(document.getElementById("sw-settings").textContent);
const params = new URLSearchParams(location.search);
// without WebGL2 there is no map: say so rather than leave an empty page
if (!document.createElement("canvas").getContext("webgl2")) {
  document.body.innerHTML = '<p id="sw-nomap">This browser cannot draw the map (it needs WebGL2, which may be switched off). ' +
    'More about the project: <a href="https://straatwijsheid.nl/">straatwijsheid.nl</a>.</p>';
  throw new Error("no WebGL2");
}
const pm = new pmtiles.Protocol();
maplibregl.addProtocol("pmtiles", pm.tile);
const tilesUrl = new URL(reg.archive, location.href).href;

function showError(text) {
  const box = document.getElementById("sw-error");
  if (!box.hidden) return;                       // the first message stands: it is the more specific one
  if (text) document.getElementById("sw-error-text").textContent = text;
  box.hidden = false;
}
// The archive is read with our own range requests, not the library's FetchSource: that one compares ETags, and the host's cache
// nodes give different ETags for one unchanged file. What tells a different build apart here is the file's size, which the page knows.
// Chrome on Windows is kept from caching the ranges, as the library does for it.
const noStore = /Windows/.test(navigator.userAgent) && /Chrome|Edg/.test(navigator.userAgent);
pm.add(new pmtiles.PMTiles({
  getKey: () => tilesUrl,
  async getBytes(offset, length, signal) {
    const r = await fetch(tilesUrl, {signal, cache: noStore ? "no-store" : "default", headers: {Range: `bytes=${offset}-${offset + length - 1}`}});
    if (r.status !== 206) throw new Error(`street data: HTTP ${r.status}`);
    if (Number((r.headers.get("Content-Range") || "").split("/")[1]) !== reg.archiveBytes) {
      showError("The map has been updated since this page was loaded.");
      throw new Error("street data: a different build");
    }
    return {data: await r.arrayBuffer()};
  }
}));
const esc = t => String(t).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));

const known = new Set(reg.gemeenten.map(g => g.id));
const asked = (params.get("g") || "").split(",").filter(id => known.has(id));   // unknown ids are ignored
let selected = new Set(asked.length ? asked : reg.initial);
// streets are drawn from this zoom up (the archive holds none below it), so the page never lands further out
const STREET_ZOOM = reg.streetZoom;
const hadHash = location.hash.length > 1;      // a shared or reloaded view (#zoom/lat/lon) is kept as it is
const map = new maplibregl.Map({
  container: "map", center: [5.4515, 51.451], zoom: STREET_ZOOM, hash: true, attributionControl: {compact: false},
  style: {
    version: 8,
    sources: {
      osm: {type: "raster", tiles: [reg.basemap.url], tileSize: 256, maxzoom: 19,
            attribution: reg.basemap.credit + " | Data: OpenStreetMap (ODbL), CBS/PDOK (CC-BY 4.0), Wikidata (CC0)"},
      sw: {type: "vector", url: "pmtiles://" + tilesUrl}
    },
    layers: [{id: "osm", type: "raster", source: "osm"}]
  }
});
map.addControl(new maplibregl.NavigationControl({showCompass: false}), "bottom-right");
// never an empty map without a word: say so when the street data fails (basemap tile failures are left alone)
map.on("error", e => {
  console.error(e.error || e);
  if (e.sourceId === "sw") showError();
});
document.getElementById("sw-reload").addEventListener("click", () => location.reload());

const wIs = v => v === "" ? ["!", ["has", "w"]] : ["==", ["get", "w"], v];
const inSel = () => ["in", ["get", "gm"], ["literal", [...selected]]];
// street parts: streets (no w), paths (w=p), planned roads (w=c); coloured = identified (has col)
const parts = {streets: "", paths: "p", planned: "c"};

map.on("load", () => {
  map.addLayer({id: "buurt-fill", type: "fill", source: "sw", "source-layer": "buurten", filter: ["has", "t"],
                paint: {"fill-color": ["get", "c"], "fill-opacity": 0.15}});
  map.addLayer({id: "buurt-line", type: "line", source: "sw", "source-layer": "buurten",
                paint: {"line-color": ["case", ["has", "t"], ["get", "c"], "#6b7280"], "line-width": 1}});
  for (const [k, w] of Object.entries(parts)) {
    const base = ["all", inSel(), wIs(w)];
    map.addLayer({id: `grey-${k}`, type: "line", source: "sw", "source-layer": "streets", minzoom: STREET_ZOOM,
                  filter: [...base, ["!", ["has", "col"]]], paint: {"line-color": "#9ca3af", "line-width": 1, "line-opacity": 0.5}});
    map.addLayer({id: `col-${k}`, type: "line", source: "sw", "source-layer": "streets", minzoom: STREET_ZOOM,
                  filter: [...base, ["has", "col"]], paint: {"line-color": ["get", "col"], "line-width": 3, "line-opacity": 0.8}});
    map.addLayer({id: `hit-${k}`, type: "line", source: "sw", "source-layer": "streets", minzoom: STREET_ZOOM,
                  filter: base, paint: {"line-width": 12, "line-opacity": 0}});
  }
  applySelection();
  if (!hadHash) land();
});

function applySelection() {
  for (const [k, w] of Object.entries(parts)) {
    const base = ["all", inSel(), wIs(w)];
    map.setFilter(`grey-${k}`, [...base, ["!", ["has", "col"]]]);
    map.setFilter(`col-${k}`, [...base, ["has", "col"]]);
    map.setFilter(`hit-${k}`, base);
  }
  document.getElementById("stats").textContent =
    `${selected.size} gemeente${selected.size === 1 ? "" : "n"} shown, ${reg.gemeenten.filter(g => selected.has(g.id)).reduce((a, g) => a + g.streets, 0).toLocaleString()} streets`;
}
function fitSelected() {
  const gs = reg.gemeenten.filter(g => selected.has(g.id));
  if (!gs.length) return;
  const b = new maplibregl.LngLatBounds();
  gs.forEach(g => { b.extend([g.bounds[0][1], g.bounds[0][0]]); b.extend([g.bounds[1][1], g.bounds[1][0]]); });
  map.fitBounds(b, {padding: 40, animate: false});
}

// the first view: the selection, but never so far out that its streets are not drawn (a phone fits a city below that)
function land() {
  fitSelected();
  if (map.getZoom() >= STREET_ZOOM) return;
  const g = reg.gemeenten.find(x => selected.has(x.id));
  if (g) map.jumpTo({center: [(g.bounds[0][1] + g.bounds[1][1]) / 2, (g.bounds[0][0] + g.bounds[1][0]) / 2], zoom: STREET_ZOOM});
}

// the same text as the Leaflet map's tooltip and popup (src/map_templates/panel.js)
function body(p, brief) {
  const tier = p.t ? `<br><span class="sw-muted">Evidence tier ${p.t}: ${esc(reg.tiers[p.t])}</span>` : "";
  let h = `<b>${esc(p.n)}</b><br>`;
  if (p.e === undefined) {
    if (p.t === undefined || p.t === 5) return h + esc(reg.unresolved) + (p.t === 5 && p.c && p.c !== "unresolved" ? `<br>Best guess: ${esc(p.c)}/${esc(p.s || "")}` : "") + tier;
    return h + `No specific namesake identified<br>Kind: ${esc(p.c)}${p.s ? "/" + esc(p.s) : ""}` + tier;
  }
  h += `Likely named after: <b>${esc(p.e)}</b>` + (p.d ? " &mdash; " + esc(brief && p.d.length > 200 ? p.d.slice(0, 200).replace(/ +[^ ]*$/, "") + "…" : p.d) : "");
  if (p.u && !brief && /^https?:\/\//.test(p.u)) h += ` &nbsp;<a href="${esc(p.u)}" target="_blank" rel="noopener">[source]</a>`;
  return h + `<br>Category: ${esc(p.c)}/${esc(p.s || "")}` + (p.b === "wikidata_unconfirmed" ? "" : ` &middot; confidence: ${esc(p.l)} (${esc(p.f)})`)
    + `<br>Basis: ${esc(reg.basis[p.b] || p.b || "unknown")}` + tier;
}

const tip = new maplibregl.Popup({closeButton: false, closeOnClick: false, offset: 8});
const hitLayers = Object.keys(parts).map(k => `hit-${k}`);
map.on("mousemove", e => {
  const f = map.queryRenderedFeatures(e.point, {layers: hitLayers})[0];
  map.getCanvas().style.cursor = f ? "pointer" : "";
  if (f) tip.setLngLat(e.lngLat).setHTML(body(f.properties, true)).addTo(map); else tip.remove();
});
map.on("click", e => {
  const f = map.queryRenderedFeatures(e.point, {layers: hitLayers})[0];
  if (f) { tip.remove(); new maplibregl.Popup().setLngLat(e.lngLat).setHTML(body(f.properties, false)).addTo(map); return; }
  const b = map.queryRenderedFeatures(e.point, {layers: ["buurt-fill", "buurt-line"]})[0];
  if (b && !selected.has(b.properties.gm)) { selected.add(b.properties.gm); applySelection(); syncList(); }
});

for (const [k] of Object.entries(parts)) {
  document.getElementById("l-" + k).addEventListener("change", ev => {
    for (const p of ["grey", "col", "hit"]) map.setLayoutProperty(`${p}-${k}`, "visibility", ev.target.checked ? "visible" : "none");
  });
}
document.getElementById("l-buurten").addEventListener("change", ev => {
  for (const id of ["buurt-fill", "buurt-line"]) map.setLayoutProperty(id, "visibility", ev.target.checked ? "visible" : "none");
});

const list = document.getElementById("list");
function syncList() {
  const f = document.getElementById("filter").value.trim().toLowerCase();
  list.textContent = "";
  for (const g of reg.gemeenten) {
    if (f && !g.name.toLowerCase().includes(f)) continue;
    // built as elements, not markup: nothing from the settings is read as HTML
    const l = document.createElement("label"), box = document.createElement("input"), count = document.createElement("span");
    box.type = "checkbox";
    box.dataset.g = g.id;
    box.checked = selected.has(g.id);
    count.className = "sw-muted";
    count.textContent = g.streets.toLocaleString();
    l.append(box, ` ${g.name} `, count);
    list.appendChild(l);
  }
}
list.addEventListener("change", ev => {
  const g = ev.target.dataset.g;
  if (ev.target.checked) selected.add(g); else selected.delete(g);
  applySelection();
  if (ev.target.checked) fitSelected();
});
document.getElementById("filter").addEventListener("input", syncList);
syncList();
window.swMap = map;   // for checks in the browser console
