# fungalcharacters.org — fixes so other AI tools can use the API and photo tool

For: Claude Code in VS Code, working in ~/Developer/fungalcharacters.
From: an outside test of the live site on 2026-12-05 (release 1.5.0). No site changes were made during the test.
Authority: docs/DECISIONS.md in this repo wins over anything here. If a task below conflicts with it, stop and raise the conflict with Will.

## Test results: what already works (don't break it)
- /api/v1/characters/ (paged, 739 characters), /api/v1/characters/FCCxxxxx, /api/v1/value-options/FCVxxxxx and /api/v1/releases/ return correct JSON in about 0.4 s, with CORS `*`.
- Search (q), part, updated_since, the 429 limit, and JSON errors for a bad date or a missing code all work.
- fungal_characters_v1.5.0_photo_tool.json and _schema.json are valid JSON Schema 2020-12. All 250 tool codes and 374 FCV codes match the live data, and each FCV is under the right FCC.
- The schema accepts a correct answer and rejects: unknown codes, an FCV belonging to another character, a non-array for multi-choice, "maybe" for yes/no, and names instead of codes.

## Tasks, in priority order

### 1. Let AI assistants read the API (BLOCKER)
Problem: robots.txt has `Disallow: /api/v1/`. AI fetch tools that obey robots.txt refuse the API. The outside test's fetch tool reported "robots_disallowed".
Do:
- Remove the `/api/v1/` Disallow line and the "raw API" wording in the robots.txt comment. Keep all other lines.
- Make sure the API and /downloads/ responses send no `X-Robots-Tag: noindex/none`.
Done when: robots.txt allows /api/v1/ and /downloads/, and the existing 120/min rate limit is unchanged.

### 2. Make the tool work with OpenAI and Gemini, not only Claude
Problem: 28 single-choice characters (and multi-choice `items`) use `oneOf` with `const`. OpenAI structured outputs and strict function calling reject `oneOf` and accept `anyOf`. OpenAI also expects the schema under `parameters`, while ours uses `input_schema` (Claude's format).
Do:
- In the release generator, emit `anyOf` instead of `oneOf` for value-option lists, in both the tool and the schema. The consts are unique, so this means the same thing. Assert uniqueness in the generator.
- Also emit `fungal_characters_vX.Y.Z_photo_tool_openai.json`, shaped `{"type":"function","function":{"name":…,"description":…,"parameters":<same schema>}}`. Don't set `strict` (strict requires every property to be required, which doesn't fit 250 optional properties).
- On the API and Downloads pages, add a short "Using the tool" note: Claude → `input_schema` file; OpenAI → `_openai` file; Gemini → pass the schema as `parametersJsonSchema`.
Done when: a test validates the same sample answers before and after (identical results), and no `oneOf` remains in either file.

### 3. Let the tool record sizes when a ruler is visible
Problem: the photo tool includes only characters observed by `photo`, so Cap Width (FCC00019) and other sizes are missing. The site's own Describe example nevertheless proposed a cap width from a ruler.
Do: include characters with value type `text_box_number_mm` (lengths and widths in mm only; not µm, not weights). Add this to each one's description: "Only if a ruler or scale is visible in the photos; otherwise leave out." Mention it in the tool description.
Done when: FCC00019 is in the tool with `x-unit: mm`, and no µm or weight characters were added.

### 4. Let other AIs show evidence and uncertainty, as the site's own Describe feature does
Problem: the site promises transparency (which photo shows each value, uncertain values, what photos cannot show), but the public tool has no fields for it. `additionalProperties: false` blocks the model from adding any.
Do: first look at what the internal Describe feature already asks the model for, and reuse its field names and shapes. If none exist, add two optional top-level properties:
- `evidence`: array of `{ "code": "FCC#####", "photos": [integer photo numbers], "note": string, "uncertain": boolean }`
- `cannot_see`: array of FCC codes the photos cannot show.
Document both in the tool description. Keep `additionalProperties: false`.
Done when: a sample answer with these fields validates, and one with an unknown top-level key is still rejected.

### 5. Fungus-type filter returns 0 for most types
Problem: only 4 fungus types are used in `applies_to_fungus_types` (Bracket Fungi, Gasteroids, Gills, Polypores). `?fungus_type=Boletes` returns 0, so an AI concludes nothing applies to boletes.
Do: check what an empty `applies_to_fungus_types` means in the data model (it should mean "applies to all fungi"; the website shows "Applies to: All fungi"). If so, make the fungus_type filter also return characters that apply to all fungi, and add `general=false` to exclude them. Document it on the API page.
Done when: `?fungus_type=Boletes` returns the all-fungi characters plus any bolete-specific ones.

### 6. Code lookups: any case, always JSON
Problem: `/api/v1/characters/fcc00082` returns the HTML 404 page.
Do: accept codes in any case (normalize to upper) for characters, value options and /id/. Make every 404 under /api/ return the JSON error format.
Done when: the lowercase code returns FCC00082, and /api/v1/nonsense returns a JSON 404.

### 7. Make the API discoverable by AI tools
Do:
- Serve an OpenAPI 3.1 description at /api/openapi.json covering the four endpoints, their parameters, the error format and the 429 limit. Link it from the API page. Builders import this format to make tools.
- Add /llms.txt: a few lines naming the site, the API page, openapi.json, the latest tool files (all three), the license (CC0) and "cite as".
Done when: both URLs return 200 and openapi.json passes an OpenAPI validator.

### 8. Seven tool characters have no description
FCC00655 Peridial Segments, FCC00656 Peridial Segment Color, FCC00663 Peridium Pedicellatum Color, FCC00672 Gleba Radicating, FCC00683 Gussets, FCC00700 Peridial Sutures, FCC00707 Claws.
Do NOT write definitions as part of this code work. Definitions follow the verified definitions workflow (own words, cited source, quoted passage, independent review, Will's approval). Just list these in that workflow's queue.

## Release and tests
- Add a test file (for example tests/test_ai_access.py) that repeats the checks in "what already works" plus the "done when" checks above, against a local server. Run it in CI, or before each release.
- If an Anthropic or OpenAI API key is configured, add an optional live test that sends the tool and one CC0 example photo set and validates the answer. Skip it if no key is present. Never commit keys.
- Ship as the next release through the existing release, GitHub and Zenodo DOI process. Note "AI access fixes" in the release notes.
- After deployment, re-run the outside check: fetch https://fungalcharacters.org/api/v1/characters/FCC00019 with an AI web-fetch tool. It must return JSON, not "robots_disallowed".
