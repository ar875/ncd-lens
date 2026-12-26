"""Score saved answers (no GPU needed):  python run_eval.py [--questions data/questions.csv] [--answers data/answers.jsonl]"""
import argparse, csv, json, os, random, re
from ncdlens import SYSTEMS, is_nf, norm

def load_questions(path):
    return list(csv.DictReader(open(path, encoding="utf-8")))

def correct(answer, gold):
    """gold: | separates accepted spellings, && parts that must all appear, !! names that must not appear."""
    a, (gold, *bad) = norm(answer), gold.split("!!")
    if any(norm(alt) in a for b in bad for alt in b.split("|")): return False
    return all(any(norm(alt) in a for alt in part.split("|")) for part in gold.split("&&"))

def grade(q, r):
    if q["type"] == "unanswerable": return "right" if is_nf(r["answer"]) else "wrong"
    if is_nf(r["answer"]): return "refused"
    return "right" if correct(r["answer"], q["answer"]) else "wrong"

def interval(hits, n=2000):
    rng = random.Random(0)
    m = sorted(sum(rng.choice(hits) for _ in hits) / len(hits) for _ in range(n))
    return m[int(.025 * n)], m[int(.975 * n)]

def report(questions, answers, split=None):
    qs = [q for q in questions if (q["split"] == split if split else q["split"] != "holdout")]
    by, summary = {(a["system"], a["id"]): a for a in answers}, {}
    if not qs: return {}
    print(f"\n{split or 'main (dev + test)'} questions: {len(qs)}")
    print(f"{'system':<18}{'right':>8}{'95% range':>14}{'wrong':>8}{'refused':>9}{'page found':>12}{'page cited':>12}")
    for s in SYSTEMS:
        rows = [(q, by[s, q["id"]]) for q in qs if (s, q["id"]) in by]
        if not rows: continue
        g = [grade(q, r) for q, r in rows]; hits = [x == "right" for x in g]; lo, hi = interval(hits)
        paged = [(q, r) for q, r in rows if q["page"]]
        want = lambda q: {(q["doc"], int(p)) for p in q["page"].split("|")}
        found = sum(bool(want(q) & {tuple(x) for x in r["searched"]}) for q, r in paged)
        cited = sum(bool(want(q) & {tuple(x) for x in r["sources"]}) for q, r in paged)
        n = len(rows)
        print(f"{s:<18}{sum(hits)/n:>8.0%}{f'{lo:.0%}-{hi:.0%}':>14}{g.count('wrong')/n:>8.0%}{g.count('refused')/n:>9.0%}"
              f"{f'{found}/{len(paged)}':>12}{f'{cited}/{len(paged)}':>12}")
        types = {t: [x for (q, _), x in zip(rows, g) if q["type"] == t] for t in dict.fromkeys(q["type"] for q in qs)}
        print("   " + ", ".join(f"{t} {v.count('right')}/{len(v)}" for t, v in types.items()))
        summary[s] = {"n": n, "right": sum(hits), "wrong": g.count("wrong"), "refused": g.count("refused"),
                      "page_found": found, "page_cited": cited, "paged": len(paged)}
    return summary

def mistakes(questions, answers, system="ncd_lens"):
    by = {(a["system"], a["id"]): a for a in answers}
    print(f"\nMistakes by {system}:")
    for q in questions:
        r = by.get((system, q["id"]))
        if r and grade(q, r) != "right":
            print(f"- {q['id']} {q['question']}\n    expected: {q['answer'] or 'NOT FOUND'} | got: {r['answer'][:150]} | {r['status']} | searched {r['searched']}")

def facts_right(answer, key):
    """A comparison can name the right issuer from a misread number, so the facts are graded too."""
    flat, got = (lambda s: re.sub(r"[^a-z0-9.%]", "", s.lower())), {}
    for name, value in answer.get("facts", {}).items():
        year = re.search(r"iifl_20\d\d", name)
        got[year.group(0).capitalize() if year else name.split()[0]] = flat(value)
    return all(re.search(r"(?<![0-9.])" + re.escape(flat(v)), got.get(k, "")) for k, v in key.items())

