"""Data changes from the visitor's-eye review, decided by Will on 2026-12-01. Safe to run again.

A. Hide the 11 record-keeping characters (part "Admin": Id, Synonyms, iNaturalist Number, ...) and the value type
   "Hidden (admin only)" (key "Do Not Display"): they describe a collection, not a fungus (scope, 2026-11-24). Hidden,
   not deleted: reversible; codes stay retired and are never reused. Geographic Distribution (FCC00216), a real
   character that used that value type, gets the value type Text first.
C. Source records corrected: titles as published, authors separated, "None" authors on Wikipedia entries. Facts that
   needed checking were checked (docs/DECISIONS.md, 2026-12-01)."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from characters.forms import ensure_history_baseline
from characters.models import Character, DisplayOption, ItemMeta, Source

HIDE_REASON = "Record-keeping field, not a feature of a fungus: hidden (Will, 2026-12-01)."
SOURCE_REASON = "Source record corrected (Will, 2026-12-01)."
ADMIN_ONLY_KEY = "Do Not Display"
TEXT_KEY = "text_box_string"

# id: (expected current title, {field: new value})
SOURCES = {
    1: ("Introductory Mycology", {"author": "C. J. Alexopoulos, C. W. Mims and M. Blackwell"}),
    2: ("Ainsworth & Bisbys Dictionary of the Fungi 10th Edition",
        {"title": "Ainsworth & Bisby's Dictionary of the Fungi, 10th Edition",
         "author": "P. M. Kirk, P. F. Cannon, D. W. Minter and J. A. Stalpers"}),
    3: ("Illustrated Dictionary of Mycology Second Edition", {"title": "Illustrated Dictionary of Mycology, Second Edition"}),
    4: ("Mushrooms Demystified Second Edition", {"title": "Mushrooms Demystified, Second Edition"}),
    10: ("How to Know the Non-Gilled Fleshy Fungi", {"author": "Helen V. Smith and Alexander H. Smith"}),
    11: ("How to Know the gilled mushrooms", {"title": "How to Know the Gilled Mushrooms",
                                          "author": "Alexander H. Smith, Helen V. Smith and Nancy S. Weber"}),
    13: ("How to Identify Mushrooms to Genus I:  Macroscopic Features",
         {"title": "How to Identify Mushrooms to Genus I: Macroscopic Features"}),
    14: ("How to Identify Mushrooms to Genus III:  Microscopic Features",
         {"title": "How to Identify Mushrooms to Genus III: Microscopic Features",
          "author": "David Largent, David Johnson and Roy Watling (consultant)"}),
    15: ("Identification of the Larger Fungi Kindle Edition", {"title": "Identification of the Larger Fungi"}),
    16: ("North American Mushrooms A Field Guide to Edible and Inedible Fungi",
         {"title": "North American Mushrooms: A Field Guide to Edible and Inedible Fungi",
          "author": "Orson K. Miller Jr. and Hope H. Miller"}),
    18: ("Mushrooms of the Gulf Coast States A Field Guide to Texas, Louisiana, Mississippi, Alabama, and Florida",
         {"title": "Mushrooms of the Gulf Coast States: A Field Guide to Texas, Louisiana, Mississippi, Alabama, and Florida",
          "author": "Alan E. Bessette, Arleen R. Bessette and David P. Lewis"}),
    19: ("Mushrooms How to Identify and Gather Wild Mushrooms and Other Fungi",
         {"title": "Mushrooms: How to Identify and Gather Wild Mushrooms and Other Fungi", "author": "Thomas Læssøe"}),
    21: ("North American Boletes A Color Guide to the Fleshy Pored Mushrooms",
         {"title": "North American Boletes: A Color Guide to the Fleshy Pored Mushrooms"}),
    23: ("Will Johnston", {"title": "Unpublished observations"}),
    24: ("Comparison of Different Drying Methods for Recovery of Mushroom DNA",
         {"author": "Shouxian Wang, Yu Liu and Jianping Xu"}),
    26: ("The Beginners Guide to Mushrooms", {"title": "The Beginner's Guide to Mushrooms"}),
    27: ("The Lives of Fungi A Natural History of Our Planets Decomposers",
         {"title": "The Lives of Fungi: A Natural History of Our Planet's Decomposers"}),
    28: ("An Introductory To The Taxonomy And Nomenclature Of Fungi",
         {"title": "An Introduction to the Taxonomy and Nomenclature of Fungi", "author": "G. R. Bisby"}),
    31: ("Healing Mushrooms A Practical Guide to Medicinal Mushrooms",
         {"title": "Healing Mushrooms: A Practical Guide to Medicinal Mushrooms"}),
    33: ("Methuen Handbook of Colour", {"author": "A. Kornerup and J. H. Wanscher"}),
    35: ("The Mushroom Hunters Field Guide", {"title": "The Mushroom Hunter's Field Guide"}),
    36: ("Biodiversity of FUNGI Inventory and Monitoring Methods",
         {"title": "Biodiversity of Fungi: Inventory and Monitoring Methods",
          "author": "Gregory M. Mueller, Gerald F. Bills and Mercedes S. Foster (editors)"}),
    37: ("AGARICUS of NORTH AMERICA", {"title": "Agaricus of North America"}),
    38: ("how to know the lichens", {"title": "How to Know the Lichens"}),
    42: ("Mushrooms Of Mississippi and Other Fungi and Protists", {"title": "Mushrooms of Mississippi and Other Fungi and Protists"}),
    43: ("Molecular Markers in Mycology", {"title": "Molecular Markers in Mycology: Diagnostics and Marker Developments",
                                       "author": "Bhim Pratap Singh and Vijai Kumar Gupta (editors)"}),
    44: ("Observation List: Characters With Taxonomic Value For Stipitate-Lamellate Mushrooms ",
         {"title": "Observation List: Characters With Taxonomic Value For Stipitate-Lamellate Mushrooms"}),
    46: ("The Fifth Kingdom An Introduction to Mycology Fourth Edition",
         {"title": "The Fifth Kingdom: An Introduction to Mycology, Fourth Edition"}),
    47: ("Puffballs, Earthstars, Stinkhorns, and Other Gasteroid Fungi of Eastern North America",
         {"author": "Alan E. Bessette, Arleen R. Bessette, William C. Roody and Dianna G. Smith"}),
    49: ("Shanleya's Quest A Botany Adventure for Kids Ages 9 to 99 ",
         {"title": "Shanleya's Quest: A Botany Adventure for Kids Ages 9 to 99"}),
    50: ("Shanleys's Quest Patterns in Plants Card Game", {"title": "Shanleya's Quest: Patterns in Plants Card Game"}),
    51: ("Methods in Microbiology Volume 4",
         {"author": "C. Booth (editor), Commonwealth Mycological Institute, Kew, Surrey, England"}),
    57: ("Hymenophore (Wikipedia)", {"author": "Wikipedia contributors"}),
    58: ("Annulus (mycology) (Wikipedia)", {"author": "Wikipedia contributors"}),
}


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--as", dest="username", default=settings.SITE_OWNER_USERNAME)

    @transaction.atomic
    def handle(self, *args, username, **options):
        user = get_user_model().objects.filter(username=username, is_superuser=True).first()
        if user is None:
            raise CommandError(f"No site admin named {username!r}.")
        # A. First give Geographic Distribution an ordinary value type, then hide.
        admin_only = DisplayOption.objects.filter(name=ADMIN_ONLY_KEY).first()
        text = DisplayOption.objects.get(name=TEXT_KEY)
        moved = 0
        if admin_only:
            for c in Character.objects.filter(display_option=admin_only).exclude(part__name="Admin"):
                ensure_history_baseline(c)
                c.display_option, c._change_reason, c._history_user = text, (
                    "Value type set to Text: the earlier one was for admin-only fields (Will, 2026-12-01)."), user
                c.save()
                moved += 1
        hidden = 0
        targets = [("MrCharacter", pk) for pk in Character.objects.filter(part__name="Admin").values_list("pk", flat=True)]
        if admin_only:
            targets.append(("DisplayOption", admin_only.pk))
        for item_type, item_id in targets:
            meta, _ = ItemMeta.objects.get_or_create(item_type=item_type, item_id=item_id)
            if not meta.is_hidden:
                meta.is_hidden = True
                meta.save()
                hidden += 1
        # C. Sources.
        fixed = 0
        for pk, (expected, changes) in SOURCES.items():
            source = Source.objects.filter(pk=pk).first()
            if source is None:
                continue
            if all(getattr(source, k) == v for k, v in changes.items()):
                continue                       # already done
            if source.title != expected:
                raise CommandError(f"Source {pk} is {source.title!r}, expected {expected!r}. Nothing was changed.")
            ensure_history_baseline(source)
            for k, v in changes.items():
                setattr(source, k, v)
            source._change_reason, source._history_user = SOURCE_REASON, user
            source.save()
            fixed += 1
        self.stdout.write(f"Value type changed: {moved}. Hidden: {hidden}. Sources corrected: {fixed}.")
