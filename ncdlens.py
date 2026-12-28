"""NCD-Lens: find, read twice, check. Patram 1.5 does all document reading and answering."""
import hashlib, json, math, re, time
import tables
from collections import Counter
from pathlib import Path

MODEL_ID, REVISION = "bharatgenai/Patram1.5-7B", "02bef1fe7f87ee19288aacca852a7314567e3d96"
SYSTEMS = ["ocr_only", "pdf_text", "pdf_text_ocr", "read_once", "read_twice", "ncd_lens"]
FIELD = {"ocr_only": "tess_text", "pdf_text": "pdf_text", "pdf_text_ocr": "ocr_text"}      # every other system searches Patram's reading
NF = "NOT FOUND"

# ---------------------------------------------------------------- text helpers
def tokens(s):
    out = []
    for w in re.findall(r"[a-z]+|\d+(?:\.\d+)?", s.lower().replace(",", "")):
        if w.isalpha() and len(w) > 4:
            w = re.sub(r"(ing|ed|es|s|e)$", "", w)
        out.append(w)
    return out

def norm(s):
    s = re.sub(r"(?<=\d),(?=\d)", "", str(s).lower())
    s = re.sub(r"\b(crore|lakh|million|thousand)s\b", r"\1", s)
    s = re.sub(r"\b0+(?=[1-9])", "", s)                        # 04 -> 4
    s = re.sub(r"(\d+\.\d*?)0+\b", r"\1", s)                   # 8.90 -> 8.9
    s = re.sub(r"(\d)\.(?!\d)", r"\1", s)
    return " " + " ".join(re.findall(r"[a-z]+|\d+(?:\.\d+)?|[+-]", s)) + " "

def is_nf(a):
    return not a.strip() or bool(re.match(r"\W*(not found|i don.?t know|unclear|not (mentioned|provided|available|stated))", a.strip(), re.I))

# ---------------------------------------------------------------- Patram
class Patram:
    def __init__(self, token, cache_dir):
        import os
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor
        # transformers 4.57 ignores token= in one processor lookup and silently returns only the tokenizer
        os.environ["HF_TOKEN"] = token
        kw = dict(trust_remote_code=True, revision=REVISION, token=token)
        self.torch, self.calls = torch, 0
        self.processor = AutoProcessor.from_pretrained(MODEL_ID, **kw)
        if not hasattr(self.processor, "tokenizer"):
            raise RuntimeError(f"Got {type(self.processor).__name__} instead of Patram's processor")
        self.model = AutoModelForImageTextToText.from_pretrained(
            MODEL_ID, torch_dtype=torch.float16, device_map="auto", **kw).eval()
        self.cache = Path(cache_dir); self.cache.mkdir(parents=True, exist_ok=True)

    def ask(self, prompt, image=None, max_new_tokens=120):
        h = hashlib.sha256((prompt + str(max_new_tokens)).encode())
        if image is not None: h.update(image.convert("RGB").tobytes())
        f = self.cache / f"{h.hexdigest()[:24]}.json"
        if f.exists(): return json.loads(f.read_text())["answer"]
        t, self.calls = time.time(), self.calls + 1
        answer = self._generate(prompt, image, max_new_tokens)
        f.write_text(json.dumps({"answer": answer, "seconds": time.time() - t}))
        return answer

    def self_test(self):
        """Check both kinds of call before a long run."""
        from PIL import Image, ImageDraw, ImageFont
        im = Image.new("RGB", (700, 200), "white")
        ImageDraw.Draw(im).text((40, 70), "Coupon rate: 9.15 percent", font=ImageFont.load_default(size=40), fill="black")
        q = " What is the coupon rate? Reply with the number only."
        got = {"image": self._generate("Read this image." + q, im, 20),
               "text": self._generate("The coupon rate is 9.15 percent." + q, None, 20)}
        print("Self-test (both should say 9.15):", got, flush=True)
        if not all("9.15" in v for v in got.values()): raise RuntimeError("Self-test failed")

    def _generate(self, prompt, image, n):
        content = ([{"type": "image"}] if image is not None else []) + [{"type": "text", "text": prompt}]
        text = self.processor.tokenizer.apply_chat_template(
            [{"role": "user", "content": content}], tokenize=False, add_generation_prompt=True)
        if image is not None:
            inputs = self.processor(text=text, images=[image.convert("RGB")], return_tensors="pt")
        else:
            inputs = self.processor.tokenizer(text, return_tensors="pt", add_special_tokens=False)
            inputs.pop("token_type_ids", None)
        inputs = inputs.to(self.model.device)
        with self.torch.inference_mode():
            out = self.model.generate(**inputs, max_new_tokens=n, do_sample=False)
        out = out[:, inputs["input_ids"].shape[1]:]
        return self.processor.tokenizer.decode(out[0], skip_special_tokens=True).strip()

