"""Corrections from the review of the photo flag (Will, 2026-12-01). Each entry gives its own reason."""

REASON = "Correction (Will, 2026-12-01)."
SPELLING = "Spelling: \"Automate\" corrected to \"Atomate\" (Will, 2026-12-01)."
BLANK = "Placeholder definition removed; left blank until a cited source is found (Will, 2026-12-01)."

ATOMATE = "Own words after R.E. Halling, Glossary (NYBG, 2013) and FungiOz glossary (2014) (Will, 2026-12-01)."
MICACEOUS = "Own words after the FungiOz illustrated glossary (2014) (Will, 2026-12-01)."
# Sources, quoted exactly (checked 2026-12-01):
#   Halling, Glossary, (c) 2013 (sweetgum.nybg.org/science/projects/boletineae, Glossary.pdf):
#     "Atomate - covered with minute, shining, point-like particles."
#   FungiOz, "Fungi Surfaces - Illustrated glossary", Copyright 2014 (www.fungioz.com):
#     "Atomate: Finely powdered surface"; "Micaceous: Covered with glistening pinheads"

OPTIONS = {
    "FCV00110": ("Atomate", "Dotted with tiny shining points, as if finely powdered.", ATOMATE),
    "FCV00111": ("Micaceous", "Bearing small glistening particles, like flakes of mica.", MICACEOUS),
}

CHARACTERS = {
    "FCC00270": ("Atomate Structures", "Whether the surface is dotted with tiny shining points, so that it looks "
                                       "finely powdered.", ATOMATE),
    "FCC00271": ("Micaceous Structures", "Whether the surface bears small glistening particles that look like flakes "
                                         "of mica.", MICACEOUS),
    "FCC00655": ("Peridial Segments", "", BLANK),
    "FCC00661": ("Ostiole", "", BLANK),
}
