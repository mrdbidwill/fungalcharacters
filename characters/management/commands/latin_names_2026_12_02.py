"""Latin names follow Will's rule (2026-12-01/02): only the common term is swapped for its Latin form (cap = pileus,
stem or stalk = stipe, gills = lamellae); every other word stays English. "Short Gills" is not Lamellulae; Spore Print
and Spore Deposit are different things and both stay. Names Claude was not sure of are left for Will. Each change is
checked against the expected current Latin name first, kept in the history and credited to the admin. Safe to run
again."""
import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from characters.forms import ensure_history_baseline, set_label
from characters.models import CHARACTER_TYPE, Character, Label

REASON = "Latin name: only cap, stem and gills are swapped; other words stay English (Will, 2026-12-02)."
APPLY = """FCC00015 FCC00025 FCC00034 FCC00083 FCC00084 FCC00089 FCC00090 FCC00091 FCC00138 FCC00156 FCC00193 FCC00195
FCC00204 FCC00205 FCC00225 FCC00231 FCC00236 FCC00237 FCC00238 FCC00244 FCC00245 FCC00246 FCC00247 FCC00257 FCC00258
FCC00282 FCC00283 FCC00284 FCC00287 FCC00297 FCC00298 FCC00299 FCC00314 FCC00324 FCC00325 FCC00396 FCC00397 FCC00406
FCC00407 FCC00408 FCC00411 FCC00412 FCC00413 FCC00414 FCC00415 FCC00416 FCC00417 FCC00418 FCC00421 FCC00422 FCC00437
FCC00438 FCC00447 FCC00450 FCC00452 FCC00745 FCC00746""".split()
SWAPS = [(r"\bCaps\b", "Pilei"), (r"\bCap\b", "Pileus"), (r"\bStems\b", "Stipes"), (r"\bStem\b", "Stipe"),
         (r"\bStalk\b", "Stipe"), (r"\bGills\b", "Lamellae"), (r"\bGill\b", "Lamellae")]


def by_rule(name):
    for a, b in SWAPS:
        name = re.sub(a, b, name)
    return name


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--as", dest="username", default=settings.SITE_OWNER_USERNAME)

    @transaction.atomic
    def handle(self, *args, username, **options):
        user = get_user_model().objects.filter(username=username, is_superuser=True).first()
        if user is None:
            raise CommandError(f"No site admin named {username!r}.")
        changed = 0
        for c in Character.objects.filter(code__in=APPLY):
            new = by_rule(c.name)
            label = Label.objects.filter(labelable_type=CHARACTER_TYPE, labelable_id=c.pk, label_type="scientific_name",
                                         language="en").values_list("text", flat=True).first()
            if (c.properties or {}).get("name_scientific") == new and label == new:
                continue
            ensure_history_baseline(c)
            c.properties = {**(c.properties or {}), "name_scientific": new}
            c._change_reason, c._history_user, c._definition_source_set = REASON, user, True
            c.save()
            set_label(CHARACTER_TYPE, c.pk, "scientific_name", new, REASON, user=user)
            changed += 1
        self.stdout.write(f"{changed} Latin names set by the rule.")