# ---------------------------------------------------------------- baseline text
def add_ocr(rows, pdfs, dpi=300):
    """Baselines. tess_text: Tesseract on every page. ocr_text: the PDF's own text, or Tesseract where there is none."""
    import subprocess, tempfile, pymupdf
    for r in rows:
        if "tess_text" not in r:
            with tempfile.TemporaryDirectory() as d:
                pymupdf.open(pdfs[r["doc"]])[r["page"] - 1].get_pixmap(dpi=dpi).save(d + "/p.png")
                r["tess_text"] = subprocess.run(["tesseract", d + "/p.png", "-"], capture_output=True, text=True, check=True).stdout
        r["ocr_text"] = r["pdf_text"] if len(r["pdf_text"].strip()) >= 40 else r["tess_text"]
    return rows

# ---------------------------------------------------------------- search
class Embedder:
    def __init__(self, name="BAAI/bge-small-en-v1.5"):
        import torch
        from transformers import AutoModel, AutoTokenizer
        self.torch, self.tok, self.m = torch, AutoTokenizer.from_pretrained(name), AutoModel.from_pretrained(name).eval()
    def __call__(self, texts):
        vs = []
        with self.torch.inference_mode():
            for t in texts:
                x = self.tok(t, truncation=True, max_length=512, return_tensors="pt")
                v = self.m(**x).last_hidden_state[0, 0]
                vs.append((v / v.norm()).tolist())
        return vs

class Index:
    """BM25 plus optional embeddings, merged by reciprocal rank. One entry per page."""
    def __init__(self, rows, field, embed=None):
        self.rows, self.embed, self.chunks = rows, embed, []
        self.tf = [Counter(tokens(r["issuer"] + " " + r[field])) for r in rows]
        self.len = [sum(c.values()) or 1 for c in self.tf]; self.avg = sum(self.len) / len(rows)
        df = Counter(w for c in self.tf for w in c)
        self.idf = {w: math.log(1 + (len(rows) - n + .5) / (n + .5)) for w, n in df.items()}
        if embed:                                              # long pages are embedded in pieces
            parts = [(i, r["issuer"] + "\n" + r[field][a:a + 1500]) for i, r in enumerate(rows)
                     for a in range(0, max(len(r[field]), 1), 1300)]
            self.chunks = list(zip([i for i, _ in parts], embed([p for _, p in parts])))

    def search(self, q, docs=None, k=3):
        ok = [i for i, r in enumerate(self.rows) if not docs or r["doc"] in docs]
        words = set(tokens(q))
        def bm(i):
            return sum(self.idf.get(w, 0) * self.tf[i][w] * 2.5 / (self.tf[i][w] + 1.5 * (.25 + .75 * self.len[i] / self.avg))
                       for w in words)
        ranks = [sorted(ok, key=lambda i: -bm(i))]
        if self.embed:
            v = self.embed(["Represent this sentence for searching relevant passages: " + q])[0]
            best = {}
            for i, c in self.chunks: best[i] = max(best.get(i, -1), sum(a * b for a, b in zip(v, c)))
            ranks.append(sorted(ok, key=lambda i: -best.get(i, -1)))
        rrf = Counter()
        for r in ranks:
            for pos, i in enumerate(r): rrf[i] += 1 / (60 + pos)
        return [self.rows[i] for i, _ in rrf.most_common(k)]

# ---------------------------------------------------------------- answering
P_IMAGE = ("This page is from the debenture (NCD) prospectus of {issuer}. Answer the question using this page only.\n"
           "Reply with the shortest exact answer, copied as printed, and nothing else. If this page does not contain the "
           "answer, or the question is about a different company, reply exactly NOT FOUND.\nQuestion: {q}")
P_TEXT = ("Below is text from the debenture (NCD) prospectus of {issuer}.\n\n{context}\n\nAnswer the question using this text only.\n"
          "Reply with the shortest exact answer, copied as printed, and nothing else. If the text does not contain the "
          "answer, or the question is about a different company, reply exactly NOT FOUND.\nQuestion: {q}")
P_CHECK = ('This page is from the prospectus of {issuer}.\nQuestion: {q}\nProposed answer: {a}\n'
           "Does this page clearly state that this is the correct answer? Reply only YES or NO.")
