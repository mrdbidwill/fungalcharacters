"""Definitions written afresh on 2026-11-29, replacing wording that matched pages that are not public domain
(a site's mushroom morphology pages, and for FCC00653 a Wikipedia article)."""
import json

_SURFACE = {
    "Smooth": "Even and plain, with no relief or noticeable texture.",
    "Uneven": "Irregular in level, with bumps or hollows.",
    "Rugose": "Distinctly wrinkled.",
    "Rugulose": "Finely or faintly wrinkled.",
    "Rivulose": "Marked with fine winding lines or cracks, like streams on a map; some authors mean concentric cracks near the cap edge.",
    "Scrobiculate": "Marked with shallow pits or small depressions.",
    "Warty": "Bearing small raised warts or patches; in some fungi these are left by the universal veil.",
    "Virgate": "Streaked, typically with fine lines of a different color.",
    "Hygrophanous": "Changing color with water content: darker and water-soaked when moist, paler and opaque on drying.",
    "Sericeous": "Silky, often with a soft sheen from fine flattened fibers.",
    "Fibrillose": "Covered with, or made up of, visible fine fibers.",
    "Squamose": "Bearing scales.",
    "Squarrose": "Rough with scales whose tips stand out or curve back.",
    "Pulverulent": "Looking dusted with fine powder.",
    "Granulose": "Covered with small grains.",
    "Furfuraceous": "Covered with small flakes like bran.",
    "Zonate": "Marked with concentric bands that differ in color or texture.",
    "Areolate": "Broken by cracks into small patches, like dried mud.",
    "Rimose": "Split by cracks, often running outward toward the edge.",
    "Laccate": "Looking varnished or polished.",
    "Viscid": "Tacky or sticky to the touch, especially when moist.",
    "Glutinous": "Coated with a thick layer of slime.",
    "Glabrous - Hairy": "Lacking hairs, whether or not otherwise textured.",
    "Velvety - Hairy": "Like velvet: a dense pile of very short soft hairs.",
    "Pubescent - Hairy": "Downy, with short, fine, soft hairs.",
    "Canescent - Hairy": "Hoary: a fine pale down gives a whitish or grayish cast.",
    "Floccose - Hairy": "Bearing loose, cottony or woolly tufts.",
    "Tomentose - Hairy": "Covered with a dense, matted, woolly layer of hairs.",
    "Hispid - Hairy": "Rough with stiff, bristly hairs.",
    "Hirsute - Hairy": "Shaggy with long, rather stiff hairs.",
    "Villose - Hairy": "Bearing long, soft hairs that are not matted.",
    "Strigose - Hairy": "Bearing long, coarse, sharp bristles, often lying in one direction.",
}
OPTIONS = {}
for code, name in zip(range(116, 142), [
        "Smooth", "Uneven", "Rugose", "Rugulose", "Rivulose", "Warty", "Hygrophanous", "Sericeous", "Fibrillose",
        "Squarrose", "Pulverulent", "Zonate", "Rimose", "Laccate", "Viscid", "Glutinous", "Glabrous - Hairy",
        "Velvety - Hairy", "Pubescent - Hairy", "Canescent - Hairy", "Floccose - Hairy", "Tomentose - Hairy",
        "Hispid - Hairy", "Hirsute - Hairy", "Villose - Hairy", "Strigose - Hairy"]):
    OPTIONS[f"FCV{code:05d}"] = (name, _SURFACE[name])
for code, name in zip(range(319, 350), [
        "Uneven", "Rugose", "Rugulose", "Rivulose", "Scrobiculate", "Warty", "Virgate", "Hygrophanous", "Sericeous",
        "Fibrillose", "Squamose", "Squarrose", "Pulverulent", "Granulose", "Furfuraceous", "Zonate", "Areolate",
        "Rimose", "Laccate", "Viscid", "Glutinous", "Glabrous - Hairy", "Velvety - Hairy", "Pubescent - Hairy",
        "Canescent - Hairy", "Floccose - Hairy", "Tomentose - Hairy", "Hispid - Hairy", "Hirsute - Hairy",
        "Villose - Hairy", "Strigose - Hairy"]):
    OPTIONS[f"FCV{code:05d}"] = (name, _SURFACE[name])
