"""Pick a cell from the coupon tables Patram has read. Patram reads the table; this code only matches the row and column."""
import re

MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
ROMAN = r"[IVX]{1,5}"

def question(q):
    """(field, series, months, frequency) if the question asks for one cell of a coupon table, else None."""
    low = q.lower()
    if re.search(r"categor|isin|issue price|zero.coupon|days? count|average|difference", low): return None
    field = ("yield" if "yield" in low else "amount" if re.search(r"(maturity|redemption) amount", low) else "coupon" if "coupon" in low else None)
    s = re.search(r"\b(?:series|option)\s+(%s)\b" % ROMAN, q, re.I)
    t = tenor(low)
    if not field or bool(s) == bool(t): return None
    return field, s[1].upper() if s else None, t, frequency(low)

def tenor(s):
    """A length in months, or ('days', n)."""
    m = re.search(r"\b(\d+)[\s-]*(day|month|year)", s.lower())
    if not m: return None
    n = int(m[1])
    return ("days", n) if m[2] == "day" else n * 12 if m[2] == "year" else n

def frequency(s):
    s = s.lower()
    for name, p in (("cumulative", r"cumulative|zero"), ("monthly", r"monthly|(every|each) month"), ("quarterly", r"quarter"),
                    ("half-yearly", r"half|semi"), ("annual", r"annual|yearly|(every|each) year|anniversary")):
        if re.search(p, s): return name

def number(s):
    m = re.search(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d)", "", s))
    return float(m[0]) if m else None

def from_yield(coupon, yld):
    """Interest paid n times a year at rate c has effective yield (1 + c/n)^n - 1. Use that when the table does not print the frequency."""
    c, y = number(coupon or ""), number(yld or "")
    if not c or not y: return None
    gap, name = min((abs(((1 + c / 100 / n) ** n - 1) * 100 - y), name) for name, n in (("annual", 1), ("half-yearly", 2), ("quarterly", 4), ("monthly", 12)))
    return name if gap <= .03 else None

def date(s):
    m = re.search(r"([a-z]{3})[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})", s.lower()) or None
    if m and m[1] in MONTHS: return int(m[3]) * 12 + MONTHS.index(m[1])
    m = re.search(r"(\d{1,2})\s+([a-z]{3})[a-z]*\.?,?\s+(\d{4})", s.lower())
    if m and m[2] in MONTHS: return int(m[3]) * 12 + MONTHS.index(m[2])

def columns(page):
    """Every NCD series described in a page's Markdown, as dicts with series, tenor, frequency, coupon, yield and amount."""
    out, block, heading = [], [], ""
    for line in page.splitlines() + [""]:
        if line.strip().startswith("|"):
            cells = [re.sub(r"\*+|<br>|#", " ", c).strip() for c in line.strip().strip("|").split("|")]
            if not all(re.fullmatch(r":?-*:?", c) for c in cells): block.append(cells)
            continue
        if block:
            out += _wide(block) or _tall(block, heading)
            block, heading = [], ""
        if line.strip(): heading = (heading + " " + line.strip())[-160:]
    return out

def _kind(label):
    low = label.lower()
    if len(low) > 130: return None
    for k, p in (("frequency", r"^frequency"), ("tenor", r"^ten(or|ure)"), ("yield", r"^effective yield"), ("coupon", r"^coupon( rate)?\b(?! ?\d| for all cat)|^coupon rate"),
                 ("amount", r"^(amount|redemption amount|maturity amount).*(matur|ncd)|^amount"), ("series", r"^(series|options?)$"),
                 ("redeem", r"^redemption date|^maturity date"), ("allot", r"date of allotment")):
        if re.search(p, low): return k

def _wide(block):
    width = max(map(len, block))
    rows, series = {}, None
    for cells in block:
        k = _kind(cells[0])
        if len([c for c in cells[1:] if re.fullmatch(ROMAN, c)]) >= 2: k = "series"
        if k and len(cells) == width and k not in rows:
            unit = re.search(r"\b(month|year|day)s?\b", cells[0].lower())          # "Tenor (in months) | 15 | 24"
            rows[k] = [c + " " + unit[1] if k == "tenor" and unit and c.isdigit() else c for c in cells[1:]]
    if width < 4 or "tenor" not in rows or not ("coupon" in rows or "yield" in rows): return []
    get = lambda k, i: rows[k][i] if k in rows else ""
    return [dict(series=(get("series", i) or "").upper(), tenor=tenor(get("tenor", i)), frequency=frequency(get("frequency", i)) or from_yield(get("coupon", i), get("yield", i)),
                 **{"yield": get("yield", i), "coupon": get("coupon", i), "amount": get("amount", i)}) for i in range(width - 1)]

def _tall(block, heading):
    """A two-column cash-flow table. One Markdown table can hold several of these, one after another."""
    out, cur, title = [], {}, heading
    def close():
        if cur.get("tenor") and "coupon" in cur:
            t = tenor(cur["tenor"]) or (int(cur["tenor"]) if cur["tenor"].isdigit() else None)
            a, r = date(cur.get("allot", "")), date(cur.get("redeem", ""))
            if a and r and isinstance(t, int) and abs(r - a - t) > 1: t = r - a          # the printed length contradicts the printed dates
            f = frequency(cur.get("frequency", "")) or frequency(title)
            s = re.findall(r"\b(?:series|option)\s+(%s)\b" % ROMAN, title, re.I)
            out.append(dict(series=s[-1].upper() if s else "", tenor=t, frequency=f, **{"yield": cur.get("yield", ""), "coupon": cur["coupon"], "amount": ""}))
    for cells in block:
        k = _kind(cells[0]) if len(cells) == 2 else None
        if not k or k == "series":
            if len(cells) == 2 and re.search(r"series|option|months?|years?", " ".join(cells), re.I) and len(" ".join(cells)) < 90: close(); cur, title = {}, " ".join(cells)
            continue
        if k == "tenor" and "tenor" in cur: close(); cur = {}
        cur.setdefault(k, cells[1])
    close()
    return out

def is_summary(text):
    """Does this page's own text look like the table that lists every series side by side?"""
    low = re.sub(r"\s+", " ", text.lower())
    return bool(re.search(r"\bten(or|ure)\b", low) and re.search(r"\b(series|options?)\b", low) and "coupon (" in low and "effective yield (" in low
                and len(re.findall(r"\d\.\d\d ?%", low)) >= 4)

def lookup(q, page):
    """The one value in this page's tables that fits the question, or None if none or several do."""
    want = question(q)
    if not want: return None
    field, series, months, freq = want
    fits = [c for c in columns(page) if (c["series"] == series if series else c["tenor"] == months and (not freq or c["frequency"] == freq))]
    values = {number(c[field]): c[field] for c in fits if number(c[field]) is not None}
    return next(iter(values.values())) if len(values) == 1 else None
