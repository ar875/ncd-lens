# NCD-Lens: reading debenture prospectuses twice
Track 2, Read, then retrieve

## The problem
Someone comparing public NCD issues has to open several prospectuses, many of them 200 to 1,000 pages long. The coupon sits in a wide table, the trustee and dates in 4-6 point print on the cover, and the company's accounts and rating letter are often scans with no text inside. Software that copies text from the PDF jumbles the table columns and cannot see the scans. A wrong coupon is worse than no answer.

## What I built
NCD-Lens answers questions across prospectuses, in English or Hindi, and names the page. Patram 1.5 looks at every page used in an answer.

1. **Find.** Every page is ranked for the question using its text, or Tesseract where it has none. For company accounts, the statement's heading is matched too: which statement, which year, standalone or consolidated. Hindi questions use a finance word list and a multilingual search.
2. **Read.** Patram turns the chosen page images into Markdown. Covers are also read as three zoomed strips.
3. **Match tables.** For coupons and yields, code picks the cell from the table Patram read, by length and interest type.
4. **Look again.** Patram answers from its reading and from the page image. Agreement is accepted, disagreement triggers a yes/no check, and each answer is labelled.
5. **Compare.** A question about several issuers is split into one per issuer. Code compares the dates and amounts.

## The final test
45 questions on three prospectuses it had never been run on: KLM Axiva, Kosamattam and Chemmanur, 2,120 pages, all searched. The code was locked first, with its file hashes checked at the start, and the test was run once.

| 45 questions, three unseen prospectuses | Right | Wrong |
|---|---|---|
| PDF text + Tesseract on scans | 27 (60%) | 11 (24%) |
| **NCD-Lens** | **39 (87%)** | **2 (4%)** |

NCD-Lens alone was right on 12 questions and the baseline alone on none (exact McNemar p = 0.0005). With 45 questions, the 95% range is about 74% to 94%. The biggest gain was on company accounts, many of them scanned: 11 of 12, against 5. All six Hindi questions were right, but the baseline got those too.

## Earlier tests
These were run before the last changes (statement headings and Hindi search), and are kept as first recorded.

- **60 questions on four other unseen prospectuses:** 80% right and 7% wrong, against 55% and 23% (p = 0.0003). It missed all four figures deep in scanned accounts on the second half, which is why I built the statement step. Without the last changes it scores 35, not 39, on the final test. That gap is too small to be sure of.
- **20 comparisons across ten PDFs (3,733 pages):** the right issuer in all 20, against 15.
- **FinanceBench, a public benchmark:** 17 of 29 single-number questions, against 15 for text methods. That gap is not significant. These US filings have clean text and almost no scans, so the image adds little. The final code scores the same.
- **Five public PDFs that are not prospectuses:** 26 of 27, against 20. This is a check, not a blind test, because I used these PDFs to fix faults.

## What I learned
- **Patram earns its place on scans, wide tables and tiny print,** not on clean text.
- **Neither reading is enough alone.** The page image caught values the first reading put in the wrong column. The first reading caught values the second look missed.
- **Zoom matters.** On one cover, reading the whole page named the wrong registrar. Zooming in got it right.
- **Finding the page is now the main problem.** In 4 of the 6 misses on the final test, it never reached the right page. It said NOT FOUND.

## Limits
- Coupon tables: 7 of 10 on the final test. All three misses were pages it did not find.
- It can pick the wrong one of two similar things: it named an auditor as legal adviser, and gave a total from a note instead of the balance sheet.
- One character can matter. In an earlier test it read the rating "IND A-" as "IND A", and both readings agreed.
- Calculations: 5 of 13 on FinanceBench, with errors such as giving a ratio as a percentage.
- Speed: on two free T4 GPUs, usually about 1.5 minutes a question, and up to 15 minutes before saying NOT FOUND.
- The test sets are small. Questions and answer keys were drafted with an AI assistant. I checked all 30 Edelweiss and Indel answers by hand and found no errors. My hand check of the final 45 is not finished yet.
- Hindi is the only Indian language tested.
