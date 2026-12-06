import re
from difflib import SequenceMatcher

from django import forms
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _
from django.db import transaction
from django.db.models import Q

from .models import (
    DISPLAY_OPTION_TYPE, CHARACTER_TYPE, VALUE_TYPE, Character, CharacterFungusType, CodeCounter, DisplayOption,
    FungusType, ItemMeta, Label, Source, ValueOption,
)
from .normalize import normalize_name

AGREE_LABEL = _("I agree: everything I add to fungalcharacters.org is dedicated to the public domain (CC0 1.0), "
                "free for anyone to use in any way, and I have the right to share it.")
AGREE_HELP = mark_safe(_('Do not paste text copied from books or websites unless its license allows it. '
                         '<a href="/privacy/">Contributions and privacy</a>.'))

CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
SIMILARITY = 0.85  # names at least this similar (after normalizing) are shown before saving


def item_type_of(obj):
    return {
        Character: CHARACTER_TYPE, ValueOption: VALUE_TYPE,
        Source: "SourceData", DisplayOption: "DisplayOption",
    }[type(obj)]


def make_value_type_key(text):
    """A permanent key in the existing style: lower case words joined by underscores; unique."""
    import re
    base = re.sub(r"[^a-z0-9]+", "_", (text or "").lower().replace("µ", "u")).strip("_") or "value_type"
    key, n = base, 2
    while DisplayOption.objects.filter(name=key).exists():
        key, n = f"{base}_{n}", n + 1
    return key


def ensure_history_baseline(obj):
    """Before the first site change to a release row, record its release version in the history,
    so the history can show what it was before."""
    model = type(obj)
    if obj.pk is None or model.history.filter(id=obj.pk).exists():
        return
    original = model.objects.filter(pk=obj.pk).first()
    if original is not None:
        model.history.bulk_history_create(
            [original], default_change_reason="As released", default_date=original.updated_at,
        )


def set_label(item_type, item_id, label_type, text, reason, language="en", user=None):
    """Create, update or remove one label so it matches `text`. Returns (label or None, created)."""
    text = (text or "").strip()
    label = Label.objects.filter(
        labelable_type=item_type, labelable_id=item_id, language=language, label_type=label_type
    ).first()
    if label:
        ensure_history_baseline(label)
    def credit(row):   # only a row this call writes is credited to `user`
        if user is not None:
            row._history_user = user

    if label and not text:
        credit(label)
        label._change_reason = reason
        label.delete()
    elif label and label.text != text:
        label.text = text
        credit(label)
        label._change_reason = reason
        label.save()
    elif not label and text:
        label = Label(labelable_type=item_type, labelable_id=item_id, language=language,
                      label_type=label_type, text=text)
        credit(label)
        label._change_reason = reason
        label.save()
        return label, True
    return label if text else None, False


class ReasonForm(forms.Form):
    reason = forms.CharField(
        label=_("Reason for this change"), required=False, max_length=100,
        widget=forms.Textarea(attrs={"rows": 2}),
        help_text=_("Optional. Shown in the public edit history."),
    )


