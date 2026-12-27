# NCD-Lens: reading debenture prospectuses twice
Track 2, Read, then retrieve

## The problem
Someone comparing public NCD issues has to open several prospectuses, many of them 200 to 1,000 pages long. The coupon sits in a wide table, the trustee and dates in 4-6 point print on the cover, and the rating letter is often a scan with no text inside. Software that copies text from the PDF jumbles the table columns and cannot see the scans. A wrong coupon is worse than no answer.

## What we built
NCD-Lens answers questions across prospectuses and names the page. Patram 1.5 reads every page used in an answer.

1. **Find.** Every page is ranked for the question using its text, or Tesseract where it has none. This only locates pages.
2. **Read.** Patram turns the chosen page images into Markdown. Covers are also read as three zoomed strips.
3. **Match tables.** For coupons and yields, code picks the cell from the table Patram read, by length and interest type.
4. **Look again.** Patram answers from its first reading, then from the page image. Agreement is accepted, disagreement triggers a yes/no check, and each answer is labelled.
5. **Compare.** A question about several issuers is split into one per issuer. Code compares the dates and amounts.

## How we tested it
132 questions on twelve public prospectuses: facts, coupon tables, scanned pages, comparisons, and questions with no answer. We developed on eight. The other four are the real test: 60 questions, every page searched, scored on the first attempt.

| 60 questions, four unseen prospectuses | Right | Wrong |
|---|---|---|
| PDF text + Tesseract on scans | 33 (55%) | 14 (23%) |
| **NCD-Lens** | **48 (80%)** | **4 (7%)** |

NCD-Lens alone was right on 16 questions and the baseline alone on 1 (exact McNemar p = 0.0003). The two halves were 26 against 17 (Capri, IIFL) and 22 against 16 (Edelweiss, Indel). We committed the second set of questions and answers to GitHub before the run and report that first run unchanged.

With the right pages handed to every system (first 30 questions), NCD-Lens got 97%, Patram read once 90%, and the best text method 60%.

**Comparisons.** The first 30 questions exposed a weak spot: 1 of 3 comparisons right. We rewrote that step, then wrote 20 new ones over ten PDFs (3,733 pages). NCD-Lens named the right issuer in all 20, against 15 for the text method. We also grade the numbers behind each answer: 17 of 19 fully right, against 9. The two misses came from a neighbouring coupon column, so we added the table step. Those questions now score 19 of 19, but we had seen them by then.

**Public benchmark.** On all 29 FinanceBench questions with a single-number answer on one page, NCD-Lens got 17 right, against 15 for PDF text and 15 for Tesseract. That gap is not significant. These US filings have clean text and almost no scans, so the image adds little. What did change was finding the page: our finder put the right one in its top four for 27 of 29 questions, against 3 of 29 for plain keyword search. We tuned it on other FinanceBench questions.

**Other documents.** On 27 questions about five public PDFs that are not prospectuses (one scanned, one in Hindi and English), it got 26 right, against 20 for the text method. This is a check, not a blind test: we used these PDFs to fix how it handles Hindi questions and printed ratios. The fixes came after every other result here. They do not touch the 60 test questions, and FinanceBench stayed at 17.

## What we learned
- **Patram earns its place on scans, wide tables and tiny print,** not on clean text. On the 60 questions it got 16 of 17 table questions, against 9.
- **Neither reading is enough alone.** The page image caught values the first reading put in the wrong column. The first reading caught values the second look missed.
- **Zoom matters.** On one cover, reading the whole page named the wrong registrar. Zooming in got it right.
- **Finding the page is now the bigger problem.** In 5 of the 8 misses on the last test, it never reached the right page. It said NOT FOUND.

## Limits
- Figures deep inside scanned financial statements: 0 of 4 on the last test, because the page search missed them.
- One character can matter. It read the rating "IND A-" as "IND A", and both readings agreed.
- It once gave the closing date of an issuer's previous NCD issue.
- Calculations: 5 of 13 on FinanceBench, with errors such as giving a ratio as a percentage.
- On two free T4 GPUs, the first question on a new PDF takes about 2 to 10 minutes. NOT FOUND can take 17, because it reads every candidate page first.
- Questions were drafted with an AI assistant, which also checked the answers to all 60 test questions against the pages. One of us then checked all 30 Edelweiss and Indel answers by hand and found no errors. The other 30 have had only the AI check.
- Hindi was tested with three questions only. No other Indian language was tested.
