"""Hira Science Academy – E-Sheet Maker 2027 backend (Flask).
Endpoints: POST /api/esheet/logo | /preview | /make ; GET /health. No third-party services are called."""
import io, os, re, time, threading, subprocess, tempfile, base64, hashlib
from collections import defaultdict, deque, OrderedDict
from flask import Flask, request, jsonify, Response, send_from_directory
from PIL import Image, ImageDraw, ImageOps
import pypdf
from esheet_pdf import build_pdf, THEMES, TOTAL_PAGES

MAX_LOGO_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 25_000_000
ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP"}
RATE_LIMIT_MAKE = int(os.environ.get("ESHEET_MAKES_PER_HOUR", "6"))
RATE_LIMIT_ANY = int(os.environ.get("ESHEET_REQUESTS_PER_MIN", "40"))
RATE_LIMIT_PREVIEW = int(os.environ.get("ESHEET_PREVIEWS_PER_MIN", "150"))   # previews + background page loading
_gen_slots = threading.BoundedSemaphore(int(os.environ.get("ESHEET_MAX_CONCURRENT", "3")))
_hits = defaultdict(deque)
_lock = threading.Lock()

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 7 * 1024 * 1024
if os.environ.get("BEHIND_PROXY") == "1":   # set when running behind nginx / Cloudflare
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)


def err(msg, code=400):
    return jsonify(error=msg), code


def limited(bucket, limit, window):
    ip = request.remote_addr or "?"
    now = time.time()
    with _lock:
        q = _hits[(bucket, ip)]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            return True
        q.append(now)
    return False


@app.after_request
def headers(r):
    allowed = [o.strip() for o in os.environ.get("ESHEET_ALLOWED_ORIGIN", "").split(",") if o.strip()]
    req_origin = request.headers.get("Origin", "")
    if allowed and request.path.startswith("/api/") and ("*" in allowed or req_origin in allowed):
        r.headers["Access-Control-Allow-Origin"] = req_origin if req_origin in allowed else "*"
        r.headers["Vary"] = "Origin"
        r.headers["Access-Control-Expose-Headers"] = "X-Pages, X-Filename"
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "same-origin"
    r.headers["Cache-Control"] = "no-store" if request.path.startswith("/api/") else r.headers.get("Cache-Control", "public, max-age=300")
    return r


@app.errorhandler(413)
def too_big(_):
    return err("The upload is too large (logo: at most 5 MB).", 413)


# ---------- validation ----------
CTRL = re.compile(r"[\x00-\x1f\x7f]")
LATIN_OK = re.compile(r"^[\u0020-\u007e\u00a0-\u024f\u2010-\u2027\u2030-\u203a]*$")  # Latin + common punctuation


def clean(v, maxlen):
    return re.sub(r"\s+", " ", CTRL.sub(" ", v or "")).strip()[:maxlen]


def parse_fields(form):
    name = clean(form.get("name"), 90)
    address = clean(form.get("address"), 160)
    phones = [clean(form.get(k), 30) for k in ("phone", "phone2")]
    if len(name) < 3:
        raise ValueError("Please write your institute's name (at least 3 characters).")
    for label, v in (("institute name", name), ("address", address)):
        if not LATIN_OK.match(v):
            raise ValueError("The %s must use English (Latin) letters. Urdu text is not supported in this version." % label)
    for p in phones:
        if p and not re.match(r"^[0-9+()\-./ ]{5,30}$", p):
            raise ValueError("Phone numbers may contain only digits, spaces and + ( ) - . /")
    theme = form.get("theme", "navy")
    if theme not in THEMES:
        raise ValueError("Unknown colour theme.")
    return name, address, [p for i, p in enumerate(phones) if p and p not in phones[:i]], theme


def process_logo(data):
    """Validate a PNG/JPEG/WEBP, strip metadata, remove a plain border-connected background, return PNG bytes."""
    try:
        im = Image.open(io.BytesIO(data))
        fmt = im.format
        if fmt not in ALLOWED_FORMATS:
            raise ValueError
        if im.width * im.height > MAX_PIXELS:
            raise OverflowError
        im.verify()
        im = Image.open(io.BytesIO(data))
        im = ImageOps.exif_transpose(im).convert("RGBA")
    except OverflowError:
        raise ValueError("The logo picture has too many pixels. Please use a smaller image.")
    except Exception:
        raise ValueError("The logo must be a valid PNG, JPG, JPEG or WEBP image.")
    im.thumbnail((700, 700))
    px = im.load()
    w, h = im.size
    corners = [px[0, 0], px[w - 1, 0], px[0, h - 1], px[w - 1, h - 1]]
    if all(c[3] > 250 for c in corners):           # opaque corners: try to remove a plain background
        ref = corners[0]
        if all(sum(abs(a - b) for a, b in zip(c[:3], ref[:3])) < 60 for c in corners):
            for xy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2)):
                if px[xy][3] > 250 and sum(abs(a - b) for a, b in zip(px[xy][:3], ref[:3])) < 60:
                    ImageDraw.floodfill(im, xy, (255, 255, 255, 0), thresh=48)
    bbox = im.getchannel("A").getbbox()
    if not bbox:
        raise ValueError("The logo seems to be empty after background removal. Please try another image.")
    im = im.crop(bbox)
    out = io.BytesIO(); im.save(out, "PNG", optimize=True)
    return out.getvalue()


