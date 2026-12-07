"""Cutout with rembg (tools/py) as the guide, used by cutout.cut when the switch "cutout.method" is "rembg".

The small model alone makes our white faceless heads see-through (white on white) and drops thin spines. So on a white background:
  - everything the old method calls background stays background, then the model is used to remove soft floor shadows:
    the background grows through smooth grey pixels the model does not want, and stops at ink outlines (heads stay solid);
  - leftover white specks (closed holes showing the background, like under a bag handle) are removed when the model doubts them;
  - edge pixels lose the white they were mixed with.
On any other background (a dark room...) the model's own mask is used."""
import os, tempfile
import cv2, numpy as np
from scipy import ndimage as ndi
import toolbox as T

WORKER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'workers', 'rembg_mask.py')


def model_mask(path, model):
    """Model mask, 0..1, same size as the picture."""
    py = T.extra_python()
    if not py: raise RuntimeError('rembg is not installed (setup --only rembg)')
    if model.startswith('birefnet') and not T.present(T.item('birefnet-model'))[0]: raise RuntimeError('the BiRefNet model is not downloaded (setup --only birefnet-model --big)')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        out = os.path.join(t, 'm.png')
        ok, e = T.run([py, WORKER, path, out, model], timeout=600, env={'U2NET_HOME': os.path.join(T.WORK, 'models', 'rembg'), 'REMBG_HOME': os.path.join(T.WORK, 'models', 'rembg')})
        if not ok or not os.path.isfile(out): raise RuntimeError('rembg: ' + (e.splitlines() or ['no output'])[-1][:200])
        return cv2.imdecode(np.fromfile(out, np.uint8), cv2.IMREAD_GRAYSCALE).astype(np.float32) / 255


def _touching_edge(mask):
    lab, _ = ndi.label(mask)
    ids = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    return np.isin(lab, list(ids))


def _grow(seed, through):
    """seed + every "through" area that touches it"""
    lab, _ = ndi.label(seed | through)
    ids = np.unique(lab[seed]); return np.isin(lab, ids[ids > 0])


def _gaps(d, m, out):
    """Closed holes where the white background shows through (between legs, under an arm or a bag handle), not white body parts.
    A white head or hand has only its thin outline between it and the background; a gap has the thick body around it.
    Limits measured on the 51 EP02 character pictures."""
    res = np.zeros_like(out); fig = max(1, (~out).sum()); far = ndi.distance_transform_edt(~out); k = min(d.shape) / 1024
    lab, _ = ndi.label(ndi.binary_opening((d < 28) & ~out, iterations=1))
    for i, s in enumerate(ndi.find_objects(lab), 1):
        c = lab[s] == i; a = c.sum() / fig
        if c.sum() < 12: continue
        p = np.pad(c, 1); rim = (p & ~ndi.binary_erosion(p))[1:-1, 1:-1]; dt = ndi.distance_transform_edt(p)[1:-1, 1:-1]
        core = d[s][dt >= min(4, dt.max() * 0.6)].mean(); thin = (far[s][rim] < 14 * k).mean(); mm = m[s][c].mean()
        y0, x0 = max(0, s[0].start - 14), max(0, s[1].start - 14); big = (slice(y0, s[0].stop + 14), slice(x0, s[1].stop + 14)); cb = lab[big] == i
        ring = ndi.binary_dilation(cb, iterations=12) & ~ndi.binary_dilation(cb, iterations=5) & ~out[big]
        if ring.any() and (d[big][ring] < 60).mean() > 0.2: continue  # inside white clothes (badge, lapel), not a gap
        gap = (thin < 0.1 and core < 3 and (mm < 0.6 or (a < 0.005 and mm < 0.9))) or (thin < 0.2 and core < 2.5 and mm < 0.45) or (a < 0.001 and core < 3.9 and mm < 0.95) or (a < 0.0004 and core < 3.9 and mm < 0.985)
        if gap: res[s] |= ndi.binary_dilation(c, iterations=2) & (d[s] < 90)
    return res


