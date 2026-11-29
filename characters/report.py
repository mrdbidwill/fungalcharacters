"""The corrections report (Will, 2026-11-29): for each character, what collectors did with what the AI proposed, from
descriptions whose owners chose to share their decisions, and the published example. Only the admin sees it.

Agreement is counted only from complete reviews: a value nobody looked at is not a value someone agreed with."""
from django.http import Http404
from django.shortcuts import render

from .models import Character, PhotoExample, PhotoJob
from .permissions import is_admin
from .review import chosen, normalized
from .views import hidden_ids


def sources():
    """(draft, review, complete) for everything that may be counted, oldest first (the example before all)."""
    for example in PhotoExample.objects.filter(published=True):
        yield example.data["draft"], example.review, True
    for job in PhotoJob.objects.filter(status=PhotoJob.DONE, deleted=False).order_by("created_at"):
        if job.review.get("share"):
            yield job.data["draft"], job.review, bool(job.review.get("complete"))


def tally():
    rows, suggestions, totals = {}, [], {"descriptions": 0, "complete": 0}
    hidden = set(Character.objects.filter(pk__in=hidden_ids(Character)).values_list("code", flat=True))

    def row(code):
        return rows.setdefault(code, {"code": code, "proposed": 0, "agreed": 0, "changed": 0, "removed": 0,
                                      "added": 0, "examples": []})

    for draft, review, complete in sources():
        totals["descriptions"] += 1
        totals["complete"] += complete
        decisions = normalized(review)
        # A character hidden since is not on the collector's form, so nothing can be said about agreement.
        for value in (v for v in draft["values"] if v["code"] not in hidden):
            r = row(value["code"])
            r["proposed"] += 1
            d = decisions["changes"].get(value["code"])
            if d is None:
                r["agreed"] += complete
            elif d["action"] == "remove":
                r["removed"] += 1
                r["examples"].append((", ".join(value["values"]), ""))
            else:
                r["changed"] += 1
                r["examples"].append((", ".join(value["values"]), chosen(d)))
        for code, d in decisions["added"].items():
            r = row(code)
            r["added"] += 1
            r["examples"].append(("", chosen(d)))
        suggestions += draft.get("suggestions", [])
    return rows, suggestions, totals


def page(request):
    if not is_admin(request.user):
        raise Http404
    rows, suggestions, totals = tally()
    characters = {c.code: c for c in Character.objects.filter(code__in=rows)}
    found = [dict(r, character=characters[code], examples=r["examples"][-5:]) for code, r in rows.items() if code in characters]
    found.sort(key=lambda r: (-(r["changed"] + r["removed"] + r["added"]), r["character"].name or ""))
    return render(request, "characters/report.html", {
        "rows": [r for r in found if r["changed"] or r["removed"] or r["added"]],
        "untouched": [r for r in found if not (r["changed"] or r["removed"] or r["added"])],
        "suggestions": suggestions, **totals,
    })