def logo_from_request():
    f = request.files.get("logo")
    if not f:
        return None
    data = f.read(MAX_LOGO_BYTES + 1)
    if len(data) > MAX_LOGO_BYTES:
        raise ValueError("The logo picture is too large (at most 5 MB).")
    if not data:
        return None
    return process_logo(data)


def make_checked_pdf(name, address, phones, logo, theme):
    pdf = build_pdf(name, address, phones, logo, theme)
    r = pypdf.PdfReader(io.BytesIO(pdf))
    n = len(r.pages)
    box = r.pages[0].mediabox
    if n != TOTAL_PAGES or abs(float(box.width) - 595.28) > 1 or abs(float(box.height) - 841.89) > 1:
        raise RuntimeError("Page check failed: %d pages" % n)
    return pdf, n


# ---------- routes ----------
@app.post("/api/esheet/logo")
def api_logo():
    if limited("any", RATE_LIMIT_ANY, 60):
        return err("Too many requests. Please wait a minute.", 429)
    try:
        png = logo_from_request()
    except ValueError as e:
        return err(str(e))
    if not png:
        return err("Please choose a logo picture.")
    return jsonify(png="data:image/png;base64," + base64.b64encode(png).decode())


@app.post("/api/esheet/make")
def api_make():
    if limited("make", RATE_LIMIT_MAKE, 3600):
        return err("You have reached the limit of %d E-Sheets per hour. Please try again later." % RATE_LIMIT_MAKE, 429)
    try:
        name, address, phones, theme = parse_fields(request.form)
        logo = logo_from_request()
    except ValueError as e:
        return err(str(e))
    if not _gen_slots.acquire(timeout=10):
        return err("The server is busy. Please try again in a moment.", 503)
    try:
        pdf, n = make_checked_pdf(name, address, phones, logo, theme)
    except Exception:
        app.logger.exception("pdf failed")
        return err("We could not make the PDF. Please try again.", 500)
    finally:
        _gen_slots.release()
    fname = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-")[:50] + "-E-Sheet-2027.pdf"
    return Response(pdf, mimetype="application/pdf", headers={
        "X-Pages": str(n), "X-Filename": fname, "Content-Length": str(len(pdf)),
        "Access-Control-Expose-Headers": "X-Pages, X-Filename"})


_PREVIEW_CACHE = OrderedDict()
_PREVIEW_MAX = 64


@app.post("/api/esheet/preview")
def api_preview():
    """Real render (same code as the PDF) of ONE page as PNG. Only that page is drawn, and results are cached."""
    if limited("preview", RATE_LIMIT_PREVIEW, 60):
        return err("Too many requests. Please wait a minute.", 429)
    try:
        name, address, phones, theme = parse_fields(request.form)
        logo = logo_from_request()
        page = int(request.form.get("page", "1"))
        if not 1 <= page <= TOTAL_PAGES:
            raise ValueError("Page must be between 1 and %d." % TOTAL_PAGES)
    except ValueError as e:
        return err(str(e))
    key = hashlib.sha1(repr((name, address, phones, theme, page, logo)).encode()).hexdigest()
    hit = _PREVIEW_CACHE.get(key)
    if hit:
        _PREVIEW_CACHE.move_to_end(key)
        return Response(hit, mimetype="image/png", headers={"X-Cache": "hit"})
    if not _gen_slots.acquire(timeout=5):
        return err("The server is busy.", 503)
    try:
        pdf = build_pdf(name, address, phones, logo, theme, only_page=page)
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "s.pdf"); open(src, "wb").write(pdf)
            subprocess.run(["pdftoppm", "-r", "72", "-png", "-singlefile", src, os.path.join(d, "o")], check=True, timeout=30)
            png = open(os.path.join(d, "o.png"), "rb").read()
    except FileNotFoundError:
        return err("Preview renderer not installed (poppler-utils).", 501)
    except Exception:
        app.logger.exception("preview failed")
        return err("Preview failed.", 500)
    finally:
        _gen_slots.release()
    _PREVIEW_CACHE[key] = png
    while len(_PREVIEW_CACHE) > _PREVIEW_MAX:
        _PREVIEW_CACHE.popitem(last=False)
    return Response(png, mimetype="image/png")


@app.get("/health")
def health():
    return "ok"


@app.get("/")
def root():
    from flask import redirect
    return redirect("/e-sheet-maker/")


@app.get("/e-sheet-maker/")
def page():
    return send_from_directory(os.path.join(os.path.dirname(__file__), "static"), "index.html")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")))
