"""AI garment scanning (Gemini Vision + Local Smart Scan) and fashion outfit engine."""

from __future__ import annotations

import itertools
import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from app.color_utils import evaluate_palette_harmony, nearest_fashion_color

CATEGORIES = ("tops", "bottoms", "outerwear", "dresses", "shoes", "accessories")

TREND_PROFILES: Dict[str, Dict[str, Any]] = {
    "balanced": {
        "label": "Current Mix (2026 Editorial)",
        "description": "Balanced modern styling blending clean tailoring, relaxed proportions, and tonal layers.",
        "preferred_colors": ["ivory", "espresso", "navy", "charcoal", "camel", "burgundy", "olive", "cream", "denim"],
        "preferred_fits": ["relaxed", "tailored", "straight", "boxy", "regular"],
        "preferred_tags": ["minimal", "tailored", "classic", "casual", "elevated", "layered"],
        "tip": "Modern Editorial Balance: Clean anchor pieces paired with one relaxed or tactile element.",
    },
    "quiet-luxury": {
        "label": "Quiet Luxury & Tailoring",
        "description": "Understated tonal neutrals, crisp tailoring, cashmere/wool textures, and zero loud logos.",
        "preferred_colors": ["ivory", "cream", "oatmeal", "camel", "espresso", "charcoal", "navy", "black", "stone", "taupe"],
        "preferred_fits": ["tailored", "relaxed", "wide", "straight"],
        "preferred_tags": ["minimal", "tailored", "classic", "elevated", "smart", "knit", "linen", "wool"],
        "tip": "Quiet Luxury: Stick to rich neutrals and let drape, texture, and tailoring do the talking.",
    },
    "90s-relaxed": {
        "label": "90s Relaxed Heritage",
        "description": "Straight or wide-leg denim, boxy tees, vintage leather or suede layers, and clean retro sneakers.",
        "preferred_colors": ["denim", "white", "black", "grey", "navy", "espresso", "burgundy", "olive"],
        "preferred_fits": ["relaxed", "boxy", "wide", "straight", "oversized"],
        "preferred_tags": ["vintage", "90s", "denim", "casual", "street", "retro", "relaxed"],
        "tip": "90s Heritage Proportion: Ground a boxy or relaxed top with straight-leg denim and clean low-profile shoes.",
    },
    "utility-earth": {
        "label": "Utility & Gorpcore Edge",
        "description": "Earth-toned layers, weatherproof technical shells, cargo/utility textures, and sturdy footwear.",
        "preferred_colors": ["olive", "sage", "khaki", "sand", "charcoal", "black", "rust", "terracotta", "forest"],
        "preferred_fits": ["relaxed", "oversized", "regular"],
        "preferred_tags": ["utility", "gorpcore", "outdoor", "technical", "cargo", "street", "layered"],
        "tip": "Utility Styling: Pair rugged earth tones or technical outerwear with clean neutral base layers.",
    },
    "espresso-burgundy": {
        "label": "Espresso, Burgundy & Cream",
        "description": "2026 standout palette: deep espresso and wine/burgundy tones softened with butter cream or ivory.",
        "preferred_colors": ["espresso", "chocolate", "burgundy", "oxblood", "ivory", "butter", "cream", "camel", "sand"],
        "preferred_fits": ["tailored", "relaxed", "regular"],
        "preferred_tags": ["editorial", "elevated", "date", "autumn", "smart", "classic"],
        "tip": "Espresso & Burgundy Trend: Swap stark black for rich espresso brown or oxblood, brightened with warm ivory.",
    },
    "smart-athleisure": {
        "label": "Smart Athleisure",
        "description": "Structured coats or crisp overshirts layered cleanly over relaxed knits, joggers, or sleek sneakers.",
        "preferred_colors": ["grey", "black", "white", "navy", "sage", "stone", "charcoal"],
        "preferred_fits": ["relaxed", "slim", "regular", "boxy"],
        "preferred_tags": ["athleisure", "sporty", "minimal", "casual", "travel", "comfort"],
        "tip": "High-Low Sport Chic: Elevate comfortable basics by topping them with a structured jacket or trench.",
    },
    "preppy-layered": {
        "label": "Preppy Layered",
        "description": "Crisp oxfords, fine knits draped or layered, tailored chinos/pleated bottoms, and loafers.",
        "preferred_colors": ["navy", "powder", "ivory", "camel", "burgundy", "forest", "khaki", "white"],
        "preferred_fits": ["regular", "tailored", "relaxed"],
        "preferred_tags": ["preppy", "ivy", "classic", "smart", "layered", "knit"],
        "tip": "Modern Prep: Contrast crisp shirting with textured knitwear and heritage loafers or clean sneakers.",
    },
}


