"""Remove the Amazon affiliate short links (amzn.to, tag from mrdbid.com) from the sources' item code field (Will,
2026-12-06: "Remove them"). The edit history keeps each change. Safe to run again."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from characters.forms import ensure_history_baseline
from characters.models import Source

REASON = "Amazon affiliate link removed from the item code (Will, 2026-12-06)."
AMAZON = Q(item_code__icontains="amzn.") | Q(item_code__icontains="amazon.")


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--as", dest="username", default=settings.SITE_OWNER_USERNAME,
                            help="The admin credited in the edit history (default: the site owner).")

    @transaction.atomic
    def handle(self, *args, username=None, **options):
        user = get_user_model().objects.filter(username=username, is_superuser=True).first()
        if user is None:
            raise CommandError("Give an admin to credit with --as.")
        changed = 0
        for source in Source.objects.filter(AMAZON):
            ensure_history_baseline(source)
            source.item_code, source._change_reason, source._history_user = None, REASON, user
            source.save()
            changed += 1
        left = Source.objects.filter(AMAZON).count()
        self.stdout.write(f"{changed} links removed; {left} left.")
