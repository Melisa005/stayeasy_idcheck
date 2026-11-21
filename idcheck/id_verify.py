# app/id_verify.py  -- ID checker (prototype). Runs inside the Backend FastAPI app.
import json, logging, os, re, shutil, time
from datetime import date
import cv2
import numpy as np
import pytesseract
from dateutil import parser as dparser
from pytesseract import Output
from rapidfuzz import fuzz

log = logging.getLogger("id_verify")

WIN_TESSERACT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"    # default Windows install path
if not shutil.which("tesseract") and os.path.exists(WIN_TESSERACT):
    pytesseract.pytesseract.tesseract_cmd = WIN_TESSERACT

# ---- thresholds: tune on your own test photos (Session 3) ----
BLUR_LIMIT = 100.0       # Laplacian variance at 800 px width; lower = blurrier
MIN_OCR_CONF = 55        # mean OCR word confidence (0-100)
MIN_WORDS = 8            # fewer words than this = unreadable
MAX_SIDE = 1200          # shrink big phone photos so OCR stays fast

VERIFIED_MESSAGE = "Your ID is verified. You are all set for a quick arrival."   # confirm with PM
# problem -> (result, failure_reason code from the Data Science spec, message for the guest)
PROBLEMS = {
    "unsupported": ("Rejected", "unsupported_document",
                    "We don't accept this ID type, please use NIN, Driver's License or Passport"),
    "blurry": ("Needs review", "blurry_image",
               "Your photo is blurry, please retake in good light"),
    "cut_off": ("Needs review", "blurry_image",                 # shares the code: retake the photo
                "Your ID is cut off, please show the full ID"),
    "expired": ("Rejected", "expired_id",
                "Your ID has expired, please use another valid ID"),
    "name_unclear": ("Needs review", "name_mismatch",           # message: confirm with PM
                     "We could not clearly match the name on your ID to your booking, "
                     "please retake the photo or use another ID"),
    "name_mismatch": ("Rejected", "name_mismatch",              # message: confirm with PM
                      "The name on your ID does not match the name on your booking, "
                      "please use an ID in the guest's name"),
}
NAME_OK, NAME_REVIEW = 85, 60      # name score: 85+ verified, 60 to 84 needs review, below 60 rejected

ALIASES = {"NIN": "NIN", "NIN_SLIP": "NIN",
           "DRIVERS_LICENSE": "DRIVERS_LICENSE", "DRIVERS_LICENCE": "DRIVERS_LICENSE",
           "PASSPORT": "PASSPORT", "INTERNATIONAL_PASSPORT": "PASSPORT"}
# what each ID must show to count as complete (NIN slips have no expiry date)
NEEDS_EXPIRY = {"NIN": False, "DRIVERS_LICENSE": True, "PASSPORT": True}
# "Is there a number-shaped value next to the label?" OCR often garbles a character or adds a
# space, so we only count digits. We do NOT check that the number is real.
NUMBER_LABEL = {"NIN": r"\bNIN\s*[:\-]?",
                "DRIVERS_LICENSE": r"LICEN[SC]E\s*(?:NO|NUMBER)\s*[:\-]?",
                "PASSPORT": r"PASSPORT\s*(?:NO|NUMBER)\s*[:\-]?"}
MIN_DIGITS = {"NIN": 8, "DRIVERS_LICENSE": 6, "PASSPORT": 7}

def has_number(kind, text):
    m = re.search(NUMBER_LABEL[kind], text)
    if m:
        chunk = re.split(r"EXPIR|DATE|SURNAME|NAME", text[m.end():m.end() + 24])[0]
        if sum(c.isdigit() for c in chunk) >= MIN_DIGITS[kind]:
            return True
    return kind == "NIN" and bool(re.search(r"\b\d{11}\b", text))

def normalise_type(id_type):
    key = re.sub(r"[^A-Z]+", "_", str(id_type).upper().replace("'", "")).strip("_")
    return ALIASES.get(key)

def finish(problem, id_type, t0):
    result, reason, message = PROBLEMS[problem] if problem else ("Verified", None, VERIFIED_MESSAGE)
    ms = int((time.perf_counter() - t0) * 1000)
    # Cybersecurity: log ONLY these four things. Never names, ID numbers, dates or photos.
    log.info(json.dumps({"processing_time_ms": ms, "result": result,
                         "id_type": id_type, "failure_reason": reason}))
    return {"result": result, "failure_reason": reason,
            "message": message, "processing_time_ms": ms}

def decode(image_bytes):
    img = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    if img is not None and max(img.shape[:2]) > MAX_SIDE:
        s = MAX_SIDE / max(img.shape[:2])
        img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    return img

def blur_score(gray):
    h, w = gray.shape
    small = cv2.resize(gray, (800, max(1, int(800 * h / w))))
    return cv2.Laplacian(small, cv2.CV_64F).var()

