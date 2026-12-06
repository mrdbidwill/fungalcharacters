"""Tests run against a database built by the migrations, which load release 1.0.0."""
from django.contrib.auth import get_user_model
import io

from django.test import TestCase, override_settings
from django.urls import reverse

from .models import (
    Consent, CHARACTER_TYPE, Character, CharacterFungusType, CodeCounter, DisplayOption, ItemMeta, Label,
    Source, ValueOption,
)

User = get_user_model()


def make_admin(username="will"):
    """A superuser with two-factor sign-in on (the site requires it for the admin)."""
    from allauth.mfa.totp.internal.auth import TOTP, generate_totp_secret
    admin = User.objects.create_superuser(username, email=f"{username}@example.org", password="pw-admin-123")
    TOTP.activate(admin, generate_totp_secret())
    Consent.record(admin)
    return admin


def contributor(username):
    """A user who has agreed to the contribution terms."""
    u = User.objects.create_user(username, email=f"{username}@example.org", password=f"pw-{username}-123")
    Consent.record(u)
    return u


def label(c, label_type):
    return Label.objects.filter(labelable_type=CHARACTER_TYPE, labelable_id=c.pk, label_type=label_type,
                                language="en").values_list("text", flat=True).first()


class ReleaseDataTests(TestCase):
    def test_release_loaded_by_migration(self):
        self.assertEqual(Character.objects.count(), 747)
        self.assertEqual(ValueOption.objects.count(), 590)
        self.assertEqual(Label.objects.count(), 2681)
        self.assertEqual(CharacterFungusType.objects.count(), 194)
        self.assertEqual(CodeCounter.objects.get(prefix="FCC").last_number, 747)
        self.assertEqual(CodeCounter.objects.get(prefix="FCV").last_number, 590)

    def test_list_shows_all_characters(self):
        self.assertContains(self.client.get(reverse("characters:list")), "Showing 1–50 of 747 characters")

    def test_gill_attachment_has_16_value_options(self):
        r = self.client.get("/id/FCC00082")
        self.assertContains(r, "<h1>Gill Attachment</h1>", html=True)
        self.assertContains(r, "Value options (16)")

    def test_cap_width_scientific_name_and_credit(self):
        r = self.client.get("/id/FCC00019")
        self.assertContains(r, "Pileus Width")
        self.assertContains(r, "CC0 1.0")
        self.assertContains(r, "Please cite as: Fungal Characters, release 1.0.0, https://fungalcharacters.org/")

    def test_value_code_redirects_to_its_character(self):
        v = ValueOption.objects.get(code="FCV00001")
        self.assertRedirects(self.client.get("/id/FCV00001"), f"/id/{v.character.code}#FCV00001")

    def test_scientific_names_toggle(self):
        self.client.get(reverse("characters:set_name_mode", args=["scientific"]))
        self.assertContains(self.client.get("/id/FCC00019"), "<h1>Pileus Width</h1>", html=True)


class EditingRulesTests(TestCase):
    def setUp(self):
        self.admin = make_admin()
        self.alice = contributor("alice")
        self.bob = contributor("bob")
        self.cap_width = Character.objects.get(code="FCC00019")

    def login(self, user):
        self.client.force_login(user)

    def post_character(self, **data):
        return self.client.post(reverse("characters:create"), {"name": "", **data})

    def test_anonymous_can_read_but_not_create(self):
        r = self.client.get(reverse("characters:create"))
        self.assertRedirects(r, reverse("account_login") + "?next=" + reverse("characters:create"))

    def test_new_character_gets_next_code_labels_and_history(self):
        self.login(self.alice)
        r = self.post_character(name="Stem Zone Test", name_scientific="Stipes Zona Test",
                                description="A test.", unit="mm", reason="testing")
        c = Character.objects.get(name="Stem Zone Test")
        self.assertEqual(c.code, "FCC00748")
        self.assertRedirects(r, "/id/FCC00748")
        self.assertEqual(label(c, "name"), "Stem Zone Test")
        self.assertEqual(label(c, "scientific_name"), "Stipes Zona Test")
        self.assertEqual(label(c, "definition"), "A test.")
        self.assertEqual(c.props, {"name_scientific": "Stipes Zona Test", "unit": "mm"})
        self.assertEqual(ItemMeta.objects.get(item_type=CHARACTER_TYPE, item_id=c.pk).created_by, self.alice)
        h = c.history.get()
        self.assertEqual((h.history_user, h.history_change_reason), (self.alice, "testing"))

    def test_codes_never_reused(self):
        self.login(self.alice)
        self.post_character(name="First Test Character")
        first = Character.objects.get(name="First Test Character")
        self.client.post(reverse("characters:delete", args=[first.code]))
        self.assertEqual(self.client.get(f"/id/{first.code}").status_code, 410)  # retired
        self.post_character(name="Second Test Character")
        second = Character.objects.get(name="Second Test Character")
        self.assertGreater(second.code, first.code)

    def test_exact_and_near_exact_duplicates_blocked(self):
        self.login(self.alice)
        for name in ["Cap Width", "cap width", " CAP-WIDTH "]:
            self.assertContains(self.post_character(name=name), "Already exists", msg_prefix=name)

    def test_similar_name_needs_confirmation(self):
        self.login(self.alice)
        self.assertContains(self.post_character(name="Cap Widths"), "Similar names already exist")
        self.assertFalse(Character.objects.filter(name="Cap Widths").exists())
        self.post_character(name="Cap Widths", confirm_similar="on")
        self.assertTrue(Character.objects.filter(name="Cap Widths").exists())

    def test_release_items_editable_only_by_admin(self):
        self.login(self.alice)
        self.assertEqual(self.client.get(reverse("characters:edit", args=["FCC00019"])).status_code, 403)
        self.login(self.admin)
        r = self.client.post(reverse("characters:edit", args=["FCC00019"]), {
            "name": "Cap Width", "name_scientific": "Pileus Latitudo", "unit": "mm",
            "part": self.cap_width.part_id, "reason": "admin review"})
        self.assertRedirects(r, "/id/FCC00019")
        c = Character.objects.get(code="FCC00019")
        self.assertEqual(label(c, "scientific_name"), "Pileus Latitudo")
        self.assertEqual(c.props["name_scientific"], "Pileus Latitudo")
        self.assertEqual(c.props["xde_lines"], [13])  # other properties kept
        r = self.client.get(reverse("characters:history_by_code", args=["FCC00019"]))
        self.assertContains(r, "Pileus Width")
        self.assertContains(r, "Pileus Latitudo")
        self.assertContains(r, "admin review")

    def test_applies_to_tags_saved(self):
        self.login(self.alice)
        tagged = CharacterFungusType.objects.values_list("fungus_type_id", flat=True).first()
        self.post_character(name="Tag Test Character", applies_to=[tagged])
        c = Character.objects.get(name="Tag Test Character")
        self.assertEqual(list(c.applies_to.values_list("pk", flat=True)), [tagged])

    def test_others_add_values_then_creator_cannot_delete(self):
        self.login(self.alice)
        self.post_character(name="Shared Test Character")
        c = Character.objects.get(name="Shared Test Character")
        self.login(self.bob)
        self.client.post(reverse("characters:value_create", args=[c.code]), {"name": "Thin"})
        v = ValueOption.objects.get(character=c, name="Thin")
        self.assertEqual(v.code, "FCV00591")
        self.login(self.alice)
        self.assertEqual(self.client.get(reverse("characters:edit", args=[v.code])).status_code, 403)
        self.assertContains(self.client.post(reverse("characters:delete", args=[c.code])), "cannot be deleted")

    def test_admin_deletes_release_character_with_values_and_labels(self):
        c = Character.objects.get(code="FCC00082")
        value_ids = list(c.value_options.values_list("pk", flat=True))
        self.login(self.admin)
        r = self.client.post(reverse("characters:delete", args=["FCC00082"]), {"reason": "test"})
        self.assertRedirects(r, reverse("characters:list"))
        self.assertFalse(Character.objects.filter(code="FCC00082").exists())
        self.assertFalse(ValueOption.objects.filter(pk__in=value_ids).exists())
        self.assertFalse(Label.objects.filter(labelable_type=CHARACTER_TYPE, labelable_id=c.pk).exists())
        self.assertFalse(Label.objects.filter(labelable_type="LookupItem", labelable_id__in=value_ids).exists())

    def test_value_type_in_use_cannot_be_deleted(self):
        self.login(self.admin)
        vt = DisplayOption.objects.get(name="radio")
        self.assertContains(self.client.post(reverse("characters:value_type_delete", args=[vt.pk])), "use this value type")

    def test_source_duplicate_title_blocked(self):
        self.login(self.alice)
        title = Source.objects.exclude(title="").first().title
        self.assertContains(self.client.post(reverse("characters:source_create"), {"title": title.upper()}), "Already exists")

    def test_admin_hides_item(self):
        # A character not from the original XDE / nolo_mode list (those stay visible, Will 2026-12-01).
        from .models import from_original_list
        item = next(c for c in Character.objects.select_related("source").order_by("pk") if not from_original_list(c))
        self.login(self.admin)
        self.client.post(reverse("characters:toggle_hidden", args=["character", item.pk]))
        self.client.logout()
        self.assertEqual(self.client.get(f"/id/{item.code}").status_code, 404)
        self.assertRedirects(self.client.get(reverse("characters:list") + "?set=all&q=" + item.code), f"/id/{item.code}",
                             target_status_code=404)   # a code opens its page, which is hidden
        self.login(self.alice)
        self.assertEqual(self.client.get(f"/id/{item.code}").status_code, 404)
        self.login(self.admin)
        self.assertEqual(self.client.get(f"/id/{item.code}").status_code, 200)

    def test_pages_load(self):
        self.login(self.alice)
        for name in ["list", "value_type_list", "source_list", "recent_changes", "create", "value_type_create", "source_create"]:
            self.assertEqual(self.client.get(reverse(f"characters:{name}")).status_code, 200, name)


class SitePagesTests(TestCase):
    def test_home_explains_site_and_links(self):
        r = self.client.get("/")
        self.assertContains(r, "publicly maintained")
        self.assertContains(r, "747 characters")
        self.assertContains(r, "Where people disagree")
        self.assertContains(r, "No advice about consumption")
        self.assertContains(r, 'href="/characters/"')

    def test_characters_list_moved_and_menu_marks_current_page(self):
        r = self.client.get("/characters/")
        self.assertContains(r, "Showing 1–50 of 747 characters")
        self.assertContains(r, '<a href="/characters/" aria-current="page">Characters</a>', html=True)

    def test_thanks_page(self):
        r = self.client.get("/thanks/")
        self.assertContains(r, "<h1>Thanks!</h1>", html=True)
        self.assertContains(r, '<strong class="thanks-name">Gastón Guzmán</strong> (1932–2016)')
        self.assertEqual(r.content.decode().count("<strong>nolo_mode</strong>"), 5)

    def test_downloads_list_and_serve_release_files(self):
        r = self.client.get("/downloads/")
        self.assertContains(r, "Release 1.0.0")
        self.assertContains(r, "fungal_characters_v1.0.0.xlsx")
        self.assertContains(r, "csv/characters_flat.csv")
        f = self.client.get("/downloads/1.0.0/csv/characters_flat.csv")
        self.assertEqual(f.status_code, 200)
        self.assertIn("attachment", f["Content-Disposition"])
        self.assertIn(b"FCC00019", b"".join(f.streaming_content))

    def test_downloads_reject_other_paths(self):
        for bad in ["/downloads/1.0.0/../../../config/settings.py", "/downloads/1.0.0/nothing.txt", "/downloads/9.9.9/README.md"]:
            self.assertEqual(self.client.get(bad).status_code, 404, bad)

    def test_theme_assets_linked(self):
        r = self.client.get("/")
        for asset in ["site.css", "favicon.ico", "favicon.svg", "apple-touch-icon.png"]:
            self.assertContains(r, asset)
        self.assertContains(r, 'class="skip" href="#main"')


class CoreOrderHistoryTests(TestCase):
    def test_removed_core_order_entry_appears_in_history(self):
        from .forms import ensure_history_baseline
        from .models import CoreSequence
        admin = make_admin()
        seq = CoreSequence.objects.filter(character__code="FCC00082").order_by("-sequence").first()
        ensure_history_baseline(seq)
        seq._history_user = admin
        seq._change_reason = "kept the lower number"
        n = seq.sequence
        seq.delete()
        r = self.client.get(reverse("characters:history_by_code", args=["FCC00082"]))
        self.assertContains(r, f"Boletes #{n} removed")
        self.assertContains(r, "kept the lower number")


