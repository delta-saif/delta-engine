"""Delta Studio: the FastAPI server on 127.0.0.1 + a desktop window (pywebview).

  python studio/app.py            desktop window
  python studio/app.py --browser  open in the web browser instead (same app)
  python studio/app.py --server   only the server (for tests)
  delta studio [--browser]   (delta studio is an alias)"""
import os, socket, sys, threading, time, webbrowser

STUDIO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, STUDIO)


def free_port(start):
    for p in range(start, start + 50):
        with socket.socket() as s:
            try:
                s.bind(('127.0.0.1', p)); return p
            except OSError:
                continue
    raise SystemExit('no free port')


def main(browser=False, port=8765, server_only=False):
    import uvicorn
    from server import app
    port = free_port(port)
    cfg = uvicorn.Config(app, host='127.0.0.1', port=port, log_level='warning')
    srv = uvicorn.Server(cfg)
    th = threading.Thread(target=srv.run, daemon=True); th.start()
    for _ in range(100):
        if srv.started: break
        time.sleep(0.05)
    url = f'http://127.0.0.1:{port}/'
    print(f'Delta Studio: {url}', flush=True)
    if browser or server_only:
        if browser: webbrowser.open(url)
        try:
            while th.is_alive(): time.sleep(1)
        except KeyboardInterrupt:
            pass
        return
    from window import open_window
    open_window(url)  # returns when the window is closed; jobs already started keep running in their own processes
    srv.should_exit = True


if __name__ == '__main__':
    a = sys.argv[1:]
    main(browser='--browser' in a, port=int(a[a.index('--port') + 1]) if '--port' in a else 8765, server_only='--server' in a)
