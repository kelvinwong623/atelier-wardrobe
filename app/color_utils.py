"""Color science and fashion color-matching utilities."""

from __future__ import annotations

import colorsys
import math
from typing import Dict, List, Tuple

# Curated fashion color palette: (Name, Hex, undertone, is_neutral)
FASHION_COLORS: List[Tuple[str, str, str, bool]] = [
    ("Obsidian Black", "#18181B", "neutral", True),
    ("Charcoal", "#3F3F46", "cool", True),
    ("Heather Grey", "#9CA3AF", "cool", True),
    ("Silver Mist", "#D1D5DB", "cool", True),
    ("Crisp White", "#FAFAFA", "neutral", True),
    ("Ivory", "#F5F0E6", "warm", True),
    ("Butter Cream", "#F3E5AB", "warm", True),
    ("Sand", "#D6C5B3", "warm", True),
    ("Oatmeal", "#C8B8A6", "warm", True),
    ("Camel", "#C19A6B", "warm", True),
    ("Cognac", "#9A5B32", "warm", True),
    ("Espresso", "#3D2B1F", "warm", True),
    ("Chocolate", "#5C3A21", "warm", True),
    ("Taupe", "#8B7D70", "neutral", True),
    ("Midnight Navy", "#1E293B", "cool", True),
    ("Classic Navy", "#1E3A5F", "cool", True),
    ("Denim Blue", "#4A6FA5", "cool", False),
    ("Slate Blue", "#64748B", "cool", True),
    ("Powder Blue", "#93C5FD", "cool", False),
    ("Cobalt", "#2563EB", "cool", False),
    ("Teal", "#0F766E", "cool", False),
    ("Forest Green", "#1B4332", "cool", False),
    ("Olive", "#556B2F", "warm", True),
    ("Sage", "#8FA98F", "cool", False),
    ("Emerald", "#059669", "cool", False),
    ("Burgundy", "#6B1D2F", "warm", False),
    ("Oxblood", "#4A1525", "warm", False),
    ("Crimson", "#B91C1C", "warm", False),
    ("Terracotta", "#B45309", "warm", False),
    ("Rust", "#9A3412", "warm", False),
    ("Coral", "#E07A5F", "warm", False),
    ("Blush Pink", "#F4C2C2", "warm", False),
    ("Dusty Rose", "#C08497", "cool", False),
    ("Mauve", "#9D758C", "cool", False),
    ("Plum", "#581C87", "cool", False),
    ("Lavender", "#C4B5FD", "cool", False),
    ("Mustard", "#D97706", "warm", False),
    ("Khaki", "#C3B091", "warm", True),
    ("Stone", "#D6D3D1", "neutral", True),
]


def hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    """Parse a #RRGGBB hex string into an (r, g, b) tuple."""
    cleaned = (hex_color or "#3F3F46").strip().lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(ch * 2 for ch in cleaned)
    if len(cleaned) != 6:
        return (63, 63, 70)
    try:
        return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
    except ValueError:
        return (63, 63, 70)


def rgb_to_hsl(r: int, g: int, b: int) -> Tuple[float, float, float]:
    """Convert RGB (0-255) to (hue_deg, sat_pct, light_pct)."""
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    return (h * 360.0, s * 100.0, l * 100.0)


def nearest_fashion_color(hex_color: str) -> Dict[str, object]:
    """Map an arbitrary hex color to the closest curated fashion color."""
    r1, g1, b1 = hex_to_rgb(hex_color)
    best = FASHION_COLORS[0]
    best_dist = float("inf")
    for entry in FASHION_COLORS:
        r2, g2, b2 = hex_to_rgb(entry[1])
        # Weighted Euclidean distance approximates human perception better than raw RGB
        rmean = (r1 + r2) / 2.0
        dr, dg, db = r1 - r2, g1 - g2, b1 - b2
        dist = math.sqrt(
            (2 + rmean / 256.0) * dr * dr + 4 * dg * dg + (2 + (255 - rmean) / 256.0) * db * db
        )
        if dist < best_dist:
            best_dist = dist
            best = entry
    h, s, l = rgb_to_hsl(r1, g1, b1)
    return {
        "name": best[0],
        "canonical_hex": best[1],
        "undertone": best[2],
        "is_neutral": best[3] or s < 16 or l < 14 or l > 92,
        "hue": round(h, 1),
        "saturation": round(s, 1),
        "lightness": round(l, 1),
    }


def is_neutral_color(color_name: str, hex_color: str) -> bool:
    """Return True if a garment color acts as a wardrobe neutral."""
    low_name = (color_name or "").lower()
    neutral_words = (
        "black",
        "white",
        "ivory",
        "cream",
        "grey",
        "gray",
        "charcoal",
        "silver",
        "navy",
        "beige",
        "sand",
        "oatmeal",
        "camel",
        "tan",
        "khaki",
        "taupe",
        "espresso",
        "brown",
        "chocolate",
        "stone",
        "olive",
        "slate",
        "denim",
    )
    if any(w in low_name for w in neutral_words):
        return True
    info = nearest_fashion_color(hex_color)
    return bool(info["is_neutral"])