class AccountTests(TestCase):
    """Sign-up with email verification, password reset by email, two-factor rules, account page."""

    def signup(self, username="carol", email="carol@example.org"):
        return self.client.post(reverse("account_signup"), {
            "username": username, "email": email,
            "password1": "a-long-pass-987", "password2": "a-long-pass-987", "agree": "on"})

    def test_signup_requires_email_verification(self):
        from django.core import mail
        r = self.signup()
        self.assertEqual(r.status_code, 302)
        user = User.objects.get(username="carol")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("carol@example.org", mail.outbox[0].to)
        self.assertTrue(mail.outbox[0].subject.startswith("[Fungal Characters]"))
        # Not signed in until the email is confirmed.
        self.assertFalse(self.client.get(reverse("characters:account")).wsgi_request.user.is_authenticated)
        import re
        link = re.search(r"https?://[^/]+(/accounts/confirm-email/[^\s]+)", mail.outbox[0].body).group(1)
        self.client.post(link)
        from allauth.account.models import EmailAddress
        self.assertTrue(EmailAddress.objects.get(user=user).verified)
        r = self.client.get(reverse("characters:account"))
        self.assertContains(r, "<h1>carol</h1>", html=True)

    def test_signup_rejects_case_variant_username_and_duplicate_email(self):
        User.objects.create_user("alice", email="alice@example.org", password="pw-alice-123")
        from allauth.account.models import EmailAddress
        EmailAddress.objects.create(user=User.objects.get(username="alice"), email="alice@example.org", verified=True, primary=True)
        r = self.signup(username="ALICE", email="other@example.org")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(username="ALICE").exists())

    def test_password_reset_sends_email(self):
        from django.core import mail
        from allauth.account.models import EmailAddress
        u = User.objects.create_user("dave", email="dave@example.org", password="pw-dave-12345")
        EmailAddress.objects.create(user=u, email="dave@example.org", verified=True, primary=True)
        self.client.post(reverse("account_reset_password"), {"email": "dave@example.org"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/accounts/password/reset/key/", mail.outbox[0].body)

    def test_admin_without_two_factor_is_sent_to_set_it_up(self):
        admin = User.objects.create_superuser("boss", email="boss@example.org", password="pw-admin-123")
        self.client.force_login(admin)
        self.assertRedirects(self.client.get("/characters/"), reverse("mfa_activate_totp"), fetch_redirect_response=False)
        # Setting it up first asks for the password again (allauth safeguard); no redirect loop.
        r = self.client.get(reverse("mfa_activate_totp"), follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.wsgi_request.path.startswith("/accounts/"))

    def test_admin_with_two_factor_can_work(self):
        self.client.force_login(make_admin())
        self.assertEqual(self.client.get("/characters/").status_code, 200)
        self.assertEqual(self.client.get("/admin/").status_code, 200)

    def test_admin_login_page_uses_site_sign_in(self):
        r = self.client.get("/admin/login/")
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("account_login"), r["Location"])

    def test_username_in_menu_links_to_account_page_listing_contributions(self):
        u = contributor("erin")
        self.client.force_login(u)
        self.client.post(reverse("characters:create"), {"name": "Erin Test Character"})
        r = self.client.get("/")
        self.assertContains(r, '<a href="/account/" title="Your account"><strong>erin</strong></a>', html=True)
        r = self.client.get(reverse("characters:account"))
        self.assertContains(r, "Erin Test Character")
        self.assertContains(r, "Two-factor sign-in")
        for name in ["account_email", "account_change_password", "mfa_index", "usersessions_list"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)


class DisclaimerTests(TestCase):
    """Shared disclaimer: bottom of every page only (Will, 2026-11-28 and 2026-11-29). Not beside
    items about eating, using or handling fungi."""

    LEAD = "<strong>No advice about consumption.</strong>"

    def test_bottom_of_every_page_only(self):
        for url in ["/", "/characters/", "/id/FCC00019", "/thanks/", "/downloads/", "/sources/", "/value-types/",
                    "/changes/", "/accounts/login/", "/accounts/signup/", "/no-such-page/"]:
            body = self.client.get(url).content.decode()
            opening = '<main id="main" class="wrap">'
            main = body[body.index(opening) + len(opening):body.index('</main>')].strip()
            self.assertEqual(body.count('<p class="disclaimer foot">'), 1, url)
            last = main.rsplit('<p class="disclaimer foot">', 1)[1]
            self.assertTrue(last.startswith(self.LEAD) and last.rstrip().endswith('</p>') and last.count('<') == 3, url)  # last thing

    def test_no_note_anywhere_but_the_bottom(self):
        toxic = Character.objects.get(code="FCC00014")
        taste = Character.objects.get(code="FCC00285")
        for url in [toxic.get_absolute_url(), taste.get_absolute_url(), "/sources/"]:
            body = self.client.get(url).content.decode()
            self.assertEqual(body.count('class="disclaimer'), 1, url)


class LanguageTests(TestCase):
    """Interface language choice and translating the character data (docs/I18N_PLAN.md)."""

    def setUp(self):
        self.alice = contributor("alice")
        self.bob = contributor("bob")

    def test_unpublished_language_is_not_picked_from_the_browser(self):
        r = self.client.get("/", HTTP_ACCEPT_LANGUAGE="es")
        self.assertContains(r, '<html lang="en"')

    def test_visitor_can_preview_a_language_being_translated(self):
        self.client.post(reverse("set_language"), {"language": "es", "next": "/"})
        self.assertContains(self.client.get("/"), '<html lang="es"')

    def test_published_language_is_picked_from_the_browser(self):
        from django.test import override_settings
        with override_settings(PUBLISHED_LANGUAGES=["en", "es"]):
            self.assertContains(self.client.get("/", HTTP_ACCEPT_LANGUAGE="es-MX,es;q=0.9"), '<html lang="es"')

    def test_languages_page_lists_progress_and_previews(self):
        r = self.client.get(reverse("characters:languages"))
        for name in ["Español", "ไทย", "Português (Brasil)", "Français"]:
            self.assertContains(r, name)
        self.assertContains(r, "/747)")
        self.assertContains(r, 'name="language" value="th"')

    def translate_cap_width(self, user, name, definition=""):
        self.client.force_login(user)
        c = Character.objects.get(code="FCC00019")
        return self.client.post(reverse("characters:translate", args=["FCC00019"]), {
            "lang": "es", f"MrCharacter-{c.pk}-name": name, f"MrCharacter-{c.pk}-definition": definition,
            "reason": "traducción", "then": "stay"})

    def test_translating_a_character(self):
        r = self.translate_cap_width(self.alice, "Anchura del sombrero", "Diámetro del píleo")
        self.assertEqual(r.status_code, 302)
        c = Character.objects.get(code="FCC00019")
        label = Label.objects.get(labelable_type="MrCharacter", labelable_id=c.pk, language="es", label_type="name")
        self.assertEqual(label.text, "Anchura del sombrero")
        self.assertEqual(ItemMeta.objects.get(item_type="Label", item_id=label.pk).created_by, self.alice)
        self.assertEqual(label.history.first().history_user, self.alice)
        # Shown to Spanish readers, with the English name kept below.
        self.client.post(reverse("set_language"), {"language": "es", "next": "/"})
        r = self.client.get("/id/FCC00019")
        self.assertContains(r, "<h1>Anchura del sombrero</h1>", html=True)
        self.assertContains(r, '<p class="tagline" lang="en">Cap Width</p>', html=True)
        # Not shown in English.
        self.client.post(reverse("set_language"), {"language": "en", "next": "/"})
        self.assertContains(self.client.get("/id/FCC00019"), "<h1>Cap Width</h1>", html=True)

    def test_others_cannot_overwrite_a_translation_but_admin_can(self):
        self.translate_cap_width(self.alice, "Anchura del sombrero")
        self.translate_cap_width(self.bob, "Ancho del píleo")
        c = Character.objects.get(code="FCC00019")
        get = lambda: Label.objects.get(labelable_type="MrCharacter", labelable_id=c.pk, language="es", label_type="name").text
        self.assertEqual(get(), "Anchura del sombrero")
        self.translate_cap_width(make_admin(), "Ancho del sombrero")
        self.assertEqual(get(), "Ancho del sombrero")

    def test_next_character_to_translate(self):
        self.client.force_login(self.alice)
        r = self.client.get(reverse("characters:translate_next", args=["fr"]))
        self.assertEqual(r.status_code, 302)
        self.assertIn("/translate/?lang=fr", r["Location"])
        self.assertEqual(self.client.get(r["Location"]).status_code, 200)
        self.assertEqual(self.client.get(reverse("characters:translate_next", args=["xx"])).status_code, 404)

    def test_translation_files_cover_every_language(self):
        from django.conf import settings
        for code, _name in settings.LANGUAGES:
            if code == "en":
                continue
            d = {"pt-br": "pt_BR"}.get(code, code)
            self.assertTrue((settings.BASE_DIR / "locale" / d / "LC_MESSAGES" / "django.po").exists(), code)


class HostedPageTests(TestCase):
    """Brian Hunt's page, kept at the same path it had on mrdbid.com (characters/hosted.py)."""

    def test_page_served_unchanged_with_bar_and_disclaimer(self):
        from django.conf import settings
        r = self.client.get("/documents/lumen-granuli-praecisi/")
        self.assertEqual(r.status_code, 200)
        body = r.content
        original = (settings.BASE_DIR / "hosted" / "lumen_granuli_praecisi_v1_0" / "lumen_granuli_praecisi_v1_0.html").read_bytes()
        inner = original[original.index(b">", original.index(b"<body")) + 1:original.rindex(b"</body")]
        self.assertIn(inner, body)                                  # author's content byte for byte
        self.assertEqual(body.count(b"No advice about consumption."), 1)  # bottom only
        self.assertGreater(body.index(b"No advice about consumption."), body.index(inner))

    def test_images_and_safety(self):
        self.assertEqual(self.client.get("/documents/lumen-granuli-praecisi/images_web/parts.jpg").status_code, 200)
        self.assertEqual(self.client.get("/documents/lumen-granuli-praecisi/images_web/missing.jpg").status_code, 404)
        self.assertEqual(self.client.get("/documents/lumen-granuli-praecisi/images_web/settings.py").status_code, 404)
        self.assertEqual(self.client.get("/documents/other/").status_code, 404)

    def test_thanks_card_links_to_page(self):
        r = self.client.get("/thanks/")
        self.assertContains(r, 'href="/documents/lumen-granuli-praecisi/"')
        self.assertContains(r, "Brian Hunt")


def recently_signed_in(client, user):
    """Mark the session as having just confirmed the password again (allauth requires it before deleting an account)."""
    import time
    session = client.session
    session["account_authentication_methods"] = [{"method": "password", "at": time.time(), "username": user.username,
                                                   "reauthenticated": True}]
    session["account_authentication_methods_user"] = str(user.pk)
    session.save()


class ContributionsAndPrivacyTests(TestCase):
    def test_signup_requires_agreement_and_records_it(self):
        data = {"username": "fay", "email": "fay@example.org", "password1": "a-long-pass-987", "password2": "a-long-pass-987"}
        r = self.client.post(reverse("account_signup"), data)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(username="fay").exists())
        self.client.post(reverse("account_signup"), {**data, "agree": "on"})
        fay = User.objects.get(username="fay")
        self.assertTrue(Consent.has_current(fay))

    def test_existing_user_agrees_once_before_adding(self):
        u = User.objects.create_user("gus", email="gus@example.org", password="pw-gus-12345")
        self.client.force_login(u)
        r = self.client.get(reverse("characters:create"))
        self.assertRedirects(r, reverse("characters:agree") + "?next=" + reverse("characters:create"))
        self.assertContains(self.client.post(reverse("characters:agree"), {"next": "/characters/new/"}), "This field is required")
        r = self.client.post(reverse("characters:agree"), {"agree": "on", "next": "/characters/new/"})
        self.assertRedirects(r, "/characters/new/")
        self.assertEqual(self.client.get(reverse("characters:create")).status_code, 200)

    def test_privacy_page_and_links(self):
        r = self.client.get(reverse("characters:privacy"))
        self.assertContains(r, "contact@fungalcharacters.org")
        self.assertContains(r, "14 days")
        self.assertContains(self.client.get("/"), 'href="/privacy/"')

    def test_delete_account_keeps_contributions(self):
        from allauth.account.models import EmailAddress
        u = contributor("hal")
        EmailAddress.objects.create(user=u, email="hal@example.org", verified=True, primary=True)
        self.client.force_login(u)
        self.client.post(reverse("characters:create"), {"name": "Hal Test Character"})
        c = Character.objects.get(name="Hal Test Character")
        recently_signed_in(self.client, u)
        r = self.client.post(reverse("characters:delete_account"), {"confirm": "delete"})
        self.assertRedirects(r, reverse("characters:home"))
        u.refresh_from_db()
        self.assertEqual(u.username, f"former-contributor-{u.pk}")
        self.assertEqual(u.email, "")
        self.assertFalse(u.is_active or u.has_usable_password())
        self.assertFalse(EmailAddress.objects.filter(user=u).exists())
        self.assertEqual(ItemMeta.objects.get(item_type=CHARACTER_TYPE, item_id=c.pk).created_by, u)
        self.assertContains(self.client.get(c.get_absolute_url()), f"former-contributor-{u.pk}")

    def test_admin_cannot_delete_own_account_here(self):
        admin = make_admin("root2")
        self.client.force_login(admin)
        recently_signed_in(self.client, admin)
        self.client.post(reverse("characters:delete_account"), {"confirm": "delete"})
        admin.refresh_from_db()
        self.assertEqual(admin.username, "root2")


class ErrorReportTests(TestCase):
    def test_secret_fields_hidden_in_error_reports(self):
        from django.test import RequestFactory
        from .reporting import HideSecretsFilter
        req = RequestFactory().post("/accounts/password/reset/key/x/", {"password1": "hunter2", "code": "123456", "name": "Cap"})
        params = HideSecretsFilter().get_post_parameters(req)
        self.assertNotEqual(params["password1"], "hunter2")
        self.assertNotEqual(params["code"], "123456")
        self.assertEqual(params["name"], "Cap")


class NeedsReviewTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def report(self, kind="character", pk=None, note="Definition is wrong", **extra):
        pk = pk or Character.objects.get(code="FCC00019").pk
        return self.client.post(reverse("characters:review_request", args=[kind, pk]), {"note": note}, **extra)

    def test_anyone_can_report(self):
        from .models import ReviewRequest
        r = self.report()
        self.assertRedirects(r, "/id/FCC00019")
        rr = ReviewRequest.objects.get()
        self.assertEqual((rr.note, rr.reporter, rr.resolved, rr.page), ("Definition is wrong", None, False, "/id/FCC00019"))
        self.assertIn("FCC00019", rr.item_label)
        self.assertContains(self.client.get("/id/FCC00019"), "Needs review")

    def test_hidden_rate_limit(self):
        from .models import ReviewRequest
        for i in range(7):
            r = self.report(note=f"report {i}", REMOTE_ADDR="198.51.100.9")
            self.assertEqual(r.status_code, 302)
        self.assertEqual(ReviewRequest.objects.count(), 5)          # 6th and 7th silently dropped
        self.report(note="other visitor", REMOTE_ADDR="198.51.100.10")
        self.assertEqual(ReviewRequest.objects.count(), 6)

    def test_signed_in_report_records_user_and_admin_sees_list(self):
        from .models import ReviewRequest
        u = contributor("ivy")
        self.client.force_login(u)
        self.report(kind="source", pk=Source.objects.first().pk)
        self.assertEqual(ReviewRequest.objects.get().reporter, u)
        self.client.force_login(make_admin())
        self.assertContains(self.client.get(reverse("characters:account")), "1 open “Needs review” report")
        r = self.client.get(reverse("admin:characters_reviewrequest_changelist"))
        self.assertContains(r, "Definition is wrong")

    def test_hidden_items_cannot_be_reported(self):
        c = Character.objects.get(code="FCC00019")
        ItemMeta.objects.create(item_type=CHARACTER_TYPE, item_id=c.pk, is_hidden=True)
        self.assertEqual(self.report().status_code, 404)


