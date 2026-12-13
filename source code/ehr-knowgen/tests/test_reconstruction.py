import json

import pytest
import torch

from data import label_catalog, read_records, require_disjoint
from metrics import evaluate_sets, parse_prediction
from run import smoke


def test_catalog_and_strict_matching():
    names, parents, codes, mapping = label_catalog()
    assert len(names) == 48 and len(parents) == 5
    assert all(code in mapping for code in codes.values())
    assert parse_prediction("no anemia unspecified", names) == (set(), ["no anemia unspecified"])
    assert parse_prediction(" ANEMIA unspecified ; anemia unspecified ", names)[0] == {
        "anemia unspecified"}


def test_metrics_known_counts():
    result = evaluate_sets([{"a", "b"}, {"b"}], [{"a"}, {"a"}], ["a", "b"])
    assert result["micro_precision"] == 0.5
    assert result["micro_recall"] == pytest.approx(1 / 3)
    assert result["micro_f1"] == 0.4
    assert result["macro_f1"] == pytest.approx(1 / 3)
    assert result["subset_accuracy"] == 0


def test_validation_and_patient_leakage(tmp_path):
    record = {"subject_id": 1, "hadm_id": 10, "notes": "synthetic note",
              "events": "", "labs": "", "labels": ["anemia unspecified"]}
    path = tmp_path / "sample.jsonl"
    path.write_text(json.dumps(record), encoding="utf-8")
    records = read_records(path)
    with pytest.raises(ValueError, match="overlap"):
        require_disjoint(records, [dict(records[0], hadm_id="11")])
    record["labels"] = ["invented"]
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="unknown labels"):
        read_records(path)


def test_backward_generation_padding_and_batch_independence():
    model, batch = smoke()
    inputs = {k: batch[k] for k in ("modalities", "fine", "coarse")}
    with torch.no_grad():
        memory, mask, logits, alpha = model.encode(**inputs)
        assert torch.allclose(alpha.sum(1), torch.ones(2))
        # Each 5-token modality has a 2-token prompt followed by one trailing pad.
        assert torch.count_nonzero(alpha[:, [6, 13, 20]]) == 0
        modified = {k: {x: t.clone() for x, t in v.items()}
                    for k, v in batch["modalities"].items()}
        for tokens in modified.values():
            tokens["input_ids"][:, -1] = 42
        other = model.encode(modified, batch["fine"], batch["coarse"])
        assert torch.allclose(logits, other[2], atol=1e-6)
        assert torch.allclose(memory[mask.bool()], other[0][mask.bool()], atol=1e-6)
        single = {k: {x: t[1:] for x, t in v.items()} for k, v in modified.items()}
        single_result = model.encode(single, batch["fine"], batch["coarse"])
        assert torch.allclose(other[2][1:], single_result[2], atol=1e-6)
        assert torch.allclose(other[0][1:], single_result[0], atol=1e-6)
