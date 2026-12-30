# Cloudflare Pages deployment

## Dashboard settings

1. In Cloudflare, open **Workers & Pages** and select **Create application** → **Pages** → **Connect to Git**.
2. Authorize the GitHub account and select the `SwC` repository.
3. Select the `deploy/cloudflare-pages-headers` branch for the first preview build. Do not enable production deployment or merge this branch without approval.
4. Set **Framework preset** to **None**.
5. Set **Build command** to `npm run build:pages`.
6. Set **Build output directory** to `web`.
7. Leave the root directory at the repository root. Do not configure a Functions directory or `_worker.js` advanced mode; `_headers` is for static asset responses.
8. Save and deploy the branch as a preview only. The build installs the locked package manifest dependencies, copies the configured Pyodide runtime into `web/vendor/pyodide`, checks that copy, and publishes `web/` as the static output directory.
9. Keep `web/_headers` in the output directory. It sets the exact document CSP on `/` and `/index.html`, a separate and stricter single CSP on `/worker.js`, common security headers, no-store for app routes, immutable long cache for `/vendor/*`, and the WASM content type. Both page and worker policies retain `frame-ancestors 'none'`.

## Preview verification checklist

Run these checks against the deployed preview URL before approving any production deployment:

- **Page headers:** `curl -sSI "$PREVIEW_URL/"` and `curl -sSI "$PREVIEW_URL/index.html"`; confirm exactly one `Content-Security-Policy` header per response and `frame-ancestors 'none'`.
- **Worker headers:** `curl -sSI "$PREVIEW_URL/worker.js"`; confirm exactly one CSP header, `connect-src 'self'`, `worker-src 'none'`, and `frame-ancestors 'none'`. Ensure it is not combined with the document CSP.
- **Runtime assets:** fetch `/vendor/pyodide/pyodide.js` and `/vendor/pyodide/pyodide.asm.wasm`; expect successful responses, JavaScript MIME for the loader, `application/wasm` for the WASM, and immutable cache headers.
- **Examples:** in the browser, run all eight Challenge examples plus the remaining built-ins; confirm actual verdicts, two-sentence explanations, and at least two same-result cases.
- **Timeout:** compare functions containing an infinite loop; verify the worker is terminated and the result says `NOT TESTED`.
- **Blocked network:** run the sandbox network probe and verify the canary receives zero requests.
- **Whole project:** open the Whole project tab, run a prepared project, and check that the static and observed output renders.
- **Phone:** use a narrow phone viewport, verify the editor and controls fit without horizontal overflow.
- **CSP console:** confirm there are no unexpected CSP violations in browser developer tools.

Do not merge or publish to production until the preview passes these checks and is explicitly approved.
