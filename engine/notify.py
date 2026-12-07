"""A Windows notification. Sent by the engine itself, so it also comes when Delta Studio is closed.
Switch: Delta Studio > Settings > Notifications (.studio/app.json {"notify": false})."""
import json, os, subprocess, sys
from xml.sax.saxutils import escape
from common import HOME, ROOT

APP = 'Delta.Studio'
SETTINGS = os.path.join(HOME, '.studio', 'app.json')
PS = ("$ErrorActionPreference='Stop';"
      "[void][Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime];"
      "[void][Windows.Data.Xml.Dom.XmlDocument,Windows.Data.Xml.Dom,ContentType=WindowsRuntime];"
      "$x=New-Object Windows.Data.Xml.Dom.XmlDocument;$x.LoadXml($env:DELTA_TOAST);"
      "$n=[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('" + APP + "');"
      "$n.Show((New-Object Windows.UI.Notifications.ToastNotification $x));Write-Output $n.Setting")


def enabled():
    try: return json.load(open(SETTINGS, encoding='utf-8')).get('notify', True)
    except (OSError, ValueError): return True


def _register():
    """Windows shows the name and icon of the app only when it knows them (current user only)."""
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r'Software\Classes\AppUserModelId' + '\\' + APP) as k:
        winreg.SetValueEx(k, 'DisplayName', 0, winreg.REG_SZ, 'Delta Studio')
        p = os.path.join(ROOT, 'studio', 'assets', 'delta.png')
        if os.path.exists(p): winreg.SetValueEx(k, 'IconUri', 0, winreg.REG_SZ, p)


def notify(title, text='', wait=False, force=False):
    """Never raises. wait=True returns Windows' answer ("Enabled", "DisabledForUser", ...)."""
    if os.name != 'nt' or not (force or enabled()): return None
    try:
        _register()
        xml = f'<toast><visual><binding template="ToastGeneric"><text>{escape(title[:120])}</text><text>{escape(text[:240])}</text></binding></visual></toast>'
        p = subprocess.Popen(['powershell', '-NoProfile', '-NonInteractive', '-Command', PS], env=dict(os.environ, DELTA_TOAST=xml), stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE if wait else subprocess.DEVNULL, stderr=subprocess.STDOUT if wait else subprocess.DEVNULL, text=True, creationflags=0x08000000)
        return p.communicate(timeout=30)[0].strip() if wait else None
    except Exception as e:
        print(f'notification not shown: {e}', file=sys.stderr); return str(e) if wait else None
