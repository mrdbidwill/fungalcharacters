"""Load the drafted photo flag (data/proposals/photo_access_draft.csv) into the website table PhotoAccess.
Rows already there are kept (the admin's decisions win) unless --replace. Characters not on the site are skipped."""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from characters.models import Character, PhotoAccess
from characters.photo_access import KEYS, read_draft


class Command(BaseCommand):
    help = "Load the drafted photo flag into the database."

    def add_arguments(self, parser):
        parser.add_argument("--replace", action="store_true", help="Overwrite rows already in the table.")

    @transaction.atomic
    def handle(self, *args, replace, **options):
        draft = read_draft()
        if not draft:
            raise CommandError("No draft: run draft_photo_access first.")
        characters = {c.code: c for c in Character.objects.filter(code__in=draft)}
        have = set(PhotoAccess.objects.values_list("character__code", flat=True))
        added = replaced = 0
        for code, row in draft.items():
            if row["access"] not in KEYS:
                raise CommandError(f"{code}: unknown value {row['access']!r}")
            if code not in characters or (code in have and not replace):
                continue
            PhotoAccess.objects.update_or_create(character=characters[code], defaults={
                "access": row["access"], "reason": row["reason"], "doubtful": row["doubtful"], "checked": row.get("checked", False)})
            replaced += code in have
            added += code not in have
        missing = sorted(set(draft) - set(characters))
        self.stdout.write(f"Added {added}, replaced {replaced}; not on the site: {len(missing)} {missing[:10]}")
