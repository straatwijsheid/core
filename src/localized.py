"""Long-form text in several languages. In knowledge files such a field is an object keyed by language, {"en": ..., "nl": ..., "fy": ...}:
English is required. Dutch and Frisian are optional: Dutch falls back to English, Frisian to Dutch and then English. A plain string is read as English.

In memory the value is a `Text`: the English string, which also remembers the translations, so code that only handles English needs no change and a
rule that copies a description copies its translations with it. Any string operation (slicing, adding) returns a plain str without them, which is
right: altered English no longer matches its translations.
"""
from __future__ import annotations

DEFAULT = "en"
OPTIONAL = ("nl", "fy")
LANGUAGES = (DEFAULT, *OPTIONAL)
FALLBACK = {"nl": (DEFAULT,), "fy": ("nl", DEFAULT)}   # what a missing translation falls back to (the map: map_templates/i18n.js)


class Text(str):
    other: dict

    def __new__(cls, en: str, other: dict | None = None):
        t = super().__new__(cls, en)
        t.other = dict(other or {})
        return t

    def __reduce__(self):
        return (Text, (str(self), self.other))


def load(value):
    """A stored value (object, plain string or None) as the in-memory value."""
    if isinstance(value, dict):
        return Text(value[DEFAULT], {k: v for k, v in value.items() if k in OPTIONAL and v})
    return value


def translations(value) -> dict:
    return getattr(value, "other", {})


def dump(value):
    """The in-memory value as stored: an object. None and empty stay as they are."""
    if not value or isinstance(value, dict):
        return value
    return {DEFAULT: str(value), **translations(value)}


def pick(value, lang: str = DEFAULT):
    """The text in `lang`, following FALLBACK."""
    value = load(value)
    for l in (lang, *FALLBACK.get(lang, ())):
        if l == DEFAULT:
            break
        if translations(value).get(l):
            return translations(value)[l]
    return value


def prefixed(prefix: str, value):
    """`prefix` put before the English text and each translation (the prefix itself is a marker, not translated)."""
    value = load(value)
    out = prefix + value
    return Text(out, {k: prefix + v for k, v in translations(value).items()}) if translations(value) else out


def flatten(row: dict, *fields: str) -> dict:
    """For flat outputs (street records, CSV, map tiles): `field` stays English and each translation present becomes `field_<lang>`."""
    for f in fields:
        for lang in OPTIONAL:
            row.pop(f"{f}_{lang}", None)
            if translations(row.get(f)).get(lang):
                row[f"{f}_{lang}"] = translations(row[f])[lang]
    return row


def errors(value) -> list[str]:
    """What is wrong with a stored value, for the knowledge repository's checks."""
    if value is None or isinstance(value, str):
        return []
    if not isinstance(value, dict):
        return ["must be text or an object keyed by language"]
    out = [f"unknown language {k!r} (use {', '.join(LANGUAGES)})" for k in value if k not in LANGUAGES]
    if not value.get(DEFAULT):
        out.append("English ('en') is required")
    out += [f"{k!r} must be non-empty text" for k, v in value.items() if k in LANGUAGES and not (isinstance(v, str) and v)]
    return out