def _extract_json_block(text: str) -> Dict[str, Any]:
    """Parse JSON from a Gemini response that may include markdown fences."""
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_match = re.search(r"(\{.*\})", cleaned, re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(1)
    return json.loads(cleaned)


def _call_gemini(
    api_key: str,
    prompt: str,
    image_b64: Optional[str] = None,
    mime_type: str = "image/jpeg",
    timeout: int = 20,
) -> Optional[Dict[str, Any]]:
    """Call Gemini 2.5 Flash API and return parsed JSON object if successful."""
    if not api_key:
        return None
    parts: List[Dict[str, Any]] = [{"text": prompt}]
    if image_b64:
        parts.append({"inline_data": {"mime_type": mime_type or "image/jpeg", "data": image_b64}})

    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "temperature": 0.25,
            "responseMimeType": "application/json",
        },
    }
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash:generateContent?key={api_key.strip()}"
    )
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        candidates = body.get("candidates") or []
        if not candidates:
            return None
        text_parts = candidates[0].get("content", {}).get("parts", [])
        combined = "\n".join(p.get("text", "") for p in text_parts)
        return _extract_json_block(combined)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError, ValueError):
        return None


def _normalize_garment_fields(raw: Dict[str, Any], fallback_hex: str = "#3F3F46") -> Dict[str, Any]:
    """Sanitize AI or user garment categorization into valid schema values."""
    cat = str(raw.get("category", "tops")).lower().strip()
    if cat not in CATEGORIES:
        alias = {
            "top": "tops",
            "shirt": "tops",
            "shirts": "tops",
            "bottom": "bottoms",
            "pants": "bottoms",
            "jeans": "bottoms",
            "coat": "outerwear",
            "jacket": "outerwear",
            "dress": "dresses",
            "shoe": "shoes",
            "footwear": "shoes",
            "accessory": "accessories",
        }
        cat = alias.get(cat, "tops")

    primary_hex = str(raw.get("primary_hex") or fallback_hex).strip()
    if not re.match(r"^#[0-9a-fA-F]{6}$", primary_hex):
        primary_hex = fallback_hex
    color_meta = nearest_fashion_color(primary_hex)
    primary_color = str(raw.get("primary_color") or color_meta["name"]).strip()

    secondary_hex = str(raw.get("secondary_hex") or "").strip()
    secondary_color = str(raw.get("secondary_color") or "").strip()
    if secondary_hex and not secondary_color:
        secondary_color = str(nearest_fashion_color(secondary_hex)["name"])

    formality = raw.get("formality", 2)
    try:
        formality = max(1, min(5, int(formality)))
    except (TypeError, ValueError):
        formality = 2

    seasons = raw.get("seasons") or ["spring", "summer", "fall"]
    if isinstance(seasons, str):
        seasons = [s.strip().lower() for s in seasons.split(",") if s.strip()]
    valid_seasons = [s for s in seasons if s in ("spring", "summer", "fall", "winter")]
    if not valid_seasons:
        valid_seasons = ["spring", "fall"]

    try:
        temp_min = int(raw.get("temp_min_f", 50))
        temp_max = int(raw.get("temp_max_f", 78))
    except (TypeError, ValueError):
        temp_min, temp_max = 50, 78
    if temp_min > temp_max:
        temp_min, temp_max = temp_max, temp_min

    weather_tags = raw.get("weather_tags") or []
    if isinstance(weather_tags, str):
        weather_tags = [w.strip().lower() for w in weather_tags.split(",") if w.strip()]

    style_tags = raw.get("style_tags") or []
    if isinstance(style_tags, str):
        style_tags = [t.strip().lower() for t in style_tags.split(",") if t.strip()]

    return {
        "name": str(raw.get("name") or f"{primary_color} {cat[:-1].title()}").strip()[:80],
        "category": cat,
        "subcategory": str(raw.get("subcategory") or "").strip()[:50],
        "primary_color": primary_color[:40],
        "primary_hex": primary_hex.upper(),
        "secondary_color": secondary_color[:40],
        "secondary_hex": secondary_hex.upper() if re.match(r"^#[0-9a-fA-F]{6}$", secondary_hex) else "",
        "pattern": str(raw.get("pattern") or "Solid").strip()[:40],
        "fabric": str(raw.get("fabric") or "Cotton").strip()[:40],
        "fit": str(raw.get("fit") or "Regular").strip()[:30],
        "formality": formality,
        "seasons": valid_seasons,
        "temp_min_f": max(-10, min(110, temp_min)),
        "temp_max_f": max(-10, min(115, temp_max)),
        "weather_tags": weather_tags[:6],
        "style_tags": style_tags[:8],
        "notes": str(raw.get("notes") or "").strip()[:300],
    }


