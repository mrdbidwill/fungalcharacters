"""Data model.

Character data lives in the tables of the fungal_characters release
(data/releases/<version>/), loaded exactly as released. Django does not create
or alter those tables (managed = False); their structure comes only from the
release file.

Everything the website adds lives in its own tables, never in the release tables:
- ItemMeta: who created an item on the site, and whether the admin hid it.
- CodeCounter: the last FCC/FCV number issued, so codes are never reused.
- Historical* tables (django-simple-history): the public edit history.

Permanent public identifiers are the codes: FCC##### (characters) and
FCV##### (values). They are never changed or reused.
"""
import shutil
from datetime import timezone as dt_timezone
from pathlib import Path

from django.conf import settings
from django.contrib.auth.signals import user_logged_in
from django.db import models, transaction
from django.db.models.signals import post_delete, pre_save
from django.dispatch import receiver
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from simple_history.models import HistoricalRecords
from simple_history.signals import pre_create_historical_record

from . import photo_access

# labels.labelable_type values used by the release.
CHARACTER_TYPE = "MrCharacter"
VALUE_TYPE = "LookupItem"
PART_TYPE = "Part"
OBSERVATION_METHOD_TYPE = "ObservationMethod"
# ItemMeta.item_type values for items that have no labels.
SOURCE_TYPE = "SourceData"
DISPLAY_OPTION_TYPE = "DisplayOption"


class UTCDateTimeField(models.DateTimeField):
    """The release stores times as `timestamp(6) without time zone`, in UTC."""

    def db_type(self, connection):
        return "timestamp(6) without time zone"

    def from_db_value(self, value, expression, connection):
        if value is not None and timezone.is_naive(value):
            value = timezone.make_aware(value, dt_timezone.utc)
        return value

    def get_db_prep_value(self, value, connection, prepared=False):
        if value is not None and timezone.is_aware(value):
            value = timezone.make_naive(value, dt_timezone.utc)
        return value


class ReleaseTable(models.Model):
    created_at = UTCDateTimeField()
    updated_at = UTCDateTimeField()

    class Meta:
        abstract = True
        managed = False

    def save(self, *args, **kwargs):
        now = timezone.now()
        if self.created_at is None:
            self.created_at = now
        self.updated_at = now
        super().save(*args, **kwargs)


class NamedReleaseTable(ReleaseTable):
    name = models.CharField(_("name"), max_length=255, null=True, blank=True)
    description = models.TextField(_("description"), null=True, blank=True)
    comments = models.TextField(_("comments"), null=True, blank=True)

    class Meta(ReleaseTable.Meta):
        abstract = True
        ordering = ["name"]

    def __str__(self):
        return self.name or ""


class Part(NamedReleaseTable):
    class Meta(NamedReleaseTable.Meta):
        db_table = "parts"


class ObservationMethod(NamedReleaseTable):
    class Meta(NamedReleaseTable.Meta):
        db_table = "observation_methods"


def humanize_key(key):
    return (key or "").replace("_", " ").replace("-", " ").strip().capitalize()