class ReleaseBuildTests(TestCase):
    """make_release: dated releases from the live tables (characters/release.py, docs/RELEASING.md)."""

    def build(self, version="9.9.9"):
        import tempfile
        from pathlib import Path
        from .release import build_release
        out = Path(tempfile.mkdtemp())
        # Compared with a fixed earlier release, so publishing a new one does not change what these tests see.
        summary = build_release(version, "2026-11-26", "Test notes.", out_root=out, previous="1.1.0")
        return out / version, summary

    def test_release_has_every_format_and_the_same_structure(self):
        import json
        from django.conf import settings
        folder, summary = self.build()
        for name in ["fungal_characters_v9.9.9.xlsx", "fungal_characters_v9.9.9.json", "fungal_characters_v9.9.9.sql",
                     "fungal_characters_v9.9.9_postgresql.sql", "fungal_characters_v9.9.9_skos.ttl",
                     "fungal_characters_v9.9.9_sdd.xml", "README.md", "CHANGELOG.md",
                     "csv/characters_flat.csv", "csv/value_options_flat.csv", "csv/mr_characters.csv"]:
            self.assertTrue((folder / name).exists(), name)
        self.assertEqual((summary["characters"], summary["value_options"]), (747, 590))
        doc = json.loads((folder / "fungal_characters_v9.9.9.json").read_text())
        self.assertEqual(doc["license"], "CC0 1.0")
        self.assertIn("value_options", doc["characters"][0])
        # Table definitions copied word for word from the previous release.
        old = (settings.BASE_DIR / "data/releases/1.0.0/fungal_characters_v1.0.0_postgresql.sql").read_text()
        new = (folder / "fungal_characters_v9.9.9_postgresql.sql").read_text()
        ddl = lambda s: [l for l in s.split("\n") if l.startswith(("CREATE", "COMMENT", "  ", ");")) and not l.startswith("  (")]
        self.assertEqual(ddl(new), ddl(old))
        self.assertIn("INSERT INTO releases", new)
        self.assertIn("'9.9.9'", new)
        changelog = (folder / "CHANGELOG.md").read_text()
        self.assertIn("## 9.9.9 — 2026-11-26", changelog)
        self.assertIn("## 1.0.0", changelog)
        self.assertIn("value_options_flat.csv (was values_flat.csv)", changelog)

    def test_hidden_items_are_left_out(self):
        c = Character.objects.get(code="FCC00082")
        n_values = c.value_options.count()
        ItemMeta.objects.create(item_type=CHARACTER_TYPE, item_id=c.pk, is_hidden=True)
        folder, summary = self.build()
        self.assertEqual(summary["characters"], 746)
        self.assertEqual(summary["value_options"], 590 - n_values)
        self.assertNotIn("FCC00082", (folder / "fungal_characters_v9.9.9_postgresql.sql").read_text())
        self.assertIn("FCC00082", summary["diff"]["chars_removed"])

    def test_translations_and_new_items_are_included(self):
        u = contributor("jo")
        self.client.force_login(u)
        self.client.post(reverse("characters:create"), {"name": "Release Test Character"})
        c = Character.objects.get(code="FCC00019")
        self.client.post(reverse("characters:translate", args=["FCC00019"]), {
            "lang": "es", f"MrCharacter-{c.pk}-name": "Anchura del sombrero", f"MrCharacter-{c.pk}-definition": "", "then": "stay"})
        folder, summary = self.build()
        self.assertEqual(summary["diff"]["chars_added"], ["FCC00748"])
        self.assertEqual(summary["diff"]["translated_names"], {"es": 1})
        self.assertIn("Anchura del sombrero", (folder / "fungal_characters_v9.9.9.json").read_text())

    def test_command_records_only_when_asked(self):
        import tempfile
        from django.core.management import call_command
        from .models import Release
        call_command("make_release", "9.9.8", "--date", "2026-11-26", "--out", tempfile.mkdtemp(), stdout=__import__("io").StringIO())
        self.assertFalse(Release.objects.filter(version="9.9.8").exists())
        call_command("make_release", "9.9.8", "--date", "2026-11-26", "--record-only", stdout=__import__("io").StringIO())
        self.assertTrue(Release.objects.filter(version="9.9.8").exists())


class ApiTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def test_character_list_and_paging(self):
        r = self.client.get("/api/v1/characters/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Access-Control-Allow-Origin"], "*")
        d = r.json()
        self.assertEqual((d["count"], d["license"], len(d["results"])), (747, "CC0 1.0", 100))
        self.assertIn("page=2", d["next"])
        self.assertEqual(self.client.get("/api/v1/characters/?q=pileus width").json()["results"][0]["code"], "FCC00019")

    def test_one_character_with_value_options(self):
        d = self.client.get("/api/v1/characters/FCC00082").json()
        self.assertEqual((d["name"], d["scientific_name"], len(d["value_options"])), ("Gill Attachment", "Lamellae Attachment", 16))
        self.assertTrue(d["value_options"][0]["code"].startswith("FCV"))
        v = self.client.get(f"/api/v1/value-options/{d['value_options'][0]['code']}").json()
        self.assertEqual(v["character"]["code"], "FCC00082")

    def test_hidden_items_absent_and_errors(self):
        c = Character.objects.get(code="FCC00019")
        ItemMeta.objects.create(item_type=CHARACTER_TYPE, item_id=c.pk, is_hidden=True)
        self.assertEqual(self.client.get("/api/v1/characters/FCC00019").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/characters/").json()["count"], 746)
        self.assertEqual(self.client.get("/api/v1/characters/?updated_since=yesterday").status_code, 400)
        self.assertEqual(self.client.post("/api/v1/characters/").status_code, 405)

    def test_fair_use_limit(self):
        from . import api
        old = api.API_LIMIT_PER_MINUTE
        api.API_LIMIT_PER_MINUTE = 3
        try:
            codes = [self.client.get("/api/v1/releases/").status_code for _ in range(5)]
        finally:
            api.API_LIMIT_PER_MINUTE = old
        self.assertEqual(codes, [200, 200, 200, 429, 429])

    def test_api_page(self):
        self.assertContains(self.client.get("/api/"), "/api/v1/characters/FCC00019")


class AntiBotTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def data(self, n, **extra):
        return {"username": f"user{n}", "email": f"user{n}@example.org", "password1": "a-long-pass-987",
                "password2": "a-long-pass-987", "agree": "on", **extra}

    def test_honeypot_fakes_success_without_account_or_email(self):
        from django.core import mail
        r = self.client.post(reverse("account_signup"), self.data(1, website="http://spam.example"))
        self.assertEqual(r.status_code, 302)                     # looks like "check your email"
        self.assertFalse(User.objects.filter(username="user1").exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_honeypot_hidden_from_people(self):
        r = self.client.get(reverse("account_signup"))
        self.assertContains(r, 'name="website"')
        css = (__import__("django.conf", fromlist=["settings"]).settings.BASE_DIR / "characters/static/characters/site.css").read_text()
        self.assertIn('#id_website, label[for="id_website"], p:has(> #id_website) { display: none !important; }', css)
        r = self.client.post(reverse("account_signup"), self.data(2))   # a person leaves it empty
        self.assertTrue(User.objects.filter(username="user2").exists())

    def test_signup_rate_limit(self):
        codes = [self.client.post(reverse("account_signup"), self.data(10 + i)).status_code for i in range(6)]
        self.assertEqual(codes[:5], [302] * 5)
        self.assertEqual(codes[5], 429)

    def test_password_reset_rate_limit_per_email(self):
        codes = [self.client.post(reverse("account_reset_password"), {"email": "someone@example.org"}).status_code for _ in range(4)]
        self.assertEqual(codes[3], 429)


class RobotsTests(TestCase):
    def test_robots_txt(self):
        r = self.client.get("/robots.txt")
        self.assertEqual(r["Content-Type"], "text/plain; charset=utf-8")
        body = r.content.decode()
        for path in ["/accounts/", "/names/", "/review/", "/*/edit/"]:
            self.assertIn(f"Disallow: {path}", body)
        for open_path in ["/characters/\n", "/id/", "/downloads/", "/api/\n", "/api/v1/"]:   # API open to AI tools (2026-12-05)
            self.assertNotIn(f"Disallow: {open_path}", body)


class HomeAndListTweaksTests(TestCase):
    def test_home_wording_and_single_disclaimer_pair(self):
        r = self.client.get("/")
        self.assertContains(r, "Mention on the")
        self.assertNotContains(r, "Thanks on the")
        self.assertEqual(r.content.decode().count("No advice about consumption"), 1)   # bottom only
        self.assertNotContains(r, "Looking for general mushroom information")

    def test_list_intro_and_page_size(self):
        r = self.client.get("/characters/")
        self.assertContains(r, "be alarmed by the chemical names")
        self.assertContains(r, "Page 1 of 15")

    def test_agreement_checkbox_comes_last(self):
        body = self.client.get(reverse("account_signup")).content.decode()
        self.assertGreater(body.index('name="agree"'), body.index('name="password2"'))

    def test_visited_buttons_keep_light_text(self):
        from django.conf import settings
        css = (settings.BASE_DIR / "characters/static/characters/site.css").read_text()
        self.assertIn(".button:link, .button:visited { color: var(--on-primary); }", css)


class AccessibilityPageTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def test_page_and_links_everywhere(self):
        r = self.client.get("/accessibility/?from=/characters/")
        self.assertContains(r, 'value="/characters/"')
        self.assertContains(r, "contact@fungalcharacters.org")
        self.assertContains(r, "We are not accessibility experts")
        for url in ["/", "/characters/", "/id/FCC00019", "/accounts/signup/"]:
            body = self.client.get(url).content.decode()
            self.assertIn('class="skip" rel="nofollow" href="/accessibility/?from=', body, url)
            self.assertLess(body.index("Skip to content"), body.index("Accessibility help"), url)

    def test_report_saved_without_account(self):
        from .models import ReviewRequest
        r = self.client.post("/accessibility/", {"kind": "help", "page": "/id/FCC00082", "tech": "screen reader",
                                                 "note": "The table is hard to follow."})
        self.assertRedirects(r, "/accessibility/#report")
        rr = ReviewRequest.objects.get()
        self.assertEqual((rr.item_type, rr.item_label, rr.page, rr.reporter),
                         ("Accessibility", "Accessibility help (screen reader)", "/id/FCC00082", None))

    def test_empty_message_and_foreign_page_refused(self):
        from .models import ReviewRequest
        r = self.client.post("/accessibility/", {"kind": "problem", "page": "https://evil.example/", "note": ""})
        self.assertContains(r, "Please write a few words")
        self.client.post("/accessibility/", {"kind": "problem", "page": "https://evil.example/", "note": "x", "tech": "bogus"})
        rr = ReviewRequest.objects.get()
        self.assertEqual((rr.page, rr.item_label), ("/", "Accessibility problem"))


class SearchEngineTests(TestCase):
    def test_sitemap_and_robots(self):
        r = self.client.get("/sitemap.xml")
        body = r.content.decode()
        self.assertIn("<loc>https://fungalcharacters.org/id/FCC00019</loc>", body)
        self.assertIn("<loc>https://fungalcharacters.org/downloads/</loc>", body)
        self.assertNotIn("/accounts/", body)
        c = Character.objects.get(code="FCC00082")
        ItemMeta.objects.create(item_type=CHARACTER_TYPE, item_id=c.pk, is_hidden=True)
        self.assertNotIn("/id/FCC00082<", self.client.get("/sitemap.xml").content.decode())
        self.assertIn("Sitemap: https://fungalcharacters.org/sitemap.xml", self.client.get("/robots.txt").content.decode())

    def test_character_page_head(self):
        import json, re
        body = self.client.get("/id/FCC00019").content.decode()
        self.assertIn("<title>Cap Width (Pileus Width) — FCC00019 · Fungal Characters</title>", body)
        self.assertIn('<link rel="canonical" href="https://fungalcharacters.org/id/FCC00019">', body)
        desc = re.search(r'<meta name="description" content="(.*?)">', body).group(1)
        self.assertIn("pileus/pilei. Part: Cap.", desc)
        self.assertLessEqual(len(desc), 200)
        data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', body, re.S).group(1))
        self.assertEqual((data["@type"], data["termCode"], data["alternateName"]), ("DefinedTerm", "FCC00019", "Pileus Width"))
        self.assertIn('property="og:image"', body)
        self.assertIn("More characters for Cap", body)

    def test_dataset_on_downloads_and_noindex_searches(self):
        import json, re
        body = self.client.get("/downloads/").content.decode()
        data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', body, re.S).group(1))
        self.assertEqual((data["@type"], data["license"]), ("Dataset", "https://creativecommons.org/publicdomain/zero/1.0/"))
        self.assertTrue(data["distribution"])
        self.assertIn('content="noindex, follow"', self.client.get("/characters/?q=cap").content.decode())
        self.assertNotIn('name="robots"', self.client.get("/characters/").content.decode())

    def test_structured_data_cannot_break_out_of_script(self):
        from .seo import jsonld
        self.assertNotIn("</script><", str(jsonld({"x": "</script><script>alert(1)</script>"}))[:-9])


class ValueTypeNameTests(TestCase):
    def setUp(self):
        from django.core.management import call_command
        self.admin = make_admin()
        call_command("name_value_types", "--as", "will", stdout=__import__("io").StringIO())

    def test_display_names_shown_keys_kept(self):
        vt = DisplayOption.objects.get(name="text_box_number_mm")
        self.assertEqual(str(vt), "Number (mm)")
        self.assertTrue(DisplayOption.objects.filter(name="drop_down").exists())
        self.assertFalse(DisplayOption.objects.filter(name="drop-down").exists())
        body = self.client.get("/id/FCC00019").content.decode()
        self.assertIn(">Number (mm)</a>", body)
        self.assertIn("Value type: Number (mm).", body)
        r = self.client.get(f"/value-types/{vt.pk}/")
        self.assertContains(r, "<code>text_box_number_mm</code>", html=True)
        self.assertEqual(self.client.get("/api/v1/characters/FCC00019").json()["value_type_label"], "Number (mm)")
        h = Label.history.filter(labelable_type="DisplayOption", labelable_id=vt.pk).first()
        self.assertEqual((h.history_user, h.history_change_reason), (self.admin, "Readable value type names (Will, 2026-11-27)"))

    def test_new_value_type_gets_key_and_edits_keep_it(self):
        u = contributor("kim")
        self.client.force_login(u)
        self.client.post(reverse("characters:value_type_create"), {"label_text": "Length range (mm)"})
        vt = DisplayOption.objects.get(name="length_range_mm")
        self.assertEqual(str(vt), "Length range (mm)")
        r = self.client.post(reverse("characters:value_type_edit", args=[vt.pk]), {"label_text": "Range (mm)"})
        self.assertContains(r, "Similar names already exist")          # close to "Range (µm)"
        self.client.post(reverse("characters:value_type_edit", args=[vt.pk]), {"label_text": "Range (mm)", "confirm_similar": "on"})
        vt = DisplayOption.objects.get(pk=vt.pk)
        self.assertEqual((vt.name, str(vt)), ("length_range_mm", "Range (mm)"))
        self.assertContains(self.client.post(reverse("characters:value_type_create"), {"label_text": "number (MM)"}), "Already exists")

    def test_release_carries_key_and_display_name(self):
        import json, tempfile
        from pathlib import Path
        from .release import build_release
        out = Path(tempfile.mkdtemp())
        build_release("9.9.7", "2026-11-27", "", out_root=out)
        doc = json.loads((out / "9.9.7/fungal_characters_v9.9.7.json").read_text())
        cap = next(c for c in doc["characters"] if c["code"] == "FCC00019")
        self.assertEqual((cap["value_type"], cap["value_type_label"]), ("text_box_number_mm", "Number (mm)"))
        self.assertIn({"id": DisplayOption.objects.get(name="radio").pk, "key": "radio"}.items() <= next(v for v in doc["value_types"] if v["key"] == "radio").items(), [True])
        changelog = (out / "9.9.7/CHANGELOG.md").read_text()
        self.assertIn("Value type keys renamed: drop-down → drop_down.", changelog)
        self.assertIn("Value types now have display names", changelog)
        self.assertIn("value_type_label", (out / "9.9.7/csv/characters_flat.csv").read_text(encoding="utf-8-sig").split("\n")[0])


class SiteVerificationTests(TestCase):
    def test_bing_meta_tag_on_home_page(self):
        self.assertContains(self.client.get("/"), '<meta name="msvalidate.01" content="0C05660B5F5CD5F88D6752F9599D14B0">', html=True)

    def test_bing_xml_file(self):
        r = self.client.get("/BingSiteAuth.xml")
        self.assertEqual(r["Content-Type"], "application/xml; charset=utf-8")
        self.assertIn("<user>0C05660B5F5CD5F88D6752F9599D14B0</user>", r.content.decode())


class ReleaseDoiTests(TestCase):
    def test_doi_shown_when_known(self):
        from django.test import override_settings
        self.assertNotContains(self.client.get("/downloads/"), "doi.org")
        with override_settings(RELEASE_DOIS={"1.0.0": "10.5281/zenodo.123"}):
            r = self.client.get("/downloads/")
            self.assertContains(r, "https://doi.org/10.5281/zenodo.123")
            self.assertContains(r, '"identifier":"https://doi.org/10.5281/zenodo.123"')

    def test_concept_doi_shown_with_release_doi(self):
        from django.test import override_settings
        with override_settings(RELEASE_DOIS={"1.0.0": "10.5281/zenodo.1"}, DATA_CONCEPT_DOI="10.5281/zenodo.2"):
            self.assertContains(self.client.get("/downloads/"), "https://doi.org/10.5281/zenodo.2")


class BasicSetTests(TestCase):
    """Basic set, its browse page, the field form and feedback (Will, 2026-11-29)."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        get_user_model().objects.create_user("will", "will@example.org", "x")
        call_command("setup_basic", "--as", "will", verbosity=0, stdout=__import__("io").StringIO())

    def test_browse_starts_with_basic_and_full_list_is_one_link_away(self):
        r = self.client.get("/characters/")
        self.assertTemplateUsed(r, "characters/basic.html")
        for text in ["Spore-Bearing Surface", "Cap Width", "Taste", "?set=all", "We know this is a lot"]:
            self.assertContains(r, text)
        for url in ["/characters/?set=all", "/characters/?q=cap", "/characters/?page=2"]:
            self.assertTemplateUsed(self.client.get(url), "characters/list.html")

    def test_setup_is_repeatable(self):
        from django.core.management import call_command
        from .models import Character, CharacterSetItem
        call_command("setup_basic", "--as", "will", stdout=__import__("io").StringIO())
        self.assertEqual(Character.objects.filter(name="Spore-Bearing Surface").count(), 1)
        self.assertEqual(CharacterSetItem.objects.count(), 36)
        self.assertEqual(Character.objects.get(name="Spore-Bearing Surface").value_options.count(), 7)

    def test_field_form_controls_and_nothing_submitted(self):
        r = self.client.get("/characters/basic/form/")
        body = r.content.decode()
        self.assertContains(r, "fieldform.js")
        tag = body[body.index('<form id="field-form"'):body.index(">", body.index('<form id="field-form"'))]
        self.assertNotIn("action=", tag)                      # nothing is sent anywhere
        self.assertNotIn("method=", tag)
        form = body[body.index('<form id="field-form"'):body.index("</form>", body.index('<form id="field-form"'))]
        for kind in ['type="radio"', 'type="checkbox"', 'inputmode="decimal"']:
            self.assertIn(kind, form)
        self.assertNotIn(" name=\"note\"", form)

    def test_feedback_is_listed_for_the_admin(self):
        from .models import ReviewRequest
        r = self.client.post("/feedback/", {"note": "Add odor first", "page": "/characters/"})
        self.assertRedirects(r, "/feedback/")
        got = ReviewRequest.objects.get()
        self.assertEqual((got.item_type, got.note, got.page), ("Feedback", "Add odor first", "/characters/"))


class PhotoExampleTests(TestCase):
    """The worked photo description is private until the admin has checked and published it (2026-11-29)."""

    def setUp(self):
        from .models import PhotoExample
        self.example = PhotoExample.objects.create(observation=1, data={
            "observation": 1, "photos": [{"number": 1}, {"number": 2}], "collector_text": "secret Genus notes",
            "meta": {"model": "m", "characters_offered": 3},
            "draft": {"photos": [{"number": 1, "shows": "top"}], "suggestions": [],
                      "values": [{"code": "FCC00019", "values": ["about 6 cm"], "photos": [1], "cue": "ruler", "confidence": "clear"}],
                      "gaps": [{"code": "FCC00285", "why": "Cannot be photographed.", "photo_needed": ""}]}})

    def test_private_then_published_after_check(self):
        url = "/examples/1/"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {"action": "publish", "checked": "on"}).status_code, 404)
        self.assertEqual(self.client.get("/examples/1/photo/1.jpg").status_code, 404)
        self.client.force_login(make_admin("boss"))
        self.assertContains(self.client.get(url), "secret Genus notes")
        self.client.post(url, {"action": "publish", "txt-FCC00019": "5 cm"})
        self.example.refresh_from_db()
        self.assertFalse(self.example.published)   # the "I checked" box was not ticked
        self.client.post(url, {"action": "publish", "checked": "on", "txt-FCC00019": "5 cm", "hide-2": "on"})
        self.client.logout()
        r = self.client.get(url)
        self.assertContains(r, "<del lang=\"en\">about 6 cm</del>")
        self.assertContains(r, "5 cm")
        self.assertNotContains(r, "secret Genus notes")
        self.assertNotContains(r, "photo/2.jpg")
        self.assertNotContains(r, 'name="txt-')
        self.assertContains(r, "EXAMPLE")
        self.assertContains(r, "Cap Width: 5 cm (collector)")
        # The decision can be changed again after publishing: removed, then back to the AI's value.
        self.client.force_login(User.objects.get(username="boss"))
        self.client.post(url, {"action": "save", "rm-FCC00019": "on", "txt-FCC00285": "mild"})
        r = self.client.get(url)
        self.assertContains(r, "Removed: 1.")
        self.assertContains(r, "Taste: mild (collector)")
        self.client.post(url, {"action": "save"})
        self.assertContains(self.client.get(url), "Cap Width: about 6 cm")

    def test_rules_applied_to_a_draft(self):
        from .describe import check
        characters = {"A": {"name": "A", "options": ["Yes", "No"], "basic": True, "photographable": True},
                      "B": {"name": "B", "options": [], "basic": True, "photographable": False}}
        draft, notes = check({"values": [{"code": "A", "values": ["yes", "maybe"], "photos": [1]},
                                         {"code": "Z", "values": ["x"], "photos": [1]}], "gaps": [], "suggestions": []},
                             characters)
        self.assertEqual(draft["values"], [{"code": "A", "values": ["Yes"], "photos": [1]}])
        self.assertEqual([g["code"] for g in draft["gaps"]], ["B"])
        self.assertEqual(len(notes), 2)


@override_settings(DESCRIBE_ENABLED=True, UPLOADS_DIR="/tmp/test-uploads")
class PhotoJobTests(TestCase):
    """Visitors' own photos (2026-11-29): private, two per account, paused when the month's credit is used."""

    DRAFT = ({"shows_fungus": True, "photos": [], "suggestions": [], "gaps": [],
              "values": [{"code": "FCC00019", "values": ["60"], "photos": [1], "cue": "ruler", "confidence": "clear"}]},
             {"model": "m", "cost_usd": 0.3})

    def photo(self, name="a.jpg"):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image
        out = io.BytesIO()
        exif = Image.Exif()
        exif[0x010F] = "SecretCamera"
        Image.new("RGB", (2000, 1000), "red").save(out, "JPEG", exif=exif)
        return SimpleUploadedFile(name, out.getvalue(), "image/jpeg")

    def send(self):
        r = self.client.post("/describe/new/", {"agree": "on"})
        if r.status_code != 200:
            return r
        urls = r.json()
        self.assertEqual(self.client.post(urls["upload"], {"photo": self.photo()}).status_code, 200)
        return self.client.post(urls["start"])

    def run_worker(self, **kwargs):
        from unittest import mock
        from .management.commands import describe_worker
        with mock.patch.object(describe_worker, "describe", **(kwargs or {"return_value": self.DRAFT})):
            while describe_worker.run_one():
                pass

    def test_flow_privacy_and_limit_of_two(self):
        from PIL import Image
        from .models import PhotoJob
        from .uploads import folder
        self.assertContains(self.client.get("/describe/"), "For now, no account is needed.")
        self.client.force_login(contributor("ann"))
        self.assertEqual(self.client.post("/describe/new/").status_code, 400)       # box not ticked
        result = self.send().json()["result"]
        job = PhotoJob.objects.get()
        with Image.open(folder(job) / "1.jpg") as stored:
            self.assertEqual(stored.size, (1600, 800))
            self.assertEqual(dict(stored.getexif()), {})
        self.run_worker()
        self.assertContains(self.client.get(result), "Proposed by AI")
        self.assertContains(self.client.get(result), "NOT yet reviewed")
        self.client.post(result, {"action": "save", "txt-FCC00019": "65"})
        self.assertContains(self.client.get(result), "Cap Width: 65 (collector)")
        self.client.force_login(contributor("bob"))
        for url in [result, result + "status/", result + "photo/1.jpg"]:
            self.assertEqual(self.client.get(url).status_code, 404, url)
        self.assertEqual(self.client.post(result, {"action": "delete"}).status_code, 404)
        self.client.force_login(job.user)
        for _n in range(4):
            self.send()
        self.assertEqual(self.send().status_code, 400)                              # a sixth is refused
        self.client.post(result, {"action": "delete"})
        self.assertFalse(folder(job).exists())
        self.assertEqual(self.send().status_code, 400)                              # deleting does not reset the count

    def test_failures_are_counted_and_limited(self):
        from .describe import DescribeFailed
        from .models import PhotoJob
        self.client.force_login(contributor("fay"))
        for _try in range(PhotoJob.PER_PERSON + 2):
            self.assertEqual(self.send().status_code, 200)
            self.run_worker(side_effect=DescribeFailed("refusal", 0.2))
        self.assertEqual(self.send().status_code, 400)
        self.assertAlmostEqual(sum(float(j.cost_usd) for j in PhotoJob.objects.all()), 0.2 * (PhotoJob.PER_PERSON + 2))

    def test_visitor_without_an_account(self):
        """Will, 2026-12-03: anyone may describe, five per visitor; the browser holds the descriptions; signing in on
        that browser moves them to the account."""
        from django.test import Client
        from .models import PhotoJob
        result = self.send().json()["result"]
        job = PhotoJob.objects.get()
        self.assertIsNone(job.user)
        self.assertEqual(len(job.visitor_key), 64)
        self.run_worker()
        self.assertContains(self.client.get(result), "Proposed by AI")
        self.assertContains(self.client.get("/describe/"), result)                   # listed in this browser
        other = Client()                                                             # another browser
        for url in [result, result + "status/", result + "photo/1.jpg"]:
            self.assertEqual(other.get(url).status_code, 404, url)
        for _n in range(4):
            self.send()
        self.assertEqual(self.send().status_code, 400)                               # five per visitor
        other.post("/describe/new/", {"agree": "on"})                                # same address, other browser:
        self.assertEqual(other.post("/describe/new/", {"agree": "on"}).status_code, 400)   # still counted
        ann = contributor("ann")
        self.client.force_login(ann)
        self.assertEqual(PhotoJob.objects.filter(user=ann).count(), PhotoJob.objects.exclude(status="uploading").count())

    def test_oversized_picture_refused(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image
        self.client.force_login(contributor("gil"))
        urls = self.client.post("/describe/new/", {"agree": "on"}).json()
        out = io.BytesIO()
        Image.new("1", (8000, 6000)).save(out, "PNG")
        big = SimpleUploadedFile("big.png", out.getvalue(), "image/png")
        self.assertEqual(self.client.post(urls["upload"], {"photo": big}).status_code, 400)

    def test_not_a_picture_and_credit_used_up(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from .models import PhotoJob
        self.client.force_login(contributor("cat"))
        urls = self.client.post("/describe/new/", {"agree": "on"}).json()
        bad = SimpleUploadedFile("x.jpg", b"<script>", "image/jpeg")
        self.assertEqual(self.client.post(urls["upload"], {"photo": bad}).status_code, 400)
        self.send()
        self.run_worker(side_effect=RuntimeError("Your credit balance is too low"))
        self.assertEqual(PhotoJob.objects.get(status="failed").problem, "credit")
        self.assertContains(self.client.get("/describe/"), "used up")
        self.assertEqual(self.send().status_code, 400)

    def test_month_budget(self):
        from .models import PhotoJob
        user = contributor("dan")
        PhotoJob.objects.create(user=user, status="done", cost_usd=94.5)
        self.client.force_login(contributor("eve"))
        self.assertContains(self.client.get("/describe/"), "used up")


class DescriberRulesTests(TestCase):
    def test_nothing_about_eating_or_toxicity_goes_out_or_comes_back(self):
        from .describe import FORBIDDEN, character_list, check, list_text
        characters = character_list()
        self.assertNotIn("FCC00014", characters)           # "Toxic"
        self.assertIsNone(FORBIDDEN.search(list_text(characters)), FORBIDDEN.search(list_text(characters)))
        draft, _ = check({"values": [{"code": "FCC00019", "values": ["edible size"], "photos": [1], "cue": "x"}],
                          "gaps": [], "suggestions": [{"name": "Toxicity", "definition": "", "why": ""}]}, characters)
        self.assertEqual((draft["values"], draft["suggestions"]), ([], []))


class ReviewDecisionTests(TestCase):
    def test_decisions_survive_what_is_no_longer_on_the_form(self):
        from django.http import QueryDict
        from .review import read_post
        before = {"changes": {"FCC00001": {"action": "remove", "values": [], "text": "", "at": "2026-11-01"}},
                  "added": {"FCC00002": {"values": ["x"], "text": "", "at": "2026-11-01"}}}
        self.assertEqual(read_post(QueryDict(""), [], [], before), before)


class CorrectionsReportTests(TestCase):
    def job(self, **review):
        from .models import PhotoJob
        draft = {"values": [{"code": "FCC00019", "values": ["60"]}, {"code": "FCC00023", "values": ["orange"]}],
                 "gaps": [], "suggestions": []}
        return PhotoJob.objects.create(user=contributor(f"u{PhotoJob.objects.count()}"), status="done",
                                       data={"draft": draft}, review=review)

    def test_only_shared_counted_and_agreement_only_from_full_reviews(self):
        from .report import tally
        change = {"FCC00019": {"action": "change", "values": [], "text": "65", "at": ""}}
        self.job(share=True, complete=False, changes=change, added={})
        self.job(share=True, complete=True, changes={}, added={})
        self.job(share=False, complete=True, changes=change, added={})
        rows, _suggestions, totals = tally()
        self.assertEqual(totals, {"descriptions": 2, "complete": 1})
        self.assertEqual((rows["FCC00019"]["changed"], rows["FCC00019"]["agreed"]), (1, 1))
        self.assertEqual((rows["FCC00023"]["proposed"], rows["FCC00023"]["agreed"]), (2, 1))
        self.assertEqual(self.client.get("/corrections/").status_code, 404)
        self.client.force_login(make_admin("boss"))
        self.assertContains(self.client.get("/corrections/"), "60 → 65")
        # Unticking, deleting and deleting the account all take a description out of the report.
        from .models import PhotoJob
        from .uploads import erase
        erase(PhotoJob.objects.filter(review__share=True))
        self.assertEqual(tally()[2]["descriptions"], 0)


class WithheldWordingTests(TestCase):
    def test_withdrawn_wording_is_kept_but_not_shown(self):
        from . import withheld
        from .models import ValueOption
        option = ValueOption.objects.get(code="FCV00055")
        self.assertEqual(withheld.shown(option.description), option.description)   # the seed already has the note
        self.assertTrue(withheld.HASHES)
        self.assertEqual(withheld.shown("An ordinary definition."), "An ordinary definition.")


class SuggestionTests(TestCase):
    """Suggest a change (Will, 2026-11-29): anyone contributing may propose; only the admin's acceptance changes data."""

    def test_suggest_then_accept_or_decline(self):
        from .models import Suggestion
        c = Character.objects.get(code="FCC00019")
        url = "/id/FCC00019/suggest/"
        self.assertContains(self.client.get(url), "No account is needed")             # open to visitors (2026-12-02)
        self.assertContains(self.client.get(url), "write your own")                   # definitions: own versions
        ann = contributor("ann")
        self.client.force_login(ann)
        current = {"name": c.name, "scientific_name": c.props.get("name_scientific", "")}
        long_why = "Diameter is the word most field guides use for this measurement, so readers find it faster. " * 3
        self.assertContains(self.client.post(url, dict(current, why="x")), "Nothing is different yet")
        self.client.post(url, dict(current, name="Cap Diameter", why=long_why))
        s = Suggestion.objects.get()
        self.assertEqual(s.after, {"name": "Cap Diameter"})
        c.refresh_from_db()
        self.assertNotEqual(c.name, "Cap Diameter")                                     # nothing changes yet
        self.assertEqual(self.client.post(f"/suggestions/{s.pk}/", {"decision": "accept"}).status_code, 404)
        self.client.force_login(contributor("bob"))
        self.assertNotContains(self.client.get("/suggestions/"), "Cap Diameter")       # private to its author
        admin = make_admin("boss")
        self.client.force_login(admin)
        self.assertContains(self.client.get("/suggestions/"), "Suggestions (1)")
        self.client.post(f"/suggestions/{s.pk}/", {"decision": "accept", "answer": "Thanks"})
        c.refresh_from_db()
        self.assertEqual(c.name, "Cap Diameter")
        latest = c.history.order_by("-history_date", "-history_id").first()
        self.assertEqual(latest.history_user, ann)                                    # credited to the suggester
        self.assertIn("Accepted suggestion", latest.history_change_reason)
        page = self.client.get("/id/FCC00019/history/").content.decode()
        self.assertIn("ann", page)
        self.assertEqual(self.client.post(f"/suggestions/{s.pk}/", {"decision": "decline"}).status_code, 404)

    def test_old_definition_suggestion_becomes_a_version(self):
        """A definition suggested before 2026-12-06 is accepted as the suggester's own version."""
        from .models import DefinitionVersion, Suggestion
        c = Character.objects.get(code="FCC00019")
        ann = contributor("ann")
        s = Suggestion.objects.create(item_type="MrCharacter", item_id=c.pk, user=ann,
                                      before={"definition": c.description}, after={"definition": "Widest distance across the cap."})
        self.client.force_login(make_admin("boss"))
        self.client.post(f"/suggestions/{s.pk}/", {"decision": "accept"})
        v = DefinitionVersion.objects.get(item_type="MrCharacter", item_id=c.pk, author=ann)
        self.assertEqual(v.text, "Widest distance across the cap.")

    def test_value_option_removal_hides_and_decline_changes_nothing(self):
        from .models import Suggestion, ValueOption
        v = ValueOption.objects.get(code="FCV00157")
        self.client.force_login(contributor("cat"))
        url = f"/id/{v.code}/suggest/"
        self.client.post(url, {"name": "Bowed", "definition": v.description or "", "why": "x"})
        self.client.post(url, {"name": v.name, "definition": v.description or "", "hide": "on", "why": "Repeats."})
        rename, removal = Suggestion.objects.order_by("id")
        self.client.force_login(make_admin("boss"))
        self.client.post(f"/suggestions/{rename.pk}/", {"decision": "decline"})
        self.client.post(f"/suggestions/{removal.pk}/", {"decision": "accept"})
        v.refresh_from_db()
        self.assertEqual(v.name, "Arched")
        self.assertTrue(ItemMeta.objects.get(item_type="LookupItem", item_id=v.pk).is_hidden)


class VisitorSuggestionTests(TestCase):
    """Suggestions without an account; Approve (with tidying), Decline, Look again in 7 days (Will, 2026-12-02)."""

    def post(self, code="FCC00019", **data):
        c = Character.objects.filter(code=code).first()
        base = {"name": c.name, "scientific_name": c.props.get("name_scientific", "")}
        return self.client.post(f"/id/{code}/suggest/", dict(base, **data), REMOTE_ADDR="198.51.100.20")

    def test_visitor_suggests_and_admin_tidies_and_approves(self):
        from .models import Suggestion
        self.assertContains(self.client.get("/id/FCC00019", follow=True), "Suggest a name change")
        self.post(name="Cap diameter", why="The usual word.", visitor_name="Pat")
        s = Suggestion.objects.get()
        self.assertIsNone(s.user)
        self.assertEqual((s.visitor_name, s.by), ("Pat", "Pat"))
        admin = make_admin("boss")
        self.client.force_login(admin)
        page = self.client.get("/suggestions/")
        self.assertContains(page, "Look again in 7 days")
        self.assertContains(page, "Suggestions (1)")
        self.client.post(f"/suggestions/{s.pk}/", {"decision": "accept", "edit_name": "Cap Diameter"})
        s.refresh_from_db()
        self.assertEqual(s.status, "accepted")
        self.assertEqual(s.as_sent, {"name": "Cap diameter"})
        c = Character.objects.get(code="FCC00019")
        self.assertEqual(c.name, "Cap Diameter")
        latest = c.history.order_by("-history_date", "-history_id").first()
        self.assertIsNone(latest.history_user)
        self.assertIn("from Pat", latest.history_change_reason)
        self.assertContains(self.client.get("/suggestions/"), "accepted as")

    def test_look_again_sets_aside_for_seven_days(self):
        from .models import Suggestion
        self.post(name="Cap Size")
        s = Suggestion.objects.get()
        self.assertEqual(s.by, "a visitor")
        self.client.force_login(make_admin("boss"))
        self.client.post(f"/suggestions/{s.pk}/", {"decision": "later"})
        s.refresh_from_db()
        self.assertEqual(s.status, "pending")
        self.assertFalse(Suggestion.due().exists())
        self.assertContains(self.client.get("/suggestions/"), "Set aside to look at again (1)")
        from django.utils import timezone
        Suggestion.objects.filter(pk=s.pk).update(look_again_at=timezone.now() - timezone.timedelta(minutes=1))
        self.assertTrue(Suggestion.due().exists())

    def test_spam_guards(self):
        from .models import Suggestion
        self.post(name="Robot Name", website="http://spam.example")                # trap filled: nothing saved
        self.assertFalse(Suggestion.objects.exists())
        self.assertContains(self.post(name="Cap Size", why="See https://spam.example"), "leave out web addresses")
        self.assertFalse(Suggestion.objects.exists())
        from django.core.cache import cache
        cache.clear()
        for i in range(25):
            self.post(name=f"Cap Size {i}")
        self.assertEqual(Suggestion.objects.count(), 20)


class SuggestionSafetyTests(TestCase):
    def test_credit_only_for_what_the_suggestion_wrote_and_no_duplicate_names(self):
        from .forms import set_label
        from .models import Suggestion
        c = Character.objects.get(code="FCC00019")
        ann, admin = contributor("ann"), make_admin("boss")
        set_label("MrCharacter", c.pk, "definition", "Same words.", "admin edit")
        before = list(Label.history.filter(labelable_id=c.pk, label_type="definition").values_list("history_id", "history_user_id"))
        s = Suggestion.objects.create(user=ann, item_type="MrCharacter", item_id=c.pk, code=c.code, why="y",
                                      before={"definition": c.description}, after={"definition": "Same words."})
        self.client.force_login(admin)
        self.client.post(f"/suggestions/{s.pk}/", {"decision": "accept"})
        after = list(Label.history.filter(labelable_id=c.pk, label_type="definition").values_list("history_id", "history_user_id"))
        self.assertEqual(before, after)                       # the earlier line is not re-credited
        taken = Character.objects.get(code="FCC00018")
        s = Suggestion.objects.create(user=ann, item_type="MrCharacter", item_id=c.pk, code=c.code, why="y",
                                      before={"name": c.name}, after={"name": taken.name.upper()})
        self.client.post(f"/suggestions/{s.pk}/", {"decision": "accept"})
        s.refresh_from_db()
        self.assertEqual(s.status, "pending")
    def test_a_long_reason_never_fails(self):
        c = Character.objects.get(code="FCC00019")
        c.comments, c._change_reason = "note", "long " * 60
        c.save()
        self.assertEqual(len(c.history.first().history_change_reason), 100)



class SchemaTests(TestCase):
    """The machine-readable schema (Will, 2026-11-30) is built from a release and matches it exactly."""

    def setUp(self):
        from .schema import release_access, release_doc
        self.doc = release_doc("1.4.0")
        self.access = release_access(self.doc)

    def test_counts_and_identifiers_match_the_release(self):
        from .schema import build_schema
        schema = build_schema(self.doc, self.access)
        codes = [c["code"] for c in self.doc["characters"]]
        self.assertEqual(len(codes), 748)
        self.assertEqual(list(schema["properties"]), codes)
        options = [o["code"] for c in self.doc["characters"] for o in c["value_options"]]
        self.assertEqual(len(options), 596)

        def consts(node):
            if isinstance(node, dict):
                return ([node["const"]] if "const" in node else []) + [x for v in node.values() for x in consts(v)]
            if isinstance(node, list):
                return [x for v in node for x in consts(v)]
            return []
        self.assertEqual(consts(schema), options)
        for c in self.doc["characters"]:
            p = schema["properties"][c["code"]]
            self.assertEqual((p["x-code"], p["title"], p.get("x-unit")), (c["code"], c["name"], c["unit"]))
            self.assertEqual(p["x-id"], f"https://fungalcharacters.org/id/{c['code']}")
            self.assertIn(p["x-observed-by"]["key"], ["photo", "microscope", "field_chemical_test",
                                                      "laboratory_analysis", "smell_taste", "measurement", "other"])

    def test_only_standard_keywords(self):
        """Plain JSON Schema 2020-12 keywords; our own annotations start with x-."""
        from .schema import build_schema
        allowed = {"$schema", "$id", "title", "description", "type", "properties", "additionalProperties", "items",
                   "oneOf", "anyOf", "const", "enum", "minimum", "required", "uniqueItems", "minItems", "format"}

        def check(node):
            if isinstance(node, dict):
                for k, v in node.items():
                    if k.startswith("x-"):
                        continue
                    self.assertIn(k, allowed)
                    if k == "properties":
                        for sub in v.values():
                            check(sub)
                    elif k in ("items", "oneOf", "anyOf"):
                        for sub in (v if isinstance(v, list) else [v]):
                            check(sub)
        check(build_schema(self.doc, self.access))

    def test_photo_tool_holds_only_what_photos_show(self):
        from .schema import build_photo_tool
        tool = build_photo_tool(self.doc, self.access)
        photo = [c for c, a in self.access.items() if a["access"] == "photo"]
        self.assertEqual(sorted(tool["input_schema"]["properties"]), sorted(photo))
        self.assertNotIn("FCC00019", tool["input_schema"]["properties"])   # Cap Width needs measurement
        self.assertIn("FCC00082", tool["input_schema"]["properties"])      # Gill Attachment

    def test_release_files_are_what_the_script_makes(self):
        """The schema files in release 1.4.0 are rebuilt exactly from its JSON file; never edited by hand."""
        import json
        from django.conf import settings
        from .schema import build_photo_tool, build_schema
        folder = settings.BASE_DIR / "data" / "releases" / "1.4.0"
        for name, build in (("schema", build_schema), ("photo_tool", build_photo_tool)):
            on_disk = json.loads((folder / f"fungal_characters_v1.4.0_{name}.json").read_text(encoding="utf-8"))
            self.assertEqual(on_disk, json.loads(json.dumps(build(self.doc, self.access))))
        self.assertEqual(len(self.access), 748)

    def test_a_character_without_a_value_type(self):
        from .schema import value_schema
        self.assertEqual(value_schema({"value_type": None, "unit": None, "value_options": []}), {"type": "string"})

    def test_value_shapes(self):
        from .schema import build_schema
        p = build_schema(self.doc, self.access)["properties"]
        self.assertEqual(p["FCC00019"]["type"], "number")                       # mm
        self.assertEqual(p["FCC00040"]["type"], "array")                        # checkbox: several options
        self.assertIn("oneOf", p["FCC00082"])                                   # radio: one option
        self.assertEqual(p["FCC00033"]["enum"], ["yes", "no"])
        self.assertEqual(p["FCC00307"]["x-unit"], "µm")

    def test_downloads_and_api_explain_the_ai_files(self):
        import datetime
        from .models import Release
        for url in ("/downloads/", "/api/"):                       # a release without the files: nothing to say
            self.assertNotContains(self.client.get(url), "For AI tools")
        Release.objects.create(version="1.4.0", released_at=datetime.date(2026, 12, 1))
        for url in ("/downloads/", "/api/"):
            r = self.client.get(url)
            self.assertContains(r, "For AI tools")
            self.assertContains(r, "fungal_characters_v1.4.0_photo_tool.json")
            self.assertContains(r, "No advice about consumption.")
        self.assertEqual(self.client.get("/downloads/1.4.0/fungal_characters_v1.4.0_schema.json").status_code, 200)
        self.assertContains(self.client.get("/"), "AI tools")


class PhotoAccessTests(TestCase):
    """The 'visible in photos' flag (Will, 2026-11-30)."""

    def test_every_character_has_a_value_and_a_reason(self):
        from .photo_access import CHECKED_BY_WILL, EXCEPTIONS, KEYS, draft_all, read_draft
        from .schema import release_doc
        doc = release_doc("1.3.0")
        rows = draft_all(doc)
        self.assertEqual(len(rows), 748)
        for r in rows:
            self.assertIn(r["access"], KEYS)
            self.assertTrue(r["reason"] and "\n" not in r["reason"] and len(r["reason"]) <= 200)
        self.assertLessEqual(set(EXCEPTIONS), {c["code"] for c in doc["characters"]})
        # The committed draft is what the rules make.
        self.assertEqual(read_draft(), {r["code"]: {k: r[k] for k in ("access", "reason", "doubtful", "checked")}
                                        for r in rows})
        # The doubtful cases were settled on 2026-12-01; only those Will saw count as checked by a person.
        self.assertFalse(any(r["doubtful"] for r in rows))
        self.assertEqual({r["code"] for r in rows if r["checked"]}, CHECKED_BY_WILL)

    def test_load_into_the_website_table(self):
        from django.core.management import call_command
        from .models import PhotoAccess
        call_command("load_photo_access", stdout=io.StringIO())
        self.assertEqual(PhotoAccess.objects.count(), Character.objects.count())   # test database: release 1.0.0
        self.assertEqual(PhotoAccess.objects.get(character__code="FCC00019").access, "measurement")
        PhotoAccess.objects.filter(character__code="FCC00082").update(access="other")
        call_command("load_photo_access", stdout=io.StringIO())                    # the admin's decision is kept
        self.assertEqual(PhotoAccess.objects.get(character__code="FCC00082").access, "other")

    def test_release_carries_the_flag_only_when_switched_on(self):
        import json
        import tempfile
        from pathlib import Path
        from django.core.management import call_command
        from .release import build_release
        call_command("load_photo_access", stdout=io.StringIO())
        with tempfile.TemporaryDirectory() as tmp:
            with override_settings(RELEASE_PHOTO_FLAG_AND_SCHEMA=False):
                build_release("9.9.0", "2026-11-30", out_root=tmp, previous="1.3.0")
            self.assertFalse((Path(tmp) / "9.9.0" / "fungal_characters_v9.9.0_schema.json").exists())
            with override_settings(RELEASE_PHOTO_FLAG_AND_SCHEMA=True):
                build_release("9.9.1", "2026-11-30", out_root=tmp, previous="1.3.0")
            out = Path(tmp) / "9.9.1"
            schema = json.loads((out / "fungal_characters_v9.9.1_schema.json").read_text(encoding="utf-8"))
            doc = json.loads((out / "fungal_characters_v9.9.1.json").read_text(encoding="utf-8"))
            self.assertEqual(list(schema["properties"]), [c["code"] for c in doc["characters"]])
            self.assertEqual(doc["characters"][18]["observed_by"], "measurement")   # FCC00019
            self.assertIn("observed_by", (out / "csv" / "characters_flat.csv").read_text(encoding="utf-8-sig").split("\n")[0])


class InatTests(TestCase):
    """Describe -> iNaturalist / Mushroom Observer (Will, 2026-11-30): built and switched off."""

    DRAFT = {"shows_fungus": True, "photos": [], "suggestions": [], "gaps": [],
             "values": [{"code": "FCC00082", "values": ["Adnate"], "photos": [1], "cue": "", "confidence": "clear"},
                        {"code": "FCC00023", "values": ["brown"], "photos": [1], "cue": "", "confidence": "clear"}]}

    def setUp(self):
        from .models import PhotoJob
        self.user = contributor("collector")
        self.client.force_login(self.user)
        self.job = PhotoJob.objects.create(user=self.user, status="done", n_photos=1,
                                           data={"draft": self.DRAFT, "meta": {}}, review={})
        self.url = f"/describe/{self.job.pk}/"

    def test_off_by_default(self):
        r = self.client.get(self.url)
        self.assertNotContains(r, "Notes for iNaturalist")
        self.assertEqual(self.client.get(f"/describe/{self.job.pk}/inat/").status_code, 404)
        self.assertEqual(self.client.get("/describe/inat/callback/").status_code, 404)

    @override_settings(INAT_NOTES_ENABLED=True)
    def test_notes_only_after_a_full_check(self):
        from .inat import FOOTER
        self.assertNotContains(self.client.get(self.url), "Notes for iNaturalist")
        self.job.review = {"complete": True, "changes": {"FCC00023": {"action": "change", "values": [], "text": "tan", "at": ""}}}
        self.job.save()
        r = self.client.get(self.url)
        self.assertContains(r, "Notes for iNaturalist")
        self.assertContains(r, "Notes for Mushroom Observer")
        self.assertEqual(FOOTER, "Characters suggested from photos by software, checked by the observer.")
        notes = r.context["inat_notes"]
        self.assertTrue(notes.endswith(FOOTER))
        self.assertIn("Cap Color: tan", notes)               # the collector's value, not the AI's
        self.assertNotIn("brown", notes)
        self.assertIn('"Gill Attachment":https://fungalcharacters.org/id/FCC00082: Adnate', r.context["mo_notes"])
        self.assertTrue(r.context["mo_notes"].endswith(FOOTER))

    @override_settings(INAT_POSTING_ENABLED=True, INAT_FIELDS={"FCC00082": 917})
    def test_posting_rules(self):
        from unittest import mock
        from . import inat
        post_url = f"/describe/{self.job.pk}/inat/"
        self.assertEqual(self.client.get(post_url).status_code, 404)          # not fully checked yet
        self.job.review = {"complete": True}
        self.job.save()
        self.assertContains(self.client.get(post_url), "Sign in to iNaturalist")
        session = self.client.session
        session[inat.SESSION_KEY] = {"jwt": "j", "user_id": 7, "login": "me"}
        session.save()
        sent = []
        with mock.patch.object(inat, "_request", side_effect=lambda url, data=None, **k: sent.append((url, data)) or
                               {"results": [{"user": {"id": 7}}]}):
            # Nothing ticked: nothing sent.
            self.client.post(post_url, {"observation": "123"})
            self.assertEqual(sent, [])
            # Ticked, own observation: exactly one observation, only the ticked value.
            r = self.client.post(post_url, {"observation": "https://www.inaturalist.org/observations/123",
                                            "confirm-FCC00082": "on"})
            self.assertContains(r, "added")
            posts = [d for u, d in sent if u.endswith("/observation_field_values")]
            self.assertEqual(posts, [{"observation_field_value": {"observation_id": 123, "observation_field_id": 917,
                                                                  "value": "adnate"}}])   # iNaturalist's spelling
            # A second post within a minute is refused.
            sent.clear()
            self.client.post(post_url, {"observation": "124", "confirm-FCC00082": "on"})
            self.assertEqual(sent, [])
        # Someone else's observation is refused.
        self.job.refresh_from_db()
        self.assertEqual(self.job.data["inat_posts"][0]["posted"], ["FCC00082"])
        self.job.data.pop("inat_posts")
        self.job.save()
        with mock.patch.object(inat, "_request", side_effect=lambda url, data=None, **k: sent.append((url, data)) or
                               {"results": [{"user": {"id": 99}}]}):
            r = self.client.post(post_url, {"observation": "125", "confirm-FCC00082": "on"})
        self.assertContains(r, "only to your own observations")
        self.assertFalse(any(u.endswith("/observation_field_values") for u, d in sent))

    def test_field_values(self):
        """Field 1207 (Cap Diameter, cm) gets mm converted to cm; field 917 (Gill attachment) gets only an exact match,
        anything else goes to the notes, never the nearest choice (Will, 2026-12-01)."""
        from types import SimpleNamespace
        from .inat import field_value
        mm = SimpleNamespace(properties={"unit": "mm"})
        self.assertEqual(field_value(mm, 1207, "45"), "4.5")
        self.assertEqual(field_value(mm, 1207, "45 mm"), "4.5")
        self.assertEqual(field_value(mm, 1207, "120"), "12")
        self.assertEqual(field_value(mm, 1207, "7.5"), "0.75")
        self.assertEqual(field_value(mm, 1207, "0"), "0")
        for not_one_number in ("40-60", "about 50", "4.5 cm", "", "-3"):
            self.assertIsNone(field_value(mm, 1207, not_one_number), not_one_number)
        self.assertIsNone(field_value(SimpleNamespace(properties={"unit": "µm"}), 1207, "45"))   # only from mm
        gills = SimpleNamespace(properties={})
        self.assertEqual(field_value(gills, 917, "Adnate"), "adnate")
        self.assertEqual(field_value(gills, 917, " Free "), "free")
        for no_exact_match in ("Emarginate (notched)", "Sinuate", "Free - remote", "Adnate, Decurrent", "Decurrent - long"):
            self.assertIsNone(field_value(gills, 917, no_exact_match), no_exact_match)
        self.assertEqual(field_value(gills, 5781, "white"), "white")   # a field with no rule takes the value as written

    @override_settings(INAT_POSTING_ENABLED=True, INAT_FIELDS={"FCC00082": 917, "FCC00019": 1207})
    def test_page_shows_conversions_and_notes(self):
        from . import inat
        self.job.data["draft"] = {**self.DRAFT, "values": [
            {"code": "FCC00082", "values": ["Sinuate"], "photos": [1], "cue": "", "confidence": "clear"},
            {"code": "FCC00019", "values": ["45"], "photos": [1], "cue": "", "confidence": "clear"}]}
        self.job.review = {"complete": True}
        self.job.save()
        session = self.client.session
        session[inat.SESSION_KEY] = {"jwt": "j", "user_id": 7, "login": "me"}
        session.save()
        r = self.client.get(f"/describe/{self.job.pk}/inat/")
        self.assertContains(r, 'name="confirm-FCC00019"')
        self.assertContains(r, "Cap Width: 45 mm (sent as 4.5 cm)")
        self.assertNotContains(r, 'name="confirm-FCC00082"')            # no exact match: not offered for posting
        self.assertContains(r, "Gill Attachment: Sinuate")                # but listed for the notes

    def test_observation_numbers(self):
        from .inat import observation_id
        self.assertEqual(observation_id(" 42 "), 42)
        self.assertEqual(observation_id("https://www.inaturalist.org/observations/42"), 42)
        self.assertIsNone(observation_id("https://evil.example/observations/42"))
        self.assertIsNone(observation_id("42,43"))


class OnePageTests(TestCase):
    """Every character on one page, live CSV and JSON, and Expand all (nolo_mode's suggestion, Will 2026-12-01)."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def snapshot_files(self):
        import csv
        import json
        page = self.client.get("/characters/all/").content.decode()
        raw = self.client.get("/characters/all.csv").content
        rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
        doc = json.loads(self.client.get("/characters/all.json").content)
        return page, raw, rows, doc

    def test_everything_open_on_one_page(self):
        page, raw, rows, doc = self.snapshot_files()
        self.assertEqual(page.count('<article class="entry"'), Character.objects.count())
        self.assertEqual(page.count('<tr id="FCV'), ValueOption.objects.count())
        self.assertNotIn("<details", page)                       # nothing to open: all of it is in the page
        self.assertNotIn("noindex", page)
        self.assertIn("Last updated:", page)
        self.assertIn("No advice about consumption.", page)
        self.assertEqual(len(doc["characters"]), Character.objects.count())
        self.assertEqual(doc["version"], "live")
        self.assertIn("not a release", doc["notice"])
        self.assertEqual({r["character_code"] for r in rows}, set(Character.objects.values_list("code", flat=True)))
        self.assertEqual({r["value_option_code"] for r in rows} - {""}, set(ValueOption.objects.values_list("code", flat=True)))
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))           # UTF-8 with a BOM, so Excel and Numbers read it
        self.assertEqual(rows[0]["created_by"], "")                # items from a release have no creator account
        self.assertIsNone(doc["characters"][0]["created_by"])

    def test_filters_and_links(self):
        cap = Character.objects.get(code="FCC00019").part
        r = self.client.get(f"/characters/all/?part={cap.pk}")
        self.assertContains(r, "noindex")                           # filtered views are not indexed, as on the list
        self.assertEqual(r.content.decode().count('<article class="entry"'), Character.objects.filter(part=cap).count())
        self.assertContains(self.client.get("/characters/?set=all"), 'href="/characters/all/"')
        self.assertContains(self.client.get(f"/characters/?set=all&part={cap.pk}"), "View these on one page")
        self.assertContains(self.client.get("/downloads/"), "fungal_characters_live.csv")
        self.assertContains(self.client.get("/sitemap.xml"), "/characters/all/")

    def test_an_edit_shows_on_the_next_load(self):
        import time
        before = self.snapshot_files()
        from .onepage import snapshot
        built = snapshot()["built"]
        time.sleep(0.01)
        c = Character.objects.get(code="FCC00019")
        c.description = "Edited for the one-page test"
        c.save()
        page, raw, rows, doc = self.snapshot_files()
        self.assertIn("Edited for the one-page test", page)
        self.assertIn("Edited for the one-page test", raw.decode("utf-8-sig"))
        self.assertIn("Edited for the one-page test", [x["definition"] for x in doc["characters"]])
        self.assertGreater(snapshot()["built"], built)              # "Last updated" moves forward
        self.assertGreaterEqual(doc["generated"], before[3]["generated"])

    def test_hidden_and_deleted_never_appear(self):
        from .models import ItemMeta
        self.snapshot_files()
        hidden = Character.objects.get(code="FCC00019")
        ItemMeta.objects.update_or_create(item_type="MrCharacter", item_id=hidden.pk, defaults={"is_hidden": True})
        option = ValueOption.objects.exclude(character=hidden).first()
        ItemMeta.objects.update_or_create(item_type="LookupItem", item_id=option.pk, defaults={"is_hidden": True})
        self.client.force_login(make_admin())                      # not even the admin sees hidden items here
        page, raw, rows, doc = self.snapshot_files()
        for text in (page, raw.decode("utf-8-sig"), json_dumps(doc)):
            self.assertNotIn("FCC00019", text)
            self.assertNotIn(option.code, text)
        gone = Character.objects.filter(value_options__isnull=True).exclude(pk=hidden.pk).first()
        Label.objects.filter(labelable_type=CHARACTER_TYPE, labelable_id=gone.pk).delete()
        CharacterFungusType.objects.filter(character=gone).delete()
        from .models import CoreSequence
        CoreSequence.objects.filter(character=gone).delete()
        gone.delete()
        page, raw, rows, doc = self.snapshot_files()
        for text in (page, raw.decode("utf-8-sig"), json_dumps(doc)):
            self.assertNotIn(gone.code, text)

    def test_names_with_accents_and_symbols_survive(self):
        c = Character.objects.get(code="FCC00019")
        c.name = "Cap Width (Größe µm é)"
        c.save()
        page, raw, rows, doc = self.snapshot_files()
        self.assertIn("Cap Width (Größe µm é)", [r["character"] for r in rows])
        self.assertIn("Cap Width (Größe µm é)", [x["name"] for x in doc["characters"]])

    def test_expand_all_on_folding_pages(self):
        r = self.client.get("/characters/basic/form/")
        if r.status_code == 404:                                     # no Basic set in this test database
            from django.core.management import call_command
            make_admin()
            call_command("setup_basic", "--as", "will", stdout=io.StringIO())
            r = self.client.get("/characters/basic/form/")
        self.assertContains(r, 'class="expand-all no-print" data-target="details.long-options"')
        self.assertContains(r, "expandall.js")
        self.assertContains(r, '<details class="long-options">')     # without JavaScript each list still opens

    def test_character_page_canonical_is_itself(self):
        r = self.client.get("/id/FCC00019")
        self.assertContains(r, '<link rel="canonical" href="https://fungalcharacters.org/id/FCC00019">')


def json_dumps(doc):
    import json
    return json.dumps(doc, ensure_ascii=False)


class OnePageAdditionsTests(TestCase):
    """A–Z jump links, names in published languages, and the photo flag behind its switch (Will, 2026-12-01)."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def test_letters(self):
        r = self.client.get("/characters/all/").content.decode()
        self.assertIn('aria-label="Jump to a letter"', r)
        self.assertIn('href="#letter-C"', r)
        self.assertIn('<h2 class="letter" id="letter-C">C</h2>', r)
        self.assertEqual(r.count('class="letter"'), r.count('href="#letter-'))   # every link has its target
        # One letter only: no jump links, but the letter heading stays, so headings never skip a level.
        one = self.client.get("/characters/all/?q=FCC00019").content.decode()
        self.assertNotIn("Jump to a letter", one)
        self.assertIn('<h2 class="letter"', one)

    def test_csv_cells_never_run_as_formulas(self):
        c = Character.objects.get(code="FCC00019")
        c.description = '=HYPERLINK("http://example.org","x")'
        c.save()
        raw = self.client.get("/characters/all.csv").content.decode("utf-8-sig")
        self.assertIn("\"'=HYPERLINK(", raw)

    def test_unit_shown_once(self):
        from .models import DisplayOption
        width = Character.objects.get(code="FCC00019")
        set_label = __import__("characters.forms", fromlist=["set_label"]).set_label
        set_label("DisplayOption", width.display_option_id, "name", "Number (mm)", "test")
        page = self.client.get("/characters/all/?q=FCC00019").content.decode()
        self.assertIn("Number (mm)</a></dd>", page)                 # the unit is not repeated after it
        elevation = self.client.get("/characters/all/?q=FCC00219").content.decode()
        self.assertIn("unit m<", elevation)

    def test_names_in_published_languages_only(self):
        c = Character.objects.get(code="FCC00019")
        Label.objects.create(labelable_type=CHARACTER_TYPE, labelable_id=c.pk, language="es", label_type="name",
                             text="Anchura del sombrero")
        with override_settings(PUBLISHED_LANGUAGES=["en"]):
            self.assertNotContains(self.client.get("/characters/all/"), "Anchura del sombrero")
        with override_settings(PUBLISHED_LANGUAGES=["en", "es"]):
            self.assertContains(self.client.get("/characters/all/"), "Anchura del sombrero")

    def test_photo_flag_only_when_switched_on(self):
        import json
        from django.core.management import call_command
        call_command("load_photo_access", stdout=io.StringIO())
        with override_settings(RELEASE_PHOTO_FLAG_AND_SCHEMA=False):
            self.assertNotContains(self.client.get("/characters/all/"), "What it takes to observe")
            self.assertNotIn(b"observed_by", self.client.get("/characters/all.csv").content)
            self.assertNotIn(b"observed_by", self.client.get("/characters/all.json").content)
        with override_settings(RELEASE_PHOTO_FLAG_AND_SCHEMA=True):
            r = self.client.get("/characters/all/")
            self.assertContains(r, "What it takes to observe")
            doc = json.loads(self.client.get("/characters/all.json").content)
            gill = next(c for c in doc["characters"] if c["code"] == "FCC00082")
            self.assertEqual(gill["observed_by"], "photo")
            self.assertIn(b"observed_by_reason", self.client.get("/characters/all.csv").content)


class SiteAdminsTests(TestCase):
    """Will and the admins he adds can edit everything; only Will adds or removes admins (Will, 2026-12-01)."""

    def test_make_and_remove_site_admin(self):
        from allauth.mfa.totp.internal.auth import TOTP, generate_totp_secret
        from django.contrib.admin.models import LogEntry
        from .permissions import can_edit
        will = make_admin()                                   # username "will" = settings.SITE_OWNER_USERNAME
        helper = contributor("helper")
        self.client.force_login(will)
        r = self.client.post("/admin/auth/user/", {"action": "make_site_admin", "_selected_action": [helper.pk]})
        self.assertEqual(r.status_code, 302)
        helper.refresh_from_db()
        self.assertTrue(helper.is_superuser and helper.is_staff)
        self.assertTrue(LogEntry.objects.filter(object_id=str(helper.pk), change_message="Made site admin.").exists())
        # A new admin is sent to set up two-factor sign-in before anything else, then can edit release items.
        self.client.force_login(helper)
        self.assertIn("/accounts/2fa/", self.client.get("/characters/").url)
        TOTP.activate(helper, generate_totp_secret())
        self.assertTrue(can_edit(helper, Character.objects.get(code="FCC00019")))
        # Another admin cannot remove Will, change his account, or hand out admin rights.
        third = contributor("third")
        self.client.post("/admin/auth/user/", {"action": "remove_site_admin", "_selected_action": [will.pk]})
        self.client.post("/admin/auth/user/", {"action": "make_site_admin", "_selected_action": [third.pk]})
        will.refresh_from_db(); third.refresh_from_db()
        self.assertTrue(will.is_superuser)
        self.assertFalse(third.is_superuser)
        r = self.client.post(f"/admin/auth/user/{will.pk}/change/", {"username": "will", "is_active": "on"})
        self.assertEqual(r.status_code, 403)                     # Will's account: read-only to other admins
        # Will removes the helper; he cannot remove himself.
        self.client.force_login(will)
        self.client.post("/admin/auth/user/", {"action": "remove_site_admin", "_selected_action": [helper.pk, will.pk]})
        helper.refresh_from_db(); will.refresh_from_db()
        self.assertFalse(helper.is_superuser)
        self.assertTrue(will.is_superuser)


class ReviewFixesTests(TestCase):
    """Fixes from the visitor's-eye review (Will, 2026-12-01)."""

    def test_languages_not_started(self):
        self.assertContains(self.client.get("/languages/"), "Not started")

    def test_unused_value_types_marked(self):
        from .models import DisplayOption
        if not any(d.characters.count() == 0 for d in DisplayOption.objects.all()):
            self.skipTest("every value type is used in this database")
        self.assertContains(self.client.get("/value-types/"), "not used yet")

    def test_scientific_name_shown_once(self):
        c = Character.objects.get(code="FCC00019")
        set_label = __import__("characters.forms", fromlist=["set_label"]).set_label
        set_label(CHARACTER_TYPE, c.pk, "scientific_name", c.name, "test")
        self.assertContains(self.client.get("/id/FCC00019"), "the same as the name")

    def test_phone_menu_button(self):
        r = self.client.get("/")
        self.assertContains(r, 'class="menu-toggle" aria-expanded="false" aria-controls="site-menu"')
        self.assertContains(r, "menu.js")

    def test_maintenance_is_credited(self):
        from django.core.management import call_command
        will = make_admin()
        call_command("rewrite_definitions", "--set", "corrections", stdout=io.StringIO())
        entry = Character.objects.get(code="FCC00270").history.first()
        self.assertEqual(entry.history_user, will)
        Character.history.filter(pk=entry.pk).update(history_user=None)   # an older, uncredited entry
        call_command("credit_history", stdout=io.StringIO())
        self.assertEqual(Character.objects.get(code="FCC00270").history.first().history_user, will)
        self.assertFalse(Character.history.filter(history_user__isnull=True).exclude(
            history_change_reason="As released").exists())


class ApplyReviewTests(TestCase):
    """Will's decisions of 2026-12-01: record-keeping fields hidden, sources corrected."""

    def test_hides_admin_fields_and_is_safe_to_rerun(self):
        from django.core.management import call_command
        from .views import visible
        from django.contrib.auth.models import AnonymousUser
        make_admin()
        call_command("apply_review_2026_12_01", stdout=io.StringIO())
        public = visible(Character, AnonymousUser())
        self.assertFalse(public.filter(part__name="Admin").exists())
        self.assertNotEqual(Character.objects.get(code="FCC00216").display_option.name, "Do Not Display")
        self.assertNotContains(self.client.get("/characters/all/"), "Specimen Storage Location")
        out = io.StringIO()
        call_command("apply_review_2026_12_01", stdout=out)
        self.assertIn("Hidden: 0. Sources corrected: 0.", out.getvalue())


class RecognizedExpertTests(TestCase):
    """Recognized experts may add their own unpublished work as a source; any admin marks them (Will, 2026-12-01)."""

    def setUp(self):
        from .models import SourceType
        from django.utils import timezone
        if not SourceType.objects.filter(name="Unpublished work").exists():
            SourceType.objects.create(name="Unpublished work", created_at=timezone.now(), updated_at=timezone.now())
        self.kind = SourceType.objects.get(name="Unpublished work")

    def add(self, user):
        self.client.force_login(user)
        return self.client.post("/sources/new/", {"title": f"Field notes of {user.username}", "author": "",
                                                  "source_type": self.kind.pk, "reason": "test"})

    def test_only_experts_add_unpublished_work(self):
        from .models import RecognizedExpert, Source
        from .forms import SourceForm
        member = contributor("member")
        self.assertNotIn(self.kind, SourceForm(user=member).fields["source_type"].queryset)
        self.add(member)
        self.assertFalse(Source.objects.filter(title="Field notes of member").exists())
        # Any admin (not only the owner) marks an expert, in the admin, logged.
        helper = make_admin("helper")
        self.client.force_login(helper)
        self.client.post("/admin/auth/user/", {"action": "mark_expert", "_selected_action": [member.pk]})
        self.assertTrue(RecognizedExpert.objects.filter(user=member, marked_by=helper).exists())
        self.add(member)
        source = Source.objects.get(title="Field notes of member")
        self.assertEqual(source.author, "member")                  # credited to the expert when left blank
        r = self.client.get(f"/sources/{source.pk}/")
        self.assertContains(r, "Unpublished work by member, recognized expert.")
        self.client.force_login(helper)
        self.client.post("/admin/auth/user/", {"action": "remove_expert", "_selected_action": [member.pk]})
        self.assertFalse(RecognizedExpert.objects.filter(user=member).exists())


class ImportDefinitionsTests(TestCase):
    def test_refuses_until_approved_and_never_overwrites(self):
        import json, tempfile
        from pathlib import Path
        from unittest import mock
        from django.core.management import call_command
        from django.core.management.base import CommandError
        will = make_admin()
        option = ValueOption.objects.filter(description__isnull=True).first()
        written = ValueOption.objects.exclude(description__isnull=True).exclude(description="").first()
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "data" / "definitions"
            folder.mkdir(parents=True)
            doc = {"batch": 9, "approved": None, "hide": [], "items": [
                {"code": option.code, "name": option.name, "definition": "A test definition.", "source": "Test"},
                {"code": written.code, "name": written.name, "definition": "Should not replace.", "source": "Test"}]}
            (folder / "batch9_import.json").write_text(json.dumps(doc))
            with self.settings(BASE_DIR=Path(tmp)):
                with self.assertRaises(CommandError):
                    call_command("import_definitions", "9", stdout=io.StringIO())
                doc["approved"] = "Will, test"
                (folder / "batch9_import.json").write_text(json.dumps(doc))
                call_command("import_definitions", "9", stdout=io.StringIO())
                call_command("import_definitions", "9", stdout=io.StringIO())
        option.refresh_from_db(); written.refresh_from_db()
        self.assertEqual(option.description, "A test definition.")
        self.assertNotEqual(written.description, "Should not replace.")
        self.assertEqual(option.history.first().history_user, will)


class DefinitionSourceTests(TestCase):
    """Each definition can name where it comes from, linked to the Sources list (Will, 2026-12-01)."""

    def test_shown_linked_and_dropped_when_the_definition_changes(self):
        import json
        from django.core.cache import cache
        from .models import VALUE_TYPE, DefinitionSource, Source, SourceType
        from django.utils import timezone
        cache.clear()
        now = timezone.now()
        glossary = Source.objects.create(title="A Test Glossary", ref="https://example.org/glossary",
                                         source_type=SourceType.objects.first(), created_at=now, updated_at=now)
        option = ValueOption.objects.filter(character__code="FCC00082").first()
        option.description = "Defined for the test."
        option.save()
        DefinitionSource.objects.create(item_type=VALUE_TYPE, item_id=option.pk, source=glossary)
        page = self.client.get("/id/FCC00082")
        self.assertContains(page, f'Definition after <a href="/sources/{glossary.pk}/">A Test Glossary</a>')
        self.assertContains(self.client.get(f"/sources/{glossary.pk}/"), "Definitions written after this source (1)")
        doc = json.loads(self.client.get("/characters/all.json").content)
        gill = next(c for c in doc["characters"] if c["code"] == "FCC00082")
        self.assertEqual(gill["value_options"][0]["definition_source"]["title"], "A Test Glossary")
        self.assertIn(b"value_option_definition_source", self.client.get("/characters/all.csv").content)
        # Someone rewrites the definition: the recorded source no longer applies.
        option.description = "Rewritten by a contributor."
        option.save()
        self.assertFalse(DefinitionSource.objects.filter(item_id=option.pk).exists())


class OriginalListStaysVisibleTests(TestCase):
    """Names from the original XDE / nolo_mode list stay visible (Will, 2026-12-01)."""

    def test_admin_cannot_hide_an_original_character(self):
        from .models import ItemMeta, from_original_list
        self.client.force_login(make_admin())
        original = next(c for c in Character.objects.select_related("source") if from_original_list(c))
        self.client.post(f"/hide/character/{original.pk}/")
        self.assertFalse(ItemMeta.objects.filter(item_type="MrCharacter", item_id=original.pk, is_hidden=True).exists())
        other = next(c for c in Character.objects.select_related("source") if not from_original_list(c))
        self.client.post(f"/hide/character/{other.pk}/")
        self.assertTrue(ItemMeta.objects.filter(item_type="MrCharacter", item_id=other.pk, is_hidden=True).exists())


class PasswordResetTests(TestCase):
    """Setting a password from the emailed link signs the person in; a used link explains itself (Will, 2026-12-01)."""

    def test_reset_then_reopen_the_link(self):
        import re
        from django.core import mail
        from allauth.account.models import EmailAddress
        u = User.objects.create_user("newcomer", email="newcomer@example.org")
        u.set_unusable_password(); u.save()
        EmailAddress.objects.create(user=u, email="newcomer@example.org", primary=True, verified=True)
        self.client.post("/accounts/password/reset/", {"email": "newcomer@example.org"})
        path = "/" + re.search(r"https?://[^/\s]+/(accounts/password/reset/key/\S+)", mail.outbox[-1].body).group(1)
        r = self.client.get(path, follow=True)
        form_url = r.redirect_chain[-1][0]
        r = self.client.post(form_url, {"password1": "Very-long-pass-123!", "password2": "Very-long-pass-123!"}, follow=True)
        self.assertEqual(int(self.client.session["_auth_user_id"]), u.pk)      # signed in straight away
        r = self.client.get(path, follow=True)                                  # the link opened again
        self.assertNotContains(r, "Bad Token")
        self.assertContains(r, "your password is set")
        self.client.logout()
        r = self.client.get(path, follow=True)
        self.assertContains(r, "ask for a new link")
        self.assertContains(r, "No advice about consumption.")


class NavigationTests(TestCase):
    """Menu reaches Describe and How to help; reference lists move to the footer (Will, 2026-12-02)."""

    def test_menu_and_help_page(self):
        r = self.client.get("/")
        nav = r.content.decode().split('class="site-nav"')[1].split("</nav>")[0]
        self.assertIn('href="/describe/"', nav)
        self.assertIn('href="/help/"', nav)
        self.assertNotIn('href="/value-types/"', nav)
        footer = r.content.decode().split('class="site-footer"')[1]
        self.assertIn('href="/value-types/"', footer)
        self.assertIn('href="/thanks/"', footer)
        help_page = self.client.get("/help/")
        self.assertContains(help_page, "Write your definition")
        self.assertContains(help_page, "No advice about consumption.")


class ContributorFormTests(TestCase):
    """The contributor forms explain themselves (2026-12-02)."""

    def test_add_forms_have_instructions_and_linked_help(self):
        self.client.force_login(contributor("helper"))
        r = self.client.get("/characters/new/")
        self.assertContains(r, "Search the list first")
        self.assertContains(r, "Latin name")
        self.assertContains(r, "Recorded as")
        self.assertContains(r, 'aria-describedby="id_name_helptext"')
        self.assertContains(r, 'id="id_name_helptext"')
        self.assertContains(r, "Choose a part")
        r = self.client.get("/id/FCC00082/values/new/")
        self.assertContains(r, "Check the character")
        self.assertContains(r, "No source")
        r = self.client.get("/id/FCC00082/suggest/")
        self.assertContains(r, "Latin name")
        self.assertContains(r, "an admin accepts it")


class RecentChangesGroupingTests(TestCase):
    def test_same_change_to_many_items_is_one_row(self):
        will = make_admin()
        for c in Character.objects.order_by("pk")[:5]:
            c.description = "Bulk test edit"
            c._change_reason, c._history_user = "One reason for all", will
            c.save()
        r = self.client.get("/changes/").content.decode()
        self.assertEqual(r.count("One reason for all"), 1)
        self.assertIn("5 items", r)


from django.utils import timezone  # noqa: E402


class SiteNoticeTests(TestCase):
    """The notice to visitors (Will, 2026-12-02): on every page, hideable for 30 days except on Home, switchable."""

    def test_shows_hides_and_comes_back_when_changed(self):
        from .models import SiteNotice
        self.assertContains(self.client.get("/"), "We need your eyes on this")
        self.assertContains(self.client.get("/"), "Thanks to the people who have gotten us this far.")
        page = self.client.get("/help/")
        self.assertContains(page, "We need your eyes on this")
        version = page.context["site_notice"].version
        r = self.client.post("/notice/hide/", {"next": "/help/", "version": version})
        self.assertEqual(r["Location"], "/help/")
        self.assertNotContains(self.client.get("/help/"), "We need your eyes on this")
        self.assertContains(self.client.get("/"), "We need your eyes on this")          # always on Home
        self.assertEqual(self.client.post("/notice/hide/", {"next": "https://evil.example/"})["Location"], "/")
        notice = SiteNotice.current()
        notice.heading, notice.text = "Please check the cap terms", "Line one.\n\nLine two."
        notice.save()                                                                    # a change shows it again
        page = self.client.get("/help/")
        self.assertContains(page, "Please check the cap terms")
        self.assertContains(page, "<p>Line two.</p>", html=True)
        notice.enabled = False
        notice.save()
        self.assertNotContains(self.client.get("/"), "plea-heading")


class FormPageTests(TestCase):
    """Form pages (2026-12-02): no visitor notice there; plain sign-in labels; Needs review points to suggestions."""

    def test_forms(self):
        for url in ["/feedback/", "/accounts/login/", "/accounts/signup/", "/id/FCC00034/suggest/"]:
            self.assertNotContains(self.client.get(url), "plea-heading", msg_prefix=url)
        self.assertContains(self.client.get("/help/"), "plea-heading")
        login = self.client.get("/accounts/login/")
        self.assertContains(login, "Username or email")
        self.assertContains(login, "Keep me signed in on this device")
        c = Character.objects.get(code="FCC00034")
        self.assertContains(self.client.get(f"/review/character/{c.pk}/"), "/id/FCC00034/suggest/")


class SearchTests(TestCase):
    """Characters search (2026-12-02): best matches first, a definition snippet, help when nothing matches."""

    def test_order_snippet_and_empty(self):
        page = self.client.get("/characters/?q=gill")
        names = [c.name for c in page.context["page"]]
        ranks = [c.rank for c in page.context["page"]]
        self.assertEqual(ranks, sorted(ranks))
        self.assertTrue(names[0].lower().startswith("gill"))
        self.assertContains(page, "Clear")
        self.assertRedirects(self.client.get("/characters/?q=fcc00019"), "/id/FCC00019", fetch_redirect_response=False)
        words = self.client.get("/characters/?set=all&q=gills+attached")   # each word, in any form (2026-12-06)
        self.assertIn("FCC00082", [c.code for c in words.context["page"]])
        self.assertContains(words, "in any order or form")
        empty = self.client.get("/characters/?q=zzzzqq")
        self.assertContains(empty, "No character matches")
        self.assertContains(empty, "lamellae for gills")


class UncertainValuesTests(TestCase):
    """Values the AI was unsure of are counted and marked, to be checked first (2026-12-05)."""

    def test_counted_per_part_and_marked(self):
        from django.contrib.auth.models import AnonymousUser
        from .examples import result_context
        draft = {"photos": [], "suggestions": [], "gaps": [],
                 "values": [{"code": "FCC00082", "values": ["Adnate"], "photos": [1], "cue": "", "confidence": "uncertain"},
                            {"code": "FCC00023", "values": ["brown"], "photos": [1], "cue": "", "confidence": "clear"}]}
        ctx = result_context(AnonymousUser(), draft, {})
        self.assertEqual(ctx["n_uncertain"], 1)
        self.assertEqual(sum(p["uncertain"] for p in ctx["parts"]), 1)
        from django.template.loader import render_to_string
        html = render_to_string("characters/_example_values.html", {"rows": ctx["parts"][0]["rows"] + ctx["parts"][-1]["rows"]})
        self.assertIn('class="is-uncertain"', html)
        self.assertIn('<span class="uncertain">uncertain</span>', html)
