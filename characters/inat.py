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
The person signs in to iNaturalist (OAuth); their token is kept only in their session, never in the database.
Which iNaturalist observation field each character goes to is settings.INAT_FIELDS (chosen by Will).

The iNaturalist addresses below follow its API (v1) as documented by iNaturalist and its client libraries; confirm
them against https://www.inaturalist.org/pages/api+reference before switching Stage B on."""
import json
import secrets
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


def postable(lines):
    """The checked values that have an iNaturalist observation field: [{code, name, value, field}]."""
    return [{"code": c.code, "name": c.name, "value": value, "field": settings.INAT_FIELDS[c.code]}
            for c, value in lines if c.code in settings.INAT_FIELDS and value]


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
