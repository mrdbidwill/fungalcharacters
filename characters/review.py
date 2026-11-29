"""The collector's decisions on a description, which can be changed at any time. The AI's proposal is never edited;
the decisions are kept beside it:
    {"changes": {code: {"action": "change" | "remove", "values": [...], "text": "", "at": "YYYY-MM-DD"}},
     "added":   {code: {"values": [...], "text": "", "at": "YYYY-MM-DD"}}}    (characters the photos could not show)"""
from django.utils import timezone

BOOLEANS = {"boolean_present_absent": ["Present", "Absent"], "boolean_yes_no": ["Yes", "No"]}


def options_by_character(characters, options):
    """{character pk: [option names]} for the editor."""
    found = {}
    for option in options.filter(character_id__in=[c.pk for c in characters]).order_by("id"):
        if option.name:
            found.setdefault(option.character_id, []).append(option.name)
    for c in characters:
        if c.pk not in found and c.display_option and c.display_option.name in BOOLEANS:
            found[c.pk] = BOOLEANS[c.display_option.name]
    return found


def normalized(review):
    """The decisions in today's form; the first form was {"wrong": {code: note}}."""
    changes = dict(review.get("changes", {}))
    for code, note in review.get("wrong", {}).items():
        changes.setdefault(code, {"action": "change" if note else "remove", "values": [], "text": note, "at": ""})
    return {"changes": changes, "added": dict(review.get("added", {}))}


def chosen(entry):
    return ", ".join(entry["values"] + ([entry["text"]] if entry["text"] else []))


def read_post(post, values, gaps, previous):
    """Decisions from the submitted form. values and gaps are the rows shown (with their allowed options)."""
    before, today = normalized(previous), timezone.now().date().isoformat()
    # Decisions about anything not on the form now (a character since hidden) are carried over, not dropped.
    shown = {row["code"] for row in values + gaps}
    out = {kind: {code: d for code, d in before[kind].items() if code not in shown} for kind in ("changes", "added")}

    def entry(row):
        code, allowed = row["code"], row["options"]
        picked = [o for o in post.getlist(f"opt-{code}") if o in allowed]
        return picked, post.get(f"txt-{code}", "").strip()[:300]

    def keep(kind, code, new):
        old = before[kind].get(code)
        same = old and {k: v for k, v in old.items() if k != "at"} == new
        out[kind][code] = dict(new, at=old["at"] if same else today)

    for row in values:
        picked, text = entry(row)
        if post.get(f"rm-{row['code']}"):
            keep("changes", row["code"], {"action": "remove", "values": [], "text": ""})
        elif picked or text:
            given = {v.lower() for v in picked + ([text] if text else [])}
            if given != {v.lower() for v in row["values"]}:
                keep("changes", row["code"], {"action": "change", "values": picked, "text": text})
    for row in gaps:
        picked, text = entry(row)
        if picked or text:
            keep("added", row["code"], {"values": picked, "text": text})
    return out
