// The map's languages (core#140). S: the string table (strings.json, completed by map_gl.strings), {key: {en, nl, fy}}.
const SW_LANGS = ["en", "nl", "fy"];
const SW_FALLBACK = {en: ["en"], nl: ["nl", "en"], fy: ["fy", "nl", "en"]};   // as localized.FALLBACK

// Which language opens: the address, the saved choice, the browser's preferences, English. Anything unknown is skipped.
function swLanguage(asked, saved, preferred) {
  const ours = [asked, saved, ...(preferred || []).map(l => String(l).slice(0, 2))];
  return ours.map(l => String(l || "").toLowerCase()).find(l => SW_LANGS.includes(l)) || "en";
}

function swI18n(S, first) {
  const I = {
    lang: first,
    // the text of a key in the current language, {name}s filled from `vars`; `raw` when the table has no text for it
    t(key, vars, raw) {
      const row = Object.prototype.hasOwnProperty.call(S, key) ? S[key] : {};
      const found = SW_FALLBACK[I.lang].map(l => row[l]).find(Boolean);
      const text = found !== undefined ? found : (raw !== undefined ? raw : key);
      return text.replace(/\{(\w+)\}/g, (all, name) => vars && name in vars ? vars[name] : all);
    },
    // a feature's long text: `d` holds English, `d_nl` and `d_fy` the translations there are
    pick(p, field) {
      const l = SW_FALLBACK[I.lang].find(l => l !== "en" && p[`${field}_${l}`]);
      return l ? p[`${field}_${l}`] : p[field];
    },
    num: n => Number(n).toLocaleString(I.lang === "en" ? "en" : "nl"),     // browsers have no Frisian number format
  };
  return I;
}
