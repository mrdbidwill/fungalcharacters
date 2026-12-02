"""Value type display names that read after "Recorded as:" (Will, 2026-12-01). Only the names people see change; the
permanent keys stay. The history keeps the old names and credits the admin. Safe to run again."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from characters.forms import set_label
from characters.models import DisplayOption

NAMES = {   # key: (current display name, new display name)
    "radio": ("Choose one (list)", "One choice from the list"),
    "checkbox": ("Choose any (checkboxes)", "Any number of choices from the list"),
    "drop_down": ("Choose one (drop-down menu)", "One choice from a drop-down list"),
}
REASON = 'Display name reworded to read after "Recorded as" (Will, 2026-12-01).'


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--as", dest="username", default=settings.SITE_OWNER_USERNAME)

    def handle(self, *args, username, **options):
        user = get_user_model().objects.filter(username=username, is_superuser=True).first()
        if user is None:
            raise CommandError(f"No site admin named {username!r}.")
        changed = 0
        for key, (old, new) in NAMES.items():
            vt = DisplayOption.objects.filter(name=key).first()
            if vt is None:
                continue
            label, _ = set_label("DisplayOption", vt.pk, "name", new, REASON, user=user)
            changed += 1
        self.stdout.write(f"{changed} value type names set.")
