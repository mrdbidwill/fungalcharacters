"""Suggest a change (Will, 2026-11-29): any contributor may propose new wording for a character or value option,
including the original entries; the admin accepts or declines. Accepted wording is credited to the person who
suggested it in the public edit history. An accepted removal hides the entry from the public."""
from django import forms
from django.contrib import messages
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

PER_DAY = 40
FIELDS = {"name": gettext_lazy("Name"), "scientific_name": gettext_lazy("Scientific name"),
          "definition": gettext_lazy("Definition")}


def current_wording(obj):
    values = {"name": obj.name or "", "definition": obj.description or ""}
    if isinstance(obj, Character):
        values["scientific_name"] = obj.props.get("name_scientific", "")
    return values


def _clean(text):
    return CONTROL.sub("", (text or "").replace("\r\n", "\n")).strip()


class SuggestForm(forms.Form):
    name = forms.CharField(label=FIELDS["name"], max_length=255)
    scientific_name = forms.CharField(label=FIELDS["scientific_name"], max_length=255, required=False)
    definition = forms.CharField(label=FIELDS["definition"], required=False, max_length=4000,
                                 widget=forms.Textarea(attrs={"rows": 5}))
    hide = forms.BooleanField(label=gettext_lazy("This entry should be removed (for example, it repeats another)"),
                              required=False)
    why = forms.CharField(label=gettext_lazy("Why, and where your wording comes from"), max_length=1000,
                          widget=forms.Textarea(attrs={"rows": 3}),
                          help_text=gettext_lazy("Your own words, or a source we may use. Please do not paste text "
                                                 "from books or websites. If accepted, the beginning is shown in "
                                                 "the public edit history."))

    def __init__(self, *args, obj, **kwargs):
        initial = current_wording(obj)
        super().__init__(*args, initial=initial, **kwargs)
        self.before = initial
        if "scientific_name" not in initial:
            del self.fields["scientific_name"]

    def clean(self):
        data = super().clean()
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


def suggest(request, code):
    from .views import find_code, item_url, visible
    model, obj = find_code(code)
    if obj is None or not visible(model, request.user).filter(pk=obj.pk).exists():
        raise Http404
    form = SuggestForm(request.POST if request.method == "POST" else None, obj=obj)
    if request.method == "POST" and form.is_valid():
        since = timezone.now() - timezone.timedelta(days=1)
        if Suggestion.objects.filter(user=request.user, created_at__gte=since).count() >= PER_DAY:
            messages.error(request, _("That is the most suggestions for one day. Please continue tomorrow."))
        else:
            Suggestion.objects.create(
                user=request.user, item_type=CHARACTER_TYPE if model is Character else VALUE_TYPE, item_id=obj.pk,
                code=obj.code, before=form.before, after=form.after, hide=form.cleaned_data["hide"],
                why=form.cleaned_data["why"])
            messages.success(request, _("Thank you. Your suggestion is waiting for the administrator."))
            return redirect(item_url(obj))
    name = obj.name if model is Character else f"{obj.character.name}: {obj.name}"
    return render(request, "characters/suggest.html", {"form": form, "obj": obj, "name": name, "back": item_url(obj)})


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
    waiting = list(qs.filter(status=Suggestion.PENDING).order_by("created_at", "id"))
    decided = Paginator(qs.exclude(status=Suggestion.PENDING).order_by("-decided_at", "-id"), 30).get_page(request.GET.get("page"))
    from .views import visible
    for s in waiting + list(decided):
        obj = _item(s)
        if obj is not None and not visible(type(obj), request.user).filter(pk=obj.pk).exists():
            obj = None   # since hidden: not shown, even to the person who suggested something about it
        s.obj = obj
        s.title = "" if obj is None else obj.name if s.item_type == CHARACTER_TYPE else f"{obj.character.name}: {obj.name}"
        now = current_wording(obj) if obj else {}
        s.changes = [{"label": FIELDS[k], "before": s.before.get(k, ""), "after": v,
                      "now": now.get(k, ""), "moved": obj is not None and _clean(now.get(k)) != _clean(s.before.get(k))}
                     for k, v in s.after.items()]
    return render(request, "characters/suggestions.html", {"waiting": waiting, "decided": decided, "admin": admin})


def name_taken(suggestion, obj):
    """Another entry already using the suggested name (characters; or options of the same character)."""
    wanted = normalize_name(suggestion.after.get("name", ""))
    if not wanted:
        return None
    others = (Character.objects.all() if isinstance(obj, Character)
              else ValueOption.objects.filter(character_id=obj.character_id)).exclude(pk=obj.pk)
    return next((o for o in others if normalize_name(o.name or "") == wanted), None)


def _apply(suggestion, obj):
    # Credited to the person who suggested it (and follows them if the account is anonymized).
    reason = f"Accepted suggestion {suggestion.pk}: {' '.join(CONTROL.sub('', suggestion.why).split())}"
    reason = reason if len(reason) <= 100 else reason[:99] + "…"   # the history column holds 100 characters
    item_type = suggestion.item_type
    if suggestion.after:
        ensure_history_baseline(obj)
        after = suggestion.after
        if "name" in after:
            obj.name = after["name"]
        if "definition" in after:
            obj.description = after["definition"]
        if "scientific_name" in after:
            props = dict(obj.properties or {})
            props.pop("name_scientific", None)
            if after["scientific_name"]:
                props["name_scientific"] = after["scientific_name"]
            obj.properties = props
        obj._change_reason, obj._history_user = reason, suggestion.user
        obj.save()
        for field, label_type in [("name", "name"), ("definition", "definition"), ("scientific_name", "scientific_name")]:
            if field in after:
                set_label(item_type, obj.pk, label_type, after[field], reason, user=suggestion.user)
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
        accept = request.POST.get("decision") == "accept"
        obj = _item(suggestion)
        if accept and obj is None:
            messages.error(request, _("That entry no longer exists."))
            return redirect("characters:suggestions")
        if accept and (other := name_taken(suggestion, obj)):
            messages.error(request, _("Not accepted: %(code)s already has that name. Decline it, or edit the entry yourself.")
                           % {"code": other.code})
            return redirect("characters:suggestions")
        if accept:
            _apply(suggestion, obj)
        suggestion.status = Suggestion.ACCEPTED if accept else Suggestion.DECLINED
        suggestion.answer = request.POST.get("answer", "").strip()[:1000]
        suggestion.decided_at = timezone.now()
        suggestion.save()
    messages.success(request, _("Accepted: the change is live.") if accept else _("Declined."))
    return redirect("characters:suggestions")
