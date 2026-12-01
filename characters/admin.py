from django.contrib import admin
from django.contrib.auth.models import Group

from . import models

for m in (models.Part, models.ObservationMethod, models.FungusType, models.SourceType):
    admin.site.register(m)

admin.site.register(models.ItemMeta, list_display=("item_type", "item_id", "created_by", "is_hidden"),
                    list_filter=("item_type", "is_hidden"))

class CharacterSetItemInline(admin.TabularInline):
    model = models.CharacterSetItem
    raw_id_fields = ("character",)
    extra = 1


@admin.register(models.CharacterSet)
class CharacterSetAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "position")
    inlines = [CharacterSetItemInline]


@admin.register(models.PhotoJob)
class PhotoJobAdmin(admin.ModelAdmin):
    """What visitors' descriptions cost and how they went. Their photos are not shown here."""
    list_display = ("created_at", "user", "status", "problem", "n_photos", "cost_usd", "deleted")
    list_filter = ("status", "problem")
    exclude = ("data", "review")  # visitors' descriptions and corrections are not shown here
    readonly_fields = [f.name for f in models.PhotoJob._meta.fields if f.name not in ("data", "review")]

    def has_delete_permission(self, request, obj=None):
        return False  # the rows are what the month's credit is counted from

    def has_add_permission(self, request):
        return False


# Groups (bundles of permissions for several users) are not used: Will is the only admin (docs/DECISIONS.md).
admin.site.unregister(Group)


@admin.register(models.ReviewRequest)
class ReviewRequestAdmin(admin.ModelAdmin):
    """The "Needs review" list (docs/DECISIONS.md, Admin)."""
    list_display = ("created_at", "item_link", "short_note", "reporter", "resolved")
    list_filter = ("resolved", "item_type")
    search_fields = ("item_label", "note")
    readonly_fields = ("item_type", "item_id", "item_label", "page", "note", "reporter", "created_at")
    fields = ("item_label", "page", "note", "reporter", "created_at", "resolved", "resolved_note")
    actions = ["mark_resolved"]

    @admin.display(description="Item")
    def item_link(self, obj):
        from django.utils.html import format_html
        return format_html('<a href="{}">{}</a>', obj.page, obj.item_label)

    @admin.display(description="Note")
    def short_note(self, obj):
        return (obj.note[:80] + "…") if len(obj.note) > 80 else obj.note

    @admin.action(description="Mark selected as resolved")
    def mark_resolved(self, request, queryset):
        queryset.update(resolved=True)

    def has_add_permission(self, request):
        return False


@admin.register(models.PhotoAccess)
class PhotoAccessAdmin(admin.ModelAdmin):
    """The photo flag (Will, 2026-11-30): filter "doubtful" to decide those; tick "checked" when verified."""
    list_display = ("code", "name", "access", "reason", "doubtful", "checked")
    list_filter = ("doubtful", "checked", "access")
    list_editable = ("access", "doubtful", "checked")
    search_fields = ("character__code", "character__name", "reason")
    raw_id_fields = ("character",)
    list_select_related = ("character",)
    ordering = ("character__code",)

    @admin.display(ordering="character__code")
    def code(self, obj):
        return obj.character.code

    @admin.display(ordering="character__name")
    def name(self, obj):
        return obj.character.name
