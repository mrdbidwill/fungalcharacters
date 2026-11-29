"""Describes queued photo jobs, one at a time. Runs in its own container, which alone holds the API key."""
import logging
import time
from datetime import timedelta

from django.core.mail import mail_admins
from django.core.management.base import BaseCommand
from django.db import close_old_connections, transaction
from django.utils import timezone

from characters.describe import describe
from characters.models import PhotoJob
from characters.uploads import RESERVE_USD, folder, remove_files

log = logging.getLogger(__name__)


def tidy():
    now = timezone.now()
    # A job left running by a restart is not retried (it may already have been paid for).
    PhotoJob.objects.filter(status=PhotoJob.RUNNING, started_at__lt=now - timedelta(minutes=20)).update(
        status=PhotoJob.FAILED, problem="error", cost_usd=RESERVE_USD)  # it may have been billed
    for job in PhotoJob.objects.filter(status=PhotoJob.UPLOADING, created_at__lt=now - timedelta(days=1)):
        remove_files(job)  # never sent
        job.delete()
    for job in PhotoJob.objects.filter(photos_removed=False, created_at__lt=now - timedelta(days=PhotoJob.KEEP_DAYS)):
        remove_files(job)
        job.photos_removed = True
        job.save(update_fields=["photos_removed"])


def run_one():
    with transaction.atomic():
        job = (PhotoJob.objects.select_for_update(skip_locked=True).filter(status=PhotoJob.QUEUED, deleted=False)
               .order_by("created_at").first())
        if job is None:
            return False
        job.status, job.started_at = PhotoJob.RUNNING, timezone.now()
        job.save(update_fields=["status", "started_at"])
    try:
        photos = [(folder(job) / f"{n}.jpg").read_bytes() for n in range(1, job.n_photos + 1)]
        draft, meta = describe(photos)
        changes = {"data": {"draft": draft, "meta": meta}, "cost_usd": meta["cost_usd"], "status": PhotoJob.DONE}
        if not draft.get("shows_fungus", True):
            changes.update(status=PhotoJob.FAILED, problem="not_fungus")
            del changes["data"]
    except Exception as error:
        log.exception("Photo job %s failed", job.pk)
        out_of_credit = "credit balance" in str(error).lower()
        # Count what was billed; when that is unknown, assume the worst so the month's limit holds.
        cost = 0 if out_of_credit else getattr(error, "cost_usd", RESERVE_USD)
        changes = {"status": PhotoJob.FAILED, "problem": "credit" if out_of_credit else "error", "cost_usd": cost}
        mail_admins("Photo description failed", f"Job {job.pk}: {type(error).__name__}. See the worker log.",
                    fail_silently=True)
    data = changes.pop("data", None)
    PhotoJob.objects.filter(pk=job.pk).update(**changes)
    if data:  # one statement, so a delete made meanwhile is never undone
        PhotoJob.objects.filter(pk=job.pk, deleted=False).update(data=data)
    return True


class Command(BaseCommand):
    help = __doc__

    def handle(self, *args, **options):
        last_tidy = 0
        while True:
            try:
                close_old_connections()
                if time.monotonic() - last_tidy > 3600:
                    last_tidy = time.monotonic()  # first, so a failing tidy cannot stop the queue
                    tidy()
                if not run_one():
                    time.sleep(5)
            except Exception:  # e.g. the database is restarting, or tables are not there yet
                log.exception("Worker waiting")
                time.sleep(15)