class DisplayOption(NamedReleaseTable):
    """Value type: the kind of value a character takes (radio list, number in mm, ...).

    `name` is the permanent KEY (e.g. text_box_number_mm): code and data users match on it, so it never changes
    once made. People see the display name, kept in the labels table (labelable_type "DisplayOption",
    label_type "name", by language) like other names; without one, the key is shown tidied up.
    (docs/DECISIONS.md, "Value type keys and display names", 2026-11-27.)
    """

    history = HistoricalRecords(table_name="characters_history_display_options")

    def display_name(self, language=None):
        cache = getattr(self, "_display_names", None)
        if cache is None:
            cache = dict(Label.objects.filter(labelable_type=DISPLAY_OPTION_TYPE, labelable_id=self.pk, label_type="name")
                         .values_list("language", "text")) if self.pk else {}
            self._display_names = cache
        from django.utils.translation import get_language
        lang = (language or get_language() or "en").lower()
        return cache.get(lang) or cache.get("en") or humanize_key(self.name)

    @property
    def label_text(self):
        return self.display_name("en")

    def __str__(self):
        return self.display_name()

    @classmethod
    def attach_names(cls, objects):
        """Load display names for many value types in one query (lists)."""
        objects = [o for o in objects if o is not None]
        found = {}
        for item_id, lang, text in Label.objects.filter(labelable_type=DISPLAY_OPTION_TYPE, label_type="name",
                                                        labelable_id__in={o.pk for o in objects}).values_list(
                "labelable_id", "language", "text"):
            found.setdefault(item_id, {})[lang] = text
        for o in objects:
            o._display_names = found.get(o.pk, {})

    class Meta(NamedReleaseTable.Meta):
        db_table = "display_options"
        verbose_name = _("value type")


class SourceType(NamedReleaseTable):
    class Meta(NamedReleaseTable.Meta):
        db_table = "source_data_types"


class FungusType(NamedReleaseTable):
    class Meta(NamedReleaseTable.Meta):
        db_table = "fungus_types"


class Source(ReleaseTable):
    """A published source. A shared list anyone can cite or add to."""

    title = models.CharField(_("title"), max_length=255, null=True, blank=True)
    author = models.CharField(_("author"), max_length=255, null=True, blank=True)
    ref = models.CharField(_("reference / URL"), max_length=255, null=True, blank=True)
    item_code = models.CharField(_("item code"), max_length=255, null=True, blank=True)
    source_type = models.ForeignKey(
        SourceType, on_delete=models.PROTECT, null=True, blank=True,
        db_column="source_data_type_id", related_name="sources", verbose_name=_("type"),
    )
    comments = models.TextField(_("comments"), null=True, blank=True)
    user_id = models.BigIntegerField(null=True, blank=True, editable=False)
    history = HistoricalRecords(table_name="characters_history_source_data")

    class Meta(ReleaseTable.Meta):
        db_table = "source_data"
        ordering = ["title"]
        verbose_name = _("source")

    def __str__(self):
        return self.title or ""


class Character(ReleaseTable):
    code = models.CharField(_("code"), max_length=16, unique=True, editable=False)
    name = models.CharField(_("name"), max_length=255, null=True, blank=True)
    description = models.TextField(_("definition"), null=True, blank=True)
    comments = models.TextField(_("comments"), null=True, blank=True)
    part = models.ForeignKey(Part, on_delete=models.PROTECT, null=True, blank=True, related_name="characters",
                             verbose_name=_("part"))
    observation_method = models.ForeignKey(
        ObservationMethod, on_delete=models.PROTECT, null=True, blank=True, related_name="characters",
        verbose_name=_("observation method"),
    )
    display_option = models.ForeignKey(
        DisplayOption, on_delete=models.PROTECT, null=True, blank=True, related_name="characters",
        verbose_name=_("value type"),
    )
    source = models.ForeignKey(
        Source, on_delete=models.PROTECT, null=True, blank=True, db_column="source_data_id", related_name="characters",
        verbose_name=_("source"),
    )
    fungus_type = models.ForeignKey(
        FungusType, on_delete=models.PROTECT, null=True, blank=True, related_name="primary_characters"
    )
    properties = models.JSONField(null=True, blank=True)
    needs_review = models.BooleanField(default=False)
    applies_to = models.ManyToManyField(FungusType, through="CharacterFungusType", related_name="characters")
    history = HistoricalRecords(table_name="characters_history_mr_characters", excluded_fields=["updated_at"])

    class Meta(ReleaseTable.Meta):
        db_table = "mr_characters"
        ordering = ["name", "id"]
        verbose_name = _("character")

    def __str__(self):
        return self.name or self.code

    def get_absolute_url(self):
        return reverse("characters:by_code", args=[self.code])

    @property
    def props(self):
        return self.properties or {}


