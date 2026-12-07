"""delta build epXX: scenes.json + vo timing -> CapCut draft (pyJianYingDraft).
Generalized from legacy_ep01/build_v2.py. All episode-specific data comes from config.json / scenes.json."""
import json, os, random, re, time
import pyJianYingDraft as dr
from pyJianYingDraft import trange, KeyframeProperty as KP, TrackType, ClipSettings, TextStyle, TextBorder, TextShadow, TrackSpec
from PIL import Image
from common import Episode, US, us, norm_word as _wn

# library-level SFX properties (can be extended per episode with sfx_long / sfx_drones)
LONG = {'river', 'storm', 'traffic', 'crowd_murmur', 'city_drone', 'festival_far', 'crickets', 'wind', 'wind_pines', 'fire_crackle', 'drone', 'clock_tick', 'heartbeat',
        'blizzard', 'desert_wind', 'car_engine', 'fire_dying', 'footsteps', 'footsteps_snow', 'crying_far', 'crying_close', 'running_paws', 'x_snow_wind', 'x_ice_wind',
        'x_fire_campfire', 'brain_hum', 'drone_in', 'choir_low'}
DRONES = {'drone', 'drone_in', 'drone_up', 'low_drone', 'brain_hum', 'x_sub_rumble'}
DRONE_VOL = 0.089  # -21 dB
MONTHS = ('JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC')

V_TRACKS = ['bg', 'ch1', 'ch2', 'ch3', 'host', 'fg', 'ov_fog', 'ov_snow', 'ov_rain', 'ov_dust', 'ov_rays', 'eyes', 'dim', 'vignette', 'bars', 'flash', 'black']
A_TRACKS = ['voice', 'amb1', 'amb2', 'amb3', 'mus1', 'mus2', 'mus3'] + [f'sfx{i}' for i in range(1, 7)]
T_TRACKS = ['pop1', 'title1', 'title2', 'cap']


def kf(seg, prop, pts):
    for o, v in pts:
        seg.add_keyframe(prop, max(0, int(o)), v)


