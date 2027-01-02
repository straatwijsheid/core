"""The three-way namesake flag (core#27): true only when search, buurt and nearest streets all pick the answer.
  .venv/bin/python tests/test_agreement.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from agreement import assess, stem, tokens  # noqa: E402


def hit(label, description):
    return {"label": label, "description": description, "names": [label]}


HITS = [hit("Mendelssohn", "family name"), hit("Moses Mendelssohn", "German philosopher (1729-1786)"), hit("Felix Mendelssohn", "German composer (1809-1847)")]
COMPOSERS = [tokens("Austrian composer (1756-1791)"), tokens("German composer (1685-1750)")]
PHILOSOPHERS = [tokens("Dutch philosopher (1632-1677)")]
IDF = {t: 1.0 for t in ("composer", "philosopher", "c18", "c19")}


def row(label, description=None, url=None):
    return {"entity_label": label, "entity_description": description, "source_url": url}


def test_an_alias_is_not_the_item():
    poet = {"label": "Joost van den Vondel", "description": "Dutch poet (1587-1679)", "names": ["Joost van den Vondel", "Vondel"], "qid": "Q1"}
    river = {"label": "Vondel", "description": "river in Russia", "names": ["Vondel"], "qid": "Q2"}
    around = [tokens("Dutch poet (1585-1618)")]
    assert assess(row("Vondel", "river in Russia"), [poet, river], around, around, {"poet": 1.0}) is False
    assert assess(row("Joost van den Vondel"), [poet, river], around, around, {"poet": 1.0}) is True
    assert assess(row("Vondel", url="https://www.wikidata.org/wiki/Q1"), [poet, river], around, around, {"poet": 1.0}) is True


def test_all_three_agree():
    assert assess(row("Moses Mendelssohn"), HITS, PHILOSOPHERS, PHILOSOPHERS, IDF) is True          # the family name is not a candidate


def test_one_voter_differs():
    assert assess(row("Felix Mendelssohn"), HITS, COMPOSERS, COMPOSERS, IDF) is False                # search says Moses
    assert assess(row("Moses Mendelssohn"), HITS, PHILOSOPHERS, COMPOSERS, IDF) is False


def test_not_assessed():
    assert assess(row(None), HITS, COMPOSERS, COMPOSERS, IDF) is None
    assert assess(row("Fanny Hensel"), HITS, COMPOSERS, COMPOSERS, IDF) is None                      # not among the candidates
    assert assess(row("Moses Mendelssohn"), HITS[:2], COMPOSERS, COMPOSERS, IDF) is None             # only one possible
    assert assess(row("Moses Mendelssohn"), HITS, [], PHILOSOPHERS, IDF) is None                     # the buurt cannot vote


def test_name_stem():
    assert stem("Bachpad") == stem("Bachhof")
    assert stem("Bachstraat") == stem("Bachlaan") == "bach"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok  ", name)
