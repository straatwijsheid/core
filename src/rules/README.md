# Rules and knowledge reference

Rules are versioned, tested families of classification logic. Each is a pure function of the data: it takes a `Context` (the streets, the current classification, the Wikidata cache, place names, the buurt of
every street) and returns `Override` records. Each rule owns one **override layer**, a file per gemeente at
`knowledge/gemeenten/<province>/<gemeente>/overrides/<rule>.json`. Only `run.py` writes layers (see `src/overrides.py`). For the reasoning behind the rules see [docs/method.md](../../docs/method.md); for where
rules fit in a run, [docs/pipeline.md](../../docs/pipeline.md).

```
python src/rules/run.py --list                       # the rules, and which are disabled
python src/rules/run.py --check [RULE ...]           # dry run: what each rule proposes, and how that compares with the data now
python src/rules/run.py --apply RULE [...]           # regenerate those rules' layers (prints how each layer changed); --cascade also redoes the enabled rules above it
python src/rules/run.py --apply RULE --force         # also replace tier-1 (verified) streets
python src/rules/run.py --check --jobs 1             # one rule at a time (default: up to 4, if cores and memory allow, about 3 GB each)
.venv/bin/python tests/test_rules.py                 # unit tests;   tests/test_tiers.py for the evidence tiers
```

After `--apply`, run reconcile, analyze, build_map and export_csv (`pipeline.py rebuild` does all of them).

## Layers and their order

A street's final classification is built up in layers. `reconcile.py` computes the base (Wikidata plus buurt theme), then the layers are applied in the order of `PRECEDENCE` in `src/overrides.py`; **a later layer wins on the same street**.

1. `legacy_hand`: the first-wave hand and LLM classifications (about 29k). Frozen and irreplaceable; no rule regenerates it.
   Then `legacy_replaced`: 2,447 more of the same, which early rule runs had replaced when all overrides were one file with one entry per street. They were recovered from that file's history on 2026-12-01 (straatwijsheid#83), so that rules can read what they once read. Also frozen. Adding it changed no street.
2. the rule layers, in this order: `stage_name_match`, `wikidata_alias_match`, `wikidata_finer_type`, `wikidata_verified`, `osm_thing_link`, `vocabulary`, `titles`, `directional_road`, `species`, `label_cleanup`, `bare_surname`, `same_name_harmonise`, `person_consensus`, `theme_forced_name_fit`, `wikidata_place_review`, `unconfirmed_match`, `wrong_namesake`, `name_resolver`, `town_hall`, `osm_places`, `hamlet_names`, `osm_etymology`
3. `corrections`: reviewed street-level decisions. Last, so it overrides everything.

