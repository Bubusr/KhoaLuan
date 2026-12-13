"""Bounded train-only EOS/conditioning audit. No long run or test-set tuning."""
import gc
import json
from pathlib import Path

import torch
from transformers import AutoTokenizer
from transformers.modeling_outputs import BaseModelOutput

from audit_local import gradient_parity
from data import label_catalog, make_batch, read_records
from full_train import assess, construct, decoder_contract, knowledge_tokens
from metrics import evaluate_sets, parse_prediction


def plain_inputs(batch):
    return {key: torch.cat([batch["modalities"][name][key] for name in ("notes", "events", "labs")], 1)
            for key in ("input_ids", "attention_mask")}


@torch.no_grad()
def plain_assess(backbone, records, tokenizer, settings):
    backbone.eval()
    truth, predicted, texts = [], [], []
    loss = 0.
    names, _, _, _ = label_catalog()
    for record in records:
        batch = make_batch([record], tokenizer, settings["device"], tuple(settings["max_lengths"]), 512)
        inputs = plain_inputs(batch)
        loss += float(backbone(**inputs, labels=batch["labels"]).loss)
        ids = backbone.generate(**inputs, max_new_tokens=512, do_sample=False, use_cache=True)
        text = tokenizer.decode(ids[0], skip_special_tokens=True)
        texts.append(text)
        predicted.append(parse_prediction(text, names)[0])
        truth.append(set(record["labels"]))
    return {"generation_loss": loss / len(records), **evaluate_sets(truth, predicted, names),
            "empty": sum(not text.strip() for text in texts), "texts": texts}


@torch.no_grad()
def actual_case_probe(model, record, tokenizer, knowledge, settings):
    model.eval()
    batch = make_batch([record], tokenizer, settings["device"], tuple(settings["max_lengths"]), 512)
    captured = []
    handle = model.norm.register_forward_pre_hook(lambda module, args: captured.append(args[0].detach()))
    try:
        memory, mask, _, _ = model.encode(batch["modalities"], **knowledge)
    finally:
        handle.remove()
    raw = captured[0]
    length = sum(t["input_ids"].shape[1] + model.prompt_length for t in batch["modalities"].values())
    modalities_mask = mask[:, :length]
    probes = {}
    for name, hidden, hidden_mask in (("normal_full_memory", memory, mask),
                                      ("raw_H_only", raw[:, :length], modalities_mask),
                                      ("normalized_H_only", memory[:, :length], modalities_mask),
                                      ("full_memory_before_norm", raw, mask),
                                      ("zero_memory_control", torch.zeros_like(memory), mask)):
        output = model.backbone(encoder_outputs=BaseModelOutput(last_hidden_state=hidden),
                                attention_mask=hidden_mask,
                                decoder_input_ids=batch["labels"].new_full((1, 1), tokenizer.pad_token_id),
                                use_cache=False).logits[0, 0]
        prob = output.softmax(-1)
        top = prob.topk(3)
        probes[name] = {"hidden_rms": float(hidden.square().mean().sqrt()),
                        "eos_probability": float(prob[tokenizer.eos_token_id]),
                        "gold_first_probability": float(prob[batch["labels"][0, 0]]),
                        "top3": [{"token": tokenizer.decode([int(i)]), "p": float(p)}
                                 for i, p in zip(top.indices, top.values)]}
    teacher = model.backbone(encoder_outputs=BaseModelOutput(last_hidden_state=memory),
                             attention_mask=mask, labels=batch["labels"], use_cache=False)
    generated = model.generate(batch["modalities"], **knowledge, max_new_tokens=64, use_cache=True)
    forced = model.generate(batch["modalities"], **knowledge, max_new_tokens=64,
                            min_new_tokens=3, use_cache=True)
    labels = batch["labels"][0]
    active = labels != -100
    return {"truth": record["labels"], "input_scope": "original training case, full-run token limits",
            "target_ids": labels[active].tolist(), "target_eos_count": int((labels[active] == tokenizer.eos_token_id).sum()),
            "teacher_generation_loss": float(teacher.loss),
            "raw_generated_ids": generated[0].tolist(), "text": tokenizer.decode(generated[0], skip_special_tokens=True),
            "min3_diagnostic_only_text": tokenizer.decode(forced[0], skip_special_tokens=True),
            "conditioning_sensitivity_probes_not_performance": probes}


