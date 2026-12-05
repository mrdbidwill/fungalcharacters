"""The worked photo-description pages. Only the admin sees an example until the admin, having checked it, publishes it."""
from django.conf import settings
from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _

from .models import Character, CharacterSetItem, PhotoExample, ValueOption
from .permissions import is_admin
from .review import chosen, normalized, options_by_character, read_post

EXAMPLES_DIR = settings.BASE_DIR / "data" / "examples"


def _get(request, observation):
    example = get_object_or_404(PhotoExample, observation=observation)
    if not (example.published or is_admin(request.user)):
        raise Http404
    return example


def _rows(items, characters, order):
    """Attach each item's character; Basic set order first, then by name."""
    rows = [dict(item, character=characters[item["code"]]) for item in items if item["code"] in characters]
    rows.sort(key=lambda r: (order.get(r["character"].pk, 10_000), r["character"].name or ""))
    for r in rows:
        r["basic"] = r["character"].pk in order
    return rows


def result_context(user, draft, review, status="NOT yet reviewed by the collector"):
    """The rows of a description, for the worked example and for visitors' own results."""
    from .views import visible
    codes = [i["code"] for i in draft["values"] + draft["gaps"]]
    characters = {c.code: c for c in visible(Character, user).filter(code__in=codes).select_related("display_option", "part")}
    order = dict(CharacterSetItem.objects.filter(set__slug="basic").values_list("character_id", "position"))
    options = options_by_character(list(characters.values()), visible(ValueOption, user))
    decisions = normalized(review)
    values = _rows(draft["values"], characters, order)
    gaps = _rows(draft["gaps"], characters, order)
    lines, plain, counts = [], [], {"change": 0, "remove": 0, "added": 0}

    def offered(row, decision):
        """The character's options, plus any chosen earlier that has since been renamed or hidden."""
        allowed = options.get(row["character"].pk, [])
        return allowed + [v for v in (decision or {}).get("values", []) if v not in allowed]
    for v in values:
        v["options"] = offered(v, decisions["changes"].get(v["code"]))
        v["text"] = ", ".join(v["values"])
        v["photo_list"] = ", ".join(str(n) for n in v["photos"])
        v["decision"] = d = decisions["changes"].get(v["code"])
        if d:
            counts[d["action"]] += 1
            v["mine"] = chosen(d)
        if not d or d["action"] == "change":
            lines.append((v["character"], f"{v['mine']} (collector)" if d else v["text"]))
            plain.append((v["character"], v["mine"] if d else v["text"]))
    for g in gaps:
        g["options"] = offered(g, decisions["added"].get(g["code"]))
        g["decision"] = d = decisions["added"].get(g["code"])
        if d:
            counts["added"] += 1
            g["mine"] = chosen(d)
            lines.append((g["character"], f"{g['mine']} (collector)"))
            plain.append((g["character"], g["mine"]))
    lines.sort(key=lambda line: (order.get(line[0].pk, 10_000), line[0].name or ""))
    plain.sort(key=lambda line: (order.get(line[0].pk, 10_000), line[0].name or ""))
    text = "\n".join(f"{c.name}: {value}" for c, value in lines)
    text += f"\n\nAI proposal from photos; {status}. Lines marked (collector) were changed or added by them. " \
        "Characters: https://fungalcharacters.org/"
    # The same values, part by part, for reviewing a piece at a time (Basic set order first within the whole).
    parts = {}
    for v in values:
        parts.setdefault(v["character"].part.name if v["character"].part else _("Other"), []).append(v)
    return {
        "parts": [{"name": name, "rows": rows, "n": len(rows), "changed": sum(bool(r["decision"]) for r in rows),
                   "uncertain": sum(r.get("confidence") == "uncertain" for r in rows)}
                  for name, rows in parts.items()],
        "n_uncertain": sum(v.get("confidence") == "uncertain" for v in values),   # to check first (2026-12-05)
        "basic_values": [v for v in values if v["basic"]], "other_values": [v for v in values if not v["basic"]],
        "gaps": gaps, "suggestions": draft["suggestions"], "n_values": len(values), "n_changed": counts["change"],
        "n_removed": counts["remove"], "n_added": counts["added"], "description_text": text,
        "plain_lines": plain,   # (character, value) as the collector now has it, for the iNaturalist and MO notes
    }


def page(request, observation):
    example = _get(request, observation)
    admin = is_admin(request.user)
    draft = example.data["draft"]
    if request.method == "POST":
        if not admin:
            raise Http404
        return _review(request, example)
    hidden = example.review.get("hidden_photos", [])
    return render(request, "characters/example.html", {
        "example": example, "admin": admin, "meta": example.data["meta"],
        "photos": [p for p in example.data["photos"] if admin or p["number"] not in hidden],
        "shows": {p["number"]: p["shows"] for p in draft["photos"]}, "hidden_photos": hidden,
        "photo_base": f"/examples/{observation}/photo/",
        "linkable": [p["number"] for p in example.data["photos"] if admin or p["number"] not in hidden],
        **result_context(request.user, draft, example.review,
                         **({"status": "reviewed by the collector"} if example.published else {})),
        "collector_text": example.data.get("collector_text", "") if admin else "",
    })


def _review(request, example):
    action = request.POST.get("action")
    if action == "unpublish":
        example.published, example.published_at = False, None
        example.save()
        messages.success(request, _("Unpublished. Only you can see it."))
    else:
        rows = result_context(request.user, example.data["draft"], example.review)
        hidden = [p["number"] for p in example.data["photos"] if request.POST.get(f"hide-{p['number']}")]
        example.review = dict(read_post(request.POST, rows["basic_values"] + rows["other_values"], rows["gaps"],
                                        example.review), hidden_photos=hidden)
        if example.published:
            messages.success(request, _("Saved. The page is public, so the change shows at once."))
        elif action == "publish" and not request.POST.get("checked"):
            messages.error(request, _("Saved, not published: first tick that you checked every value."))
        elif action == "publish":
            example.published, example.published_at = True, timezone.now()
            messages.success(request, _("Published."))
        else:
            messages.success(request, _("Saved."))
        example.save()
    return redirect("characters:example", observation=example.observation)


def photo(request, observation, number):
    """Photos are served from this site (no requests to other sites from the reader's browser)."""
    example = _get(request, observation)
    if number in example.review.get("hidden_photos", []) and not is_admin(request.user):
        raise Http404
    path = EXAMPLES_DIR / str(observation) / f"{number}.jpg"
    if not path.is_file():
        raise Http404
    return FileResponse(path.open("rb"), content_type="image/jpeg")
