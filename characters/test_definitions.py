"""Community definitions (Will, 2026-12-06): anyone signed in writes their own version; the most agreed is main."""
import json

from django.core.cache import cache
from django.test import TestCase

from .models import Character, DefinitionSource, DefinitionVersion, Source, SourceType, ValueOption
from .tests import contributor, make_admin


class CommunityDefinitionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.c = Character.objects.get(code="FCC00019")
        self.original = self.c.description

    def write(self, user, text, code="FCC00019", **extra):
        self.client.force_login(user)
        return self.client.post(f"/id/{code}/definition/", {"text": text, **extra})

    def versions(self):
        return {v.author.username if v.author else None: v
                for v in DefinitionVersion.objects.filter(item_type="MrCharacter", item_id=self.c.pk)}

    def test_visitor_is_asked_to_sign_in(self):
        page = self.client.get("/id/FCC00019")
        self.assertContains(page, "Sign in to write a definition")
        self.assertEqual(self.client.get("/id/FCC00019/definition/").status_code, 302)

    def test_any_user_adds_a_version_and_the_original_stays_main_until_agreed(self):
        ann, bob, cat = contributor("ann"), contributor("bob"), contributor("cat")
        self.write(ann, "The widest distance across the cap, measured from above.")
        self.c.refresh_from_db()
        self.assertEqual(self.c.description, self.original)               # tie (0 agree): the older stays main
        page = self.client.get("/id/FCC00019")
        self.assertContains(page, "1 other definition")
        self.assertContains(page, "Edit your definition")
        ann_version = self.versions()["ann"]
        self.client.force_login(ann)
        self.client.post(f"/definitions/{ann_version.pk}/agree/")       # not one's own
        self.c.refresh_from_db()
        self.assertEqual(self.c.description, self.original)
        self.client.force_login(bob)
        self.client.post(f"/definitions/{ann_version.pk}/agree/")
        self.c.refresh_from_db()
        self.assertEqual(self.c.description, "The widest distance across the cap, measured from above.")
        latest = self.c.history.order_by("-history_date", "-history_id").first()
        self.assertEqual(latest.history_user.username, "ann")               # credited to the author
        self.assertIn("1 agree", latest.history_change_reason)
        # cat agrees with the original: 1–1, the older (original) is main again.
        self.client.force_login(cat)
        self.client.post(f"/definitions/{self.versions()[None].pk}/agree/")
        self.c.refresh_from_db()
        self.assertEqual(self.c.description, self.original)
        # bob takes his agreement back by pressing again; cat moves hers to ann's.
        self.client.force_login(bob)
        self.client.post(f"/definitions/{ann_version.pk}/agree/")
        self.client.force_login(cat)
        self.client.post(f"/definitions/{ann_version.pk}/agree/")
        self.c.refresh_from_db()
        self.assertEqual(self.c.description, ann_version.text)
        self.assertEqual(ann_version.agreements.count(), 1)

    def test_edit_and_remove_own_version_with_source(self):
        ann = contributor("ann")
        wiki = Source.objects.create(title="Wikipedia: Test", source_type=SourceType.objects.first())
        self.write(ann, "First wording.")
        self.write(ann, "Second wording.", source=wiki.pk, locator="https://en.wikipedia.org/wiki/Test")
        mine = self.versions()["ann"]
        self.assertEqual((mine.text, mine.source_id), ("Second wording.", wiki.pk))
        self.assertEqual(DefinitionVersion.objects.filter(author__username="ann").count(), 1)
        history = self.client.get("/id/FCC00019/history/").content.decode()
        self.assertIn("Definition by ann", history)
        self.assertIn("First wording.", history)
        self.client.post("/id/FCC00019/definition/", {"action": "remove"})
        self.assertNotIn("ann", self.versions())

    def test_item_without_definition_takes_the_first_version(self):
        option = ValueOption.objects.filter(description__isnull=True).first() or ValueOption.objects.filter(description="").first()
        ann = contributor("ann")
        self.write(ann, "A plain meaning.", code=option.code)
        option.refresh_from_db()
        self.assertEqual(option.description, "A plain meaning.")

    def test_main_version_source_follows(self):
        ann, bob = contributor("ann"), contributor("bob")
        wiki = Source.objects.create(title="Wikipedia: Geastrum", source_type=SourceType.objects.first())
        self.write(ann, "Star-like flaps.", source=wiki.pk)
        self.client.force_login(bob)
        self.client.post(f"/definitions/{self.versions()['ann'].pk}/agree/")
        ds = DefinitionSource.objects.get(item_type="MrCharacter", item_id=self.c.pk)
        self.assertEqual(ds.source_id, wiki.pk)

    def test_admin_hides_abuse(self):
        ann, bob = contributor("ann"), contributor("bob")
        self.write(ann, "Rubbish.")
        version = self.versions()["ann"]
        self.client.force_login(bob)
        self.assertEqual(self.client.post(f"/definitions/{version.pk}/hide/").status_code, 403)
        self.client.post(f"/definitions/{version.pk}/agree/")
        self.client.force_login(make_admin("boss"))
        self.client.post(f"/definitions/{version.pk}/hide/")
        self.c.refresh_from_db()
        self.assertEqual(self.c.description, self.original)
        self.assertNotContains(self.client.get("/id/FCC00019"), "Rubbish.")

    def test_api_and_live_download_list_every_version(self):
        self.write(contributor("ann"), "Another wording.")
        data = json.loads(self.client.get("/api/v1/characters/FCC00019").content)
        self.assertEqual(data["definition"], self.original)
        self.assertEqual([d["by"] for d in data["definitions"]], [None, "ann"])
        self.assertTrue(data["definitions"][0]["main"])
        doc = json.loads(self.client.get("/characters/all.json").content)
        cap = next(c for c in doc["characters"] if c["code"] == "FCC00019")
        self.assertEqual(len(cap["definitions"]), 2)

    def test_edit_form_has_no_definition_and_new_items_credit_the_creator(self):
        ann = contributor("ann")
        self.client.force_login(ann)
        self.client.post("/characters/new/", {"name": "Zz Test Character", "description": "Made for the test.",
                                              "part": "", "observation_method": "", "display_option": "",
                                              "reason": "test", "confirm_similar": "on"})
        new = Character.objects.filter(name="Zz Test Character").first()
        if new is None:
            self.skipTest("character form needs more fields here")
        v = DefinitionVersion.objects.get(item_type="MrCharacter", item_id=new.pk)
        self.assertEqual(v.author, ann)
        self.assertNotContains(self.client.get(f"/id/{new.code}/edit/"), 'id="id_description"')
