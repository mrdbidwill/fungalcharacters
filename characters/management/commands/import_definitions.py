"""Import an approved batch of definitions (docs/DECISIONS.md, definitions in batches, Will 2026-12-01).

Reads data/definitions/batch<N>_import.json: each item's definition (in our own words) with its source; options to hide
(Will's decisions); empty-string definitions to store as blank. Each code's name is checked first, so a stale file
cannot overwrite the wrong item. The edit history records the source and credits the admin. Refuses to run until the
file records Will's approval ("approved"). Safe to run again."""
import json

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from characters.forms import ensure_history_baseline, set_label
from characters.models import CHARACTER_TYPE, VALUE_TYPE, Character, ItemMeta, ValueOption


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
        changed = 0
        for item in data["items"]:
            model, kind = (Character, CHARACTER_TYPE) if item["code"].startswith("FCC") else (ValueOption, VALUE_TYPE)
            obj = model.objects.filter(code=item["code"]).first()
            if obj is None:
                raise CommandError(f"{item['code']} not found. Nothing was changed.")
            if obj.name != item["name"]:
                raise CommandError(f"{item['code']} is {obj.name!r}, expected {item['name']!r}. Nothing was changed.")
            if obj.description == item["definition"]:
                continue
            if obj.description:
                continue   # someone has written a definition since the batch was drafted: theirs stays
            reason = f"Definition in our own words after {item['source']} (batch {batch}, approved {data['approved']})."
            ensure_history_baseline(obj)
            obj.description, obj._change_reason, obj._history_user = item["definition"], reason, user
            obj.save()
            set_label(kind, obj.pk, "definition", item["definition"], reason, user=user)
            changed += 1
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
        self.stdout.write(f"Batch {batch}: {changed} definitions added, {hidden} options hidden, {blanked} blanks tidied.")
