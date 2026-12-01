"""End-to-end stateless API and fashion engine tests for Atelier Wardrobe."""

from __future__ import annotations

import json
import os
import sys
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
TINY_DATA_URL = f"data:image/png;base64,{TINY_PNG_B64}"


def api_req(base_url: str, method: str, path: str, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    r = urllib.request.Request(f"{base_url}{path}", data=data, headers=headers, method=method)
    with urllib.request.urlopen(r, timeout=10) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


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

    def test_stateless_endpoints_and_zero_server_storage(self) -> None:
        # 1. Health & config confirm zero-server-storage
        status, health = api_req(self.base_url, "GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["storage_mode"], "zero-server-storage")

        status, cfg = api_req(self.base_url, "GET", "/api/config")
        self.assertEqual(status, 200)
        self.assertEqual(cfg["storage_policy"], "zero-server-storage")

        # 2. Starter bundle returns 13 items with inline SVG data URLs
        status, starter = api_req(self.base_url, "GET", "/api/starter-wardrobe")
        self.assertEqual(status, 200)
        self.assertEqual(len(starter["items"]), 13)
        self.assertTrue(starter["items"][0]["image_data"].startswith("data:image/svg+xml;base64,"))

        # 3. Stateless AI garment scan
        status, scan = api_req(self.base_url, "POST", "/api/analyze", {
            "image_data": TINY_DATA_URL,
            "filename": "navy_linen_blazer.png",
            "dominant_hex": "#1E3A5F",
        })
        self.assertEqual(status, 200)
        self.assertEqual(scan["analysis"]["category"], "outerwear")

        # 4. Stateless outfit recommendation using client-passed wardrobe
        light_wardrobe = [
            {k: v for k, v in item.items() if k != "image_data"}
            for item in starter["items"]
        ]
        anchor_id = light_wardrobe[0]["id"]
        status, rec = api_req(self.base_url, "POST", "/api/recommend", {
            "wardrobe": light_wardrobe,
            "occasion": "Date Night",
            "temp_f": 50,
            "condition": "rainy",
            "trend": "quiet-luxury",
            "anchor_item_id": anchor_id,
            "limit": 3,
        })
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(rec["outfits"]), 1)
        self.assertIn(anchor_id, rec["outfits"][0]["item_ids"])

        # 5. Verify no data/ directory or database was created on server
        self.assertFalse((ROOT / "data").exists())


if __name__ == "__main__":
    unittest.main()
