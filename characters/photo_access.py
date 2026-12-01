"""What it takes to observe each character: can a photo show it, or does it need a microscope, a field chemical test,
laboratory analysis, smell or taste, a measurement, or something else (Will, 2026-11-30; chemical test split into field
chemical test and laboratory analysis, Will, 2026-12-01)? Reviewed twice by fresh-context reviewers and published
(Will, 2026-12-01; settings.RELEASE_PHOTO_FLAG_AND_SCHEMA). Admins keep it up to date in the Django admin.

The draft is made by rule from the release data (observation method, value type, unit), with the exceptions named
below by permanent code, each with a one-line reason. "Doubtful" marks the cases a person should decide.
`manage.py draft_photo_access` writes the draft to data/proposals/photo_access_draft.csv; `load_photo_access` loads it into
the website table PhotoAccess."""
import csv

from django.conf import settings
from django.utils.translation import gettext_lazy as _

PHOTO, MICROSCOPE, FIELD_CHEMICAL, LABORATORY, SMELL_TASTE, MEASUREMENT, OTHER = (
    "photo", "microscope", "field_chemical_test", "laboratory_analysis", "smell_taste", "measurement", "other")
CHOICES = [
    (PHOTO, _("Visible in photos")),
    (MICROSCOPE, _("Needs microscope")),
    (FIELD_CHEMICAL, _("Needs field chemical test")),
    (LABORATORY, _("Needs laboratory analysis")),
    (SMELL_TASTE, _("Needs smell or taste")),
    (MEASUREMENT, _("Needs measurement")),
    (OTHER, _("Other")),
]
KEYS = [key for key, _label in CHOICES]
LABELS_EN = {PHOTO: "Visible in photos", MICROSCOPE: "Needs microscope", FIELD_CHEMICAL: "Needs field chemical test",
             LABORATORY: "Needs laboratory analysis",
             SMELL_TASTE: "Needs smell or taste", MEASUREMENT: "Needs measurement", OTHER: "Other"}
DRAFT_FILE = settings.BASE_DIR / "data" / "proposals" / "photo_access_draft.csv"
FIELDS = ["code", "name", "access", "reason", "doubtful", "checked"]

BY_METHOD = {
    "Admin": (OTHER, "Record keeping about the collection, not a feature of the fungus."),
    "Micro": (MICROSCOPE, "Seen only under a microscope."),
    "Micro Chemical Test": (MICROSCOPE, "A reagent mount examined under a microscope."),
    "Chemosystematics and Laboratory Chemical Tests": (LABORATORY, "Needs laboratory chemical analysis."),
    "Field Chemical Test": (FIELD_CHEMICAL,
                            "Needs a drop of reagent (such as KOH) on the tissue; the color reaction is then observed."),
    "Aroma and Taste": (SMELL_TASTE, "Observed by smell or taste, which photos cannot record."),
    "DNA": (LABORATORY, "Needs DNA sequencing."),
    "Mating Compatibility": (LABORATORY, "Needs mating tests on cultures in a laboratory."),
    "Culture": (LABORATORY, "Needs a culture grown in a laboratory."),
}
UNITS = {
    "mm": "A measurement in mm; a photo with a ruler gives at best an estimate.",
    "µm": "Measured under a microscope.",
    "g": "Needs weighing.",
    "count": "Needs counting on the specimen; a clear photo may allow an estimate.",
    "°C": "Needs a thermometer reading.",
    "%": "Needs an instrument reading.",
    "pH": "Needs a pH test of the soil.",
    "m": "Needs an altimeter or GPS reading.",
    "decimal degrees": "Needs a GPS reading.",
    "per mm": "Needs counting against a scale, usually with a hand lens.",
}

