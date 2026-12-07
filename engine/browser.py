"""Chrome with a dedicated profile, driven over CDP (a normal Chrome window, no automation flags).
delta login: opens it on Google Flow so the owner signs in once; the profile keeps the session."""
import os, subprocess, time, urllib.request
from common import HOME
from toolbox import which

CHROME = which('chrome') or 'C:/Program Files/Google/Chrome/Application/chrome.exe'
PROFILE = os.path.join(HOME, '.chrome_profile')
PORT = 9333
FLOW_URL = 'https://labs.google/fx/tools/flow'


def cdp_up():
    try:
        urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json/version', timeout=2).read(); return True
    except Exception:
        return False


def ensure_chrome(url=FLOW_URL):
    if cdp_up(): return
    os.makedirs(PROFILE, exist_ok=True)
    subprocess.Popen([CHROME, f'--user-data-dir={PROFILE}', f'--remote-debugging-port={PORT}', '--window-size=1400,900',
                      '--no-first-run', '--no-default-browser-check', url])
    for _ in range(40):
        if cdp_up(): return
        time.sleep(0.5)
    raise SystemExit('Chrome did not start with remote debugging')


def connect():
    """Return (playwright, browser, context). Caller must call pw.stop() (the Chrome window stays open)."""
    from playwright.sync_api import sync_playwright
    ensure_chrome()
    pw = sync_playwright().start()
    br = pw.chromium.connect_over_cdp(f'http://127.0.0.1:{PORT}')
    ctx = br.contexts[0] if br.contexts else br.new_context()
    return pw, br, ctx


def login():
    ensure_chrome(FLOW_URL)
    print('Chrome is open on Google Flow with its own profile for the engine.\n'
          'Sign in to your Google account there yourself, open Flow once, then close nothing: the session is saved in .chrome_profile.')
