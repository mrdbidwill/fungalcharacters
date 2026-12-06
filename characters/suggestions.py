"""Suggest a change (Will, 2026-11-29): anyone may propose new wording for a character or value option, including the
original entries; an admin accepts (tidying the wording if needed), declines, or sets it aside for 7 days. Accepted
wording is credited to the person who suggested it in the public edit history. An accepted removal hides the entry
from the public. Open to visitors without an account since 2026-12-02 (Will: "as easy as possible for anyone who
takes time to look at the website to engage and make an impact")."""
import hashlib
import re

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _, gettext_lazy
from django.views.decorators.http import require_POST

from .forms import CONTROL, ensure_history_baseline, set_label
from .normalize import normalize_name
from .models import CHARACTER_TYPE, VALUE_TYPE, Character, ItemMeta, Suggestion, ValueOption
from .permissions import is_admin

PER_DAY = 40                 # per account
VISITOR_PER_DAY = 20         # per visitor without an account (address hashed, kept one day in the cache only)
LOOK_AGAIN_DAYS = 7
LINK = re.compile(r"https?://|www\.|\.(com|org|net|ru|info|xyz)\b", re.I)
FIELDS = {"name": gettext_lazy("Name"), "scientific_name": gettext_lazy("Latin name"),
          "definition": gettext_lazy("Definition")}


def current_wording(obj):
    values = {"name": obj.name or ""}   # definitions: each person writes their own version (2026-12-06)
    if isinstance(obj, Character):
        values["scientific_name"] = obj.props.get("name_scientific", "")
    return values


def _clean(text):
    return CONTROL.sub("", (text or "").replace("\r\n", "\n")).strip()


class SuggestForm(forms.Form):
    name = forms.CharField(label=FIELDS["name"], max_length=255)
    scientific_name = forms.CharField(label=FIELDS["scientific_name"], max_length=255, required=False)
    hide = forms.BooleanField(label=gettext_lazy("This entry should be removed (for example, it repeats another)"),
                              required=False)
    why = forms.CharField(label=gettext_lazy("Why (optional)"), max_length=1000, required=False,
                          widget=forms.Textarea(attrs={"rows": 3}),
                          help_text=gettext_lazy("What is wrong or missing, and where your wording comes from (a "
                                                 "book, a page, your own experience). If accepted, the beginning is "
                                                 "shown in the public edit history."))
    visitor_name = forms.CharField(label=gettext_lazy("Your name (optional)"), max_length=60, required=False,
                                   help_text=gettext_lazy("Shown with the change if it is accepted. Leave it empty "
                                                          "to be credited as “a visitor”."))
    website = forms.CharField(required=False, label="Website")   # a trap: hidden from people, filled in by robots

    def __init__(self, *args, obj, visitor=False, **kwargs):
        initial = current_wording(obj)
        super().__init__(*args, initial=initial, **kwargs)
        self.before = initial
        self.visitor = visitor
        if "scientific_name" not in initial:
            del self.fields["scientific_name"]
        if not visitor:
            del self.fields["visitor_name"], self.fields["website"]
        else:
            self.fields["website"].widget.attrs.update({"tabindex": "-1", "autocomplete": "off"})

    def is_robot(self):
        return self.visitor and bool(self.data.get("website"))

    def clean(self):
        data = super().clean()
        if self.visitor:
            # Visitors' text is checked for links, the usual cargo of spam; people with an account may cite them.
            for field in ("name", "scientific_name", "why", "visitor_name"):
                if LINK.search(data.get(field) or ""):
                    self.add_error(field, _("Please leave out web addresses. Name the book or website instead."))
        self.after = {k: _clean(data.get(k)) for k in self.before
                      if k in data and _clean(data.get(k)) != _clean(self.before[k])}
        for field, text in self.after.items():
            if text.startswith("="):   # a spreadsheet would read it as a formula
                self.add_error(field, _("Please do not begin with “=”."))
        if "name" in self.after and not normalize_name(self.after["name"]):
            self.add_error("name", _("Must contain at least one letter or number."))
        if not self.errors and not self.after and not data.get("hide"):
            raise forms.ValidationError(_("Nothing is different yet. Change the wording, or tick the box."))
        return data


