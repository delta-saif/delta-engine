"""Thumbnail variants (CLAUDE.md 4.5): white background, big black title + key word in colour, a grid of round icons with labels.
Each variant -> pack/variants/thumb_vN_4k.jpg (3840x2160) + thumb_vN_720.jpg (1280x720, < 2 MB)."""
import json, os
from PIL import Image, ImageDraw, ImageFont, ImageOps
from common import LIB
import channel

RED, YELLOW = tuple(channel.get('thumbnail.accent', [215, 38, 61])), tuple(channel.get('thumbnail.accent2', [242, 193, 78]))
W, H = 3840, 2160


def font(size):
    for p in [channel.path(f) for f in channel.get('thumbnail.fonts', [])]:
        if os.path.exists(p): return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _items(ep):
    names = ep.get('chapter_names', {})
    items = [names[k] for k in sorted(names, key=int)] if names else ep.get('thumb_items', [])
    return items


def _icon(ep, name):
    """Picture for one item: config thumb_icons, else the approved ref of the cast member with that name, else its first version."""
    ic = ep.get('thumb_icons', {})
    if name in ic: return ep.path(ic[name])
    cp = os.path.join(ep.dir, 'cast.json')
    if os.path.exists(cp):
        key = name.lower().replace(' ', '').replace('-', '')
        for c in json.load(open(cp, encoding='utf-8')):
            if key and key in (c['name'] + c['id']).lower().replace(' ', '').replace('-', '').replace('_', ''):
                for p in (os.path.join(ep.dir, 'refs', 'approved', c['id'] + '.png'), os.path.join(ep.dir, 'refs', 'candidates', c['id'] + '_v1.png')):
                    if os.path.exists(p): return p
    return None


def _figure(ep, path):
    """A figure on white, cut out with rembg and put back on clean white (no floor shadow). Other pictures, or switch cutout.method "flood": unchanged."""
    im = Image.open(path).convert('RGB')
    if channel.option(ep, 'cutout', method='flood')['method'] != 'rembg': return im
    px = [im.getpixel((x, y)) for x in (2, im.width - 3) for y in (2, im.height // 2, im.height - 3)]
    if min(min(p) for p in px) < 235: return im  # a scene, not a figure on white
    from cutout import cut
    o = channel.option(ep, 'cutout', model='u2netp'); d = os.path.join(ep.dir, 'pack', 'figures'); os.makedirs(d, exist_ok=True)
    out = os.path.join(d, f"{os.path.splitext(os.path.basename(path))[0]}_{int(os.path.getmtime(path))}_{o['model']}.png")
    if not os.path.exists(out) and cut(path, out, ep=ep) != 'rembg':
        os.remove(out); return im  # rembg did not work: old look
    fig = Image.open(out); pad = max(fig.size) // 4
    im = Image.new('RGB', (fig.width + 2 * pad, fig.height + 2 * pad), 'white'); im.paste(fig, (pad, pad), fig); return im


def _circle(ep, path, d):
    if path:
        im = _figure(ep, path)
        # refs are figures on white: zoom on the figure (top part, where the face is) so it fills the circle
        bb = ImageOps.invert(im.convert('L')).point(lambda v: 255 if v > 24 else 0).getbbox()
        if bb and (bb[2] - bb[0]) * (bb[3] - bb[1]) < im.width * im.height * 0.8:
            x0, y0, x1, y1 = bb; side = max(x1 - x0, int((y1 - y0) * 0.6)); cx = (x0 + x1) // 2
            im = im.crop((cx - side // 2 - 20, y0 - 20, cx + side // 2 + 20, y0 + side + 20))
        im = ImageOps.fit(im, (d, d), centering=(0.5, 0.3))
    else:
        im = Image.new('RGB', (d, d), (25, 25, 28))
    m = Image.new('L', (d, d), 0); ImageDraw.Draw(m).ellipse([0, 0, d - 1, d - 1], fill=255)
    out = Image.new('RGBA', (d + 24, d + 24), (0, 0, 0, 0))
    ImageDraw.Draw(out).ellipse([0, 0, d + 23, d + 23], fill=(10, 10, 10, 255))
    out.paste(im, (12, 12), m)
    return out


def render(ep, title, word, accent, bg=(255, 255, 255), word_box=None):
    img = Image.new('RGB', (W, H), bg); d = ImageDraw.Draw(img)
    words = title.upper().split(); key = word.upper()
    size = 300
    while size > 120:
        f = font(size); w = d.textlength(' '.join(words), font=f)
        if w < W * 0.92: break
        size -= 10
    f = font(size); x = (W - d.textlength(' '.join(words), font=f)) / 2; y = 110
    for t in words:
        tw = d.textlength(t, font=f)
        if t.strip('.,!?:') == key:
            if word_box:
                b = d.textbbox((x, y), t, font=f)
                d.rectangle([b[0] - 30, b[1] - 30, b[2] + 30, b[3] + 30], fill=word_box); d.text((x, y), t, font=f, fill=(0, 0, 0))
            else:
                d.text((x, y), t, font=f, fill=accent)
        else:
            d.text((x, y), t, font=f, fill=(0, 0, 0))
        x += tw + d.textlength(' ', font=f)
    items = _items(ep)[:10]
    if items:
        cols = 3 if len(items) <= 6 else 5
        rows = (len(items) + cols - 1) // cols
        top = y + size * 1.3 + 40; avail = H - top - 60
        cell_h = avail / rows; dia = int(min(cell_h * 0.72, W / cols * 0.62))
        ls = int(dia * 0.16)
        while ls > 30 and max(d.textlength(n.upper(), font=font(ls)) for n in items) > W / cols * 0.94: ls -= 4  # names never touch
        lf = font(ls)
        for i, name in enumerate(items):
            r, c = divmod(i, cols); n_in_row = min(cols, len(items) - r * cols)
            cx = W / 2 + (c - (n_in_row - 1) / 2) * (W / cols)
            cy = top + r * cell_h
            ci = _circle(ep, _icon(ep, name), dia); img.paste(ci, (int(cx - ci.width / 2), int(cy)), ci)
            lab = name.upper(); lw = d.textlength(lab, font=lf)
            d.text((cx - lw / 2, cy + ci.height + 10), lab, font=lf, fill=(0, 0, 0))
    return img


def variants(ep, log=print):
    title = ep.get('thumb_title') or ep.get('title', ep.id)
    word = ep.get('thumb_word') or ('EXPLAINED' if 'explained' in title.lower() else max(title.split(), key=len))
    out_dir = os.path.join(ep.dir, 'pack', 'variants'); os.makedirs(out_dir, exist_ok=True)
    specs = [('key word in colour, on white', dict(accent=RED)),
             ('box behind the key word, on white', dict(accent=RED, word_box=YELLOW)),
             ('coloured background', dict(accent=RED, bg=YELLOW))]
    opts = []
    for k, (label, kw) in enumerate(specs, 1):
        im = render(ep, title, word, **kw)
        p4 = os.path.join(out_dir, f'thumb_v{k}_4k.jpg'); p7 = p4.replace('_4k.jpg', '_720.jpg')
        im.save(p4, quality=92)
        q = 92
        while True:
            im.resize((1280, 720), Image.LANCZOS).save(p7, quality=q)
            if os.path.getsize(p7) < 2_000_000 or q < 50: break
            q -= 8
        missing = [n for n in _items(ep)[:10] if not _icon(ep, n)]
        opts.append({'label': f'v{k}: {label}' + (f' (no picture yet for: {", ".join(missing)})' if missing else ''), 'file': p4, 'value': k})
        log(f'thumbnail v{k}: {p4}')
    return opts
