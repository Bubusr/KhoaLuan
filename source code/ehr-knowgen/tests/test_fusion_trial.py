import pytest
import torch
from transformers import T5Config, T5ForConditionalGeneration

from full_train import bundle, construct
from fusion_trial import split_inner, verdict
from model import EHRKnowGen


def tiny(mode="legacy"):
    backbone = T5ForConditionalGeneration(T5Config(vocab_size=64, d_model=32, d_ff=64,
        d_kv=8, num_heads=4, num_layers=1, num_decoder_layers=1, dropout_rate=0.,
        decoder_start_token_id=0, pad_token_id=0, eos_token_id=1))
    return EHRKnowGen(backbone, 5, 48, prompt_length=2, fusion_mode=mode)


def test_native_scale_excludes_padding_and_reference_is_detached():
    model = tiny("scale_preserving")
    h = torch.full((2, 3, 32), .2)
    h[1] = .4
    h[:, -1] = 999.
    h.requires_grad_()
    mask = torch.tensor([[1, 1, 0], [1, 1, 0]])
    raw = torch.randn(2, 8, 32, requires_grad=True)
    memory = model.normalize_memory(raw, h, mask)
    rms = memory.square().mean((1, 2)).sqrt()
    assert torch.allclose(rms, torch.tensor([.2, .4]), atol=1e-4)
    memory.square().sum().backward()
    assert h.grad is None
    assert raw.grad is not None and torch.isfinite(raw.grad).all()


def test_legacy_formula_and_checkpoint_mode_are_preserved():
    model = tiny()
    raw, h, mask = torch.randn(2, 8, 32), torch.randn(2, 3, 32), torch.ones(2, 3)
    assert torch.equal(model.normalize_memory(raw, h, mask), model.norm(raw))
    settings = {"device": "cpu", "prompt_length": 2, "coarse_weight": 1., "fusion_mode": "scale_preserving"}
    fixed = tiny("scale_preserving")
    saved = bundle(fixed, settings)
    loaded = construct(settings, saved)
    assert loaded.fusion_mode == "scale_preserving"
    assert torch.equal(loaded.norm.weight, fixed.norm.weight)
    with pytest.raises(ValueError, match="fusion mode mismatch"):
        construct(settings | {"fusion_mode": "legacy"}, saved)
    # A legacy checkpoint lacking the field still loads as the original fusion.
    old = bundle(model, settings | {"fusion_mode": "legacy"})
    old["settings"].pop("fusion_mode")
    assert construct(old["settings"], old).fusion_mode == "legacy"


def test_inner_split_separates_repeat_visits_and_gate_rejects_zero_f1():
    records = [{"subject_id": str(i), "hadm_id": f"{i}-{visit}"}
               for i in range(32) for visit in (1, 2)]
    train, holdout = split_inner(records)
    assert not {r["subject_id"] for r in train} & {r["subject_id"] for r in holdout}
    assert len(train) + len(holdout) == len(records)
    old = {"train": {"micro_f1": .1}, "diagnostic_holdout": {
        "micro_f1": .1, "empty_fraction": .5, "generation_loss": 4.}}
    fixed = {"train": {"micro_f1": .2}, "diagnostic_holdout": {
        "micro_f1": .2, "empty_fraction": 0., "generation_loss": 2.}}
    arms = {"legacy": {"final": old}, "scale_preserving": {"final": fixed}}
    assert verdict(arms)["status"] == "candidate_validated_in_small_trial"
    fixed["diagnostic_holdout"]["micro_f1"] = 0.
    assert verdict(arms)["status"] == "mechanics_only_generalization_unproven"
    fixed["train"]["micro_f1"] = 0.
    assert verdict(arms)["status"] == "candidate_not_validated"
