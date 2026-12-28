"""Score the final blind test, and the re-check on earlier questions, from saved answers (no GPU):  python score_blind.py"""
import json, math, statistics
from collections import Counter
from run_eval import grade, is_nf, load_questions, right_number

# The names the notebook gave the three systems it ran.
SYSTEMS = {"version 2": "NCD-Lens", "submitted": "NCD-Lens before the last changes", "pdf text + tesseract": "PDF text + Tesseract"}
read = lambda path: [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]

def blind():
    questions = {q["id"]: q for q in load_questions("data/blind.csv")}; answers = read("data/answers_blind.jsonl")
    marks = {s: {a["id"]: grade(questions[a["id"]], a) for a in answers if a["system"] == s} for s in SYSTEMS}
    print(f"Blind test: {len(questions)} questions, three prospectuses never used before, code locked first")
    for s, name in SYSTEMS.items():
        count, n = Counter(marks[s].values()), len(marks[s])
        print(f"{name:<34} right {count['right']}/{n} ({count['right']/n:.0%}), wrong {count['wrong']} ({count['wrong']/n:.0%}), refused {count['refused']}")
        kinds = {}
        for i, q in questions.items(): kinds.setdefault(q["type"], []).append(marks[s][i] == "right")
        print(" " * 35 + ", ".join(f"{k} {sum(v)}/{len(v)}" for k, v in kinds.items()))
    for s, name in list(SYSTEMS.items())[1:]:
        a = sum(marks["version 2"][i] == "right" != marks[s][i] for i in questions)
        b = sum(marks[s][i] == "right" != marks["version 2"][i] for i in questions)
        p = min(1, 2 * sum(math.comb(a + b, k) for k in range(min(a, b) + 1)) / 2 ** (a + b))
        print(f"NCD-Lens against {name}: only NCD-Lens right {a}, only the other right {b}, exact McNemar p = {p:.4f}")
    seconds = [a["seconds"] for a in answers if a["system"] == "version 2"]
    print(f"Seconds per question: middle {statistics.median(seconds):.0f}, longest {max(seconds)}\n\nWhat NCD-Lens missed:")
    for a in answers:
        q = questions[a["id"]]
        if a["system"] == "version 2" and marks["version 2"][a["id"]] != "right":
            print(f"- {a['id']} {q['question']} | expected {q['answer']} (PDF page {q['page'].replace('|', ' or ')}) | got {a['answer']}")

def recheck():
    """Questions seen while building. This shows nothing broke. It is not a test."""
    answers = read("data/answers_recheck.jsonl")
    print("\nFinal code on earlier questions, all seen while building (not a test):")
    for name, path in (("Capri and IIFL", "questions"), ("Edelweiss and Indel", "fresh"), ("other documents", "other_docs"), ("scanned accounts", "stmt_dev"), ("Hindi", "hindi_dev"), ("financebench", "financebench_29")):
        questions = {q["id"]: q for q in load_questions(f"data/{path}.csv")}; line = []
        for s in ("submitted", "version 2"):
            rows = [a for a in answers if a["set"] == name and a["system"] == s]
            if not rows: continue
            ok = [right_number(a["answer"], questions[a["id"]]["answer"]) and not is_nf(a["answer"]) if path == "financebench_29" else grade(questions[a["id"]], a) == "right" for a in rows]
            line.append(f"{SYSTEMS[s]} {sum(ok)}/{len(ok)}")
        print(f"{name:<22} " + ", ".join(line))

if __name__ == "__main__": blind(); recheck()
