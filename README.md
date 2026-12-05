# Hira Science Academy – E-Sheet Maker 2027
Original 34-page practice E-Sheet generator. Python/Flask + ReportLab + Pillow. No third-party site or API is used.

## Files
- `esheet_pdf.py` – PDF engine (34-page layout, 9 themes, watermark, header/footer)
- `app.py` – API: `POST /api/esheet/logo | /preview | /make`, `GET /health`, page at `/e-sheet-maker/`
- `static/index.html` – frontend (form, live preview, generate/preview/download/print/edit/theme)
- `tests/test_esheet.py` – automated checks (`python -m pytest tests`)

## Requirements
Python 3.10+, `pip install -r requirements.txt`, system packages `poppler-utils` (live preview), `fonts-dejavu-core` (footer text). The Urdu is Nastaliq artwork in `assets/urdu_*.png` (placement in `assets/urdu_boxes.json`), so no Urdu font or libraqm is needed. Keep the `assets/` folder next to `esheet_pdf.py`.

## Deploy at https://hiraacademy.com.pk/e-sheet-maker/
1. Upload the folder to a VPS you control (e.g. `/var/www/esheet`), then `pip install -r requirements.txt`.
2. Run: `BEHIND_PROXY=1 gunicorn -w 2 -b 127.0.0.1:5000 app:app` (use a systemd service).
3. nginx, added to the existing site's server block (existing pages untouched):
```
location /e-sheet-maker/ { proxy_pass http://127.0.0.1:5000; proxy_set_header X-Forwarded-For $remote_addr; client_max_body_size 7m; }
location /api/esheet/    { proxy_pass http://127.0.0.1:5000; proxy_set_header X-Forwarded-For $remote_addr; client_max_body_size 7m; }
```
4. If the main site is shared hosting that cannot run Python, host this on a subdomain/VPS and proxy these two paths to it.

## Config (env vars)
`ESHEET_MAKES_PER_HOUR` (6), `ESHEET_REQUESTS_PER_MIN` (40), `ESHEET_MAX_CONCURRENT` (3), `BEHIND_PROXY` (1 behind nginx).
Rate limits are in memory per worker; use Cloudflare rules or Redis for strict multi-worker limits.

## Page map (same structure as the BISE Lahore OSM answer book)
1 Title page · 2 Not-for-use back · 3-16 Short questions Q.2(i)-Q.4(ix), two per page · 17-31 Long questions Q.5-Q.9, 3 pages each · 32 Rough work · 33 Not-for-use back · 34 MCQ response (24) + award sheet.
Title page Paper Code has 4 digit columns, as on the board sheet. Odd/even pages are offset like the board sheet (duplex). QR/barcodes are generated per page and say PRACTICE; no board logo or board name is used.

## Deploy from GitHub (free, with working preview)
GitHub Pages cannot run this app (it is Python). Push the repo to GitHub, then on https://render.com: New > Blueprint (or Web Service) > pick the repo > it reads `render.yaml`/`Dockerfile`. Open `https://<name>.onrender.com/e-sheet-maker/`.
Free instances sleep when idle; the first preview can take about 30 s. Link to it from hiraacademy.com.pk, or embed it with an iframe.
If the page itself stays on another domain, set `window.ESHEET_API_BASE` in `static/index.html` to the Render URL and `ESHEET_ALLOWED_ORIGIN` to your site's origin.