def is_cut_off(gray):
    """True if the card outline touches the edge of the photo."""
    h, w = gray.shape
    small = cv2.GaussianBlur(cv2.resize(gray, (400, max(1, int(400 * h / w)))), (5, 5), 0)
    _, th = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)   # bright card
    cnts, _ = cv2.findContours(th, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return False
    x, y, bw, bh = cv2.boundingRect(max(cnts, key=cv2.contourArea))
    H, W = small.shape
    return x <= 3 or y <= 3 or x + bw >= W - 3 or y + bh >= H - 3

def read_text(gray, psm=6):
    g = cv2.resize(gray, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
    g = cv2.medianBlur (g, 3)
    _, th = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    d = pytesseract.image_to_data(th, config=f"--oem 3 --psm {psm}", output_type=Output.DICT)
    words = [(t, float(c)) for t, c in zip(d["text"], d["conf"]) if t.strip() and float(c) >= 0]
    text = " ".join(t for t, _ in words)
    conf = sum(c for _, c in words) / len(words) if words else 0
    return text.upper(), conf, len(words)

NAME_LABELS = ("SURNAME", "FIRST NAME", "MIDDLE NAME", "OTHER NAMES", "OTHER NAME",
               "GIVEN NAMES", "GIVEN NAME", "FULL NAME", "NAME")
OTHER_LABELS = ("DATE OF BIRTH", "DOB", "SEX", "GENDER", "NATIONALITY", "NIN", "LICENCE NO",
                "LICENSE NO", "LICENCE NUMBER", "LICENSE NUMBER", "PASSPORT NO",
                "PASSPORT NUMBER", "DATE OF EXPIRY", "EXPIRY DATE", "EXPIRES", "DATE OF ISSUE",
                "ISSUE DATE", "ADDRESS")
LABEL_RE = re.compile(r"\b(" + "|".join(sorted(NAME_LABELS + OTHER_LABELS, key=len,
                                               reverse=True)) + r")\b\s*[:\-]?")

def extract_name(text):
    """Everything printed after SURNAME / FIRST NAME / GIVEN NAMES / NAME labels."""
    marks = list(LABEL_RE.finditer(text))
    parts = []
    for i, m in enumerate(marks):
        if m.group(1) in NAME_LABELS:
            end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
            parts.append(" ".join(text[m.end():end].split()[:4]))
    return " ".join(parts)

def tokens(name):
    return [t for t in re.sub(r"[^a-z ]", " ", name.lower()).split() if len(t) > 1]

def name_score(id_name, guest_name):
    """0-100: how well EVERY word of the booking name is found on the ID (typos tolerated).
    Extra words on the ID, such as a middle name, are fine. A wrong first name scores low."""
    on_id, booked = tokens(id_name), tokens(guest_name)
    if not on_id or not booked:
        return 0
    return min(max(fuzz.ratio(b, t) for t in on_id) for b in booked)

DATE_FORMS = (r"\d{4}-\d{2}-\d{2}"                    # 2029-05-14
              r"|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}"      # 14/05/2029
              r"|\d{1,2}\s+[A-Z]{3,9}\s+\d{4}")           # 14 MAY 2029

def find_expiry(text):
    m = re.search(r"EXP\w*[.:\-]?\s*(?:DATE\s*)?[.:\-]?\s*(" + DATE_FORMS + ")", text)
    if not m:
        return None
    raw = m.group(1)
    try:
        iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", raw)
        if iso:
            return date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        return dparser.parse(raw, dayfirst=True).date()
    except (ValueError, OverflowError):
        return None

def verify_id_image(image_bytes, id_type, guest_name):
    t0 = time.perf_counter()
    kind = normalise_type(id_type)
    if kind is None:
        return finish("unsupported", str(id_type)[:30], t0)
    img = decode(image_bytes)
    if img is None or min(img.shape[:2]) < 200:
        return finish("blurry", kind, t0)                           # unreadable file
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if blur_score(gray) < BLUR_LIMIT:
        return finish("blurry", kind, t0)
    if is_cut_off(gray):
        return finish("cut_off", kind, t0)
    for psm in (6, 4):                                  # second try with another reading mode
        text, conf, n_words = read_text(gray, psm)
        if conf < MIN_OCR_CONF or n_words < MIN_WORDS:
            continue
        expiry, id_name = find_expiry(text), extract_name(text)
        if (has_number(kind, text) and tokens(id_name)
                and (expiry or not NEEDS_EXPIRY[kind])):
            break                                       # found everything we need
    else:
        # no attempt gave a complete read: unreadable text, or a field is missing
        return finish("blurry" if (conf < MIN_OCR_CONF or n_words < MIN_WORDS) else "cut_off",
                      kind, t0)
    if expiry and expiry <= date.today():
        return finish("expired", kind, t0)
    score = name_score(id_name, guest_name)                         # name stays in memory only
    if score < NAME_REVIEW:
        return finish("name_mismatch", kind, t0)
    if score < NAME_OK:
        return finish("name_unclear", kind, t0)
    return finish(None, kind, t0)