def _visitor_allowed(request):
    """At most VISITOR_PER_DAY suggestions a day from one visitor without an account. The address is used only
    hashed with the site's secret, as a one-day counter in the cache; it is not stored with the suggestion."""
    from allauth.core.internal.httpkit import get_client_ip
    key = "suggest:" + hashlib.sha256((settings.SECRET_KEY + get_client_ip(request)).encode()).hexdigest()[:32]
    cache.add(key, 0, timeout=86400)
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=86400)
        count = 1
    return count <= VISITOR_PER_DAY


def suggest(request, code):
    from .views import find_code, item_url, visible
    model, obj = find_code(code)
    if obj is None or not visible(model, request.user).filter(pk=obj.pk).exists():
        raise Http404
    visitor = not request.user.is_authenticated
    if not visitor:
        from .models import Consent
        if not Consent.has_current(request.user):   # people with an account agree to the terms once, as for editing
            from django.urls import reverse
            return redirect(reverse("characters:agree") + "?next=" + request.get_full_path())
    form = SuggestForm(request.POST if request.method == "POST" else None, obj=obj, visitor=visitor)
    thanks = _("Thank you. Your suggestion is waiting for an admin, who will accept it, decline it or look at it "
               "again soon.")
    if request.method == "POST" and form.is_robot():
        messages.success(request, thanks)          # same answer; nothing saved
        return redirect(item_url(obj))
    if request.method == "POST" and form.is_valid():
        since = timezone.now() - timezone.timedelta(days=1)
        if visitor:
            allowed = _visitor_allowed(request)
        else:
            allowed = Suggestion.objects.filter(user=request.user, created_at__gte=since).count() < PER_DAY
        if not allowed:
            messages.error(request, _("That is the most suggestions for one day. Please continue tomorrow."))
        else:
            Suggestion.objects.create(
                user=None if visitor else request.user,
                visitor_name=" ".join(form.cleaned_data.get("visitor_name", "").split())[:60] if visitor else "",
                item_type=CHARACTER_TYPE if model is Character else VALUE_TYPE, item_id=obj.pk,
                code=obj.code, before=form.before, after=form.after, hide=form.cleaned_data["hide"],
                why=form.cleaned_data["why"])
            messages.success(request, thanks)
            return redirect(item_url(obj))
    name = obj.name if model is Character else f"{obj.character.name}: {obj.name}"
    return render(request, "characters/suggest.html", {"form": form, "obj": obj, "name": name, "back": item_url(obj),
                                                       "visitor": visitor})


def _item(suggestion):
    model = Character if suggestion.item_type == CHARACTER_TYPE else ValueOption
    return model.objects.filter(pk=suggestion.item_id).first()


def page(request):
    """The admin sees everyone's suggestions; others see their own."""
    if not request.user.is_authenticated:
        from django.contrib.auth.views import redirect_to_login
        return redirect_to_login(request.get_full_path())
    admin = is_admin(request.user)
    qs = Suggestion.objects.select_related("user")
    if not admin:
        qs = qs.filter(user=request.user)
    due = Suggestion.due().values("pk")
    waiting = list(qs.filter(pk__in=due).order_by("created_at", "id"))
    later = list(qs.filter(status=Suggestion.PENDING).exclude(pk__in=due).order_by("look_again_at", "id"))
    decided = Paginator(qs.exclude(status=Suggestion.PENDING).order_by("-decided_at", "-id"), 30).get_page(request.GET.get("page"))
    from .views import visible
    for s in waiting + later + list(decided):
        obj = _item(s)
        if obj is not None and not visible(type(obj), request.user).filter(pk=obj.pk).exists():
            obj = None   # since hidden: not shown, even to the person who suggested something about it
        s.obj = obj
        s.title = "" if obj is None else obj.name if s.item_type == CHARACTER_TYPE else f"{obj.character.name}: {obj.name}"
        now = current_wording(obj) if obj else {}
        s.changes = [{"field": k, "label": FIELDS[k], "before": s.before.get(k, ""), "after": v,
                      "sent": (s.as_sent or {}).get(k, v),
                      "now": now.get(k, ""), "moved": obj is not None and _clean(now.get(k)) != _clean(s.before.get(k))}
                     for k, v in s.after.items()]
    return render(request, "characters/suggestions.html", {"waiting": waiting, "later": later, "decided": decided,
                                                           "admin": admin, "look_again_days": LOOK_AGAIN_DAYS})


