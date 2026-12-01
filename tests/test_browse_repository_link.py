"""Exercise the app's actual pages, including a language change after rendering."""
import mimetypes
import unittest
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


APP = Path(__file__).resolve().parents[1] / 'viewer/app'
REPOSITORY = 'https://github.com/bumjopark/3dhometour'


class BrowseRepositoryLinkTest(unittest.TestCase):
    def test_links_after_language_changes_in_both_modes(self):
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(args=['--disable-gpu'])
            try:
                for browse_only in (False, True):
                    for filename in ('index.html', 'about.html'):
                        with self.subTest(page=filename, browse_only=browse_only):
                            self.check_page(browser, filename, browse_only)
            finally:
                browser.close()

    def check_page(self, browser, filename, browse_only):
        def serve(route):
            path = urlsplit(route.request.url).path
            if path in ('/api/jobs', '/homes/index.json'):
                return route.fulfill(json=[])
            if not path.startswith('/app/'):
                return route.abort()
            file = APP / Path(path).name
            body = file.read_bytes()
            if browse_only and file.suffix == '.html':
                body = body.replace(b'<html lang="ko">', b'<html lang="ko" data-browse-only>')
            route.fulfill(body=body, content_type=mimetypes.guess_type(file.name)[0])

        page = browser.new_page()
        try:
            page.route('**/*', serve)
            page.goto('http://roomtour.test/app/' + filename)
            notice = page.locator('[data-t=browseOnly]')
            for lang, label in [('ko', 'GitHub 저장소'), ('en', 'GitHub repository'), ('ko', 'GitHub 저장소')]:
                page.locator('#' + lang).click()
                expect(page.locator('html')).to_have_attribute('lang', lang)
                if browse_only:
                    link = notice.get_by_role('link', name=label, exact=True)
                    expect(notice.locator('a')).to_have_count(1)
                    expect(link).to_be_visible()
                    expect(link).to_have_attribute('href', REPOSITORY)
                else:
                    expect(notice).to_be_hidden()
                    expect(page.locator(f'a[href="{REPOSITORY}"]')).to_have_count(0)
        finally:
            page.close()
