"""Visitors' own photo descriptions (Will, 2026-11-29): two complimentary descriptions per account, paused when the
month's API credit is used up. The website only stores photos and queues; the worker (manage.py describe_worker),
which alone holds the API key, does the describing."""
import io
import shutil
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db import connection, transaction
from django.db.models import Sum
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from . import inat
from .models import Character, CharacterSetItem, PhotoExample, PhotoJob
from .review import read_post

MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_PIXELS = 40_000_000
UPLOADS_PER_HOUR = 60   # photos per account; three full folders
EXTRA_ATTEMPTS = 2      # failed tries allowed beyond the two descriptions, since a failure can still be billed
RESERVE_USD = 1.20      # set aside for each description not yet finished (a worst case)
BUDGET_LOCK = 748001    # one database lock, so two people cannot both take the last of the month's credit


def folder(job):
    return Path(settings.UPLOADS_DIR) / str(job.pk)


def cycle_start(now):
    """The API credit is renewed on DESCRIBE_CREDIT_DAY of each month."""
    day = settings.DESCRIBE_CREDIT_DAY
    start = now.replace(day=day, hour=0, minute=0, second=0, microsecond=0)
    if now < start:
        start = (start.replace(day=1) - timedelta(days=1)).replace(day=day)
    return start


def credit_left(now=None):
    now = now or timezone.now()
    jobs = PhotoJob.objects.filter(created_at__gte=cycle_start(now))
    if jobs.filter(problem="credit").exists():  # the API itself said the credit is gone
        return False
    spent = float(jobs.aggregate(s=Sum("cost_usd"))["s"] or 0)
    pending = jobs.filter(status__in=[PhotoJob.QUEUED, PhotoJob.RUNNING]).count()
    return spent + (pending + 1) * RESERVE_USD <= settings.DESCRIBE_MONTH_LIMIT_USD


def used(user):
    """Descriptions that count against the person's two: everything sent, except ones that failed on our side."""
    return PhotoJob.objects.filter(user=user, status__in=[PhotoJob.QUEUED, PhotoJob.RUNNING, PhotoJob.DONE]).count()


def unavailable(user):
    """Why this person cannot send photos now, in words for them; "" if they can."""
    if not settings.DESCRIBE_ENABLED:
        return _("Photo descriptions are not switched on.")
    attempts = PhotoJob.objects.filter(user=user).exclude(status=PhotoJob.UPLOADING).exclude(problem="deleted").count()
    if not user.is_superuser and (used(user) >= PhotoJob.PER_PERSON or attempts >= PhotoJob.PER_PERSON + EXTRA_ATTEMPTS):
        return _("You have had your complimentary descriptions. Thank you for testing; please tell us what you think.")
    if not credit_left():
        return _("This month’s complimentary descriptions are used up. They return each month; please try again later.")
    return ""


def remove_files(job):
    shutil.rmtree(folder(job), ignore_errors=True)


def erase(jobs):
    """Remove photos and descriptions. A job not yet started is cancelled; the bare record stays for the counts."""
    jobs.filter(status__in=[PhotoJob.QUEUED, PhotoJob.UPLOADING]).update(status=PhotoJob.FAILED, problem="deleted")
    jobs.update(data={}, review={}, deleted=True, photos_removed=True)
    for job in jobs:
        remove_files(job)


def home(request):
    user = request.user
    example = PhotoExample.objects.filter(published=True).order_by("published_at").first()
    thumb = None
    if example:
        hidden = example.review.get("hidden_photos", [])
        thumb = next((p["number"] for p in example.data["photos"] if p["number"] not in hidden), None)
    return render(request, "characters/describe.html", {
        "why_not": unavailable(user) if user.is_authenticated else "",
        "jobs": PhotoJob.objects.filter(user=user, deleted=False).exclude(status=PhotoJob.UPLOADING) if user.is_authenticated else [],
        "max_photos": PhotoJob.MAX_PHOTOS, "per_person": PhotoJob.PER_PERSON, "keep_days": PhotoJob.KEEP_DAYS,
        "example": example, "thumb": thumb,
    })