HANDLING = "Found by handling the specimen (touching, peeling, bending or cutting), not by looking."
TIME = "Seen by watching the fungus over time or across ages; one set of photos seldom shows it."
BRUISE = "Visible only if the photos show a bruised, handled or cut area after the color has had time to change."
MOISTURE = "Visible only if the fungus was in that state (wet, moist or dry) when photographed."
CLOSE = "Seen with a hand lens; a sharp close-up photo may show it."
CUT = "The response to a cut or streak shows if photographed afterwards; the cut is made by hand."
SURFACE = "Most options are visible; some (such as pruinose, granulose, fimbriate) need a hand lens or a sharp close-up."
UNDEFINED_TEXTURE = "No definition: texture may mean the look (photo) or the feel (handling)."
LATEX = "Visible only in a photo taken right after a fresh cut; a photo cannot show that latex is absent."
RANGE = "A range compiled from records of many finds, not one reading."
NOT_SEEN = "Known from records or study, not from the fungus itself."

# Exceptions to the rules above: code -> (access, reason, doubtful).
# The 70 doubtful cases were settled on 2026-12-01: Will approved Claude's recommendations for the first batch
# (CHECKED_BY_WILL) and asked Claude to apply the same logic to the rest: "Visible in photos" when a photo can show it
# (the AI leaves it out when the photos do not); otherwise what judging it needs (touch, watching over time, more than
# one find, a microscope). Only CHECKED_BY_WILL count as checked by a person; all still get full verification before
# publishing.
EXCEPTIONS = {
    # Whole fungus
    "FCC00012": (PHOTO, "How many fruitbodies are present; a wide photo of the site shows part of it.", False),
    "FCC00014": (OTHER, NOT_SEEN, False),
    "FCC00205": (OTHER, "A video file, not a character read from the fungus.", False),
    "FCC00236": (OTHER, "A photo file, not a character read from the fungus.", False),
    "FCC00237": (OTHER, "A photo file, not a character read from the fungus.", False),
    "FCC00231": (OTHER, TIME, False),
    "FCC00234": (PHOTO, BRUISE, False),
    "FCC00235": (PHOTO, BRUISE, False),
    "FCC00239": (OTHER, "Needs darkness; a long-exposure photo in the dark may show it.", False),
    "FCC00240": (OTHER, TIME, False),
    "FCC00249": (OTHER, TIME, False),
    "FCC00250": (OTHER, TIME, False),
    "FCC00255": (PHOTO, "Aborted fruitbodies can be seen if present, but may be mistaken for young ones.", False),
    "FCC00260": (OTHER, NOT_SEEN, False),
    "FCC00720": (OTHER, "Needs observing over years, or growth layers seen in a cut section.", False),
    "FCC00731": (OTHER, HANDLING, False),
    # Cap
    "FCC00028": (PHOTO, BRUISE, False),
    "FCC00029": (PHOTO, MOISTURE, False),
    "FCC00030": (PHOTO, MOISTURE, False),
    "FCC00031": (OTHER, "Most options (viscid, glutinous, greasy) are judged by touch; shine alone cannot tell them apart.", False),
    "FCC00032": (PHOTO, MOISTURE, False),
    "FCC00037": (OTHER, HANDLING, False),
    "FCC00051": (OTHER, HANDLING, False),
    "FCC00053": (OTHER, HANDLING, False),
    "FCC00058": (PHOTO, MOISTURE, False),
    "FCC00059": (PHOTO, MOISTURE, False),
    "FCC00062": (PHOTO, "A visible burn-like darkening of the surface.", False),
    # Latex
    "FCC00068": (PHOTO, BRUISE, False),
    "FCC00071": (PHOTO, BRUISE, False),
    # Gills
    "FCC00085": (MICROSCOPE, "Whether gills make spores is confirmed by microscope or a spore print.", False),
    "FCC00086": (MICROSCOPE, "Whether gills make spores is confirmed by microscope or a spore print.", False),
    "FCC00102": (OTHER, "No definition; waxiness is usually judged by feel.", False),
    "FCC00103": (PHOTO, "Dry look shows in photos; the feel needs touch.", False),
    # Veil
    "FCC00113": (OTHER, HANDLING, False),
    "FCC00115": (OTHER, TIME, False),
    "FCC00120": (OTHER, TIME, False),
    "FCC00124": (OTHER, HANDLING, False),
    "FCC00125": (OTHER, TIME, False),
    "FCC00130": (OTHER, TIME, False),
    "FCC00135": (OTHER, TIME, False),
    # Stem
    "FCC00151": (PHOTO, BRUISE, False),
    "FCC00152": (PHOTO, BRUISE, False),
    "FCC00153": (PHOTO, MOISTURE, False),
    "FCC00154": (PHOTO, MOISTURE, False),
    "FCC00156": (OTHER, HANDLING, False),
    "FCC00191": (OTHER, HANDLING, False),
    "FCC00199": (PHOTO, "A visible burn-like darkening of the surface.", False),
    # Habitat and ecology
    "FCC00206": (PHOTO, "Visible if the photos show the surroundings.", False),
    "FCC00209": (PHOTO, "Visible if the photos show the trees; identifying them may need more.", False),
    "FCC00210": (OTHER, "An association needs more than one find; a photo shows only what grows nearby.", False),
    "FCC00211": (OTHER, NOT_SEEN, False),
    "FCC00212": (OTHER, NOT_SEEN, False),
    "FCC00213": (OTHER, NOT_SEEN, False),
    "FCC00214": (OTHER, NOT_SEEN, False),
    "FCC00215": (OTHER, "Where it was found; recorded by the collector, not seen in the fungus.", False),
    "FCC00216": (OTHER, NOT_SEEN, False),
    "FCC00220": (OTHER, "Needs examining the soil.", False),
    "FCC00225": (OTHER, NOT_SEEN, False),
    "FCC00241": (PHOTO, "Visible if the photos show the fungus in water.", False),
    "FCC00242": (OTHER, "Needs knowing the site's recent snowmelt; sometimes visible as nearby snow.", False),
    "FCC00243": (OTHER, "Needs knowing the site's fire history; sometimes visible as burnt ground.", False),
    # Pores and tubes
    "FCC00723": (PHOTO, "Visible in a photo of the cut tube layer.", False),
    "FCC00724": (OTHER, HANDLING, False),
    # Low magnification
    "FCC00267": (PHOTO, CLOSE, False),
    "FCC00268": (PHOTO, CLOSE, False),
    "FCC00269": (PHOTO, CLOSE, False),
    "FCC00270": (PHOTO, CLOSE, False),
    "FCC00271": (PHOTO, CLOSE, False),
    # Gasteroid structures
    "FCC00691": (PHOTO, "Hairs on the surface; a close-up may show them, small ones need a lens.", False),
    # Chemical analysis records that are not themselves results
    "FCC00408": (OTHER, "Records how a laboratory test was made.", False),
    "FCC00409": (OTHER, "Records what was tested.", False),
    "FCC00410": (LABORATORY, "Needs DNA sequencing.", False),
    # Numbers that are not simple measurements
    # After the independent review (2026-11-30)
    "FCC00233": (OTHER, "Fragile, normal or tough: found by handling.", False),
    "FCC00189": (PHOTO, "How the surface tissue looks (peeling up or down).", False),
    "FCC00204": (OTHER, TIME, False),
    "FCC00109": (OTHER, TIME, False),
    "FCC00111": (OTHER, TIME, False),
    "FCC00261": (PHOTO, "Flesh thickness shows in a photo of a cut fruitbody.", False),
    "FCC00049": (PHOTO, "Striations can be counted in a clear photo.", False),
    "FCC00184": (PHOTO, "Striations can be counted in a clear photo.", False),
    "FCC00217": (OTHER, "Where it was found (GPS); recorded by the collector, not seen in the fungus.", False),
    "FCC00218": (OTHER, "Where it was found (GPS); recorded by the collector, not seen in the fungus.", False),
    "FCC00219": (OTHER, "Where it was found (GPS); recorded by the collector, not seen in the fungus.", False),
    "FCC00207": (PHOTO, "Its definition covers habitat and substrate, which photos of the surroundings show; the name suggests more.", False),
    "FCC00066": (PHOTO, LATEX, False),
    "FCC00067": (PHOTO, LATEX, False),
    "FCC00070": (OTHER, "How much latex flows is judged by watching the cut; a photo shows only a moment of it.", False),
    "FCC00073": (OTHER, "How much latex flows is judged by watching the cut; a photo shows only a moment of it.", False),
    "FCC00081": (OTHER, "Found by lifting the thread with a needle or forceps.", False),
    "FCC00095": (MICROSCOPE, "Its definition says the edge color comes from cheilocystidia, which a microscope confirms.", False),
    "FCC00101": (MICROSCOPE, "Its definition says the edge color is not from cystidia, which a microscope confirms.", False),
    "FCC00060": (PHOTO, "Visible if the cuticle is peeled or the cap carefully cut, then photographed.", False),
    "FCC00055": (PHOTO, CUT, False),
    "FCC00099": (PHOTO, CUT, False),
    "FCC00198": (PHOTO, CUT, False),
    "FCC00133": (OTHER, "Presence of a volva shows in photos; its transitional attributes need several ages.", False),
    "FCC00738": (PHOTO, "Most options are visible; Soft and Hard need touch.", False),
    "FCC00742": (OTHER, "No definition: for polypores texture usually means the feel (corky, leathery, woody).", False),
    "FCC00264": (OTHER, "No definition: texture may mean the feel, which photos cannot show.", False),
    "FCC00266": (OTHER, "No definition: texture may mean the feel, which photos cannot show.", False),
    "FCC00682": (PHOTO, "A small cord inside a peridiole; needs a hand lens or dissection.", False),
    "FCC00244": (OTHER, RANGE, False),
    "FCC00245": (OTHER, RANGE, False),
    "FCC00246": (OTHER, RANGE, False),
    "FCC00247": (OTHER, RANGE, False),
    "FCC00238": (OTHER, "Needs an ultraviolet lamp; a photo taken under UV would show it.", False),
    "FCC00061": (OTHER, HANDLING, False),
    "FCC00258": (OTHER, "Known from several collections, never from one find.", False),
    "FCC00421": (LABORATORY, "Needs DNA sequencing.", False),
    "FCC00425": (LABORATORY, "Needs DNA sequencing.", False),
    "FCC00313": (OTHER, "Records how the spores were measured.", False),
    "FCC00314": (OTHER, "Records how many spores were measured.", False),
    "FCC00040": (PHOTO, SURFACE, False),
    "FCC00097": (PHOTO, SURFACE, False),
    "FCC00155": (PHOTO, SURFACE, False),
}

