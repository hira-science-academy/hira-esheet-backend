"""Hira Science Academy E-Sheet Maker: 34-page practice E-Sheet in the layout of the BISE Lahore OSM answer book
(title page, NOT-FOR-USE back, 14 short-question pages, 15 long-question pages, rough work, NOT-FOR-USE back,
MCQ response + award sheet), with the institute's name and logo in place of the board's.
All artwork is drawn here; no board logo or board text is included."""
import io
from functools import lru_cache
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor, Color, white, black
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
from reportlab.graphics.barcode import code128, qr
from reportlab.graphics.shapes import Drawing
from reportlab.graphics import renderPDF
from PIL import Image, ImageDraw, ImageFont

TOTAL_PAGES = 34
W, H = A4
S = W / 920.0            # reference sheet is measured in a 920-px-wide frame; S converts px -> pt
EVEN_SHIFT = -32         # even pages are shifted left (duplex scanning layout, same as the board sheet)

THEMES = {  # id: (label, main, accent)
    "navy": ("Navy & Red", "#1b2a6b", "#c62828"),
    "maroon": ("Maroon & Navy", "#7a1f2b", "#1b2a6b"),
    "green": ("Green & Red", "#0b5d3b", "#b71c1c"),
    "teal": ("Teal & Orange", "#0f4c5c", "#e36414"),
    "blue": ("Royal Blue & Sky", "#0d47a1", "#0288d1"),
    "purple": ("Purple & Pink", "#4a148c", "#ad1457"),
    "charcoal": ("Charcoal & Red", "#222831", "#d32f2f"),
    "hira": ("Hira Navy & Gold", "#12306b", "#d99a00"),
    "bw": ("Black & White", "#000000", "#4d4d4d"),
}

