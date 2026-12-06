"""Pages for community definitions (Will, 2026-12-06; the rules are in characters/definitions.py)."""
from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _, gettext_lazy

from . import definitions
from .models import DefinitionVersion, Source
from .permissions import is_admin
from .views import contributor_required, find_code, item_url, posted, visible


class DefinitionForm(forms.Form):
    text = forms.CharField(
        label=gettext_lazy("Your definition"), max_length=2000, widget=forms.Textarea(attrs={"rows": 4}),
        help_text=gettext_lazy("One or two short sentences in your own words, saying what is observed. Do not paste "
                               "text from books, websites or AI tools: everything here is public domain (CC0)."))
    source = forms.ModelChoiceField(
        queryset=Source.objects.order_by("title"), required=False, empty_label=gettext_lazy("No source"),
        label=gettext_lazy("Based on (optional)"),
        help_text=gettext_lazy("The book, paper or website your definition follows, if any. Not in the list? Add it "
                               "under Sources first."))
    locator = forms.CharField(
        label=gettext_lazy("Page or web address (optional)"), max_length=300, required=False,
        help_text=gettext_lazy("For example a page number, or the address of the Wikipedia article."))
    reason = forms.CharField(
        label=gettext_lazy("Note for the history (optional)"), max_length=200, required=False,
        help_text=gettext_lazy("Why you wrote or changed it; shown in the public edit history."))

    def clean_text(self):
        text = " ".join(self.cleaned_data["text"].split())
        if text.startswith("="):
            raise forms.ValidationError(_("Please do not begin with “=”."))
        return text


def _item(request, code):
    model, obj = find_code(code.upper())
    if obj is None or not visible(model, request.user).filter(pk=obj.pk).exists():
        raise Http404
    return obj


@contributor_required
def definition(request, code):
    """Write or edit your own version of an item's definition; or remove it."""
    obj = _item(request, code)
    kind = definitions.item_type(obj)
    mine = DefinitionVersion.objects.filter(item_type=kind, item_id=obj.pk, author=request.user).first()
    if request.method == "POST" and request.POST.get("action") == "remove":
        if mine is not None:
            definitions.remove_version(mine, request.user)
            messages.success(request, _("Your definition was removed."))
        return redirect(item_url(obj))
    initial = {"text": mine.text, "source": mine.source_id, "locator": mine.locator} if mine else {}
    form = DefinitionForm(posted(request), initial=initial)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        version = definitions.save_version(obj, request.user, data["text"], data["source"], data["locator"],
                                           data["reason"])
        main = definitions.main_version(kind, obj.pk)
        if main and main.pk == version.pk:
            messages.success(request, _("Saved. Yours is now the main definition."))
        else:
            messages.success(request, _("Saved. Your definition is listed with the others; it becomes the main one "
                                        "when more people agree with it than with the current main definition."))
        return redirect(item_url(obj))
    others = [v for v in definitions.for_items(kind, [obj.pk], request.user).get(obj.pk, []) if not v.mine]
    return render(request, "characters/definition_form.html", {
        "obj": obj, "form": form, "mine": mine, "others": others, "cancel_url": item_url(obj),
        "is_character": kind == definitions.CHARACTER_TYPE})


def _version_target(pk):
    version = get_object_or_404(DefinitionVersion, pk=pk)
    obj = definitions.MODEL_OF[version.item_type].objects.filter(pk=version.item_id).first()
    if obj is None:
        raise Http404
    return version, obj


@contributor_required
def agree(request, pk):
    if request.method != "POST":
        raise Http404
    version, obj = _version_target(pk)
    if version.author_id == request.user.id:
        messages.error(request, _("You cannot agree with your own definition."))
    elif definitions.agree(version, request.user):
        messages.success(request, _("Thank you: you agree with this definition."))
    else:
        messages.success(request, _("Your agreement was taken back."))
    return redirect(item_url(obj))


@contributor_required
def hide(request, pk):
    """Admins only: hide an abusive version (kept in the history; can be shown again from the Django admin)."""
    if request.method != "POST":
        raise Http404
    if not is_admin(request.user):
        raise PermissionDenied
    version, obj = _version_target(pk)
    definitions.set_hidden(version, True, request.user)
    messages.success(request, _("Hidden."))
    return redirect(item_url(obj))
