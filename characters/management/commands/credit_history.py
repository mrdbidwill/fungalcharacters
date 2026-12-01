"""Credit edit-history entries that name no one (Will, 2026-12-01): maintenance changes made with scripts on the admin's
instructions were saved without a user, so Recent changes showed "—". Each such entry is credited to the given admin
(default: the site owner). The "As released" entries stay as they are: they record the release, not a person.
Safe to run again."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from characters.models import (Character, CharacterFungusType, CoreSequence, DisplayOption, Label, Source,
                               ValueOption)

BASELINE = "As released"


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--as", dest="username", default=settings.SITE_OWNER_USERNAME)

    def handle(self, *args, username, **options):
        user = get_user_model().objects.filter(username=username, is_superuser=True).first()
        if user is None:
            raise CommandError(f"No site admin named {username!r}.")
        total = 0
        for model in (Character, ValueOption, Label, DisplayOption, Source, CoreSequence, CharacterFungusType):
            total += (model.history.filter(history_user__isnull=True)
                      .exclude(history_change_reason=BASELINE).update(history_user=user))
        self.stdout.write(f"{total} history entries credited to {username}.")
