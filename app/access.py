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


def evaluate_access(email: str) -> Dict[str, Any]:
    """Check whether `email` is allowlisted, a guest session, or blocked."""
    clean = (email or "").strip().lower()
    if clean == GUEST_EMAIL:
        return {
            "allowed": True,
            "email": GUEST_EMAIL,
            "is_guest": True,
            "is_developer": False,
            "role": "guest",
            "max_wardrobe_items": 200,
            "features": {
                "all_features": False,
                "developer_tools": False,
                "cloud_storage": False,
            },
        }

    if not clean or "@" not in clean:
        return {
            "allowed": False,
            "email": clean,
            "is_guest": False,
            "is_developer": False,
            "role": "blocked",
            "features": {"all_features": False, "developer_tools": False, "cloud_storage": False},
            "error": "A valid allowlisted email address is required.",
        }

    whitelist = get_whitelisted_emails()
    developers = get_developer_emails()
    allowed = clean in whitelist or clean in developers
    is_dev = allowed and (clean in developers)

    if not allowed:
        return {
            "allowed": False,
            "email": clean,
            "is_guest": False,
            "is_developer": False,
            "role": "blocked",
            "features": {"all_features": False, "developer_tools": False, "cloud_storage": False},
            "error": f"'{clean}' is not on the Atelier Wardrobe allowlist.",
        }

    return {
        "allowed": True,
        "email": clean,
        "is_guest": False,
        "is_developer": is_dev,
        "role": "developer" if is_dev else "member",
        "max_wardrobe_items": None if is_dev else 400,
        "features": {
            "all_features": is_dev,
            "developer_tools": is_dev,
            "cloud_storage": True,
        },
    }
