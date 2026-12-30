# Cloudflare Pages deployment

## Build configuration

Connect the SwC GitHub repository to Cloudflare Pages and configure:

- Production branch: main
- Framework preset: None
- Root directory: repository root
- Build command: npm run build:pages
- Build output directory: web
- Functions directory: leave unset

The root `.python-version` file pins the Cloudflare Pages build Python to 3.12. This matches `pyproject.toml` (`>=3.12,<3.13`) and prevents the Pages image default of Python 3.13.3 from rejecting the project during its automatic `pip install .` step. Cloudflare Pages supports `.python-version` as a build-image version override. The build then runs `npm ci` against the committed package-lock.json, vendors the pinned Pyodide runtime into web/vendor/pyodide, checks the vendored files, and leaves web/ ready for Pages. Do not replace npm ci with npm install in the release build.

The root URL is the beginner-facing overview; the interactive workspace is served from `/workspace.html`. Keep both pages in the published output. Keep `web/_headers` in the published output. It defines the document policy and the stricter worker policy separately. Preserve the worker response's connect-src 'self', worker-src 'none', and frame-ancestors 'none' directives. Do not add a Pages Functions directory or _worker.js advanced mode; this app is served as static assets.

## Preview verification

Before promoting a new deployment, check the preview URL:

- **Page headers:** curl -sSI "$PREVIEW_URL/", curl -sSI "$PREVIEW_URL/index.html", and curl -sSI "$PREVIEW_URL/workspace.html"; confirm exactly one Content-Security-Policy header per response and frame-ancestors 'none'.
- **Worker headers:** curl -sSI "$PREVIEW_URL/worker.js"; confirm one CSP header, connect-src 'self', worker-src 'none', and frame-ancestors 'none'.
- **Runtime assets:** fetch /vendor/pyodide/pyodide.js and /vendor/pyodide/pyodide.asm.wasm; confirm successful responses, JavaScript MIME for the loader, application/wasm for the WASM, and immutable cache headers.
- **Challenge:** complete all eight cards; confirm the score, both same-result cases, and the visible no-proof caveat.
- **Whole project:** run a prepared project and inspect the three-column file summary at desktop, 375px and 320px widths. Confirm that the page itself does not overflow horizontally.
- **Keyboard:** move through the tablist with arrow keys, then test Home and End.
- **Timeout and network:** verify a timed-out worker is terminated and the network canary receives no request.
- **CSP:** confirm there are no unexpected browser CSP violations.

Do not claim that a particular deployed commit is live until the Pages deployment metadata confirms its source SHA.
