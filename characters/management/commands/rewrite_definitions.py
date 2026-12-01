"""Replace definitions with the freshly written ones in characters/data (2026-11-29), keeping the edit history.
An entry may carry its own reason as a third item; an empty text removes the definition. Safe to run again. Each
code's name is checked first, so a wrong list cannot overwrite the wrong entry."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from characters.data import corrections_2026_12_01, rewrites_2026_11_29, rewrites_books_2026_11_29
from characters.forms import ensure_history_baseline, set_label
from characters.models import CHARACTER_TYPE, VALUE_TYPE, Character, ValueOption

SETS = {"site": rewrites_2026_11_29, "books": rewrites_books_2026_11_29, "corrections": corrections_2026_12_01}
SITE_REASON = "Definition written afresh: the earlier wording matched a page that is not public domain."


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--set", dest="which", choices=sorted(SETS), default="site")
        parser.add_argument("--as", dest="username", default=settings.SITE_OWNER_USERNAME,
                            help="The admin credited in the edit history (default: the site owner).")

    @transaction.atomic
    def handle(self, *args, which="site", username=None, **options):
        data = SETS[which]
        user = get_user_model().objects.filter(username=username or settings.SITE_OWNER_USERNAME,
                                               is_superuser=True).first()
        if user is None:
            raise CommandError("Give an admin to credit with --as.")
        reason = getattr(data, "REASON", SITE_REASON)
        OPTIONS, CHARACTERS = data.OPTIONS, data.CHARACTERS
        changed = 0
        for model, item_type, entries in [(ValueOption, VALUE_TYPE, OPTIONS), (Character, CHARACTER_TYPE, CHARACTERS)]:
            for code, (name, text, *own) in entries.items():
                why = own[0] if own else reason
                text = text or None   # a blank definition is stored as NULL, as in the release
                obj = model.objects.get(code=code)
                if obj.name != name:
                    raise CommandError(f"{code} is {obj.name!r}, expected {name!r}. Nothing was changed.")
                if obj.description == text:
                    continue
                ensure_history_baseline(obj)
                obj.description, obj._change_reason, obj._history_user = text, why, user
                obj.save()
                set_label(item_type, obj.pk, "definition", text, why, user=user)
                changed += 1
        self.stdout.write(f"{changed} definitions replaced.")
