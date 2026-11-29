"""Replace definitions with the freshly written ones in characters/data (2026-11-29), keeping the edit history.
Safe to run again. Each code's name is checked first, so a wrong list cannot overwrite the wrong entry."""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from characters.data.rewrites_2026_11_29 import CHARACTERS, OPTIONS
from characters.forms import ensure_history_baseline, set_label
from characters.models import CHARACTER_TYPE, VALUE_TYPE, Character, ValueOption

REASON = "Definition written afresh: the earlier wording matched a page that is not public domain."


class Command(BaseCommand):
    help = __doc__

    @transaction.atomic
    def handle(self, *args, **options):
        changed = 0
        for model, item_type, entries in [(ValueOption, VALUE_TYPE, OPTIONS), (Character, CHARACTER_TYPE, CHARACTERS)]:
            for code, (name, text) in entries.items():
                obj = model.objects.get(code=code)
                if obj.name != name:
                    raise CommandError(f"{code} is {obj.name!r}, expected {name!r}. Nothing was changed.")
                if obj.description == text:
                    continue
                ensure_history_baseline(obj)
                obj.description, obj._change_reason = text, REASON
                obj.save()
                set_label(item_type, obj.pk, "definition", text, REASON)
                changed += 1
        self.stdout.write(f"{changed} definitions replaced.")
