# Accessibility

Standard: WCAG 2.2, level AA everywhere, and AAA contrast (at least 7:1) for all text in light and dark modes.
Readability for people with sight issues comes first (docs/DECISIONS.md, "Look and accessibility").

## What the site does
- Typeface Atkinson Hyperlegible (designed for low-vision readers); 18px base text that grows with the browser's text size.
- AAA contrast for all text, links and buttons in both colour schemes; field borders and focus outlines at least 3:1.
- Links always underlined; a thick amber focus outline; a "Skip to content" link; the current page marked in the menu (`aria-current`).
- Large click targets (44px buttons and fields), larger checkboxes.
- Follows the reader's settings: light/dark, more contrast (`prefers-contrast`), reduced motion, Windows high-contrast (`forced-colors`).
- Every form field has a label (visually hidden where the purpose is obvious on screen); every table column has a header.
- The sign-up anti-bot honeypot is hidden with `display: none`, so screen readers and keyboards never reach it (an off-screen field would trap blind users). Audited 2026-11-26: 0 violations.
- Consistent wording: "Sign in", "Sign up", "Sign out" everywhere.

## Accessibility page and feedback (2026-11-26)
- /accessibility/ ("Accessibility" in every page's footer, and a second skip link, "Accessibility help", right after
  "Skip to content"): what the site does, known limits, how to use the site with screen readers, keyboard and zoom,
  links to the official guides (VoiceOver Mac/iPhone, NVDA, Narrator, TalkBack; links checked 2026-11-26).
- A form to report a problem or ask for help: no account and no email address needed; reports go to the admin's
  "Needs review" list as item type "Accessibility" (with the page and, optionally, the tool used). Same hidden
  rate limit as "Needs review". For a reply: contact@fungalcharacters.org.

## Automated audit (run after any change to pages or styles)
Tool: `tools/a11y/audit.js` (axe-core 4.10.3 driven through Chrome). It checks every rule tagged WCAG 2.0/2.1/2.2 A, AA,
AAA and best-practice, in light and dark mode.

Last run 2026-11-25: 24 pages × 2 colour schemes = 48 page views, **0 violations**
(public pages, character, history, value type, source, downloads, thanks, sign-in, sign-up, password reset; and,
signed in: account, add character / value option / value type / source, email, password, two-factor, sessions).
2026-11-30: Downloads and API (with the schema proposal), a description result with the iNaturalist / Mushroom
Observer notes, and the "Add to iNaturalist" page: 4 pages × 2 colour schemes, **0 violations**.
2026-12-01: the same 4 pages after the chemical-test split and the iNaturalist field conversions ("sent as … cm",
notes-only list): **0 violations**.
2026-12-01: All on one page (all and filtered), the characters list (Basic and all), Describe a mushroom, a description
result, Downloads and Home after the one-page list and "Expand all": 8 pages × 2 colour schemes, **0 violations**.
Checked in Chrome: "Expand all" opens and closes every section and Find reaches text in the last one; without
JavaScript no button appears and each section still opens; at 390 px no page scrolls sideways.
2026-12-01 (later): All on one page with A–Z links, letter headings and the photo-flag line, unfiltered and searched:
**0 violations**, light and dark; no sideways scrolling at 390 px.
2026-12-01 (release 1.4.0): Downloads and API with the "For AI tools" sections, Home, All on one page: **0 violations**,
light and dark.
2026-12-01 (review fixes): Home, characters list, a character page, Value types, Languages, Recent changes, Sources:
**0 violations**, light and dark. Phone menu checked at 390 px: header 124 px closed, "Menu" opens all links with
aria-expanded, no sideways scrolling; without JavaScript the full menu shows.
2026-12-05 (AI access fixes, release 1.6.0): API and Downloads with "Using the tool", Help, Home: **0 violations**,
light and dark (local and live); the API page no longer scrolls sideways at 390 px (long code now wraps).
2026-12-05: a description result (own photos) and the worked example with the uncertain tags and shorter phone cards:
**0 violations**, light and dark.
2026-12-06 (phone review fixes): Home, the characters list (pages 1 and 2, word search), Sources as cards, a character page, Feedback, Describe, All on one page, Help: **0 violations**, light and dark (the two pagers got distinct labels after the first run); none scrolls sideways at 390 px.
2026-12-06 (full re-run): 29 public pages on the live site (home, lists, All on one page, Describe a mushroom, two character pages, history, Suggest, Describe from photos, the worked example, sources, downloads, API, help, recent changes, thanks, feedback, languages, value types, documents, accessibility, privacy, sign in, sign up, password reset, a search) and 17 signed-in pages locally (account, add character / value option / value type / source, edit, translate, delete, Describe, suggestions, corrections report, email, password, two-factor, sessions, translate next, a character page): 92 page views, **0 violations**, light and dark.
2026-12-01 (recognized experts): Sources, a source page with the "Unpublished work" note, Add a source (signed in):
**0 violations**, light and dark.
2026-12-01 (definition sources): two character pages, a source page with its definitions list, All on one page:
**0 violations**, light and dark.
2026-12-01 (clearer character pages, reset page): a character page, All on one page, the characters list, Home, a used
password link: **0 violations**, light and dark.
2026-12-02 (value options as a list): two character pages, the characters list: **0 violations**, light and dark.
2026-12-02 (How to help, new menu): How to help, Home, Describe: **0 violations**, light and dark; phone menu still 124 px
closed with all links when open.
2026-12-02 (contributor forms, signed in as an ordinary contributor): Add a character, Add a value option, Suggest a
change, Your account: **0 violations**, light and dark.
2026-12-02 (grouped Recent changes, phone list, Sources, Sign up): **0 violations**, light and dark; no sideways
scrolling at 390 px on the list, Recent changes or Sources.
2026-12-28 (Describe from photos removed: Home, How to help, Privacy, Describe a mushroom, a character page, API,
Downloads): **0 violations**, light and dark.
Not audited: Django's own admin pages (used only by the admin).

How to run (Claude runs it): start Chrome headless with `--remote-debugging-port=9333`, then
`cd tools/a11y && npm install && node audit.js 9333 http://localhost:8000 - / /characters/ ...`
(pass a session id instead of `-` to audit signed-in pages).

## Checked by hand
- Layout at phone width (390 px) on the main pages after each change (no sideways scrolling except inside wide data tables, which scroll on their own). Run the audit at phone width too where the layout differs.
- Keyboard: every link, button and field reachable in order; focus always visible.

## Still to do
- Test with VoiceOver (Mac/iPhone) and NVDA (Windows) before launch.
- Re-run the audit when other languages are added (see docs/I18N_PLAN.md).