for number, name, text in [
    (142, "Straight", "Seen in section, the edge continues the line of the cap without turning up or down."),
    (143, "Decurved", "The edge bends gently downward."),
    (144, "Incurved", "The edge bends down and in toward the stem."),
    (145, "Involute", "The edge is rolled under, toward the gills; also called inrolled."),
    (146, "Arched", "Between stem and edge the cap rises in an arch."),
    (147, "Uplifted", "The edge is raised above its earlier level; also called elevated."),
    (148, "Revolute", "The edge is rolled back and upward, away from the gills."),
    (149, "Exceeding", "The edge reaches out beyond the ends of the gills."),
    (164, "Entire", "The edge runs evenly, without waves, scallops, teeth, splits or grooves."),
    (165, "Striate", "Marked near the edge with fine radial lines, often following the gills; some show only when moist."),
    (166, "Sulcate", "Grooved near the edge, more deeply than striate but not folded like plicate."),
    (167, "Plicate", "Folded into radial pleats, like a fan."),
    (168, "Eroded", "Irregularly worn or nibbled, as from age or insects."),
    (169, "Lacerate", "Torn into many small ragged splits."),
    (170, "Undulating - Hairy", "Wavy, rising and falling around the edge."),
    (171, "Crenate - Hairy", "Scalloped, with small rounded teeth."),
    (172, "Serrate - Hairy", "Toothed like a saw, with sharp points."),
    (240, "Superior", "High on the stem, close to the cap."),
    (241, "Apical", "Somewhere in the upper half of the stem."),
    (242, "Median", "About halfway up the stem."),
    (243, "Inferior", "On the lower part of the stem."),
    (244, "Basal", "At or very near the foot of the stem."),
    (261, "Flaring", "The ring spreads upward and outward from the stem, like a funnel."),
    (262, "Pendant", "The ring hangs down like a skirt."),
    (263, "Double Rings", "Two separate rings, or one ring with two distinct layers."),
    (264, "Ring Zone", "No membrane remains, only a band of fibers or a mark where the veil was attached."),
    (265, "Cortinate", "Having a cortina, a veil of fine cobweb-like threads."),
    (266, "Stellate", "The underside of the ring breaks into patches in a star or cogwheel pattern."),
    (267, "Floccose", "The veil is soft and cottony."),
    (268, "Peronate", "The veil sheathes the lower stem like a boot or stocking."),
]:
    OPTIONS[f"FCV{number:05d}"] = (name, text)

# Options citing nolo_mode's list whose wording also appears on the same site (which copied which is not known).
for number, name, text in [
    (55, "Depressed", "The central part of the cap is broadly sunken below the surface around it."),
    (58, "Cuspidate", "Rising to a sharp, pointed peak at the center."),
    (61, "Umbilicate", "Having a small pit at the center, shaped like a navel."),
    (90, "Furfuraceous", "Scurfy: sprinkled with small flakes like bran."),
    (91, "Granulose", "Roughened by a covering of tiny grains."),
    (92, "Pruinose", "Having a very fine, frost-like bloom, usually whitish."),
    (109, "Areolate", "Divided by cracks into a pattern of small blocks."),
    (152, "Appendiculate", "Shreds of veil stay attached and hang from the cap edge."),
    (160, "Split", "The edge has deep cracks or clefts."),
    (200, "Collared", "The gills join a small ring of tissue around the stem and do not reach the stem itself."),
    (305, "Smooth", "Even and plain, with no relief or noticeable texture."),
]:
    OPTIONS[f"FCV{number:05d}"] = (name, text)

CHARACTERS = {
    "FCC00653": ("Endoperidium", "In a fruit body with a wall of more than one layer, such as an earthstar, the innermost "
                                 "layer: the sac that directly encloses the spore mass (gleba)."),
}
