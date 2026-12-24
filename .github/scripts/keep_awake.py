"""Opens the Streamlit app in a real browser so it counts as a visit.
The visit also runs your page code, which queries Supabase and keeps it active too."""
import os
import re
import sys
import time

from playwright.sync_api import sync_playwright

URL = os.environ["APP_URL"]
READY_TEXT = os.environ.get("READY_TEXT", "Shiv Enterprise")   # text that appears on your Home page
WAIT_SECONDS = 180

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.goto(URL, timeout=120_000)
    page.wait_for_timeout(8_000)

    # Streamlit Cloud shows a "get this app back up" button when the app is asleep
    wake = page.get_by_role("button", name=re.compile(r"back up", re.I))
    if wake.count() > 0:
        print("App was asleep - waking it up...")
        wake.first.click()
    else:
        print("App looks awake.")

    # wait until the real page content shows (the app may sit inside an iframe, so check every frame)
    deadline = time.time() + WAIT_SECONDS
    ready = False
    while time.time() < deadline:
        if any(f.get_by_text(READY_TEXT).count() > 0 for f in page.frames):
            ready = True
            break
        page.wait_for_timeout(3_000)

    page.screenshot(path="screenshot.png", full_page=True)

    if not ready:
        print(f"FAILED: '{READY_TEXT}' did not appear within {WAIT_SECONDS} seconds.")
        browser.close()
        sys.exit(1)

    page.wait_for_timeout(15_000)   # let the page finish its Supabase queries
    print("App is awake and the page loaded.")
    browser.close()
