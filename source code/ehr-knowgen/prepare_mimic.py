"""Bounded, explicit first-48h MIMIC pilot cohort. Not the unpublished paper cohort."""
import argparse
import json
import random
import re
from collections import defaultdict
from pathlib import Path

import pandas as pd

from data import label_catalog, read_records, require_disjoint


def find_table(root: Path, name: str) -> Path:
    matches = [p for p in root.rglob("*") if p.is_file()
               and p.name.upper() in (f"{name}.CSV", f"{name}.CSV.GZ")]
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one {name} CSV under {root}; found {len(matches)}")
    return matches[0]


def chunks(root: Path, table: str, columns: list[str], size: int = 100_000):
    path = find_table(root, table)
    print(f"Reading {table}: {path.name}", flush=True)
    with pd.read_csv(path, usecols=columns, dtype=str, keep_default_na=False,
                     chunksize=size) as reader:
        for i, chunk in enumerate(reader):
            if i and i % 20 == 0:
                print(f"{table}: scanned {i * size:,} rows", flush=True)
            yield chunk


def within_window(frame, starts, hours, time_column):
    frame = frame[frame["HADM_ID"].isin(starts)].copy()
    times = pd.to_datetime(frame[time_column], errors="coerce", format="mixed")
    admitted = pd.to_datetime(frame["HADM_ID"].map(starts), errors="coerce")
    elapsed = (times - admitted).dt.total_seconds() / 3600
    return frame[elapsed.between(0, hours)].copy()


def clean_note(text: str) -> str:
    text = re.sub(r"\[\*\*.*?\*\*\]", " ", text, flags=re.DOTALL)
    return re.sub(r"\s+", " ", text).strip()


