"""Bounded, resumable local medical corpus downloader. No login or CAPTCHA bypass."""
from __future__ import annotations

import argparse
import concurrent.futures
import fnmatch
import hashlib
import io
import json
import re
import threading
import time
import urllib.robotparser
from collections import Counter, deque
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit

import pymupdf
import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1] / "data" / "medical_corpus"
UA = "MedicalCorpusDownloader/1.0 (user-directed local academic research)"
SEEDS = {
    "kcb": ["https://kcb.vn/upload/2005611/20210723//HDĐT-Cơ-Xương-Khớp.pdf"],
    "msd": ["https://www.msdmanuals.com/professional/health-topics", "https://www.msdmanuals.com/professional/musculoskeletal-and-connective-tissue-disorders", "https://www.msdmanuals.com/professional/injuries-poisoning"],
    "niams": ["https://www.niams.nih.gov/health-topics", "https://www.niams.nih.gov/health-topics/muscle-bone-diseases", "https://www.niams.nih.gov/health-topics/arthritis-and-rheumatic-diseases"],
    "medlineplus": ["https://medlineplus.gov/bonesjointsandmuscles.html"],
    "acr_imaging": ["https://acsearch.acr.org/docs/69432/Narrative/"],
    "acr_rheumatology": ["https://rheumatology.org/clinical-practice-guidelines"],
    "ncbi": ["https://www.ncbi.nlm.nih.gov/books/", "https://www.ncbi.nlm.nih.gov/books/NBK585744/", "https://www.ncbi.nlm.nih.gov/books/NBK441999/", "https://www.ncbi.nlm.nih.gov/books/NBK613072/", "https://www.ncbi.nlm.nih.gov/books/NBK482326/", "https://www.ncbi.nlm.nih.gov/books/NBK45504/", "https://www.ncbi.nlm.nih.gov/books/NBK547161/", "https://www.ncbi.nlm.nih.gov/books/NBK279027/"],
}
GENERAL = ["hypertension", "diabetes", "anemia", "infection", "fever", "pain", "nutrition", "obesity", "kidneydiseases", "heartdiseases", "asthma", "pneumonia", "firstaid", "vaccines", "bloodtests", "dehydration", "highbloodpressure", "cholesterol", "woundsandinjuries", "antibiotics", "drugreactions", "vitamins", "exerciseandphysicalfitness", "healthyaging", "mentalhealth", "stroke", "sepsis", "liverdiseases", "thyroiddiseases", "digestivediseases"]
MSK = re.compile(r"bone|joint|muscl|skelet|rheumat|arthrit|osteop|osteom|osteon|fractur|gout|spondyl|spine|spinal|back.pain|neck.pain|tendon|ligament|bursitis|lupus|scleroderma|sclerosis|vasculitis|rotator|carpal|scoliosis|ricket|paget|ankle|shoulder|knee|hip |elbow|wrist|sprain|strain|fibromyal|myositis|polymy|avascular", re.IGNORECASE)


def canonical(url: str) -> str:
    p = urlsplit(url)
    if p.scheme not in ("http", "https"):
        return ""
    return urlunsplit(("https", p.netloc.lower(), p.path or "/", p.query, ""))


def load_jsonl(path: Path) -> list[dict]:
    # str.splitlines also splits valid Unicode characters inside JSON strings.
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