def hue_distance(h1: float, h2: float) -> float:
    """Shortest angular distance in degrees between two hues."""
    diff = abs(h1 - h2) % 360.0
    return 360.0 - diff if diff > 180.0 else diff


def evaluate_palette_harmony(items: List[Dict[str, object]]) -> Dict[str, object]:
    """
    Evaluate color harmony across a list of garment dicts.

    Returns a dict with score (0-35), harmony_type, explanation, and tips.
    """
    if not items:
        return {"score": 0, "harmony_type": "None", "explanation": "", "tips": []}

    infos = []
    for it in items:
        hx = str(it.get("primary_hex") or "#3F3F46")
        name = str(it.get("primary_color") or "Charcoal")
        meta = nearest_fashion_color(hx)
        meta["item_name"] = it.get("name", "Piece")
        meta["color_name"] = name
        meta["is_neutral"] = is_neutral_color(name, hx)
        infos.append(meta)

    neutrals = [x for x in infos if x["is_neutral"]]
    accents = [x for x in infos if not x["is_neutral"]]
    lightnesses = [float(x["lightness"]) for x in infos]
    contrast_span = max(lightnesses) - min(lightnesses) if lightnesses else 0.0

    tips: List[str] = []
    score = 18.0
    harmony_type = "Balanced Neutrals"

    # Rule 1: 60-30-10 / Neutral Anchoring
    if len(accents) == 0:
        if contrast_span >= 22:
            harmony_type = "High-Contrast Tonal Neutrals"
            score = 32.0
            tips.append("Neutral Value Contrast: Light and dark neutrals create crisp architectural depth.")
        else:
            harmony_type = "Monochromatic Minimalist"
            score = 29.0
            tips.append("Monochromatic Palette: Uniform tones feel intentional and elevated—let fabric texture add interest.")
    elif len(accents) == 1:
        harmony_type = "60-30-10 Neutral Anchoring"
        score = 34.0
        accent_name = accents[0]["color_name"]
        tips.append(f"60-30-10 Rule: Grounded neutrals let {accent_name} act as a deliberate focal accent.")
    elif len(accents) == 2:
        h_diff = hue_distance(float(accents[0]["hue"]), float(accents[1]["hue"]))
        if h_diff <= 25:
            harmony_type = "Tonal / Monochromatic Accent"
            score = 31.0
            tips.append("Tonal Harmony: Two shades in the same color family read cohesive and editorial.")
        elif 25 < h_diff <= 65:
            harmony_type = "Analogous Color Harmony"
            score = 32.0
            tips.append("Analogous Pairing: Adjacent hues on the color wheel transition smoothly.")
        elif 145 <= h_diff <= 180:
            harmony_type = "Complementary Contrast"
            score = 33.0
            tips.append("Complementary Balance: Opposite color temperatures energize the look when anchored by neutrals.")
        elif 110 <= h_diff < 145:
            harmony_type = "Triadic / Editorial Pop"
            score = 26.0
            tips.append("Editorial Contrast: Distinct hues kept wearable by neutral grounding pieces.")
        else:
            harmony_type = "Mixed Hue Tension"
            score = 20.0
    else:
        # 3+ bold non-neutral colors tend to clash unless very close in hue
        unique_hues = [float(a["hue"]) for a in accents]
        spread = max(hue_distance(unique_hues[0], h) for h in unique_hues[1:])
        if spread < 40:
            harmony_type = "Layered Analogous Palette"
            score = 28.0
            tips.append("Tonal Layering: Multiple pieces stay within one cohesive hue slice.")
        else:
            harmony_type = "Busy Multi-Color"
            score = 12.0

    # Rule 2: Undertone harmony (warm vs cool)
    undertones = {x["undertone"] for x in infos if x["undertone"] != "neutral"}
    if len(undertones) == 1:
        ut = next(iter(undertones))
        score += 2.0
        tips.append(f"Undertone Cohesion: Consistent {ut} undertones unify the pieces.")

    # Rule 3: Sandwich Method check (outerwear/top vs shoes lightness or color family)
    by_cat = {str(it.get("category")): it for it in items}
    top_or_outer = by_cat.get("outerwear") or by_cat.get("tops") or by_cat.get("dresses")
    shoes = by_cat.get("shoes")
    if top_or_outer and shoes:
        t_info = nearest_fashion_color(str(top_or_outer.get("primary_hex", "#3F3F46")))
        s_info = nearest_fashion_color(str(shoes.get("primary_hex", "#3F3F46")))
        if abs(float(t_info["lightness"]) - float(s_info["lightness"])) < 18 or (
            t_info["name"] == s_info["name"]
        ):
            score += 2.5
            tips.append("Sandwich Method: Top/outerwear echoes shoe tone, framing the outfit top-to-bottom.")

    # Bonus for value contrast if not already monochrome
    if contrast_span >= 25 and len(items) >= 2:
        score += 1.5

    return {
        "score": round(min(36.0, score), 1),
        "harmony_type": harmony_type,
        "tips": tips,
        "colors": [
            {"name": i["color_name"], "hex": it.get("primary_hex"), "neutral": i["is_neutral"]}
            for i, it in zip(infos, items)
        ],
    }