def prepare(root: Path, output: Path, max_admissions: int = 600,
            hours: float = 48, seed: int = 2019, minimum_lab_values: int = 20):
    if max_admissions < 20 or hours <= 0 or minimum_lab_values < 1:
        raise ValueError("Need >=20 admissions, positive window and minimum lab values")
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(f"Prepared output already exists: {output}")
    names, _, targets, _ = label_catalog()
    # Preserve diagnosis vs procedure namespaces, and leading zeros in ICD-9.
    upstream = Path(__file__).resolve().parent / "upstream"
    labels: dict[str, set[str]] = defaultdict(set)
    for table, filename in (("DIAGNOSES_ICD", "label_ccs_icd_d.json"),
                            ("PROCEDURES_ICD", "label_ccs_icd_p.json")):
        catalog = json.loads((upstream / filename).read_text())
        reverse = {code: name for name, code in catalog.items()}
        for frame in chunks(root, table, ["HADM_ID", "ICD9_CODE"]):
            for hadm, code in frame.itertuples(index=False, name=None):
                if code.replace(".", "") in reverse:
                    labels[hadm].add(reverse[code.replace(".", "")])
    admissions = pd.concat(chunks(root, "ADMISSIONS", ["SUBJECT_ID", "HADM_ID", "ADMITTIME"]),
                           ignore_index=True)
    admissions = admissions[admissions["HADM_ID"].isin(labels)].copy()
    admissions = admissions.sort_values("HADM_ID").sample(frac=1, random_state=seed)
    admissions = admissions.head(max_admissions)
    if admissions["HADM_ID"].duplicated().any():
        raise ValueError("Duplicate admission IDs in ADMISSIONS")
    starts = dict(zip(admissions["HADM_ID"], admissions["ADMITTIME"]))
    print(f"Candidate positive-label admissions: {len(starts)}", flush=True)
    notes: dict[str, list[tuple[str, str]]] = defaultdict(list)
    note_columns = ["HADM_ID", "CHARTTIME", "STORETIME", "CATEGORY", "ISERROR", "TEXT"]
    for frame in chunks(root, "NOTEEVENTS", note_columns, size=10_000):
        frame = within_window(frame, starts, hours, "CHARTTIME")
        frame = frame[~frame["CATEGORY"].str.lower().str.contains("discharge", regex=False)]
        frame = frame[frame["ISERROR"] != "1"]
        # Require actual storage before prediction cutoff, not only retrospective CHARTTIME.
        stored = pd.to_datetime(frame["STORETIME"], errors="coerce", format="mixed")
        admitted = pd.to_datetime(frame["HADM_ID"].map(starts), errors="coerce")
        charted = pd.to_datetime(frame["CHARTTIME"], errors="coerce", format="mixed")
        frame = frame[(stored >= charted) & (stored <= admitted + pd.Timedelta(hours=hours))]
        for row in frame.itertuples(index=False):
            text = clean_note(row.TEXT)
            if text:
                notes[row.HADM_ID].append((row.CHARTTIME, text))
    admissions = admissions[admissions["HADM_ID"].isin(notes)]
    starts = dict(zip(admissions["HADM_ID"], admissions["ADMITTIME"]))
    subjects = sorted(set(admissions["SUBJECT_ID"]))
    random.Random(seed).shuffle(subjects)
    if len(subjects) < 20:
        raise ValueError(f"Only {len(subjects)} patients with eligible notes; need >=20")
    train_end, valid_end = int(len(subjects) * .8), int(len(subjects) * .9)
    patient_split = {subject: ("train" if i < train_end else "validation" if i < valid_end else "test")
                     for i, subject in enumerate(subjects)}
    admission_subject = dict(zip(admissions["HADM_ID"], admissions["SUBJECT_ID"]))
    train_admissions = {h for h, s in admission_subject.items() if patient_split[s] == "train"}
    events: dict[str, set[str]] = defaultdict(set)
    dictionary = pd.concat(chunks(root, "D_ITEMS", ["ITEMID", "LABEL"]), ignore_index=True)
    event_names = dict(zip(dictionary["ITEMID"], dictionary["LABEL"]))
    for table, time_column in (("INPUTEVENTS_CV", "CHARTTIME"), ("INPUTEVENTS_MV", "STARTTIME")):
        # MetaVision rewritten rows must not become actual administered events.
        columns = ["HADM_ID", "ITEMID", time_column, "AMOUNT"]
        if table.endswith("MV"):
            columns.append("STATUSDESCRIPTION")
        for frame in chunks(root, table, columns):
            frame = within_window(frame, starts, hours, time_column)
            if table.endswith("MV"):
                frame = frame[~frame["STATUSDESCRIPTION"].str.lower().isin(["rewritten", "cancelled"])]
            amounts = pd.to_numeric(frame["AMOUNT"], errors="coerce")
            frame = frame[amounts > 0]
            for hadm, item in frame[["HADM_ID", "ITEMID"]].itertuples(index=False, name=None):
                name = event_names.get(item, "").strip()
                if name:
                    events[hadm].add(name)
    dictionary = pd.concat(chunks(root, "D_LABITEMS", ["ITEMID", "LABEL"]), ignore_index=True)
    lab_names = dict(zip(dictionary["ITEMID"], dictionary["LABEL"]))
    labs = []
    for frame in chunks(root, "LABEVENTS", ["HADM_ID", "ITEMID", "CHARTTIME", "VALUENUM", "VALUEUOM"]):
        frame = within_window(frame, starts, hours, "CHARTTIME")
        frame["VALUE"] = pd.to_numeric(frame["VALUENUM"], errors="coerce")
        frame = frame[frame["VALUE"].notna()]
        labs.append(frame)
    if not labs:
        raise ValueError("No eligible lab chunks")
    lab_frame = pd.concat(labs, ignore_index=True)
    lab_frame = lab_frame[lab_frame["VALUE"].map(lambda x: float('-inf') < x < float('inf'))]
    training_labs = lab_frame[lab_frame["HADM_ID"].isin(train_admissions)]
    thresholds = {}
    for (item, unit), group in training_labs.groupby(["ITEMID", "VALUEUOM"]):
        if len(group) < minimum_lab_values:
            continue
        q1, q3 = group["VALUE"].quantile([.25, .75])
        iqr = q3 - q1
        thresholds[(item, unit)] = (float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr))
    summaries: dict[str, list[str]] = defaultdict(list)
    last = lab_frame.sort_values("CHARTTIME").drop_duplicates(["HADM_ID", "ITEMID", "VALUEUOM"], keep="last")
    for row in last.itertuples(index=False):
        key = (row.ITEMID, row.VALUEUOM)
        if key not in thresholds or row.ITEMID not in lab_names:
            continue
        lower, upper = thresholds[key]
        status = "low" if row.VALUE < lower else "high" if row.VALUE > upper else "normal"
        summaries[row.HADM_ID].append(f"{status} {lab_names[row.ITEMID]} ({row.VALUEUOM})")
    output.mkdir(parents=True, exist_ok=True)
    result: dict[str, list[dict]] = {split: [] for split in ("train", "validation", "test")}
    for hadm, subject in admission_subject.items():
        result[patient_split[subject]].append({
            "subject_id": subject, "hadm_id": hadm,
            "notes": " ".join(text for _, text in sorted(notes[hadm]))[:12_000],
            "events": "; ".join(sorted(events[hadm])[:64]),
            "labs": "; ".join(sorted(summaries[hadm])[:64]),
            "labels": [name for name in names if name in labels[hadm]],
        })
    require_disjoint(*result.values())
    for split, records in result.items():
        if not records:
            raise ValueError(f"Empty {split} split")
        path = output / f"{split}.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
        read_records(path)
    manifest = {
        "source": "chanhainguyen/mimic-iii", "seed": seed, "window_hours": hours,
        "max_admissions": max_admissions, "split_ratio": [0.8, 0.1, 0.1],
        "cohort": "admissions with >=1 of 48 target codes and eligible first-window notes",
        "counts": {s: {"admissions": len(rs), "patients": len({r['subject_id'] for r in rs}),
                        "with_events": sum(bool(r['events']) for r in rs),
                        "with_labs": sum(bool(r['labs']) for r in rs)} for s, rs in result.items()},
        "lab_thresholds": [{"itemid": k[0], "unit": k[1], "lower": v[0], "upper": v[1]}
                           for k, v in sorted(thresholds.items())],
        "lab_threshold_fit": "train rows only; grouped by ITEMID and unit; 1.5 IQR fences",
        "minimum_lab_values": minimum_lab_values, "label_catalog": targets,
        "notes_policy": "CHARTTIME and STORETIME within window; exclude discharge/errors; first 12000 chars",
        "events_policy": "unique positive-amount CV/MV input item names; exclude MV rewritten/cancelled",
        "deviations": ["pilot positive-label subset; not paper cohort", "no CHARTEVENTS vital signs",
                       "no stopword removal", "48h observation window", "earliest notes truncated"],
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest["counts"], indent=2), flush=True)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--max-admissions", type=int, default=600)
    parser.add_argument("--hours", type=float, default=48)
    parser.add_argument("--seed", type=int, default=2019)
    args = parser.parse_args()
    prepare(args.input, args.output, args.max_admissions, args.hours, args.seed)