def _local_smart_scan(
    filename: str = "",
    hint: str = "",
    dominant_hex: str = "#3F3F46",
    secondary_hex: str = "",
) -> Dict[str, Any]:
    """Heuristic + color-science garment classifier when Gemini API key is not configured."""
    text = f"{filename} {hint}".lower()
    color_info = nearest_fashion_color(dominant_hex)
    color_name = str(color_info["name"])
    sec_name = str(nearest_fashion_color(secondary_hex)["name"]) if secondary_hex else ""

    # Keyword rules for category + subcategory + clothing defaults
    rules = [
        # (keywords, category, subcategory, fabric, formality, seasons, tmin, tmax, weather_tags, style_tags)
        (("trench", "overcoat", "parka", "puffer", "coat"), "outerwear", "Coat", "Wool Blend", 3, ["fall", "winter"], 20, 58, ["windproof", "insulated"], ["classic", "layered", "tailored"]),
        (("blazer", "suit jacket", "sport coat"), "outerwear", "Blazer", "Wool", 4, ["spring", "fall", "winter"], 45, 72, [], ["tailored", "smart", "minimal"]),
        (("jacket", "bomber", "windbreaker", "anorak", "denim jacket", "leather"), "outerwear", "Jacket", "Cotton Twill", 2, ["spring", "fall"], 42, 68, ["windproof"], ["casual", "layered", "street"]),
        (("cardigan", "hoodie", "sweatshirt", "pullover", "sweater", "knit", "crewneck", "turtleneck"), "tops", "Knitwear / Sweater", "Knit Cotton", 2, ["fall", "winter", "spring"], 38, 66, ["insulated"], ["cozy", "layered", "casual"]),
        (("oxford", "button", "blouse", "dress shirt", "polo"), "tops", "Button-Up Shirt", "Cotton", 3, ["spring", "summer", "fall"], 52, 82, ["breathable"], ["smart", "classic", "tailored"]),
        (("tee", "t-shirt", "tshirt", "tank", "camisole", "top", "shirt"), "tops", "T-Shirt / Top", "Cotton", 1, ["spring", "summer", "fall"], 60, 95, ["breathable"], ["casual", "minimal", "everyday"]),
        (("jean", "denim"), "bottoms", "Jeans", "Denim", 2, ["spring", "fall", "winter"], 30, 78, [], ["casual", "denim", "90s", "everyday"]),
        (("chino", "trouser", "slack", "pleated", "pant"), "bottoms", "Trousers", "Cotton Twill", 3, ["spring", "summer", "fall", "winter"], 40, 82, [], ["tailored", "smart", "minimal"]),
        (("short", "bermuda"), "bottoms", "Shorts", "Cotton / Linen", 1, ["summer", "spring"], 70, 105, ["breathable"], ["casual", "summer"]),
        (("skirt", "midi", "maxi"), "bottoms", "Skirt", "Viscose / Cotton", 3, ["spring", "summer", "fall"], 55, 88, ["breathable"], ["elevated", "chic"]),
        (("jogger", "sweatpant", "legging", "track"), "bottoms", "Active / Lounge Pants", "Fleece / Tech", 1, ["fall", "winter", "spring"], 35, 72, [], ["athleisure", "comfort", "sporty"]),
        (("dress", "jumpsuit", "romper", "gown"), "dresses", "Dress", "Cotton / Silk Blend", 3, ["spring", "summer", "fall"], 58, 90, ["breathable"], ["elevated", "chic"]),
        (("sneaker", "trainer", "runner"), "shoes", "Sneakers", "Leather / Mesh", 1, ["spring", "summer", "fall", "winter"], 30, 95, [], ["casual", "athleisure", "everyday"]),
        (("boot", "chelsea", "combat"), "shoes", "Boots", "Leather", 3, ["fall", "winter", "spring"], 15, 65, ["water-resistant"], ["classic", "utility", "layered"]),
        (("loafer", "oxford shoe", "derby", "heel", "flat", "pump", "mule"), "shoes", "Dress Shoes / Loafers", "Leather", 4, ["spring", "summer", "fall"], 42, 85, [], ["tailored", "smart", "quiet-luxury"]),
        (("sandal", "slide", "flip"), "shoes", "Sandals", "Leather / Rubber", 1, ["summer"], 72, 105, ["breathable"], ["summer", "casual"]),
        (("scarf", "beanie", "hat", "cap", "belt", "bag", "tote", "watch", "sunglass"), "accessories", "Accessory", "Mixed", 2, ["spring", "summer", "fall", "winter"], 15, 100, [], ["finishing-touch", "minimal"]),
    ]

    matched = None
    for rule in rules:
        if any(kw in text for kw in rule[0]):
            matched = rule
            break

    if matched:
        _, cat, subcat, fabric, formality, seasons, tmin, tmax, wtags, stags = matched
        if "linen" in text:
            fabric = "Linen"
            wtags = list(set(wtags + ["breathable"]))
        elif "wool" in text or "cashmere" in text:
            fabric = "Wool / Cashmere"
            wtags = list(set(wtags + ["insulated"]))
        elif "rain" in text or "gore" in text or "shell" in text:
            wtags = list(set(wtags + ["waterproof", "windproof"]))
        if "oversized" in text or "boxy" in text:
            fit = "Oversized"
        elif "relaxed" in text or "wide" in text:
            fit = "Relaxed"
        elif "slim" in text or "fitted" in text:
            fit = "Slim"
        elif "tailored" in text:
            fit = "Tailored"
        else:
            fit = "Regular"
        name = f"{color_name} {subcat}"
    else:
        cat = "tops"
        subcat = "Casual Top"
        fabric = "Cotton"
        formality = 2
        seasons = ["spring", "summer", "fall"]
        tmin, tmax = 52, 82
        wtags = ["breathable"]
        stags = ["everyday", "minimal"]
        fit = "Regular"
        name = f"{color_name} Everyday Piece"

    pattern = "Solid"
    for p_kw, p_name in (
        ("stripe", "Striped"),
        ("plaid", "Plaid"),
        ("check", "Checked"),
        ("floral", "Floral"),
        ("polka", "Polka Dot"),
        ("knit", "Textured Knit"),
        ("rib", "Ribbed"),
        ("camo", "Camo"),
    ):
        if p_kw in text:
            pattern = p_name
            break

    normalized = _normalize_garment_fields(
        {
            "name": name,
            "category": cat,
            "subcategory": subcat,
            "primary_color": color_name,
            "primary_hex": color_info["canonical_hex"],
            "secondary_color": sec_name,
            "secondary_hex": secondary_hex,
            "pattern": pattern,
            "fabric": fabric,
            "fit": fit,
            "formality": formality,
            "seasons": seasons,
            "temp_min_f": tmin,
            "temp_max_f": tmax,
            "weather_tags": wtags,
            "style_tags": stags,
            "notes": "Auto-categorized via Local Color & Smart Scan. Adjust any field manually if needed.",
        },
        fallback_hex=dominant_hex,
    )
    normalized["ai_source"] = "local-smart-scan"
    normalized["ai_confidence"] = 0.72 if matched else 0.55
    return normalized


