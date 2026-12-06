from django.conf import settings
from .models import Release, SiteNotice, Suggestion

NOTICE_COOKIE = "notice_hidden"
FORM_PAGES = ("/describe/", "/characters/basic/form/", "/accounts/", "/account/", "/feedback/", "/review/", "/notice/", "/suggestions/", "/admin/")
FORM_PARTS = ("/suggest/", "/edit/", "/new/", "/delete/", "/translate/")


def site_notice(request):
    """The notice to visitors, unless switched off, or hidden by this visitor (cookie holds the version they hid;
    a changed notice shows again). Always shown on the home page."""
    path = request.path
    # Not on pages that are forms: there it pushes the form down (and on Feedback it would link to itself).
    if path.startswith(FORM_PAGES) or any(part in path for part in FORM_PARTS):
        return None
    notice = SiteNotice.current()
    if notice is None or not notice.enabled:
        return None
    version = str(int(notice.updated_at.timestamp() * 1_000_000))   # changes with every save
    if request.path != "/" and request.COOKIES.get(NOTICE_COOKIE) == version:
        return None
    notice.version = version
    return notice


ASIDE_PAGES = ("/accessibility/", "/feedback/")


def came_from(request):
    """The page the Accessibility and Feedback links say a visitor came from. On those two pages it passes on the
    page they came from, not itself: nesting it made endless, ever longer addresses that a crawler followed
    (2026-12-06). Only a plain path on this site, at most 300 characters."""
    here = request.GET.get("from", "") if request.path in ASIDE_PAGES else request.get_full_path()
    return here if here.startswith("/") and not here.startswith("//") and len(here) <= 300 else ""


def data_release(request):
    release = Release.objects.order_by("-released_at", "-id").first()
    waiting = 0
    if getattr(request, "user", None) is not None and request.user.is_superuser:
        waiting = Suggestion.due().count()
    return {
        "site_notice": site_notice(request),
        "came_from": came_from(request),
        "suggestions_waiting": waiting,
        "data_release": release,
        "scientific_names": request.COOKIES.get("names") == "scientific",
        "canonical_url": __import__("characters.seo", fromlist=["absolute"]).absolute(request.path),
        "bing_site_verification": settings.BING_SITE_VERIFICATION,
        "published_languages": [(c, n) for c, n in settings.LANGUAGES if c in settings.PUBLISHED_LANGUAGES],
    }
