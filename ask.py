"""Ask questions about your own PDFs. Needs a GPU with about 20 GB (or two T4s) and HF_TOKEN with access to Patram 1.5.

  python ask.py --pdfs folder/ -q "Who is the debenture trustee?" -q "Which issue closes first?"
  python ask.py --pdfs report.pdf --general -q "What was total revenue in 2023?"      # anything that is not an NCD prospectus
"""
import argparse, os, time
from pathlib import Path
from live import LiveLens
from ncdlens import Patram

if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--pdfs", required=True); a.add_argument("-q", "--question", action="append", required=True)
    a.add_argument("--pages", type=int, default=4, help="most pages to look at per question and document")
    a.add_argument("--general", action="store_true"); a.add_argument("--cache", default="cache_answers")
    a = a.parse_args()
    root = Path(a.pdfs); files = [root] if root.is_file() else sorted(root.glob("*.pdf"))
    if not files: raise SystemExit("No PDFs found.")
    patram = Patram(os.environ["HF_TOKEN"], a.cache); patram.self_test()
    lens = LiveLens({f.stem: f for f in files}, patram, a.general)
    for q in a.question:
        t = time.time(); r = lens.answer(q, k=a.pages)
        print(f"\nQ: {q}\nA: {r['answer']}   [{r['status']}, {time.time()-t:.0f}s]")
        for d, p in r["sources"]: print(f"   source: {d}, PDF page {p}")
        for i, v in r.get("facts", {}).items(): print(f"   {i}: {v}")
