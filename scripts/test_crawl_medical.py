"""Regression checks for crawl boundaries and exclusion of access challenges."""
import hashlib
import json
from unittest.mock import patch

import requests
from crawl_medical import Crawler, canonical, load_jsonl


def test_normalization():
    assert canonical("https://MEDLINEPLUS.gov/arthritis.html#treatment") == "https://medlineplus.gov/arthritis.html"
    assert canonical("javascript:void(0)") == ""
    assert canonical("mailto:someone@example.com") == ""


def test_scope(tmp_path):
    crawler = Crawler(tmp_path, 0)
    assert crawler.in_scope("medlineplus", "https://medlineplus.gov/arthritis.html", "Arthritis", 1)
    assert not crawler.in_scope("medlineplus", "https://example.com/arthritis.html", "Arthritis", 1)
    assert not crawler.in_scope("medlineplus", "https://medlineplus.gov/arthritis.html?x=1", "Arthritis", 1)
    assert not crawler.in_scope("medlineplus", "https://medlineplus.gov/arthritis.html", "Arthritis", 2)
    assert not crawler.in_scope("msd", "https://www.msdmanuals.com/professional/cardiovascular-disorders", "", 1)


def test_captcha_not_saved(tmp_path):
    crawler = Crawler(tmp_path, 0)
    response = requests.Response()
    response.status_code = 200
    response.url = "https://www.ncbi.nlm.nih.gov/books/"
    response.headers["Content-Type"] = "text/html"
    response._content = b"<html><title>Checking your browser - reCAPTCHA</title><body>Wait</body></html>"
    with patch.object(crawler, "allowed", return_value=True), patch.object(crawler, "get", return_value=response):
        links, status = crawler.fetch("ncbi", response.url, "index", 0)
    assert status == "blocked"
    assert links == []
    assert not crawler.records
    assert not (tmp_path / "manifest.jsonl").exists()


def test_saved_text_hash_matches_file_and_cache(tmp_path):
    crawler = Crawler(tmp_path, 0)
    response = requests.Response()
    response.status_code = 200
    response.url = "https://medlineplus.gov/arthritis.html"
    response.headers["Content-Type"] = "text/html"
    response._content = ("<html lang='vi'><title>Arthritis</title><article><h1>Khớp</h1><p>" + "Nội dung bệnh học. " * 30 + "</p></article></html>").encode()
    with patch.object(crawler, "allowed", return_value=True), patch.object(crawler, "get", return_value=response):
        _, status = crawler.fetch("medlineplus", response.url, "musculoskeletal", 0)
    assert status == "saved"
    record = crawler.records[response.url]
    assert hashlib.sha256((tmp_path / record["text_path"]).read_bytes()).hexdigest() == record["text_sha256"]
    with patch.object(crawler, "get", side_effect=AssertionError("Cache must not request network")):
        _, status = crawler.fetch("medlineplus", response.url, "musculoskeletal", 0)
    assert status == "cached"


def test_jsonl_preserves_unicode_line_separators(tmp_path):
    path = tmp_path / "documents.jsonl"
    records = [{"text": "Clinical\u2028text\u0085continues"}, {"text": "Next document"}]
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    assert load_jsonl(path) == records