class ValueOption(ReleaseTable):
    """Value option: one allowed choice for a character (release table lookup_items, code FCV#####).

    Shown as a radio button or select-menu entry. The release calls these "values".
    """

    code = models.CharField(max_length=16, unique=True, editable=False)
    character = models.ForeignKey(
        Character, on_delete=models.PROTECT, db_column="mr_character_id", related_name="value_options"
    )
    name = models.CharField(max_length=255, null=True, blank=True)
    description = models.TextField(null=True, blank=True)
    comments = models.TextField(null=True, blank=True)
    source = models.ForeignKey(
        Source, on_delete=models.PROTECT, null=True, blank=True, db_column="source_data_id", related_name="value_options"
    )
    history = HistoricalRecords(table_name="characters_history_lookup_items", excluded_fields=["updated_at"])

    class Meta(ReleaseTable.Meta):
        db_table = "lookup_items"
        ordering = ["character", "id"]
        verbose_name = _("value option")

    def __str__(self):
        return self.name or self.code

    def get_absolute_url(self):
        return reverse("characters:by_code", args=[self.code])


class CoreSequence(ReleaseTable):
    fungus_type = models.ForeignKey(FungusType, on_delete=models.PROTECT, related_name="core_sequence")
    character = models.ForeignKey(
        Character, on_delete=models.PROTECT, db_column="mr_character_id", related_name="core_sequences"
    )
    sequence = models.IntegerField(null=True, blank=True)
    history = HistoricalRecords(table_name="characters_history_core_character_sequences", excluded_fields=["updated_at"])

    class Meta(ReleaseTable.Meta):
        db_table = "core_character_sequences"
        ordering = ["fungus_type", "sequence"]


class Label(ReleaseTable):
    """Names, scientific names and definitions by language."""

    labelable_type = models.CharField(max_length=50)
    labelable_id = models.BigIntegerField()
    language = models.CharField(max_length=10)
    label_type = models.CharField(max_length=30)
    text = models.TextField()
    history = HistoricalRecords(table_name="characters_history_labels", excluded_fields=["updated_at"])

    class Meta(ReleaseTable.Meta):
        db_table = "labels"

    def __str__(self):
        return self.text


class CharacterFungusType(ReleaseTable):
    """'Applies to' tag. A character with no tags applies to all fungi."""

    character = models.ForeignKey(
        Character, on_delete=models.CASCADE, db_column="mr_character_id", related_name="fungus_type_tags"
    )
    fungus_type = models.ForeignKey(FungusType, on_delete=models.PROTECT, related_name="character_tags")
    history = HistoricalRecords(table_name="characters_history_character_fungus_types", excluded_fields=["updated_at"])

    class Meta(ReleaseTable.Meta):
        db_table = "character_fungus_types"


class Release(ReleaseTable):
    version = models.CharField(max_length=20, unique=True)
    released_at = models.DateField()
    notes = models.TextField(null=True, blank=True)

    class Meta(ReleaseTable.Meta):
        db_table = "releases"
        ordering = ["-released_at", "-id"]

    def __str__(self):
        return self.version


# ---------- website tables (never part of a release) ----------

class ItemMeta(models.Model):
    """Who created an item on the website, and whether the admin hid it.

    Items from a release have no row here unless hidden: they are credited to the
    release, and only the admin edits them.
    """

    item_type = models.CharField(max_length=50)
    item_id = models.BigIntegerField()
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    is_hidden = models.BooleanField(default=False, help_text="Hidden by the admin as inappropriate.")
    # Moves forward on every save, so All on one page notices hiding and unhiding (characters/onepage.py).
    changed_at = models.DateTimeField(auto_now=True, null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["item_type", "item_id"], name="unique_item_meta")]

    def __str__(self):
        return f"{self.item_type} {self.item_id}"


