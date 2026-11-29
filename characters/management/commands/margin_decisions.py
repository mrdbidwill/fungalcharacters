"""Will's decisions of 2026-11-29: remove the "Arched" option under Cap Margin Shape (no source for a definition;
it can be added again if needed), and keep Superior and Apical as separate annulus positions, each described only
from named sources, which differ. Safe to run again."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from characters.forms import SourceForm, ensure_history_baseline, set_label
from characters.models import VALUE_TYPE, ItemMeta, Source, ValueOption
from characters.views import _delete_with_labels

WIKI_TITLE = "Annulus (mycology) (Wikipedia)"
WIKI = "https://en.wikipedia.org/wiki/Annulus_(mycology)"
GLOSSARY = "https://gume.dbio.uevora.pt/Glossary.html"
ARCHED = "Removed (Will, 2026-11-29): no source for its definition. It can be added again if needed."
REASON = "Described only from named sources, which differ (Will, 2026-11-29)."
DESCRIPTIONS = {
    "FCV00240": ("Superior", "Near the top of the stem (Wikipedia, “Annulus (mycology)”). Another glossary, drawing on "
                             "Courtecuisse & Duhem (1994), instead uses “superior” of a ring to mean a descending ring."),
    "FCV00241": ("Apical", "Above the middle of the stem (Wikipedia, “Annulus (mycology)”). In general use, “apical” means "
                           "at or close to the top (glossary drawing on Courtecuisse & Duhem 1994 and Moser 1978)."),
}
COMMENTS = f"Sources: {WIKI} ; {GLOSSARY}"


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--as", dest="username", required=True)

    @transaction.atomic
    def handle(self, *args, username, **options):
        user = get_user_model().objects.get(username=username)
        arched = ValueOption.objects.filter(code="FCV00146").first()
        if arched:
            if arched.name != "Arched":
                raise CommandError("FCV00146 is not “Arched”. Nothing was changed.")
            _delete_with_labels(arched, VALUE_TYPE, ARCHED)
            ItemMeta.objects.filter(item_type=VALUE_TYPE, item_id=arched.pk).delete()
        source = Source.objects.filter(title=WIKI_TITLE).first()
        if source is None:
            form = SourceForm({"title": WIKI_TITLE, "ref": WIKI, "reason": REASON, "confirm_similar": True}, user=user)
            if not form.is_valid():
                raise CommandError(form.errors.as_text())
            source = form.save()
        changed = 0
        for code, (name, text) in DESCRIPTIONS.items():
            option = ValueOption.objects.get(code=code)
            if option.name != name:
                raise CommandError(f"{code} is {option.name!r}, expected {name!r}. Nothing was changed.")
            if (option.description, option.source_id) == (text, source.pk):
                continue
            ensure_history_baseline(option)
            option.description, option.source, option.comments, option._change_reason = text, source, COMMENTS, REASON
            option.save()
            set_label(VALUE_TYPE, option.pk, "definition", text, REASON)
            changed += 1
        self.stdout.write(f"Arched removed: {bool(arched)}. Positions updated: {changed}.")
