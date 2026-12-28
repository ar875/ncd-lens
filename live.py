"""NCD-Lens on whole PDFs: rank every page, then let Patram read only the pages that are needed."""
import ast, hashlib, json, operator, os, re, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pymupdf
from PIL import Image
import headings, hindi, tables
from collections import Counter
from finder import INDIC, Pages, indic, terms
from ncdlens import NCDLens, P_PAGE, STRIPS, NF, is_nf, norm

P_COVER = ('This is the cover page of a debenture prospectus. Return only one JSON object with the keys '
           '"issuer", "document_date", "issue_size", "face_value", "credit_ratings", "debenture_trustee", '
           '"registrar", "lead_managers", "issue_opens", "issue_closes", "stock_exchange". '
           'Copy each value exactly as printed. Write "NOT FOUND" for anything that is not on this page.')
CALC = re.compile(r"\b(growth|change in|year-over-year|average|cagr|ratio|margin|working capital|free cash flow|fcf|difference between|turnover|as a (%|percent))\b", re.I)
COVER_FACT = re.compile(r"trustee|registrar|lead manager|issue (open|close)|size of the", re.I)
P_ENGLISH = "Translate this question into English. Reply with the English question only.\n\n{q}"
SHORT = "Reply with the shortest exact answer, copied as printed, and nothing else."
EXPR = ("The answer needs a calculation. Reply with one arithmetic expression only, using numbers printed there and + - * / ** ( ). "
        "For a percentage, multiply by 100. Example: (120 - 100) / 100 * 100. No words and no units.")
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}

def calculate(s):
    """Evaluate plain arithmetic safely. Returns text, or NOT FOUND if it is not a real calculation."""
    s = s.strip().strip("`$").split("\n")[0].split("=")[0]
    s = re.sub(r"(?<=\d),(?=\d{3})", "", s).replace("$", "").replace("×", "*").replace("÷", "/").replace("−", "-").replace("%", "")
    def run(n):
        if isinstance(n, ast.Expression): return run(n.body)
        if isinstance(n, ast.Constant) and type(n.value) in (int, float): return n.value
        if isinstance(n, ast.UnaryOp) and type(n.op) in OPS: return OPS[type(n.op)](run(n.operand))
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            a, b = run(n.left), run(n.right)
            if isinstance(n.op, ast.Pow) and abs(b) > 5: raise ValueError
            return OPS[type(n.op)](a, b)
        raise ValueError
    try:
        tree = ast.parse(s.strip(), mode="eval")
        if not any(isinstance(n, ast.BinOp) for n in ast.walk(tree)): return NF
        return f"{float(run(tree)):.2f}"
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, TypeError, RecursionError):
        return NF

class Calculator:
    """Wraps Patram. For calculation questions it asks for an expression, and code works out the result."""
    def __init__(self, patram): self.patram, self.log = patram, []
    def ask(self, prompt, image=None, max_new_tokens=120):
        if SHORT in prompt and CALC.search(prompt.split("Question:")[-1]):
            raw = self.patram.ask(prompt.replace(SHORT, EXPR, 1), image, max_new_tokens)
            out = calculate(raw); self.log.append((raw, out))
            if out != NF: return out
            printed = self.patram.ask(prompt, image, max_new_tokens)      # the figure may simply be printed on the page
            if image is None and norm(printed) not in norm(prompt.split("Question:")[0]): return NF
            return printed
        return self.patram.ask(prompt, image, max_new_tokens)

