#!/bin/sh
# Starts the app on Linux, macOS or WSL. The first start installs what is missing into this folder.
# Needs Python 3.12 or newer and Node.js 20 or newer; on a Mac also: brew install livekit
set -e
cd "$(dirname "$0")"
python=${PYTHON:-python3}
"$python" -c 'import sys; sys.exit(sys.version_info < (3, 12))' || { echo "Python 3.12 or newer is needed. If you have it under another name: PYTHON=python3.13 ./run.sh"; exit 1; }
[ -x .venv/bin/python ] || "$python" -m venv .venv
cmp -s requirements.txt .venv/installed.txt || { echo "Installing Python packages…"; .venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt; cp requirements.txt .venv/installed.txt; }
if [ ! -f web/dist/index.html ] || [ -n "$(find web/src web/static web/build.mjs web/package-lock.json -newer web/dist/index.html)" ]; then
  command -v npm >/dev/null || { echo "Node.js 20 or newer is needed to build the page: https://nodejs.org"; exit 1; }
  echo "Building the page…"; (cd web && npm ci --no-audit --no-fund --silent && npm run --silent build)
fi
exec .venv/bin/python -m app
