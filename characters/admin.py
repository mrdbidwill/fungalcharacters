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


# Groups (bundles of permissions for several users) are not used: an admin can do everything (docs/DECISIONS.md).
admin.site.unregister(Group)


# Site admins (Will, 2026-12-01): Will and the admins he adds can edit and correct everything. An admin is an account
# with "Site admin" (superuser and staff); the site asks each new admin to set up two-factor sign-in first.
from django.contrib.auth import get_user_model  # noqa: E402
from django.contrib.auth.admin import UserAdmin  # noqa: E402

User = get_user_model()
admin.site.unregister(User)


@admin.register(User)
class SiteUserAdmin(UserAdmin):
    list_display = ("username", "email", "site_admin", "is_active", "date_joined", "last_login")
    list_filter = ("is_superuser", "is_active")
    actions = ["make_site_admin", "remove_site_admin"]

    @admin.display(boolean=True, description="Site admin", ordering="is_superuser")
    def site_admin(self, obj):
        return obj.is_superuser

    @admin.action(description="Make the selected users site admins (they set up two-factor sign-in first)")
    def make_site_admin(self, request, queryset):
        n = queryset.filter(is_active=True).update(is_superuser=True, is_staff=True)
        self.message_user(request, f"{n} made site admin. Each is asked to set up two-factor sign-in at the next "
                                   f"page they open.")

    @admin.action(description="Remove site admin from the selected users")
    def remove_site_admin(self, request, queryset):
        keep = queryset.exclude(pk=request.user.pk)
        if User.objects.filter(is_superuser=True, is_active=True).exclude(pk__in=keep).count() == 0:
            self.message_user(request, "Not done: at least one site admin must remain.", level="error")
            return
        n = keep.update(is_superuser=False, is_staff=False)
        skipped = " You cannot remove yourself." if queryset.filter(pk=request.user.pk).exists() else ""
        self.message_user(request, f"{n} no longer site admin.{skipped}")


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
