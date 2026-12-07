"""The Delta Studio window: portrait, frameless, with acrylic glass behind the page (Windows).

glass   the desktop shows through, blurred (Windows 10 1803 or newer, "Transparency effects" on)
dark    no blur possible: dark, slightly see-through window
solid   even that failed: plain dark window

The mode is checked again every 3 s, so switching "Transparency effects" in Windows switches the app too.
Moving and resizing are done here, because a frameless window has no border of its own."""
import ctypes, json, os, sys, threading, time
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'engine'))
from home import HOME  # noqa: E402
PREFS = os.path.join(HOME, '.studio', 'window.json')
W, H, MIN = 480, 900, (400, 560)
TRANSPARENCY = 80  # percent: 100 = only the blur, 0 = plain dark
WIN = os.name == 'nt'


def load_prefs():
    try: return json.load(open(PREFS, encoding='utf-8'))
    except (OSError, ValueError): return {}


def save_prefs(**kw):
    p = {**load_prefs(), **kw}; os.makedirs(os.path.dirname(PREFS), exist_ok=True)
    json.dump(p, open(PREFS + '.tmp', 'w', encoding='utf-8')); os.replace(PREFS + '.tmp', PREFS)


def glass_supported():
    """Blur needs Windows 10 1803+, transparency effects on, no high contrast and no remote session."""
    if not WIN or os.environ.get('DELTA_NO_GLASS') or sys.getwindowsversion().build < 17134: return False
    import winreg
    u = ctypes.windll.user32
    if u.GetSystemMetrics(0x1000): return False  # remote desktop
    class HC(ctypes.Structure): _fields_ = [('cb', wintypes.UINT), ('flags', wintypes.DWORD), ('name', wintypes.LPWSTR)]
    hc = HC(ctypes.sizeof(HC), 0, None)
    if u.SystemParametersInfoW(0x42, hc.cb, ctypes.byref(hc), 0) and hc.flags & 1: return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as k:
            return bool(winreg.QueryValueEx(k, 'EnableTransparency')[0])
    except OSError: return True


class _Accent(ctypes.Structure): _fields_ = [('state', ctypes.c_int), ('flags', ctypes.c_int), ('color', ctypes.c_uint), ('anim', ctypes.c_int)]
class _Attr(ctypes.Structure): _fields_ = [('attr', ctypes.c_int), ('data', ctypes.c_void_p), ('size', ctypes.c_size_t)]


def _accent(hwnd, state, color=0):
    """4 = acrylic, 2 = colour with alpha, 0 = off. This one keeps its blur when another window is active (Mica does not)."""
    try: f = ctypes.windll.user32.SetWindowCompositionAttribute
    except AttributeError: return False
    a = _Accent(state, 0, color, 0); f.argtypes = [wintypes.HWND, ctypes.POINTER(_Attr)]; f.restype = wintypes.BOOL
    return bool(f(hwnd, ctypes.byref(_Attr(19, ctypes.addressof(a), ctypes.sizeof(a)))))


def _dwm(hwnd, attr, value):
    v = ctypes.c_int(value); return ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(hwnd), attr, ctypes.byref(v), 4) == 0