# After the second independent review (2026-12-01): values and reasons corrected; the reasons now say when a photo
# shows a character only after a cut, a print or a particular state.
CUT_OPEN = "Visible in a photo of the fungus cut open (the cut is made by hand)."
EXCEPTIONS.update({
    "FCC00217": (MEASUREMENT, "Needs a GPS reading; photos' own location data is removed.", False),
    "FCC00218": (MEASUREMENT, "Needs a GPS reading; photos' own location data is removed.", False),
    "FCC00219": (MEASUREMENT, "Needs an altimeter or GPS reading.", False),
    "FCC00040": (PHOTO, "Most options are visible; Pruinose, Granulose and Pulverulent may need a close-up, and Viscid "
                        "and Glutinous are judged by touch.", False),
    "FCC00155": (PHOTO, "Most options are visible; Pruinose, Granulose and Pulverulent may need a close-up, and Viscid "
                        "and Glutinous are judged by touch.", False),
    "FCC00097": (PHOTO, "Visible in a close-up of the gill edges; Fimbriate and Serrulate may need a hand lens.", False),
    "FCC00032": (PHOTO, "Visible if the photos show the cap drying in zones (two-toned), or show it both wet and dry.",
                 False),
    "FCC00682": (PHOTO, "A small cord inside a peridiole; a sharp close-up of an opened peridiole may show it.", False),
    "FCC00085": (MICROSCOPE, "Whether the gills make spores is checked under a microscope; a spore print gives a hint.",
                 False),
    "FCC00086": (MICROSCOPE, "Whether the gills make spores is checked under a microscope; a spore print gives a hint.",
                 False),
    "FCC00095": (MICROSCOPE, "The colored edge shows in photos, but this character is about cheilocystidia causing it, "
                             "which needs a microscope.", False),
    "FCC00101": (MICROSCOPE, "The pigmented edge shows in photos, but this character is about it not coming from "
                             "cystidia, which needs a microscope.", False),
    "FCC00058": (PHOTO, "Visible in a photo of the cut cap flesh, if the fungus was moist then.", False),
    "FCC00059": (PHOTO, "Visible in a photo of the cut cap flesh, if the fungus was dry then.", False),
    "FCC00083": (PHOTO, "Visible in a photo of a spore print, which is made by hand beforehand.", False),
    **{code: (PHOTO, CUT_OPEN, False) for code in (
        "FCC00159", "FCC00197", "FCC00732", "FCC00733", "FCC00736", "FCC00149", "FCC00730", "FCC00735",
        "FCC00664", "FCC00665", "FCC00666", "FCC00667", "FCC00677", "FCC00686", "FCC00687", "FCC00688", "FCC00689",
        "FCC00694")},
})

