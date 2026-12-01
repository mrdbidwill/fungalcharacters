"""Machine-readable schema of a release, for AI vision tools and developers (Will, 2026-11-30).

Built by script from a release's JSON file, never by hand, so every release can rebuild it:
- <stem>_schema.json: a JSON Schema (draft 2020-12) for one description of one fungus. Every character of the release
  is a property, keyed by its permanent code (FCC#####); value options are given by their permanent codes (FCV#####)
  with their names as titles; units are stated; each property says what it takes to observe it ("x-observed-by").
- <stem>_photo_tool.json: a tool (function) definition with the same property schemas, but only the characters marked
  "visible in photos", so an AI fills in only what a photo can show.

Approved with the photo flag (Will, 2026-12-01); first published in release 1.4.0. `make_release` writes both files
while settings.RELEASE_PHOTO_FLAG_AND_SCHEMA is on; `manage.py make_schema --release <version> --out <folder>` rebuilds
them from a release's JSON file (a test checks that they match)."""
import json
from pathlib import Path

from django.conf import settings

from .photo_access import LABELS_EN, PHOTO, draft_all, read_draft

SITE = "https://fungalcharacters.org"
BOOLEANS = {"boolean_present_absent": ["present", "absent"], "boolean_yes_no": ["yes", "no"]}
NO_NEGATIVE = {"mm", "µm", "g", "count", "per mm", "days", "%", "mg/g dry weight"}
SEVERAL = {"checkbox"}             # value types that take any number of value options
ONLY_OPTIONS = {"radio", "checkbox", "drop_down"}  # value types whose value must be one of the options
TOOL_NAME = "record_fungus_characters_from_photos"


def _number(unit, minimum=True):
    out = {"type": "number"}
    if minimum and unit in NO_NEGATIVE:
        out["minimum"] = 0
    return out


def value_schema(c):
    """The JSON Schema for one character's value."""
    kind, unit = c["value_type"] or "", c["unit"]   # a character may have no value type (or a hidden one)
    options = [{"const": o["code"], "title": o["name"], **({"description": o["definition"]} if o["definition"] else {})}
               for o in c["value_options"]]
    if options:
        one = {"oneOf": options}
        if kind in SEVERAL:
            return {"type": "array", "items": one, "uniqueItems": True, "minItems": 1}
        if kind in ONLY_OPTIONS:
            return one
        return {"anyOf": [one, {"type": "string", "description": "Free text, when none of the value options fits."}]}
    if kind in BOOLEANS:
        return {"type": "string", "enum": BOOLEANS[kind]}
    if kind == "boolean_true_false":
        return {"type": "boolean"}
    if kind == "text_box_range_um":
        number = _number(unit)
        return {"type": "object", "properties": {"min": number, "max": number, "mean": number},
                "required": ["min", "max"], "additionalProperties": False}
    if kind.startswith("text_box_number"):
        return _number(unit, minimum=unit != "decimal degrees")
    if kind == "media":
        return {"type": "string", "format": "uri"}
    return {"type": "string"}


def character_schema(c, access):
    schema = {"title": c["name"]}
    if c["definition"]:
        schema["description"] = c["definition"]
    schema.update(value_schema(c))
    schema["x-code"] = c["code"]
    schema["x-id"] = f"{SITE}/id/{c['code']}"
    if c["scientific_name"] and c["scientific_name"] != c["name"]:
        schema["x-scientific-name"] = c["scientific_name"]
    schema["x-part"] = c["part"]
    schema["x-value-type"] = c["value_type"]
    if c["unit"]:
        schema["x-unit"] = c["unit"]
    if c["applies_to_fungus_types"]:
        schema["x-only-for"] = c["applies_to_fungus_types"]
    a = access.get(c["code"])
    if a:
        schema["x-observed-by"] = {"key": a["access"], "label": LABELS_EN[a["access"]], "reason": a["reason"]}
    return schema


def _about(doc, proposal):
    return (f"Fungal Characters, release {doc['version']} ({doc['released']}), {doc['homepage']}. "
            f"License {doc['license']}. Keys are permanent character codes (FCC#####); value options are permanent "
            f"codes (FCV#####), each with its name as title. Units are in x-unit. x-observed-by says what it takes "
            f"to observe a character." + (" PROPOSAL for the next release, not yet published." if proposal else ""))


def build_schema(doc, access, proposal=False):
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"{SITE}/downloads/{doc['version']}/fungal_characters_v{doc['version']}_schema.json",
        "title": f"A description of one fungus, using Fungal Characters release {doc['version']}",
        "description": _about(doc, proposal),
        "type": "object",
        "properties": {c["code"]: character_schema(c, access) for c in doc["characters"]},
        "additionalProperties": False,
        "x-release": doc["version"],
        "x-observed-by-values": LABELS_EN,
    }


def build_photo_tool(doc, access, proposal=False):
    """A tool definition (the shape used by Anthropic's and OpenAI's APIs: name, description, input schema) holding
    only the characters a photo can show."""
    properties = {c["code"]: character_schema(c, access) for c in doc["characters"]
                  if access.get(c["code"], {}).get("access") == PHOTO}
    return {
        "name": TOOL_NAME,
        "description": ("Record the characters of one fungus that its photos show. Fill in a character only if the "
                        "photos clearly show it; leave it out otherwise. Never guess from what a species usually looks "
                        "like. Use the value option codes given. " + _about(doc, proposal)),
        "input_schema": {"type": "object", "properties": properties, "additionalProperties": False},
    }


def write(doc, access, out_dir, proposal=False):
    """Write both files; returns their paths."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"fungal_characters_v{doc['version']}"
    paths = (out_dir / f"{stem}_schema.json", out_dir / f"{stem}_photo_tool.json")
    for path, content in zip(paths, (build_schema(doc, access, proposal), build_photo_tool(doc, access, proposal))):
        path.write_text(json.dumps(content, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return paths


def release_access(doc):
    """What it takes to observe each character, for building the schema from a release: the release's own
    observed_by fields (from 1.4.0), so the files can be rebuilt exactly; for an older release, the website table,
    else the draft file, else the rules."""
    if any(c.get("observed_by") for c in doc["characters"]):
        return {c["code"]: {"access": c["observed_by"], "reason": c["observed_by_reason"]}
                for c in doc["characters"] if c.get("observed_by")}
    from .models import PhotoAccess
    saved = {p.character.code: {"access": p.access, "reason": p.reason, "doubtful": p.doubtful}
             for p in PhotoAccess.objects.select_related("character")}
    return saved or read_draft() or {r["code"]: r for r in draft_all(doc)}


def release_doc(version):
    path = settings.BASE_DIR / "data" / "releases" / version / f"fungal_characters_v{version}.json"
    return json.loads(path.read_text(encoding="utf-8"))
