"""Every character on one page, already open, plus the same live data as CSV and JSON (suggested by nolo_mode,
approved by Will 2026-12-01; docs/DECISIONS.md). An add-on: the existing pages are unchanged.

One snapshot feeds all three. It is built from the live tables exactly as a release is (characters/release.py), so
hidden items are left out the same way, and kept in the cache under a fingerprint of the data. Any save, from any
place (site forms, suggestions, translations, hiding, the admin, maintenance commands), changes the fingerprint, so
the next request builds a fresh snapshot. "Last updated" is when that snapshot was built.

The live files are not a release: they change with every edit. To cite, use a release."""
import csv
import hashlib
import io
import json

from django.core.cache import cache
from django.db import connection
from django.utils import timezone

from . import release

NOTICE = ("Live data from https://fungalcharacters.org/: changes with every edit; not a release. To cite, use a "
          "release (https://fungalcharacters.org/downloads/). No advice about consumption.")
CACHE_SECONDS = 7 * 24 * 3600
FORMAT = 6   # raise when the snapshot's shape changes, so a deploy never serves an old one
CSV_FIELDS = ["character_code", "character", "scientific_name", "definition", "part", "observation_method",
              "value_type", "unit", "applies_to_fungus_types", "source", "comments", "created_by", "created",
              "updated", "observed_by", "observed_by_reason", "definition_source", "value_option_code", "value_option",
              "value_option_definition", "value_option_definition_source", "value_option_comments",
              "value_option_created_by", "value_option_created", "value_option_updated"]


HISTORY_TABLES = ["characters_history_mr_characters", "characters_history_lookup_items", "characters_history_labels",
                  "characters_history_display_options", "characters_history_source_data",
                  "characters_history_character_fungus_types", "characters_history_core_character_sequences"]


def fingerprint():
    """Changes whenever anything shown changes, and never returns to an earlier value: the newest edit-history entry
    of each kind of item (every save and delete adds one), counts and latest edit times of the release tables, when
    hiding last changed, the photo flag, and the names of the accounts credited."""
    parts = []
    with connection.cursor() as cur:
        for table in HISTORY_TABLES:
            cur.execute(f"SELECT coalesce(max(history_id), 0) FROM {table}")
            parts.append(repr(cur.fetchone()))
        for table in release.TABLES:
            cur.execute(f"SELECT count(*), max(updated_at) FROM {table}")
            parts.append(repr(cur.fetchone()))
        cur.execute("SELECT count(*), coalesce(max(id), 0), max(changed_at), "
                    "coalesce(string_agg(item_type || ':' || item_id, ',' ORDER BY item_type, item_id) "
                    "FILTER (WHERE is_hidden), '') FROM characters_itemmeta")
        parts.append(repr(cur.fetchone()))
        cur.execute("SELECT count(*), coalesce(max(id), 0) FROM characters_definitionsource")
        parts.append(repr(cur.fetchone()))
        cur.execute("SELECT count(*), max(updated_at) FROM characters_photoaccess")
        parts.append(repr(cur.fetchone()))
        cur.execute("SELECT coalesce(md5(string_agg(id || '=' || username, ',' ORDER BY id)), '') FROM auth_user "
                    "WHERE id IN (SELECT created_by_id FROM characters_itemmeta WHERE created_by_id IS NOT NULL)")
        parts.append(repr(cur.fetchone()))
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:32]


def _day(value):
    return value.date().isoformat() if value else None


def photo_access():
    """{code: {"access", "label", "reason"}} from the website table (the photo flag); {} if not loaded."""
    from .models import PhotoAccess
    from .photo_access import LABELS_EN
    return {code: {"access": access, "label": LABELS_EN[access], "reason": reason}   # label: English, for the files
            for code, access, reason in PhotoAccess.objects.values_list("character__code", "access", "reason")}


def build(published=False):
    """A fresh snapshot: {"built", "doc", "csv", "value_type_ids", "access"}. The photo flag goes into the JSON and
    CSV only once it is published (settings.RELEASE_PHOTO_FLAG_AND_SCHEMA)."""
    from .models import ItemMeta
    data = release.read_tables()
    release.drop_hidden(data)
    access = photo_access()
    from .definitions import release_versions
    views = release.build_views(data, access if published else None, release.definition_sources(data),
                                release_versions())
    built = timezone.now()
    doc = release.json_doc(data, views, "live", None)
    doc.update({"generated": built.isoformat(timespec="seconds"), "notice": NOTICE})
    by = {}
    for item_type, item_id, username in ItemMeta.objects.filter(created_by__isnull=False).values_list(
            "item_type", "item_id", "created_by__username"):
        by[(item_type, item_id)] = username
    rows = {(row["code"]): row for row in data["mr_characters"] + data["lookup_items"]}

    def credit(kind, code):
        row = rows[code]
        # None for items from a release (credited to the release); "release" could also be someone's username.
        return {"created_by": by.get((kind, row["id"])), "created": _day(row["created_at"]),
                "updated": _day(row["updated_at"])}

    out = io.StringIO()
    fields = CSV_FIELDS if published else [f for f in CSV_FIELDS if not f.startswith("observed_by")]
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    for c in doc["characters"]:
        c.update(credit("MrCharacter", c["code"]))
        for o in c["value_options"]:
            o.update(credit("LookupItem", o["code"]))
        base = {"character_code": c["code"], "character": c["name"], "scientific_name": c["scientific_name"],
                "definition": c["definition"], "part": c["part"], "observation_method": c["observation_method"],
                "value_type": c["value_type_label"] or c["value_type"], "unit": c["unit"],
                "applies_to_fungus_types": ", ".join(c["applies_to_fungus_types"]) or "All",
                "source": c["source"], "comments": c["comments"], "created_by": c["created_by"],
                "definition_source": (c.get("definition_source") or {}).get("title"),
                "created": c["created"], "updated": c["updated"]}
        if published:
            base.update({"observed_by": c.get("observed_by"), "observed_by_reason": c.get("observed_by_reason")})
        for o in c["value_options"] or [None]:
            row = {**base, **({
                "value_option_code": o["code"], "value_option": o["name"], "value_option_definition": o["definition"],
                "value_option_definition_source": (o.get("definition_source") or {}).get("title"),
                "value_option_comments": rows[o["code"]]["comments"], "value_option_created_by": o["created_by"],
                "value_option_created": o["created"], "value_option_updated": o["updated"]} if o else {})}
            writer.writerow({k: release.safe_cell(v) for k, v in row.items()})
    value_type_ids = {c["code"]: c["display_option_id"] for c in data["mr_characters"]}
    return {"built": built, "doc": doc, "csv": "\ufeff" + out.getvalue(),   # BOM: Excel and Numbers read UTF-8
            "value_type_ids": value_type_ids, "access": access}


def snapshot():
    from django.conf import settings
    published = settings.RELEASE_PHOTO_FLAG_AND_SCHEMA
    before = fingerprint()
    key = f"onepage:{FORMAT}:{int(published)}:{before}"
    snap = cache.get(key)
    if snap is None:
        snap = build(published)
        if fingerprint() == before:   # nothing changed while it was built; otherwise serve it but do not keep it
            cache.set(key, snap, CACHE_SECONDS)
    return snap


def matches(c, q):
    q = q.lower()
    texts = [c["name"], c["definition"], c["scientific_name"]] + [l["text"] for l in c["labels"]]
    return c["code"].lower() == q or any(q in (t or "").lower() for t in texts)


def json_text(snap):
    return json.dumps(snap["doc"], ensure_ascii=False, indent=1)
