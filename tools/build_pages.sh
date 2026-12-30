#!/usr/bin/env sh
set -eu

npm install
python3 tools/vendor_pyodide.py
python3 tools/vendor_pyodide.py --check
# Cloudflare Pages serves this directory verbatim, including its _headers file.
test -f web/_headers
test -f web/vendor/pyodide/pyodide.js
printf '%s\n' 'Cloudflare Pages output ready: web/'