class TrackedForm(forms.ModelForm):
    """Adds a per-change reason, the duplicate / similar-name check, and site bookkeeping."""

    dup_field = "name"
    reason = ReasonForm.base_fields["reason"]
    confirm_similar = forms.BooleanField(
        required=False, label=_("Save anyway: this is not the same as the similar names listed above"),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.similar = []
        self.fields[self.dup_field].required = True
        for name, field in self.fields.items():   # screen readers read each field's explanation with it
            if field.help_text:
                field.widget.attrs.setdefault("aria-describedby", f"id_{name}_helptext")

    def candidates(self):
        return self._meta.model.objects.all()

    def clean(self):
        cleaned = super().clean()
        for name, text in list(cleaned.items()):
            if isinstance(text, str) and CONTROL.search(text):  # would break the spreadsheet and XML releases
                cleaned[name] = CONTROL.sub("", text)
        value = cleaned.get(self.dup_field)
        if not value:
            return cleaned
        norm = normalize_name(value)
        if not norm:
            self.add_error(self.dup_field, _("Must contain at least one letter or number."))
            return cleaned
        # The instance still holds the old value here, so we can tell whether the name changed.
        changed = self.instance.pk is None or normalize_name(getattr(self.instance, self.dup_field)) != norm
        if not changed:
            return cleaned
        qs = self.candidates()
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        exact = []
        for obj in qs:
            other = normalize_name(getattr(obj, self.dup_field))
            if other == norm:
                exact.append(obj)
            elif SequenceMatcher(None, other, norm).ratio() >= SIMILARITY:
                self.similar.append(obj)
        if exact:
            listed = "; ".join(f"“{getattr(o, self.dup_field)}” ({getattr(o, 'code', None) or 'ID ' + str(o.pk)})" for o in exact)
            self.add_error(self.dup_field, _("Already exists, ignoring case, spacing and punctuation: %(listed)s.") % {"listed": listed})
        elif self.similar and not cleaned.get("confirm_similar"):
            self.add_error(None, _("Similar names already exist (listed below). Check they are not the same, then tick “Save anyway”."))
        return cleaned

    def change_reason(self):
        return self.cleaned_data.get("reason", "")

    @transaction.atomic
    def save(self, commit=True):
        obj = super().save(commit=False)
        is_new = obj.pk is None
        ensure_history_baseline(obj)
        self.before_save(obj, is_new)
        obj._change_reason = self.change_reason()
        obj.save()
        if is_new:
            ItemMeta.objects.create(item_type=item_type_of(obj), item_id=obj.pk, created_by=self.user)
            if isinstance(obj, (Character, ValueOption)) and obj.description:
                # The creator's definition is their version (community definitions, 2026-12-06).
                from .models import DefinitionVersion
                version = DefinitionVersion(item_type=item_type_of(obj), item_id=obj.pk, text=obj.description,
                                            author=self.user)
                version._change_reason, version._history_user = self.change_reason() or "Definition added", self.user
                version.save()
        self.after_save(obj)
        return obj

    def before_save(self, obj, is_new):
        pass

    def after_save(self, obj):
        pass


class CharacterForm(TrackedForm):
    name_scientific = forms.CharField(label=_("Latin name"), max_length=255, required=False,
                                      help_text=_("The same name with only the mushroom term in Latin: cap = pileus, "
                                                  "stem = stipe, gills = lamellae. For example Pileus Width for Cap Width."))
    unit = forms.CharField(label=_("Unit"), max_length=30, required=False, help_text=_("e.g. mm, µm. Leave blank if none."))
    applies_to = forms.ModelMultipleChoiceField(
        queryset=FungusType.objects.order_by("name"), required=False,
        widget=forms.CheckboxSelectMultiple,
        label=_("Fungus type"), help_text=_("A rough grouping by common kind of mushroom, used to narrow the list. "
                                            "Leave all unticked if the character applies to all fungi."),
    )

    class Meta:
        model = Character
        fields = [
            "name", "name_scientific", "description", "unit", "part", "observation_method",
            "display_option", "applies_to", "source", "comments",
        ]
        labels = {"name": _("Name"), "description": _("Definition"), "part": _("Part"),
                  "observation_method": _("Observation method"), "display_option": _("Recorded as"),
                  "source": _("Source"), "comments": _("Comments")}
        help_texts = {
            "name": _("A plain English name, for example Cap Width or Gill Attachment."),
            "description": _("One or two short sentences, in your own words, saying what is observed. Do not paste "
                             "text from books or websites."),
            "part": _("The part of the fungus it describes; used to group the list (shown as “Listed under”)."),
            "observation_method": _("How it is observed: by eye, with a hand lens, a microscope, a chemical test…"),
            "display_option": _("How a value is written down when describing a mushroom: a number, text, a color, "
                                "one or more choices from a list…"),
            "source": _("Where the term or its definition comes from. Not in the list? Add it under Sources first."),
            "comments": _("Optional notes kept with the character."),
        }
        widgets = {"description": forms.Textarea(attrs={"rows": 4}), "comments": forms.Textarea(attrs={"rows": 3})}

    intro = _("Search the list first: if the character is already there, write your definition on its page instead. "
              "A new character needs a name, a short definition in your own words, and how it is recorded. "
              "After saving, add its value options from the character's page.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields(self.Meta.fields)
        if self.instance.pk:   # definitions are edited as versions (✏️ on the page; Will, 2026-12-06)
            del self.fields["description"]
        for name, empty in (("part", _("Choose a part")), ("observation_method", _("Choose how it is observed")),
                            ("display_option", _("Choose how it is recorded")), ("source", _("No source"))):
            self.fields[name].empty_label = empty
        if self.instance.pk:
            props = self.instance.props
            self.initial.setdefault("name_scientific", props.get("name_scientific", ""))
            self.initial.setdefault("unit", props.get("unit", ""))
            self.initial.setdefault("applies_to", list(self.instance.applies_to.values_list("pk", flat=True)))

    def before_save(self, obj, is_new):
        if is_new:
            obj.code = CodeCounter.next_code("FCC", Character)
        props = dict(obj.properties or {})
        for key in ("name_scientific", "unit"):
            value = self.cleaned_data.get(key, "").strip()
            if value:
                props[key] = value
            else:
                props.pop(key, None)
        obj.properties = props

    def after_save(self, obj):
        reason = self.change_reason()
        set_label(CHARACTER_TYPE, obj.pk, "name", obj.name, reason)
        set_label(CHARACTER_TYPE, obj.pk, "scientific_name", self.cleaned_data.get("name_scientific"), reason)
        set_label(CHARACTER_TYPE, obj.pk, "definition", obj.description, reason)
        wanted = set(self.cleaned_data.get("applies_to") or [])
        for tag in obj.fungus_type_tags.select_related("fungus_type"):
            if tag.fungus_type not in wanted:
                ensure_history_baseline(tag)
                tag._change_reason = reason
                tag.delete()
            else:
                wanted.discard(tag.fungus_type)
        for ft in wanted:
            tag = CharacterFungusType(character=obj, fungus_type=ft)
            tag._change_reason = reason
            tag.save()

    def _save_m2m(self):
        pass  # "applies to" tags are saved in after_save (they have their own history).


class ValueOptionForm(TrackedForm):
    class Meta:
        model = ValueOption
        fields = ["name", "description", "source", "comments"]
        labels = {"name": _("Value option"), "description": _("Definition"), "source": _("Source"), "comments": _("Comments")}
        help_texts = {
            "name": _("One allowed choice for this character, for example Adnate under Gill Attachment."),
            "description": _("One short sentence, in your own words, saying what this choice means for this character."),
            "source": _("Where the term or its definition comes from. Not in the list? Add it under Sources first."),
            "comments": _("Optional notes kept with the value option."),
        }
        widgets = {"description": forms.Textarea(attrs={"rows": 3}), "comments": forms.Textarea(attrs={"rows": 3})}

    intro = _("Check the character's page first: if the choice is already listed, write your definition for it "
              "there instead. Give the choice a short name and say what it means.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["source"].empty_label = _("No source")
        if self.instance.pk:   # definitions are edited as versions (✏️ on the page; Will, 2026-12-06)
            del self.fields["description"]

    def candidates(self):
        return ValueOption.objects.filter(character=self.instance.character)

    def before_save(self, obj, is_new):
        if is_new:
            obj.code = CodeCounter.next_code("FCV", ValueOption)

    def after_save(self, obj):
        set_label(VALUE_TYPE, obj.pk, "name", obj.name, self.change_reason())
        set_label(VALUE_TYPE, obj.pk, "definition", obj.description, self.change_reason())


class DisplayOptionForm(TrackedForm):
    """People type a display name; a new value type gets a permanent key made from it (never changed later)."""
    dup_field = "label_text"
    label_text = forms.CharField(label=_("Value type"), max_length=255,
                                 help_text=_("The name people see, for example “Number (mm)”."))

    class Meta:
        model = DisplayOption
        fields = ["description", "comments"]
        labels = {"description": _("Description"), "comments": _("Comments")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields(["label_text", "description", "comments", "reason", "confirm_similar"])
        if self.instance.pk:
            self.initial.setdefault("label_text", self.instance.display_name("en"))
            self.fields["label_text"].help_text = _("The name people see. Its permanent key, used by programs, stays “%(key)s”.") % {"key": self.instance.name}

    def before_save(self, obj, is_new):
        if is_new:
            obj.name = make_value_type_key(self.cleaned_data["label_text"])

    def after_save(self, obj):
        set_label(DISPLAY_OPTION_TYPE, obj.pk, "name", self.cleaned_data["label_text"], self.change_reason())
        obj._display_names = None


class SourceForm(TrackedForm):
    """Anyone signed in may add a published source; only recognized experts and admins may add "Unpublished work"
    (Will, 2026-12-01). An unpublished work with no author is credited to the person adding it."""
    dup_field = "title"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from .models import UNPUBLISHED_WORK, is_expert
        self.may_add_unpublished = is_expert(self.user)
        field = self.fields["source_type"]
        if not self.may_add_unpublished:
            keep = self.instance.source_type_id if self.instance.pk else None
            field.queryset = field.queryset.exclude(Q(name=UNPUBLISHED_WORK) & ~Q(pk=keep))

    def clean(self):
        cleaned = super().clean()
        from .models import UNPUBLISHED_WORK
        kind = cleaned.get("source_type")
        if kind and kind.name == UNPUBLISHED_WORK:
            changed = not self.instance.pk or self.instance.source_type_id != kind.pk
            if changed and not self.may_add_unpublished:
                self.add_error("source_type", _("Only recognized experts can add unpublished work as a source."))
            if not cleaned.get("author") and self.user is not None:
                cleaned["author"] = self.user.username
        return cleaned

    class Meta:
        model = Source
        fields = ["title", "author", "ref", "item_code", "source_type", "comments"]
        labels = {"title": _("Title"), "author": _("Author"), "ref": _("Reference / URL"), "item_code": _("Item code"),
                  "source_type": _("Type"), "comments": _("Comments")}


class SignupExtraForm(forms.Form):
    """Extra sign-up field (allauth ACCOUNT_SIGNUP_FORM_CLASS): agreement to the contribution terms."""

    agree = forms.BooleanField(required=True, label=AGREE_LABEL, help_text=AGREE_HELP)

    def signup(self, request, user):
        from .models import Consent
        Consent.record(user)


class AgreeForm(forms.Form):
    agree = forms.BooleanField(required=True, label=AGREE_LABEL, help_text=AGREE_HELP)