def analyze_garment(
    image_b64: Optional[str],
    mime_type: str = "image/jpeg",
    filename: str = "",
    hint: str = "",
    dominant_hex: str = "#3F3F46",
    secondary_hex: str = "",
    gemini_api_key: str = "",
) -> Dict[str, Any]:
    """
    Scan a clothing image and return structured wardrobe metadata.

    Uses Gemini Vision when an API key is provided; falls back seamlessly to
    Local Color & Smart Scan so the user always gets instant categorization.
    """
    api_key = (gemini_api_key or os.environ.get("GEMINI_API_KEY", "")).strip()
    if api_key and image_b64:
        prompt = (
            "You are an expert fashion archivist and wardrobe stylist. "
            "Analyze the clothing item in this photo and return ONLY a JSON object with these exact keys:\n"
            '{\n'
            '  "name": "concise 2-5 word item title e.g. Navy Merino Crewneck Sweater",\n'
            '  "category": "one of: tops, bottoms, outerwear, dresses, shoes, accessories",\n'
            '  "subcategory": "specific type e.g. Crewneck Sweater, Straight Jeans, Trench Coat, Loafers",\n'
            '  "primary_color": "refined fashion color name e.g. Midnight Navy, Ivory, Camel, Charcoal",\n'
            '  "primary_hex": "#RRGGBB hex of main garment color",\n'
            '  "secondary_color": "secondary color name or empty string",\n'
            '  "secondary_hex": "#RRGGBB or empty string",\n'
            '  "pattern": "Solid, Striped, Plaid, Floral, Textured Knit, Graphic, etc.",\n'
            '  "fabric": "likely material e.g. Cotton, Denim, Wool, Linen, Leather, Technical Nylon",\n'
            '  "fit": "one of: Slim, Regular, Relaxed, Oversized, Tailored, Boxy",\n'
            '  "formality": 1 to 5 integer (1=athletic/lounge, 2=casual, 3=smart-casual, 4=business/dressy, 5=formal),\n'
            '  "seasons": ["subset of spring, summer, fall, winter"],\n'
            '  "temp_min_f": integer minimum comfortable Fahrenheit temperature,\n'
            '  "temp_max_f": integer maximum comfortable Fahrenheit temperature,\n'
            '  "weather_tags": ["subset of waterproof, water-resistant, windproof, insulated, breathable"],\n'
            '  "style_tags": ["3 to 5 style keywords e.g. minimal, quiet-luxury, 90s, tailored, utility, preppy"],\n'
            '  "notes": "one short styling tip for wearing this piece"\n'
            '}\n'
            + (f"User hint/label: {hint}\n" if hint else "")
        )
        ai_raw = _call_gemini(api_key, prompt, image_b64=image_b64, mime_type=mime_type)
        if ai_raw:
            normalized = _normalize_garment_fields(ai_raw, fallback_hex=dominant_hex)
            normalized["ai_source"] = "gemini"
            normalized["ai_confidence"] = 0.94
            return normalized

    return _local_smart_scan(
        filename=filename,
        hint=hint,
        dominant_hex=dominant_hex,
        secondary_hex=secondary_hex,
    )


