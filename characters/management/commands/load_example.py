"""Load a drafted photo description (data/examples/<observation>.json) for the admin to check. An example that is
already there keeps its review and stays as it is unless --replace is given."""
import json

from django.core.management.base import BaseCommand

from characters.examples import EXAMPLES_DIR
from characters.models import PhotoExample


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("observation", type=int)
        parser.add_argument("--replace", action="store_true", help="Replace the draft; clears the review, unpublishes.")

    def handle(self, observation, replace=False, **options):
        data = json.loads((EXAMPLES_DIR / f"{observation}.json").read_text(encoding="utf-8"))
        if PhotoExample.objects.filter(observation=observation).exists() and not replace:
            self.stdout.write("Already loaded; left as it is.")
            return
        PhotoExample.objects.update_or_create(observation=observation, defaults={
            "data": data, "review": {}, "published": False, "published_at": None})
        self.stdout.write(f"Loaded {observation}: private until published.")