# Seen and approved by Will himself (2026-12-01, first batch of the doubtful cases).
CHECKED_BY_WILL = {"FCC00028", "FCC00151", "FCC00152", "FCC00234", "FCC00235", "FCC00068", "FCC00071", "FCC00066",
                   "FCC00067", "FCC00070", "FCC00073"}

VISIBLE = {
    "color": "A color, visible in good photos (light and camera can shift it).",
    "media": "A photo or video file, not a character read from the fungus.",
}


def draft(character):
    """(access, reason, doubtful) for one character from the release JSON."""
    code = character["code"]
    if code in EXCEPTIONS:
        return EXCEPTIONS[code]
    method, kind, unit = character["observation_method"], character["value_type"], character["unit"]
    if kind in ("odor", "taste"):
        return SMELL_TASTE, "Observed by smell or taste, which photos cannot record.", False
    if method in BY_METHOD:
        access, reason = BY_METHOD[method]
        return access, reason, False
    if unit == "µm":
        return MICROSCOPE, UNITS[unit], False
    if unit in UNITS:
        return MEASUREMENT, UNITS[unit], False
    if kind == "media":
        return OTHER, VISIBLE["media"], False
    if kind == "color":
        return PHOTO, VISIBLE["color"], False
    if method in ("Macro", "Low Magnification", "Photo and Video"):
        return PHOTO, "A visible feature of the fungus or its surroundings.", False
    return OTHER, "No rule applies; needs a person's decision.", True


def draft_all(release_doc):
    return [{"code": c["code"], "name": c["name"], **dict(zip(("access", "reason", "doubtful"), draft(c))),
             "checked": c["code"] in CHECKED_BY_WILL} for c in release_doc["characters"]]


def write_draft(rows, path=DRAFT_FILE):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow(dict(r, doubtful="yes" if r["doubtful"] else "", checked="yes" if r.get("checked") else ""))


def read_draft(path=DRAFT_FILE):
    """{code: {"access", "reason", "doubtful", "checked"}} from the draft file; {} if there is none."""
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return {r["code"]: {"access": r["access"], "reason": r["reason"], "doubtful": r["doubtful"] == "yes",
                           "checked": r.get("checked") == "yes"}
                for r in csv.DictReader(f)}
