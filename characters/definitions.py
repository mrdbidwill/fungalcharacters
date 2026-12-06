"""Definitions written by the community (Will, 2026-12-06).

Any signed-in user may write their own version of the definition of any character or value option. Versions never
overwrite each other: each is shown with its author, keeps its own edit history, and may name a source. Signed-in
users may agree with one version per item; the version with the most agreements is the main definition (ties go to
the older version). The main definition is copied into the release table's description, so the API, releases, search
and the AI tool files keep reading one definition. The definition an item already had is kept as a version without
an author ("earlier definition"; its history names who wrote it). Admins only hide abusive versions.
"""
from django.db import transaction
from django.utils import timezone
from django.db.models import Count

from .models import (CHARACTER_TYPE, VALUE_TYPE, Character, DefinitionAgreement, DefinitionSource, DefinitionVersion,
                     ValueOption)

TYPE_OF = {Character: CHARACTER_TYPE, ValueOption: VALUE_TYPE}
MODEL_OF = {CHARACTER_TYPE: Character, VALUE_TYPE: ValueOption}


def item_type(obj):
    return TYPE_OF[type(obj)]


def ensure_earlier(obj):
    """The definition an item already had becomes its first version (once), with its recorded source."""
    kind = item_type(obj)
    if not obj.description or DefinitionVersion.objects.filter(item_type=kind, item_id=obj.pk).exists():
        return
    ds = DefinitionSource.objects.filter(item_type=kind, item_id=obj.pk).first()
    version = DefinitionVersion(item_type=kind, item_id=obj.pk, text=obj.description,
                                source_id=ds.source_id if ds else None, locator=ds.locator if ds else "",
                                created_at=obj.created_at or timezone.now())
    version._change_reason = "The definition the item already had"
    version.save()


def ranked(kind, item_id, include_hidden=False):
    """The item's versions, main first: most agreements, then the older."""
    qs = DefinitionVersion.objects.filter(item_type=kind, item_id=item_id)
    if not include_hidden:
        qs = qs.filter(hidden=False)
    return list(qs.annotate(n_agree=Count("agreements")).select_related("author", "source")
                .order_by("-n_agree", "created_at", "pk"))


def main_version(kind, item_id):
    versions = ranked(kind, item_id)
    return versions[0] if versions else None


@transaction.atomic
def sync(obj, actor=None):
    """Copy the main version into the item (description, its definition source, the English definition label), with
    a history entry crediting the version's author. Nothing happens if it is already there."""
    from .forms import ensure_history_baseline, set_label
    kind = item_type(obj)
    main = main_version(kind, obj.pk)
    text = main.text if main else None
    if (obj.description or None) == text:
        return False
    who = (main.author.username if main and main.author else None)
    reason = (f"Main definition: the version by {who}" if who else "Main definition: the earlier definition") \
        if main else "Main definition removed: no version left"
    if main:
        reason += f" ({main.n_agree} agree)"
    ensure_history_baseline(obj)
    obj.description = text
    obj._change_reason = reason
    obj._history_user = (main.author if main and main.author else actor)
    obj._definition_source_set = True
    obj._from_versions = True
    obj.save()
    DefinitionSource.objects.filter(item_type=kind, item_id=obj.pk).delete()
    if main and main.source_id:
        DefinitionSource.objects.create(item_type=kind, item_id=obj.pk, source_id=main.source_id, locator=main.locator)
    set_label(kind, obj.pk, "definition", text, reason, user=obj._history_user)
    return True


@transaction.atomic
def save_version(obj, user, text, source=None, locator="", reason=""):
    """Create or update this user's version of the item's definition, then update the main definition."""
    ensure_earlier(obj)
    kind = item_type(obj)
    version = DefinitionVersion.objects.filter(item_type=kind, item_id=obj.pk, author=user).first()
    if version is None:
        version = DefinitionVersion(item_type=kind, item_id=obj.pk, author=user)
    version.text, version.source, version.locator = text.strip(), source, (locator or "").strip()
    version._change_reason = reason or ("Definition added" if version.pk is None else "Definition changed")
    version._history_user = user
    version.save()
    sync(obj, user)
    return version


@transaction.atomic
def remove_version(version, user, reason=""):
    obj = MODEL_OF[version.item_type].objects.get(pk=version.item_id)
    version._change_reason = reason or "Definition removed by its author"
    version._history_user = user
    version.delete()
    sync(obj, user)


@transaction.atomic
def agree(version, user):
    """Agree with a version (or take the agreement back if already given). One agreement per person per item; one's
    own version cannot be agreed with. Returns True if the person now agrees with it."""
    if version.author_id == user.id or version.hidden:
        return False
    existing = DefinitionAgreement.objects.filter(item_type=version.item_type, item_id=version.item_id, user=user).first()
    now_agrees = not (existing and existing.version_id == version.pk)
    if existing:
        existing.delete()
    if now_agrees:
        DefinitionAgreement.objects.create(version=version, item_type=version.item_type, item_id=version.item_id,
                                           user=user)
    sync(MODEL_OF[version.item_type].objects.get(pk=version.item_id), user)
    return now_agrees


@transaction.atomic
def set_hidden(version, hidden, admin, reason=""):
    version.hidden = hidden
    version._change_reason = reason or ("Hidden by an admin" if hidden else "Shown again by an admin")
    version._history_user = admin
    version.save()
    sync(MODEL_OF[version.item_type].objects.get(pk=version.item_id), admin)


def for_items(kind, ids, user=None):
    """{item id: [versions, main first]} for pages, each with .n_agree, .is_main, .mine and .agreed."""
    ids = list(ids)
    versions = (DefinitionVersion.objects.filter(item_type=kind, item_id__in=ids, hidden=False)
                .annotate(n_agree=Count("agreements")).select_related("author", "source")
                .order_by("item_id", "-n_agree", "created_at", "pk"))
    agreed = set()
    if user is not None and user.is_authenticated:
        agreed = set(DefinitionAgreement.objects.filter(item_type=kind, item_id__in=ids, user=user)
                     .values_list("version_id", flat=True))
    out = {}
    for v in versions:
        group = out.setdefault(v.item_id, [])
        v.is_main = not group
        v.mine = user is not None and user.is_authenticated and v.author_id == user.id
        v.agreed = v.pk in agreed
        group.append(v)
    return out


def release_versions(item_type=None, ids=None):
    """{(item type, id): [{"text", "by", "source", "agree", "main"}]} for the release JSON and the live download: every
    visible version, main first ("by" is the author's username; null for the earlier definition)."""
    out = {}
    qs = DefinitionVersion.objects.filter(hidden=False)
    if item_type is not None:
        qs = qs.filter(item_type=item_type, item_id__in=list(ids))
    versions = (qs.annotate(n_agree=Count("agreements"))
                .select_related("author", "source").order_by("item_type", "item_id", "-n_agree", "created_at", "pk"))
    for v in versions:
        group = out.setdefault((v.item_type, v.item_id), [])
        group.append({"text": v.text, "by": v.author.username if v.author else None,
                      "source": ({"title": v.source.title, "url": v.locator or v.source.ref or None}
                                 if v.source_id and v.source else None),
                      "agree": v.n_agree, "main": not group})
    return out
