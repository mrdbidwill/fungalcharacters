"""AI access checks (docs/AI_ACCESS_FIXES.md, 2026-12-05): what already worked in the outside test of release 1.5.0, and
each fix's "done when". Run before each release with the other tests (docs/RELEASING.md).

The optional live tests send the photo tool and the CC0 example photos (iNaturalist 396922066) to a model and validate
the answer. They run only where a key is configured (Anthropic: a key file at ANTHROPIC_KEY_FILE; OpenAI:
OPENAI_API_KEY) and the photos are on disk (AI_TEST_PHOTOS; kept outside the repository since Describe from photos was
removed, 2026-12-28); otherwise they are skipped. Keys are never in the repository."""
import base64
import copy
import json
import os
import unittest
from unittest import mock

from django.conf import settings
from django.core.cache import cache
from django.test import TestCase
from jsonschema import Draft202012Validator

from .schema import RULER, build_openai_tool, build_photo_tool, build_schema, release_access, release_doc

RELEASES = settings.BASE_DIR / "data" / "releases"
from pathlib import Path
PHOTOS = Path(os.environ.get("AI_TEST_PHOTOS", str(settings.BASE_DIR / "data" / "examples" / "396922066")))
ANTHROPIC_KEY_FILE = os.environ.get("ANTHROPIC_KEY_FILE", "/run/secrets/anthropic_key")
MODEL = "claude-opus-5-5"


def _load(version, kind):
    return json.loads((RELEASES / version / f"fungal_characters_v{version}_{kind}.json").read_text(encoding="utf-8"))


def _next_release(doc):
    """Release 1.5.0's data, built the way release 1.6.0 and later are."""
    doc = copy.deepcopy(doc)
    doc["version"] = "1.6.0"
    return doc


def _walk(node):
    yield node
    if isinstance(node, dict):
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


class Samples:
    """Answers, good and bad, made from a release's data."""

    def __init__(self, doc, tool_props):
        chars = {c["code"]: c for c in doc["characters"]}
        self.chars = chars
        in_tool = [chars[k] for k in tool_props if k in chars]
        self.radio = next(c for c in in_tool if c["value_type"] == "radio" and len(c["value_options"]) > 1)
        self.multi = next(c for c in in_tool if c["value_type"] == "checkbox" and len(c["value_options"]) > 1)
        self.yes_no = next(c for c in in_tool if c["value_type"] == "boolean_yes_no")
        other = next(c for c in in_tool if c["value_options"] and c["code"] != self.radio["code"])
        r, m = self.radio, self.multi
        self.good = {r["code"]: r["value_options"][0]["code"], m["code"]: [o["code"] for o in m["value_options"][:2]],
                     self.yes_no["code"]: "yes"}
        self.bad = {
            "unknown character code": {"FCC99999": "x"},
            "unknown value option code": {r["code"]: "FCV99999"},
            "value option of another character": {r["code"]: other["value_options"][0]["code"]},
            "single code for several": {m["code"]: m["value_options"][0]["code"]},
            "maybe for yes/no": {self.yes_no["code"]: "maybe"},
            "name instead of code": {r["code"]: r["value_options"][0]["name"]},
            "names instead of codes": {m["code"]: [o["name"] for o in m["value_options"][:2]]},
            "same option twice": {m["code"]: [m["value_options"][0]["code"]] * 2},
            "empty list": {m["code"]: []},
        }

    def results(self, schema):
        v = Draft202012Validator(schema)
        return {"good": v.is_valid(self.good), **{k: v.is_valid(a) for k, a in self.bad.items()}}


class ToolFileTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.doc = release_doc("1.5.0")
        cls.access = release_access(cls.doc)
        cls.old_schema, cls.old_tool = _load("1.5.0", "schema"), _load("1.5.0", "photo_tool")
        cls.new_doc = _next_release(cls.doc)
        cls.new_schema = build_schema(cls.new_doc, cls.access)
        cls.new_tool = build_photo_tool(cls.new_doc, cls.access)
        cls.new_openai = build_openai_tool(cls.new_doc, cls.access)
        cls.samples = Samples(cls.doc, cls.old_tool["input_schema"]["properties"])

    # What already worked (release 1.5.0)
    def test_release_files_are_json_schema_2020_12(self):
        for schema in (self.old_schema, self.old_tool["input_schema"], self.new_schema, self.new_tool["input_schema"],
                       self.new_openai["function"]["parameters"]):
            Draft202012Validator.check_schema(schema)

    def test_tool_codes_match_the_data(self):
        chars = self.samples.chars
        for tool in (self.old_tool, self.new_tool):
            props = tool["input_schema"]["properties"]
            for code, p in props.items():
                if code in ("evidence", "gaps"):
                    continue
                self.assertIn(code, chars)
                own = {o["code"] for o in chars[code]["value_options"]}
                consts = {n["const"] for n in _walk(p) if isinstance(n, dict) and "const" in n}
                self.assertEqual(consts, own, code)         # every FCV is under the right FCC
        self.assertEqual(len(self.old_tool["input_schema"]["properties"]), 250)

    def test_1_5_0_accepts_and_rejects(self):
        results = self.samples.results(self.old_schema)
        self.assertTrue(results.pop("good"))
        self.assertFalse(any(results.values()), results)

    # Task 2: anyOf, the OpenAI file, identical results
    def test_no_oneOf_and_same_results(self):
        for f in (self.new_schema, self.new_tool, self.new_openai):
            self.assertNotIn("oneOf", json.dumps(f))
        self.assertEqual(self.samples.results(self.old_schema), self.samples.results(self.new_schema))
        self.assertEqual(self.samples.results(self.old_tool["input_schema"]),
                         self.samples.results(self.new_tool["input_schema"]))

    def test_openai_shape(self):
        f = self.new_openai
        self.assertEqual(f["type"], "function")
        self.assertEqual(set(f["function"]), {"name", "description", "parameters"})   # no "strict"
        self.assertEqual(f["function"]["parameters"], self.new_tool["input_schema"])

    def test_duplicate_value_option_codes_are_refused(self):
        from .schema import value_schema
        c = {"code": "FCC1", "value_type": "radio", "unit": None,
             "value_options": [{"code": "FCV1", "name": "a", "definition": None}] * 2}
        with self.assertRaises(AssertionError):
            value_schema(c)

    def test_release_files_rebuild_exactly(self):
        for version in ("1.4.0", "1.5.0", "1.6.0"):
            doc = release_doc(version)
            access = release_access(doc)
            self.assertEqual(_load(version, "schema"), json.loads(json.dumps(build_schema(doc, access))))
            self.assertEqual(_load(version, "photo_tool"), json.loads(json.dumps(build_photo_tool(doc, access))))
        doc = release_doc("1.6.0")
        self.assertEqual(_load("1.6.0", "photo_tool_openai"),
                         json.loads(json.dumps(build_openai_tool(doc, release_access(doc)))))
        self.assertNotIn("oneOf", json.dumps(_load("1.6.0", "photo_tool")))
        self.assertEqual(_load("1.6.0", "photo_tool")["input_schema"]["properties"]["FCC00019"]["x-unit"], "mm")

    # Task 3: sizes in mm, when a ruler shows
    def test_mm_sizes_in_the_tool(self):
        props = self.new_tool["input_schema"]["properties"]
        self.assertEqual(props["FCC00019"]["x-unit"], "mm")
        self.assertIn("Only if a ruler or scale is visible in the photos; otherwise leave out.", props["FCC00019"]["description"])
        added = set(props) - set(self.old_tool["input_schema"]["properties"]) - {"evidence", "gaps"}
        self.assertTrue(added)
        for code in added:
            self.assertEqual(self.samples.chars[code]["value_type"], "text_box_number_mm", code)   # no µm, no weights
        self.assertIn("ruler", self.new_tool["description"])
        self.assertTrue(Draft202012Validator(self.new_tool["input_schema"]).is_valid({"FCC00019": 62}))
        self.assertFalse(Draft202012Validator(self.new_tool["input_schema"]).is_valid({"FCC00019": -1}))

    def test_ruler_sentence_follows_a_full_stop(self):
        """From 1.7.0 the ruler sentence never runs on from a definition without a full stop (Will, 2026-12-05);
        release 1.6.0's files stay as published."""
        doc = copy.deepcopy(self.doc)
        doc["version"] = "1.7.0"
        props = build_photo_tool(doc, self.access)["input_schema"]["properties"]
        self.assertTrue(props["FCC00019"]["description"].endswith("pileus/pilei. " + RULER))
        self.assertTrue(props["FCC00145"]["description"].endswith("disc). " + RULER))
        self.assertTrue(props["FCC00021"]["description"].endswith("cap. " + RULER))      # no second full stop
        for code, p in props.items():
            if RULER in p.get("description", ""):
                self.assertNotRegex(p["description"], r"[^.!?] Only if a ruler", code)

    # Task 4: evidence and gaps
    def test_evidence_and_gaps(self):
        v = Draft202012Validator(self.new_tool["input_schema"])
        r = self.samples.radio
        answer = {r["code"]: r["value_options"][0]["code"],
                  "evidence": [{"code": r["code"], "photos": [1, 2], "cue": "seen from below", "confidence": "uncertain"}],
                  "gaps": [{"code": "FCC00019", "why": "no ruler", "photo_needed": "the cap beside a ruler"}]}
        self.assertTrue(v.is_valid(answer), list(v.iter_errors(answer)))
        self.assertFalse(v.is_valid({**answer, "notes": "anything"}))                       # unknown top-level key
        self.assertFalse(v.is_valid({"evidence": [{"code": r["code"], "confidence": "maybe"}]}))
        self.assertFalse(v.is_valid({"gaps": [{"code": "Cap Width"}]}))
        self.assertIn("evidence", self.new_tool["description"])
        self.assertIn("gaps", self.new_tool["description"])


