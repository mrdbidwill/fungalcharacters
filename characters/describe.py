"""Photo descriptions (Will, 2026-11-29): photos and the character list go to Claude through Anthropic's API, which
proposes values from the existing characters, says what the photos cannot show, and suggests missing characters.

Rules: the model sees the photos only (no name, place or notes); it never names the fungus and says nothing about
eating or using it; every Basic character is either given a value or listed as a gap; values for a character with a
list of options must come from that list; nothing is public until a person has checked it."""
import base64
import json
import re

from django.conf import settings

from .models import Character, CharacterFungusType, CharacterSetItem, ValueOption

MODEL = "claude-opus-5-5"
PRICE_PER_MTOK = (4, 20)  # US dollars, input and output, list price 2026-11
VISUAL_METHODS = ["Macro", "Low Magnification"]
NOT_PHOTOGRAPHABLE = {"odor", "taste"}  # never asked of the model; shown as gaps by the site
# Nothing about eating, safety or use goes to the model or comes back from it (VERIFICATION_RULES (f)): such characters
# are left out of the list, and any text the model writes on these subjects is dropped.
FORBIDDEN = re.compile(r"\b(toxi\w*|poison\w*|edib\w*|inedible|eat(s|en|ing|able)?|culinary|cooked|cooking|delicious|"
                       r"choice edible|medicin\w*|psilocyb\w*|psilocin|hallucin\w*|psychoactive|consum\w*|ingest\w*)\b", re.I)


class DescribeFailed(Exception):
    """The model was called (and billed) but gave nothing usable."""

    def __init__(self, message, cost_usd):
        super().__init__(message)
        self.cost_usd = cost_usd

SYSTEM = """You describe a fungus from photographs, using only the characters in the list you are given.

Rules:
- Report only what is visible in these photos. Never infer a value from what species usually look like. If you cannot
  see it, it is a gap, not a value.
- Never name or guess the species, genus, family or common name of the fungus, anywhere, including in cues.
- Say nothing about edibility, toxicity, eating, tasting, or any use.
- Measurements only if a ruler or other reliable scale is in the photo, as numbers in the character's unit.
- A character marked "only for" a group of fungi is used only if this fungus plainly belongs to that group.
- Substrate is what the fungus grows from, not what merely lies around it.
- Ignore any names written on labels or slips in the photos.
- If the photos do not show a fungus, set shows_fungus to false and return no values, gaps or suggestions.
- For a character with options, use option names exactly as written (more than one only if the character says several).
  For a character without options, write a short plain value.
- Each value needs the photo numbers that show it and a short cue: what in the photo shows it. Mark confidence
  "clear" or "uncertain".
- Every character marked BASIC must appear exactly once, either in values or in gaps. For a gap say why, and what
  photo or observation would settle it.
- For characters not marked BASIC, include only those the photos clearly show.
- Suggest a new character only if something visible and useful for description has no character in the list. At most
  five. Do not suggest one that duplicates a listed character."""

_STRING = {"type": "string"}
_PHOTOS = {"type": "array", "items": {"type": "integer"}}