@login_required
@require_POST
def new(request):
    why = unavailable(request.user)
    if not why and not request.POST.get("agree"):
        why = _("Please tick the box first.")
    if why:
        return JsonResponse({"error": why}, status=400)
    with transaction.atomic():
        for old in PhotoJob.objects.select_for_update().filter(user=request.user, status=PhotoJob.UPLOADING):
            old.delete()  # its files go with it (see models)
    job = PhotoJob.objects.create(user=request.user)
    return JsonResponse({"upload": reverse("characters:describe_upload", args=[job.pk]),
                         "start": reverse("characters:describe_start", args=[job.pk])})


def clean_jpeg(upload):
    """Re-encode, so only pixels are kept: no location or other data, and nothing that is not really a picture."""
    from PIL import Image, ImageOps

    with Image.open(upload, formats=["JPEG", "PNG", "WEBP"]) as image:
        if image.width * image.height > MAX_PIXELS:  # checked before the pixels are read into memory
            raise ValueError("too large")
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((1600, 1600))
        image.info.clear()  # comments and other notes would otherwise be copied
        out = io.BytesIO()
        image.save(out, "JPEG", quality=88)
    return out.getvalue()


def _uploads_allowed(user):
    key = f"uploads:{user.pk}"
    cache.add(key, 0, timeout=3600)
    try:
        return cache.incr(key) <= UPLOADS_PER_HOUR
    except ValueError:
        cache.set(key, 1, timeout=3600)
        return True


@login_required
@require_POST
def upload(request, pk):
    if not _uploads_allowed(request.user):
        return JsonResponse({"error": _("Too many photos in the last hour. Please try again later.")}, status=429)
    with transaction.atomic():
        job = get_object_or_404(PhotoJob.objects.select_for_update(), pk=pk, user=request.user, status=PhotoJob.UPLOADING)
        photo = request.FILES.get("photo")
        if photo is None or photo.size > MAX_FILE_BYTES or job.n_photos >= PhotoJob.MAX_PHOTOS:
            return JsonResponse({"error": _("That photo could not be accepted.")}, status=400)
        try:
            data = clean_jpeg(photo)
        except Exception:  # anything Pillow cannot safely read
            return JsonResponse({"error": _("That file is not a photo we can read.")}, status=400)
        job.n_photos += 1
        folder(job).mkdir(parents=True, exist_ok=True)
        (folder(job) / f"{job.n_photos}.jpg").write_bytes(data)
        job.save(update_fields=["n_photos"])
    return JsonResponse({"photos": job.n_photos})


@login_required
@require_POST
def start(request, pk):
    with transaction.atomic():
        with connection.cursor() as cursor:  # released when the transaction ends
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [BUDGET_LOCK])
        job = get_object_or_404(PhotoJob, pk=pk, user=request.user, status=PhotoJob.UPLOADING)
        why = unavailable(request.user) or ("" if job.n_photos else _("Choose at least one photo."))
        if why:
            return JsonResponse({"error": why}, status=400)
        job.status = PhotoJob.QUEUED
        job.save(update_fields=["status"])
    return JsonResponse({"result": reverse("characters:describe_result", args=[job.pk])})


def _own(request, pk):
    return get_object_or_404(PhotoJob, pk=pk, user=request.user, deleted=False)


@login_required
def status(request, pk):
    return JsonResponse({"status": _own(request, pk).status})


@login_required
def photo(request, pk, number):
    path = folder(_own(request, pk)) / f"{number}.jpg"
    if not path.is_file():
        raise Http404
    response = FileResponse(path.open("rb"), content_type="image/jpeg")
    response["Cache-Control"] = "private, no-store"
    return response


@login_required
def result(request, pk):
    from .examples import result_context

    job = _own(request, pk)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "delete":
            erase(PhotoJob.objects.filter(pk=job.pk))
            messages.success(request, _("Deleted: the photos and the description are gone."))
            return redirect("characters:describe")
        if action == "save" and job.status == PhotoJob.DONE:
            rows = result_context(request.user, job.data["draft"], job.review)
            job.review = dict(read_post(request.POST, rows["basic_values"] + rows["other_values"], rows["gaps"],
                                        job.review),
                              complete=bool(request.POST.get("complete")), share=bool(request.POST.get("share")))
            job.save(update_fields=["review"])
            messages.success(request, _("Saved. You can change it again at any time."))
        return redirect("characters:describe_result", pk=job.pk)
    context = {"job": job, "photo_numbers": [] if job.photos_removed else range(1, job.n_photos + 1),
               "keep_days": PhotoJob.KEEP_DAYS}
    context["photo_base"] = reverse("characters:describe_photo", args=[job.pk, 0]).removesuffix("0.jpg")
    context["linkable"] = list(context["photo_numbers"])
    if job.status == PhotoJob.DONE:
        status = ("reviewed in full by the collector" if job.review.get("complete")
                  else "partly reviewed by the collector" if job.review.get("changes") or job.review.get("added")
                  else "NOT yet reviewed by the collector")
        context.update(result_context(request.user, job.data["draft"], job.review, status=status))
        context["copy_text"] = context["description_text"]
        context.update(inat.notes_context(job.review, context))
    return render(request, "characters/describe_result.html", context)