def build(ep_id, out_root=None):
    ep = Episode(ep_id); C = ep.cfg
    ints = lambda d: {int(k): v for k, v in (d or {}).items()}
    CHAPTERS_GRID = ints(C.get('chapters_grid')); NAMES = ints(C.get('chapter_names'))
    AMBIENCE = ints(C.get('ambience')); TEXT_POPS = ints(C.get('text_pops')); SYNC = ints(C.get('text_sync'))
    FACING = C.get('facing', {}); SUB = C.get('substitute', {})
    long_ = LONG | set(C.get('sfx_long', [])); drones = DRONES | set(C.get('sfx_drones', []))
    cc = C.get('capcut', {}); WD, HT, FPS = cc.get('width', 1920), cc.get('height', 1080), cc.get('fps', 30)

    st = ep.json(C.get('starts', 'vo/starts.json')); W = ep.json(C.get('words', 'vo/words.json'))
    VO = ep.path(C.get('vo', 'vo/vo_full.wav')).replace('\\', '/')
    VO_END = C.get('vo_end') or dr.AudioMaterial(VO).duration / US
    N = len(st); TAIL = C.get('tail', 4.0); END = VO_END + TAIL
    b = [0.0] + [max(0.0, s - 0.10) for s in st[1:]] + [VO_END]
    # partial voice: drop line-indexed entries past the voiced lines
    CHAPTERS_GRID = {i: v for i, v in CHAPTERS_GRID.items() if i < N}; AMBIENCE = {i: v for i, v in AMBIENCE.items() if i < N}
    TEXT_POPS = {i: v for i, v in TEXT_POPS.items() if i < N}

    stamp = str(int(time.time()))
    OUT = out_root or os.path.join(ep.dir, 'build', stamp); os.makedirs(OUT, exist_ok=True)
    draft_name = cc.get('draft_name') or __import__('channel').get('capcut.draft_name', 'BOO', ep.get('channel'))
    script = dr.DraftFolder(OUT).create_draft(draft_name, WD, HT, FPS, allow_replace=True)
    for n in V_TRACKS: script.append_track(TrackSpec(TrackType.video, n))
    for n in A_TRACKS: script.append_track(TrackSpec(TrackType.audio, n))
    for n in T_TRACKS: script.append_track(TrackSpec(TrackType.text, n))
    img = ep.img
    ui = lambda n: img(n) or (_ for _ in ()).throw(SystemExit(f'missing UI asset {n}'))
    _size = {}

    def size(p):
        if p not in _size: _size[p] = Image.open(p).size
        return _size[p]

    # ---------- scenes grouped by line ----------
    scenes = ep.json(C.get('scenes', 'scenes.json'))
    P = {}
    for s in scenes:
        if s['line'] < N: P.setdefault(s['line'], []).append(s)
    scenes = [s for s in scenes if s['line'] < N]

    def norm_scene(s):
        return dict(img=s['img'], layers=[tuple(l) for l in s.get('layers', [])], cam=s.get('cam', 'push'),
                    sfx=[tuple(x) for x in s.get('sfx', [])], fx=' '.join(s.get('overlays', [])) if isinstance(s.get('overlays'), list) else s.get('overlays', ''),
                    w=s.get('w', 1.0), alt=s.get('alt'), id=s.get('id'), caption_words=s.get('caption_words'))

    def snap(i, t):
        ws = [w[3] - 0.06 for w in W if w[0] == i]
        return min(ws, key=lambda x: abs(x - t)) if ws else t

    shots = []; missing = set()
    for i in range(N):
        t0, t1 = b[i], b[i + 1]; fixed = []
        for s in P.get(i, []):
            s = norm_scene(s)
            while not s['img'].startswith('GRID') and not img(s['img']) and s['alt']:
                missing.add(s['img']); a_ = norm_scene(s['alt']); a_['sfx'] = s['sfx']; a_['w'] = s['w']; s = a_
            fixed.append(s)
        if not fixed:
            raise SystemExit(f'line {i} has no scene in scenes.json')
        # auto split long single shots into two framings (wide -> close)
        if len(fixed) == 1 and (t1 - t0) > 7.0 and not fixed[0]['img'].startswith('GRID') and not fixed[0]['layers']:
            a = dict(fixed[0]); c = dict(fixed[0]); a['cam'] = fixed[0]['cam'] if fixed[0]['cam'] != 'push' else 'panR'; c['cam'] = 'close'; c['sfx'] = []
            fixed = [a, c]
        tw = sum(s['w'] for s in fixed); t = t0
        for k, s in enumerate(fixed):
            e = t1 if k == len(fixed) - 1 else snap(i, t + (t1 - t0) * s['w'] / tw)
            if e - t < 0.8 and k < len(fixed) - 1: e = t + (t1 - t0) * s['w'] / tw
            shots.append(dict(s, line=i, t0=t, t1=e)); t = e

    # ---------- music bed plan, then cuts on its beats (switch beat_snap; off = old timing) ----------
    sfile = ep.sfx; miss_s = set(); _mat = {}

    def adur(f):
        if f not in _mat: _mat[f] = dr.AudioMaterial(f).duration
        return _mat[f]
    SIL = sorted(set(s['line'] for s in shots if any(x[0] == 'silence' for x in s['sfx'])))
    MUS = [tuple(m) for m in C.get('music', []) if m[0] < N]
    MPLAN = []  # (start, duration, offset in the file, file)
    if MUS:
        cuts = sorted(set([0.0, VO_END + TAIL] + [b[i] for i in SIL] + [b[i + 1] for i in SIL] + [b[i] for i, _ in MUS]))
        for a, z in zip(cuts, cuts[1:]):
            if any(abs(a - b[i]) < 1e-6 for i in SIL) or z - a < 1.0: continue
            cand = [k for k, (i, _) in enumerate(MUS) if b[i] <= a + 1e-6]
            if not cand: continue
            mi = max(cand); f = sfile(MUS[mi][1])
            if not f: miss_s.add(MUS[mi][1]); continue
            L = adur(f) / US; off = (a - b[MUS[mi][0]]) % max(1.0, L - 2); t = a
            while t < z - 0.5:
                du = min(L - off - 0.05, z - t)
                if du < 0.5:
                    if off > 0: off = 0; continue
                    break
                MPLAN.append((t, du, off, f)); t += du; off = 0
    import channel
    SN = channel.option(ep, 'beat_snap', enabled=False, window_s=0.15); BEATS = []; ATT = {}; cut_rep = []; sfx_rep = []
    if SN['enabled'] and MPLAN:
        try:
            import beats
            info = beats.analyse([m[3] for m in MPLAN]); BEATS = beats.targets(MPLAN, info)
            hits = {sfile(x[0]) for s in shots for x in s['sfx'] if x[0] not in long_ and x[0] not in drones and x[1] > 0 and not x[0].startswith('riser')} - {None}
            ATT = {f: v.get('attack', 0) for f, v in beats.analyse(sorted(hits)).items()}
            cut_rep = beats.snap_cuts(shots, W, BEATS, beats.Voice(VO), SN['window_s'], keep=set(CHAPTERS_GRID) | set(SIL) | {i + 1 for i in SIL})
        except Exception as e:
            BEATS = []; print(f'  beat snap skipped, old timing kept: {e}')

    # ---------- camera on backgrounds ----------
    gp = ep.path(C['grid_json']) if C.get('grid_json') else os.path.splitext(ui('grid_1'))[0].rsplit('/', 1)[0] + '/grid.json' if CHAPTERS_GRID else None
    GRIDPOS = {int(k): v for k, v in json.load(open(gp)).items()} if gp and os.path.exists(gp) else {}

    def cam(seg, D, mode, k):
        R = random.Random(k)
        if mode == 'push': pts = [(0, 1.04, 0, 0), (D, 1.13, R.choice([-.02, .02]), 0)]
        elif mode == 'pull': pts = [(0, 1.14, 0, 0), (D, 1.05, 0, 0)]
        elif mode == 'panR': pts = [(0, 1.12, 0.06, 0), (D, 1.12, -0.06, 0)]
        elif mode == 'panL': pts = [(0, 1.12, -0.06, 0), (D, 1.12, 0.06, 0)]
        elif mode == 'close': cx = R.choice([-.12, .12, 0]); pts = [(0, 1.32, cx, -0.04), (D, 1.40, cx * 1.1, -0.05)]
        elif mode == 'shake':
            pts = [(0, 1.12, 0, 0)]
            for j in range(10): pts.append((us(0.07 * (j + 1)), 1.12, (0.02 if j % 2 else -0.02) * (1 - j / 10), (0.012 if j % 3 else -0.012) * (1 - j / 10)))
            pts.append((D, 1.16, 0, 0))
        else: pts = [(0, 1.06, 0, 0), (D, 1.08, 0, 0)]
        kf(seg, KP.uniform_scale, [(o, s) for o, s, _, _ in pts]); kf(seg, KP.position_x, [(o, x) for o, _, x, _ in pts]); kf(seg, KP.position_y, [(o, y) for o, _, _, y in pts])
        kf(seg, KP.saturation, [(0, -0.10)]); kf(seg, KP.contrast, [(0, 0.08)]); kf(seg, KP.brightness, [(0, -0.05)])

    for k, s in enumerate(shots):
        t0, t1 = s['t0'], s['t1']; D = us(t1 - t0); im = s['img']
        if im.startswith('GRID'):
            n = int(im.split(':')[1]); seg = dr.VideoSegment(ui(f'grid_{n}'), trange(us(t0), D))
            if n == 0: kf(seg, KP.uniform_scale, [(0, 1.0), (D, 1.06)])
            else:
                cx, cy = GRIDPOS[n]; Z = C.get('grid_zoom', 2.3); a1, a2 = min(D, us(0.25)), min(D, us(1.1))
                kf(seg, KP.uniform_scale, [(0, 1.0), (a1, 1.0), (a2, Z), (D, Z * 1.04)])
                kf(seg, KP.position_x, [(0, 0.0), (a1, 0.0), (a2, -cx * Z), (D, -cx * Z * 1.04)])
                kf(seg, KP.position_y, [(0, 0.0), (a1, 0.0), (a2, -cy * Z), (D, -cy * Z * 1.04)])
            script.add_segment(seg, 'bg'); continue
        p = img(im)
        if not p: missing.add(im); p = img(f"PH_L{s['line']:03d}") or img('BG_00_DARK_VOID') or ui('black')
        seg = dr.VideoSegment(p, trange(us(t0), D)); cam(seg, D, s['cam'], k); script.add_segment(seg, 'bg')

    # ---------- characters ----------
    def placement(name, pos, p):
        w, h = size(p); f = min(1920 / w, 1080 / h); hf = h * f / 1080; wf = w * f / 1920
        host = name.startswith('HOST_')
        if pos == 'FG':
            if 'PINE' in name: s = 1.08 / wf; return dict(x=0, y=1 - hf * s + 0.02, s=s)
            s = 1.05 / wf; return dict(x=0, y=-1 + hf * s - 0.02, s=s)
        th, x, bottom = {'R': (0.80, 0.60, -1.08), 'L': (0.72, -0.52, -1.06), 'C': (0.78, 0.0, -1.06), 'FAR': (0.30, 0.18, -0.30), 'BIG': (1.30, 0.0, -1.35)}.get(pos, (0.78, 0, -1.06))
        if host and pos == 'C': th, bottom = 0.85, -1.1
        if host and w / h > 0.6: th, bottom = 0.6, -1.08
        if 'EYES' in name: th, bottom = (0.16, 0.05) if pos != 'C' else (0.3, -0.15)
        if name.startswith('PR_'): th, bottom = (0.5, -0.75) if pos != 'BIG' else (1.0, -1.0)
        if 'GROUP' in name or 'CROWD' in name or 'DIGGERS' in name: th = min(th, 0.62)
        s = th / hf
        if wf * s > 1.5: s = 1.5 / wf
        return dict(x=x, y=bottom + hf * s, s=s, hf=hf * s)

    def steps(y, D, period, amp):
        pts = []; t = 0.0; k = 0
        while us(t) < D: pts.append((us(t), y + (amp if k % 2 else 0.0))); t += period / 2; k += 1
        pts.append((D, y)); return pts

    def anim(seg, a, D, P_):
        s, x, y = P_['s'], P_['x'], P_['y']; Ds = D / US
        def XY(xs, ys): kf(seg, KP.position_x, xs); kf(seg, KP.position_y, ys)
        if a in ('walkL', 'walkR'):
            d = -1 if a == 'walkL' else 1; x0, x1 = -d * 0.75, d * 0.35
            XY([(0, x0), (D, x1)], steps(y, D, 0.55, 0.012)); kf(seg, KP.uniform_scale, [(0, s), (D, s)])
            kf(seg, KP.rotation, [(o, (0.8 if j % 2 else -0.8)) for j, (o, _) in enumerate(steps(0, D, 0.55, 0))])
            kf(seg, KP.alpha, [(0, 0.0), (us(0.3), 1.0)])
        elif a in ('runL', 'runR'):
            d = -1 if a == 'runL' else 1
            XY([(0, -d * 1.6), (D, d * 1.6)], steps(y, D, 0.3, 0.02)); kf(seg, KP.uniform_scale, [(0, s), (D, s)])
        elif a == 'pace':
            XY([(0, -1.4), (us(0.6), x - 0.05), (D * 0.5, x + 0.04), (D, x - 0.02)], steps(y, D, 0.26, 0.025)); kf(seg, KP.uniform_scale, [(0, s), (D, s)])
        elif a == 'walkIn':
            s0 = s * 0.62; y0 = y + (P_['hf'] * (1 - 0.62)) * 0.55
            pts = steps(0, D, 0.6, 0.012); ys = [(o, y0 + (y - y0) * o / D + v) for o, v in pts]
            kf(seg, KP.uniform_scale, [(0, s0), (D, s)]); XY([(0, x), (D, x)], ys); kf(seg, KP.alpha, [(0, 0.0), (us(0.5), 1.0)])
        elif a in ('flyL', 'flyR'):
            d = -1 if a == 'flyL' else 1
            XY([(0, -d * 1.7), (D * 0.5, 0.0), (D, d * 1.7)], [(0, y + 0.25), (D * 0.25, y + 0.32), (D * 0.5, y + 0.22), (D * 0.75, y + 0.3), (D, y + 0.25)])
            kf(seg, KP.uniform_scale, [(0, s * 0.8), (D, s * 0.8)])
        elif a == 'flyUp':
            XY([(0, x), (D, x + 0.1)], [(0, y - 0.3), (D, y + 2.2)]); kf(seg, KP.uniform_scale, [(0, s), (D, s * 0.6)])
        elif a == 'flyAway':
            XY([(0, x), (D, x + 0.6)], [(0, y), (D, y + 0.9)]); kf(seg, KP.uniform_scale, [(0, s * 0.9), (D, s * 0.25)])
            kf(seg, KP.alpha, [(0, 0.0), (us(0.3), 1.0), (D - us(0.5), 1.0), (D, 0.0)])
        elif a in ('enterR', 'enterL'):
            d = 1 if a == 'enterR' else -1; tin = min(Ds * 0.4, 1.1)
            ys = [(o, v) for o, v in steps(y, us(tin), 0.5, 0.012)] + [(D, y + 0.008)]
            XY([(0, d * 1.6), (us(tin), x), (D, x - d * 0.02)], ys)
            kf(seg, KP.uniform_scale, [(0, s), (us(tin), s), (D, s * 1.025)])
        elif a == 'rise':
            XY([(0, x), (D, x)], [(0, y - 0.5), (us(0.6), y), (D, y + 0.01)])
            kf(seg, KP.alpha, [(0, 0.0), (us(0.4), 1.0)]); kf(seg, KP.uniform_scale, [(0, s), (D, s * 1.03)])
        elif a == 'fade':
            kf(seg, KP.alpha, [(0, 0.0), (min(D, us(1.2)), 0.92), (max(0, D - us(0.4)), 0.92), (D, 0.0)])
            kf(seg, KP.uniform_scale, [(0, s * 0.97), (D, s * 1.04)]); XY([(0, x), (D, x)], [(0, y), (D, y)])
        elif a == 'creep':
            kf(seg, KP.alpha, [(0, 0.0), (us(0.7), 1.0)]); kf(seg, KP.uniform_scale, [(0, s * 0.85), (D, s * 1.18)])
            XY([(0, x), (D, x)], [(0, y), (D, y + 0.04)])
        elif a == 'recoil':
            XY([(0, x), (us(0.15), x + 0.05), (us(0.4), x + 0.03), (D, x + 0.03)], [(0, y), (us(0.15), y + 0.02), (D, y)])
            kf(seg, KP.uniform_scale, [(0, s), (us(0.15), s * 0.97), (D, s * 0.99)])
        elif a == 'tremble':
            pts = [(0, x)]; t = 0.0; j = 0
            while t < Ds: pts.append((us(t), x + (0.006 if j % 2 else -0.006))); t += 0.07; j += 1
            XY(pts, [(0, y), (D, y)]); kf(seg, KP.uniform_scale, [(0, s), (D, s * 1.02)]); kf(seg, KP.alpha, [(0, 0.0), (us(0.25), 1.0)])
        elif a == 'drive':
            XY([(0, x), (D, x)], steps(y, D, 0.5, 0.006)); kf(seg, KP.uniform_scale, [(0, s), (D, s)])
        else:  # idle
            kf(seg, KP.alpha, [(0, 0.0), (us(0.35), 1.0)]); kf(seg, KP.uniform_scale, [(0, s), (D, s * 1.03)])
            XY([(0, x), (D, x + (-0.01 if x > 0 else 0.01))], [(0, y), (D, y + 0.008)])

    for s in shots:
        t0, t1 = s['t0'], s['t1']; D = us(t1 - t0); chars = 0
        for name, pos, a in s['layers']:
            name = SUB.get(name, name); swap = None
            if a.startswith('swap:'): swap = a.split(':')[1]; a = 'idle'
            p = img(name)
            if not p: missing.add(name); continue
            host = name.startswith('HOST_')
            if host: tr = 'host'
            elif pos == 'FG': tr = 'fg'
            elif 'EYES' in name: tr = 'eyes'
            else: tr = ['ch1', 'ch2', 'ch3'][min(chars, 2)]; chars += 1
            flip = host and pos == 'R'
            mv = a if a[:4] in ('walk', 'runL', 'runR', 'flyL', 'flyR') and a != 'walkIn' else ''
            if mv and name in FACING: flip = FACING[name] != mv[-1]
            parts = [(name, p, 0, D)] if not (swap and img(swap)) else [(name, p, 0, D // 2), (swap, img(swap), D // 2, D - D // 2)]
            for j, (nm, pp, off, dd) in enumerate(parts):
                PP = placement(nm, pos, pp)
                seg = dr.VideoSegment(pp, trange(us(t0) + off, dd), clip_settings=ClipSettings(flip_horizontal=flip))
                if pos == 'FG':
                    kf(seg, KP.uniform_scale, [(0, PP['s']), (dd, PP['s'] * 1.04)]); kf(seg, KP.position_x, [(0, 0.0), (dd, 0.03)]); kf(seg, KP.position_y, [(0, PP['y']), (dd, PP['y'])])
                else: anim(seg, a if j == 0 else 'fade', dd, PP)
                script.add_segment(seg, tr if j == 0 else 'ch3')

    # ---------- atmosphere per shot (merged runs) ----------
    OVL = {'fog': ('OV_FOG', 'ov_fog', 0.7), 'snow': ('OV_SNOW', 'ov_snow', 0.85), 'rain': ('OV_RAIN', 'ov_rain', 0.55), 'dust': ('OV_DUST', 'ov_dust', 0.5), 'rays': ('OV_RAYS', 'ov_rays', 0.45)}

    def runs(key):
        out = []
        for s in shots:
            if key in s['fx'].split():
                if out and abs(out[-1][1] - s['t0']) < 1e-6: out[-1][1] = s['t1']
                else: out.append([s['t0'], s['t1']])
        return out
    for key, (f, tr, al) in OVL.items():
        for t0, t1 in runs(key):
            D = us(t1 - t0); seg = dr.VideoSegment(ui(f), trange(us(t0), D))
            if key == 'fog':
                kf(seg, KP.uniform_scale, [(0, 1.35), (D, 1.35)]); kf(seg, KP.position_y, [(0, -0.55), (D, -0.55)]); kf(seg, KP.position_x, [(0, -0.25), (D, -0.25 + min(0.5, (t1 - t0) * 0.02))])
            elif key == 'snow':
                kf(seg, KP.uniform_scale, [(0, 1.3), (D, 1.3)]); kf(seg, KP.position_y, [(0, 0.15), (D, 0.15 - min(0.3, (t1 - t0) * 0.03))]); kf(seg, KP.position_x, [(0, 0.05), (D, -0.05)])
            else: kf(seg, KP.uniform_scale, [(0, 1.1), (D, 1.18)])
            kf(seg, KP.alpha, [(0, 0.0), (us(0.6), al), (max(us(0.6), D - us(0.5)), al), (D, 0.0)]); script.add_segment(seg, tr)
    for t0, t1 in runs('flicker'):
        D = us(t1 - t0); seg = dr.VideoSegment(ui('black'), trange(us(t0), D)); R = random.Random(int(t0)); pts = []; t = 0.0
        while t < t1 - t0: pts.append((us(t), R.choice([0.0, 0.05, 0.12, 0.0, 0.2, 0.03]))); t += R.uniform(0.12, 0.6)
        kf(seg, KP.alpha, pts); script.add_segment(seg, 'dim')
    SFX = []
    for s in shots:
        if 'lightning' in s['fx'].split():
            for off, du, pk in [(0.15, 0.35, 0.85), (0.6, 0.25, 0.55)]:
                seg = dr.VideoSegment(ui('white'), trange(us(s['t0'] + off), us(du))); kf(seg, KP.alpha, [(0, 0.0), (us(0.04), pk), (us(du), 0.0)]); script.add_segment(seg, 'flash')
    for i in CHAPTERS_GRID:
        t = b[i]; seg = dr.VideoSegment(ui('black'), trange(us(max(0, t - 0.35)), us(0.7))); kf(seg, KP.alpha, [(0, 0.0), (us(0.35), 1.0), (us(0.7), 0.0)]); script.add_segment(seg, 'black')
    seg = dr.VideoSegment(ui('black'), trange(0, us(1.2))); kf(seg, KP.alpha, [(0, 1.0), (us(1.2), 0.0)]); script.add_segment(seg, 'black')
    seg = dr.VideoSegment(ui('black'), trange(us(VO_END - 1.5), us(TAIL + 1.5))); kf(seg, KP.alpha, [(0, 0.0), (us(1.5), 1.0)]); script.add_segment(seg, 'black')
    vr = []
    for s_ in shots:
        if s_['img'].startswith('GRID'): continue  # no vignette on grid shots
        if vr and abs(vr[-1][1] - s_['t0']) < 1e-6: vr[-1][1] = s_['t1']
        else: vr.append([s_['t0'], s_['t1']])
    if vr: vr[-1][1] = END
    for a_, z_ in vr: script.add_segment(dr.VideoSegment(ui('vignette'), trange(us(a_), us(z_ - a_))), 'vignette')
    script.add_segment(dr.VideoSegment(ui('bars'), trange(0, us(END))), 'bars')

    # ---------- text ----------
    def tstyle(sz, col, al=1): return TextStyle(size=sz, bold=True, color=col, align=al, auto_wrapping=True, max_line_width=0.9)
    for i, n in CHAPTERS_GRID.items():
        t0 = b[i] + 1.15; t1 = b[i + 1] + 0.2; D = max(us(1.5), us(t1 - t0))
        s1 = dr.TextSegment(f'#{n}', trange(us(t0), D), style=tstyle(14.0, (0.85, 0.08, 0.08)), border=TextBorder(color=(0, 0, 0), width=40.0), clip_settings=ClipSettings(transform_y=0.22))
        s2 = dr.TextSegment(NAMES.get(n, f'#{n}'), trange(us(t0 + 0.15), D - us(0.15)), style=tstyle(20.0, (0.96, 0.95, 0.92)), border=TextBorder(color=(0, 0, 0), width=50.0),
                            shadow=TextShadow(alpha=0.8, color=(0, 0, 0), diffuse=15.0, distance=6.0, angle=-45.0), clip_settings=ClipSettings(transform_y=-0.05))
        for s_ in (s1, s2): DD = s_.target_timerange.duration; kf(s_, KP.uniform_scale, [(0, 1.25), (us(0.35), 1.0), (DD, 1.04)])
        script.add_segment(s1, 'title1'); script.add_segment(s2, 'title2'); SFX.append((t0, 'title_hit', 2.5, 0.5, 0))
    for i, txt in TEXT_POPS.items():
        style = None
        if isinstance(txt, dict): style = txt.get('style'); txt = txt['text']
        t = b[i] + 0.3; hit = [w[3] for w in W if w[0] == i and _wn(w[1]).startswith(SYNC.get(i, '#'))]
        if hit: t = hit[0] - 0.05
        date = style == 'date' if style else bool(re.search(r'\b1[0-9]{3}\b|\b20[0-9]{2}\b', txt) or any(m in txt.upper() for m in MONTHS))
        D = us(min(2.6, max(1.6, b[i + 1] - t + 0.3)))
        if date: seg = dr.TextSegment(txt, trange(us(t), D), style=tstyle(9.0, (0.92, 0.9, 0.85), 0), border=TextBorder(color=(0, 0, 0), width=40.0), clip_settings=ClipSettings(transform_x=-0.62, transform_y=-0.74))
        else:
            col = (0.9, 0.1, 0.1) if '%' in txt else (0.96, 0.95, 0.9)
            seg = dr.TextSegment(txt, trange(us(t), D), style=tstyle(18.0 if len(txt) < 8 else 12.0, col), border=TextBorder(color=(0, 0, 0), width=55.0),
                                 shadow=TextShadow(alpha=0.8, color=(0, 0, 0), diffuse=12.0, distance=6.0, angle=-45.0), clip_settings=ClipSettings(transform_y=0.45))
            kf(seg, KP.uniform_scale, [(0, 0.5), (us(0.12), 1.12), (us(0.24), 1.0), (D, 1.03)])
        script.add_segment(seg, 'pop1')

    # ---------- captions on ~50% of the lines (short chunks, synced to the words) ----------
    capc = C.get('captions', {})
    RED = set(capc.get('red', [])); YEL = set(capc.get('yellow', []))
    for s in scenes:  # per-scene caption words from scenes.json
        cw = s.get('caption_words') or {}
        RED |= {_wn(x) for x in cw.get('red', [])}; YEL |= {_wn(x) for x in cw.get('yellow', [])}
    every = capc.get('every_nth_line', 2); maxw = capc.get('max_words', 4)
    CAP_SKIP = set(CHAPTERS_GRID) | set(TEXT_POPS)
    cap_lines = [i for i in range(N) if i % every == 0 and i not in CAP_SKIP]
    ncap = 0
    for i in cap_lines:
        ws = [w for w in W if w[0] == i]
        if not ws: continue
        chunks, cur = [], []
        for w in ws:
            key = _wn(w[1])
            if key in RED or key in YEL:
                if cur: chunks.append(cur); cur = []
                chunks.append([w]); continue
            cur.append(w)
            if len(cur) >= maxw or w[1].endswith(('.', ',', '?', '!')): chunks.append(cur); cur = []
        if cur: chunks.append(cur)
        for k, ch in enumerate(chunks):
            a = ch[0][3]; z = chunks[k + 1][0][3] if k + 1 < len(chunks) else min(b[i + 1], ch[-1][3] + 0.6)
            if z - a < 0.2: continue
            txt = ' '.join(w[1] for w in ch).upper().strip(',')
            key = _wn(ch[0][1]) if len(ch) == 1 else ''
            col, sz = ((0.92, 0.12, 0.12), 9.5) if key in RED else (((1.0, 0.85, 0.1), 9.0) if key in YEL else ((1.0, 1.0, 1.0), 7.5))
            seg = dr.TextSegment(txt, trange(us(a), us(z - a)), style=TextStyle(size=sz, bold=True, color=col, align=1, auto_wrapping=True, max_line_width=0.8),
                                 border=TextBorder(color=(0, 0, 0), width=45.0), shadow=TextShadow(alpha=0.7, color=(0, 0, 0), diffuse=10.0, distance=4.0, angle=-45.0),
                                 clip_settings=ClipSettings(transform_y=-0.70))
            if key in RED or key in YEL:
                DD = us(z - a); kf(seg, KP.uniform_scale, [(0, 0.6), (min(DD, us(0.12)), 1.12), (min(DD, us(0.24)), 1.0), (DD, 1.02)])
            script.add_segment(seg, 'cap'); ncap += 1

    # ---------- audio ----------
    script.add_segment(dr.AudioSegment(VO, trange(0, us(VO_END)), volume=1.0), 'voice')
    _lend = {}

    def put(seg, pool):
        t = seg.target_timerange.start; e = t + seg.target_timerange.duration
        for tr in pool:
            if _lend.get(tr, -1) <= t: script.add_segment(seg, tr); _lend[tr] = e; return True
        return False

    def loop(f, t0, t1, tracks, vol, fin=1.5, fout=1.5):
        L = adur(f) / US; t = t0
        while t < t1 - 0.3:
            du = min(L - 0.05, t1 - t); seg = dr.AudioSegment(f, trange(us(t), us(du)), source_timerange=trange(0, us(du)), volume=vol)
            seg.add_fade(us(min(fin, du / 3)), us(min(fout, du / 3))); put(seg, tracks)
            if t + du >= t1 - 0.05: break
            t += du - min(fout, du / 3)
    amb = sorted(AMBIENCE.items())
    for j, (i, nm) in enumerate(amb):
        t0 = b[i] if i == 0 else b[i] - 1.0; t1 = (b[amb[j + 1][0]] + 1.0) if j + 1 < len(amb) else END
        f = sfile(nm) or sfile('low_drone')
        if not f: miss_s.add(nm); continue
        loop(f, t0, t1, ['amb1', 'amb2', 'amb3'], DRONE_VOL if nm in drones else 0.2)
    mvol = C.get('music_volume', 0.09)
    for t, du, off, f in MPLAN:
        seg = dr.AudioSegment(f, trange(us(t), us(du)), source_timerange=trange(us(off), us(du)), volume=mvol)
        seg.add_fade(us(min(1.2, du / 3)), us(min(1.2, du / 3))); put(seg, ['mus1', 'mus2', 'mus3'])
    for s in shots:
        d = s['t1'] - s['t0']
        for n, at, v in s['sfx']:
            if n == 'silence': continue
            t = s['t0'] + at * d
            if n in long_: SFX.append((t, n, s['t1'] - t + 0.6, v, 1))
            elif n.startswith('riser'): SFX.append((max(0, s['t1'] - 2.2), n, 2.4, v, 0))
            else:
                f = sfile(n)
                if BEATS and at > 0 and f in ATT and n not in drones:  # a sound on the cut itself (at 0) simply follows the cut
                    hit = t + ATT[f]; w_ = SN['window_s']; x = beats.nearest(BEATS, hit, max(hit - w_, s['t0'] + ATT[f]), min(hit + w_, max(hit, s['t1'] - 0.05)))
                    sfx_rep.append(dict(sfx=n, t=hit, new=x))
                    if x is not None: t = x - ATT[f]
                SFX.append((t, n, min(4.0, d + 1.0), v, 0))
        if 'lightning' in s['fx'].split() and not any(x[0] == 'thunder' for x in s['sfx']): SFX.append((s['t0'] + 0.15, 'x_thunder_close', 3.0, 0.45, 0))
    SFX.sort(key=lambda x: x[0]); nsfx = 0
    for t, n, du, v, fade in SFX:
        if n in drones: v = DRONE_VOL
        f = sfile(n)
        if not f: miss_s.add(n); continue
        du = min(du, adur(f) / US - 0.02)
        if du < 0.1: continue
        seg = dr.AudioSegment(f, trange(us(t), us(du)), source_timerange=trange(0, us(du)), volume=v)
        if fade or du > 2.0: seg.add_fade(us(min(0.5, du / 4)), us(min(0.9, du / 3)))
        if put(seg, [f'sfx{i}' for i in range(1, 7)]): nsfx += 1
    script.save()
    draft = os.path.join(OUT, draft_name, 'draft_content.json')
    report = dict(episode=ep_id, draft=draft, duration=END, lines=N, shots=len(shots), captions=ncap, caption_lines=len(cap_lines), sfx=nsfx,
                  missing_images=sorted(missing), missing_sfx=sorted(miss_s))
    if BEATS: report['beat_snap'] = dict(targets=len(BEATS), cuts=cut_rep, sfx=sfx_rep)
    os.makedirs(os.path.join(ep.dir, 'build'), exist_ok=True)
    json.dump(report, open(os.path.join(ep.dir, 'build', 'last_build.json'), 'w', encoding='utf-8'), indent=1)
    print(f"built {draft}\n  {END:.1f}s  lines {N}  shots {len(shots)}  captions {ncap}  sfx {nsfx}")
    if BEATS: print(f"  beats: {sum(r['new'] is not None for r in cut_rep)} of {len(cut_rep)} cuts and {sum(r['new'] is not None for r in sfx_rep)} of {len(sfx_rep)} sound hits are on a beat")
    if missing: print(f'  missing images ({len(missing)}):', ', '.join(sorted(missing)[:40]))
    if miss_s: print('  missing sfx:', ', '.join(sorted(miss_s)))
    return report
