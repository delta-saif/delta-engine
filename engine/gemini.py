"""Gemini API helpers (voice; the image API is optional and paid), with 429 / quota handling."""
import base64, json, os, re, time
from common import load_env

IMAGE_MODEL = 'gemini-3-pro-image'    # Nano Banana Pro (paid, ~0.13 $ / image)

_client = None


def client():
    global _client
    if _client is None:
        load_env(); key = os.environ.get('GEMINI_API_KEY')
        if not key: raise SystemExit('GEMINI_API_KEY missing in .env')
        from google import genai
        _client = genai.Client(api_key=key, http_options={'api_version': 'v1beta', 'timeout': 120000, 'retry_options': {'attempts': 1}})
    return _client


class QuotaError(SystemExit):
    pass


class BusyError(SystemExit):
    pass


def _call(fn, what, max_wait=900):
    waited, tries = 0, 0
    while True:
        try:
            return fn()
        except Exception as e:
            s = str(e); tries += 1
            quota = '429' in s or 'RESOURCE_EXHAUSTED' in s or 'quota' in s.lower()
            busy = '503' in s or 'UNAVAILABLE' in s.upper() or 'high demand' in s.lower() or 'overloaded' in s.lower()
            if busy:  # Google side overloaded: wait longer, then give up as "busy" (a free backend can take over)
                if tries > 5: raise BusyError(f'{what}: Gemini is overloaded (503), try again later.\n{s[:200]}')
                w = 30 * tries; print(f'{what}: Gemini busy (503), waiting {w}s ({tries}/5)'); time.sleep(w); waited += w; continue
            if not quota and tries >= 3: raise
            m = re.search(r'retry in ([0-9.]+)s|retryDelay["\']?:\s*["\']?([0-9.]+)s', s)
            w = (float(m.group(1) or m.group(2)) if m else min(60 * tries, 300)) if quota else 10 * tries
            if 'PerDay' in s or 'per day' in s.lower() or waited + w > max_wait:
                raise QuotaError(f'{what}: quota reached, run again later.\n{s[:300]}')
            print(f'{what}: {"quota" if quota else "error"}, waiting {w:.0f}s ({s[:120]})'); time.sleep(w); waited += w


def image(prompt, ref_paths, aspect, out_path, model=None, what='image'):
    def go():
        inp = [{'type': 'text', 'text': prompt}]
        for p in ref_paths:
            mt = 'image/png' if p.lower().endswith('.png') else 'image/jpeg'
            inp.append({'type': 'image', 'data': base64.b64encode(open(p, 'rb').read()).decode(), 'mime_type': mt})
        r = client().interactions.create(model=model or IMAGE_MODEL, input=inp,
                                         response_format={'type': 'image', 'aspect_ratio': aspect, 'image_size': '2K'})
        data = base64.b64decode(r.output_image.data)
        tmp = out_path + '.part'; open(tmp, 'wb').write(data); os.replace(tmp, out_path)
        return out_path
    return _call(go, what)
