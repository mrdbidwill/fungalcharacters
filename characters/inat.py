"""Describe -> iNaturalist and Mushroom Observer (Will, 2026-11-30). Built and switched OFF.

Stage A (settings.INAT_NOTES_ENABLED): once the collector has ticked "I have reviewed every value carefully" and
saved, the result page gives copy-and-paste notes for iNaturalist and for Mushroom Observer, ending with FOOTER.

Stage B (settings.INAT_POSTING_ENABLED): post the checked values to iNaturalist observation fields. The rules it
follows (iNaturalist's machine-generated content policy, https://www.inaturalist.org/pages/machine_generated_content,
as Will set them out):
- one observation at a time: each post names one observation, and there is no way to post to several;
- every value confirmed by a person: only a fully reviewed description, and only the values the person ticks on the
  confirmation page;
- the person presses the button that posts: posting happens only on that form's POST, never on a schedule or in the
  background;
- no bulk or automatic posting: one post per description per minute, and only to the person's own observation;
- never alter or generate images: nothing here reads, changes or sends photos.
The person signs in to iNaturalist (OAuth); their token is kept only in their sign-in session (stored server-side in
the sessions table, so also in its nightly backups, and gone when they sign out or the session ends), never with their
account or their descriptions. Before Stage B is switched on, the privacy page must say so.
Which iNaturalist observation field each character goes to is settings.INAT_FIELDS (chosen by Will). A value is sent
only in the form the field takes (FIELD_RULES); a value that does not match exactly is not sent, and stays in the
notes (Will, 2026-12-01).

The iNaturalist addresses below follow its API (v1) as documented by iNaturalist and its client libraries; confirm
them against https://www.inaturalist.org/pages/api+reference before switching Stage B on."""
import json
import re
import secrets
from decimal import Decimal, InvalidOperation
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.utils.translation import gettext as _

FOOTER = "Characters suggested from photos by software, checked by the observer."
SITE = "https://fungalcharacters.org"

INAT = "https://www.inaturalist.org"
API = "https://api.inaturalist.org/v1"
AUTHORIZE_URL = f"{INAT}/oauth/authorize"
TOKEN_URL = f"{INAT}/oauth/token"
JWT_URL = f"{INAT}/users/api_token"
USER_AGENT = "FungalCharacters/1.0 (+https://fungalcharacters.org/)"
SESSION_KEY = "inat_token"
STATE_KEY = "inat_state"
MIN_SECONDS_BETWEEN_POSTS = 60


# ---------- Stage A: notes to copy ----------

def inat_notes(lines):
    """Plain text for an iNaturalist observation's notes. lines: [(character, value)]."""
    body = "\n".join(f"{c.name}: {value}" for c, value in lines)
    return f"Characters (definitions: {SITE}/)\n{body}\n\n{FOOTER}"


def mo_notes(lines):
    """Textile for a Mushroom Observer observation's notes: each character name links to its permanent address."""
    body = "\n".join(f'"{c.name}":{SITE}/id/{c.code}: {value}' for c, value in lines)
    return f'Characters ("Fungal Characters":{SITE}/)\n\n{body}\n\n{FOOTER}'


def notes_context(job_review, context):
    """What the result page needs for Stage A and B."""
    if not settings.INAT_NOTES_ENABLED and not settings.INAT_POSTING_ENABLED:
        return {}
    checked = bool(job_review.get("complete"))
    out = {"notes_enabled": settings.INAT_NOTES_ENABLED, "posting_enabled": settings.INAT_POSTING_ENABLED,
           "fully_checked": checked}
    if checked and settings.INAT_NOTES_ENABLED:
        out["inat_notes"] = inat_notes(context["plain_lines"])
        out["mo_notes"] = mo_notes(context["plain_lines"])
    return out


# ---------- Stage B: posting to iNaturalist observation fields ----------

class InatError(Exception):
    pass


# What some iNaturalist observation fields take, as found on iNaturalist on 2026-11-30 (observation_fields.json):
# 917 "Gill attachment": text, one of the allowed values; 1207 "Cap Diameter": numeric, in cm.
# A field not listed here takes the value as written.
FIELD_RULES = {
    917: ("one_of", ["free", "adnexed", "adnate", "notched", "decurrent", "no gills"]),
    1207: ("cm_from_mm", None),
}
NUMBER = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(?:mm)?\s*$")


