#!/usr/bin/env bash
# Delta setup (Linux, macOS, Git Bash): installs what is missing from skills.json, skips what is already there.
#   ./setup.sh             install        ./setup.sh --check     only show what would be installed
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) PY=python ;;   # Windows: same Python as delta.bat
    *)  # Linux / macOS: the engine's own .venv
        if [ ! -x .venv/bin/python ]; then
            case " $* " in *" --check "*) PY=python3 ;; *) python3 -m venv .venv; PY=.venv/bin/python ;; esac
        else PY=.venv/bin/python; fi ;;
esac
if ! "$PY" -c "import sys; sys.exit(sys.version_info < (3, 12))"; then
    echo "Python 3.12 or newer is needed (python.org)."; exit 1
fi
exec "$PY" engine/setup_tools.py "$@"