class CodeCounter(models.Model):
    """Last number issued per code prefix (FCC, FCV). Only ever increases."""

    prefix = models.CharField(max_length=3, primary_key=True)
    last_number = models.PositiveIntegerField()

    @classmethod
    def next_code(cls, prefix, model):
        with transaction.atomic():
            counter = cls.objects.select_for_update().get(prefix=prefix)
            highest = max(
                (int(c[len(prefix):]) for c in model.objects.values_list("code", flat=True) if c.startswith(prefix)),
                default=0,
            )
            counter.last_number = max(counter.last_number, highest) + 1
            counter.save()
        return f"{prefix}{counter.last_number:05d}"


class Consent(models.Model):
    """A user's agreement to the contribution terms (docs/DECISIONS.md, "Contributions and privacy")."""

    CONTRIBUTIONS_CC0 = "contributions-cc0"
    CURRENT_VERSION = "2026-11-25"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="consents")
    kind = models.CharField(max_length=40)
    version = models.CharField(max_length=20)
    accepted_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "kind", "version"], name="unique_consent")]

    @classmethod
    def has_current(cls, user):
        return user.is_authenticated and cls.objects.filter(
            user=user, kind=cls.CONTRIBUTIONS_CC0, version=cls.CURRENT_VERSION).exists()

    @classmethod
    def record(cls, user):
        cls.objects.get_or_create(user=user, kind=cls.CONTRIBUTIONS_CC0, version=cls.CURRENT_VERSION)


class ReviewRequest(models.Model):
    """A "Needs review" report from anyone, listed for the admin (docs/DECISIONS.md, Admin). No email is sent."""

    item_type = models.CharField(max_length=50)          # CHARACTER_TYPE, DISPLAY_OPTION_TYPE or SOURCE_TYPE
    item_id = models.BigIntegerField()
    item_label = models.CharField(max_length=300)        # name and code at the time of the report
    page = models.CharField(max_length=300)              # the page it was sent from
    note = models.TextField(blank=True, max_length=1000)
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="+")
    created_at = models.DateTimeField(default=timezone.now)
    resolved = models.BooleanField(default=False)
    resolved_note = models.TextField(blank=True)

    class Meta:
        ordering = ["resolved", "-created_at"]

    def __str__(self):
        return f"{self.item_label} ({self.created_at:%Y-%m-%d})"


class CharacterSet(models.Model):
    """A named, ordered list of characters for one purpose ("Basic", later "Boletes", …). Website table: it points to
    characters and changes nothing in them, so a character stays in its own Part (docs/DECISIONS.md, 2026-11-29)."""

    slug = models.SlugField(max_length=40, unique=True)
    name = models.CharField(_("name"), max_length=100)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "name"]

    def __str__(self):
        return self.name


class CharacterSetItem(models.Model):
    GROUPS = [("where", _("Where and how it grows")), ("cap", _("Cap")), ("under", _("Under the cap")),
              ("stem", _("Stem")), ("veil", _("Veils and ring")), ("latex", _("Latex (milk)")),
              ("smell", _("Smell and taste")), ("spores", _("Spores")), ("other", _("Other"))]

    set = models.ForeignKey(CharacterSet, on_delete=models.CASCADE, related_name="items")
    character = models.ForeignKey(Character, on_delete=models.CASCADE, related_name="+", db_constraint=False)
    group = models.CharField(max_length=20, choices=GROUPS, default="other")
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["set", "position", "id"]
        constraints = [models.UniqueConstraint(fields=["set", "character"], name="unique_set_character")]


class PhotoExample(models.Model):
    """A worked photo description of one iNaturalist observation. The draft is what the AI proposed, never edited;
    `review` holds the owner's check. Private until the owner publishes it (docs/DECISIONS.md, 2026-11-29)."""

    observation = models.BigIntegerField(unique=True)
    data = models.JSONField()                      # the file written by `manage.py draft_example`
    review = models.JSONField(default=dict)        # decisions (characters/review.py) and "hidden_photos": [numbers]
    published = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"Photo description of iNaturalist {self.observation}"