def _infer_occasion_target(occasion: str) -> Tuple[float, str, List[str]]:
    """Infer target formality (1-5), label, and bonus tags from free-text occasion."""
    low = (occasion or "").lower().strip()
    if not low:
        return (2.3, "Everyday Versatile", ["casual", "everyday", "minimal"])

    mapping = [
        (("wedding", "gala", "cocktail", "black tie", "formal", "ceremony"), 4.6, "Formal / Special Event", ["formal", "elevated", "tailored"]),
        (("interview", "presentation", "client", "boardroom", "conference", "work", "office", "business"), 3.6, "Work / Smart Tailored", ["tailored", "smart", "classic", "minimal"]),
        (("date", "dinner", "gallery", "museum", "theater", "bar", "night out", "anniversary"), 3.2, "Date / Evening Out", ["elevated", "chic", "date", "tailored"]),
        (("brunch", "coffee", "lunch", "shopping", "casual", "hangout", "weekend", "walk"), 2.0, "Casual Daytime", ["casual", "everyday", "90s", "relaxed"]),
        (("gym", "workout", "run", "hike", "errand", "flight", "travel", "airport"), 1.3, "Active / Travel Comfort", ["athleisure", "sporty", "comfort", "utility", "travel"]),
        (("rain", "commute", "outdoor", "festival", "concert"), 2.1, "Outdoor / All-Weather", ["utility", "layered", "street"]),
    ]
    for keywords, target_form, label, tags in mapping:
        if any(k in low for k in keywords):
            return (target_form, label, tags)
    return (2.5, occasion.title(), ["elevated", "casual"])


