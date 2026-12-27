"""First step for long PDFs: rank every page of a document for a question, using the PDF text or OCR.
Weights were chosen on 46 FinanceBench questions that are not in our test set. b: body words, h: words in the page heading,
num: how number-heavy the page is. The glossary maps question wording to the wording printed in financial statements."""
import re,math
from collections import Counter
FILL=set("""a an the of for in on at to by from and or is was were are be been did do does has have had what which who when where how much many please
answer question following response give provide provided state respond address assume assuming perspective analyst analysts investor investment banker financial finance
adopting adopt approach asked using use used utilizing only primarily basing based base your judgment judgments information details detail shown show clearly plainly outlined
within stated drawing conclusions calculate compute extract need metric units unit usd million millions billion billions thousand round rounded decimal place places percent percents
best abilities ability equities public standpoint access document outside according agreement considering taking into account line items item formerly known as if then exact number possible
reasonable approximation we us you our it its this that these those with not explicitly directly year end fiscal fy per company companies company's about there any""".split())
GLOSS=[(r"capex|capital expenditures?|capital spending","purchases of property plant and equipment additions investing activities cash flows"),
(r"pp&?n?e|ppne","property plant and equipment net balance sheet"),
(r"\bar\b|receivables?","accounts receivable trade receivables net"),(r"cogs|cost of goods","cost of sales cost of revenue cost of products sold"),
(r"revenues?|net sales|top line","total net sales revenues income statement"),(r"operating income|ebit\b","operating income income from operations statement of income"),
(r"ebitda|d&a|depreciation","depreciation and amortization operating activities cash flows"),(r"net (income|profit|earnings)|profit margin","net income net earnings attributable statement of income"),
(r"working capital|current ratio|quick ratio","total current assets total current liabilities balance sheet"),(r"free cash flow|\bfcf\b","net cash provided by operating activities purchases of property cash flows"),
(r"inventor(y|ies)","inventories balance sheet cost of sales"),(r"dividends?","dividends paid financing activities"),(r"\bsg&?a\b","selling general and administrative"),(r"\br&d\b","research and development"),
(r"accounts payable|\bdpo\b","accounts payable current liabilities"),(r"income statement|statement of income|p&l|profit and loss|statement of operations|statement of earnings","consolidated statements of income operations earnings"),
(r"statement of financial position|balance sheet","consolidated balance sheets"),(r"cash ?flow","consolidated statements of cash flows")]
def tok(s):
    o=[]
    for w in re.findall(r"[a-z]+|\d+(?:\.\d+)?",s.lower().replace(",","")):
        if w.isalpha() and len(w)>4: w=re.sub(r"(ing|ed|es|s|e)$","",w)
        o.append(w)
    return o
FT={t for w in FILL for t in tok(w)}
def terms(q,gloss=True):
    low=q.lower(); base=[t for t in tok(low) if t not in FT and len(t)>1]; c=Counter({t:1.0 for t in base})
    for y in re.findall(r"fy ?(\d{4})|\b(20\d\d)\b",low):
        for z in y:
            if z: c[z]=1.0
    if gloss:
        for p,e in GLOSS:
            if re.search(p,low):
                for t in tok(e):
                    if t not in ("and","of"): c[t]=max(c[t],.7)
    return c
INDIC=re.compile(r"[\u0900-\u0dff]+")      # Devanagari and the other main Indian scripts
def indic(s): return INDIC.findall(s)
class Pages:
    def __init__(s,texts,head=350,tok=tok):
        s.b=[Counter(tok(t)) for t in texts]; s.h=[Counter(tok(t.strip()[:head])) for t in texts]; s.n=len(texts)
        s.L=[sum(c.values()) or 1 for c in s.b]; s.A=sum(s.L)/s.n
        s.num=[len(re.findall(r"\d[\d,]*\.?\d*",t))/(len(t.split())+20) for t in texts]
        df=Counter(w for c in s.b for w in c); s.idf={w:math.log(1+(s.n-v+.5)/(v+.5)) for w,v in df.items()}
        dh=Counter(w for c in s.h for w in c); s.ih={w:math.log(1+(s.n-v+.5)/(v+.5)) for w,v in dh.items()}
    def scores(s,c,wh=.5,wn=1.0,b=.5):
        sc=[]
        for i in range(s.n):
            x=sum(v*s.idf.get(w,0)*s.b[i][w]*2.2/(s.b[i][w]+1.2*(1-b+b*s.L[i]/s.A)) for w,v in c.items())
            y=sum(v*s.ih.get(w,0) for w,v in c.items() if s.h[i][w])
            sc.append((x+wh*y)*(1+wn*min(s.num[i],.6)))
        return sc