# ---------- iNaturalist posting (Stage B, switched off: characters/inat.py) ----------

def _postable_job(request, pk):
    """A finished, fully reviewed description of the signed-in person's own, with posting switched on."""
    if not settings.INAT_POSTING_ENABLED:
        raise Http404
    job = _own(request, pk)
    if job.status != PhotoJob.DONE or not job.review.get("complete"):
        raise Http404
    return job


def _callback_uri(request):
    return request.build_absolute_uri(reverse("characters:inat_callback"))


@login_required
def inat_connect(request, pk):
    _postable_job(request, pk)
    request.session["inat_job"] = pk
    return redirect(inat.authorize_url(request, _callback_uri(request)))


@login_required
def inat_callback(request):
    if not settings.INAT_POSTING_ENABLED:
        raise Http404
    pk = request.session.get("inat_job")
    try:
        inat.finish_sign_in(request, request.GET.get("code", ""), request.GET.get("state", ""), _callback_uri(request))
    except (inat.InatError, KeyError, IndexError, TypeError, OSError):
        messages.error(request, _("Signing in to iNaturalist did not work. Please try again."))
    if pk:
        return redirect("characters:inat_post", pk=pk)
    return redirect("characters:describe")


@login_required
def inat_post(request, pk):
    """One observation at a time; the person ticks each value and presses the button."""
    from .examples import result_context

    job = _postable_job(request, pk)
    lines = result_context(request.user, job.data["draft"], job.review)["plain_lines"]
    items, notes_only = inat.postable(lines)
    account = inat.signed_in(request)
    results = None
    if request.method == "POST" and account:
        observation = inat.observation_id(request.POST.get("observation"))
        ticked = [i for i in items if request.POST.get(f"confirm-{i['code']}")]
        claimed = False
        if observation is not None and ticked:
            # Check the one-minute limit and claim the slot together, so a double click or a second tab cannot
            # post twice (the row stays locked until the claim is saved).
            with transaction.atomic():
                locked = PhotoJob.objects.select_for_update().get(pk=job.pk)
                last = locked.data.get("inat_posts", [{}])[-1].get("at")
                wait = last and (timezone.now() - timezone.datetime.fromisoformat(last)).total_seconds() \
                    < inat.MIN_SECONDS_BETWEEN_POSTS
                if not wait:
                    locked.data.setdefault("inat_posts", []).append(
                        {"observation": observation, "at": timezone.now().isoformat(), "posted": []})
                    locked.save(update_fields=["data"])
                    claimed = True
            job = locked
        if observation is None:
            messages.error(request, _("Give the number or address of one of your iNaturalist observations."))
        elif not ticked:
            messages.error(request, _("Tick each value you have checked and want to add. Nothing was posted."))
        elif not claimed:
            messages.error(request, _("Please wait a minute before posting again."))
        else:
            try:
                inat.check_own_observation(account["jwt"], account["user_id"], observation)
                results = inat.post_values(account["jwt"], observation, ticked)
                job.data["inat_posts"][-1]["posted"] = [i["code"] for i, error in results if not error]
                job.save(update_fields=["data"])
            except (inat.InatError, KeyError, IndexError, TypeError) as error:
                messages.error(request, str(error) if isinstance(error, inat.InatError) else _("iNaturalist could not be reached."))
    return render(request, "characters/inat_post.html", {
        "job": job, "items": items, "account": account, "results": results,
        "notes_only": notes_only, "unmapped": len(lines) - len(items) - len(notes_only), "footer": inat.FOOTER})
