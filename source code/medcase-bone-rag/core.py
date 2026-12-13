"""Small, dependency-free helpers shared by the Kaggle notebook and tests."""

import hashlib
import math
import re
from collections import Counter

DATASET_ID = "zou-lab/MedCaseReasoning"
DATASET_REVISION = "469a5365bc534b5b2b9cfbc52b2ef2a10f43a339"

# High-precision candidate rules, NOT validated clinical specialty labels.
# Deliberately excludes arthritis, tendon disorders and muscle-only conditions.
DISEASE = re.compile(
    r"\b(?:osteoporosis|osteopenia|osteomalacia|rickets|osteomyelitis|"
    r"osteonecrosis|osteopetrosis|osteopoikilosis|osteochondroma|osteochondromatosis|"
    r"osteosarcoma|osteoid osteoma|osteoblastoma|osteoma|chondroblastoma|"
    r"chondrosarcoma|enchondroma|enchondromatosis|osteochondritis dissecans|"
    r"fibrous dysplasia|cemento[- ]osseous dysplasia|ossifying fibroma|"
    r"osteogenesis imperfecta|hypophosphatasia|multiple myeloma|"
    r"ewing(?:'s|’s)? sarcoma|legg[- ]calv[eé][ -]perthes(?: disease)?|"
    r"paget(?:'s|’s)? disease of (?:the )?bone|"
    r"(?:aneurysmal|simple|unicameral) bone cyst|"
    r"(?:avascular|aseptic) necrosis|(?:stress |pathologic(?:al)? )?fractures?)\b",
    re.IGNORECASE,
)
ANATOMY = re.compile(
    r"\b(?:bone|bones|osseous|skeletal|vertebra\w*|fem\w*|tibi\w*|fibul\w*|"
    r"humer\w*|radius|radial|ulna\w*|pelvi\w*|sacrum|sacral|acetabul\w*|"
    r"calcane\w*|talus|talar|patell\w*|clavicl\w*|scapul\w*|rib|ribs|"
    r"mandib\w*|maxill\w*|skull|calvari\w*|phalan\w*|metatars\w*|metacarp\w*|"
    r"spine|spinal|jaw\w*|crani\w*|ilium|iliac|ischi\w*|stern\w*)\b",
    re.IGNORECASE,
)
AMBIGUOUS = re.compile(
    r"\b(?:giant cell tumou?r|chondromyxoid fibroma|hemangioma|haemangioma|"
    r"metasta\w*|langerhans cell histiocytosis|eosinophilic granuloma|"
    r"brown tumou?r|brodie(?:'s|’s)? abscess)\b", re.IGNORECASE,
)
DEVICE = re.compile(
    r"\b(?:fractur\w* (?:of (?:the )?)?(?:catheter|stent|lead|needle|implant|screw|wire)|"
    r"(?:catheter|stent|lead|needle|implant|screw|wire) fractures?)\b", re.IGNORECASE,
)


NON_BONE = re.compile(
    r"\b(?:extra[- ]?skeletal|extra[- ]?osseous|choroidal|"
    r"intradural extramedullary|tendon sheath|peripheral ossifying fibroma|"
    r"soft[- ]tissue (?:aneurysmal bone cyst|osteochondroma))\b", re.IGNORECASE,
)
ANIMAL = re.compile(r"\b(?:cats?|dogs?|canine|feline|horses?|equine|veterinary)\b", re.IGNORECASE)
SITE_DEPENDENT = re.compile(
    r"\b(?:ewing|chondrosarcoma|osteosarcoma|osteoma|ossifying fibroma|multiple myeloma)\b",
    re.IGNORECASE,
)


def bone_reason(row: dict) -> str:
    """Classify using final diagnosis; never use article-body incidental mentions."""
    diagnosis = str(row.get("final_diagnosis") or "")
    title = str(row.get("title") or "")
    label = diagnosis + " " + title
    if DEVICE.search(diagnosis) or NON_BONE.search(label) or ANIMAL.search(title):
        return ""
    match = DISEASE.search(diagnosis)
    if match:
        if SITE_DEPENDENT.search(diagnosis) and not ANATOMY.search(label):
            return ""
        return "diagnosis:" + match.group(0).lower()
    match = AMBIGUOUS.search(diagnosis)
    if match and ANATOMY.search(label):
        return "diagnosis+bone_site:" + match.group(0).lower()
    return ""


