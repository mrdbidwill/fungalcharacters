# Changelog

## 1.6.0 — 2026-12-05
AI access fixes: tool files usable by OpenAI and Gemini (anyOf, an OpenAI form), mm sizes when a ruler is visible, optional evidence and gaps
- Characters: 0 added, 0 with a changed name or definition, 0 removed (codes stay retired, never reused).
- Value options: 0 added, 0 removed.

## 1.5.0 — 2026-12-01
Definitions for 650 characters and value options, each written in our own words with its source recorded (new definition_source field); record-keeping fields hidden; source records corrected; edits since 1.4.0.
- Characters: 0 added, 335 with a changed name or definition, 9 removed (codes stay retired, never reused).
  - Removed: FCC00001, FCC00002, FCC00003, FCC00004, FCC00005, FCC00006, FCC00007, FCC00008, FCC00009
- Value options: 0 added, 32 removed.

## 1.4.0 — 2026-12-01
Adds what it takes to observe each character (the photo flag), a JSON Schema and an AI tool definition; definitions for Atomate and Micaceous with sources; placeholder definitions removed; corrections and edits since 1.3.0.
- Characters: 0 added, 6 with a changed name or definition, 0 removed (codes stay retired, never reused).
- Value options: 0 added, 0 removed.

## 1.3.0 — 2026-11-29
Removes the Arched option under Cap Margin Shape. Describes the Superior and Apical annulus positions from named sources, which differ. Releases 1.0.0 and 1.1.0 were revised to withdraw definitions that were not in the public domain.
- Characters: 0 added, 0 with a changed name or definition, 0 removed (codes stay retired, never reused).
- Value options: 0 added, 1 removed.

## 1.2.0 — 2026-11-29
Replaces 98 value-option definitions and the Endoperidium definition, whose earlier wording also appeared on web pages that are not in the public domain. Please use this release or later. Adds the character Spore-Bearing Surface.
- Characters: 1 added, 3 with a changed name or definition, 0 removed (codes stay retired, never reused).
  - Added: FCC00748
- Value options: 7 added, 0 removed.

## 1.1.0 — 2026-11-27
Core character order: five characters listed twice now keep the lower number. Value types have readable display names.
- Characters: 0 added, 0 with a changed name or definition, 0 removed (codes stay retired, never reused).
- Value options: 0 added, 0 removed.
- Downloads now say "value options" and "value type": columns value_options, value_option_code, value_option, value_type; Excel sheet "Value options"; file csv/value_options_flat.csv (was values_flat.csv).
- Value type keys renamed: drop-down → drop_down.
- Value types now have display names (labels table, type DisplayOption; new column value_type_label next to value_type). The keys in value_type stay permanent.

## 1.0.0 — 2026-11-25
First release.
- Rebuilt from XDE's character list, the Mushroom Observer list 1417 and the old mrdbid_development data; every old character accounted for (one test record dropped).
- Permanent codes for characters (FCC) and values (FCV).
- Labels table for names, scientific names and definitions by language.
- Fungus-type "applies to" tags.
- Spores: average, minimum and maximum length and width, measurement method and number measured. Other microscopic structures: length and width as µm ranges.
- Downloads: Excel, CSV, JSON, SQL (MySQL 8 and PostgreSQL 16/17), SKOS, SDD.
- Checked item by item against XDE's Mushroom Observer list 1417: added Aroma When Dried, Pileipellis End Hyphae Form, Cap Setae Form, Baeocystin(1-); added values for short-gill arrangement, colony shape, colony surface, colony opacity and DNA regions; restored the full name (7-Isopropenyl-4-Methylazulen-1-yl)methyl Stearate; noted that XDE uses Cyanescin for Baeocystin.
- License CC0 1.0 (public domain), with a request to cite; permanent web addresses https://fungalcharacters.org/id/<code>.
