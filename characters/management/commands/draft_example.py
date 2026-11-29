"""Draft a photo description of one iNaturalist observation (CC0 or the owner's own) and save it as a JSON file for
review. Usage: manage.py draft_example <observation id> --out <file>. Needs ANTHROPIC_KEY_FILE."""
import json
import urllib.request
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from characters.describe import describe

AGENT = {"User-Agent": "fungalcharacters"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as response:
        return response.read()


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("observation", type=int)
        parser.add_argument("--out", required=True)

    def handle(self, observation, out, **options):
        found = json.loads(get(f"https://api.inaturalist.org/v1/observations/{observation}"))["results"]
        if not found:
            raise CommandError("No such observation.")
        obs = found[0]
        if any(p.get("license_code") != "cc0" for p in obs["photos"]):
            raise CommandError("Only observations whose photos are all CC0.")
        photos = [{"number": n, "id": p["id"], "url": p["url"].replace("square", "large"),
                   "original": p["url"].replace("square", "original")}
                  for n, p in enumerate(obs["photos"][:20], start=1)]
        draft, meta = describe([get(p["original"]) for p in photos])
        folder = Path(out).parent / str(observation)
        folder.mkdir(parents=True, exist_ok=True)
        for p in photos:  # the smaller copies the page shows
            (folder / f"{p['number']}.jpg").write_bytes(get(p["url"]))
        result = {"observation": observation, "observer": obs["user"]["login"], "photos": photos,
                  "collector_text": obs.get("description") or "", "draft": draft, "meta": meta}
        with open(out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=1)
        self.stdout.write(f"{len(draft['values'])} values, {len(draft['gaps'])} gaps, "
                          f"{len(draft['suggestions'])} suggestions; ${meta['cost_usd']} ({meta['model']}); {out}")
