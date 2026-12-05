import io, json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import pypdf
from PIL import Image
import app as A

def png(color=(255,255,255), box=(20,20,80,80), size=(100,100), fmt="PNG"):
    im = Image.new("RGB", size, color); im.paste((200,30,30), box)
    b = io.BytesIO(); im.save(b, fmt); return b.getvalue()

def client():
    A._hits.clear(); return A.app.test_client()

def post(c, path, data, logo=None, fn="l.png", mt="image/png"):
    d = dict(data)
    if logo is not None: d["logo"] = (io.BytesIO(logo), fn, mt)
    return c.post(path, data=d, content_type="multipart/form-data")

base = {"name": "City Science Academy", "address": "Main Road", "phone": "0300-1234567", "theme": "navy"}

def test_name_required():
    r = post(client(), "/api/esheet/make", {**base, "name": " a "}); assert r.status_code == 400

def test_optional_fields_and_34_pages_a4():
    r = post(client(), "/api/esheet/make", {"name": "Hira Academy", "theme": "hira"})
    assert r.status_code == 200 and r.headers["X-Pages"] == "34"
    rd = pypdf.PdfReader(io.BytesIO(r.data)); assert len(rd.pages) == 34
    for p in rd.pages: assert abs(float(p.mediabox.width)-595.28)<1 and abs(float(p.mediabox.height)-841.89)<1
    txt = [p.extract_text() for p in rd.pages]
    assert all("Hira Academy" in t for t in txt) and "Page 34 of 34" in txt[33]
    assert "PRACTICE E-SHEET 2027" in txt[0] and "INSTRUCTIONS" in txt[0]
    assert "NOT FOR USE" in txt[1] and "NOT FOR USE" in txt[32]
    assert "Q. No. 2 (i)" in txt[2] and "Section I" in txt[2] and "Q. No. 4 (ix)" in txt[15]
    assert "Q. No. 5" in txt[16] and "Section II" in txt[16] and "Page 3 of 3" in txt[30] and "Q. No. 9" in txt[30]
    assert "Rough Work" in txt[31] and "MCQs RESPONSE PART" in txt[33] and "AWARD SHEET" in txt[33]

def test_all_themes():
    for t in A.THEMES:
        r = post(client(), "/api/esheet/make", {**base, "theme": t}); assert r.status_code == 200, t

def test_bad_theme_and_phone_and_urdu():
    c = client()
    assert post(c, "/api/esheet/make", {**base, "theme": "x"}).status_code == 400
    assert post(c, "/api/esheet/make", {**base, "phone": "abc<script>"}).status_code == 400
    assert post(c, "/api/esheet/make", {**base, "name": "اکیڈمی ہیرا"}).status_code == 400

def test_long_text_fits():
    r = post(client(), "/api/esheet/make", {"name": "X"*90, "address": "Y "*80, "phone": "1234567", "phone2": "7654321"})
    assert r.status_code == 200

def test_logo_formats_and_bg_removal():
    c = client()
    for fmt, mt in (("PNG","image/png"),("JPEG","image/jpeg"),("WEBP","image/webp")):
        r = post(c, "/api/esheet/logo", {}, png(fmt=fmt), "l."+fmt.lower(), mt); assert r.status_code == 200, fmt
    out = Image.open(io.BytesIO(__import__("base64").b64decode(r.get_json()["png"].split(",")[1])))
    assert out.size[0] < 100 and out.mode == "RGBA"          # white border removed and cropped
    r = post(client(), "/api/esheet/make", base, png()); assert r.status_code == 200 and r.headers["X-Pages"] == "34"

def test_invalid_logo_rejected():
    c = client()
    assert post(c, "/api/esheet/logo", {}, b"not an image", "a.png").status_code == 400
    gif = io.BytesIO(); Image.new("RGB",(10,10)).save(gif,"GIF")
    assert post(c, "/api/esheet/logo", {}, gif.getvalue(), "a.gif", "image/gif").status_code == 400
    assert post(c, "/api/esheet/logo", {}, b"\0"*(8*1024*1024), "big.png").status_code == 413

def test_rate_limit():
    c = client()
    for _ in range(A.RATE_LIMIT_MAKE): assert post(c, "/api/esheet/make", base).status_code == 200
    assert post(c, "/api/esheet/make", base).status_code == 429

def test_preview_png():
    r = post(client(), "/api/esheet/preview", {**base, "page": "1"})
    assert r.status_code == 200 and r.data[:4] == b"\x89PNG"
    assert post(client(), "/api/esheet/preview", {**base, "page": "35"}).status_code == 400

def test_no_third_party_dependency():
    src = open(os.path.join(os.path.dirname(__file__), "..", "static", "index.html")).read() + open(A.__file__).read()
    assert "waqasnawaz" not in src.lower() and "Waqas Nawaz" not in src

def test_urdu_artwork_and_paper_code():
    r = post(client(), "/api/esheet/make", {"name": "Hira Academy"})
    rd = pypdf.PdfReader(io.BytesIO(r.data))
    names = lambda i: [im.name for im in rd.pages[i].images]
    assert len(rd.pages[0].images) >= 2      # Urdu heading + instruction block (original Nastaliq artwork)
    assert len(rd.pages[2].images) >= 1      # Urdu header line on inner pages
    assert len(rd.pages[33].images) >= 4     # MCQ page Urdu labels
    assert len(rd.pages[1].images) == 0      # NOT-FOR-USE page has no Urdu
