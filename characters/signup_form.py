"""allauth's sign-up form with the agreement checkbox moved last, just above the Sign Up button.

Its own module: allauth's form imports ACCOUNT_SIGNUP_FORM_CLASS (characters.forms), so it cannot live there.
"""
from allauth.account.forms import SignupForm
from django.utils.translation import gettext_lazy as _


class SiteSignupForm(SignupForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "username" in self.fields:   # 2026-12-02: say up front that the username is public
            self.fields["username"].help_text = _("Shown publicly on everything you add. You can sign in with it or "
                                                  "with your email address.")
        if "agree" in self.fields:
            self.order_fields([name for name in self.fields if name != "agree"] + ["agree"])
