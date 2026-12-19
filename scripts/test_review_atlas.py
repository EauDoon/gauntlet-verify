"""Check local atlas destinations. Set ATLAS_CHROMIUM to a Chromium executable
with Python Playwright available for the offline browser regression as well.
"""

import os
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ATLAS = ROOT / "docs" / "review-atlas.html"


class ReviewAtlasTest(unittest.TestCase):
    def test_protocol_and_credit_links_point_to_real_headings(self):
        text = ATLAS.read_text(encoding="utf-8")
        prefix = "https://github.com/EauDoon/gauntlet-verify/blob/main/"
        links = re.findall(r'href="' + re.escape(prefix) + r'([^"#]+\.md)#([^"]+)"', text)
        self.assertGreaterEqual(len(links), 10)  # Eight stages, planner and credits.
        for path, anchor in links:
            with self.subTest(path=path, anchor=anchor):
                source = (ROOT / path).read_text(encoding="utf-8")
                headings = re.findall(r"^#+ (.+)$", source, re.MULTILINE)
                slugs = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
                self.assertIn(anchor, slugs)

    @unittest.skipUnless(os.environ.get("ATLAS_CHROMIUM"), "optional local browser check")
    def test_directory_navigation_updates_map_and_planner(self):
        from playwright.sync_api import expect, sync_playwright

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.environ["ATLAS_CHROMIUM"])
            page = browser.new_page(offline=True)
            page.goto(ATLAS.as_uri())
            page.select_option("#mode", "reference")
            page.locator("#verifiers summary").click()
            link = page.locator('#verifiers a[href="#labels"]')
            link.click()
            expect(page.locator("#stage")).to_have_value("labels")
            expect(page.locator("#planmode")).to_have_value("verification")
            expect(page.locator('#map [aria-pressed="true"]')).to_have_attribute("aria-label", "Label claims")
            page.go_back()
            expect(page.locator("#stage")).to_have_value("ceiling")
            page.go_forward()
            expect(page.locator("#stage")).to_have_value("labels")
            page.select_option("#stage", "log")
            link.click()  # Selecting an already active URL fragment fires no hashchange.
            expect(page.locator("#stage")).to_have_value("labels")
            browser.close()
