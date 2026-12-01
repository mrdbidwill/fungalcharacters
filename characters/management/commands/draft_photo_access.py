"""Draft the photo flag for every character of a release by rule (characters/photo_access.py) and write
data/proposals/photo_access_draft.csv. Prints the doubtful cases. Changes nothing in the database."""
from collections import Counter

from django.core.management.base import BaseCommand

from characters.photo_access import draft_all, write_draft
from characters.schema import release_doc


class Command(BaseCommand):
    help = "Draft the 'visible in photos' flag from a release (default 1.3.0)."

    def add_arguments(self, parser):
        parser.add_argument("--release", default="1.3.0")

    def handle(self, *args, release, **options):
        rows = draft_all(release_doc(release))
        write_draft(rows)
        self.stdout.write(f"{len(rows)} characters: " + ", ".join(f"{k} {n}" for k, n in Counter(r["access"] for r in rows).most_common()))
        doubtful = [r for r in rows if r["doubtful"]]
        self.stdout.write(f"{len(doubtful)} doubtful:")
        for r in doubtful:
            self.stdout.write(f"  {r['code']} {r['name']}: {r['access']} — {r['reason']}")