class PhotoJob(models.Model):
    """A visitor's own photos, described by AI (complimentary while the month's credit lasts). Private to its owner.
    Photos are kept on the server, outside the database, and removed after KEEP_DAYS or when the owner deletes."""

    UPLOADING, QUEUED, RUNNING, DONE, FAILED = "uploading", "queued", "running", "done", "failed"
    MAX_PHOTOS = 20
    PER_PERSON = 5   # Will, 2026-12-03 (was 2); per account, or per visitor without one
    KEEP_DAYS = 30

    # Empty for a visitor without an account (Will, 2026-12-03: open to anyone for now); their browser's session
    # holds the job, and visitor_key (the address, hashed with the site's secret; never the address) counts their five.
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="photo_jobs",
                             null=True, blank=True)
    visitor_key = models.CharField(max_length=64, blank=True, db_index=True)
    status = models.CharField(max_length=10, default=UPLOADING)
    n_photos = models.PositiveIntegerField(default=0)
    data = models.JSONField(default=dict)    # {"draft": ..., "meta": ...}
    review = models.JSONField(default=dict)  # the owner's decisions (characters/review.py)
    problem = models.CharField(max_length=20, blank=True)  # "credit", "not_fungus", "error"
    cost_usd = models.DecimalField(max_digits=7, decimal_places=3, default=0)
    created_at = models.DateTimeField(default=timezone.now)
    started_at = models.DateTimeField(null=True, blank=True)
    photos_removed = models.BooleanField(default=False)
    deleted = models.BooleanField(default=False)  # content removed by the owner; the row stays for the monthly count

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Photo description {self.pk} ({self.status})"


@receiver(user_logged_in)
def _claim_visitor_jobs(sender, request, user, **kwargs):
    """Descriptions made in this browser before signing in move to the account (the session keeps their numbers)."""
    ids = request.session.get("photo_jobs", []) if request is not None else []
    if ids:
        PhotoJob.objects.filter(pk__in=ids, user__isnull=True).update(user=user)


@receiver(post_delete, sender=PhotoJob)
def _remove_photo_files(sender, instance, **kwargs):
    """However a job row goes (including with its user), its photos go too."""
    shutil.rmtree(Path(settings.UPLOADS_DIR) / str(instance.pk), ignore_errors=True)


class Suggestion(models.Model):
    """A contributor's proposed change to a character or value option, which the admin accepts or declines
    (Will, 2026-11-29). Website table; nothing changes until it is accepted."""

    PENDING, ACCEPTED, DECLINED = "pending", "accepted", "declined"

    # Empty for a visitor without an account (Will, 2026-12-02: open to anyone, no sign-in).
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="suggestions",
                             null=True, blank=True)
    visitor_name = models.CharField(max_length=60, blank=True)   # optional name a visitor gives for the credit
    item_type = models.CharField(max_length=50)   # CHARACTER_TYPE or VALUE_TYPE
    item_id = models.BigIntegerField()
    code = models.CharField(max_length=16)
    before = models.JSONField()                   # the wording when it was suggested
    after = models.JSONField()                    # only the fields to change
    hide = models.BooleanField(default=False)     # "this should be removed": accepting hides it (reversible)
    why = models.TextField(max_length=1000)
    status = models.CharField(max_length=10, default=PENDING)
    answer = models.TextField(blank=True, max_length=1000)
    as_sent = models.JSONField(null=True, blank=True)   # the suggested wording, when an admin tidied it on accepting
    look_again_at = models.DateTimeField(null=True, blank=True)   # "Look again in 7 days": out of the queue until then
    created_at = models.DateTimeField(default=timezone.now)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"Suggestion {self.pk} for {self.code} ({self.status})"

    @property
    def by(self):
        """Who suggested it, as shown: the username, the name a visitor gave, or "a visitor"."""
        if self.user_id:
            return self.user.username
        return self.visitor_name or str(_("a visitor"))

    @classmethod
    def due(cls):
        """Waiting and not set aside: what the admins should look at now."""
        return cls.objects.filter(status=cls.PENDING).filter(
            models.Q(look_again_at__isnull=True) | models.Q(look_again_at__lte=timezone.now()))


