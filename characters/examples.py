"""The worked photo-description pages. Only the admin sees an example until the admin, having checked it, publishes it."""
from django.conf import settings
from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _

from .models import Character, CharacterSetItem, PhotoExample
from .permissions import is_admin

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


def result_context(user, draft, review):
    """The rows of a description, for the worked example and for visitors' own results."""
    from .views import visible
    codes = [i["code"] for i in draft["values"] + draft["gaps"]]
    characters = {c.code: c for c in visible(Character, user).filter(code__in=codes).select_related("display_option")}
    order = dict(CharacterSetItem.objects.filter(set__slug="basic").values_list("character_id", "position"))
    wrong = review.get("wrong", {})
    values = _rows(draft["values"], characters, order)
    for v in values:
        v["text"] = ", ".join(v["values"])
        v["is_wrong"] = v["code"] in wrong
        v["note"] = wrong.get(v["code"], "")
        v["photo_list"] = ", ".join(str(n) for n in v["photos"])
    gaps = _rows(draft["gaps"], characters, order)
    return {
        "basic_values": [v for v in values if v["basic"]], "other_values": [v for v in values if not v["basic"]],
        "gaps": gaps, "suggestions": draft["suggestions"], "n_values": len(values), "n_wrong": len(wrong),
        "has_taste": any(g["character"].display_option and g["character"].display_option.name == "taste" for g in gaps),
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
        **result_context(request.user, draft, example.review),
        "collector_text": example.data.get("collector_text", "") if admin else "",
    })


def _review(request, example):
    action = request.POST.get("action")
    if action == "unpublish":
        example.published, example.published_at = False, None
        example.save()
        messages.success(request, _("Unpublished. Only you can see it."))
    else:
        codes = {v["code"] for v in example.data["draft"]["values"]}
        wrong = {code: request.POST.get(f"note-{code}", "").strip()[:300]
                 for code in codes if request.POST.get(f"wrong-{code}")}
        hidden = [p["number"] for p in example.data["photos"] if request.POST.get(f"hide-{p['number']}")]
        example.review = {"wrong": wrong, "hidden_photos": hidden}
        if action == "publish" and not request.POST.get("checked"):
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
