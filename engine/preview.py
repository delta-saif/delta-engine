"""delta preview epXX t1 t2 ...: rough stills of the latest build (framing check before installing)."""
import json, os
from PIL import Image, ImageDraw
from common import Episode
from install import latest_build

W, H = 1920, 1080


def interp(kfl, prop, t, default):
    for k in kfl:
        if k['property_type'] == prop:
            pts = sorted((x['time_offset'], x['values'][0]) for x in k['keyframe_list'])
            if t <= pts[0][0]: return pts[0][1]
            for (a, va), (b, vb) in zip(pts, pts[1:]):
                if a <= t <= b: return va + (vb - va) * (t - a) / max(1, b - a)
            return pts[-1][1]
    return default


def preview(ep_id, ts):
    ep = Episode(ep_id); src = latest_build(ep)
    d = json.load(open(src, encoding='utf-8'))
    mats = {m['id']: m['path'] for m in d['materials']['videos']}
    texts = {m['id']: m for m in d['materials']['texts']}
    cache = {}

    def paste(can, im, cx, cy):
        tmp = Image.new('RGBA', (W, H), (0, 0, 0, 0)); tmp.paste(im, (int(cx - im.width / 2), int(cy - im.height / 2)), im); can.alpha_composite(tmp)

    def frame(T):
        can = Image.new('RGBA', (W, H), 'black')
        for tr in d['tracks']:
            for s in tr['segments']:
                st, du = s['target_timerange']['start'], s['target_timerange']['duration']
                if not (st <= T < st + du): continue
                t = T - st; kfl = s.get('common_keyframes', [])
                if tr['type'] == 'video':
                    p = mats.get(s['material_id'])
                    if p not in cache: cache[p] = Image.open(p).convert('RGBA')
                    im = cache[p]; cl = s['clip']
                    sc = interp(kfl, 'KFTypeScaleX', t, cl['scale']['x'])
                    x = interp(kfl, 'KFTypePositionX', t, cl['transform']['x']); y = interp(kfl, 'KFTypePositionY', t, cl['transform']['y'])
                    al = interp(kfl, 'KFTypeAlpha', t, cl['alpha'])
                    f = min(W / im.width, H / im.height) * sc
                    im2 = im.resize((max(1, int(im.width * f)), max(1, int(im.height * f))))
                    if cl['flip']['horizontal']: im2 = im2.transpose(Image.FLIP_LEFT_RIGHT)
                    if al < 1: im2.putalpha(im2.getchannel('A').point(lambda v: int(v * al)))
                    paste(can, im2, W / 2 + x * W / 2, H / 2 - y * H / 2)
                elif tr['type'] == 'text':
                    c = json.loads(texts[s['material_id']]['content'])['text']
                    y = s['clip']['transform']['y']; x = s['clip']['transform']['x']
                    ImageDraw.Draw(can).text((W / 2 + x * W / 2 - 100, H / 2 - y * H / 2), c, fill='yellow', stroke_width=3, stroke_fill='black', font_size=60)
        return can.convert('RGB')

    fr = [frame(int(t * 1e6)).resize((640, 360)) for t in ts]
    sh = Image.new('RGB', (640 * 4, 380 * ((len(fr) + 3) // 4)), 'white'); dw = ImageDraw.Draw(sh)
    for j, (t, f) in enumerate(zip(ts, fr)):
        sh.paste(f, ((j % 4) * 640, (j // 4) * 380)); dw.text(((j % 4) * 640 + 5, (j // 4) * 380 + 362), f'{t}s', fill='black')
    out = os.path.join(ep.dir, 'build', 'preview.jpg'); sh.save(out, quality=80); print('preview', out)
