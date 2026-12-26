# NCD-Lens: reading debenture prospectuses twice
Track 2, Read, then retrieve

## The problem
Someone comparing public NCD issues has to open several prospectuses, many of them 200 to 1,000 pages long. The coupon sits in a wide table, the trustee and dates in 4-6 point print on the cover, and the rating letter is often a scan with no text inside. Software that copies text from the PDF jumbles the table columns and cannot see the scans. A wrong coupon is worse than no answer.

## What we built
NCD-Lens answers questions across prospectuses and names the page. Patram 1.5 reads every page used in an answer.

1. **Find.** Every page is ranked for the question using its text, or Tesseract where it has none. This only locates pages.
2. **Read.** Patram turns the chosen page images into Markdown. Covers are also read as three zoomed strips.
3. **Look again.** Patram answers from its first reading, then from the page image. Agreement is accepted, disagreement triggers a yes/no check, and each answer is labelled.
4. **Compare.** A question about several issuers is split into one per issuer. Code compares the dates and amounts.

## How we tested it
We used 102 questions on ten public prospectuses: facts, coupon tables, scanned pages, comparisons, and questions with no answer. 72 cover the eight prospectuses we developed on. The other 30 cover two we held back (Capri Global 2026 and IIFL Finance 2025).

| 30 held-back questions | Right | Wrong |
|---|---|---|
| **Searching every page of both PDFs** | | |
| PDF text + Tesseract on scans | 57% | 27% |
| **NCD-Lens** | **87%** | **3%** |
| **Same pages given to every system** | | |
| PDF text + Tesseract on scans | 60% | 30% |
| Patram, read once | 90% | 7% |
| **NCD-Lens** | **97%** | **0%** |

On whole PDFs, NCD-Lens alone was right on 9 questions and the baseline alone on none (exact McNemar p = 0.004).

**Comparisons.** That test also exposed a weak spot: only 1 of 3 comparisons was right. We rewrote that step, then wrote 20 new comparison questions over all ten PDFs (3,733 pages).

| 20 new comparisons | Right issuer | Every fact behind it right (19) |
|---|---|---|
| PDF text + Tesseract on scans | 15 | 9 |
| NCD-Lens before the rewrite | 16 | 12 |
| **NCD-Lens** | **20** | **17** |

**Public benchmark.** On all 29 FinanceBench questions with a single-number answer on one page, NCD-Lens got 17 right, against 15 for PDF text and 15 for Tesseract. That gap is not significant. These US filings have clean text and almost no scans, so the image adds little. What did change was finding the page: our finder put the right one in its top four for 27 of 29 questions, against 3 of 29 for plain keyword search. We tuned it on other FinanceBench questions.

## What we learned
- **Patram earns its place on scans, wide tables and tiny print,** not on clean text. On the held-back whole-PDF test it got 5 of 6 scan questions and 6 of 7 table questions, against 2 of 6 and 3 of 7.
- **Neither reading is enough alone.** The page image caught values the first reading put in the wrong column. The first reading caught values the second look missed.
- **Zoom matters.** On one cover, reading the whole page named the wrong registrar. Zooming in got it right.
- **Finding the page is its own problem.** Going from chosen pages to whole PDFs cost 10 points.

## Limits
- The held-back set has 30 questions on two documents. The lead over reading once is 2 questions, which is not conclusive.
- A comparison can name the right issuer from a misread number. In 2 of 19, Adani's 60-month coupon came from the neighbouring column (8.62% for 8.90%). The new questions cover the same ten prospectuses, so they test new questions, not new documents.
- Calculations: 5 of 13 on FinanceBench, with errors such as giving a ratio as a percentage.
- Two readings can agree and still be wrong.
- On two free T4 GPUs, the first question on a new PDF takes about 2 to 5 minutes.
- Questions were drafted with an AI assistant, which also re-checked all 30 held-back answers against the page images. No person has checked them independently.
- English only.