def _score_weather_fit(
    items: List[Dict[str, Any]], temp_f: int, condition: str
) -> Tuple[float, List[str]]:
    """Score how well an outfit handles temperature and weather conditions (0-24)."""
    score = 16.0
    tips: List[str] = []
    cond = (condition or "mild").lower()

    has_outer = any(i["category"] == "outerwear" for i in items)
    all_weather_tags = {tag for i in items for tag in i.get("weather_tags", [])}
    all_text = " ".join(
        f"{i.get('name','')} {i.get('subcategory','')} {i.get('fabric','')}".lower()
        for i in items
    )

    # Temperature range compatibility per piece
    in_range_count = 0
    for it in items:
        tmin = int(it.get("temp_min_f", 45))
        tmax = int(it.get("temp_max_f", 82))
        if tmin - 5 <= temp_f <= tmax + 5:
            in_range_count += 1
        elif temp_f < tmin - 12 or temp_f > tmax + 12:
            score -= 3.5
    if items:
        score += (in_range_count / len(items)) * 4.0

    # Cold / layering logic
    if temp_f <= 58:
        if has_outer:
            score += 3.5
            tips.append(f"Thermal Layering: Outerwear included for {temp_f}°F temperatures.")
        else:
            score -= 5.0
    elif temp_f >= 78:
        if has_outer:
            score -= 5.5
        if "breathable" in all_weather_tags or any(f in all_text for f in ("linen", "cotton", "short")):
            score += 3.0
            tips.append(f"Warm-Weather Breathability: Lightweight fabrics keep {temp_f}°F comfortable.")

    # Condition-specific rules
    if cond in ("rainy", "snowy"):
        if "waterproof" in all_weather_tags or "water-resistant" in all_weather_tags:
            score += 3.5
            tips.append(f"Weather Protection: Water-resistant piece selected for {cond} conditions.")
        elif has_outer:
            score += 1.0
        else:
            score -= 4.0
        if "sandal" in all_text or "suede" in all_text:
            score -= 5.0
    elif cond == "windy":
        if "windproof" in all_weather_tags or has_outer:
            score += 2.5
            tips.append("Wind-Ready Layer: Outer layer blocks wind chill.")
    elif cond in ("hot", "humid"):
        if "wool" in all_text or "fleece" in all_text:
            score -= 6.0
        elif "breathable" in all_weather_tags:
            score += 2.5

    return (round(max(0.0, min(24.0, score)), 1), tips)


def _score_occasion_fit(
    items: List[Dict[str, Any]], occasion: str
) -> Tuple[float, List[str]]:
    """Score formality match and cross-piece formality cohesion (0-20)."""
    target_form, occ_label, occ_tags = _infer_occasion_target(occasion)
    formalities = [int(i.get("formality", 2)) for i in items]
    avg_form = sum(formalities) / len(formalities)
    form_diff = abs(avg_form - target_form)
    score = max(4.0, 15.0 - form_diff * 4.0)

    # Penalize jarring formality gap (e.g. level 1 gym piece + level 5 formal piece)
    spread = max(formalities) - min(formalities)
    if spread >= 3:
        score -= 3.5
    elif spread <= 1:
        score += 2.5

    # Tag alignment bonus
    item_tags = {
        t.lower()
        for i in items
        for t in (i.get("style_tags") or [])
    }
    overlap = len(item_tags.intersection(occ_tags))
    score += min(3.0, overlap * 1.2)

    tips = [f"Occasion Fit ({occ_label}): Piece formalities align at {avg_form:.1f}/5."]
    return (round(max(0.0, min(20.0, score)), 1), tips)


def _score_proportion_texture(items: List[Dict[str, Any]]) -> Tuple[float, List[str]]:
    """Score silhouette balance and fabric texture contrast (0-10)."""
    score = 6.0
    tips: List[str] = []
    by_cat = {i["category"]: i for i in items}
    top = by_cat.get("tops")
    bottom = by_cat.get("bottoms")
    outer = by_cat.get("outerwear")

    if top and bottom:
        tf = str(top.get("fit", "Regular")).lower()
        bf = str(bottom.get("fit", "Regular")).lower()
        if (tf in ("relaxed", "oversized", "boxy") and bf in ("slim", "tailored", "regular", "straight")) or (
            bf in ("relaxed", "wide", "straight") and tf in ("slim", "tailored", "regular")
        ):
            score += 2.0
            tips.append("Proportion Balance: Contrasting volumes between top and bottom create an intentional silhouette.")
        elif outer and str(outer.get("fit", "")).lower() in ("tailored", "relaxed"):
            score += 1.5

    fabrics = {str(i.get("fabric", "")).lower() for i in items if i.get("fabric")}
    if len(fabrics) >= 2:
        score += 2.0
        tips.append("Texture Contrast: Mixing materials (e.g., denim, knit, leather, cotton) adds visual richness.")

    return (round(min(10.0, score), 1), tips)