@receiver(pre_create_historical_record)
def _fit_reason(sender, history_instance, **kwargs):
    """The history's reason column holds 100 characters; a longer reason is cut, never an error."""
    reason = history_instance.history_change_reason
    if reason and len(reason) > 100:
        history_instance.history_change_reason = reason[:99] + "…"


class PhotoAccess(models.Model):
    """What it takes to observe a character: visible in photos, or needs a microscope, a field chemical test,
    laboratory analysis, smell or taste, a measurement, or other (Will, 2026-11-30; split 2026-12-01). Website table,
    so the release tables are untouched. Drafted by rule (characters/photo_access.py), reviewed, and published
    (Will, 2026-12-01); admins edit it in the Django admin."""

    character = models.OneToOneField(Character, on_delete=models.CASCADE, related_name="+", db_constraint=False)
    access = models.CharField(_("what it takes to observe"), max_length=20, choices=photo_access.CHOICES)
    reason = models.CharField(_("reason"), max_length=200)
    doubtful = models.BooleanField(_("doubtful (needs a person's decision)"), default=False)
    checked = models.BooleanField(_("checked by a person"), default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "photo access"

    def __str__(self):
        return f"{self.character_id}: {self.access}"


UNPUBLISHED_WORK = "Unpublished work"   # the source type only recognized experts and admins may use


class RecognizedExpert(models.Model):
    """A contributor an admin has marked as a recognized expert (Will, 2026-12-01): they may add their own unpublished
    work (field notes, a manuscript in preparation, collection records) as a source. Website table."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recognized_expert")
    since = models.DateTimeField(auto_now_add=True)
    marked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name="+")

    class Meta:
        verbose_name = _("recognized expert")

    def __str__(self):
        return self.user.username


def is_expert(user):
    """Admins, and accounts an admin has marked as recognized experts."""
    return bool(user and user.is_authenticated and user.is_active
                and (user.is_superuser or RecognizedExpert.objects.filter(user=user).exists()))


class DefinitionSource(models.Model):
    """Where a definition's meaning comes from (Will, 2026-12-01): the source in the shared list, and optionally the
    exact page or entry (locator, e.g. a Wikipedia article). Separate from an item's own "source", which is where the
    term came from. Website table. Removed when someone later changes the definition (the edit history keeps it)."""

    item_type = models.CharField(max_length=50)    # MrCharacter or LookupItem
    item_id = models.BigIntegerField()
    source = models.ForeignKey(Source, on_delete=models.PROTECT, related_name="definitions", db_constraint=False)
    locator = models.CharField(_("page or entry"), max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["item_type", "item_id"], name="unique_definition_source")]

    def __str__(self):
        return f"{self.item_type} {self.item_id}: {self.source}"


class DefinitionVersion(models.Model):
    """One person's version of the definition of a character or value option (Will, 2026-12-06: any signed-in user
    may write a definition for any item; versions never overwrite each other and each is shown with its author).
    author None: the definition the item already had (from the release or its earlier edits; its history names who
    wrote it). One version per author per item; editing it keeps the history. The version most people agree with is
    the item's main definition (characters/definitions.py), copied into the release table's description. Website
    table."""

    item_type = models.CharField(max_length=50)    # MrCharacter or LookupItem
    item_id = models.BigIntegerField()
    text = models.TextField(_("definition"), max_length=2000)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                               related_name="definition_versions")
    source = models.ForeignKey(Source, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
                               db_constraint=False)
    locator = models.CharField(_("page or entry"), max_length=300, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    hidden = models.BooleanField(default=False)    # hidden by an admin (abuse); kept in the history
    history = HistoricalRecords(table_name="characters_history_definition_versions", excluded_fields=["updated_at"])

    class Meta:
        indexes = [models.Index(fields=["item_type", "item_id"])]
        constraints = [models.UniqueConstraint(fields=["item_type", "item_id", "author"],
                                               condition=models.Q(author__isnull=False), name="one_version_per_author"),
                       models.UniqueConstraint(fields=["item_type", "item_id"], condition=models.Q(author__isnull=True),
                                               name="one_earlier_version")]

    def __str__(self):
        return f"{self.item_type} {self.item_id} by {self.author or 'earlier'}"


class DefinitionAgreement(models.Model):
    """A signed-in user agrees with one version of an item's definition (one agreement per person per item; agreeing
    with another version moves it). Only the count is shown. Website table."""

    version = models.ForeignKey(DefinitionVersion, on_delete=models.CASCADE, related_name="agreements")
    item_type = models.CharField(max_length=50)
    item_id = models.BigIntegerField()
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["item_type", "item_id", "user"], name="one_agreement_per_item")]


@receiver(pre_save, sender=Character)
@receiver(pre_save, sender=ValueOption)
def _definition_changed(sender, instance, **kwargs):
    """A changed definition no longer follows its recorded source, unless the change sets a new one."""
    if instance.pk is None or getattr(instance, "_from_versions", False):
        return
    old = sender.objects.filter(pk=instance.pk).values_list("description", flat=True).first()
    if old == instance.description:
        return
    kind = CHARACTER_TYPE if sender is Character else VALUE_TYPE
    if not getattr(instance, "_definition_source_set", False):
        DefinitionSource.objects.filter(item_type=kind, item_id=instance.pk).delete()
    # Changed outside the community versions (an admin's maintenance script): the earlier definition follows it.
    earlier = DefinitionVersion.objects.filter(item_type=kind, item_id=instance.pk, author__isnull=True).first()
    if instance.description:
        if earlier is None:
            earlier = DefinitionVersion(item_type=kind, item_id=instance.pk, created_at=instance.created_at or timezone.now())
        earlier.text = instance.description
        earlier._change_reason = getattr(instance, "_change_reason", "") or "Definition changed"
        earlier._history_user = getattr(instance, "_history_user", None)
        earlier.save()
    elif earlier is not None:
        earlier._change_reason = getattr(instance, "_change_reason", "") or "Definition removed"
        earlier.delete()


# The original XDE / nolo_mode character list (Will, 2026-12-01): every character whose name came from it stays visible,
# with or without a definition. A character is from it if it carries XDE line numbers, or if its source is XDE's
# "Observation List" or nolo_mode's "Simple & Advanced Characters" list.
XDE_SOURCE_PREFIXES = ("Observation List: Characters With Taxonomic Value",
                       "Simple & Advanced Characters With Taxonomic Value")


def from_original_list(character):
    if (character.properties or {}).get("xde_lines"):
        return True
    title = character.source.title if character.source_id and character.source else ""
    return title.startswith(XDE_SOURCE_PREFIXES)


class SiteNotice(models.Model):
    """The appeal to visitors at the top of every page (Will, 2026-12-02). One row, edited in the Django admin.
    Empty heading or text means the site's own wording, which is translated; anything typed here is shown as typed.
    A visitor may hide it for 30 days (a cookie); it always shows on the home page. Changing it shows it again."""

    enabled = models.BooleanField(_("show it"), default=True)
    heading = models.CharField(_("heading"), max_length=120, blank=True,
                               help_text=_("Leave empty for the site's own, translated wording."))
    text = models.TextField(_("text"), max_length=1500, blank=True,
                            help_text=_("Leave empty for the site's own, translated wording. Plain text."))
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("notice to visitors")
        verbose_name_plural = _("notice to visitors")

    def __str__(self):
        return str(_("Notice to visitors"))

    @classmethod
    def current(cls):
        return cls.objects.order_by("pk").first()