class Page(dict):
    """A page whose Patram reading and OCR are made the first time they are needed."""
    def __init__(self, lens, **k): super().__init__(**k); self.lens = lens
    def __missing__(self, key):
        lens, im = self.lens, None
        if key == "text":
            if self["kind"] == "cover":
                v = lens.reader.ask(P_COVER, lens.image(self), 700)
                v = "\n\n".join([v] + [lens.reader.ask(P_PAGE, lens.image(self, z), 2500) for z in STRIPS])
            else: v = lens.reader.ask(P_PAGE, lens.image(self), 4000)
            print(f"   Patram read {self['doc']} page {self['page']}", flush=True)
        elif key == "tess_text": v = ocr(lens.pdfs[self["doc"]], self["page"])
        elif key == "ocr_text": v = self["pdf_text"] if len(self["pdf_text"].strip()) >= 40 else self["tess_text"]
        else: raise KeyError(key)
        self[key] = v
        return v

def ocr(pdf, page, dpi=300):
    with tempfile.TemporaryDirectory() as d:
        pymupdf.open(pdf)[page - 1].get_pixmap(dpi=dpi).save(d + "/p.png")
        return subprocess.run(["tesseract", d + "/p.png", "-"], capture_output=True, text=True, check=True).stdout

def ocr_many(pdf, pages, dpi=120):
    """Quick Tesseract pass over many pages, several at a time. Used only to locate pages."""
    d = pymupdf.open(pdf)
    def one(png):
        return subprocess.run(["tesseract", "stdin", "stdout"], input=png, capture_output=True, check=True,
                              env={**os.environ, "OMP_THREAD_LIMIT": "1"}).stdout.decode("utf-8", "replace")
    with ThreadPoolExecutor(os.cpu_count() or 2) as pool:
        jobs = [pool.submit(one, d[p - 1].get_pixmap(dpi=dpi).tobytes("png")) for p in pages]
        return [j.result() for j in jobs]

