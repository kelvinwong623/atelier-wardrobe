"""Allowlist, guest mode, and developer-role access control (stateless config)."""

from __future__ import annotations

import hmac
import os
from typing import Any, Dict, Set

DEFAULT_SITE_PASSWORD = "kelvinwong"
GUEST_EMAIL = "guest@local.browser"

DEFAULT_WHITELIST: Set[str] = {
    "kelvinwong623@gmail.com",
    "plateskpl@gmail.com",
    "test@atelier.dev",
}

DEFAULT_DEVELOPERS: Set[str] = {
    "kelvinwong623@gmail.com",
    "test@atelier.dev",
}

DEFAULT_TIER2: Set[str] = {
    "kelvinwong623@gmail.com",
}


def verify_site_password(password: str) -> bool:
    """Verify the site access password (constant-time)."""
    expected = os.environ.get("SITE_PASSWORD") or os.environ.get("ATELIER_SITE_PASSWORD") or DEFAULT_SITE_PASSWORD
    return hmac.compare_digest(str(password or ""), expected)


def _parse_email_set(env_vars: tuple[str, ...], default_set: Set[str]) -> Set[str]:
    raw = ""
    for var in env_vars:
        val = os.environ.get(var, "").strip()
        if val:
            raw = val
            break
    if not raw:
        return set(default_set)
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


def get_whitelisted_emails() -> Set[str]:
    """Return the normalized set of emails permitted to sign in."""
    return _parse_email_set(("WHITELIST_EMAILS", "ATELIER_WHITELIST_EMAILS"), DEFAULT_WHITELIST)


def get_developer_emails() -> Set[str]:
    """Return the normalized set of developer emails with all features enabled."""
    return _parse_email_set(("DEVELOPER_EMAILS", "ATELIER_DEVELOPER_EMAILS"), DEFAULT_DEVELOPERS)


def get_tier2_emails() -> Set[str]:
    """Return the normalized set of Tier 2 allowlisted emails."""
    return _parse_email_set(("TIER2_EMAILS", "ATELIER_TIER2_EMAILS"), DEFAULT_TIER2)


def evaluate_access(email: str, dev_tier_override: Any = None) -> Dict[str, Any]:
    """Check whether `email` is allowlisted, its tier, a guest session, or blocked."""
    clean = (email or "").strip().lower()
    if clean == GUEST_EMAIL:
        return {
            "allowed": True,
            "email": GUEST_EMAIL,
            "is_guest": True,
            "is_developer": False,
            "role": "guest",
            "tier": 0,
            "tier_label": "Guest (Tier 0 · Lowest)",
            "max_wardrobe_items": 200,
            "features": {
                "all_features": False,
                "developer_tools": False,
                "cloud_storage": False,
                "fashion_trends": False,
                "trip_planner": False,
                "piece_suggester": False,
            },
        }

    if not clean or "@" not in clean:
        return {
            "allowed": False,
            "email": clean,
            "is_guest": False,
            "is_developer": False,
            "role": "blocked",
            "tier": 0,
            "features": {"all_features": False, "developer_tools": False, "cloud_storage": False, "fashion_trends": False, "trip_planner": False, "piece_suggester": False},
            "error": "A valid allowlisted email address is required.",
        }

    whitelist = get_whitelisted_emails()
    developers = get_developer_emails()
    tier2 = get_tier2_emails()
    is_dev = clean in developers
    is_tier2 = is_dev or (clean in tier2)
    allowed = (clean in whitelist) or is_tier2

    if not allowed:
        return {
            "allowed": False,
            "email": clean,
            "is_guest": False,
            "is_developer": False,
            "role": "blocked",
            "tier": 0,
            "features": {"all_features": False, "developer_tools": False, "cloud_storage": False, "fashion_trends": False, "trip_planner": False, "piece_suggester": False},
            "error": f"'{clean}' is not on the Tanuki Wardrobe allowlist.",
        }

    override_str = str(dev_tier_override or "").strip() if is_dev else ""
    is_preview_t0 = is_dev and override_str == "0"
    is_preview_t1 = is_dev and override_str == "1"
    tier = 0 if is_preview_t0 else (1 if is_preview_t1 else (2 if is_tier2 else 1))
    return {
        "allowed": True,
        "email": clean,
        "is_guest": is_preview_t0,
        "is_developer": is_dev,
        "role": "developer" if is_dev else ("tier2" if is_tier2 else "member"),
        "tier": tier,
        "tier_label": (
            "Developer (Previewing Tier 0 · Guest)"
            if is_preview_t0
            else ("Developer (Previewing Tier 1)" if is_preview_t1 else ("Developer (Tier 2)" if is_dev else ("Tier 2 · Plus" if tier == 2 else "Tier 1 · Standard")))
        ),
        "max_wardrobe_items": 200 if is_preview_t0 else (None if is_dev else 400),
        "features": {
            "all_features": is_dev and tier == 2,
            "developer_tools": is_dev,
            "cloud_storage": tier >= 1,
            "fashion_trends": tier >= 1,
            "trip_planner": tier >= 2,
            "piece_suggester": tier >= 2,
        },
    }
