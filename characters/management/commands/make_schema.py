"""Build the machine-readable schema (JSON Schema and a photo tool definition) from a release's JSON file
(characters/schema.py). By default writes the proposal for the next release into data/proposals/schema/."""
from django.core.management.base import BaseCommand

from characters.schema import PROPOSALS_DIR, proposal_access, release_doc, write


class Command(BaseCommand):
    help = "Build the schema files from a release (default: the proposal from 1.3.0)."

    def add_arguments(self, parser):
        parser.add_argument("--release", default="1.3.0")
        parser.add_argument("--out", default=str(PROPOSALS_DIR / "schema"))

    def handle(self, *args, release, out, **options):
        doc = release_doc(release)
        for path in write(doc, proposal_access(doc), out, proposal=True):
            self.stdout.write(f"Wrote {path}")