class LiveLens(NCDLens):
    meaning = None                                     # the multilingual page ranker, shared
    def __init__(self, pdfs, patram, general=False, names=None):
        """pdfs: {name: path}. general=True: any kind of document, no cover handling, neutral prompts."""
        self.reader = patram
        self.pages, self.texts, self.finders, first = {}, {}, {}, []
        self.general = general
        for name, path in pdfs.items():
            rows = [Page(self, doc=name, page=i + 1, kind="cover" if i == 0 and not general and len(d) > 8 else "page", pdf_text=p.get_text())
                    for d in [pymupdf.open(path)] for i, p in enumerate(d)]
            scans = [r for r in rows if len(r["pdf_text"].strip()) < 40]
            if scans: print(f"{name}: {len(rows)} pages, {len(scans)} have no text (Tesseract is used to locate them)", flush=True)
            if scans:
                saved = Path(patram.cache) / f"ocr_{hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]}.json"
                if not saved.exists(): saved.write_text(json.dumps(ocr_many(path, [r["page"] for r in scans])))
                for r, text in zip(scans, json.loads(saved.read_text())): r["find"] = text
            self.pages[name] = rows
            self.texts[name] = [r.get("find", r["pdf_text"]) for r in rows]
            if rows[0]["kind"] == "cover":            # read the issuer's name first
                self.pdfs = pdfs
                first.append({"doc": name, "page": 1, "kind": "cover", "text": patram.ask(P_COVER, self.image(rows[0]), 700), "strips": [], "pdf_text": "", "tess_text": "", "ocr_text": ""})
            else: first.append({"doc": name, "page": 1, "kind": "page", "text": "", "pdf_text": "", "tess_text": "", "ocr_text": ""})
        self.calculator = Calculator(patram)
        super().__init__(first, pdfs, self.calculator, None, general)
        self.issuer.update(names or {})
        for d, rows in self.pages.items():
            for r in rows: r["issuer"] = self.issuer[d]
        self.index = {f: self for f in self.index}     # every system gets the same pages

    def scores(self, q, docs):
        """(score, document, page index) for every page. A question in an Indian language is searched in that script and in English."""
        def rank(kind, make, c):
            if not self.general or len(docs) == 1:
                out = []
                for d in docs:
                    if (kind, d) not in self.finders: self.finders[kind, d] = make(self.texts[d])
                    out += [(s, d, i) for i, s in enumerate(self.finders[kind, d].scores(c))]
                return out
            key = (kind, tuple(docs))                  # several documents of any kind: rank their pages together
            where = [(d, i) for d in docs for i in range(len(self.texts[d]))]
            if key not in self.finders: self.finders[key] = make([self.texts[d][i] for d, i in where])
            return [(s, d, i) for s, (d, i) in zip(self.finders[key].scores(c), where)]
        if not INDIC.search(q): return rank("latin", Pages, terms(q))
        a = rank("latin", Pages, terms(self.plain(q)))
        b = rank("indic", lambda t: Pages(t, tok=indic), Counter(indic(q)))
        c = self.by_meaning(q, a)
        order = Counter()                              # three rankings merged by position
        for r in (a, b, c):
            for pos, x in enumerate(sorted((x for x in r if x[0] > 0), key=lambda x: -x[0])[:200]): order[x[1:]] += 1 / (20 + pos)
        return [(order[x[1:]], x[1], x[2]) for x in a]

    def plain(self, q):
        """The question as the rule-based steps should see it: English words, whatever language it was asked in."""
        return hindi.english(q) if INDIC.search(q) else q

    def by_meaning(self, q, pages):
        try:
            if LiveLens.meaning is None: LiveLens.meaning = hindi.Meaning()
        except Exception as e:                         # no internet for the small model: fall back to Patram's translation
            print("multilingual model not loaded:", str(e)[:100], flush=True); LiveLens.meaning = False
        if LiveLens.meaning is False:
            c = terms(self.reader.ask(P_ENGLISH.format(q=q), None, 120))
            return [(x, d, i) for d in dict.fromkeys(p[1] for p in pages) for i, x in enumerate(Pages(self.texts[d]).scores(c))]
        return [(x + 1, d, i) for d in dict.fromkeys(p[1] for p in pages) for i, x in enumerate(LiveLens.meaning.scores(q, d, self.texts[d]))]

    def search(self, q, docs=None, k=4):
        docs = list(docs or self.pages)
        asked, q = q, self.plain(q)                    # rules read English, the ranking reads the question as asked
        text = lambda x: self.texts[x[1]][x[2]]
        ranked = sorted(self.scores(asked, docs), key=lambda x: -x[0])
        fits = sorted((x for x in ((headings.statement_score(q, text(y)), y) for y in ranked) if x[0] >= 2), key=lambda x: -x[0])[:3]
        first = [y for _, y in fits]                   # accounts: the statement whose heading names the right year comes first
        rest = [x for x in ranked if x not in first]
        ranked = first + [x for x in rest if not headings.wrong_period(q, text(x))] + [x for x in rest if headings.wrong_period(q, text(x))]
        if tables.question(q) and not getattr(self, "no_tables", False):   # coupon questions: the table of all series comes first
            summary = [x for x in ranked if tables.is_summary(self.pages[x[1]][x[2]].get("find", self.pages[x[1]][x[2]]["pdf_text"]))][:2]
            ranked = summary + [x for x in ranked if x not in summary]
        out = [self.pages[d][i] for _, d, i in ranked[:k]]
        for d in docs if len(docs) == 1 else []:       # an issue's key facts are on its cover
            cover = self.pages[d][0]
            if cover["kind"] != "cover": continue
            here = [r["page"] for r in out]
            if getattr(self, "splitting", False) and COVER_FACT.search(q):
                out = [cover] + [r for r in out if r["page"] != 1]      # comparing issuers: start from the cover
            elif 1 not in here: out.insert(2, cover)
        return out

    def answer(self, q, system="ncd_lens", k=4):
        if len(self.pages) > 1: return super().answer(q, system, k)
        r = self._one(q, system, list(self.pages), k)     # one PDF: nothing to compare
        return dict(r, sources=[[r["doc"], r["page"]]] if r["doc"] else [])