class Crawler:
    def __init__(self, root: Path, delay: float):
        self.root, self.delay = root, delay
        self.lock = threading.RLock()
        self.host_locks: dict[str, threading.RLock] = {}
        self.last: dict[str, float] = {}
        self.robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self.rules: dict[str, list[str]] = {}
        self.records: dict[str, dict] = {}
        self.events: list[dict] = []
        self.root.mkdir(parents=True, exist_ok=True)
        manifest = self.root / "manifest.jsonl"
        if manifest.exists():
            for r in load_jsonl(manifest):
                self.records[r["url"]] = r

    def event(self, source: str, url: str, status: str, detail: str):
        e = {"source": source, "url": url, "status": status, "detail": detail, "time": datetime.now(UTC).isoformat()}
        with self.lock:
            self.events.append(e)
            with (self.root / "crawl_log.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")

    def get(self, url: str) -> requests.Response:
        host = urlsplit(url).netloc
        with self.lock:
            lock = self.host_locks.setdefault(host, threading.RLock())
        with lock:
            time.sleep(max(0, self.delay - (time.monotonic() - self.last.get(host, 0))))
            try:
                r = requests.get(url, headers={"User-Agent": UA}, timeout=(15, 50), allow_redirects=False)
                for _ in range(5):
                    if not r.is_redirect:
                        break
                    target = canonical(urljoin(r.url, r.headers["Location"]))
                    if not self.allowed(target):
                        raise ValueError("redirect disallowed by robots: " + target)
                    r = self.get(target)
                return r
            finally:
                self.last[host] = time.monotonic()

    def allowed(self, url: str) -> bool:
        host = urlsplit(url).netloc
        with self.lock:
            if host not in self.robots:
                u = f"https://{host}/robots.txt"
                # Mark before fetching to break redirect recursion.
                self.robots[host] = None
                try:
                    r = self.get(u)
                    folder = self.root / "robots"
                    folder.mkdir(exist_ok=True)
                    (folder / (host + ".txt")).write_text(r.text, encoding="utf-8")
                    if r.status_code == 200:
                        parser = urllib.robotparser.RobotFileParser(u)
                        parser.parse(r.text.splitlines())
                        self.robots[host] = parser
                        # robotparser lacks wildcard support. Supplement wildcard disallows.
                        active = False
                        patterns = []
                        for line in r.text.splitlines():
                            key, _, val = line.split("#", 1)[0].partition(":")
                            key, val = key.strip().lower(), val.strip()
                            if key == "user-agent":
                                active = val == "*"
                            elif active and key == "disallow" and "*" in val:
                                patterns.append(val)
                        self.rules[host] = patterns
                    elif r.status_code not in (404, 410):
                        raise ValueError(f"robots unavailable: HTTP {r.status_code}")
                except Exception as exc:  # noqa: BLE001 - fail closed and record network/parser errors
                    parser = urllib.robotparser.RobotFileParser()
                    parser.parse(["User-agent: *", "Disallow: /"])
                    self.robots[host] = parser
                    self.event("robots", u, "error", str(exc))
            host_parser = self.robots[host]
            path = urlsplit(url).path
            if any(fnmatch.fnmatch(path, p.rstrip("$") + ("" if p.endswith("$") else "*")) for p in self.rules.get(host, [])):
                return False
            return host_parser is None or host_parser.can_fetch(UA, url)

    def fetch(self, source: str, url: str, category: str, depth: int) -> tuple[list[tuple[str, str]], str]:
        url = canonical(url)
        old = self.records.get(url)
        if old and (self.root / old["raw_path"]).exists() and (self.root / old["text_path"]).exists():
            if old["format"] == "pdf":
                return [], "cached"
            soup = BeautifulSoup((self.root / old["raw_path"]).read_bytes(), "html.parser")
            return self.links(soup, old.get("final_url", url)), "cached"
        if not self.allowed(url):
            self.event(source, url, "robots_disallowed", "robots.txt disallows this path")
            return [], "blocked"
        try:
            r = self.get(url)
            if r.status_code != 200:
                self.event(source, url, "http_error", f"HTTP {r.status_code}")
                return [], "blocked" if r.status_code in (401, 403, 429) else "error"
            raw = r.content
            pdf = raw.startswith(b"%PDF-")
            if not pdf and "html" not in r.headers.get("Content-Type", "").lower():
                raise ValueError("Unexpected content type: " + r.headers.get("Content-Type", ""))
            pages, links, tables = [], [], []
            if pdf:
                reader = PdfReader(io.BytesIO(raw))
                with pymupdf.open(stream=raw, filetype="pdf") as document:
                    pages = [page.get_text(sort=True) for page in document]
                text = "\n\n".join(f"[Page {i+1}]\n{p}" for i, p in enumerate(pages))
                title = str(reader.metadata.title if reader.metadata and reader.metadata.title else urlsplit(url).path.split("/")[-1])
                lang = "vi" if source == "kcb" else "en"
            else:
                soup = BeautifulSoup(raw, "html.parser")
                title = soup.title.get_text(" ", strip=True) if soup.title else url
                if any(t in title.lower() for t in ("checking your browser", "access denied", "just a moment", "captcha", "page not found")):
                    self.event(source, url, "challenge", title)
                    return [], "blocked"
                lang = str(soup.html.get("lang", "en")) if soup.html else "en"
                links = self.links(soup, r.url)
                body = soup.select_one("#NBK-content, .chapter, #topic") or soup.select_one("article") or soup.select_one("main, [role='main']") or soup.body or soup
                for node in body.select("script,style,noscript,header,footer,form,button,svg,iframe"):
                    node.decompose()
                # Preserve tables as row/cell arrays for guideline rating tables.
                for table in body.select("table"):
                    tables.append([[cell.get_text(" ", strip=True) for cell in row.select("th,td")] for row in table.select("tr")])
                text = body.get_text("\n", strip=True)
            text = re.sub(r"\n{3,}", "\n\n", text).strip()
            if len(text) < 200:
                raise ValueError("Insufficient extracted text (<200 characters)")
            ident = hashlib.sha256(url.encode()).hexdigest()[:20]
            folder = self.root / source
            folder.mkdir(exist_ok=True)
            raw_path = folder / (ident + (".pdf" if pdf else ".html"))
            text_path = folder / (ident + ".txt")
            raw_path.write_bytes(raw)
            text_path.write_bytes(text.encode("utf-8"))
            record = {"id": ident, "source": source, "url": url, "final_url": r.url, "title": title, "language": lang, "category": category,
                          "retrieved_at": datetime.now(UTC).isoformat(), "format": "pdf" if pdf else "html", "depth": depth,
                          "sha256": hashlib.sha256(raw).hexdigest(), "text_sha256": hashlib.sha256(text.encode()).hexdigest(), "bytes": len(raw), "text_chars": len(text),
                          "raw_path": raw_path.relative_to(self.root).as_posix(), "text_path": text_path.relative_to(self.root).as_posix(),
                          "page_count": len(pages) if pdf else None, "empty_pdf_pages": sum(not p.strip() for p in pages) if pdf else None,
                          "tables": tables, "license_status": "Not inferred; consult original source before reuse/training/redistribution",
                          "publication_date_status": "Not verified; retrieval date is not publication/update date"}
            with self.lock:
                self.records[url] = record
                with (self.root / "manifest.jsonl").open("a", encoding="utf-8") as f:
                    f.write(json.dumps(record, ensure_ascii=False) + "\n")
            self.event(source, url, "saved", f"{len(raw)} bytes; {len(text)} text chars")
            return links, "saved"
        except Exception as exc:  # noqa: BLE001 - isolate corrupt documents and log full error
            self.event(source, url, "error", f"{type(exc).__name__}: {exc}")
            return [], "error"

    @staticmethod
    def links(soup: BeautifulSoup, url: str) -> list[tuple[str, str]]:
        found = []
        for a in soup.select("a[href]"):
            target = canonical(urljoin(url, str(a["href"])))
            if target:
                found.append((target, a.get_text(" ", strip=True)))
        return list(dict.fromkeys(found))

    def in_scope(self, source: str, url: str, label: str, depth: int) -> bool:
        p = urlsplit(url)
        if p.query and not (source == "acr_imaging" and p.path == "/list/TopicNarrativePdf"):
            return False
        if source == "msd":
            return p.netloc == "www.msdmanuals.com" and any(p.path.startswith("/professional/" + prefix) for prefix in ("musculoskeletal-and-connective-tissue-disorders", "injuries-poisoning/fractures", "injuries-poisoning/dislocations", "injuries-poisoning/sprains-and-other-soft-tissue-injuries")) and not any(k in p.path for k in ("/multimedia/", "/table/", "/video/"))
        if source == "niams":
            return p.netloc == "www.niams.nih.gov" and p.path.startswith("/health-topics/") and bool(MSK.search(p.path + " " + label))
        if source == "medlineplus":
            return depth == 1 and p.netloc == "medlineplus.gov" and bool(re.fullmatch(r"/[a-z0-9]+\.html", p.path)) and p.path not in ("/healthtopics.html", "/sitemap.html", "/aboutmedlineplus.html")
        if source == "acr_rheumatology":
            return (p.netloc in ("rheumatology.org", "www.rheumatology.org") and "guideline" in p.path and "clinical-practice-guidelines" not in p.path) or (p.netloc == "assets.contentstack.io" and ".pdf" in p.path.lower() and depth <= 2)
        if source == "acr_imaging":
            return p.netloc == "acsearch.acr.org" and ("/Narrative" in p.path or p.path == "/list/TopicNarrativePdf")
        return False

    def crawl_source(self, source: str, limit: int):
        queue = deque((u, 0, "musculoskeletal" if source != "ncbi" else "index") for u in SEEDS[source])
        if source == "medlineplus":
            queue.extend((f"https://medlineplus.gov/{t}.html", 0, "general_medicine") for t in GENERAL)
            extra = Path(__file__).with_name("medical_general_urls.json")
            if extra.exists():
                queue.extend((u, 0, "general_medicine") for u in json.loads(extra.read_text(encoding="utf-8")))
        seen, count, consecutive_blocked = set(), 0, 0
        while queue and count < limit:
            url, depth, category = queue.popleft()
            url = canonical(url)
            if url in seen:
                continue
            seen.add(url)
            if source == "ncbi" and any(x in url for x in ("NBK547161", "NBK279027")):
                category = "general_medicine"
            links, status = self.fetch(source, url, category, depth)
            count += status in ("saved", "cached")
            consecutive_blocked = consecutive_blocked + 1 if status == "blocked" else 0
            if consecutive_blocked >= 3:
                self.event(source, url, "source_stopped", "Three consecutive access blocks; no bypass attempted")
                break
            if depth < 2 and category != "general_medicine":
                for child, label in links:
                    if child not in seen and self.in_scope(source, child, label, depth + 1):
                        queue.append((child, depth + 1, "musculoskeletal"))
        print(f"{source}: {count} documents; {len(queue)} remaining URLs", flush=True)

    def export(self):
        counts = Counter()
        hashes = set()
        with (self.root / "documents.jsonl").open("w", encoding="utf-8") as docs:
            for r in sorted(self.records.values(), key=lambda x: (x["source"], x["url"])):
                text = (self.root / r["text_path"]).read_text(encoding="utf-8")
                if r["text_sha256"] in hashes:
                    continue
                hashes.add(r["text_sha256"])
                docs.write(json.dumps({**r, "text": text}, ensure_ascii=False) + "\n")
                counts[r["source"]] += 1
        log_path = self.root / "crawl_log.jsonl"
        all_events = load_jsonl(log_path) if log_path.exists() else []
        latest_errors = {}
        for event in all_events:
            if event["status"] in ("error", "http_error", "challenge", "robots_disallowed") and event["url"] not in self.records:
                latest_errors[event["url"]] = event
        (self.root / "crawl_failures.json").write_text(json.dumps(list(latest_errors.values()), ensure_ascii=False, indent=2), encoding="utf-8")
        summary = {"documents": len(hashes), "sources": dict(counts), "categories": dict(Counter(r["category"] for r in self.records.values())),
                       "raw_bytes": sum(r["bytes"] for r in self.records.values()), "text_characters": sum(r["text_chars"] for r in self.records.values()),
                       "sources_without_documents": sorted(set(SEEDS) - set(counts)), "unresolved_urls": len(latest_errors),
                       "events_this_run": dict(Counter(e["status"] for e in self.events)), "generated_at": datetime.now(UTC).isoformat()}
        (self.root / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT)
    parser.add_argument("--delay", type=float, default=0.8)
    parser.add_argument("--limit", type=int, default=350, help="Maximum successfully saved documents per source")
    parser.add_argument("--sources", nargs="+", choices=list(SEEDS), default=list(SEEDS))
    args = parser.parse_args()
    crawler = Crawler(args.output, args.delay)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [pool.submit(crawler.crawl_source, s, args.limit) for s in args.sources]
        for job in concurrent.futures.as_completed(jobs):
            job.result()
    crawler.export()


if __name__ == "__main__":
    main()
