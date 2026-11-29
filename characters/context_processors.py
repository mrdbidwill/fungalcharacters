from django.conf import settings
from .models import Release, Suggestion


def data_release(request):
    release = Release.objects.order_by("-released_at", "-id").first()
    waiting = 0
    if getattr(request, "user", None) is not None and request.user.is_superuser:
        waiting = Suggestion.objects.filter(status=Suggestion.PENDING).count()
    return {
        "suggestions_waiting": waiting,
        "data_release": release,
        "scientific_names": request.COOKIES.get("names") == "scientific",
        "canonical_url": __import__("characters.seo", fromlist=["absolute"]).absolute(request.path),
        "bing_site_verification": settings.BING_SITE_VERIFICATION,
        "published_languages": [(c, n) for c, n in settings.LANGUAGES if c in settings.PUBLISHED_LANGUAGES],
    }