P_PAGE = "Convert this page to Markdown. Keep every table as a table and copy all numbers exactly."
P_SPLIT = """Rewrite each question so that it asks for one fact about one company. Write COMPANY for the company name. Reply with the new question only.

Question: Which has the later document date, the Alpha issue or the Beta issue?
New question: What is the document date of the COMPANY prospectus?
Question: Which issuers use Gamma Limited as lead manager?
New question: Who are the lead managers of the COMPANY issue?
Question: Which pays the lower yield on its 24-month cumulative NCD, Alpha or Beta?
New question: What is the effective yield on the COMPANY 24-month cumulative NCD?
Question: Which auditor do Alpha and Beta have in common?
New question: Who is the auditor of COMPANY?
Question: {q}
New question:"""
P_JOIN = ("Facts taken from several debenture prospectuses:\n{facts}\n\nUsing only these facts, answer the question. "
          "Reply with the shortest answer. If the facts are not enough, reply exactly NOT FOUND.\nQuestion: {q}")
STRIPS = [(0, .4), (.3, .7), (.6, 1)]
COMMON = set("limited ltd finance financial company corporation capital home housing private india the and of enterprises fincorp fin".split())

UNITS = {"thousand": 1e3, "lakh": 1e5, "lac": 1e5, "million": 1e6, "crore": 1e7, "billion": 1e9}
MONTHS = "january february march april may june july august september october november december".split()
GENERIC = set("trusteeship trustee trustees trust services limited private ltd india indian debenture registrar issue issues issuer issuers ncd ncds "
              "company companies which what who the and use uses used have has credentials rating ratings".split())

def split_rule(q):
    """Turn a comparison into one question per issuer, for the usual NCD facts. None means: let Patram rewrite it."""
    low = q.lower()
    m = re.search(r"\b(coupon(?: rate)?|effective yield|redemption amount|maturity amount|minimum application)\b (?:on|for) (?:its|their|the) (.+?)(?:,|\?|$)", q, re.I)
    if m: return f"What is the {m[1]} on the COMPANY {m[2]}?"
    for pattern, sub in ((r"\btrustee", "Who is the debenture trustee for the COMPANY issue?"), (r"\bregistrar", "Who is the registrar to the COMPANY issue?"),
                         (r"\blead manager", "Who are the lead managers of the COMPANY issue?"), (r"\brating|\brated\b", "What credit rating do the COMPANY NCDs have?"),
                         (r"\bbase (issue )?size", "What is the base issue size of the COMPANY issue?"), (r"\bopen(s|ed|ing)?\b", "When does the COMPANY issue open?"),
                         (r"\bclos(e|es|ed|ing)\b", "When does the COMPANY issue close?"),
                         (r"\b(larger|largest|bigger|biggest|smaller|smallest|size)\b", "What is the total size of the COMPANY issue, including the green shoe option?")):
        if re.search(pattern, low): return sub
    return None

def value(a):
    """A date or an amount as (kind, number), or None."""
    t = re.sub(r"(?<=\d),(?=\d)", "", a.lower())
    m = re.search(r"(%s)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?\s*,?\s+(\d{4})" % "|".join(x[:3] for x in MONTHS), t)
    if m: return "date", int(m[3]) * 10000 + ([x[:3] for x in MONTHS].index(m[1]) + 1) * 100 + int(m[2])
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(%s)[a-z]*\.?\s*,?\s+(\d{4})" % "|".join(x[:3] for x in MONTHS), t)
    if m: return "date", int(m[3]) * 10000 + ([x[:3] for x in MONTHS].index(m[2]) + 1) * 100 + int(m[1])
    m = re.search(r"(\d+(?:\.\d+)?)\s*(%s)?" % "|".join(UNITS), t)
    if m: return ("amount", float(m[1]) * UNITS[m[2]]) if m[2] else ("number", float(m[1]))

