"""Free Gemini requests used today, counted by the engine itself (Google has no "how many are left" call).
A day starts at midnight in California, like Google's quota. Requests made outside the engine (AI Studio) are not seen,
but when Google answers "daily quota reached" the meter goes to full."""
import datetime, json, os, time
from common import HOME

FILE = os.path.join(HOME, '.cache', 'quota.json')
LIMITS = {'tts': 10}  # profile "quota": {"tts": 10} changes it


def day():
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo('America/Los_Angeles')).strftime('%Y-%m-%d')
    except Exception:  # no time zone data on this PC
        return time.strftime('%Y-%m-%d', time.gmtime(time.time() - 8 * 3600))


def limits():
    import channel
    return {**LIMITS, **(channel.get('quota', {}) or {})}


def _load():
    try: d = json.load(open(FILE, encoding='utf-8'))
    except (OSError, ValueError): d = {}
    return d if d.get('day') == day() else {'day': day()}


def _save(d):
    try:
        os.makedirs(os.path.dirname(FILE), exist_ok=True); tmp = f'{FILE}.{os.getpid()}'
        with open(tmp, 'w', encoding='utf-8') as f: json.dump(d, f)
        os.replace(tmp, FILE)
    except OSError: pass  # the meter must never stop a run


def hit(kind):
    """One request was answered."""
    d = _load(); d[kind] = d.get(kind, 0) + 1; _save(d)


def error(kind, text):
    """Google refused a request: when it is the daily limit, the meter goes to full."""
    if 'PerDay' in text or 'per day' in text.lower(): d = _load(); d[kind + '_full'] = True; _save(d)


def today():
    d, L = _load(), limits()
    return {k: {'used': L[k] if d.get(k + '_full') else min(d.get(k, 0), L[k]), 'limit': L[k], 'full': bool(d.get(k + '_full')) or d.get(k, 0) >= L[k]} for k in LIMITS}
