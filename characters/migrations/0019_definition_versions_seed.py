"""Each definition an item already has becomes its first version, without an author ("earlier definition"), with its
recorded source (Will, 2026-12-06; characters/definitions.py)."""
from django.db import migrations


def seed(apps, schema_editor):
    DefinitionVersion = apps.get_model("characters", "DefinitionVersion")
    DefinitionSource = apps.get_model("characters", "DefinitionSource")
    sources = {(d.item_type, d.item_id): d for d in DefinitionSource.objects.all()}
    rows = []
    for model_name, kind in (("Character", "MrCharacter"), ("ValueOption", "LookupItem")):
        model = apps.get_model("characters", model_name)
        done = set(DefinitionVersion.objects.filter(item_type=kind).values_list("item_id", flat=True))
        for pk, text, created in model.objects.order_by().exclude(description__isnull=True).exclude(description="").values_list(
                "pk", "description", "created_at"):
            if pk in done:
                continue
            ds = sources.get((kind, pk))
            rows.append(DefinitionVersion(item_type=kind, item_id=pk, text=text, created_at=created,
                                          source_id=ds.source_id if ds else None, locator=ds.locator if ds else ""))
    DefinitionVersion.objects.bulk_create(rows, batch_size=500)


class Migration(migrations.Migration):
    dependencies = [("characters", "0018_definition_versions")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
