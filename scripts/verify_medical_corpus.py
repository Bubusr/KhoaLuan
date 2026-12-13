"""Verify every downloaded file, extracted text, and corpus record."""
import hashlib
import json
from collections import Counter
from pathlib import Path

from crawl_medical import load_jsonl

ROOT = Path(__file__).resolve().parents[1] / "data" / "medical_corpus"


def main():
    manifest = load_jsonl(ROOT / "manifest.jsonl")
    documents = load_jsonl(ROOT / "documents.jsonl")
    errors = []
    for record in manifest:
        for field, digest in (("raw_path", "sha256"), ("text_path", "text_sha256")):
            path = (ROOT / record[field]).resolve()
            if not path.is_relative_to(ROOT.resolve()) or not path.is_file():
                errors.append(f"Missing or unsafe path: {path}")
            elif hashlib.sha256(path.read_bytes()).hexdigest() != record[digest]:
                errors.append(f"Checksum mismatch: {path}")
        text = (ROOT / record["text_path"]).read_text(encoding="utf-8")
        if len(text) != record["text_chars"] or len(text) < 200:
            errors.append(f"Text length mismatch: {record['id']}")
        if any(s in record["title"].lower() for s in ("checking your browser", "captcha", "access denied")):
            errors.append(f"Challenge in corpus: {record['id']}")
        if record["format"] == "pdf" and not (ROOT / record["raw_path"]).read_bytes().startswith(b"%PDF-"):
            errors.append(f"Invalid PDF: {record['id']}")
    if len({d["text_sha256"] for d in documents}) != len(documents):
        errors.append("Duplicate text in documents.jsonl")
    for document in documents:
        if document["text"] != (ROOT / document["text_path"]).read_text(encoding="utf-8"):
            errors.append(f"Export text mismatch: {document['id']}")
    pending_path = ROOT / "ocr_pending.json"
    pending = json.loads(pending_path.read_text(encoding="utf-8")) if pending_path.exists() else []
    for record in pending:
        path = (ROOT / record["raw_path"]).resolve()
        if not path.is_relative_to(ROOT.resolve()) or not path.is_file():
            errors.append(f"Missing pending PDF: {path}")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"]:
            errors.append(f"Pending PDF checksum mismatch: {path}")
    report = {
        "passed": not errors,
        "downloaded_files": len(manifest),
        "unique_documents": len(documents),
        "sources": dict(Counter(d["source"] for d in documents)),
        "categories": dict(Counter(d["category"] for d in documents)),
        "pdf_documents": sum(d["format"] == "pdf" for d in documents),
        "pdf_pages": sum(d["page_count"] or 0 for d in documents),
        "empty_pdf_pages": sum(d["empty_pdf_pages"] or 0 for d in documents),
        "pdfs_pending_ocr": len(pending),
        "errors": errors,
    }
    (ROOT / "verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