def compare(q, facts):
    """Decide simple comparisons in code. facts: {issuer: answer or NOT FOUND}. Returns an answer, or None to ask Patram."""
    low, good = q.lower(), {i: a for i, a in facts.items() if not is_nf(a)}
    if re.search(r"\b(shared?|common|same)\b", low):
        if len(good) < len(facts): return NF
        words = [set(re.findall(r"[a-z]{3,}", a.lower())) - GENERIC for a in good.values()]
        return min(good.values(), key=len) if set.intersection(*words) else NF
    small = re.search(r"\b(first|earlier|earliest|lower|lowest|smaller|smallest|least|shorter|shortest)\b", low)
    big = re.search(r"\b(later|latest|last|higher|highest|larger|largest|bigger|biggest|most|greater|greatest|longer|longest)\b", low)
    if bool(small) != bool(big):
        vals = {i: value(a) for i, a in good.items()}
        if len(vals) < 2 or (len(facts) == 2 and len(good) < 2): return NF
        if None in vals.values() or len({v[0] for v in vals.values()}) > 1: return None
        best = (min if small else max)(v[1] for v in vals.values())
        return ", ".join(i for i, v in vals.items() if v[1] == best)
    if re.search(r"\bwhich\s+(issuers?|compan(y|ies)|issues?)\b", low):
        names = {w.lower() for w in re.findall(r"\b[A-Z][A-Za-z]{2,}", q)} - GENERIC
        hits = [i for i, a in good.items() if names & set(re.findall(r"[a-z]{3,}", a.lower()))]
        if names: return ", ".join(hits) if hits else NF
    return None

class General:
    def __init__(self, patram): self.patram = patram
    def ask(self, prompt, *a, **k):
        for old, new in (("the debenture (NCD) prospectus of ", "the document "), ("the prospectus of ", "the document "),
                         ("several debenture prospectuses", "several documents"), ("a different company", "something else")):
            prompt = prompt.replace(old, new, 1)
        return self.patram.ask(prompt, *a, **k)

