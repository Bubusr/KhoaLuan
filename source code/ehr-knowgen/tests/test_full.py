import csv
import json

import pandas as pd

from audit_local import gradient_parity
from data import ROOT, label_catalog, read_records, require_disjoint
from full_train import atomic_save, bundle, construct, decoder_contract
from prepare_full import prepare_full
from report_results import KEYS, export_report
from run import smoke


def test_full_protocol_published_split_and_no_admission_cap(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    split = pd.read_csv(ROOT / "resources" / "testset.csv", names=["subject", "test"], dtype=str)
    subjects = split[split.test == "0"].subject.tolist()[:30] + split[split.test == "1"].subject.tolist()[:10]
    heldout = set(split[split.test == "1"].subject)

    def write(name, columns, rows):
        pd.DataFrame(rows, columns=columns).to_csv(raw / f"{name}.csv", index=False)

    write("ADMISSIONS", ["SUBJECT_ID", "HADM_ID", "ADMITTIME", "DISCHTIME"],
          [(s, s, "2100-01-01", "2100-01-05") for s in subjects])
    write("DIAGNOSES_ICD", ["HADM_ID", "ICD9_CODE"], [(s, "25002") for s in subjects])
    write("PROCEDURES_ICD", ["HADM_ID", "ICD9_CODE"], [(s, "0017") for s in subjects])
    # Whole-admission discharge notes are retained, unlike the old 48h pilot.
    write("NOTEEVENTS", ["HADM_ID", "CHARTDATE", "CHARTTIME", "CATEGORY", "ISERROR", "TEXT"],
          [(s, "2100-01-05", "", "Discharge summary", "", "Patient reports dyspnea diabetes.") for s in subjects])
    write("D_ITEMS", ["ITEMID", "LABEL"], [("1", "saline")])
    write("INPUTEVENTS_CV", ["HADM_ID", "ITEMID", "AMOUNT"], [(s, "1", "1") for s in subjects])
    write("INPUTEVENTS_MV", ["HADM_ID", "ITEMID", "AMOUNT", "STATUSDESCRIPTION"],
          [(s, "1", "1", "Rewritten") for s in subjects])
    write("LABEVENTS", ["HADM_ID", "ITEMID", "VALUENUM", "VALUEUOM"],
          [(s, "50809", "9999" if s in heldout else "10", "mg/dL") for s in subjects])
    prepared = tmp_path / "prepared"
    manifest = prepare_full(raw, prepared, include_charts=False)
    train, validation, test = [read_records(prepared / f"{s}.jsonl")
                               for s in ("train", "validation", "test")]
    require_disjoint(train, validation, test)
    assert [len(s) for s in (train, validation, test)] == [27, 3, 10]
    assert {r["subject_id"] for r in test} <= heldout
    assert manifest["max_admissions"] is None
    assert manifest["lab_thresholds"][0]["lower"] == 10
    assert manifest["lab_thresholds"][0]["upper"] == 10
    assert all(r["labs"] == "high glucose" for r in test)
    assert not (prepared / "working.sqlite").exists()
    audit = tmp_path / "audit"
    audit_manifest = prepare_full(raw, audit, include_charts=False, audit_train_cases=2,
                                  reference_manifest=manifest)
    audit_rows = read_records(audit / "train.jsonl")
    assert len(audit_rows) == 2
    assert {r["hadm_id"] for r in audit_rows} <= {r["hadm_id"] for r in train}
    assert all(r["labs"] == "normal glucose" for r in audit_rows)
    assert audit_manifest["lab_thresholds"] == manifest["lab_thresholds"]
    assert not (audit / "test.jsonl").exists()


def test_atomic_checkpoint_catalog_validation_and_report_exports(tmp_path):
    import torch

    model, _ = smoke()
    # Catalog mismatch must fail before treating a checkpoint as the 48-label full model.
    settings = {"device": "cpu", "model": "t5-small", "prompt_length": 2,
                "coarse_weight": 1., "max_lengths": [32, 16, 16]}
    checkpoint = bundle(model, settings)
    checkpoint["fine_names"] = ["wrong"]
    path = tmp_path / "last.pt"
    atomic_save(checkpoint, path)
    loaded = torch.load(path, weights_only=True)
    import pytest
    with pytest.raises(ValueError, match="catalog mismatch"):
        construct(settings, loaded)
    assert not (tmp_path / "last.pt.tmp").exists()
    run, prepared = tmp_path / "run", tmp_path / "prepared"
    run.mkdir()
    prepared.mkdir()
    names, parents, _, _ = label_catalog()
    actual = dict.fromkeys(KEYS, .25)
    actual.update(unknown_fragments=2, loss=2.0, authors_substring=dict.fromkeys(KEYS, .3))
    (run / "test-metrics.json").write_text(json.dumps(actual))
    (run / "run-summary.json").write_text(json.dumps({"status": "test_fixture"}))
    (run / "settings.json").write_text(json.dumps(settings))
    (prepared / "manifest.json").write_text(json.dumps({"counts": {"train": 1}, "unresolved": ["fixture"]}))
    (prepared / "train.jsonl").write_text(json.dumps({"labels": [names[0]]}) + "\n")
    (run / "test-predictions.jsonl").write_text(json.dumps({
        "truth": [names[0]], "matched": [names[0]], "coarse_probabilities": [.5] * len(parents)}) + "\n")
    (run / "history.jsonl").write_text(json.dumps({"epoch": 1, "train_loss": 2., "loss": 2.1,
                                                  "micro_f1": .25, "macro_f1": .2}) + "\n")
    export_report(run, prepared)
    with (run / "report" / "table2_metrics.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 3
    assert rows[0]["source"].startswith("paper")
    assert float(rows[1]["micro_f1"]) == .25
    assert float(rows[2]["micro_f1"]) == .3
    assert (run / "report" / "learning_curves.png").stat().st_size > 1000


def test_decoder_causality_and_cached_generation_contract():
    model, batch = smoke()
    knowledge = {k: batch[k] for k in ("fine", "coarse")}
    result = decoder_contract(model, batch, knowledge)
    assert result["cached_uncached_equal"]
    assert result["causal_prefix_max_error"] < 1e-3


def test_gradient_checkpointing_preserves_loss_and_gradients():
    import torch

    model, batch = smoke()
    for module in model.modules():
        if isinstance(module, torch.nn.Dropout):
            module.p = .3
        if isinstance(getattr(module, "dropout", None), float):
            module.dropout = .3
    knowledge = {k: batch[k] for k in ("fine", "coarse")}
    training_batch = {k: v for k, v in batch.items() if k not in knowledge}
    result = gradient_parity(model, training_batch, knowledge)
    assert result["missing_gradients"] == []
    assert result["relative_gradient_l2_error"] < 1e-6
    assert abs(result["normal_loss"] - result["checkpoint_loss"]) < 1e-6