def comparisons(path, answers):
    facts = {}
    for r in csv.DictReader(open(os.path.join(os.path.dirname(path), "comparison_facts.csv"), encoding="utf-8")):
        facts.setdefault(r["id"], {})[r["issuer"]] = r["fact"]
    qs = load_questions(path); by = {(a["system"], a["id"]): a for a in answers}
    for split in ("new", "seen before"):
        part = [q for q in qs if q["split"] == split]
        print(f"\nComparing issuers, ten prospectuses searched in full, {split} questions: {len(part)}")
        for s in dict.fromkeys(k[0] for k in by):
            g = [grade(q, by[s, q["id"]]) for q in part if (s, q["id"]) in by]
            if not g: continue
            ok = [facts_right(by[s, q["id"]], facts[q["id"]]) for q in part if q["id"] in facts and (s, q["id"]) in by]
            print(f"{s:<26} right {g.count('right')}/{len(g)}, wrong {g.count('wrong')}, refused {g.count('refused')}"
                  f" | every fact behind it also right: {sum(ok)}/{len(ok)}")
        for q in part:
            r = by.get(("ncd_lens", q["id"]))
            if r and grade(q, r) != "right": print(f"- {q['id']} {q['question']} | expected {q['answer'] or 'NOT FOUND'} | got {r['answer'][:80]} | {r.get('facts', '')}")

def number(s):
    m = re.search(r"-?\(?\s*\$?\s*-?\d[\d,]*(?:\.\d+)?", s)
    if not m: return None
    v = float(re.sub(r"[^\d.]", "", m[0]))
    return -v if "-" in m[0] or "(" in m[0] else v

def right_number(answer, gold):
    """Within 1% of the benchmark answer (or its rounding). Dollar amounts may be in thousands, millions or billions."""
    a, g = number(answer), number(gold)
    if a is None: return False
    if g == 0: return a == 0
    places = len(gold.strip("$% )").split(".")[1]) if "." in gold else 0
    slack = max(abs(g) * .01, .5 * 10 ** -places)
    return any(abs(a / k - g) <= slack for k in ((1, 1e3, 1e6, 1e9, 1e-3, 1e-6) if "$" in gold else (1,)))

def benchmark(path, answers):
    qs = list(csv.DictReader(open(path, encoding="utf-8")))
    by = {(a["system"], a["id"]): a for a in answers if a.get("set") == "financebench"}
    if not by: return
    print(f"\nFinanceBench, single-number questions, searching every page of each filing: {len(qs)}")
    for s in dict.fromkeys(k[0] for k in by):
        rows = [(q, by[s, q["id"]]) for q in qs if (s, q["id"]) in by]
        g = ["refused" if is_nf(r["answer"]) else "right" if right_number(r["answer"], q["answer"]) else "wrong" for q, r in rows]
        page = sum([q["doc"], int(q["page"])] in [list(x) for x in r["searched"]] for q, r in rows)
        kinds = ", ".join(f"{k} {sum(x == 'right' for (q, _), x in zip(rows, g) if q['kind'] == k)}/{sum(q['kind'] == k for q, _ in rows)}" for k in ("lookup", "calculation"))
        print(f"{s:<18} right {g.count('right')}/{len(g)} ({kinds}), wrong {g.count('wrong')}, refused {g.count('refused')}, page found {page}/{len(g)}")
    for q in qs:
        r = by.get(("ncd_lens", q["id"]))
        if r and not right_number(r["answer"], q["answer"]):
            print(f"- {q['doc']} {q['question'][:90]} | expected {q['answer']} | got {r['answer'][:60]} [{r['status']}]")

if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("--questions", default="data/questions.csv"); p.add_argument("--answers", default="data/answers.jsonl")
    a = p.parse_args(); qs = load_questions(a.questions); ans = [json.loads(l) for l in open(a.answers, encoding="utf-8") if l.strip()]
    out = {s or "all": report(qs, ans, s) for s in (None, "dev", "test", "holdout")}
    mistakes(qs, ans); json.dump(out, open("results.json", "w"), indent=1)
    if os.path.exists("data/answers_full.jsonl"):
        full = [json.loads(l) for l in open("data/answers_full.jsonl", encoding="utf-8") if l.strip()]
        print("\nSame held-back questions, but searching every page of both prospectuses:")
        report(qs, [x for x in full if x.get("set") == "holdout_full"], "holdout"); benchmark("data/financebench_29.csv", full)
    if os.path.exists("data/answers_comparisons.jsonl"):
        comparisons("data/comparisons.csv", [json.loads(l) for l in open("data/answers_comparisons.jsonl", encoding="utf-8") if l.strip()])
