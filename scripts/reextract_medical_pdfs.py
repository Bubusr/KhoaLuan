"""Improve PDF Unicode extraction with MuPDF; preserve original PDFs."""
import hashlib
import json
import re

import pymupdf
from crawl_medical import ROOT, Crawler


def main():
    crawler = Crawler(ROOT, 0.8)
    for record in crawler.records.values():
        if record["format"] != "pdf":
            # Normalize Windows CRLF to LF so file hashes match exported text.
            text = (ROOT / record["text_path"]).read_text(encoding="utf-8")
            (ROOT / record["text_path"]).write_bytes(text.encode("utf-8"))
            record.update(text_chars=len(text), text_sha256=hashlib.sha256(text.encode()).hexdigest())
            continue
        with pymupdf.open(ROOT / record["raw_path"]) as document:
            pages = [page.get_text(sort=True) for page in document]
        text = "\n\n".join(f"[Page {i + 1}]\n{page}" for i, page in enumerate(pages))
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        if len(text) < 200:
            raise ValueError(f"PDF needs OCR: {record['url']}")
        (ROOT / record["text_path"]).write_bytes(text.encode("utf-8"))
        record.update(text_chars=len(text), text_sha256=hashlib.sha256(text.encode()).hexdigest(),
                      empty_pdf_pages=sum(not page.strip() for page in pages), extraction_engine="pymupdf")
    manifest = ROOT / "manifest.jsonl"
    manifest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in crawler.records.values()), encoding="utf-8")
    crawler.export()


if __name__ == "__main__":
    main()
