# Fungal Characters

A free, publicly maintained list of the characters used to describe and identify fungi: names, scientific names,
definitions, value types and value options, each with a permanent code.

**Website: https://fungalcharacters.org/**

## Get the data
- Browse and search on the site; every code has a permanent address, for example https://fungalcharacters.org/id/FCC00019.
- Latest dated release (Excel, CSV, JSON, SQL for PostgreSQL and MySQL, SKOS, SDD): https://fungalcharacters.org/downloads/
- Read-only API with the current data: https://fungalcharacters.org/api/

## For programs and AI tools
- The API is free, needs no key, answers in JSON, and AI assistants may read it (robots.txt allows it).
  OpenAPI 3.1 description: https://fungalcharacters.org/api/openapi.json ; summary for AI tools: https://fungalcharacters.org/llms.txt
- Each release from 1.4.0 has a JSON Schema for a description of one fungus and a tool (function) definition so an AI
  vision model can record characters from photos; from 1.6.0 also in OpenAI's shape, with sizes when a ruler is visible,
  and optional evidence and gaps. Which file to use with Claude, OpenAI or Gemini: https://fungalcharacters.org/api/
- Releases are also in [data/releases/](data/releases/), as GitHub releases, and archived on Zenodo:
  https://doi.org/10.5281/zenodo.24591613 (all releases; each release also has its own DOI).

## Licenses
- **Character data** (names, value types, value options, definitions, comments): [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/),
  public domain dedication. See [DATA_LICENSE.md](DATA_LICENSE.md).
- **Code:** MIT. See [LICENSE](LICENSE).
- **Not covered by either:**
  - `hosted/`: a page and photographs by Brian Hunt, hosted for their author; all rights remain with the author.
  - `characters/static/characters/fonts/`: Atkinson Hyperlegible, SIL Open Font License (`OFL.txt` there).
- Data releases 1.0.0 and 1.1.0 were revised on 2026-11-29: definitions that matched pages not in the public domain
  were withdrawn from them. Use release 1.3.0 or later.

Please cite as: Johnston, W. & Fungal Characters contributors. Fungal Characters (data release <version>).
https://doi.org/10.5281/zenodo.24591613

## Credits
Much of the list began with nolo_mode's work, used with permission. More: https://fungalcharacters.org/thanks/

## Run it yourself
Needs Docker.

1. `docker compose up -d`, then open http://localhost:8000/
2. An empty database is filled from data release 1.0.0. To start from the newest data, load the latest release's
   PostgreSQL file instead.
3. Tests: `docker compose exec web python manage.py test characters`

Photo descriptions need your own Anthropic API key (see [docs/DEPLOY.md](docs/DEPLOY.md)).

## Documents
- [docs/DECISIONS.md](docs/DECISIONS.md): project decisions, the authority for this project
- [docs/RELEASING.md](docs/RELEASING.md), [docs/DEPLOY.md](docs/DEPLOY.md), [docs/TRANSLATING.md](docs/TRANSLATING.md), [docs/ACCESSIBILITY.md](docs/ACCESSIBILITY.md)
