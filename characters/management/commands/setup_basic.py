"""Create or refresh the Basic character set, and add the "Spore-Bearing Surface" character it needs
(Will, 2026-11-29). Safe to run again: the character is added once, and a set that already has entries is left alone (so edits made
in the admin are kept) unless --reset is given."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from characters.forms import CharacterForm, SourceForm, ValueOptionForm
from characters.models import (Character, CharacterSet, CharacterSetItem, DisplayOption, ObservationMethod, Part,
                               Source, ValueOption)

NEW_NAME = "Spore-Bearing Surface"
REASON = "Added for the Basic set (Will, 2026-11-29)."
SOURCE_TITLE = "Hymenophore (Wikipedia)"
SOURCE_URL = "https://en.wikipedia.org/wiki/Hymenophore"
OPTIONS = [
    ("Gills", "Thin blades (lamellae)."),
    ("Pores", "Openings of tubes."),
    ("Teeth", "Hanging spines or teeth."),
    ("Folds or ridges", "Blunt folds or veins rather than separate blades."),
    ("Smooth", "No gills, pores, teeth or folds."),
    ("Spores develop inside", "Spores form inside the fruit body rather than on an outer surface, as in puffballs."),
    ("Other", ""),
]
INSIDE_TITLE = "Gasteroid fungi (Wikipedia)"
INSIDE_URL = "https://en.wikipedia.org/wiki/Gasteroid_fungi"
NEW = "NEW"
BASIC = [
    ("where", ["FCC00206", "FCC00208", "FCC00209", "FCC00015", "FCC00013"]),
    ("cap", ["FCC00019", "FCC00016", "FCC00023", "FCC00040", "FCC00031", "FCC00033", "FCC00028"]),
    ("under", [NEW, "FCC00082", "FCC00078", "FCC00074", "FCC00722", "FCC00721"]),
    ("stem", ["FCC00139", "FCC00142", "FCC00147", "FCC00146", "FCC00163", "FCC00155", "FCC00159", "FCC00151"]),
    ("veil", ["FCC00108", "FCC00110", "FCC00132", "FCC00127"]),
    ("latex", ["FCC00070", "FCC00067", "FCC00068"]),
    ("smell", ["FCC00282", "FCC00285"]),
    ("spores", ["FCC00083"]),
]


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--as", dest="username", required=True)
        parser.add_argument("--reset", action="store_true", help="Rebuild the set from the list in this file.")

    def save(self, form):
        if not form.is_valid():
            raise CommandError(f"{form.__class__.__name__}: {form.errors.as_text()}")
        return form.save()

    @transaction.atomic
    def handle(self, *args, username, reset=False, **options):
        user = get_user_model().objects.get(username=username)
        new = Character.objects.filter(name=NEW_NAME).first() or self.add_character(user)
        basic, _created = CharacterSet.objects.update_or_create(slug="basic", defaults={"name": "Basic", "position": 0})
        if basic.items.exists() and not reset:
            self.stdout.write(f"Basic set left as it is ({basic.items.count()} characters).")
            return
        basic.items.all().delete()
        position = 0
        for group, codes in BASIC:
            for code in codes:
                character = new if code == NEW else Character.objects.get(code=code)
                position += 1
                CharacterSetItem.objects.create(set=basic, character=character, group=group, position=position)
        self.stdout.write(f"Basic set: {position} characters. {NEW_NAME}: {new.code}.")

    def add_character(self, user):
        source = Source.objects.filter(title=SOURCE_TITLE).first() or self.save(
            SourceForm({"title": SOURCE_TITLE, "ref": SOURCE_URL, "reason": REASON, "confirm_similar": True}, user=user))
        character = self.save(CharacterForm({
            "name": NEW_NAME, "name_scientific": "Hymenophore Type",
            "description": "The form of the surface that carries the spores, usually seen under the cap: gills, pores, "
                           "teeth, folds or ridges, or smooth. In some fungi the spores develop inside instead.",
            "part": Part.objects.get(name="Whole Fungus").pk,
            "observation_method": ObservationMethod.objects.get(name="Macro").pk,
            "display_option": DisplayOption.objects.get(name="radio").pk,
            "source": source.pk, "reason": REASON, "confirm_similar": True}, user=user))
        inside = Source.objects.filter(title=INSIDE_TITLE).first() or self.save(
            SourceForm({"title": INSIDE_TITLE, "ref": INSIDE_URL, "reason": REASON, "confirm_similar": True}, user=user))
        for name, description in OPTIONS:
            cited = inside if name == "Spores develop inside" else source
            self.save(ValueOptionForm({"name": name, "description": description, "source": cited.pk,
                                       "reason": REASON, "confirm_similar": True},
                                      instance=ValueOption(character=character), user=user))
        return character