def case_id(row: dict) -> str:
    pmcid = str(row.get("pmcid") or "").strip()
    if pmcid:
        return pmcid
    value = str(row.get("case_prompt") or "")
    return "case-" + hashlib.sha256(value.encode()).hexdigest()[:16]


def unique_cases(rows):
    seen = set()
    result = []
    for row in rows:
        key = case_id(row)
        if key not in seen:
            seen.add(key)
            result.append(dict(row, case_id=key))
    return result


def token_windows(text: str, tokenizer, size: int = 360, overlap: int = 60):
    if not 0 <= overlap < size:
        raise ValueError("Require 0 <= overlap < size")
    tokens = tokenizer.encode(text, add_special_tokens=False)
    for start in range(0, len(tokens), size - overlap):
        yield tokenizer.decode(tokens[start:start + size], skip_special_tokens=True)
        if start + size >= len(tokens):
            break


def make_chunks(rows, tokenizer):
    """Compact case evidence; no synthetic diagnostic_reasoning in the index."""
    chunks = []
    for row in unique_cases(rows):
        prefix = f"Title: {row['title']}\nDiagnosis: {row['final_diagnosis']}\n"
        # Token budget includes metadata. Do not silently truncate all long chunks.
        prefix_ids = tokenizer.encode(prefix, add_special_tokens=False)[:100]
        prefix = tokenizer.decode(prefix_ids, skip_special_tokens=True)
        body = "Case presentation: " + str(row.get("case_prompt") or "")
        for i, part in enumerate(token_windows(body, tokenizer, size=360, overlap=60)):
            chunks.append({
                "chunk_id": f"{row['case_id']}:{i}", "case_id": row["case_id"],
                "title": row["title"], "diagnosis": row["final_diagnosis"],
                "url": row.get("article_link", ""), "text": prefix + "\n" + part,
            })
    return chunks


def rank_unique(scores, chunks, top_k=4):
    if not 1 <= top_k <= 10:
        raise ValueError("top_k must be 1..10")
    result, seen = [], set()
    for i in sorted(range(len(scores)), key=lambda i: float(scores[i]), reverse=True):
        chunk = chunks[i]
        if chunk["case_id"] not in seen:
            seen.add(chunk["case_id"])
            result.append(dict(chunk, score=float(scores[i])))
            if len(result) == top_k:
                break
    return result


def citation_audit(answer: str, sources: list) -> dict:
    cited = {int(x) for x in re.findall(r"\[(\d+)\]", answer)}
    valid = set(range(1, len(sources) + 1))
    return {"cited": sorted(cited), "invalid": sorted(cited - valid),
            "has_citation": bool(cited & valid)}


class BM25:
    """Lexical signal to distinguish similar disease names in dense retrieval."""

    STOP = frozenset([
        'a', 'an', 'the', 'of', 'in', 'on', 'for', 'to', 'and', 'or', 'is', 'are',
        'was', 'were', 'with', 'without', 'what', 'which', 'how', 'do', 'does', 'did',
        'can', 'could', 'would', 'should', 'these', 'those', 'case', 'cases', 'disease',
        'diseases', 'bone', 'bones', 'patient', 'patients', 'showing', 'show', 'signs',
        'evidence', 'diagnostic', 'source', 'sources', 'describe', 'described',
    ])

    @classmethod
    def tokens(cls, text):
        return [t for t in re.findall(r'[a-z][a-z0-9]+', text.lower()) if t not in cls.STOP]

    def __init__(self, texts):
        self.counts = [Counter(self.tokens(t)) for t in texts]
        self.lengths = [sum(c.values()) for c in self.counts]
        self.average = sum(self.lengths) / max(1, len(self.lengths)) or 1
        self.df = Counter(t for counts in self.counts for t in counts)

    def scores(self, query):
        result = []
        for counts, length in zip(self.counts, self.lengths):
            score = 0.0
            for term in set(self.tokens(query)):
                tf = counts[term]
                df = self.df[term]
                idf = math.log(1 + (len(self.counts) - df + .5) / (df + .5))
                score += idf * tf * 2.5 / (tf + 1.5 * (.25 + .75 * length / self.average))
            result.append(score)
        return result
