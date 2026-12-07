"""delta stub epXX: placeholder scenes.json (one scene per script line, chapter lines -> grid zoom)
+ placeholder images (images/ph/PH_Lxxx.jpg, images/ui/grid_N.png + grid.json).
Used to test voice + build before the real scenes.json / images exist. Never overwrites an existing scenes.json."""
import json, math, os, re, textwrap
from PIL import Image, ImageDraw, ImageFont
from common import Episode

NUM = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10}
CAMS = ['push', 'panR', 'pull', 'panL', 'push', 'close']


def font(sz, bold=True):
    for f in ('C:/Windows/Fonts/arialbd.ttf' if bold else 'C:/Windows/Fonts/arial.ttf', 'C:/Windows/Fonts/segoeui.ttf'):
        if os.path.exists(f): return ImageFont.truetype(f, sz)
    return ImageFont.load_default()


def grid_images(d, names):
    n = len(names); cols = 3 if n > 4 else n; rows = math.ceil(n / cols)
    W, H = 1920, 1080; cw, ch = W / cols, H / rows; R = int(min(cw, ch) * 0.30)
    pos = {}
    for k in range(n):
        cx = cw * (k % cols + 0.5); cy = ch * (k // cols + 0.5)
        pos[k + 1] = [(cx - W / 2) / (W / 2), -(cy - H / 2) / (H / 2)]
    for hi in range(n + 1):
        im = Image.new('RGB', (W, H), 'white'); dw = ImageDraw.Draw(im)
        for k, nm in enumerate(names):
            cx = cw * (k % cols + 0.5); cy = ch * (k // cols + 0.5) - 20
            dw.ellipse((cx - R, cy - R, cx + R, cy + R), fill=(40, 40, 46), outline=(215, 38, 61) if hi == k + 1 else (20, 20, 20), width=10 if hi == k + 1 else 4)
            dw.text((cx, cy), str(k + 1), fill='white', font=font(int(R * 0.9)), anchor='mm')
            dw.text((cx, cy + R + 28), nm, fill='black', font=font(30), anchor='mm')
        im.save(os.path.join(d, f'grid_{hi}.png'))
    json.dump(pos, open(os.path.join(d, 'grid.json'), 'w'))


def stub(ep_id):
    ep = Episode(ep_id); lines = ep.lines()
    sp = ep.path(ep.get('scenes', 'scenes.json'))
    chapters = {}
    for i, l in enumerate(lines):
        m = re.match(r'Number (\w+)\.\s*(.*)', l)
        if m and m.group(1).lower() in NUM:
            chapters[i] = NUM[m.group(1).lower()]
    names = {}
    for i, n in chapters.items():
        rest = re.match(r'Number \w+\.\s*([^.]+(?:\.\d+)?)', lines[i])
        names[n] = (rest.group(1).strip().upper() if rest else f'#{n}')
    ph = os.path.join(ep.dir, 'images', 'ph'); ui = os.path.join(ep.dir, 'images', 'ui')
    os.makedirs(ph, exist_ok=True); os.makedirs(ui, exist_ok=True)
    if chapters:
        grid_images(ui, [names[k] for k in sorted(names)])
    scenes = []
    for i, l in enumerate(lines):
        if i in chapters:
            scenes.append(dict(id=f'L{i:03d}_a', line=i, kind='grid', img=f'GRID:{chapters[i]}', layers=[], cam='hold', overlays=[], sfx=[['whoosh', .1, .35]], w=1.0, prompt='', refs=[]))
            continue
        name = f'PH_L{i:03d}'
        p = os.path.join(ph, name + '.jpg')
        if not os.path.exists(p):
            im = Image.new('RGB', (1920, 1080), (34, 34, 40)); dw = ImageDraw.Draw(im)
            dw.rectangle((40, 40, 1880, 1040), outline=(215, 38, 61), width=6)
            dw.text((90, 90), f'LINE {i}  -  PLACEHOLDER', fill=(242, 193, 78), font=font(56))
            dw.multiline_text((90, 260), '\n'.join(textwrap.wrap(l, 48)), fill=(230, 230, 230), font=font(52, False), spacing=18)
            im.save(p, quality=85)
        scenes.append(dict(id=f'L{i:03d}_a', line=i, kind='scene', img=name, layers=[], cam=CAMS[i % len(CAMS)], overlays=[], sfx=[], w=1.0, prompt='', refs=[]))
    if os.path.exists(sp):
        out = sp.replace('.json', '.stub.json'); print(f'scenes.json exists: wrote {out} instead')
    else:
        out = sp
    json.dump(scenes, open(out, 'w', encoding='utf-8'), indent=1)
    print(f'stub: {len(scenes)} scenes, {len(chapters)} chapters {names}\n  images in {ph} and {ui}')
    return chapters, names
