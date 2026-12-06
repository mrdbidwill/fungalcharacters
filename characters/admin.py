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
# Only the site owner (settings.SITE_OWNER_USERNAME, Will) adds or removes admins; no other admin can change the
# owner's account or anyone's admin rights. Every change is written to the admin's change log.
from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.contrib.auth.admin import UserAdmin  # noqa: E402

User = get_user_model()
admin.site.unregister(User)
RIGHTS = ("is_superuser", "is_staff", "groups", "user_permissions")


def is_owner(user):
    return user.is_authenticated and user.is_superuser and user.username == settings.SITE_OWNER_USERNAME


@admin.register(User)
class SiteUserAdmin(UserAdmin):
    list_display = ("username", "email", "site_admin", "expert", "is_active", "date_joined", "last_login")
    list_filter = ("is_superuser", "is_active", "recognized_expert")
    actions = ["make_site_admin", "remove_site_admin", "mark_expert", "remove_expert"]

    @admin.display(boolean=True, description="Recognized expert")
    def expert(self, obj):
        return models.RecognizedExpert.objects.filter(user=obj).exists()

    # Any admin marks or unmarks recognized experts (Will, 2026-12-01); each change is in the admin log.
    @admin.action(description="Mark the selected users as recognized experts (they may add unpublished work as a source)")
    def mark_expert(self, request, queryset):
        changed = 0
        for user in queryset.filter(is_active=True):
            _, created = models.RecognizedExpert.objects.get_or_create(user=user, defaults={"marked_by": request.user})
            if created:
                self.log_change(request, user, "Marked as recognized expert.")
                changed += 1
        self.message_user(request, f"{changed} marked as recognized expert.")

    @admin.action(description="Remove recognized expert from the selected users")
    def remove_expert(self, request, queryset):
        changed = 0
        for user in queryset:
            if models.RecognizedExpert.objects.filter(user=user).delete()[0]:
                self.log_change(request, user, "Recognized expert removed.")
                changed += 1
        self.message_user(request, f"{changed} no longer recognized expert.")

    @admin.display(boolean=True, description="Site admin", ordering="is_superuser")
    def site_admin(self, obj):
        return obj.is_superuser

    def get_actions(self, request):
        actions = super().get_actions(request)
        if not is_owner(request.user):
            for name in ("make_site_admin", "remove_site_admin"):
                actions.pop(name, None)
        return actions

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        return fields if is_owner(request.user) else fields + list(RIGHTS)

    def has_change_permission(self, request, obj=None):
        if obj is not None and obj.username == settings.SITE_OWNER_USERNAME and request.user.pk != obj.pk:
            return False   # nobody else changes the owner's account
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.username == settings.SITE_OWNER_USERNAME:
            return False
        return super().has_delete_permission(request, obj)

    @admin.action(description="Make the selected users site admins (they set up two-factor sign-in first)")
    def make_site_admin(self, request, queryset):
        if not is_owner(request.user):
            return
        changed = 0
        for user in queryset.filter(is_active=True, is_superuser=False):
            user.is_superuser = user.is_staff = True
            user.save(update_fields=["is_superuser", "is_staff"])
            self.log_change(request, user, "Made site admin.")
            changed += 1
        self.message_user(request, f"{changed} made site admin. Each is asked to set up two-factor sign-in at the "
                                   f"next page they open.")

    @admin.action(description="Remove site admin from the selected users")
    def remove_site_admin(self, request, queryset):
        if not is_owner(request.user):
            return
        changed = 0
        for user in queryset.filter(is_superuser=True).exclude(username=settings.SITE_OWNER_USERNAME):
            user.is_superuser = user.is_staff = False
            user.save(update_fields=["is_superuser", "is_staff"])
            self.log_change(request, user, "Site admin removed.")
            changed += 1
        kept = " The site owner stays admin." if queryset.filter(username=settings.SITE_OWNER_USERNAME).exists() else ""
        self.message_user(request, f"{changed} no longer site admin.{kept}")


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


@admin.register(models.SiteNotice)
class SiteNoticeAdmin(admin.ModelAdmin):
    """The appeal at the top of every page (Will, 2026-12-02): untick "show it" to switch it off; type a heading or
    text to replace the site's wording. One notice only."""
    fields = ("enabled", "heading", "text")
    list_display = ("__str__", "enabled", "updated_at")

    def has_add_permission(self, request):
        return not models.SiteNotice.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(models.DefinitionVersion)
class DefinitionVersionAdmin(admin.ModelAdmin):
    """Community definitions (2026-12-06). Admins only hide abuse; users write and agree on the site itself."""
    list_display = ("item_type", "item_id", "author", "hidden", "updated_at", "text")
    list_filter = ("hidden", "item_type")
    search_fields = ("text", "author__username")
    readonly_fields = ("item_type", "item_id", "author", "text", "source", "locator", "created_at", "updated_at")
    actions = ("hide", "show_again")

    def has_add_permission(self, request):
        return False

    @admin.action(description="Hide the selected definitions (abuse)")
    def hide(self, request, queryset):
        from .definitions import set_hidden
        for version in queryset:
            set_hidden(version, True, request.user)

    @admin.action(description="Show the selected definitions again")
    def show_again(self, request, queryset):
        from .definitions import set_hidden
        for version in queryset:
            set_hidden(version, False, request.user)