class ApiTests(TestCase):
    def setUp(self):
        cache.clear()

    def get(self, url):
        r = self.client.get(url)
        if r["Content-Type"].startswith("application/json"):
            self.assertEqual(r["Access-Control-Allow-Origin"], "*")
        return r

    # What already worked
    def test_addresses(self):
        r = self.get("/api/v1/characters/")
        self.assertEqual(r.status_code, 200)
        self.assertGreater(r.json()["count"], 100)
        self.assertEqual(self.get("/api/v1/characters/FCC00082").json()["code"], "FCC00082")
        v = self.get("/api/v1/characters/FCC00082").json()["value_options"][0]["code"]
        self.assertEqual(self.get(f"/api/v1/value-options/{v}").json()["character"]["code"], "FCC00082")
        self.assertEqual(self.get("/api/v1/releases/").status_code, 200)

    def test_filters_and_errors(self):
        self.assertIn("FCC00082", [c["code"] for c in self.get("/api/v1/characters/?q=FCC00082").json()["results"]])
        self.assertTrue(all(c["part"] == "Cap" for c in self.get("/api/v1/characters/?part=Cap").json()["results"]))
        self.assertEqual(self.get("/api/v1/characters/?updated_since=2999-01-01").json()["count"], 0)
        self.assertEqual(self.get("/api/v1/characters/?updated_since=soon").status_code, 400)
        r = self.get("/api/v1/characters/FCC99999")
        self.assertEqual((r.status_code, "error" in r.json()), (404, True))

    def test_fair_use_limit(self):
        from . import api
        self.assertEqual(api.API_LIMIT_PER_MINUTE, 120)
        with mock.patch.object(api, "API_LIMIT_PER_MINUTE", 2):
            codes = [self.client.get("/api/v1/releases/").status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])

    # Task 1
    def test_robots_lets_ai_tools_read_the_api(self):
        robots = self.client.get("/robots.txt").content.decode()
        disallowed = [l.split(":", 1)[1].strip() for l in robots.splitlines() if l.lower().startswith("disallow")]
        for path in ("/api/v1/", "/api/", "/downloads/", "/api/openapi.json", "/llms.txt"):
            self.assertFalse(any(path.startswith(d) for d in disallowed if d), path)
        for url in ("/api/v1/characters/FCC00019", "/downloads/", "/api/openapi.json", "/llms.txt"):
            self.assertNotIn("X-Robots-Tag", self.client.get(url))

    # Task 5
    def test_fungus_type_includes_all_fungi(self):
        from .models import Character, FungusType
        name = FungusType.objects.order_by("name").first().name
        everyone = Character.objects.filter(fungus_type_tags__isnull=True).count()
        own = Character.objects.filter(fungus_type_tags__fungus_type__name=name).distinct().count()
        hidden_free = self.get(f"/api/v1/characters/?fungus_type={name}").json()["count"]
        only_own = self.get(f"/api/v1/characters/?fungus_type={name}&general=false").json()["count"]
        self.assertGreater(everyone, 0)
        self.assertLessEqual(only_own, own)
        self.assertGreater(hidden_free, only_own)
        self.assertEqual(self.get("/api/v1/characters/?fungus_type=Nonesuch").status_code, 400)

    # Task 6
    def test_codes_in_any_case_and_json_404s(self):
        self.assertEqual(self.get("/api/v1/characters/fcc00082").json()["code"], "FCC00082")
        v = self.get("/api/v1/characters/FCC00082").json()["value_options"][0]["code"]
        self.assertEqual(self.get(f"/api/v1/value-options/{v.lower()}").json()["code"], v)
        r = self.client.get("/id/fcc00082")
        self.assertEqual((r.status_code, r["Location"]), (301, "/id/FCC00082"))
        for url in ("/api/v1/nonsense", "/api/nonsense/deeper", "/api/v2/characters/"):
            r = self.get(url)
            self.assertEqual(r.status_code, 404, url)
            self.assertIn("error", r.json())
        self.assertEqual(self.client.get("/api/v1/characters")["Location"], "/api/v1/characters/")

    # Task 7
    def test_openapi_and_llms_txt(self):
        from openapi_spec_validator import validate
        r = self.get("/api/openapi.json")
        self.assertEqual(r.status_code, 200)
        validate(r.json())
        self.assertEqual(set(r.json()["paths"]), {"/api/v1/characters/", "/api/v1/characters/{code}",
                                                  "/api/v1/value-options/{code}", "/api/v1/releases/"})
        self.assertContains(self.client.get("/api/"), "/api/openapi.json")
        r = self.client.get("/llms.txt")
        self.assertEqual(r.status_code, 200)
        for text in ("https://fungalcharacters.org/api/", "openapi.json", "CC0", "cite as"):
            self.assertIn(text, r.content.decode())

    def test_llms_txt_lists_the_three_tool_files(self):
        import datetime
        from .models import Release
        Release.objects.create(version="1.5.0", released_at=datetime.date(2026, 12, 4))
        with mock.patch("characters.views.release_files", return_value={
                f"fungal_characters_v1.5.0_{k}.json": None for k in ("schema", "photo_tool", "photo_tool_openai")}):
            text = self.client.get("/llms.txt").content.decode()
        for k in ("schema", "photo_tool", "photo_tool_openai"):
            self.assertIn(f"/downloads/1.5.0/fungal_characters_v1.5.0_{k}.json", text)

    def test_using_the_tool_note(self):
        import datetime
        from .models import Release
        Release.objects.create(version="1.4.0", released_at=datetime.date(2026, 12, 1))
        self.assertNotContains(self.client.get("/api/"), "Using the tool")        # no OpenAI file before 1.6.0
        with mock.patch("characters.views.ai_files", return_value={
                "schema": "fungal_characters_v1.4.0_schema.json", "tool": "fungal_characters_v1.4.0_photo_tool.json",
                "openai": "fungal_characters_v1.4.0_photo_tool_openai.json"}):
            for url in ("/api/", "/downloads/"):
                r = self.client.get(url)
                self.assertContains(r, "Using the tool")
                self.assertContains(r, "parametersJsonSchema")
                self.assertContains(r, "_photo_tool_openai.json")


