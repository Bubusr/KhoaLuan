"""Full-admission retrospective diagnosis, with explicit paper-reproduction gaps."""
import argparse
import csv
import hashlib
import json
import random
import sqlite3
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from data import ROOT, label_catalog, read_records, require_disjoint
from prepare_mimic import chunks, clean_note

VARIABLES = {"Diastolic blood pressure", "Fraction inspired oxygen", "Glucose", "Heart Rate",
             "Height", "Mean blood pressure", "Oxygen saturation", "Respiratory rate",
             "Systolic blood pressure", "Temperature", "Weight", "pH"}


def stopwords() -> set[str]:
    with (ROOT / "upstream" / "stopwods.csv").open(encoding="utf-8") as f:
        return {row[0].lower() for row in csv.reader(f) if row}


def paper_text(text: str, stops: set[str]) -> str:
    import re
    return " ".join(w for w in re.findall(r"[a-z]+", clean_note(text).lower()) if w not in stops)


def prepare_full(root: Path, output: Path, seed: int = 2019, include_charts: bool = True,
                 audit_train_cases: int | None = None, reference_manifest: dict | None = None):
    if (audit_train_cases is None) != (reference_manifest is None):
        raise ValueError("Audit requires both case count and original training manifest")
    if audit_train_cases is not None and audit_train_cases < 1:
        raise ValueError("Positive audit case count required")
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(output)
    output.mkdir(parents=True, exist_ok=True)
    names, _, targets, _ = label_catalog()
    labels: dict[str, set[str]] = defaultdict(set)
    for table, filename in (("DIAGNOSES_ICD", "label_ccs_icd_d.json"),
                            ("PROCEDURES_ICD", "label_ccs_icd_p.json")):
        reverse = {v: k for k, v in json.loads((ROOT / "upstream" / filename).read_text()).items()}
        for frame in chunks(root, table, ["HADM_ID", "ICD9_CODE"]):
            for hadm, code in frame.itertuples(index=False, name=None):
                name = reverse.get(code.replace(".", ""))
                if name:
                    labels[hadm].add(name)
    split_path = ROOT / "resources" / "testset.csv"
    published = pd.read_csv(split_path, names=["subject", "is_test"], dtype=str)
    split_flags = dict(zip(published.subject, published.is_test))
    admissions = pd.concat(chunks(root, "ADMISSIONS", ["SUBJECT_ID", "HADM_ID", "ADMITTIME", "DISCHTIME"]),
                           ignore_index=True)
    admissions = admissions[admissions.HADM_ID.isin(labels) & admissions.SUBJECT_ID.isin(split_flags)]
    assert not admissions.HADM_ID.duplicated().any()
    candidate_ids = set(admissions.HADM_ID)
    db = sqlite3.connect(output / "working.sqlite")
    db.execute("PRAGMA journal_mode=OFF")
    db.execute("PRAGMA synchronous=OFF")
    db.execute("CREATE TABLE notes (hadm TEXT, timestamp TEXT, priority INTEGER, text TEXT)")
    stops = stopwords()
    for frame in chunks(root, "NOTEEVENTS", ["HADM_ID", "CHARTDATE", "CHARTTIME", "CATEGORY", "ISERROR", "TEXT"], 10_000):
        frame = frame[frame.HADM_ID.isin(candidate_ids) & (frame.ISERROR != "1")]
        rows = []
        for r in frame.itertuples(index=False):
            text = paper_text(r.TEXT, stops)
            if text:
                priority = 0 if "discharge" in r.CATEGORY.lower() else 1
                rows.append((r.HADM_ID, r.CHARTTIME or r.CHARTDATE, priority, text))
        db.executemany("INSERT INTO notes VALUES (?,?,?,?)", rows)
        db.commit()
    db.execute("CREATE INDEX note_admission ON notes(hadm, priority, timestamp)")
    with_notes = {r[0] for r in db.execute("SELECT DISTINCT hadm FROM notes")}
    admissions = admissions[admissions.HADM_ID.isin(with_notes)]
    candidate_ids = set(admissions.HADM_ID)
    train_subjects = sorted({s for s in admissions.SUBJECT_ID if split_flags[s] == "0"})
    random.Random(seed).shuffle(train_subjects)
    n_validation = max(1, int(len(train_subjects) * .1))
    validation_subjects = set(train_subjects[:n_validation])
    admission_subject = dict(zip(admissions.HADM_ID, admissions.SUBJECT_ID))
    split = {h: "test" if split_flags[s] == "1" else "validation" if s in validation_subjects else "train"
             for h, s in admission_subject.items()}
    print("Full cohort", len(admissions), "admissions", len(set(admissions.SUBJECT_ID)), "patients", flush=True)
    original_counts = {s: sum(v == s for v in split.values()) for s in ("train", "validation", "test")}
    if reference_manifest is not None:
        for name, path in (("split_sha256", split_path),
                           ("mapping_sha256", ROOT / "resources" / "itemid_to_variable_map.csv")):
            if hashlib.sha256(path.read_bytes()).hexdigest() != reference_manifest[name]:
                raise ValueError(f"Audit resource differs from original run: {name}")
        if original_counts != {s: c["admissions"] for s, c in reference_manifest["counts"].items()}:
            raise ValueError("Reconstructed cohort counts differ from original run")
        selected_ids = sorted(h for h, s in split.items() if s == "train")[:audit_train_cases]
        candidate_ids = set(selected_ids)
        admission_subject = {h: admission_subject[h] for h in selected_ids}
        print(f"AUDIT: {len(selected_ids)} original training admissions; frozen original thresholds", flush=True)
    events: dict[str, set[str]] = defaultdict(set)
    dictionary = pd.concat(chunks(root, "D_ITEMS", ["ITEMID", "LABEL"]), ignore_index=True)
    event_names = dict(zip(dictionary.ITEMID, dictionary.LABEL))
    for table in ("INPUTEVENTS_CV", "INPUTEVENTS_MV"):
        columns = ["HADM_ID", "ITEMID", "AMOUNT"]
        if table.endswith("MV"):
            columns.append("STATUSDESCRIPTION")
        for frame in chunks(root, table, columns):
            frame = frame[frame.HADM_ID.isin(candidate_ids)]
            if table.endswith("MV"):
                frame = frame[~frame.STATUSDESCRIPTION.str.lower().isin(["rewritten", "cancelled"])]
            frame = frame[pd.to_numeric(frame.AMOUNT, errors="coerce") > 0]
            for h, item in frame[["HADM_ID", "ITEMID"]].itertuples(index=False, name=None):
                name = paper_text(event_names.get(item, ""), stops)
                if name:
                    events[h].add(name)
    mapping = pd.read_csv(ROOT / "resources" / "itemid_to_variable_map.csv", dtype=str).fillna("")
    mapping = mapping[mapping.LEVEL2.isin(VARIABLES) & (mapping.STATUS == "ready")]
    db.execute("CREATE TABLE readings (hadm TEXT, feature TEXT, value REAL, is_train INTEGER)")
    feature_names = {}
    for table in (("LABEVENTS", "CHARTEVENTS") if include_charts else ("LABEVENTS",)):
        selected = mapping[mapping.LINKSTO.str.lower() == table.lower()]
        item_names = dict(zip(selected.ITEMID, selected.LEVEL2))
        columns = ["HADM_ID", "ITEMID", "VALUENUM", "VALUEUOM"]
        if table == "CHARTEVENTS":
            columns.append("ERROR")
        for frame in chunks(root, table, columns, 200_000):
            frame = frame[frame.HADM_ID.isin(candidate_ids) & frame.ITEMID.isin(item_names)].copy()
            if table == "CHARTEVENTS":
                frame = frame[frame.ERROR != "1"]
            frame["NUMBER"] = pd.to_numeric(frame.VALUENUM, errors="coerce")
            frame = frame[np.isfinite(frame.NUMBER)]
            numeric_rows = []
            for h, item, unit, value in frame[["HADM_ID", "ITEMID", "VALUEUOM", "NUMBER"]].itertuples(index=False, name=None):
                feature = json.dumps([table, item, unit])
                feature_names[feature] = item_names[item].lower()
                numeric_rows.append((h, feature, float(value), int(split[h] == "train")))
            db.executemany("INSERT INTO readings VALUES (?,?,?,?)", numeric_rows)
            db.commit()
    db.execute("CREATE INDEX reading_feature ON readings(feature, is_train)")
    db.commit()
    summaries: dict[str, set[str]] = defaultdict(set)
    thresholds = []
    reference_thresholds = ({json.dumps(t["feature"]): t for t in reference_manifest["lab_thresholds"]}
                            if reference_manifest is not None else None)
    for feature, name in sorted(feature_names.items()):
        if reference_thresholds is not None:
            if feature not in reference_thresholds:
                continue
            threshold = reference_thresholds[feature]
            lower, upper = threshold["lower"], threshold["upper"]
            thresholds.append(threshold)
        else:
            values = np.fromiter((r[0] for r in db.execute(
                "SELECT value FROM readings WHERE feature=? AND is_train=1", (feature,))), dtype=float)
            if len(values) < 20:
                continue
            q1 = float(np.quantile(values, .25))
            q3 = float(np.quantile(values, .75))
            lower, upper = float(q1 - 1.5 * (q3 - q1)), float(q3 + 1.5 * (q3 - q1))
            thresholds.append({"feature": json.loads(feature), "name": name, "lower": lower, "upper": upper,
                               "training_observations": len(values)})
        # Preserve all distinct abnormal signs over the visit, not only the final lab.
        for h, status in db.execute("""SELECT DISTINCT hadm,
            CASE WHEN value < ? THEN 'low' WHEN value > ? THEN 'high' ELSE 'normal' END
            FROM readings WHERE feature=?""", (lower, upper, feature)):
            summaries[h].add(f"{status} {name}")
    handles = {s: (output / f"{s}.jsonl").open("w", encoding="utf-8")
               for s in (("train",) if audit_train_cases is not None else ("train", "validation", "test"))}
    counts: dict[str, dict] = {s: {"admissions": 0, "patients": set(), "with_events": 0, "with_labs": 0}
              for s in handles}
    try:
        for h, subject in sorted(admission_subject.items()):
            pieces, remaining = [], 120_000
            for (text,) in db.execute("SELECT text FROM notes WHERE hadm=? ORDER BY priority,timestamp", (h,)):
                if remaining <= 0:
                    break
                pieces.append(text[:remaining])
                remaining -= len(pieces[-1])
            record = {"subject_id": subject, "hadm_id": h, "notes": " ".join(pieces),
                      "events": "; ".join(sorted(events[h])), "labs": "; ".join(sorted(summaries[h])),
                      "labels": [n for n in names if n in labels[h]]}
            s = split[h]
            handles[s].write(json.dumps(record) + "\n")
            counts[s]["admissions"] += 1
            counts[s]["patients"].add(subject)
            counts[s]["with_events"] += bool(record["events"])
            counts[s]["with_labs"] += bool(record["labs"])
    finally:
        for handle in handles.values():
            handle.close()
        db.close()
    (output / "working.sqlite").unlink()
    records = [read_records(output / f"{s}.jsonl") for s in handles]
    require_disjoint(*records)
    for c in counts.values():
        c["patients"] = len(c["patients"])
    manifest = {"source": "chanhainguyen/mimic-iii", "protocol": "retrospective full admission",
                "seed": seed, "max_admissions": None, "counts": counts,
                "split": "published benchmark test flags; 10% of remaining patients for validation",
                "split_sha256": hashlib.sha256(split_path.read_bytes()).hexdigest(),
                "mapping_sha256": hashlib.sha256((ROOT / "resources" / "itemid_to_variable_map.csv").read_bytes()).hexdigest(),
                "variables": sorted(VARIABLES), "lab_thresholds": thresholds, "label_catalog": targets,
                "preprocessing": "author stopwords; English alpha tokens; unique events; train-only per-item/unit 1.5 IQR",
                "notes": "all associated non-error notes; discharge first then chronological; max 120000 chars",
                "paper_counts": {"admissions": 22220, "patients": 19017},
                "unresolved": ["exact author cohort and split IDs not released",
                               "exact note selection and note sections not specified",
                               "exact chart feature selection and temporal aggregation not released",
                               "whole-visit notes may contain diagnosis terms; retrospective task",
                               "validation holdout added for model selection"]}
    if audit_train_cases is not None:
        manifest.update(audit_train_cases=audit_train_cases, original_split_counts=original_counts,
                        threshold_fit="frozen original full-train IQR; not refitted on audit cases")
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(counts, indent=2), flush=True)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    prepare_full(args.input, args.output)
