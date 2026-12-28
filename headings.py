"""Match a question to a page by what the page's heading says: which statement, standalone or consolidated, which date, which period.
Accounts of several years look almost the same, and a scan often has only its heading in readable type."""
import re

KINDS = [("cash flow", r"cash ?flows?\b"), ("equity", r"changes in (?:shareholders.? )?equity"),
         ("balance sheet", r"balance ?sheet|statements? of (?:assets (?:and|&) liabilities|financial position)"),
         ("profit and loss", r"statements? of (?:audited |unaudited )?profit (?:and|&) loss|profit (?:and|&) loss (?:account|statement)|income statement|statements? of (?:operations|income|earnings)\b")]
ASKED = KINDS + [("cash flow", r"(?:operating|investing|financing) activities"),
                 ("balance sheet", r"\b(?:total (?:assets|liabilities|equity)|(?:trade|other) (?:payables|receivables)|borrowings|cash and cash equivalents|share capital)\b"),
                 ("profit and loss", r"\b(?:profit|loss|finance costs?|total (?:income|revenue|expenses)|revenue from operations|interest income|tax expenses?|employee benefits?|earnings per share|impairment)\b")]
MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
NUM = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
SPANS = [(3, r"three[\s-]+months?|3[\s-]+months?|quarter(?:ly)?"), (6, r"six[\s-]+months?|6[\s-]+months?|half[\s-]*year(?:ly)?"),
         (9, r"nine[\s-]+months?|9[\s-]+months?"), (12, r"(?:financial |fiscal |full )?years?|twelve[\s-]+months?|12[\s-]+months?")]

def dates(s):
    """(year, month) of each date, in the order printed. FY2023, FY23 and FY 2022-23 give 2023 with no month."""
    s, out = s.lower(), []
    for m in re.finditer(MONTH + r"[\s.,'-]*(?:\d{1,2}(?:st|nd|rd|th)?\b[\s.,'-]*)?(20\d\d)", s): out.append((m.start(), (int(m[2]), NUM[m[1]])))
    for m in re.finditer(r"\b\d{1,2}[./-](\d{1,2})[./-](20\d\d)\b", s):
        if 1 <= int(m[1]) <= 12: out.append((m.start(), (int(m[2]), int(m[1]))))
    for m in re.finditer(r"\b(?:fy|fiscal|financial year)\s*'?(20)?(\d\d)(?:\s*[-–/]\s*(?:20)?(\d\d))?\b", s): out.append((m.start(), (2000 + int(m[3] or m[2]), None)))
    return [d for _, d in sorted(out)]

def same(a, b): return a[0] == b[0] and (None in (a[1], b[1]) or a[1] == b[1])

def spans(s):
    """Lengths, in months, of the periods named as 'three months ended', 'year ended' and so on."""
    return {n for n, p in SPANS if re.search(r"\b(?:%s)[\s-]+(?:period[\s-]+)?end(?:ed|ing)\b" % p, s.lower())}

def asked_span(q):
    s = spans(q)
    if s: return s
    low = q.lower()
    if re.search(r"\bq[1-4]\b|quarter", low): return {3}
    if re.search(r"half[\s-]*year|\bh[12]\b", low): return {6}
    if re.search(r"nine[\s-]*month|\b9m\b", low): return {9}
    if re.search(r"\bfy\s*'?\d{2}|\b(?:full|financial|fiscal) year|annual (?:profit|revenue|income)", low): return {12}
    return set()

def scope(s):
    s = s.lower()
    return "consolidated" if "consolidated" in s else "standalone" if re.search(r"stand[\s-]*alone|unconsolidated", s) else None

def title(text):
    """The statement a page starts with, or None. Notes, reports and indexes that only mention a statement do not count."""
    head = re.sub(r"\s+", " ", text.strip()[:420])
    if re.search(r"\bcontents\b|\bindex\b", head, re.I) or sum(bool(re.search(p, text[:2500], re.I)) for _, p in KINDS) > 2: return None      # a list of statements
    for kind, p in KINDS:
        m = re.search(p, head, re.I)
        if m and not re.search(r"\bnotes?\s?(?:to|on|forming)|\b(?:schedules?|annexures?|extracts?|policies) (?:to|on|of|forming)\b|auditor|accountants|board of directors|to the members", head[:m.start()], re.I):
            return {"kind": kind, "scope": scope(head[:m.end() + 60]), "dates": dates(head[m.start():])}

def statement_score(q, text):
    """How well a page's heading fits a question about a financial statement. 0 when either is something else."""
    kinds = [k for k, p in ASKED if re.search(p, q, re.I)]
    when, want = dates(q), scope(q)
    if not kinds or not (when or want): return 0
    t = title(text)
    if not t or t["kind"] != kinds[0]: return 0
    s = 1.0
    if want: s += 1 if t["scope"] == want else .5 if t["scope"] is None else -3
    if when:
        y = when[0]
        if not t["dates"]: s += .5 if any(same(y, d) for d in dates(text)) else 0
        elif same(t["dates"][0], y): s += 3
        elif any(same(y, d) for d in t["dates"]): s += 2
        elif same((t["dates"][0][0] - 1, t["dates"][0][1]), y): s += 1.5      # last year's figure, printed beside this year's
        else: s -= 3
    return max(s, 0)

def wrong_period(q, text):
    """True when the question names a period (say, a year) and the page only has figures for other periods (say, quarters)."""
    want, here = asked_span(q), spans(text)
    return bool(want and here and not want & here)