class NCDLens:
    def __init__(self, rows, pdfs, patram, embed=None, general=False):
        """general=True drops the debenture wording from the prompts, for any other kind of document."""
        self.pdfs, self.patram = pdfs, General(patram) if general else patram
        names = {}
        for r in rows:
            if r.get("kind") == "cover":
                m = re.search(r'"issuer"\s*:\s*"([^"]+)"', r["text"])
                if m and not is_nf(m.group(1)): names[r["doc"]] = m.group(1).title()
        self.rows = [dict(r, issuer=names.get(r["doc"], re.sub(r"[_\d]+", " ", r["doc"]).strip().title())) for r in rows]
        for r in self.rows:                       # covers: add the zoomed strips to the first reading
            if r.get("kind") == "cover" and "strips" not in r and patram:
                r["strips"] = [self.patram.ask(P_PAGE, self.image(r, z), 2500) for z in STRIPS]
                print("read cover in strips:", r["doc"], [len(x) for x in r["strips"]], flush=True)
            if r.get("strips"): r["text"] = r["text"] + "\n\n" + "\n\n".join(r["strips"])
        self.issuer = {r["doc"]: r["issuer"] for r in self.rows}
        self.alias = {}
        for d, n in self.issuer.items():
            w = [x for x in re.findall(r"[a-z]+", n.lower())]
            big = [x for x in w if x not in {"limited", "ltd", "the", "and", "of"}]
            self.alias[d] = {x for x in w + re.findall(r"[a-z]+", d.lower()) if x not in COMMON and len(x) > 2}
            if len(big) > 2: self.alias[d].add("".join(x[0] for x in big))
        self.index = {f: Index(self.rows, f, embed) for f in ("text", "tess_text", "pdf_text", "ocr_text")}

    def image(self, row, strip=None):
        """The whole page at 150 dpi, or one horizontal strip (top, bottom as fractions) at 240 dpi."""
        import pymupdf
        from PIL import Image
        page = pymupdf.open(self.pdfs[row["doc"]])[row["page"] - 1]
        if strip:
            r = page.rect
            pix = page.get_pixmap(dpi=240, clip=pymupdf.Rect(r.x0, r.y0 + r.height * strip[0], r.x1, r.y0 + r.height * strip[1]))
        else:
            pix = page.get_pixmap(dpi=150)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

    def mentioned(self, q):
        words = set(re.findall(r"[a-z]+", q.lower()))
        docs = [d for d, a in self.alias.items() if a & words]
        years = set(re.findall(r"20\d\d", q))             # two prospectuses of one issuer: use the year if given
        def keep(d):
            twins = [t for t in docs if self.alias[t] == self.alias[d]]
            dated = [t for t in twins if years & set(re.findall(r"20\d\d", t))]
            return len(twins) < 2 or not dated or d in dated
        return [d for d in docs if keep(d)]

    def _pages(self, q, system, docs, k):
        """Yield (page, answer, status) for each page that gives an answer."""
        field = FIELD.get(system, "text")
        unread = []
        for rank, p in enumerate(self.index[field].search(q, docs, k)):
            info = dict(issuer=p["issuer"], q=q)
            ask_text = lambda: self.patram.ask(P_TEXT.format(context=p[field][:20000], **info))
            if system in FIELD or system == "read_once":
                a = ask_text()
                if not is_nf(a): yield p, a, "unchecked"
                continue
            whole = self.image(p)
            if system == "read_twice":
                a = self.patram.ask(P_IMAGE.format(**info), whole)
                if not is_nf(a): yield p, a, "unchecked"
                continue
            # ncd_lens: a quick look at the image first (zoomed strips for covers). A full reading takes minutes, so it is made for
            # pages where the look found something, and for the two best pages if no page did.
            check = lambda a, im: self.patram.ask(P_CHECK.format(a=a, **info), im, 5).strip().upper().startswith("YES")
            second, seen = NF, whole
            for im in ([self.image(p, z) for z in STRIPS] if p.get("kind") == "cover" else []) + [whole]:
                second = self.patram.ask(P_IMAGE.format(**info), im)
                if not is_nf(second): seen = im; break
            if is_nf(second):
                if rank < 2: unread.append(p)
                continue
            first = ask_text(); f, s2 = norm(first), norm(second)
            if not is_nf(first) and (f in s2 or s2 in f): yield p, second, "both readings agree"
            elif check(second, seen): yield p, second, "confirmed on a third look"
            elif not is_nf(first) and check(first, whole): yield p, first, "confirmed on a third look"
            elif not is_nf(first): yield p, second, "readings disagree"
        for p in unread:
            first = self.patram.ask(P_TEXT.format(context=p[field][:20000], issuer=p["issuer"], q=q))
            if not is_nf(first) and norm(first) in norm(p["text"]): yield p, first, "first reading only"

    def plain(self, q): return q

    def _one(self, q, system, docs, k):
        field = FIELD.get(system, "text")
        out = {"answer": NF, "doc": None, "page": None, "status": "not found",
               "searched": [[p["doc"], p["page"]] for p in self.index[field].search(q, docs, k)]}
        asked, q = q, self.plain(q)
        if tables.question(q) and not getattr(self, "no_tables", False):    # one cell of a coupon table: match its row and column in code
            for p in self.index[field].search(asked, docs, k):
                a = tables.lookup(q, p[field])
                if a: return dict(out, answer=a, doc=p["doc"], page=p["page"], status="matched in the table by code")
        weak = None
        for p, a, status in self._pages(asked, system, docs, k):
            r = dict(out, answer=a, doc=p["doc"], page=p["page"], status=status)
            if status not in ("first reading only", "readings disagree"): return r
            weak = weak or r                                  # keep looking for a page where both readings support it
        return weak or out

    def answer(self, q, system="ncd_lens", k=4):
        docs, asked, q = self.mentioned(q), q, self.plain(q)
        wide = not docs and re.search(r"\b(which|compare|among|across|all)\b.*\b(issue|issues|issuer|issuers|company|companies|ncds?|prospectus(es)?)\b", q, re.I)
        if len(docs) < 2 and not wide:
            r = self._one(asked, system, docs, k)
            return dict(r, sources=[[r["doc"], r["page"]]] if r["doc"] else [])
        docs = docs or list(self.issuer)
        sub = None if getattr(self, "old_split", False) else split_rule(q)
        sub = sub or self.patram.ask(P_SPLIT.format(q=q), None, 60).strip().split("\n")[0]
        if "COMPANY" not in sub or "?" not in sub: sub = q + " (Give the fact for COMPANY only.)"
        self.splitting = not getattr(self, "old_split", False)
        try: parts = {d: self._one(sub.replace("COMPANY", self.issuer[d]), system, [d], k) for d in docs}
        finally: self.splitting = False
        facts = {self.issuer[d] + (f" ({d})" if list(self.issuer.values()).count(self.issuer[d]) > 1 else ""): r["answer"] for d, r in parts.items()}
        a, how = compare(q, facts), "compared in code"
        if a is None:
            lines = "\n".join(f"- {i}: {v}" for i, v in facts.items() if not is_nf(v))
            a, how = (self.patram.ask(P_JOIN.format(facts=lines, q=q)) if lines else NF), "compared by Patram"
        return {"answer": a, "doc": None, "page": None, "status": how, "sub_question": sub, "facts": facts,
                "searched": [s for r in parts.values() for s in r["searched"]],
                "sources": [[d, r["page"]] for d, r in parts.items() if r["page"]]}
