from django.conf import settings
from .models import Release, SiteNotice, Suggestion

NOTICE_COOKIE = "notice_hidden"


def site_notice(request):
    """The notice to visitors, unless switched off, or hidden by this visitor (cookie holds the version they hid;
    a changed notice shows again). Always shown on the home page."""
    notice = SiteNotice.current()
    if notice is None or not notice.enabled:
        return None
    version = str(int(notice.updated_at.timestamp() * 1_000_000))   # changes with every save
    if request.path != "/" and request.COOKIES.get(NOTICE_COOKIE) == version:
        return None
    notice.version = version
    return notice


def data_release(request):
    release = Release.objects.order_by("-released_at", "-id").first()
    waiting = 0
    if getattr(request, "user", None) is not None and request.user.is_superuser:
        waiting = Suggestion.due().count()
    return {
        "site_notice": site_notice(request),
        "suggestions_waiting": waiting,
        "data_release": release,
        "scientific_names": request.COOKIES.get("names") == "scientific",
        "canonical_url": __import__("characters.seo", fromlist=["absolute"]).absolute(request.path),
        "bing_site_verification": settings.BING_SITE_VERIFICATION,
        "published_languages": [(c, n) for c, n in settings.LANGUAGES if c in settings.PUBLISHED_LANGUAGES],
    }