def _score_trend_fit(items: List[Dict[str, Any]], trend_key: str) -> Tuple[float, List[str]]:
    """Score alignment with selected 2026 fashion trend (0-10)."""
    profile = TREND_PROFILES.get(trend_key, TREND_PROFILES["balanced"])
    score = 4.5
    for it in items:
        cname = str(it.get("primary_color", "")).lower()
        fit = str(it.get("fit", "")).lower()
        tags = [str(t).lower() for t in (it.get("style_tags") or [])]
        if any(pc in cname for pc in profile["preferred_colors"]):
            score += 1.0
        if fit in profile["preferred_fits"]:
            score += 0.6
        if any(pt in tags for pt in profile["preferred_tags"]):
            score += 0.8
    return (round(min(10.0, score), 1), [profile["tip"]])


def _build_swap_options(
    combo: List[Dict[str, Any]],
    by_cat: Dict[str, List[Dict[str, Any]]],
) -> Dict[str, List[Dict[str, Any]]]:
    """Return alternative wardrobe items per category so user can swap pieces."""
    selected_ids = {i["id"] for i in combo}
    swaps: Dict[str, List[Dict[str, Any]]] = {}
    for it in combo:
        cat = it["category"]
        alts = [cand for cand in by_cat.get(cat, []) if cand["id"] not in selected_ids]
        swaps[cat] = [
            {
                "id": a["id"],
                "name": a["name"],
                "primary_color": a["primary_color"],
                "primary_hex": a["primary_hex"],
                "image_data": a.get("image_data") or a.get("image_path") or "",
            }
            for a in alts[:8]
        ]
    return swaps


