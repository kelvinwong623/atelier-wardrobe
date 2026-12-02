"""End-to-end stateless API, allowlist, and fashion engine tests for Atelier Wardrobe."""

from __future__ import annotations

import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
TINY_DATA_URL = f"data:image/png;base64,{TINY_PNG_B64}"


def api_req(base_url: str, method: str, path: str, body=None, extra_headers=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    if extra_headers:
        headers.update(extra_headers)
    r = urllib.request.Request(f"{base_url}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


class AtelierStatelessTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ["ATELIER_QUIET"] = "1"
        from server import AtelierStatelessHandler

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), AtelierStatelessHandler)
        port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def test_whitelist_and_developer_accounts(self) -> None:
        # Site password gate
        st, wrong = api_req(self.base_url, "POST", "/api/access/unlock", {"password": "wrongpassword"})
        self.assertEqual(st, 403)
        self.assertFalse(wrong["unlocked"])

        st, ok = api_req(self.base_url, "POST", "/api/access/unlock", {"password": "kelvinwong"})
        self.assertEqual(st, 200)
        self.assertTrue(ok["unlocked"])

        # Developer account
        st, dev = api_req(self.base_url, "POST", "/api/access/verify", {"email": "kelvinwong623@gmail.com"})
        self.assertEqual(st, 200)
        self.assertTrue(dev["allowed"])
        self.assertTrue(dev["is_developer"])
        self.assertEqual(dev["role"], "developer")
        self.assertTrue(dev["features"]["all_features"])

        # Dedicated test developer account
        st, test_dev = api_req(self.base_url, "POST", "/api/access/verify", {"email": "test@atelier.dev"})
        self.assertEqual(st, 200)
        self.assertTrue(test_dev["allowed"])
        self.assertTrue(test_dev["is_developer"])
        self.assertEqual(test_dev["role"], "developer")
        self.assertTrue(test_dev["features"]["all_features"])
        self.assertTrue(test_dev["features"]["developer_tools"])
        self.assertTrue(test_dev["features"]["cloud_storage"])

        # Standard whitelisted account
        st, member = api_req(self.base_url, "POST", "/api/access/verify", {"email": "plateskpl@gmail.com"})
        self.assertEqual(st, 200)
        self.assertTrue(member["allowed"])
        self.assertFalse(member["is_developer"])
        self.assertEqual(member["role"], "member")
        self.assertFalse(member["features"]["all_features"])
        self.assertTrue(member["features"]["cloud_storage"])

        # Guest local-only account
        st, guest = api_req(self.base_url, "POST", "/api/access/verify", {"email": "guest@local.browser"})
        self.assertEqual(st, 200)
        self.assertTrue(guest["allowed"])
        self.assertTrue(guest["is_guest"])
        self.assertFalse(guest["is_developer"])
        self.assertEqual(guest["role"], "guest")
        self.assertFalse(guest["features"]["cloud_storage"])

        # Blocked non-whitelisted account
        st, blocked = api_req(self.base_url, "POST", "/api/access/verify", {"email": "stranger@example.com"})
        self.assertEqual(st, 403)
        self.assertFalse(blocked["allowed"])

        # Blocked account cannot call /api/analyze
        st, denied = api_req(
            self.base_url,
            "POST",
            "/api/analyze",
            {"image_data": TINY_DATA_URL, "filename": "shirt.png"},
            extra_headers={"X-Atelier-User-Email": "stranger@example.com"},
        )
        self.assertEqual(st, 403)
        self.assertFalse(denied["allowed"])

    def test_stateless_endpoints_multicolor_and_subcategories(self) -> None:
        auth_headers = {"X-Atelier-User-Email": "kelvinwong623@gmail.com"}

        status, health = api_req(self.base_url, "GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["storage_mode"], "zero-server-storage")

        status, cfg = api_req(self.base_url, "GET", "/api/config")
        self.assertEqual(status, 200)
        self.assertEqual(cfg["storage_policy"], "zero-server-storage")
        self.assertIn("tops", cfg["default_subcategories"])
        self.assertIn("Crewneck Sweater", cfg["default_subcategories"]["tops"])
        self.assertGreaterEqual(len(cfg["fashion_colors"]), 35)

        status, starter = api_req(self.base_url, "GET", "/api/starter-wardrobe")
        self.assertEqual(status, 200)
        self.assertEqual(len(starter["items"]), 13)
        self.assertTrue(starter["items"][0]["image_data"].startswith("data:image/svg+xml;base64,"))
        self.assertIsInstance(starter["items"][0]["colors"], list)
        self.assertGreaterEqual(len(starter["items"][0]["colors"]), 1)

        status, scan = api_req(
            self.base_url,
            "POST",
            "/api/analyze",
            {
                "image_data": TINY_DATA_URL,
                "filename": "striped_rugby_sweater.png",
                "dominant_hex": "#1E3A5F",
                "extracted_hexes": ["#1E3A5F", "#F5F0E6", "#6B1D2F"],
            },
            extra_headers=auth_headers,
        )
        self.assertEqual(status, 200)
        self.assertEqual(scan["analysis"]["category"], "tops")
        self.assertEqual(scan["analysis"]["subcategory"], "Crewneck Sweater")
        self.assertEqual(len(scan["analysis"]["colors"]), 3)
        self.assertEqual(scan["analysis"]["colors"][0]["name"], "Classic Navy")
        self.assertEqual(scan["analysis"]["colors"][2]["name"], "Burgundy")

        light_wardrobe = [
            {k: v for k, v in item.items() if k != "image_data"}
            for item in starter["items"]
        ]
        multi_piece = {**scan["analysis"], "id": "multi-rugby-1"}
        light_wardrobe.insert(0, multi_piece)
        status, rec = api_req(
            self.base_url,
            "POST",
            "/api/recommend",
            {
                "wardrobe": light_wardrobe,
                "occasion": "Casual Weekend",
                "temp_f": 55,
                "condition": "cloudy",
                "trend": "preppy-layered",
                "anchor_item_id": "multi-rugby-1",
                "limit": 3,
            },
            extra_headers=auth_headers,
        )
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(rec["outfits"]), 1)
        self.assertIn("multi-rugby-1", rec["outfits"][0]["item_ids"])

        status, cities = api_req(self.base_url, "GET", "/api/cities?q=tok")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(cities["cities"]), 1)
        self.assertTrue(any("Tokyo" in c["name"] for c in cities["cities"]))

        self.assertFalse((ROOT / "data").exists())


if __name__ == "__main__":
    unittest.main()
