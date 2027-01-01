// What a street's tooltip and popup say (gl/map.js draws them). G: the gemeente registry; R: the render settings (sheetBase, formUrl);
// I: the language (i18n.js), read each time, so that a popup written after a switch is in the new one. A feature is
// {properties: {...}} with `g`, its gemeente id.
function swPopup(G, R, I) {
      var esc = function (t) { return String(t).replace(/[&<>"']/g,
        function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]; }); };
      var t = function (key, vars, raw) { return esc(I.t(key, vars, raw)); };
      var kind = function (p) { return t("cat." + p.c, null, String(p.c)) + (p.s ? "/" + t("subcat." + p.s, null, String(p.s)) : ""); };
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
        var ask = t(unconfirmed ? "popup.isThisRight" : "popup.knowWho");
        if (g && g.rv) return "<br><a href='" + R.sheetBase + g.rv + "#" + esc(p.a) + "' target='_blank' rel='noopener'>" + ask + " " + t("popup.answerSheet", {gemeente: g.name}) + "</a>";
        return "<br><a href='" + esc(formHref(p)) + "' target='_blank' rel='noopener'>" + ask + " " + t(unconfirmed ? "popup.helpCheck" : "popup.helpName") + "</a>";
      };
      // a reviewer's reason (p.r), with any address in it made a link; only in the click popup
      var why = function (p, brief) {
        if (brief || !p.r) return "";
        return "<div class='sw-why'><b>" + t("popup.why") + "</b> " + esc(I.pick(p, "r")).replace(/https?:\/\/[^\s<]*[^\s<.,;:)]/g,
          function (u) { return "<a href='" + u + "' target='_blank' rel='noopener'>" + u + "</a>"; }) + "</div>";
      };
      // every street's popup has the route to the form; where the call to help above already goes there it is not repeated
      var tpl = function (f, brief) {
        var html = body(f, brief), href = esc(formHref(f.properties));
        if (brief || html.indexOf(href) >= 0) return html;
        return html + "<br><a class='sw-fix' href='" + href + "' target='_blank' rel='noopener'>" + t("popup.correction") + "</a>";
      };
      var body = function (f, brief) {   // brief = hover tooltip: description shortened, no link (it cannot be clicked there); the click popup has it all
        var p = f.properties, h = "<b>" + esc(p.n) + "</b><br>";
        var tier = p.t ? "<br><span class='sw-muted'>" + t("popup.tier", {n: p.t, name: I.t("tier." + p.t)}) + "</span>" : "";
        if (p.e === undefined) {
          if (p.t === undefined || p.t === 5) return h + t("unresolved") + (p.t === 5 && p.c && p.c !== "unresolved" ? "<br>" + t("popup.bestGuess") + " " + kind(p) : "") + tier + why(p, brief) + help(p, brief);
          return h + t("popup.noNamesake") + "<br>" + t("popup.kind") + " " + kind(p) + tier + why(p, brief) + help(p, brief);
        }
        var d = I.pick(p, "d");
        if (d && brief && d.length > 200) d = d.slice(0, 200).replace(/ +[^ ]*$/, "") + "…";
        h += t("popup.likely") + " <b>" + esc(I.pick(p, "e")) + "</b>" + (d ? " &mdash; " + esc(d) : "");
        if (p.u && !brief) h += ' &nbsp;<a href="' + esc(p.u) + '" target="_blank" rel="noopener">[' + t("popup.source") + ']</a>';
        // the lookup's score would read as certainty next to "unconfirmed", so those show none
        return h + "<br>" + t("popup.category") + " " + kind(p) + (p.b === "wikidata_unconfirmed" ? "" : " &middot; " + t("popup.confidence") + ": " + t("level." + p.l, null, String(p.l)) + " (" + esc(p.f) + ")")
          + "<br>" + t("popup.basis") + " " + (p.b ? t("basis." + p.b, null, String(p.b)) : t("popup.unknown")) + tier + why(p, brief) + help(p, brief);
      };
      return {esc: esc, tpl: tpl};
}