def recommend_outfits(
    wardrobe: List[Dict[str, Any]],
    occasion: str = "",
    temp_f: int = 68,
    condition: str = "mild",
    trend: str = "balanced",
    anchor_item_id: Optional[str] = None,
    limit: int = 3,
    gemini_api_key: str = "",
) -> Dict[str, Any]:
    """
    Generate ranked outfit recommendations from the user's wardrobe.

    Evaluates color harmony, weather/temperature suitability, occasion formality,
    silhouette proportion, and current fashion trends.
    """
    if not wardrobe:
        return {"outfits": [], "missing_categories": list(CATEGORIES), "trend_info": TREND_PROFILES.get(trend, TREND_PROFILES["balanced"])}

    by_cat: Dict[str, List[Dict[str, Any]]] = {c: [] for c in CATEGORIES}
    for item in wardrobe:
        cat = item.get("category", "tops")
        if cat in by_cat:
            by_cat[cat].append(item)

    anchor_item = next((i for i in wardrobe if i["id"] == anchor_item_id), None)

    need_outer = temp_f <= 62 or condition.lower() in ("rainy", "snowy", "windy")
    outer_choices: List[Optional[Dict[str, Any]]] = (
        by_cat["outerwear"] if (need_outer and by_cat["outerwear"]) else [None] + by_cat["outerwear"][:4]
    )
    if temp_f >= 78 and condition.lower() not in ("rainy", "windy"):
        outer_choices = [None]

    shoe_choices: List[Optional[Dict[str, Any]]] = by_cat["shoes"] if by_cat["shoes"] else [None]
    acc_choices: List[Optional[Dict[str, Any]]] = [None] + by_cat["accessories"][:3]

    candidates: List[List[Dict[str, Any]]] = []

    # Separates combinations: tops x bottoms x outerwear x shoes
    if by_cat["tops"] and by_cat["bottoms"]:
        tops = by_cat["tops"][:10]
        bottoms = by_cat["bottoms"][:10]
        for top, bottom, outer, shoe, acc in itertools.product(
            tops, bottoms, outer_choices[:5], shoe_choices[:5], acc_choices[:3]
        ):
            combo = [top, bottom]
            if outer:
                combo.append(outer)
            if shoe:
                combo.append(shoe)
            if acc:
                combo.append(acc)
            candidates.append(combo)

    # Dress combinations: dresses x outerwear x shoes
    if by_cat["dresses"]:
        for dress, outer, shoe, acc in itertools.product(
            by_cat["dresses"][:8], outer_choices[:5], shoe_choices[:5], acc_choices[:3]
        ):
            combo = [dress]
            if outer:
                combo.append(outer)
            if shoe:
                combo.append(shoe)
            if acc:
                combo.append(acc)
            candidates.append(combo)

    # Fallback if user only has partial wardrobe (e.g. only tops + shoes)
    if not candidates:
        available_cats = [c for c in ("tops", "bottoms", "outerwear", "dresses", "shoes", "accessories") if by_cat[c]]
        if available_cats:
            pools = [by_cat[c][:4] for c in available_cats]
            for tup in itertools.product(*pools):
                candidates.append(list(tup))

    if anchor_item:
        anchored = [c for c in candidates if any(it["id"] == anchor_item["id"] for it in c)]
        if anchored:
            candidates = anchored

    scored: List[Dict[str, Any]] = []
    for combo in candidates[:1200]:
        color_res = evaluate_palette_harmony(combo)
        wx_score, wx_tips = _score_weather_fit(combo, temp_f, condition)
        occ_score, occ_tips = _score_occasion_fit(combo, occasion)
        prop_score, prop_tips = _score_proportion_texture(combo)
        trend_score, trend_tips = _score_trend_fit(combo, trend)

        total = round(color_res["score"] + wx_score + occ_score + prop_score + trend_score, 1)
        all_tips = list(dict.fromkeys(color_res["tips"] + wx_tips + prop_tips + occ_tips + trend_tips))

        scored.append(
            {
                "items": combo,
                "score": min(100.0, total),
                "breakdown": {
                    "color": color_res["score"],
                    "weather": wx_score,
                    "occasion": occ_score,
                    "proportion": prop_score,
                    "trend": trend_score,
                },
                "harmony_type": color_res["harmony_type"],
                "color_palette": color_res["colors"],
                "tips_applied": all_tips[:6],
                "item_ids": [i["id"] for i in combo],
            }
        )

    scored.sort(key=lambda x: x["score"], reverse=True)

    # Pick diverse top outfits (ensure core garments vary when possible)
    picked: List[Dict[str, Any]] = []
    seen_cores = set()
    for entry in scored:
        core_ids = tuple(
            sorted(
                i["id"]
                for i in entry["items"]
                if i["category"] in ("tops", "bottoms", "dresses")
            )
        )
        if core_ids in seen_cores and len(scored) > limit * 2:
            continue
        seen_cores.add(core_ids)
        entry["swap_options"] = _build_swap_options(entry["items"], by_cat)
        picked.append(entry)
        if len(picked) >= limit:
            break

    # Fill up to limit if wardrobe is small
    if len(picked) < limit:
        picked_sigs = {tuple(p["item_ids"]) for p in picked}
        for entry in scored:
            sig = tuple(entry["item_ids"])
            if sig not in picked_sigs:
                entry["swap_options"] = _build_swap_options(entry["items"], by_cat)
                picked.append(entry)
                picked_sigs.add(sig)
            if len(picked) >= limit:
                break

    # Optional Gemini editorial polish on top outfits
    api_key = (gemini_api_key or os.environ.get("GEMINI_API_KEY", "")).strip()
    if api_key and picked:
        summary_payload = [
            {
                "index": idx,
                "pieces": [f"{i['name']} ({i['primary_color']}, {i['fabric']}, {i['fit']})" for i in o["items"]],
                "harmony": o["harmony_type"],
            }
            for idx, o in enumerate(picked)
        ]
        prompt = (
            "You are a modern personal fashion stylist. Write one crisp, practical 2-sentence styling insight "
            f"for each outfit below tailored to: Occasion='{occasion or 'Everyday'}', Temp={temp_f}F, "
            f"Weather={condition}, Trend='{TREND_PROFILES.get(trend, TREND_PROFILES['balanced'])['label']}'.\n"
            f"Outfits: {json.dumps(summary_payload)}\n"
            'Return ONLY JSON: {"notes": ["note 0", "note 1", "note 2"]}'
        )
        ai_notes = _call_gemini(api_key, prompt, timeout=12)
        if ai_notes and isinstance(ai_notes.get("notes"), list):
            for idx, note in enumerate(ai_notes["notes"][: len(picked)]):
                if isinstance(note, str) and note.strip():
                    picked[idx]["stylist_note"] = note.strip()

    for idx, o in enumerate(picked):
        if not o.get("stylist_note"):
            pieces_str = " + ".join(i["name"] for i in o["items"][:3])
            o["stylist_note"] = (
                f"{o['harmony_type']}: {pieces_str} balances color, {temp_f}°F comfort, "
                f"and {TREND_PROFILES.get(trend, TREND_PROFILES['balanced'])['label']} proportions."
            )
        o["rank"] = idx + 1

    missing = [c for c in ("tops", "bottoms", "shoes") if not by_cat[c] and not by_cat["dresses"]]
    return {
        "outfits": picked,
        "missing_categories": missing,
        "trend_info": TREND_PROFILES.get(trend, TREND_PROFILES["balanced"]),
    }