def run_audit(checkpoint_path: Path, data_path: Path, destination: Path, steps: int = 200):
    torch.set_float32_matmul_precision("highest")
    destination.mkdir(parents=True, exist_ok=True)
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    settings = checkpoint["settings"] | {"device": "cuda" if torch.cuda.is_available() else "cpu", "batch_size": 1}
    records = read_records(data_path)
    tokenizer = AutoTokenizer.from_pretrained(checkpoint_path.parent / "tokenizer", local_files_only=True)
    knowledge = knowledge_tokens(tokenizer, settings["device"])
    model = construct(settings, checkpoint)
    model.eval()
    before = assess(model, records, tokenizer, knowledge, settings, destination / "checkpoint-predictions.jsonl")
    probes = [actual_case_probe(model, r, tokenizer, knowledge, settings) for r in records[:8]]
    batch = make_batch(records[:1], tokenizer, settings["device"], tuple(settings["max_lengths"]), 512)
    contract = decoder_contract(model, batch, knowledge)
    parity = gradient_parity(model, batch, knowledge)
    report = {"scope": "original training cases only, no validation/test tuning", "cases": len(records),
              "checkpoint_epoch": checkpoint.get("epoch"), "before": before,
              "decoder_contract": contract, "gradient_parity": parity, "actual_case_probes": probes}
    (destination / "checkpoint-audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("CHECKPOINT AUDIT", json.dumps({"before": before, "contract": contract, "parity": parity}), flush=True)
    del model, batch
    gc.collect()
    torch.cuda.empty_cache()
    # Small train-only controls. Compare within these limits, not as full-cohort performance.
    controls = []
    subset = records[:8]
    control_settings = settings | {"max_lengths": [256, 64, 64], "batch_size": 2, "target_length": 512,
                                   "model": "t5-small", "dropout": .3, "prompt_length": 8, "coarse_weight": 1.}
    for arm, source, plain, lr in (("resume_ehr_lr1e-5", checkpoint, False, 1e-5),
                                  ("fresh_ehr_lr1e-5", None, False, 1e-5),
                                  ("fresh_plain_t5_lr1e-5", None, True, 1e-5),
                                  ("fresh_ehr_lr3e-4_diagnostic", None, False, 3e-4)):
        torch.manual_seed(2019)
        wrapper = construct(control_settings, source)
        model = wrapper.backbone if plain else wrapper
        if plain:
            model.config.use_cache = False
            model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        else:
            model.backbone.config.use_cache = False
            model.backbone.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        optimizer = torch.optim.Adam(model.parameters(), lr=lr)
        baseline = (plain_assess(model, subset, tokenizer, control_settings) if plain else
                    assess(model, subset, tokenizer, knowledge, control_settings,
                           destination / f"{arm}-before.jsonl"))
        curve = []
        torch.manual_seed(123)
        for step in range(steps):
            model.train()
            batch = make_batch([subset[(step * 2 + j) % len(subset)] for j in range(2)], tokenizer,
                               settings["device"], tuple(control_settings["max_lengths"]), 512)
            optimizer.zero_grad(set_to_none=True)
            output = (model(**plain_inputs(batch), labels=batch["labels"]) if plain else
                      model(**batch, **knowledge))
            loss = output.loss if plain else output["loss"]
            if not torch.isfinite(loss):
                raise FloatingPointError(arm)
            loss.backward()
            grad_norm = torch.nn.utils.clip_grad_norm_(model.parameters(), 1., error_if_nonfinite=True)
            optimizer.step()
            if (step + 1) % 50 == 0:
                point = {"step": step + 1, "loss": float(loss.detach()), "preclip_gradient_norm": float(grad_norm)}
                curve.append(point)
                print(arm, json.dumps(point), flush=True)
        after = (plain_assess(model, subset, tokenizer, control_settings) if plain else
                 assess(model, subset, tokenizer, knowledge, control_settings,
                        destination / f"{arm}-after.jsonl"))
        controls.append({"arm": arm, "steps": steps, "training_cases": len(subset), "lr": lr,
                         "dropout": .3, "batch_size": 2, "input_limits": [256, 64, 64],
                         "before": baseline, "after": after, "curve": curve})
        (destination / "controls.json").write_text(json.dumps(controls, indent=2), encoding="utf-8")
        print("CONTROL COMPLETE", arm, json.dumps(after), flush=True)
        del model, wrapper, optimizer, output, loss, batch
        gc.collect()
        torch.cuda.empty_cache()
    report["controls"] = controls
    (destination / "audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