_F = "/usr/share/fonts/truetype/dejavu/"
pdfmetrics.registerFont(TTFont("DV", _F + "DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("DVB", _F + "DejaVuSans-Bold.ttf"))

import os
_FF = "/usr/share/fonts/truetype/freefont/"
URDU_REG = os.environ.get("ESHEET_URDU_FONT", _FF + "FreeSerif.ttf")        # apt: fonts-freefont-ttf
URDU_BOLD = os.environ.get("ESHEET_URDU_FONT_BOLD", _FF + "FreeSerifBold.ttf")

ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix"]
SHORT_PARTS = [(q, r) for q in (2, 3, 4) for r in ROMAN]          # 27 parts, two per page -> pages 3-16
PAGE_MAP = ([("title", None), ("blank", None)]
            + [("short", SHORT_PARTS[i:i + 2]) for i in range(0, 27, 2)]
            + [("long", (q, p)) for q in (5, 6, 7, 8, 9) for p in (1, 2, 3)]
            + [("rough", None), ("blank", None), ("mcq", None)])
assert len(PAGE_MAP) == TOTAL_PAGES

# ---------- Urdu (shaped with PIL/raqm, drawn as an image) ----------
U = {
    "hidayat": "ہدایات",
    "i1": "امیدوار کو صرف نیلے یا کالے بال پوائنٹ / مارکر کے استعمال کی اجازت ہے۔",
    "i2": "اس بات کا خاص خیال رکھیں کہ دائرہ مکمل پُر ہو اور سیاہی دائرے سے باہر نہ نکلے۔",
    "i3": "مثال: (۱) صحیح (۲) غلط (۳) غلط",
    "i4": "کاغذ کو موڑنا، سٹیپل کرنا یا کاٹنا منع ہے۔",
    "i5": "دائروں کے اوپر دی گئی مخصوص جگہ پر Roll No. اور Paper Code لکھیے اور نیچے دیے گئے دائروں کو اس طرح پُر کریں کہ ہر خانے میں ایک ہندسہ آئے۔",
    "note": "نوٹ:",
    "n1": "ایک سے زیادہ دائروں کو پُر کرنے یا کاٹ کر پُر کرنے کی صورت میں مذکورہ جواب / رول نمبر / پیپر کوڈ غلط تصور ہو گا جس کی تمام ذمہ داری طالب علم پر ہوگی۔",
    "hdr": "جس سوال کا جواب دینا مطلوب ہے اس کی دی گئی جگہ پر جواب بیرونی نشانات اور سطور کے اندر محدود رکھیں۔",
    "student": "(امیدوار خود پُر کرے)",
    "examiner": "(صرف ممتحن پُر کرے)",
    "official": "(برائے سرکاری استعمال، مارکنگ سنٹر)",
    "mcqnote": "1. ایک سے زیادہ دائروں کو پُر کرنے یا کاٹ کر پُر کرنے کی صورت میں مذکورہ جواب غلط تصور ہو گا۔",
}
_RS = 6  # render scale (px per pt)


@lru_cache(maxsize=256)
def urdu_png(text, size_pt, bold, width_pt):
    """Wrap + shape right-to-left text; return (png_bytes, w_pt, h_pt)."""
    f = ImageFont.truetype(URDU_BOLD if bold else URDU_REG, int(size_pt * _RS),
                           layout_engine=ImageFont.Layout.RAQM)
    maxw = width_pt * _RS
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if f.getlength(t, direction="rtl", language="ur") <= maxw or not cur:
            cur = t
        else:
            lines.append(cur); cur = w
    if cur:
        lines.append(cur)
    lh = int(size_pt * _RS * 1.75)
    im = Image.new("RGBA", (int(maxw), lh * len(lines) + 4), (255, 255, 255, 0))
    d = ImageDraw.Draw(im)
    for i, ln in enumerate(lines):
        wd = f.getlength(ln, direction="rtl", language="ur")
        d.text((maxw - wd, i * lh + lh * 0.12), ln, font=f, fill=(0, 0, 0, 255), direction="rtl", language="ur")
    b = io.BytesIO(); im.save(b, "PNG")
    return b.getvalue(), width_pt, im.height / _RS


def _wrap(text, font, size, width, max_lines):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if pdfmetrics.stringWidth(t, font, size) <= width:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while pdfmetrics.stringWidth(lines[-1] + "…", font, size) > width and len(lines[-1]) > 1:
            lines[-1] = lines[-1][:-1]
        lines[-1] += "…"
    return lines


def _fit(text, font, sizes, width, max_lines):
    for s in sizes:
        lines = _wrap(text, font, s, width, 99)
        if len(lines) <= max_lines and all(pdfmetrics.stringWidth(l, font, s) <= width for l in lines):
            return s, lines
    s = sizes[-1]
    return s, _wrap(text, font, s, width, max_lines)


def initials(name):
    skip = {"and", "of", "the", "for", "&", "a", "in"}
    ws = [w for w in "".join(ch if ch.isalnum() or ch == " " else " " for ch in name).split() if w.lower() not in skip]
    if len(ws) >= 2:
        return "".join(w[0] for w in ws[:4]).upper()
    return (ws[0][:3] if ws else "ESM").upper()


def mix(c, t):  # lighten colour c towards white by t (0..1)
    return Color(c.red + (1 - c.red) * t, c.green + (1 - c.green) * t, c.blue + (1 - c.blue) * t)


class Sheet:
    def __init__(self, name, address, phones, logo_png, theme):
        _, main, acc = THEMES.get(theme, THEMES["navy"])
        self.name, self.address, self.phones = name, address, phones
        self.main, self.acc = HexColor(main), HexColor(acc)
        self.pale = mix(self.main, 0.55)
        self.logo = ImageReader(io.BytesIO(logo_png)) if logo_png else None
        self.logo_size = self.logo.getSize() if logo_png else None
        self.buf = io.BytesIO()
        self.c = canvas.Canvas(self.buf, pagesize=A4, pageCompression=1)
        self.c.setTitle("E-Sheet 2027 - %s" % name)
        self.c.setAuthor("Hira Science Academy E-Sheet Maker")
        self.c.setSubject("34-page practice E-Sheet")
        self.dx = 0          # per-page horizontal shift in px

    # ---- coordinate helpers (px in the 920-wide reference frame, y measured from top) ----
    def X(self, px): return (px + self.dx) * S
    def Y(self, py): return H - py * S

    def txt(self, px, py, s, font="Helvetica", size=8, color=black, align="l"):
        c = self.c; c.setFillColor(color); c.setFont(font, size)
        x, y = self.X(px), self.Y(py)
        (c.drawString if align == "l" else c.drawCentredString if align == "c" else c.drawRightString)(x, y, s)

    def line(self, x1, y1, x2, y2, w=0.8, color=None):
        c = self.c; c.setStrokeColor(color or black); c.setLineWidth(w)
        c.line(self.X(x1), self.Y(y1), self.X(x2), self.Y(y2))

    def rect(self, x1, y1, x2, y2, w=0.8, color=None, fill=None):
        c = self.c; c.setLineWidth(w); c.setStrokeColor(color or black)
        if fill is not None: c.setFillColor(fill)
        c.rect(self.X(x1), self.Y(y2), (x2 - x1) * S, (y2 - y1) * S, stroke=1, fill=1 if fill is not None else 0)

    def bubble(self, cx, cy, label=None, r=7.0):
        c = self.c; c.setStrokeColor(self.pale); c.setLineWidth(0.6)
        c.circle(self.X(cx), self.Y(cy), r * S, stroke=1, fill=0)
        if label is not None:
            c.setFillColor(self.pale); c.setFont("Helvetica", r * S * 1.25)
            c.drawCentredString(self.X(cx), self.Y(cy) - r * S * 0.42, str(label))

    def urdu(self, key_or_text, right_px, top_px, size_pt, width_pt, bold=False, text=None):
        png, w, h = urdu_png(text or U[key_or_text], size_pt, bold, round(width_pt, 1))
        self.c.drawImage(ImageReader(io.BytesIO(png)), self.X(right_px) - w, self.Y(top_px) - h, w, h, mask="auto")
        return h

    # ---- furniture on every page ----
    def furniture(self, n):
        c = self.c
        # registration crosshairs
        for (x, y) in ((87, 45), (871, 45), (87, 1262), (871, 1262)):
            self.line(x - 10, y, x + 10, y, 1.6); self.line(x, y - 10, x, y + 10, 1.6)
            c.setFillColor(black); c.circle(self.X(x), self.Y(y), 2.2, stroke=0, fill=1)
        # QR (left, page number below), barcode, QR (right, tag below)
        val = "HSA-ESHEET-2027-P%02d" % n
        for qx in (118, 775):
            w = qr.QrCodeWidget(val); b = w.getBounds()
            d = Drawing(60 * S, 60 * S, transform=[60 * S / (b[2] - b[0]), 0, 0, 60 * S / (b[3] - b[1]), 0, 0]); d.add(w)
            renderPDF.draw(d, c, self.X(qx), self.Y(135))
        bc = code128.Code128(val, barHeight=60 * S, barWidth=0.6, quiet=False)
        sx = (205 * S) / bc.width
        c.saveState(); c.translate(self.X(375), self.Y(135)); c.scale(sx, 1); bc.drawOn(c, 0, 0); c.restoreState()
        self.txt(147, 156, "%02d" % n, "Times-Roman", 9, black, "c")
        self.txt(843, 152, "PRACTICE", "Times-Roman", 9, black, "r")
        # small footer: institute + page (practice, not official)
        c.setFillColor(HexColor("#777777")); c.setFont("DV", 6.2)
        foot = "%s  |  Practice E-Sheet, not an official board document  |  Page %d of %d" % (
            _wrap(self.name, "DV", 6.2, 190, 1)[0], n, TOTAL_PAGES)
        c.drawCentredString(self.X(479), 17, foot)

    def urdu_header(self):
        self.urdu("hdr", 668, 143, 7.2, 345)

    # ---- pages ----
    def p_title(self):
        c, m, a = self.c, self.main, self.acc
        # logo (crest position)
        if self.logo:
            iw, ih = self.logo_size; bw, bh = 125 * S, 137 * S
            s = min(bw / iw, bh / ih); dw, dh = iw * s, ih * s
            c.drawImage(self.logo, self.X(128) + (bw - dw) / 2, self.Y(312) + (bh - dh) / 2, dw, dh, mask="auto")
        # institute name block
        width = 470 * S
        size, lines = _fit(self.name.upper(), "Helvetica-Bold", [23, 20, 17, 15, 13, 11, 9.5], width, 2)
        info = []
        if self.address: info += _wrap(self.address, "Helvetica", 7.6, width, 2)
        if self.phones: info.append("Ph: " + ", ".join(self.phones))
        nl = len(lines); base = 244 if nl == 2 else 262
        c.setFillColor(m); c.setFont("Helvetica-Bold", size)
        for i, ln in enumerate(lines):
            c.drawCentredString(self.X(512), self.Y(base + i * (size * 1.45 / S)), ln)
        iy = base + (nl - 1) * (size * 1.45 / S) + 20
        c.setFillColor(HexColor("#333333")); c.setFont("Helvetica", 7.6)
        for ln in info:
            c.drawCentredString(self.X(512), self.Y(iy), ln); iy += 12
        # subject box
        self.rect(368, 345, 612, 375, 1.4, m)
        self.txt(490, 366, "PRACTICE E-SHEET 2027", "Helvetica-Bold", 11, m, "c")
        # date boxes
        self.txt(332, 429, "Date:", "Helvetica", 10)
        for i, ch in enumerate("DDMMYYYY"):
            self.rect(380 + i * 23.3, 410, 380 + (i + 1) * 23.3, 438, 0.8, m)
            self.txt(391.6 + i * 23.3, 403, ch, "Helvetica", 7, black, "c")
        for ytxt, lab in ((416, "Morning"), (435, "Evening")):
            self.txt(574, ytxt, lab, "Helvetica", 8.5)
        for yy, lt in ((412, "M"), (431, "E")):
            c.setStrokeColor(m); c.setLineWidth(0.8); c.circle(self.X(634), self.Y(yy), 6.2 * S, stroke=1, fill=0)
            self.txt(634, yy + 2.6, lt, "Helvetica-Bold", 6, black, "c")
        # roll no / paper code
        for (x0, x1, n, ttl) in ((331, 452, 6, "Roll No."), (471, 553, 3, "Paper Code")):
            self.rect(x0, 459, x1, 477, 0.9, m); self.txt((x0 + x1) / 2, 473, ttl, "Helvetica", 9, black, "c")
            self.rect(x0, 477, x1, 700, 0.9, m)
            cw = (x1 - x0) / n
            for i in range(n):
                self.rect(x0 + i * cw, 477, x0 + (i + 1) * cw, 503, 0.8, m)
                for d in range(10):
                    self.bubble(x0 + cw * (i + 0.5), 519 + d * 18.6, d)
        # Urdu instructions
        right = 843
        self.urdu(None, right, 418, 9, 250, True, text=U["hidayat"])
        y = 440
        for k in ("i1", "i2", "i3", "i4", "i5"):
            h = self.urdu(k, right - 12 / S * 0.9, y, 7.4, 158)
            c.setFillColor(black); c.circle(self.X(right) - 3, self.Y(y) - 5.5, 1.6, stroke=0, fill=1)
            y += h / S + 3
        h = self.urdu("note", right, y + 2, 8, 80, True); y += h / S + 4
        h = self.urdu("n1", right - 12 / S * 0.9, y, 7.4, 158)
        c.circle(self.X(right) - 3, self.Y(y) - 5.5, 1.6, stroke=0, fill=1)
        # left column
        for (a1, b1) in ((480, 518), (518, 620), (620, 700), (700, 780), (780, 858), (858, 943), (943, 988), (988, 1058)):
            self.rect(130, a1, 242, b1, 1.0, m)
        self.txt(186, 506, "Date", "Helvetica", 12, black, "c"); self.txt(186, 971, "Subject", "Helvetica", 12, black, "c")
        for lab, yy, ch in (("Matric", 647, "M"), ("Inter", 680, "I"), ("Part 1", 732, "1"), ("Part 2", 764, "2"),
                            ("Annual", 809, "A"), ("Supply", 841, "S"), ("Morning", 887, "M"), ("Evening", 920, "E")):
            self.txt(142, yy, lab, "Helvetica", 10)
            c.setStrokeColor(m); c.setLineWidth(0.8); c.circle(self.X(222), self.Y(yy - 4), 7.5 * S, stroke=1, fill=0)
            self.txt(222, yy - 1.5, ch, "Helvetica-Bold", 6, black, "c")
        # instructions box
        self.rect(347, 730, 822, 1168, 1.0, m)
        self.txt(584, 756, "INSTRUCTIONS", "Helvetica-Bold", 14, black, "c")
        items = ["Use BLUE/BLACK ball pen or marker ONLY.", "Fill/Shade the circle completely."]
        yy = 778
        for t in items:
            c.setFillColor(black); c.circle(self.X(366), self.Y(yy - 3.5), 1.8, stroke=0, fill=1); self.txt(380, yy, t, "Helvetica", 8.3); yy += 22
        c.circle(self.X(366), self.Y(yy - 3.5), 1.8, stroke=0, fill=1)
        self.txt(380, yy, "EXAMPLE  (I) CORRECT", "Helvetica", 8.3)
        self.txt(550, yy, "(II) INCORRECT", "Helvetica", 8.3); self.txt(675, yy, "(III) INCORRECT", "Helvetica", 8.3)
        c.setStrokeColor(black); c.setLineWidth(0.8)
        for cx, kind in ((538, "full"), (658, "x"), (790, "half")):
            r = 7 * S; X0, Y0 = self.X(cx), self.Y(yy - 3.5)
            if kind == "full": c.circle(X0, Y0, r, stroke=1, fill=1)
            else:
                c.circle(X0, Y0, r, stroke=1, fill=0)
                if kind == "x": c.line(X0 - r * .7, Y0 - r * .7, X0 + r * .7, Y0 + r * .7); c.line(X0 - r * .7, Y0 + r * .7, X0 + r * .7, Y0 - r * .7)
                else:
                    p = c.beginPath(); p.moveTo(X0, Y0 + r); p.arcTo(X0 - r, Y0 - r, X0 + r, Y0 + r, 90, 180); p.close(); c.setFillColor(black); c.drawPath(p, stroke=0, fill=1)
        yy += 22
        for ls in (["Folding, Stapling, Cutting and putting unnecessary signs and", "identification on the sheet is strictly NOT allowed."],
                   ["Please write the Roll No. Paper Code in the space allocated above", "the circles and carefully fill/shade the circles."]):
            c.circle(self.X(366), self.Y(yy - 3.5), 1.8, stroke=0, fill=1)
            for j, t in enumerate(ls): self.txt(380, yy + j * 12.5, t, "Helvetica", 8.3)
            yy += 34
        self.txt(362, yy - 2, "DISCLAIMER: IN CASE OF INCOMPLETE/CANCELLATION/MULTIPLE", "Helvetica-Bold", 7.6)
        self.txt(362, yy + 11, "FILLING OF CIRCLES, THE ANSWER SHALL BE DECLARED AS WRONG.", "Helvetica-Bold", 7.6)
        for ya, yb, lab in ((946, 1000, "Name:"), (1000, 1054, "Father's Name:"), (1054, 1111, "Roll Number (in words):"), (1111, 1168, "Signature of Candidate:")):
            self.rect(347, ya, 822, yb, 1.0, m); self.txt(362, ya + 18, lab, "Helvetica", 8.2)
        self.rect(402, 1168, 765, 1212, 1.0, m); self.txt(407, 1185, "Signature of Deputy Superintendent:", "Helvetica", 8.2)

    def p_blank(self):
        c = self.c
        c.saveState(); c.setFillColor(Color(.92, .92, .92)); c.translate(self.X(470), self.Y(650)); c.rotate(54.5)
        size = 520 / pdfmetrics.stringWidth("NOT FOR USE", "Helvetica-Bold", 1)
        c.setFont("Helvetica-Bold", size); c.drawCentredString(0, -size * 0.35, "NOT FOR USE"); c.restoreState()

    def writing_block(self, label_px_y, label, sub=None, first_line_y=None, n=10, step=46.7):
        c = self.c; m = self.main; x0, x1 = 95, 860
        lab_end = 105 + pdfmetrics.stringWidth(label, "Helvetica-Bold", 10) / S
        self.txt(105, label_px_y, label, "Helvetica-Bold", 10, black)
        if sub:
            self.txt(lab_end + 4, label_px_y, sub, "Helvetica", 7.5, black); lab_end += 4 + pdfmetrics.stringWidth(sub, "Helvetica", 7.5) / S
        yy = first_line_y
        self.line(lab_end + 10, yy, x1, yy, 0.9, m)
        for i in range(1, n):
            self.line(x0, yy + i * step, x1, yy + i * step, 0.9, m)

    def p_short(self, parts):
        self.txt(475, 183, "(Section I) - Short Questions", "Helvetica-Bold", 8.4, self.main, "c") if parts[0] == (2, "i") else None
        for (q, r), ly, fy in zip(parts, (243, 770), (246, 775)):
            self.writing_block(ly, "Q. No. %d (%s)" % (q, r), None, fy, 10, 46.7)

    def p_long(self, qp):
        q, p = qp
        if (q, p) == (5, 1):
            self.txt(475, 183, "(Section II) - Long Questions", "Helvetica-Bold", 8.4, self.main, "c")
        self.writing_block(243, "Q. No. %d" % q, "Page %d of 3" % p, 246, 21, 46.9)

    def p_rough(self):
        m = self.main
        self.line(95, 242, 112, 242, 1.0, m); self.line(205, 242, 860, 242, 1.0, m)
        self.line(95, 242, 95, 1185, 1.0, m); self.line(860, 242, 860, 1185, 1.0, m); self.line(95, 1185, 860, 1185, 1.0, m)
        self.txt(120, 247, "Rough Work", "Helvetica-Bold", 10.5, black)

    def p_mcq(self):
        c, m, a = self.c, self.main, self.acc
        self.dx = 0   # coordinates below were measured on the even-page frame
        self.txt(86, 185, "MCQs RESPONSE PART", "Helvetica-Bold", 11.5, black)
        self.txt(337, 183, "(TO BE FILLED BY THE STUDENT)", "Helvetica", 5.2, black)
        self.urdu(None, 648, 168, 8, 150, True, text=U["student"])
        for cx0, start in ((127, 1), (355, 13)):
            self.rect(cx0, 202, cx0 + 78, 228, 0.8, m, m)
            for i, ch in enumerate("ABCD"):
                self.txt(cx0 + 10 + i * 18, 221, ch, "Helvetica-Bold", 8, white, "c")
            self.rect(cx0, 228, cx0 + 78, 592, 0.9, m)
            for i in range(12):
                yy = 245 + i * 30
                self.txt(cx0 - 17, yy + 3, "%d." % (start + i), "Helvetica-Bold", 7, black, "r")
                for j, ch in enumerate("ABCD"):
                    self.bubble(cx0 + 10 + j * 18, yy, ch, 6.8)
        # paper code
        self.rect(568, 205, 648, 224, 0.9, m); self.txt(608, 219, "Paper Code", "Helvetica", 8.2, black, "c")
        self.rect(568, 224, 648, 440, 0.9, m)
        for i in range(4):
            self.rect(568 + 20 * i, 224, 588 + 20 * i, 250, 0.8, m)
            for d in range(10): self.bubble(578 + 20 * i, 262 + d * 18.7, d, 6.8)
        self.urdu(None, 648, 452, 6, 95, True, text=U["note"])
        self.urdu(None, 646, 470, 6, 100, False, text=U["mcqnote"])
        code = initials(self.name)
        sz = min(26, 60 / pdfmetrics.stringWidth(code, "Helvetica-Bold", 1))
        self.txt(713, 234, code, "Helvetica-Bold", sz, self.acc)
        self.txt(100, 631, "Marks Obtained in MCQs", "Helvetica-Bold", 7.4, black); self.line(252, 631, 330, 631, 0.8)
        self.txt(340, 631, "(To be filled by the examiner only)", "Helvetica", 7.4, black)
        self.urdu(None, 648, 614, 7, 120, True, text=U["examiner"])
        self.line(75, 640, 675, 640, 0.9, m)
        self.txt(86, 676, "AWARD SHEET", "Helvetica-Bold", 12.5, black); self.txt(235, 674, "(FOR OFFICIAL USE IN MARKING CENTRE)", "Helvetica", 5.2, black)
        self.urdu(None, 600, 655, 7, 140, True, text=U["official"])
        heads = ["MCQs"] + ["Q %d" % i for i in range(2, 11)]
        for i, hd in enumerate(heads):
            x0 = 84 + i * 51.5; x1 = x0 + 46
            self.rect(x0, 681, x1, 702, 0.8, m); self.txt((x0 + x1) / 2, 696, hd, "Helvetica", 7.6, black, "c")
            self.rect(x0, 702, x1, 719, 0.8, m); self.txt((x0 + x1) / 2, 714, "Marks", "Helvetica", 6.6, black, "c")
            self.rect(x0, 719, x1, 744, 0.8, m); self.line((x0 + x1) / 2, 719, (x0 + x1) / 2, 744, 0.8, m)
            self.rect(x0, 744, x1, 935, 0.8, m)
            for col in range(2):
                for d in range(10): self.bubble(x0 + 11.5 + col * 23, 757 + d * 18.9, d, 6.4)
        self.rect(602, 681, 664, 702, 0.8, m); self.txt(633, 697, "Total", "Helvetica", 8.2, black, "c")
        self.rect(602, 702, 664, 719, 0.8, m); self.txt(633, 715, "Marks", "Helvetica", 8.2, black, "c")
        self.rect(602, 719, 664, 744, 0.8, m); self.rect(602, 744, 664, 935, 0.8, m)
        for col in range(3):
            if col: self.line(602 + col * 20.7, 719, 602 + col * 20.7, 744, 0.8, m)
            for d in range(10): self.bubble(612 + col * 20.7, 757 + d * 18.9, d, 6.4)
        # sub-examiner code
        self.rect(545, 949, 664, 1205, 0.9, m); self.rect(545, 949, 664, 985, 0.9, m)
        self.txt(604, 966, "Sub-Examiner", "Helvetica", 9, black, "c"); self.txt(604, 979, "Code", "Helvetica", 9, black, "c")
        for i in range(6):
            self.rect(545 + i * 19.8, 985, 545 + (i + 1) * 19.8, 1010, 0.8, m)
            for d in range(10): self.bubble(555 + i * 19.8, 1027 + d * 17.0, d, 6.4)
        self.rect(137, 1007, 490, 1080, 1.0, m)
        self.txt(147, 1027, "It is certified that the result on this form matches", "Helvetica", 7.4)
        self.txt(147, 1040, "with marks given on the corresponding answer sheet.", "Helvetica", 7.4)
        self.txt(147, 1066, "Sub-Examiner Signature", "Helvetica", 7.4); self.line(255, 1068, 483, 1068, 0.8)
        self.txt(82, 1198, "DISCLAIMER: INSTITUTE SHALL NOT BE RESPONSIBLE", "Helvetica", 7.2)
        self.txt(82, 1211, "IF THE MENTIONED INSTRUCTIONS ARE NOT FOLLOWED.", "Helvetica", 7.2)

    def build(self):
        for n, (kind, arg) in enumerate(PAGE_MAP, 1):
            self.dx = EVEN_SHIFT if n % 2 == 0 else 0
            self.furniture(n)
            if kind in ("short", "long", "rough"):
                self.urdu_header()
            if kind == "title": self.p_title()
            elif kind == "blank": self.p_blank()
            elif kind == "short": self.p_short(arg)
            elif kind == "long": self.p_long(arg)
            elif kind == "rough": self.p_rough()
            else: self.p_mcq()
            self.c.showPage()
        self.c.save()
        return self.buf.getvalue()


def build_pdf(name, address="", phones=(), logo_png=None, theme="navy"):
    return Sheet(name, address, list(phones), logo_png, theme).build()