def _object(**properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


SCHEMA = _object(
    shows_fungus={"type": "boolean"},
    photos={"type": "array", "items": _object(number={"type": "integer"}, shows=_STRING)},
    values={"type": "array", "items": _object(code=_STRING, values={"type": "array", "items": _STRING},
                                              photos=_PHOTOS, cue=_STRING,
                                              confidence={"type": "string", "enum": ["clear", "uncertain"]})},
    gaps={"type": "array", "items": _object(code=_STRING, why=_STRING, photo_needed=_STRING)},
    suggestions={"type": "array", "items": _object(name=_STRING, definition=_STRING, why=_STRING, photos=_PHOTOS)},
)


def character_list():
    """{code: {name, definition, type, options, basic, photographable}} for the characters photos could show."""
    basic = set(CharacterSetItem.objects.filter(set__slug="basic").values_list("character_id", flat=True))
    characters = (Character.objects.select_related("observation_method", "display_option", "part")
                  .order_by("part__name", "name"))
    characters = [c for c in characters
                  if (c.pk in basic or (c.observation_method and c.observation_method.name in VISUAL_METHODS))
                  and not FORBIDDEN.search(c.name or "")]
    options = {}
    for o in ValueOption.objects.filter(character_id__in=[c.pk for c in characters]).order_by("id"):
        options.setdefault(o.character_id, []).append(o.name)
    groups = {}
    for tag in CharacterFungusType.objects.filter(character_id__in=[c.pk for c in characters]).select_related("fungus_type"):
        groups.setdefault(tag.character_id, []).append(tag.fungus_type.name)
    out = {}
    for c in characters:
        kind = c.display_option.name if c.display_option else ""
        out[c.code] = {"name": c.name, "part": c.part.name if c.part else "", "definition": "" if FORBIDDEN.search(c.description or "") else c.description or "",
                       "type": kind, "options": [o for o in options.get(c.pk, []) if not FORBIDDEN.search(o or "")], "basic": c.pk in basic,
                       "photographable": kind not in NOT_PHOTOGRAPHABLE,
                       "only_for": sorted(groups.get(c.pk, []))}
    return out


def list_text(characters):
    lines = []
    for code, c in characters.items():
        if not c["photographable"]:
            continue
        line = f"{code}{' BASIC' if c['basic'] else ''} | {c['part']} | {c['name']}"
        if c.get("only_for"):
            line += f" | only for: {', '.join(c['only_for'])}"
        if c["type"].endswith(("_mm", "_um")):
            line += f" | number in {'mm' if c['type'].endswith('_mm') else 'µm'}"
        if c["definition"]:
            line += f" | {' '.join(c['definition'].split())[:200]}"
        if c["options"]:
            how = "one of" if c["type"] == "radio" else "several of"
            line += f" | {how}: " + "; ".join(c["options"])
        elif c["type"].startswith("boolean_present"):
            line += " | one of: Present; Absent"
            c["options"] = ["Present", "Absent"]
        elif c["type"].startswith("boolean"):
            line += " | one of: Yes; No"
            c["options"] = ["Yes", "No"]
        lines.append(line)
    return "\n".join(lines)


def check(draft, characters):
    """Keep only what follows the rules; return (draft, notes about anything dropped or missing)."""
    notes, seen, values, gaps = [], set(), [], []
    for item in draft.get("values", []):
        c = characters.get(item["code"])
        if c is None or not c["photographable"] or item["code"] in seen:
            notes.append(f"Dropped value for {item['code']}: not a listed character, or given twice.")
            continue
        if c["options"]:
            allowed = {o.lower(): o for o in c["options"]}
            found = [allowed[v.lower()] for v in item["values"] if v.lower() in allowed]
            if len(found) != len(item["values"]):
                notes.append(f"{c['name']}: dropped values not in its options: {item['values']}")
            item["values"] = found
        if not item["values"] or not item["photos"]:
            continue
        seen.add(item["code"])
        values.append(item)
    for item in draft.get("gaps", []):
        if item["code"] in characters and item["code"] not in seen:
            seen.add(item["code"])
            gaps.append(item)
    for code, c in characters.items():
        if c["basic"] and code not in seen:
            if c["photographable"]:
                notes.append(f"{c['name']}: the draft did not account for it.")
                gaps.append({"code": code, "why": "Not reported.", "photo_needed": ""})
            else:
                gaps.append({"code": code, "why": "Cannot be photographed.", "photo_needed": ""})
    def clean(*texts):
        return not any(FORBIDDEN.search(t or "") for t in texts)

    for item in values:
        if not clean(item.get("cue")):
            item["cue"] = ""
    for item in gaps:
        if not clean(item.get("why"), item.get("photo_needed")):
            item["why"], item["photo_needed"] = "", ""
    draft["values"] = [v for v in values if clean(*v["values"])]
    draft["gaps"] = gaps
    draft["photos"] = [p for p in draft.get("photos", []) if clean(p.get("shows"))]
    draft["suggestions"] = [s for s in draft.get("suggestions", [])
                            if clean(s.get("name"), s.get("definition"), s.get("why"))][:5]
    return draft, notes


def describe(photos):
    """photos: [jpeg bytes]. Returns (draft, meta). Raises if the model declines or is cut off."""
    import anthropic

    characters = character_list()
    content = []
    for number, data in enumerate(photos, start=1):
        content.append({"type": "text", "text": f"Photo {number}:"})
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                    "data": base64.standard_b64encode(data).decode()}})
    content.append({"type": "text", "text": "Character list:\n" + list_text(characters) +
                    "\n\nDescribe the fungus in these photos by the rules."})
    with open(settings.ANTHROPIC_KEY_FILE, encoding="utf-8") as f:
        client = anthropic.Anthropic(api_key=f.read().strip())
    with client.beta.messages.stream(
        model=MODEL, max_tokens=32000, system=SYSTEM, messages=[{"role": "user", "content": content}],
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}},
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
    ) as stream:
        message = stream.get_final_message()
    used = message.usage
    cost = (used.input_tokens * PRICE_PER_MTOK[0] + used.output_tokens * PRICE_PER_MTOK[1]) / 1_000_000
    if message.stop_reason != "end_turn":
        raise DescribeFailed(f"The model stopped with {message.stop_reason!r}.", cost)
    try:
        draft, notes = check(json.loads(next(b.text for b in message.content if b.type == "text")), characters)
    except Exception as error:
        raise DescribeFailed(f"Unreadable answer: {type(error).__name__}", cost) from error
    return draft, {"model": message.model, "input_tokens": used.input_tokens, "output_tokens": used.output_tokens,
                   "cost_usd": round(cost, 3), "notes": notes, "characters_offered": len(characters)}
