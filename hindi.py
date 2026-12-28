"""Questions in Hindi about documents that may be in English. A glossary turns finance and government terms into the words printed in
the documents, and a small multilingual model (multilingual-e5-small) ranks pages by meaning, in any Indian language."""
import re
GLOSSARY = """डिबेंचर ट्रस्टी|debenture trustee;ट्रस्टी|trustee;न्यासी|trustee;रजिस्ट्रार|registrar;लीड मैनेजर|lead manager;प्रमुख प्रबंधक|lead manager;कूपन दर|coupon rate;कूपन|coupon;ब्याज दर|interest rate coupon
ब्याज|interest;प्रभावी प्रतिफल|effective yield;यील्ड|yield;प्रतिफल|yield;परिपक्वता राशि|maturity amount;परिपक्वता|maturity;मोचन|redemption;क्रेडिट रेटिंग|credit rating;रेटिंग|rating;अंकित मूल्य|face value
न्यूनतम आवेदन|minimum application;निर्गम|issue;इश्यू|issue;खुल|open;बंद|close;आकार|size;डिबेंचर|debenture NCD;एनसीडी|NCD;प्रॉस्पेक्टस|prospectus;स्टॉक एक्सचेंज|stock exchange;विधिक सलाहकार|legal advisor counsel;कानूनी सलाहकार|legal advisor counsel
लेखा परीक्षक|auditor;ऑडिटर|auditor;कुल संपत्ति|total assets;कुल परिसंपत्ति|total assets;संपत्ति|assets;कुल देनदारि|total liabilities;देनदारि|liabilities;तुलन पत्र|balance sheet;बैलेंस शीट|balance sheet;लाभ और हानि|profit and loss;लाभ एवं हानि|profit and loss
शुद्ध लाभ|net profit;कर पूर्व लाभ|profit before tax;लाभ|profit;हानि|loss;वित्त लागत|finance costs;कुल आय|total income;राजस्व|revenue;आय|income;व्यय|expenses;खर्च|expenses;नकदी प्रवाह|cash flows;प्रति शेयर आय|earnings per share;परिचालन मार्जिन|operating margin
समेकित|consolidated;स्टैंडअलोन|standalone;एकल|standalone;कर्मचारि|employees;महंगाई भत्त|dearness allowance;मकान किराया भत्त|house rent allowance;मूल वेतन|basic pay;टिप्पण|noting;पत्राचार|correspondence;भर्ती|recruitment;लक्ष्य|target;पुरस्कार|prize award
नराकास|TOLIC town official language implementation committee;नगर राजभाषा कार्यान्वयन समिति|TOLIC;राजभाषा विभाग|department of official language;परिपत्र|circular;अधिसूचना|notification;शुल्क|charge fee;प्रभार|charges;न्यूनतम|minimum;अधिकतम|maximum
पूंजी पर्याप्तता|capital adequacy;शाखा|branch;पंजीकृत कार्यालय|registered office;हस्ताक्षर|signed;दिनांक|date;तारीख|date;तिथि|date;वार्षिक|annual;मासिक|monthly;तिमाही|quarter ended;छमाही|half year ended;संचयी|cumulative;महीने|months;माह|months;दिन|days
समाप्त वर्ष|year ended;वित्त वर्ष|financial year;वित्तीय वर्ष|financial year;साल|years;वर्ष|years;प्रतिशत|percent;रुपये|rupees;करोड़|crore;लाख|lakh;मिलियन|million;कौन सा|which;कौन सी|which;किस कंपनी|which company;किस|which;पहले|first;बाद में|later;अधिक|higher;ज्यादा|higher;कम|lower;बड़ा|larger;छोटा|smaller
जनवरी|January;फरवरी|February;मार्च|March;अप्रैल|April;मई|May;जून|June;जुलाई|July;अगस्त|August;सितंबर|September;अक्टूबर|October;नवंबर|November;दिसंबर|December"""
PAIRS = sorted((tuple(x.split("|")) for x in re.split(r"[;\n]", GLOSSARY.replace("ड़", "ड़").replace("ढ़", "ढ़"))), key=lambda x: -len(x[0]))
DEVANAGARI = re.compile(r"[\u0900-\u097f]+")

def english(q):
    """The question with every glossary term in English and other Hindi words dropped. Latin words, names and numbers stay."""
    q = q.translate(str.maketrans("०१२३४५६७८९", "0123456789")).replace("ड़", "ड़").replace("ढ़", "ढ़")
    for hi, en in PAIRS: q = re.sub(r"(?<![\u0900-\u097f])" + re.escape(hi) + r"[\u0900-\u097f]*", f" {en} ", q)
    return re.sub(r"\s+", " ", DEVANAGARI.sub(" ", q)).strip()

class Meaning:
    """Scores pages by meaning, across languages. Loaded only when a question is not in English."""
    NAME = "intfloat/multilingual-e5-small"
    def __init__(self, device=None):
        import torch
        from transformers import AutoModel, AutoTokenizer
        self.torch, self.dev = torch, device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.tok, self.m, self.saved = AutoTokenizer.from_pretrained(self.NAME), AutoModel.from_pretrained(self.NAME).eval().to(self.dev), {}
    def embed(self, texts):
        out = []
        with self.torch.inference_mode():
            for i in range(0, len(texts), 64):
                x = self.tok(texts[i:i + 64], padding=True, truncation=True, max_length=512, return_tensors="pt").to(self.dev)
                h, a = self.m(**x).last_hidden_state, x["attention_mask"].unsqueeze(-1)
                out.append(self.torch.nn.functional.normalize((h * a).sum(1) / a.sum(1), dim=1).float().cpu())
        return self.torch.cat(out)
    def scores(self, q, name, texts):
        """Best piece of each page against the question."""
        if name not in self.saved:
            parts = [(i, t[a:a + 1200]) for i, t in enumerate(texts) for a in range(0, max(min(len(t), 9600), 1), 1000)]
            self.saved[name] = [i for i, _ in parts], self.embed(["passage: " + p for _, p in parts])
        where, v = self.saved[name]
        s, best = (v @ self.embed(["query: " + q])[0]).tolist(), [-1.0] * len(texts)
        for i, x in zip(where, s): best[i] = max(best[i], x)
        return best