**Most layers are append-only.** `APPEND_ONLY` in `src/overrides.py` lists them: `stage_name_match`, `wikidata_alias_match`, `wikidata_finer_type`, `wikidata_verified`, `osm_thing_link`, `vocabulary`, `titles`, `directional_road`, `species`, `label_cleanup`, `bare_surname`, `same_name_harmonise`, `person_consensus`, `theme_forced_name_fit`, `unconfirmed_match`, `name_resolver` and `osm_etymology`.
Their entries were accepted after review, and their proposals depend on what the layers below say (the resolver and the audits vote with other streets' current answers; the rest skip or copy what is already known), so regenerated from scratch they never reproduce
(straatwijsheid#83). `--apply RULE` therefore keeps every accepted entry exactly as stored and adds only proposals for streets that have no entry (new streets, new gemeenten). `--check` prints how many entries are kept and how many of them the rule would answer
differently today; those are left alone. To retire or change an accepted entry, delete it from the layer (and add an exclusion if the rule would propose it again), or put the decision in `corrections`.
`town_hall`, `wrong_namesake`, the layers that read external data or the street's own geometry (`wikidata_place_review`, `osm_places`, `hamlet_names`) and `corrections` are regenerated and reproduce exactly; `legacy_hand` and `legacy_replaced` are frozen.

**`run.py --review-corrections`** compares every manual correction with what the layers below it say on their own (read-only, about 30 s). It counts the corrections that are still needed, those that override a Wikidata name match (the usual reason a correction exists, not a problem), and lists the ones to look at: **redundant** (the rules now reach the same answer, so the correction can go), **an OpenStreetMap etymology tag now disagrees**, and **the rules disagree at the same or a better tier**. Read the reason on each before retiring or updating it (straatwijsheid#96).

**`run.py --verify`** re-applies every enabled rule in memory, in order, and exits 1 if any street's answer would change at the same tier or get a worse tier (about two minutes; it needs the full build data). Run it after changing a rule or a layer and before a publish: it is
the check that the committed layers still reproduce the data.

The order is dependency order: a rule that refines another rule's output comes after it (`species` turns the generic "Plant" description that `vocabulary` and the hand lists left into the actual species; the audits check what the classifiers produced;
the resolver and the OpenStreetMap rules work on what is still unresolved, or verify it).

A rule computes its proposals from the hand classifications plus the layers *below* its own, never from its own previous layer or anything above it
(`unconfirmed_match` is the exception: it looks at every layer but its own and `hamlet_names`, because a correction anywhere can support an answer). That is what makes re-applying repeatable and keeps a layer from depending on its own old output.

## The rules

| Rule | Module | Inputs (knowledge data and context) | What it does |
|---|---|---|---|
| `wikidata_alias_match` | `alias_match.py` | `build/enriched/wikidata_candidates.jsonl` (first five search results, aliases, sitelinks) | a person matched on the street name whose namesake has the name as an alias and at least twice the sitelinks (and 10 or more): Jan Vermeer, born 1962, becomes Johannes Vermeer the painter; the royals Beatrix, Juliana and Frederik. Persons only. Answer is tier 2 (the alias does not show the street is named after them), so tier 1 goes down before it goes up (core#74) |
| `wikidata_finer_type` | `finer_type.py` | `build/enriched/wikidata_candidates.jsonl` (occupations, description), `global/osm_entity_kinds.json` | a Wikidata-matched person gets the finer type the occupations and description say, by the same function as the OpenStreetMap path (`person_kind.py`: the description's first role among the occupations, then a priority): Bernard Zweers is a composer, not a scientist; Don Bosco a priest, not "other". Only the finer type changes; tier 1 stays (core#74 step 2) |
| `wikidata_verified` | `verified.py` | `build/enriched/wikidata_label_candidates.jsonl` (the first 10 Wikidata hits for each tier-2 label, from `src/wikidata_labels.py person|place`) | a tier-2 person answer whose label is exactly one human on Wikidata (label or alias), with a finer type that fits ours, gets the same answer marked verified (source wikidata, tier 1). A place answer likewise: one place of our kind (water for rivers and lakes, not water or a building for the rest) with the label, ignoring streets, family names and disambiguation pages. More than one candidate stays tier 2, unless one person has at least 20 Wikipedia sites and five times as many as every other person of the label (Vincent van Gogh, not his uncle); a clash of type stays tier 2. A label match shows the person exists and our reading is consistent; it does not prove the street is named after them (core#31) |
| `osm_thing_link` | `osm_thing_link.py` | OpenStreetMap etymology records (`osm_etymology.load()`), exclusions | a tier-2 thing (species, star, object) whose street OSM links to a specific Wikidata item keeps its answer and gains the evidence: source osm_etymology, tier 1, item linked. Skips streets where `osm_report` sees a conflict or the tagged item has a kind of its own; reviewed mismatches are in `rule_exclusions.json` (core#31 step 3) |
| `stage_name_match` | `stage_names.py` | `build/enriched/wikidata_candidates.jsonl` (sitelinks, Dutch Wikipedia article) | a one-word street name matched to a person whose whole label is that word, who is on fewer than 30 wikis and has no Dutch Wikipedia article (a stage name: Erika, Hector, Kamille): the match is withdrawn and the street is a person the name does not identify, tier 3 (core#74). `python src/wikidata_screen.py` measures it |
| `vocabulary` | `vocabulary.py` | `global/vocabulary.json` (flowers, trees, birds, composers, painters, writers, royals, saints, science, myth, regions...), `global/famous_people.txt`, `global/person_labels.json` | the name alone shows the kind or the person; streets that do not already name a specific namesake (tier 3 to 5) |
| `titles` | `vocabulary.py` | title and first-name patterns | Burgemeester, Pastoor, Dokter, "Jan X"... become an unidentified person of a kind (mayor, religious, other); streets at tier 5 |
| `directional_road` | `directional.py` | `global/directional_places.json`; gemeente, wijk and buurt names in the data | `<Place>se<road>` (Eindhovensedijk) leads to that place: place/dutch_town or foreign_town |
| `species` | `species.py` | `global/species.txt` (Dutch stem = English name \| Latin name), `global/species_streets.txt` (exact street names) | a generic "Plant" or "Bird" description becomes the actual species, in the stable format `<Latin>; Dutch name '<stem>'` |
| `label_cleanup` | `labels.py` | the saint list in the vocabulary | a label must name the namesake and not repeat the road word: "Saint Janstraat" becomes "Saint John" |
| `bare_surname` | `surnames.py` | `global/common_words.txt`, `common_stems.txt`, famous surnames, the buurt's person-ness | **disabled.** Streets matched only to a Wikidata "family name"; an ordinary word becomes a local name, a famous surname the buurt backs becomes that person |
| `same_name_harmonise` | `audits.py` | other streets with the same name | the same name in several places with one reading and no buurt support for the outlier: the outlier takes the majority *kind*. A person majority is never harmonised by vote |
| `person_consensus` | `audits.py` | the buurt's subthemes | unidentified person streets take the kind of person the buurt supports |
| `theme_forced_name_fit` | `audits.py` | the street name, common words | a label whose only basis is the buurt theme must also be backed by the name (a species word, a title, a place); otherwise it becomes an ordinary compound word or a person by first-name pattern |
| `wikidata_place_review` | `place_review.py` | `global/place_match_corrections.json` (`not_a_place`, `named_places`) | **disabled.** accepted Wikidata place matches that are wrong (Brugstraat is not Bruges) are repaired; obscure places abroad get a generic description |
| `unconfirmed_match` | `unconfirmed.py` | `build/enriched/wikidata_candidates.jsonl` (`src/wikidata_candidates.py`), OSM etymology, the surrounding streets | a verified Wikidata match that another item could replace (for a person, not an artwork, print, tram stop, school or crater named after people), with nothing supporting the choice, keeps its name but becomes unconfirmed (tier 2). Judged against every other layer except `hamlet_names`, so re-apply it after changing corrections or the OpenStreetMap layer |
| `wrong_namesake` | `wrong_namesake.py` | `global/wrong_namesakes.json` | an automatic Wikidata match known to name the wrong person (Hemma for Queen Emma, a singer for Irenestraat) is replaced by the reviewed answer, or the street becomes a person who is not identified; so does a one-word street matched to a performer or athlete of that one name (accents ignored); hand answers and OpenStreetMap tags are untouched |
| `name_resolver` | `src/names/` | the name-level candidate table (Wikidata, our knowledge, already classified streets, OSM) | for streets at tiers 3 to 5, choose among the name's candidate readings using the street's buurt and wijk; reviewed-safe changes only |
| `town_hall` | `town_hall.py` | `TOWN_HALL` in `global/vocabulary.json` | Raadhuisstraat, Raadhuisplein, Achter 't Raadhuis...: place / local landmark "town hall", tier 3. Leaves tier 1 and 2 answers alone, apart from replacing the German label "Rathaus" at tier 2 |
| `osm_places` | `osm_places.py` | `build/raw/osm_places.json` (`src/osm_places.py --fetch`) | a street named like a hamlet, neighbourhood, stream, lake or park within 1 km is a local name (or river, lake); tier 2, since a feature nearby shows the place exists, not that the street is named for it |
| `hamlet_names` | `hamlets.py` | `build/raw/osm_places.json`, street geometry | a street whose name is a hamlet's (buurtschap), alone or followed by a road word, within 1 km of the road is that hamlet: place / local name, tier 2, one wording for all. Unlike `osm_places` it also replaces other readings of the name (a bird, a distant place, an automatic match); that includes tier-1 Wikidata matches (a same-named village elsewhere); only OSM etymology tags and corrections win over it. A reading, not a documented naming |
| `osm_etymology` | `osm.py` | `build/enriched/osm_etymology.json` (`src/osm_etymology.py`) | OpenStreetMap `name:etymology:wikidata` names the namesake, tier 1; only non-conflicting proposals (see the method) |
| `corrections` | `corrections.py` | `knowledge/gemeenten/<province>/<gemeente>/corrections.json` | reviewed decisions, each with a reason; `from_osm: true` takes the namesake from the street's OSM etymology and keeps the kind given |

A rule that is disabled (`knowledge/global/rules_status.json`, with the date and why) is left out of runs that name no rule; naming it explicitly still runs it.

## Reading a `--check`

```
[titles] excluded 3 reviewed-and-rejected: ['Ter Vorseldreef', ...]

[titles] proposes 17: 0 already in the data, 17 would change
    Geldrop-Mi Johan Frisostraat    now unresolved/None/None -> person/other/None
    ...
  layer titles: 17 entries; against the layer on disk: 17 added, 0 removed, 0 changed, 0 unchanged
```

- **excluded**: proposals dropped because the street is in `global/rule_exclusions.json` for this rule.
- **proposes N: A already in the data, B would change**: what the rule would assert, compared with the classification *excluding its own layer*. "Already in the data" means another source says the same; "would change" lists examples as
  `now category/subcategory/label -> proposed`.
- **layer ... against the layer on disk**: what `--apply` would do to the stored file: entries added, removed, changed, unchanged. A rule is not required to be a fixed point of the data (later rules supersede earlier ones),
  but this line makes drift visible.
- **effect on the map**: how the final data would change if this layer were replaced (in memory; nothing is written): streets with a *better tier*, *changed* (same tier, different category, subcategory or name) and *worse tier* (of which some lose their name).

**Review a `--check` before an `--apply`.** Read the examples, especially the "would change" ones, and the removed entries. `--apply` never replaces a tier-1 street unless `--force` is given (except for the three rules whose job
is to correct or verify: `wikidata_place_review`, `corrections`, `osm_etymology`). Apply by naming the rules: regenerating every layer at once would rewrite thousands of historical entries.

**The guard.** `--apply` writes nothing, for any of the layers named, if the net effect on the map includes a street whose tier gets worse or whose answer changes at the same tier; it prints the counts and a few of each kind and exits with an error. Only a better tier passes
without review. Once you have read the list and every change is intended, repeat the command with `--accept-effects` (`pipeline.py --apply-rules ... --accept-effects` passes it on). Several layers are judged together, so a street that one layer worsens and a later one repairs does not count.
With the append-only layers, a regeneration passes unless it has new proposals that change answers or worsen a tier (straatwijsheid#83); `--verify` checks all layers at once.

## Add an exclusion

If a rule proposes something wrong, do not edit its layer by hand: the next `--apply` brings it back. Add the street to `knowledge/global/rule_exclusions.json` under the rule's name, with the reason, and `--apply` the rule:

```json
"vocabulary": {"Valkhof": "probably a place name rather than a falcon"}
```

## Add a correction

Add an entry to the gemeente's `corrections.json` (fields: `gemeente`, `street`, `category`, `subcategory`, `entity_label`, `entity_description`, `confidence`, `reason`, optional `from_osm`; always a `reason`; `entity_description` and `reason` are objects by language, `{"en": "..."}`, with optional `nl` and `fy`), then `--apply corrections`.
A correction that names a street not in the data is skipped, not an error. The format and workflow are in [CONTRIBUTING.md](../../CONTRIBUTING.md).

## Add a rule

1. A module in `src/rules/` with a function that takes a `Context` and returns `Override` records (`Override(gemeente_code, street, category, subcategory, entity_label, ..., rule="name")`). Helpers in `base.py`: `core()` (the name without article and road word), `person()`, `local_name()`.
2. Register it in `RULES` in `run.py` (name -> function, one-line description) and give it a place in `PRECEDENCE` in `src/overrides.py`.
3. Word lists go in `knowledge/global/`, not in code. Tests in `tests/test_rules.py`.
4. `--check` it on real data, review, `--apply` it, rebuild.

## Knowledge files

| File (`knowledge/global/`) | Used by | Format |
|---|---|---|
| `vocabulary.json` | `vocabulary` | named lists per theme (`APPLE`, `ART` name -> person, ...) |
| `famous_people.txt` | `vocabulary` | `Street|kind|Person name` per line |
| `person_labels.json` | `vocabulary` | street -> [subcategory, person name] |
| `species.txt`, `species_streets.txt` | `species` | `stem=English name\|Latin name`; `Street=English\|Latin\|stem` |
| `directional_places.json` | `directional_road` | `places` (stem -> place), `foreign` (places abroad), `also_directional` |
| `place_match_corrections.json` | `wikidata_place_review` | `not_a_place`, `named_places` |
| `common_words.txt`, `common_stems.txt`, `common_compounds.txt` | `bare_surname`, `theme_forced_name_fit` | one word or name per line; names made only of these are ordinary compounds, not namesakes |
| `rule_exclusions.json` | `run.py` | rule -> {street: reason} |
| `wrong_namesakes.json` | `wrong_namesake` | street name without road word -> wrong labels and the reviewed answer |
| `rules_status.json` | `run.py` | `disabled`: rule -> dated reason |
| `theme_labels.json` | `themes.py` | labels for derived buurt themes |
| `osm_entity_kinds.json`, `osm_suggestions.json` | `osm_etymology`, reports | reviewed kinds for OSM etymology items; tags worth adding in OpenStreetMap |
| `gemeenten.json`, `gemeenten_index.json` | `acquire.py`, everything | acquisition exceptions; the gemeente registry (CBS code to name and province) |

## Principles

* **The buurt decides between readings of a name, but never alone.** The same name can mean different people in different places, so identities are asserted only where the street's own buurt supports that kind of person, and a label that rests on the
  theme alone must also be backed by the name itself.
* **Evidence only moves toward tier 1** (`src/tiers.py`).
* **Knowledge is data**: improve a rule by editing data first; code only holds logic.
