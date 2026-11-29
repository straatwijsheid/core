
    window.addEventListener('load', function () {
      var map = window[__MAP__], G = __REGISTRY__, R = __RENDER__, INITIAL = __INITIAL__;
      var on = {}, layers = {streets: true, buurten: true, paths: true, planned: true}, built = {}, loading = {};
      G.forEach(function (g) { on[g.id] = INITIAL.indexOf(g.id) >= 0; });

      var esc = function (t) { return String(t).replace(/[&<>"']/g,
        function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]; }); };
      // a street the gemeente's review sheet asks about links to it (its own buurt); other tier 3-5 streets get the general call to contribute
      var help = function (p, brief) {
        if (brief || !p.t || p.t < 3) return "";
        var g = p.a !== undefined && G.filter(function (x) { return x.id === p.g; })[0];
        if (g && g.rv) return "<br><a href='" + R.sheetBase + g.rv + "#" + esc(p.a) + "' target='_blank' rel='noopener'>Know who this is? Answer in the review sheet for " + esc(g.name) + "</a>";
        return "<br><a href='" + R.reviewUrl + "' target='_blank' rel='noopener'>Know who this is? Help name it</a>";
      };
      var tpl = function (f, brief) {   // brief = hover tooltip: description shortened, no link (it cannot be clicked there); the click popup has it all
        var p = f.properties, h = "<b>" + esc(p.n) + "</b><br>";
        var tier = p.t ? "<br><span style='color:#555'>Evidence tier " + p.t + ": " + esc(R.tiers[p.t]) + "</span>" : "";
        if (p.e === undefined) {
          if (p.t === undefined || p.t === 5) return h + R.unresolved + (p.t === 5 && p.c && p.c !== "unresolved" ? "<br>Best guess: " + esc(p.c) + "/" + esc(p.s || "") : "") + tier + help(p, brief);
          return h + "No specific namesake identified<br>Kind: " + esc(p.c) + (p.s ? "/" + esc(p.s) : "") + tier + help(p, brief);
        }
        h += "Likely named after: <b>" + esc(p.e) + "</b>" + (p.d ? " &mdash; " + esc(brief && p.d.length > 200 ? p.d.slice(0, 200).replace(/ +[^ ]*$/, "") + "&hellip;" : p.d) : "");
        if (p.u && !brief) h += ' &nbsp;<a href="' + esc(p.u) + '" target="_blank" rel="noopener">[source]</a>';
        return h + "<br>Category: " + esc(p.c) + "/" + esc(p.s || "") + " &middot; confidence: " + p.l + " (" + p.f
          + ")<br>Basis: " + esc(R.basis[p.b] || p.b || "unknown") + tier;
      };
      // Visual line and hover/click zone are separate: the visible line stays thin and
      // faint (non-interactive), while an invisible, wider line on top catches the
      // mouse. Gray hit zones go under the colored ones so a gray street never
      // steals hover from a colored one it runs alongside.
      function buildPart(data, want) {
        var grp = L.featureGroup();
        var isColored = function (f) { return f.properties.k !== undefined; };
        var hits = function (keep, weight) {
          return L.geoJson(data, {
            filter: function (f) { return want(f) && keep(f); },
            style: function () { return {weight: weight, opacity: 0, fill: false}; },
            onEachFeature: function (f, l) {
              l.bindTooltip(tpl(f, true), {sticky: true, direction: "auto", className: "street-tip"});
              l.bindPopup(tpl(f), {maxWidth: 320});
            }
          });
        };
        hits(function (f) { return !isColored(f); }, 14).addTo(grp);
        L.geoJson(data, {
          filter: want,
          interactive: false,
          style: function (f) { return isColored(f) ? {color: R.palette[f.properties.k], weight: 3, opacity: 0.8} : R.gray; }
        }).addTo(grp);
        hits(isColored, 9).addTo(grp);
        return grp;
      }
      // streets are drawn in three parts so the panel can switch paths and planned roads on and off:
      // p.w is absent for streets, "p" for paths (footway, cycleway, track...), "c" for roads under construction
      function buildStreets(data) {
        var grp = L.featureGroup(), parts = {};
        [["s", function (f) { return !f.properties.w; }], ["p", function (f) { return f.properties.w === "p"; }],
         ["c", function (f) { return f.properties.w === "c"; }]].forEach(function (d) { parts[d[0]] = buildPart(data, d[1]); });
        grp.parts = parts;
        return grp;
      }
      function syncParts(grp) {
        Object.keys(grp.parts).forEach(function (k) {
          var show = k === "s" ? layers.streets : (k === "p" ? layers.paths : layers.planned), part = grp.parts[k];
          if (show && !grp.hasLayer(part)) grp.addLayer(part);
          if (!show && grp.hasLayer(part)) grp.removeLayer(part);
        });
      }
      // buurt polygons: p.t = theme text, p.c = colour; no p.t means no theme (p.o says why)
      function buildBuurten(data) {
        return L.geoJson(data, {
          style: function (f) {
            var p = f.properties;
            return p.t === undefined ? {fillOpacity: 0, color: "#6b7280", weight: 1, dashArray: "4"}
                                     : {fillColor: p.c, color: p.c, weight: 1, fillOpacity: 0.15};
          },
          onEachFeature: function (f, l) {
            var p = f.properties;
            // a gemeente that is not shown yet is offered in the tooltip; the text is worked out each time it opens
            var tip = function (text) {
              return function () {
                return on[p.g] ? text : text + "<br><small>Click to also show the streets of " + esc(gname[p.g]) + "</small>";
              };
            };
            // a click either loads the gemeente (and leaves nothing pinned on screen) or, once it is shown, opens the buurt's popup
            l.on("click", function (e) {
              if (on[p.g] === false) {
                addGemeente(p.g);
                l.closeTooltip();
                var el = l.getElement(); if (el && el.blur) el.blur();    // a clicked shape keeps focus, which would keep its tooltip open
              } else if (p.t !== undefined) {
                L.popup().setLatLng(e.latlng).setContent("<b>" + esc(p.n) + "</b> (" + esc(p.w) + ")<br>" + esc(p.t) + "<br>confidence: " + p.f).openOn(map);
              }
            });
            if (p.t === undefined) {
              l.bindTooltip(tip(esc(p.n) + " (" + esc(p.w) + "): " + (p.o ? "no theme assigned (no named streets here)"
                : "naming theme not yet analyzed")), {sticky: true, className: "street-tip"});
            } else {
              l.bindTooltip(tip(esc(p.n) + ": " + esc(p.t)), {sticky: true, className: "street-tip"});
            }
          }
        });
      }
      function countLabel(name) { return document.querySelector('.gm-count[data-g="' + name.replace(/"/g, '\"') + '"]'); }
      // Data files are shipped twice: plain .js (works when the page is opened from disk) and a
      // pre-gzipped .js.gz (about 5x smaller; used over http(s) where fetch + DecompressionStream
      // are available). Any failure on the gzip path falls back to the plain script.
      function loadScript(url, ok, fail) {
        function plain() {
          var sc = document.createElement("script");
          sc.src = url; sc.onload = ok; sc.onerror = function () { fail(url); };
          document.head.appendChild(sc);
        }
        if (!/^https?:$/.test(location.protocol) || !window.DecompressionStream || !window.fetch) return plain();
        fetch(url + ".gz").then(function (r) {
          if (!r.ok) throw new Error(r.status);
          return new Response(r.body.pipeThrough(new DecompressionStream("gzip"))).text();
        }).then(function (code) {
          var sc = document.createElement("script");
          sc.text = code;               // inline scripts run synchronously on insertion
          document.head.appendChild(sc);
          ok();
        }, plain);                      // only a fetch/decompress failure falls back, not an error in ok()
      }
      function load(g) {
        if (built[g.id]) return Promise.resolve(built[g.id]);
        if (loading[g.id]) return loading[g.id];
        var lab = countLabel(g.id), orig = lab && lab.textContent;
        if (lab) lab.textContent = "loading…";
        return loading[g.id] = new Promise(function (resolve, reject) {
          loadScript("data/" + g.id + ".js", function () {
            var d = window.GM_DATA[g.id];
            d.features.forEach(function (f) { if (f.properties.a !== undefined) f.properties.g = g.id; });   // which gemeente's sheet the street's anchor belongs to
            built[g.id] = buildStreets(d);
            if (lab) lab.textContent = orig;
            resolve(built[g.id]);
          }, function (url) {
            delete loading[g.id];
            if (lab) lab.textContent = "failed to load";
            reject(new Error("could not load " + url));
          });
        });
      }

      // Buurt polygons for every gemeente come from one file loaded at startup; the gemeente
      // selector only controls which gemeenten' streets are loaded and drawn.
      var buurtLayer = null, allBounds = L.latLngBounds(G.map(function (g) { return g.bounds; })[0]);
      G.forEach(function (g) { allBounds.extend(g.bounds); });
      function loadBuurten() {
        loadScript("data/buurten.js", function () { buurtLayer = buildBuurten(window.GM_BUURTEN); apply(false); },
                   function (url) { console.error("could not load " + url); });
      }
      // The view follows the selected gemeenten' streets (the whole region if none are selected).
      function fitSelection() {
        var bounds = null;
        G.forEach(function (g) { if (on[g.id]) { var b = L.latLngBounds(g.bounds); bounds = bounds ? bounds.extend(b) : b; } });
        map.fitBounds(bounds || allBounds, {padding: [20, 20], animate: false});
      }
      function apply(refit) {
        if (buurtLayer) {
          if (layers.buurten && !map.hasLayer(buurtLayer)) { map.addLayer(buurtLayer); buurtLayer.bringToBack(); }
          if (!layers.buurten && map.hasLayer(buurtLayer)) map.removeLayer(buurtLayer);
        }
        G.forEach(function (g) {
          if (on[g.id] && !built[g.id]) { load(g).then(function () { apply(false); }, function () {}); return; }
          var layer = built[g.id];
          if (!layer) return;
          var want = on[g.id];   // the three layer switches act on the parts (syncParts), so paths stay when streets are switched off
          if (want && !map.hasLayer(layer)) map.addLayer(layer);
          if (!want && map.hasLayer(layer)) map.removeLayer(layer);
          syncParts(layer);
        });
        if (refit) fitSelection();
      }
      function sync() {
        document.querySelectorAll('.gm-check').forEach(function (c) { c.checked = on[c.dataset.g]; });
      }
      // a click on a buurt of a gemeente that is not shown adds it to the selection; the view stays where the user is looking
      function addGemeente(id) {
        if (on[id] === false) { on[id] = true; sync(); apply(false); }
      }
      sync(); document.querySelectorAll('.ly-check').forEach(function (c) { c.checked = layers[c.dataset.l]; });
      document.querySelectorAll('.gm-check').forEach(function (c) {
        c.addEventListener('change', function () { on[c.dataset.g] = c.checked; apply(true); });
      });
      document.querySelectorAll('.gm-only').forEach(function (a) {
        a.addEventListener('click', function (e) {
          e.preventDefault();
          G.forEach(function (g) { on[g.id] = (g.id === a.dataset.g); });
          sync(); apply(true);
        });
      });
      document.querySelectorAll('.ly-check').forEach(function (c) {
        c.addEventListener('change', function () { layers[c.dataset.l] = c.checked; apply(false); });
      });
      // fitBounds on a zero-sized container clamps to max zoom, so wait until the map has a size
      function initialFit() {
        map.invalidateSize();
        if (map.getSize().x === 0) return false;
        apply(true);
        return true;
      }

      // ---- search: gemeente (from the registry), buurt and street (data/search.js, loaded the first time the box is used) ----
      var SEARCH = null, searchLoading = false, hits = [], act = -1, mark = null;
      var fold = function (t) { return String(t).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase(); };
      var gname = {}; G.forEach(function (g) { gname[g.id] = g.name; });
      var qbox = document.getElementById("gm-q"), results = document.getElementById("gm-results");
      function loadSearch() {
        if (SEARCH || searchLoading) return;
        searchLoading = true;
        loadScript("data/search.js", function () {
          SEARCH = window.GM_SEARCH;
          SEARCH.s.forEach(function (r) { r.f = fold(r[0]); });
          SEARCH.b.forEach(function (r) { r.f = fold(r[0]); });
          runSearch();
        }, function (url) { searchLoading = false; results.innerHTML = '<div class="gm-none">search index failed to load</div>'; });
      }
      // prefix matches first, then matches inside a word; shorter names first within each
      function find(list, q, max, name) {
        var a = [], b = [];
        for (var i = 0; i < list.length; i++) {
          var f = name(list[i]), k = f.indexOf(q);
          if (k === 0) a.push(list[i]); else if (k > 0) b.push(list[i]);
        }
        var by = function (x, y) { return name(x).length - name(y).length; };
        return a.sort(by).concat(b.sort(by)).slice(0, max);
      }
      function runSearch() {
        var q = fold(qbox.value.trim());
        hits = []; act = -1;
        if (q.length < 2) { results.innerHTML = ""; return; }
        if (!SEARCH) { results.innerHTML = '<div class="gm-none">loading…</div>'; loadSearch(); return; }
        find(G, q, 5, function (g) { return fold(g.name); }).forEach(function (g) { hits.push({kind: "Gemeente", label: esc(g.name), g: g.id, bounds: g.bounds}); });
        find(SEARCH.b, q, 8, function (r) { return r.f; }).forEach(function (r) {
          hits.push({kind: "Buurt", label: esc(r[0]) + " <small>" + esc(gname[r[1]]) + "</small>", g: r[1], bounds: [[r[2], r[3]], [r[4], r[5]]]}); });
        find(SEARCH.s, q, 12, function (r) { return r.f; }).forEach(function (r) {
          hits.push({kind: "Street", label: esc(r[0]) + " <small>" + esc(gname[r[1]]) + (r[6] === "p" ? ", path" : r[6] === "c" ? ", under construction" : "") + "</small>",
                     g: r[1], name: r[0], way: r[6], bounds: [[r[2], r[3]], [r[4], r[5]]]}); });
        var h = "", last = "";
        hits.forEach(function (x, i) {
          if (x.kind !== last) { h += '<div class="gm-grp">' + x.kind + "</div>"; last = x.kind; }
          h += '<div class="gm-hit" data-i="' + i + '">' + x.label + "</div>";
        });
        results.innerHTML = h || '<div class="gm-none">nothing found</div>';
      }
      function clearMark() { if (mark) { map.removeLayer(mark); mark = null; } }
      function setLayer(l, v) { layers[l] = v; document.querySelectorAll('.ly-check[data-l="' + l + '"]').forEach(function (c) { c.checked = v; }); }
      function go(x) {
        clearMark();
        var g = G.filter(function (y) { return y.id === x.g; })[0];
        G.forEach(function (y) { on[y.id] = (y.id === g.id); }); sync();   // show only the gemeente of the result, like the 'only' link
        if (x.kind === "Buurt") setLayer("buurten", true);
        if (x.kind === "Street") setLayer(x.way === "p" ? "paths" : x.way === "c" ? "planned" : "streets", true);   // a found street is always shown
        results.innerHTML = ""; qbox.value = x.kind === "Gemeente" ? "" : qbox.value;
        map.fitBounds(x.bounds, {padding: [60, 60], maxZoom: x.kind === "Street" ? 17 : 15});
        load(g).then(function () {
          apply(false);
          if (x.kind !== "Street") return;
          var f = window.GM_DATA[g.id].features.filter(function (f) { return f.properties.n === x.name; })[0];
          if (!f) return;
          mark = L.geoJson(f, {style: {color: "#facc15", weight: 7, opacity: 0.9}, interactive: false}).addTo(map);
          L.popup({maxWidth: 320}).setLatLng(L.latLngBounds(x.bounds).getCenter()).setContent(tpl(f)).openOn(map);
        });
      }
      qbox.addEventListener("focus", loadSearch);
      qbox.addEventListener("input", runSearch);
      qbox.addEventListener("keydown", function (e) {
        var items = results.querySelectorAll(".gm-hit");
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault();
          if (!items.length) return;
          act = (act + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
          items.forEach(function (it, i) { it.classList.toggle("act", i === act); });
          items[act].scrollIntoView({block: "nearest"});
        } else if (e.key === "Enter" && hits.length) { e.preventDefault(); go(hits[Math.max(act, 0)]); }
        else if (e.key === "Escape") { qbox.value = ""; results.innerHTML = ""; clearMark(); map.closePopup(); }
      });
      results.addEventListener("click", function (e) {
        var el = e.target.closest ? e.target.closest(".gm-hit") : null;
        if (el) go(hits[+el.dataset.i]);
      });
      map.on("click", clearMark);
      loadBuurten();
      if (!initialFit()) { map.on('resize', function once() { if (initialFit()) map.off('resize', once); }); }
    });
    