def field_value(character, field, value):
    """The value in the form the iNaturalist field takes, or None if it does not match exactly (it then goes in the
    notes, never to the nearest choice)."""
    kind, allowed = FIELD_RULES.get(field, ("as_written", None))
    value = (value or "").strip()
    if kind == "one_of":
        # Only the same word (letter case aside); "Emarginate (notched)" or "Free, Adnate" are not sent.
        return {a.lower(): a for a in allowed}.get(value.lower())
    if kind == "cm_from_mm":
        # Only a single number in mm, from a character measured in mm; ranges and words are not sent.
        match = NUMBER.match(value)
        if not match or (character.properties or {}).get("unit") != "mm":
            return None
        try:
            cm = Decimal(match.group(1)) / 10
        except InvalidOperation:
            return None
        return format(cm.normalize(), "f")
    return value or None


def postable(lines):
    """The checked values that have an iNaturalist observation field. Returns (items, notes_only):
    items [{code, name, shown, value, sent, field}] can be posted (value is what is sent, sent is it with its unit,
    shown is what the collector checked); notes_only [(name, value)] have a field but no exact match, so they go in
    the notes."""
    items, notes_only = [], []
    for c, shown in lines:
        if c.code not in settings.INAT_FIELDS or not shown:
            continue
        field = settings.INAT_FIELDS[c.code]
        value = field_value(c, field, shown)
        if value is None:
            notes_only.append((c.name, shown))
        else:
            in_cm = FIELD_RULES.get(field, ("",))[0] == "cm_from_mm"
            if in_cm and not shown.strip().endswith("mm"):
                shown = f"{shown.strip()} mm"
            items.append({"code": c.code, "name": c.name, "shown": shown, "value": value,
                          "sent": f"{value} cm" if in_cm else value, "field": field})
    return items, notes_only


def observation_id(text):
    """An observation number from '123', or an iNaturalist observation address. None if neither."""
    text = (text or "").strip()
    if text.isdigit():
        return int(text)
    parsed = urllib.parse.urlparse(text)
    parts = [p for p in parsed.path.split("/") if p]
    if parsed.netloc.endswith("inaturalist.org") and len(parts) == 2 and parts[0] == "observations" and parts[1].isdigit():
        return int(parts[1])
    return None


def _request(url, data=None, headers=None, method=None):
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})}
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=body, headers=headers, method=method or ("POST" if body else "GET"))
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        raise InatError(_("iNaturalist answered %(code)s.") % {"code": error.code}) from error
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        raise InatError(_("iNaturalist could not be reached.")) from error


def authorize_url(request, redirect_uri):
    state = secrets.token_urlsafe(24)
    request.session[STATE_KEY] = state
    return AUTHORIZE_URL + "?" + urllib.parse.urlencode({
        "client_id": settings.INAT_CLIENT_ID, "redirect_uri": redirect_uri, "response_type": "code", "state": state})


def finish_sign_in(request, code, state, redirect_uri):
    """Exchange the code for a token and an API token (JWT); keep them in the session only."""
    expected = request.session.pop(STATE_KEY, None)
    if not expected or not secrets.compare_digest(expected, state or ""):
        raise InatError(_("The sign-in could not be confirmed. Please try again."))
    with open(settings.INAT_CLIENT_SECRET_FILE, encoding="utf-8") as f:
        secret = f.read().strip()
    token = _request(TOKEN_URL, {"client_id": settings.INAT_CLIENT_ID, "client_secret": secret, "code": code,
                                 "redirect_uri": redirect_uri, "grant_type": "authorization_code"})
    access = token.get("access_token")
    if not access:
        raise InatError(_("iNaturalist did not sign you in."))
    jwt = _request(JWT_URL, headers={"Authorization": f"Bearer {access}"}).get("api_token")
    me = _request(f"{API}/users/me", headers={"Authorization": jwt})["results"][0]
    request.session[SESSION_KEY] = {"jwt": jwt, "user_id": me["id"], "login": me["login"]}


def signed_in(request):
    return request.session.get(SESSION_KEY)


def check_own_observation(jwt, user_id, observation):
    """The observation must exist and belong to the signed-in person."""
    results = _request(f"{API}/observations/{observation}", headers={"Authorization": jwt}).get("results") or []
    if not results:
        raise InatError(_("No such observation on iNaturalist."))
    if results[0].get("user", {}).get("id") != user_id:
        raise InatError(_("You can add characters only to your own observations."))


def post_values(jwt, observation, items):
    """Post each confirmed value to one observation. Returns [(item, error or "")]."""
    done = []
    for item in items:
        try:
            _request(f"{API}/observation_field_values", {"observation_field_value": {
                "observation_id": observation, "observation_field_id": item["field"], "value": item["value"]}},
                headers={"Authorization": jwt})
            done.append((item, ""))
        except InatError as error:
            done.append((item, str(error)))
    return done