def alpha_from(img, m, specks=True, info=None):
    """(alpha 0..1, colour image) from a BGR picture and the model mask."""
    h, w = img.shape[:2]; f = img.astype(np.float32)
    edge = np.concatenate([img[0], img[-1], img[:, 0], img[:, -1]]).astype(np.float32); bg = np.median(edge, axis=0)
    white = bg.min() > 235 and (np.abs(edge - bg).max(1) < 20).mean() > 0.9
    if info is not None: info['white'] = bool(white)
    if not white:
        lab, n = ndi.label(m > 0.5)  # largest part + parts of at least 1 % of it
        if not n: raise RuntimeError('the model found no figure')
        sz = ndi.sum(m > 0.5, lab, range(1, n + 1)); keep = np.isin(lab, [i + 1 for i, s in enumerate(sz) if s >= 0.01 * sz.max()])
        return np.where(ndi.binary_dilation(keep, iterations=6), np.clip((m - 0.15) / 0.7, 0, 1), 0), f
    d = np.sqrt(((f - bg) ** 2).sum(2))
    out = _touching_edge(d < 28)
    if specks: out = out | _gaps(d, m, out)
    # soft shadows: smooth, grey, not wanted by the model, reachable from the background without crossing an outline
    g = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32), (0, 0), 1.0)
    grad = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0) / 8, cv2.Sobel(g, cv2.CV_32F, 0, 1) / 8); grey = f.max(2) - f.min(2) < 22
    out = _grow(out, (m < 0.5) & grey & (grad < 9))
    ys = np.where(~out & (m > 0.5))[0]
    if len(ys):  # around the feet (lowest 15 % of the figure): less strict, and solid black floor shadows go too
        low = np.zeros_like(out); low[int(ys.max() - 0.15 * (ys.max() - ys.min())):] = True
        out = _grow(out | (low & grey & (m < 0.35) & (g < 120)), low & grey & (((m < 0.85) & (g > 70) & (grad < 16)) | ((m < 0.96) & (g > 90) & (grad < 30))))
    obj = ndi.binary_opening(~out, iterations=1); lab, n = ndi.label(obj)
    if not n: raise RuntimeError('no figure found')
    sz = ndi.sum(obj, lab, range(1, n + 1)); near = ndi.binary_dilation(lab == int(np.argmax(sz)) + 1, iterations=max(4, min(h, w) // 40))
    touch = set(np.unique(lab[near]))
    obj = np.isin(lab, [i + 1 for i, s in enumerate(sz) if s == sz.max() or (s > 30 and i + 1 in touch) or s > 0.02 * sz.max()])
    # edge: colour from just inside, transparency from how much white is mixed in
    deep = ndi.binary_erosion(obj, iterations=3); band = ndi.binary_dilation(obj, iterations=1) & ~deep
    idx = ndi.distance_transform_edt(~deep, return_distances=False, return_indices=True); F = f[idx[0], idx[1]]
    dF = np.sqrt(((F - bg) ** 2).sum(2)); a = obj.astype(np.float32); mix = band & (dF > 60)
    thin = band & (ndi.distance_transform_edt(~deep) > 4)  # spines, claws: no inside to copy from
    a[mix & ~thin] = np.clip(d[mix & ~thin] / dF[mix & ~thin], 0, 1)
    a[thin] = np.where(obj[thin], np.clip(d[thin] / 200, 0, 1), 0)
    col = f.copy(); e = (a > 0.02) & (a < 0.98) & band
    col[e] = np.clip((f[e] - bg * (1 - a[e][:, None])) / a[e][:, None], 0, 255)
    soft_edge = cv2.GaussianBlur(obj.astype(np.float32), (3, 3), 0); rest = band & ~mix & ~thin; a[rest] = soft_edge[rest] * obj[rest]
    return a, col


def cut_rembg(path, out, model='u2netp', specks=True, info=None):
    img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR); m = model_mask(path, model)
    a, col = alpha_from(img, m, specks, info)
    ys, xs = np.where(a > 0.04)
    if len(ys) < 0.01 * a.size: raise RuntimeError('the cut figure is almost empty')
    rgba = np.dstack([col, a * 255]).round().clip(0, 255).astype(np.uint8)[max(0, ys.min() - 4):ys.max() + 5, max(0, xs.min() - 4):xs.max() + 5]
    ok, buf = cv2.imencode('.png', rgba); buf.tofile(out)