def _photo_blocks(n=4):
    files = sorted(PHOTOS.glob("*.jpg"))[:n]
    return [base64.standard_b64encode(p.read_bytes()).decode() for p in files]


def _live_tool():
    doc = _next_release(release_doc("1.5.0"))
    return build_photo_tool(doc, release_access(doc))


class LiveTests(TestCase):
    """Optional: a real model fills in the tool from the CC0 example photos; the answer must validate."""

    @unittest.skipUnless(os.path.exists(ANTHROPIC_KEY_FILE) and PHOTOS.is_dir(), "no Anthropic key or photos")
    def test_claude(self):
        import anthropic
        tool = _live_tool()
        with open(ANTHROPIC_KEY_FILE, encoding="utf-8") as f:
            client = anthropic.Anthropic(api_key=f.read().strip())
        content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": d}}
                   for d in _photo_blocks()] + [{"type": "text", "text": f"Use the {tool['name']} tool to record what "
                                                                          "these photos of one fungus show."}]
        # Current Claude models refuse a forced tool_choice ("tool"/"any"): ask for the tool instead (2026-12-05).
        msg = client.messages.create(model=MODEL, max_tokens=16000, tools=[tool], tool_choice={"type": "auto"},
                                     messages=[{"role": "user", "content": content}])
        self.assertEqual(msg.stop_reason, "tool_use")
        answer = next(b.input for b in msg.content if b.type == "tool_use")
        v = Draft202012Validator(tool["input_schema"])
        self.assertTrue(v.is_valid(answer), [e.message for e in v.iter_errors(answer)][:5])

    @unittest.skipUnless(os.environ.get("OPENAI_API_KEY") and PHOTOS.is_dir(), "no OpenAI key or photos")
    def test_openai(self):
        import urllib.request
        tool = build_openai_tool(_next_release(release_doc("1.5.0")), release_access(release_doc("1.5.0")))
        content = [{"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{d}"}} for d in _photo_blocks()]
        body = {"model": os.environ.get("OPENAI_MODEL", "gpt-4o"), "tools": [tool],
                "tool_choice": {"type": "function", "function": {"name": tool["function"]["name"]}},
                "messages": [{"role": "user", "content": content + [
                    {"type": "text", "text": "Record what these photos of one fungus show."}]}]}
        req = urllib.request.Request("https://api.openai.com/v1/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}",
                                              "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as r:
            reply = json.load(r)
        answer = json.loads(reply["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"])
        v = Draft202012Validator(tool["function"]["parameters"])
        self.assertTrue(v.is_valid(answer), [e.message for e in v.iter_errors(answer)][:5])


class FindableTests(TestCase):
    """Search engines and AI assistants can tell from the pages that the API and AI files exist (Will, 2026-12-06)."""

    def test_home_names_the_api(self):
        html = self.client.get("/").content.decode()
        self.assertIn('"@type":"WebAPI"', html)
        self.assertIn('href="/api/"', html)
        self.assertIn('rel="service-desc"', html)
        self.assertIn("a free API", html)

    def test_api_page_description(self):
        html = self.client.get("/api/").content.decode()
        self.assertIn('<meta name="description" content="Free read-only API', html)


class PhoneReviewTests(TestCase):
    """Fixes from the phone review of 2026-12-06."""

    def test_sort_name_ignores_greek_prefix(self):
        from characters.views import _sort_name
        self.assertEqual(_sort_name("α-Amanitin"), "amanitin")
        self.assertEqual(_sort_name("Cap Width"), "cap width")

    def test_stems(self):
        from characters.views import _stems
        self.assertEqual(_stems("gills attached"), ["gill", "attach"])
        self.assertEqual(_stems("gill attachment"), ["gill", "attach"])

    def test_notice_has_a_short_form_for_phones(self):
        html = self.client.get("/id/FCC00019").content.decode()
        self.assertIn('class="plea-short"', html)
        self.assertIn('data-close="Close menu"', html)


class CameFromTests(TestCase):
    """The Accessibility and Feedback links pass on where the visitor came from without nesting (2026-12-06)."""

    def test_no_nesting(self):
        html = self.client.get("/accessibility/?from=/id/FCC00019").content.decode()
        self.assertIn('href="/accessibility/?from=/id/FCC00019"', html)
        self.assertNotIn("from=/accessibility/%3F", html)

    def test_outside_or_long_addresses_dropped(self):
        for bad in ("https://example.com/", "//example.com/", "/" + "a" * 400):
            html = self.client.get("/accessibility/", {"from": bad}).content.decode()
            self.assertIn('href="/accessibility/" rel="nofollow"', html)


class FeedbackSpamTests(TestCase):
    """Sales and robot messages stay out of the admin's feedback list (Will, 2026-12-06)."""
    SAMPLES = [
        "I'm reaching out on behalf of Ajamco W.L.L Co. to explore potential investment, financing, and strategic "
        "partnership opportunities. Submit your pitch deck, executive summary, or business plan for our review.",
        "I've been researching your industry and found your website. I noticed a few issues that may be hindering your "
        "potential ranking on Google. I've compiled a multi-page analysis of your website. Is there a good time for "
        "you to talk next week?",
        "Want to start targeted traffic on all AI-powered search platforms? Expert help like: SEO, Google Ads, "
        "Meta / Social Ads. Just reply with your specific needs, contact number, and a suitable time to talk to you.",
    ]
    REAL = ["The definition of Gill Attachment should mention adnexed gills.",
            "Cap Width says mm but the example gives cm. Also the Habitat options read like questions.",
            "Great site! Could you add a search by Latin name? I use it for my club's survey of a forest."]

    def setUp(self):
        cache.clear()

    def send(self, note, **extra):
        from django.core import signing
        from characters.views import FEEDBACK_SALT
        loaded = signing.dumps(int(__import__("time").time()) - 60, salt=FEEDBACK_SALT)
        return self.client.post("/feedback/", {"note": note, "page": "/", "loaded": loaded, **extra})

    def test_sales_filed_as_resolved(self):
        from characters.models import ReviewRequest
        for note in self.SAMPLES:
            cache.clear()
            self.send(note)
        self.assertEqual(ReviewRequest.objects.filter(resolved=True, resolved_note__startswith="Filtered").count(), 3)

    def test_real_feedback_reaches_admin(self):
        from characters.models import ReviewRequest
        for note in self.REAL:
            cache.clear()
            self.send(note)
        self.assertEqual(ReviewRequest.objects.filter(resolved=False).count(), 3)

    def test_robots_dropped(self):
        from django.core import signing
        from characters.models import ReviewRequest
        from characters.views import FEEDBACK_SALT
        self.send(self.REAL[0], website="http://spam.example")
        fast = signing.dumps(int(__import__("time").time()), salt=FEEDBACK_SALT)
        self.client.post("/feedback/", {"note": self.REAL[0], "loaded": fast})
        self.assertEqual(ReviewRequest.objects.count(), 0)


class NoNestedReturnAddressTests(TestCase):
    """Sign in and the names switch do not nest return addresses either (crawler loops, 2026-12-28)."""

    def test_bounded(self):
        for url in ("/accounts/login/?next=/id/FCC00019", "/names/english/?next=/id/FCC00019",
                    "/accessibility/?from=/accounts/signup/%3Fnext%3D/id/FCC00019"):
            import re
            html = self.client.get(url, follow=True).content.decode()
            links = " ".join(re.findall(r'href="([^"]*)"', html))
            self.assertNotIn("%3Fnext%3D", links, url)
            self.assertNotIn("next=/accounts/", links, url)


    def test_nested_addresses_redirect_to_plain(self):
        r = self.client.get("/accounts/login/?next=/accounts/login/%3Fnext%3D/names/english/%253Fnext%253D/id/FCC00019")
        self.assertEqual((r.status_code, r["Location"]), (301, "/accounts/login/?next=/id/FCC00019"))
        r = self.client.get("/accounts/signup/?next=%2Faccounts%2Flogin%2F%3Fnext%3D%2Fid%2FFCC00019")
        self.assertEqual(r["Location"], "/accounts/signup/?next=/id/FCC00019")
        # A plain return address to an account page still works
        self.assertEqual(self.client.get("/accounts/login/?next=/accounts/email/").status_code, 200)


class SearchIndexSpamTests(TestCase):
    def test_search_index_offers_filtered(self):
        from characters.views import SALES
        for note in ("Register fungalcharacters.org in Google's Search Index so it can appear in online search results",
                     "Submit fungalcharacters.org in Google's Search Index to be visible in Google search results!"):
            self.assertTrue(SALES.search(note))
        self.assertFalse(SALES.search("The search results for gill attachment miss Adnexed."))
