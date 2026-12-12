// What a street's tooltip and popup say, shared by both maps (panel.js for Leaflet, gl/map.js for MapLibre) so the wording cannot differ
// while both exist. G: the gemeente registry; R: the render settings (tiers, basis, unresolved, sheetBase, formUrl). A feature is
// {properties: {...}} with `g`, its gemeente id.
function swPopup(G, R) {
      var esc = function (t) { return String(t).replace(/[&<>"']/g,
        function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]; }); };
      // a street the gemeente's review sheet asks about links to it (its own buurt); other tier 3-5 streets get the general call to contribute
      // The contribution form with this street and gemeente filled in (no GitHub needed). The gemeente goes by its CBS id, with the name as a fallback
      // for the form to use if it cannot read its own lists; the form reads these, and sends nothing until the visitor does.
      var formHref = function (p) {
        var g = G.filter(function (x) { return x.id === p.g; })[0];
        if (!g) return R.formUrl;
        return R.formUrl + "?gemeente=" + encodeURIComponent(g.id) + "&gemeente_name=" + encodeURIComponent(g.name) + "&street=" + encodeURIComponent(p.n) + "#sw-form";
      };
      var help = function (p, brief) {
        var unconfirmed = p.b === "wikidata_unconfirmed";      // named, but we ask whether it is right
        if (brief || !p.t || (p.t < 3 && !unconfirmed)) return "";
        var g = p.a !== undefined && G.filter(function (x) { return x.id === p.g; })[0];
        var ask = unconfirmed ? "Is this right?" : "Know who this is?";
        if (g && g.rv) return "<br><a href='" + R.sheetBase + g.rv + "#" + esc(p.a) + "' target='_blank' rel='noopener'>" + ask + " Answer in the review sheet for " + esc(g.name) + "</a>";
        return "<br><a href='" + esc(formHref(p)) + "' target='_blank' rel='noopener'>" + ask + (unconfirmed ? " Help check it" : " Help name it") + "</a>";
      };
      // a reviewer's reason (p.r), with any address in it made a link; only in the click popup
      var why = function (p, brief) {
        if (brief || !p.r) return "";
        return "<div class='sw-why'><b>Why:</b> " + esc(p.r).replace(/https?:\/\/[^\s<]*[^\s<.,;:)]/g,
          function (u) { return "<a href='" + u + "' target='_blank' rel='noopener'>" + u + "</a>"; }) + "</div>";
      };
      // every street's popup has the route to the form; where the call to help above already goes there it is not repeated
      var tpl = function (f, brief) {
        var html = body(f, brief), href = esc(formHref(f.properties));
        if (brief || html.indexOf(href) >= 0) return html;
        return html + "<br><a class='sw-fix' href='" + href + "' target='_blank' rel='noopener'>Suggest a correction (no GitHub needed)</a>";
      };
      var body = function (f, brief) {   // brief = hover tooltip: description shortened, no link (it cannot be clicked there); the click popup has it all
        var p = f.properties, h = "<b>" + esc(p.n) + "</b><br>";
        var tier = p.t ? "<br><span class='sw-muted'>Evidence tier " + p.t + ": " + esc(R.tiers[p.t]) + "</span>" : "";
        if (p.e === undefined) {
          if (p.t === undefined || p.t === 5) return h + R.unresolved + (p.t === 5 && p.c && p.c !== "unresolved" ? "<br>Best guess: " + esc(p.c) + "/" + esc(p.s || "") : "") + tier + why(p, brief) + help(p, brief);
          return h + "No specific namesake identified<br>Kind: " + esc(p.c) + (p.s ? "/" + esc(p.s) : "") + tier + why(p, brief) + help(p, brief);
        }
        h += "Likely named after: <b>" + esc(p.e) + "</b>" + (p.d ? " &mdash; " + esc(brief && p.d.length > 200 ? p.d.slice(0, 200).replace(/ +[^ ]*$/, "") + "&hellip;" : p.d) : "");
        if (p.u && !brief) h += ' &nbsp;<a href="' + esc(p.u) + '" target="_blank" rel="noopener">[source]</a>';
        // the lookup's score would read as certainty next to "unconfirmed", so those show none
        return h + "<br>Category: " + esc(p.c) + "/" + esc(p.s || "") + (p.b === "wikidata_unconfirmed" ? "" : " &middot; confidence: " + p.l + " (" + p.f + ")")
          + "<br>Basis: " + esc(R.basis[p.b] || p.b || "unknown") + tier + why(p, brief) + help(p, brief);
      };
      return {esc: esc, tpl: tpl};
}
