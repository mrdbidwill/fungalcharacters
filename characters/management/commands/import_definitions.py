"""Import an approved batch of definitions (docs/DECISIONS.md, definitions in batches, Will 2026-12-01).

Reads data/definitions/batch<N>_import.json: each item's definition (in our own words) with its source; options to hide
(Will's decisions); empty-string definitions to store as blank; the sources ("sources": added to the shared list if
missing) and each definition's source and exact page (DefinitionSource, shown beside the definition). Each code's name is checked first, so a stale file
cannot overwrite the wrong item. The edit history records the source and credits the admin. Refuses to run until the
file records Will's approval ("approved"). Safe to run again."""
import json

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from characters.forms import ensure_history_baseline, set_label
from characters.models import (CHARACTER_TYPE, SOURCE_TYPE, VALUE_TYPE, Character, DefinitionSource, ItemMeta,
                               Source, SourceType, ValueOption)


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("batch", type=int)
        parser.add_argument("--as", dest="username", default=settings.SITE_OWNER_USERNAME)

    @transaction.atomic
    def handle(self, *args, batch, username, **options):
        path = settings.BASE_DIR / "data" / "definitions" / f"batch{batch}_import.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        if not data.get("approved"):
            raise CommandError(f"Batch {batch} is not approved yet. Nothing was changed.")
        user = get_user_model().objects.filter(username=username, is_superuser=True).first()
        if user is None:
            raise CommandError(f"No site admin named {username!r}.")
        sources = {key: self.source(spec, user) for key, spec in data.get("sources", {}).items()}
        changed = linked = 0
        for item in data["items"]:
            model, kind = (Character, CHARACTER_TYPE) if item["code"].startswith("FCC") else (ValueOption, VALUE_TYPE)
            obj = model.objects.filter(code=item["code"]).first()
            if obj is None:
                raise CommandError(f"{item['code']} not found. Nothing was changed.")
            if obj.name != item["name"]:
                raise CommandError(f"{item['code']} is {obj.name!r}, expected {item['name']!r}. Nothing was changed.")
            if obj.description and obj.description != item["definition"]:
                continue   # someone has written a definition since the batch was drafted: theirs stays, unlinked
            if obj.description == item["definition"]:
                linked += self.link(kind, obj, sources, item)
                continue
            reason = f"Definition in our own words after {item['source']} (batch {batch}, approved {data['approved']})."
            ensure_history_baseline(obj)
            obj.description, obj._change_reason, obj._history_user = item["definition"], reason, user
            obj.save()
            set_label(kind, obj.pk, "definition", item["definition"], reason, user=user)
            changed += 1
            linked += self.link(kind, obj, sources, item)
        hidden = 0
        for code in data.get("hide", []):
            obj = ValueOption.objects.filter(code=code).first()
            if obj is None:
                continue
            meta, _ = ItemMeta.objects.get_or_create(item_type=VALUE_TYPE, item_id=obj.pk)
            if not meta.is_hidden:
                meta.is_hidden = True
                meta.save()
                hidden += 1
        blanked = ValueOption.objects.filter(code__in=data.get("blank_to_null", []), description="").update(description=None)
        cleared = 0
        for c in Character.objects.filter(code__in=data.get("clear_units", [])):
            if (c.properties or {}).get("unit"):   # Will, 2026-12-01: a unit that does not fit is left blank
                ensure_history_baseline(c)
                c.properties = {k: v for k, v in c.properties.items() if k != "unit"}
                c._change_reason, c._history_user = "Unit left blank: mg/g dry weight does not fit (Will, 2026-12-01).", user
                c._definition_source_set = True
                c.save()
                cleared += 1
        self.stdout.write(f"Batch {batch}: {changed} definitions added, {linked} sources linked, {hidden} options hidden, "
                          f"{blanked} blanks tidied, {cleared} units cleared.")

    def source(self, spec, user):
        """The source in the shared list: an existing one (match_title), or found or added by title."""
        if "match_title" in spec:
            found = Source.objects.filter(title=spec["match_title"]).first()
            if found is None:
                raise CommandError(f"Source {spec['match_title']!r} not found. Nothing was changed.")
            return found
        found = Source.objects.filter(title=spec["title"]).first()
        if found:
            return found
        source = Source(title=spec["title"], author=spec.get("author", ""), ref=spec.get("ref", ""),
                        comments=spec.get("comments", ""),
                        source_type=SourceType.objects.filter(name=spec.get("type", "Website")).first())
        source._change_reason, source._history_user = "Added as the source of definitions (Will, 2026-12-01).", user
        source.save()
        ItemMeta.objects.update_or_create(item_type=SOURCE_TYPE, item_id=source.pk, defaults={"created_by": user})
        return source

    def link(self, kind, obj, sources, item):
        """Record the definition's source; returns 1 if it was new or changed."""
        if item.get("source_key") == "term":
            source = obj.source   # plain wording that restates the name: it follows the term's own source
        else:
            source = sources.get(item.get("source_key"))
        if source is None:
            return 0
        _, created = DefinitionSource.objects.update_or_create(
            item_type=kind, item_id=obj.pk, defaults={"source": source, "locator": item.get("locator", "")})
        return int(created)