class Studio:
    """What the page can call: window.pywebview.api.<name>(). Names with _ stay private."""

    def __init__(self):
        self._win = None; self._hwnd = None; self._size = (W, H); self._mode = 'solid'; self._busy = False; self._stop = False
        self._top = bool(load_prefs().get('on_top')); self._see = int(load_prefs().get('transparency', TRANSPARENCY))

    # ---- called from the page
    def state(self):
        return {'mode': self._mode, 'on_top': self._top, 'transparency': self._see}

    def set_transparency(self, pct):
        self._see = max(0, min(100, int(pct)))
        if self._mode == 'glass': _accent(self._hwnd, 4, self._tint())
        else: self._invoke(self._apply)
        save_prefs(transparency=self._see); return self.state()

    def set_on_top(self, on):
        self._top = bool(on); save_prefs(on_top=self._top)  # not pywebview's on_top: it freezes the app when called from the page
        if self._hwnd: ctypes.windll.user32.SetWindowPos(self._hwnd, ctypes.c_void_p(-1 if self._top else -2), 0, 0, 0, 0, 0x4013)
        return self.state()

    def minimize(self): ctypes.windll.user32.PostMessageW(self._hwnd, 0x112, 0xF020, 0)

    def close(self): self._win.destroy()

    def drag(self, edge='move'):
        """Follow the mouse until the button is released. edge: move, or any of l r t b (e.g. 'br')."""
        if self._busy or not self._hwnd: return
        self._busy = True
        try: self._follow(edge)
        finally: self._busy = False
        self._remember()

    # ---- inside
    def _tint(self):
        return max(1, round(255 * (1 - self._see / 100))) << 24 | 0x100E0E  # AABBGGRR; alpha 0 would switch the blur off

    def _invoke(self, fn):
        from System import Action
        self._win.native.BeginInvoke(Action(fn))

    def _rect(self):
        r = wintypes.RECT(); ctypes.windll.user32.GetWindowRect(self._hwnd, ctypes.byref(r)); return r

    def _follow(self, edge):
        u = ctypes.windll.user32; key = 2 if u.GetSystemMetrics(23) else 1  # left-handed mouse
        u.GetAsyncKeyState.restype = ctypes.c_short
        p0, p = wintypes.POINT(), wintypes.POINT(); u.GetCursorPos(ctypes.byref(p0)); r = self._rect(); last = None
        s = u.GetDpiForWindow(self._hwnd) / 96; mw, mh = int(MIN[0] * s), int(MIN[1] * s)
        while u.GetAsyncKeyState(key) < 0:
            u.GetCursorPos(ctypes.byref(p)); dx, dy = p.x - p0.x, p.y - p0.y
            l, t, rr, b = r.left, r.top, r.right, r.bottom
            if edge == 'move': l += dx; rr += dx; t += dy; b += dy
            else:
                if 'l' in edge: l = min(l + dx, rr - mw)
                if 'r' in edge: rr = max(rr + dx, l + mw)
                if 't' in edge: t = min(t + dy, b - mh)
                if 'b' in edge: b = max(b + dy, t + mh)
            if (dx, dy) != last:
                u.SetWindowPos(self._hwnd, None, l, t, rr - l, b - t, 0x4014)  # no z-order, no activate, async
                last = (dx, dy)
            time.sleep(0.008)

    def _remember(self):
        if not self._hwnd or ctypes.windll.user32.IsIconic(self._hwnd): return
        r = self._rect(); s = ctypes.windll.user32.GetDpiForWindow(self._hwnd) / 96
        save_prefs(x=int(r.left / s), y=int(r.top / s), w=int((r.right - r.left) / s), h=int((r.bottom - r.top) / s))

    def _apply(self):
        """Pick the best look this PC can show. Runs on the window's own thread."""
        form = self._win.native
        if glass_supported() and _accent(self._hwnd, 4, self._tint()): mode, op = 'glass', 1.0
        else:
            _accent(self._hwnd, 0); mode, op = 'dark', 1 - 0.25 * self._see / 100
        try: form.Opacity = op
        except Exception: mode = 'solid' if mode == 'dark' else mode
        self._mode = mode

    def _before_show(self):
        from System.Drawing import Color, Size
        form = self._win.native; self._hwnd = form.Handle.ToInt64(); k = ctypes.windll.user32.GetDpiForWindow(self._hwnd) / 96
        form.Size = Size(int(self._size[0] * k), int(self._size[1] * k))  # removing the border made it smaller
        form.BackColor = Color.Black  # black = see-through for the glass
        st = ctypes.windll.user32.GetWindowLongW(self._hwnd, -16)
        ctypes.windll.user32.SetWindowLongW(self._hwnd, -16, st | 0x20000)  # minimize from the taskbar
        _dwm(self._hwnd, 33, 2)            # round corners (Windows 11)
        _dwm(self._hwnd, 34, 0x00302C2C)   # thin dark border
        self._apply()

    def _watch(self):
        """Windows "Transparency effects" switched while the app is open."""
        from System import Action
        was = glass_supported()
        while not self._stop:
            time.sleep(3)
            now = glass_supported()
            if now == was: continue
            was = now
            try:
                self._win.native.Invoke(Action(self._apply))
                self._win.evaluate_js(f'window.setGlass && setGlass({json.dumps(self._mode)})')
            except Exception as e: print('glass switch failed:', e, flush=True)


def _place():
    """Last position when it is still on a screen, else the right edge of the main screen."""
    import webview
    p = load_prefs(); scr = webview.screens; w, h = max(MIN[0], p.get('w', W)), max(MIN[1], p.get('h', H))
    if 'x' in p and any(s.x - 40 <= p['x'] + w / 2 <= s.x + s.width and s.y - 10 <= p['y'] <= s.y + s.height - 80 for s in scr): return p['x'], p['y'], w, h
    m = next((s for s in scr if s.x == 0 and s.y == 0), scr[0]); h = min(h, m.height - 80)
    return m.x + m.width - w - 24, m.y + (m.height - h) // 2, w, h


def open_window(url, focus=True, on_ready=None):
    """Blocks until the window is closed."""
    import webview
    focus = focus and not os.environ.get('DELTA_NO_FOCUS')  # tests
    if WIN: ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Delta.Studio')  # own taskbar icon, not Python's
    s = Studio(); x, y, w, h = _place(); s._size = (w, h)
    if not WIN:
        s._win = webview.create_window('Delta Studio', url, width=w, height=h, min_size=MIN, background_color='#0e0e10', js_api=s)
        webview.start(); return
    s._win = webview.create_window('Delta Studio', url, x=x, y=y, width=w, height=h, min_size=MIN, frameless=True, easy_drag=False, shadow=True,
                                   transparent=True, on_top=s._top, js_api=s, focus=focus, background_color='#0e0e10')
    s._win.events.before_show += s._before_show
    def closing(): s._stop = True; s._remember()
    s._win.events.closing += closing
    def started():
        threading.Thread(target=s._watch, daemon=True).start()
        if on_ready: on_ready(s)
    webview.start(started, icon=os.path.join(ROOT, 'studio', 'assets', 'delta.ico'))
