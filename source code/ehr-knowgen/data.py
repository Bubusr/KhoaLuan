"""Explicit prepared-data contract. Raw MIMIC cohort construction is not inferred."""
import json
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parent


def label_catalog() -> tuple[list[str], list[str], dict[str, str], dict[str, int]]:
    upstream = ROOT / "upstream"
    targets = {}
    for filename in ("label_ccs_icd_d.json", "label_ccs_icd_p.json"):
        targets.update(json.loads((upstream / filename).read_text()))
    groups = json.loads((upstream / "label_ccs_target.json").read_text())
    names = list(targets)
    parents = list(groups)
    code_to_parent = {code: i for i, codes in enumerate(groups.values()) for code in codes}
    return names, parents, targets, code_to_parent


def read_records(path: str | Path) -> list[dict]:
    names, _, _, _ = label_catalog()
    records = []
    seen = set()
    with Path(path).open(encoding="utf-8") as f:
        for line_number, line in enumerate(f, 1):
            if not line.strip():
                continue
            record = json.loads(line)
            for key in ("subject_id", "hadm_id", "notes", "events", "labs", "labels"):
                if key not in record:
                    raise ValueError(f"Line {line_number}: missing {key}")
            for key in ("subject_id", "hadm_id"):
                if not isinstance(record[key], (str, int)) or str(record[key]).strip() == "":
                    raise ValueError(f"Line {line_number}: {key} must be a nonempty ID")
                record[key] = str(record[key])
            if record["hadm_id"] in seen:
                raise ValueError(f"Duplicate admission {record['hadm_id']}")
            seen.add(record["hadm_id"])
            if not isinstance(record["notes"], str) or not record["notes"].strip():
                raise ValueError(f"Line {line_number}: notes must be nonempty text")
            for key in ("events", "labs"):
                if not isinstance(record[key], str):
                    raise TypeError(f"Line {line_number}: {key} must be text")
            labels = record["labels"]
            if not isinstance(labels, list) or not all(isinstance(v, str) for v in labels):
                raise ValueError(f"Line {line_number}: labels must be a list of names")
            if set(labels) - set(names):
                raise ValueError(f"Line {line_number}: unknown labels {set(labels) - set(names)}")
            if len(labels) != len(set(labels)):
                raise ValueError(f"Line {line_number}: duplicate labels")
            records.append(record)
    if not records:
        raise ValueError("Empty dataset")
    return records


def require_disjoint(*splits: list[dict]) -> None:
    subjects: set[str] = set()
    admissions: set[str] = set()
    for split in splits:
        current = {r["subject_id"] for r in split}
        current_admissions = {r["hadm_id"] for r in split}
        if subjects & current or admissions & current_admissions:
            raise ValueError("Patient/admission overlap between splits")
        subjects |= current
        admissions |= current_admissions


def make_batch(records: list[dict], tokenizer, device: str, max_lengths: tuple[int, int, int],
               target_length: int):
    names, parents, codes, code_to_parent = label_catalog()
    def tokenize(texts, maximum):
        return tokenizer(texts, return_tensors="pt", padding=True, truncation=True,
                         max_length=maximum).to(device)
    modalities = {}
    for key, limit in zip(("notes", "events", "labs"), max_lengths):
        texts = [r[key].strip() or f"no patient's {'clinical events' if key == 'events' else 'laboratory testing results'}"
                 for r in records]
        modalities[key] = tokenize(texts, limit)
    # Fixed catalog order gives stable autoregressive targets.
    text_targets = ["; ".join(name for name in names if name in r["labels"])
                    for r in records]
    encoded = tokenize(text_targets, target_length)
    # Truncated targets silently remove ground truth; reject instead.
    untruncated = tokenizer(text_targets, truncation=False)["input_ids"]
    if any(len(ids) > target_length for ids in untruncated):
        raise ValueError("Target exceeds --target-length; increase it")
    labels = encoded["input_ids"].masked_fill(encoded["attention_mask"] == 0, -100)
    coarse_targets = torch.zeros(len(records), len(parents), device=device)
    for i, record in enumerate(records):
        for name in record["labels"]:
            coarse_targets[i, code_to_parent[codes[name]]] = 1
    return {"modalities": modalities, "labels": labels, "coarse_targets": coarse_targets}
