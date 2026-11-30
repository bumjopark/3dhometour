import os
import subprocess
import unittest
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]


def chromium_path(pw):
    path = os.environ.get('ROOMTOUR_CHROMIUM') or pw.chromium.executable_path
    if not os.access(path, os.X_OK):
        raise unittest.SkipTest('Install Playwright Chromium or set ROOMTOUR_CHROMIUM')
    return path


class LensColorTests(unittest.TestCase):
    def test_finished_frame_warp_preserves_lit_and_unlit_photo_colors(self):
        if not (ROOT/'viewer/node_modules/.bin/esbuild').is_file():
            self.skipTest('Run npm ci in viewer to build the lens fixture')
        bundle=subprocess.check_output([str(ROOT/'viewer/node_modules/.bin/esbuild'),str(ROOT/'viewer/tests/lens-browser-fixture.js'),'--bundle','--format=iife','--log-level=error'],text=True)
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=chromium_path(pw),args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
            try:
                page=browser.new_page();page.add_script_tag(content=bundle)
                rows=page.evaluate('lensColorResults');self.assertEqual(len(rows),12)
                for r in rows:
                    self.assertEqual(r['glError'],0,r)
                    self.assertLessEqual(r['maxChannelDifference'],1,r)
            finally:browser.close()
