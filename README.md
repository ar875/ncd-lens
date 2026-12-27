# NCD-Lens
**[Demo: browse the recorded answers](https://ar875.github.io/ncd-lens/)**

**Patram Innovision Hackathon, Track 2: Read, then retrieve**

Ask a question across many debenture (NCD) prospectuses. Get a short answer with the document and PDF page it came from, or NOT FOUND when the documents don't say.

## Results
**1. Prospectuses it had never seen, every page searched.** 60 questions on four prospectuses, scored the first time the system searched them in full. No question here was used to improve the answering step before its score was taken. This is the closest test to real use.

| System | Capri and IIFL (30) | Edelweiss and Indel (30) | All right (60) | All wrong (60) |
|---|---|---|---|---|
| PDF text, Tesseract on scanned pages | 17 | 16 | 33 (55%) | 14 (23%) |
| **NCD-Lens** | **26** | **22** | **48 (80%)** | **4 (7%)** |

NCD-Lens alone was right on 16 questions, the baseline alone on 1 (exact McNemar p = 0.0003). On the second set by itself it was 7 to 1, which is not conclusive (p = 0.07).

The second set was fixed in public first: `fresh.csv` was [committed](https://github.com/ar875/ncd-lens/commit/27ea3e7) before the run started, and nothing was changed after seeing the results. Afterwards one of us checked all 30 answers in the key against the PDFs by hand and found no errors. By type: coupon tables 10 of 10 (baseline 6), comparisons 3 of 3, no answer 2 of 2, facts 5 of 9 (baseline 4), scanned pages 2 of 6 (baseline 1).

**What it got wrong there (8 of 30):**
- Page never found (5): four figures from scanned 2023 financial statements, and a legal adviser's name. It answered NOT FOUND.
- One character misread (2): "MUEG" for "MUFG", and "IND A" for "IND A-". The dropped minus sign is a different rating, and both readings agreed on it.
- Wrong issue (1): the closing date of Indel's previous NCD issue.

**2. The Capri and IIFL questions, pages chosen in advance.** This isolates the reading step: every system gets the same pages, the same search and the same answer model.

| System | Right | Wrong | Refused, though the answer exists |
|---|---|---|---|
| Tesseract on every page | 57% | 23% | 20% |
| PDF text | 57% | 23% | 20% |
| PDF text, Tesseract on scanned pages | 60% | 30% | 10% |
| Patram, read once | 90% | 7% | 3% |
| Patram, read twice (whole page) | 80% | 3% | 17% |
| **NCD-Lens** | **97%** (95% range 90-100%) | **0%** | 3% |

Against the best baseline: 11 questions to 0 (p = 0.001). The 2-question lead over reading once is too small to be conclusive.

**3. Comparing issuers, ten PDFs at once.** 20 new questions such as "Which closes later, Capri or Adani?", searching all 3,733 pages. We wrote them after the Capri and IIFL test showed comparisons were our weak spot (1 of 3 right) and we had rewritten that step. The answers were fixed before the run.

| System | Right issuer | Wrong | Refused | Every fact behind it also right (19) |
|---|---|---|---|---|
| PDF text, Tesseract on scanned pages | 15 | 1 | 4 | 9 |
| NCD-Lens, old splitting step | 16 | 1 | 3 | 12 |
| NCD-Lens, new splitting step | **20** | **0** | **0** | 17 |
| **NCD-Lens, final** (after the table step below; questions already seen) | **20** | **0** | **0** | **19** |

The last column is stricter. An answer can name the right issuer from a misread number: in the first run Adani's 60-month coupon was read as 8.62% (the quarterly column) instead of 8.90%, twice. One misread starts in the document: Capri's page 206 prints "60 Months" for the 9.50% bond that matures in 2036. In that run, NCD-Lens alone was fully right on 8 questions and the baseline alone on none (p = 0.008). On naming the issuer it was 5 to 0 (p = 0.06). We then added a step that matches the row and column of a coupon table in code, and re-ran: all 20 issuers and every fact right, and the same on the 11 comparison questions from earlier.

The new questions are about the same ten prospectuses, so this tests new questions, not new documents. In table 1, Capri and IIFL were measured before both changes, and Edelweiss and Indel after them. The table step did not change the score on Edelweiss and Indel: 22 of 30 with or without it.

**4. Public benchmark: FinanceBench.** All 29 open questions whose answer is a single number with evidence on one page, searching every page of each US filing.

| System | Right | Look up a number (16) | Calculate (13) | Wrong |
|---|---|---|---|---|
| Tesseract on every page | 15 | 11 | 4 | 11 |
| PDF text | 15 | 10 | 5 | 9 |
| Patram, read once | 16 | 11 | 5 | 9 |
| **NCD-Lens** | **17** | 12 | 5 | 7 |

These filings have clean text and almost no scans, so reading the image adds little and the difference is not significant. The page finder put the evidence page in its top four for 27 of 29 questions. A plain BM25 search with the raw question managed 3 of 29.

**5. Other kinds of documents.** 27 questions on five public PDFs that are not prospectuses: a scanned government order, a 58-page Hindi and English programme, a company fact sheet, an RBI circular and a bank's fee schedule. Three questions were asked in Hindi.

| System | Right | Wrong | Refused |
|---|---|---|---|
| PDF text, Tesseract on scanned pages | 20 | 5 | 2 |
| NCD-Lens before the two fixes below | 22 | 1 | 4 |
| **NCD-Lens** | **26** | **1** | **0** |
| NCD-Lens, all five PDFs searched together | 24 | 1 | 2 |

**This is a check, not a blind test.** We read the documents to write the questions, and used them to fix two faults before the run: questions in Hindi were searched without their Hindi words, and words like "margin" always triggered a calculation even when the figure was printed. The one wrong answer took a quarter's net profit for the year's.

The fixes came after the results in tables 1 to 4. None of the debenture questions in tables 1 to 3 is in Hindi or asks for such a calculation, except two in the development set, and the page search returns the same pages for them as before. FinanceBench was run again and stayed at 17 of 29.

## Check the scores (no GPU, a few seconds)
```
python run_eval.py
```
This grades every saved answer against the answer keys, prints every result above and lists the mistakes. It needs only Python.

## Ask about your own PDFs (GPU)
Accept the terms of [Patram 1.5](https://huggingface.co/bharatgenai/Patram1.5-7B) and set `HF_TOKEN`. Tested on Kaggle's free T4 x2.
```
pip install -r requirements.txt        # also needs the tesseract-ocr system package
python ask.py --pdfs my_folder/ -q "Who is the debenture trustee?" -q "Which issue closes first?"
python ask.py --pdfs my_folder/ --general -q "..."      # for documents that are not NCD prospectuses
```
Loading a PDF with hundreds of scanned pages first takes a few minutes of Tesseract, once. On two free T4 GPUs the first question on a new PDF then takes about 2 to 10 minutes, because Patram has to read the pages. NOT FOUND is the slowest answer, up to about 17 minutes in our runs, because Patram reads every candidate page before giving up. Later questions on pages it has already read take seconds.

## How it works
1. **Read.** Patram turns each page image into Markdown. Covers, printed in 4-6 point type, are read again as three zoomed strips.
2. **Search.** Keyword (BM25) and embedding (bge-small) rankings are merged, one entry per page.
3. **Match tables.** For a coupon, yield or maturity amount, `tables.py` picks the cell from the table Patram read, by series, or by length and interest type. It checks the printed length against the dates.
4. **Look again.** Patram answers once from its first reading and once from the page image, then the two are compared. If they differ, it is asked to confirm. Every answer carries a label.
5. **Compare.** A question about several issuers becomes one question per issuer. Fixed rules do the common ones (dates, sizes, coupons, registrars, trustees) and Patram does the rest. Code compares the dates and amounts. Patram is asked to compare only when code can't parse a value.

A question in Hindi is searched in Hindi and in an English translation by Patram. The translation can be poor, so a Hindi question about a document with little readable Hindi text may come back NOT FOUND.

For whole PDFs, `finder.py` first ranks every page by its text (Tesseract for pages with none), and Patram reads only the pages it needs. For growth rates and ratios, Patram writes the sum and code works it out.

**The label helps but is not a guarantee.** With pages chosen in advance, all 66 answers labelled "both readings agree" were right. On whole PDFs it can still be wrong, for example when two pages give different totals or when both readings set up the same wrong calculation.

## Files
| File | What it is |
|---|---|
| `ncdlens.py` | Reading, search, answering, checking |
| `tables.py` | Matches the row and column in coupon tables Patram has read |
| `run_eval.py` | Prints all results from saved answers |
| `finder.py`, `live.py`, `ask.py` | Runs the system on new PDFs |
| `notebooks/` | The Kaggle notebooks that produced the answers |
| `data/questions.csv` | 102 questions with answers and page numbers |
| `data/answers.jsonl` | Saved answers from all six systems, pages chosen in advance |
| `data/answers_full.jsonl` | Saved answers for whole PDFs and FinanceBench |
| `data/comparisons.csv`, `data/comparison_facts.csv`, `data/answers_comparisons.jsonl` | The issuer comparisons, the facts behind them, and the saved answers |
| `data/fresh.csv`, `data/answers_v2.jsonl` | The 30 Edelweiss and Indel questions, and all answers from the final system |
| `data/other_docs.csv`, `data/other_sources.csv`, `data/answers_other.jsonl` | The 27 questions on other documents, links to those PDFs, and all answers from that run |
| `docs/index.html` | The demo page: recorded answers you can browse |
| `notebooks/try_it.ipynb` | Ask your own questions on Kaggle |
| `data/financebench_29.csv` | The 29 benchmark questions, from [FinanceBench](https://github.com/patronus-ai/financebench) by Patronus AI, CC BY-NC 4.0 |
| `data/*_run1.*` | The first version's answers, before improvements |
| `data/sources.csv` | Links to the public prospectuses (PDFs are not copied here) |

Model: `bharatgenai/Patram1.5-7B`, revision `02bef1fe7f87ee19288aacca852a7314567e3d96`.
