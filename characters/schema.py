"""Machine-readable schema of a release, for AI vision tools and developers (Will, 2026-11-30).

Built by script from a release's JSON file, never by hand, so every release can rebuild it:
- <stem>_schema.json: a JSON Schema (draft 2020-12) for one description of one fungus. Every character of the release
  is a property, keyed by its permanent code (FCC#####); value options are given by their permanent codes (FCV#####)
  with their names as titles; units are stated; each property says what it takes to observe it ("x-observed-by").
- <stem>_photo_tool.json: a tool (function) definition with the same property schemas, but only the characters marked
  "visible in photos", so an AI fills in only what a photo can show.

Approved with the photo flag (Will, 2026-12-01); first published in release 1.4.0. `make_release` writes both files
while settings.RELEASE_PHOTO_FLAG_AND_SCHEMA is on; `manage.py make_schema --release <version> --out <folder>` rebuilds
them from a release's JSON file (a test checks that they match).

From release 1.6.0 (AI access fixes, 2026-12-05; files of earlier releases are rebuilt exactly as they were):
- value-option lists use anyOf, not oneOf (same meaning: the codes are unique, asserted here), which OpenAI accepts;
- the tool also holds the lengths and widths in mm, to be filled in only when a ruler or scale is in the photos;
- the tool takes optional `evidence` and `gaps`, with the field names of the site's own Describe feature;
- <stem>_photo_tool_openai.json: the same tool in OpenAI's function shape."""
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
MM = "text_box_number_mm"
RULER = "Only if a ruler or scale is visible in the photos; otherwise leave out."


def _from(doc, version):
    """The release is this version or later. A made-up version (e.g. in a test) counts as the newest."""
    try:
        return tuple(int(x) for x in doc["version"].split(".")[:3]) >= version
    except ValueError:
        return True


def _from_160(doc):
    """Release 1.6.0 or later: the AI access fixes apply (see above)."""
    return _from(doc, (1, 6, 0))


def _sentence(text):
    """Text ending in a full stop, so a following sentence does not run on (from 1.7.0; Will, 2026-12-05)."""
    text = text.rstrip()
    return text if text.endswith((".", "!", "?")) else text + "."


def _number(unit, minimum=True):
    out = {"type": "number"}
    if minimum and unit in NO_NEGATIVE:
        out["minimum"] = 0
    return out


def value_schema(c, any_of=True):
    """The JSON Schema for one character's value. any_of=False: the shape of releases before 1.6.0 (oneOf)."""
    kind, unit = c["value_type"] or "", c["unit"]   # a character may have no value type (or a hidden one)
    options = [{"const": o["code"], "title": o["name"], **({"description": o["definition"]} if o["definition"] else {})}
               for o in c["value_options"]]
    if options:
        codes = [o["const"] for o in options]
        assert len(set(codes)) == len(codes), f"{c.get('code')}: a value option code twice"   # so anyOf == oneOf
        one = {"anyOf" if any_of else "oneOf": options}
        if kind in SEVERAL:
            return {"type": "array", "items": one, "uniqueItems": True, "minItems": 1}
        if kind in ONLY_OPTIONS:
            return one
        free = {"type": "string", "description": "Free text, when none of the value options fits."}
        return {"anyOf": options + [free]} if any_of else {"anyOf": [one, free]}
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


def character_schema(c, access, any_of=True, ruler=False, stop=False):
    schema = {"title": c["name"]}
    if c["definition"] or ruler:
        definition = _sentence(c["definition"]) if stop and ruler and c["definition"] else c["definition"]
        schema["description"] = " ".join(x for x in (definition, RULER if ruler else "") if x)
    schema.update(value_schema(c, any_of))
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
        "properties": {c["code"]: character_schema(c, access, _from_160(doc)) for c in doc["characters"]},
        "additionalProperties": False,
        "x-release": doc["version"],
        "x-observed-by-values": LABELS_EN,
    }


def _measured_in_photos(c, access):
    """A length or width in mm (not µm, not a weight) taken in the field: a ruler in the photo can show it."""
    return c["value_type"] == MM and access.get(c["code"], {}).get("access") == "measurement"


_ITEM = {"type": "object", "additionalProperties": False}
EVIDENCE = {
    "description": "Optional. For any value given: the photo numbers (1 = first photo) that show it, a short cue "
                   "(what in the photo shows it), and confidence.",
    "type": "array",
    "items": {**_ITEM, "required": ["code"], "properties": {
        "code": {"type": "string", "pattern": "^FCC[0-9]{5}$"},
        "photos": {"type": "array", "items": {"type": "integer", "minimum": 1}},
        "cue": {"type": "string"},
        "confidence": {"type": "string", "enum": ["clear", "uncertain"]}}}}
GAPS = {
    "description": "Optional. Characters these photos cannot show: the code, why, and what photo or observation "
                   "would settle it.",
    "type": "array",
    "items": {**_ITEM, "required": ["code"], "properties": {
        "code": {"type": "string", "pattern": "^FCC[0-9]{5}$"},
        "why": {"type": "string"},
        "photo_needed": {"type": "string"}}}}


def build_photo_tool(doc, access, proposal=False):
    """A tool definition (Anthropic's shape: name, description, input_schema) holding only the characters a photo
    can show (from 1.6.0 also the mm sizes, for when a ruler is in the photos, and optional evidence and gaps)."""
    new = _from_160(doc)
    properties = {c["code"]: character_schema(c, access, new, ruler=new and _measured_in_photos(c, access),
                                              stop=_from(doc, (1, 7, 0)))
                  for c in doc["characters"]
                  if access.get(c["code"], {}).get("access") == PHOTO or (new and _measured_in_photos(c, access))}
    description = ("Record the characters of one fungus that its photos show. Fill in a character only if the "
                   "photos clearly show it; leave it out otherwise. Never guess from what a species usually looks "
                   "like. Use the value option codes given. ")
    if new:
        properties["evidence"] = EVIDENCE
        properties["gaps"] = GAPS
        description += ("Sizes in mm (x-unit mm) only if a ruler or scale is visible in the photos; otherwise leave "
                        "them out. Optionally, list in evidence the photos, cue and confidence (clear or uncertain) "
                        "behind each value, and in gaps the characters the photos cannot show and what would settle "
                        "them. ")
    return {
        "name": TOOL_NAME,
        "description": description + _about(doc, proposal),
        "input_schema": {"type": "object", "properties": properties, "additionalProperties": False},
    }


def build_openai_tool(doc, access, proposal=False):
    """The same tool in OpenAI's function shape (from 1.6.0). No "strict": strict needs every property required."""
    tool = build_photo_tool(doc, access, proposal)
    return {"type": "function", "function": {"name": tool["name"], "description": tool["description"],
                                             "parameters": tool["input_schema"]}}


def write(doc, access, out_dir, proposal=False):
    """Write the files (two, or three from 1.6.0); returns their paths."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"fungal_characters_v{doc['version']}"
    files = [(f"{stem}_schema.json", build_schema), (f"{stem}_photo_tool.json", build_photo_tool)]
    if _from_160(doc):
        files.append((f"{stem}_photo_tool_openai.json", build_openai_tool))
    paths = [out_dir / name for name, _ in files]
    for path, content in zip(paths, (build(doc, access, proposal) for _, build in files)):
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
