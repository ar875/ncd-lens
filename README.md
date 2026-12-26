# NCD-Lens
**[Demo: browse the recorded answers](https://ar875.github.io/ncd-lens/)**

**Patram Innovision Hackathon, Track 2: Read, then retrieve**

Ask a question across many debenture (NCD) prospectuses. Get a short answer with the document and PDF page it came from, or NOT FOUND when the documents don't say.

## Results
**1. Whole PDFs, unseen issuers.** 30 questions on two prospectuses never used to improve the answering step. The system searches every page of both (more than 400 pages) by itself. This is the closest test to real use.

| System | Right | Wrong | Refused, though the answer exists |
|---|---|---|---|
| PDF text, Tesseract on scanned pages | 57% | 27% | 17% |
| **NCD-Lens** | **87%** (95% range 73-97%) | **3%** | 10% |

NCD-Lens alone was right on 9 questions, the baseline alone on 0 (exact McNemar p = 0.004).

**2. Same questions, pages chosen in advance.** This isolates the reading step: every system gets the same pages, the same search and the same answer model.

| System | Right | Wrong | Refused, though the answer exists |
|---|---|---|---|
| Tesseract on every page | 57% | 23% | 20% |
| PDF text | 57% | 23% | 20% |
| PDF text, Tesseract on scanned pages | 60% | 30% | 10% |
| Patram, read once | 90% | 7% | 3% |
| Patram, read twice (whole page) | 80% | 3% | 17% |
| **NCD-Lens** | **97%** (95% range 90-100%) | **0%** | 3% |

Against the best baseline: 11 questions to 0 (p = 0.001). The 2-question lead over reading once is too small to be conclusive.

**3. Comparing issuers, ten PDFs at once.** 20 new questions such as "Which closes later, Capri or Adani?", searching all 3,733 pages. We wrote them after the test in table 1 showed comparisons were our weak spot (1 of 3 right) and we had rewritten that step. The answers were fixed before the run.

| System | Right issuer | Wrong | Refused | Every fact behind it also right (19) |
|---|---|---|---|---|
| PDF text, Tesseract on scanned pages | 15 | 1 | 4 | 9 |
| NCD-Lens, old splitting step | 16 | 1 | 3 | 12 |
| **NCD-Lens** | **20** | **0** | **0** | **17** |

The last column is stricter. An answer can name the right issuer from a misread number: here Adani's 60-month coupon was read as 8.62% (the quarterly column) instead of 8.90%, twice. One misread starts in the document: Capri's page 206 prints "60 Months" for the 9.50% bond that matures in 2036. On facts, NCD-Lens alone was fully right on 8 questions and the baseline alone on none (p = 0.008). On naming the issuer it was 5 to 0 (p = 0.06). On the 11 comparison questions we had already seen, it named the right issuer in all 11, with every fact right in 8.

The new questions are about the same ten prospectuses, so this tests new questions, not new documents. Table 1 was measured before this change, which affects only comparison questions.

**4. Public benchmark: FinanceBench.** All 29 open questions whose answer is a single number with evidence on one page, searching every page of each US filing.

| System | Right | Look up a number (16) | Calculate (13) | Wrong |
|---|---|---|---|---|
| Tesseract on every page | 15 | 11 | 4 | 11 |
| PDF text | 15 | 10 | 5 | 9 |
| Patram, read once | 16 | 11 | 5 | 9 |
| **NCD-Lens** | **17** | 12 | 5 | 7 |

These filings have clean text and almost no scans, so reading the image adds little and the difference is not significant. The page finder put the evidence page in its top four for 27 of 29 questions. A plain BM25 search with the raw question managed 3 of 29.

## Check the scores (no GPU, a few seconds)
```
python run_eval.py
```
This grades every saved answer against the answer keys, prints all four result sets and lists the mistakes. It needs only Python.

## Ask about your own PDFs (GPU)
Accept the terms of [Patram 1.5](https://huggingface.co/bharatgenai/Patram1.5-7B) and set `HF_TOKEN`. Tested on Kaggle's free T4 x2.
```
pip install -r requirements.txt        # also needs the tesseract-ocr system package
python ask.py --pdfs my_folder/ -q "Who is the debenture trustee?" -q "Which issue closes first?"
python ask.py --pdfs my_folder/ --general -q "..."      # for documents that are not NCD prospectuses
```
Loading a PDF with hundreds of scanned pages first takes a few minutes of Tesseract, once. On two free T4 GPUs the first question on a new PDF then takes about 2 to 5 minutes, because Patram has to read the pages. Later questions on pages it has already read take seconds.

## How it works
1. **Read.** Patram turns each page image into Markdown. Covers, printed in 4-6 point type, are read again as three zoomed strips.
2. **Search.** Keyword (BM25) and embedding (bge-small) rankings are merged, one entry per page.
3. **Look again.** Patram answers once from its first reading and once from the page image, then the two are compared. If they differ, it is asked to confirm. Every answer carries a label.
4. **Compare.** A question about several issuers becomes one question per issuer. Fixed rules do the common ones (dates, sizes, coupons, registrars, trustees) and Patram does the rest. Code compares the dates and amounts. Patram is asked to compare only when code can't parse a value.

For whole PDFs, `finder.py` first ranks every page by its text (Tesseract for pages with none), and Patram reads only the pages it needs. For growth rates and ratios, Patram writes the sum and code works it out.

**The label helps but is not a guarantee.** With pages chosen in advance, all 66 answers labelled "both readings agree" were right. On whole PDFs it can still be wrong, for example when two pages give different totals or when both readings set up the same wrong calculation.

## Files
| File | What it is |
|---|---|
| `ncdlens.py` | Reading, search, answering, checking |
| `run_eval.py` | Prints all results from saved answers |
| `finder.py`, `live.py`, `ask.py` | Runs the system on new PDFs |
| `notebooks/` | The Kaggle notebooks that produced the answers |
| `data/questions.csv` | 102 questions with answers and page numbers |
| `data/answers.jsonl` | Saved answers from all six systems, pages chosen in advance |
| `data/answers_full.jsonl` | Saved answers for whole PDFs and FinanceBench |
| `data/comparisons.csv`, `data/comparison_facts.csv`, `data/answers_comparisons.jsonl` | The issuer comparisons, the facts behind them, and the saved answers |
| `docs/index.html` | The demo page: recorded answers you can browse |
| `notebooks/try_it.ipynb` | Ask your own questions on Kaggle |
| `data/financebench_29.csv` | The 29 benchmark questions, from [FinanceBench](https://github.com/patronus-ai/financebench) by Patronus AI, CC BY-NC 4.0 |
| `data/*_run1.*` | The first version's answers, before improvements |
| `data/sources.csv` | Links to the public prospectuses (PDFs are not copied here) |

Model: `bharatgenai/Patram1.5-7B`, revision `02bef1fe7f87ee19288aacca852a7314567e3d96`.
