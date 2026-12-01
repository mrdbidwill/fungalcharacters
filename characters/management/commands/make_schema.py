"""Rebuild the machine-readable schema (JSON Schema and a photo tool definition) from a release's JSON file
(characters/schema.py), e.g. to check a release's files or to make them for an older release."""
from django.core.management.base import BaseCommand

from characters.schema import release_access, release_doc, write


class Command(BaseCommand):
    help = "Build the schema files from a release's JSON file."

    def add_arguments(self, parser):
        parser.add_argument("--release", required=True)
        parser.add_argument("--out", required=True)

    def handle(self, *args, release, out, **options):
        doc = release_doc(release)
        for path in write(doc, release_access(doc), out):
            self.stdout.write(f"Wrote {path}")