def name_taken(suggestion, obj):
    """Another entry already using the suggested name (characters; or options of the same character)."""
    wanted = normalize_name(suggestion.after.get("name", ""))
    if not wanted:
        return None
    others = (Character.objects.all() if isinstance(obj, Character)
              else ValueOption.objects.filter(character_id=obj.character_id)).exclude(pk=obj.pk)
    return next((o for o in others if normalize_name(o.name or "") == wanted), None)


def _apply(suggestion, obj, admin=None):
    # Credited to the person who suggested it (and follows them if the account is anonymized); a visitor without an
    # account is named in the reason, since the history's user column holds accounts only.
    why = " ".join(CONTROL.sub("", suggestion.why).split())
    reason = f"Accepted suggestion {suggestion.pk}"
    if not suggestion.user_id:
        reason += f" from {suggestion.visitor_name or 'a visitor'}"
    reason += f": {why}" if why else ""
    reason = reason if len(reason) <= 100 else reason[:99] + "…"   # the history column holds 100 characters
    item_type = suggestion.item_type
    if suggestion.after:
        ensure_history_baseline(obj)
        after = suggestion.after
        if "name" in after:
            obj.name = after["name"]
        if "scientific_name" in after:
            props = dict(obj.properties or {})
            props.pop("name_scientific", None)
            if after["scientific_name"]:
                props["name_scientific"] = after["scientific_name"]
            obj.properties = props
        obj._change_reason, obj._history_user = reason, suggestion.user
        obj.save()
        for field, label_type in [("name", "name"), ("scientific_name", "scientific_name")]:
            if field in after:
                set_label(item_type, obj.pk, label_type, after[field], reason, user=suggestion.user)
        if after.get("definition"):
            # A definition suggested before community definitions (2026-12-06) becomes a version, credited to the
            # person who suggested it, or for a visitor to the admin who accepts it (the reason names the visitor).
            from . import definitions
            definitions.save_version(obj, suggestion.user or admin, after["definition"], reason=reason)
    if suggestion.hide:
        meta, _created = ItemMeta.objects.get_or_create(item_type=item_type, item_id=obj.pk)
        meta.is_hidden = True
        meta.save()


@require_POST
def decide(request, pk):
    if not is_admin(request.user):
        raise Http404
    with transaction.atomic():
        suggestion = get_object_or_404(Suggestion.objects.select_for_update(), pk=pk, status=Suggestion.PENDING)
        decision = request.POST.get("decision")
        if decision == "later":
            suggestion.look_again_at = timezone.now() + timezone.timedelta(days=LOOK_AGAIN_DAYS)
            suggestion.answer = request.POST.get("answer", "").strip()[:1000]
            suggestion.save()
            messages.success(request, _("Set aside. It comes back to the list in %(n)d days.") % {"n": LOOK_AGAIN_DAYS})
            return redirect("characters:suggestions")
        accept = decision == "accept"
        obj = _item(suggestion)
        if accept:
            # The admin may tidy the suggested wording before accepting; what was sent is kept.
            edited = {k: _clean(request.POST[f"edit_{k}"]) for k in suggestion.after if f"edit_{k}" in request.POST}
            if any(v.startswith("=") for v in edited.values()) or ("name" in edited and not normalize_name(edited["name"])):
                messages.error(request, _("Not accepted: a name needs a letter or number, and no text may begin with “=”."))
                return redirect("characters:suggestions")
            if edited and edited != {k: suggestion.after[k] for k in edited}:
                suggestion.as_sent = suggestion.as_sent or dict(suggestion.after)
                suggestion.after = dict(suggestion.after, **edited)
        if accept and obj is None:
            messages.error(request, _("That entry no longer exists."))
            return redirect("characters:suggestions")
        if accept and (other := name_taken(suggestion, obj)):
            messages.error(request, _("Not accepted: %(code)s already has that name. Decline it, or edit the entry yourself.")
                           % {"code": other.code})
            return redirect("characters:suggestions")
        if accept:
            _apply(suggestion, obj, request.user)
        suggestion.status = Suggestion.ACCEPTED if accept else Suggestion.DECLINED
        suggestion.answer = request.POST.get("answer", "").strip()[:1000]
        suggestion.decided_at = timezone.now()
        suggestion.save()
    messages.success(request, _("Accepted: the change is live.") if accept else _("Declined."))
    return redirect("characters:suggestions")
