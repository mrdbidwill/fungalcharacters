# Fungal Characters — release 1.6.0 (2026-12-05)

A reference list of characters (observable features) used to describe and identify fungi: 739 characters and 564 value options.
Made from the live, publicly maintained data at https://fungalcharacters.org/.

## Files
| File | For |
|---|---|
| fungal_characters_v1.6.0.xlsx | Anyone: browse in Excel or Numbers |
| csv/characters_flat.csv, csv/value_options_flat.csv | Anyone: one row per character / per value option |
| csv/*.csv (other files) | One file per database table |
| fungal_characters_v1.6.0.json | Programmers |
| fungal_characters_v1.6.0.sql | Websites and databases (MySQL 8) |
| fungal_characters_v1.6.0_postgresql.sql | Websites and databases (PostgreSQL 16/17) |
| fungal_characters_v1.6.0_skos.ttl | Vocabulary tools (W3C SKOS, Turtle) |
| fungal_characters_v1.6.0_sdd.xml | Identification-key tools (TDWG SDD 1.1) |
| fungal_characters_v1.6.0_schema.json | AI tools and developers: JSON Schema of one description (codes, value options, units, what each character needs to be observed) |
| fungal_characters_v1.6.0_photo_tool.json | AI vision tools: a tool definition with only the characters visible in photos (Claude's form, input_schema) |
| fungal_characters_v1.6.0_photo_tool_openai.json | The same tool in OpenAI's function form (parameters); for Gemini, pass the schema as parametersJsonSchema |

## Identifiers
Each character has a permanent code (FCC#####) and each value option a permanent code (FCV#####). Codes are never reused
or changed. Each code's permanent web address is https://fungalcharacters.org/id/<code>, e.g. https://fungalcharacters.org/id/FCC00019 (Cap Width).

## Names and languages
Every character has an English name and a scientific name, plus a definition where available. Translations written by
volunteers on fungalcharacters.org are included in the labels table, by language.

## Where definitions come from
Definitions are written in our own words. Where a definition's source is recorded, the JSON gives it as
`definition_source` (title and address) on the character or value option, and the flat CSVs have a `definition_source`
column. This is separate from `source`, which says where the term itself came from.

## License and citation
CC0 1.0 (public domain dedication, https://creativecommons.org/publicdomain/zero/1.0/). Free to use in any way, including commercially, with no permission or credit required.
Please cite as: Fungal Characters, release 1.6.0, https://fungalcharacters.org/
