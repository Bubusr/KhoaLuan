"""Fixed-budget paired fusion trial on an inner split of original training data."""
import gc
import hashlib
import json
import random
from pathlib import Path

import torch
from transformers import AutoTokenizer
from transformers.modeling_outputs import BaseModelOutput

from data import label_catalog, make_batch, read_records, require_disjoint
from full_train import assess, atomic_save, bundle, construct, knowledge_tokens


def split_inner(records, seed=2019):
    subjects = sorted({r["subject_id"] for r in records})
    random.Random(seed).shuffle(subjects)
    if len(subjects) < 20:
        raise ValueError("Need >=20 independent patients")
    holdout_subjects = set(subjects[:max(8, len(subjects) // 4)])
    train = [r for r in records if r["subject_id"] not in holdout_subjects]
    holdout = [r for r in records if r["subject_id"] in holdout_subjects]
    require_disjoint(train, holdout)
    return train, holdout


def parameter_hash(model):
    digest = hashlib.sha256()
    for name, parameter in model.state_dict().items():
        digest.update(name.encode())
        digest.update(parameter.detach().cpu().contiguous().numpy().tobytes())
    return digest.hexdigest()


@torch.no_grad()
def measure(model, records, tokenizer, knowledge, settings, destination):
    metrics = assess(model, records, tokenizer, knowledge, settings, destination)
    predictions = [json.loads(line) for line in Path(destination).read_text(encoding="utf-8").splitlines()]
    metrics["empty_fraction"] = sum(not r["text"].strip() for r in predictions) / len(predictions)
    eos_probabilities, gold_probabilities, memory_rms = [], [], []
    model.eval()
    for start in range(0, len(records), settings["batch_size"]):
        batch = make_batch(records[start:start + settings["batch_size"]], tokenizer, settings["device"],
                           tuple(settings["max_lengths"]), settings["target_length"])
        memory, mask, _, _ = model.encode(batch["modalities"], **knowledge)
        scores = model.backbone(encoder_outputs=BaseModelOutput(last_hidden_state=memory),
                                attention_mask=mask,
                                decoder_input_ids=batch["labels"].new_full((memory.shape[0], 1), tokenizer.pad_token_id),
                                use_cache=False).logits[:, 0].softmax(-1)
        eos_probabilities.extend(scores[:, tokenizer.eos_token_id].cpu().tolist())
        gold_probabilities.extend(scores.gather(1, batch["labels"][:, :1]).squeeze(1).cpu().tolist())
        rms = ((memory.float().square() * mask.unsqueeze(-1)).sum((1, 2)) /
               (mask.sum(1) * memory.shape[-1])).sqrt()
        memory_rms.extend(rms.cpu().tolist())
    metrics.update(mean_eos_probability=sum(eos_probabilities) / len(records),
                   mean_gold_first_probability=sum(gold_probabilities) / len(records),
                   mean_memory_rms=sum(memory_rms) / len(records))
    return metrics


def verdict(arms):
    old, fixed = arms["legacy"]["final"], arms["scale_preserving"]["final"]
    mechanics = (fixed["train"]["micro_f1"] > 0 and
                 fixed["diagnostic_holdout"]["empty_fraction"] <= old["diagnostic_holdout"]["empty_fraction"] and
                 fixed["diagnostic_holdout"]["empty_fraction"] <= .1)
    improves_holdout = fixed["diagnostic_holdout"]["micro_f1"] > old["diagnostic_holdout"]["micro_f1"]
    lower_loss = fixed["diagnostic_holdout"]["generation_loss"] < old["diagnostic_holdout"]["generation_loss"]
    return {"mechanical_gate_passed": mechanics, "diagnostic_holdout_improved": improves_holdout,
            "diagnostic_holdout_loss_lower": lower_loss,
            "status": "candidate_validated_in_small_trial" if mechanics and improves_holdout and lower_loss else
                      "mechanics_only_generalization_unproven" if mechanics else "candidate_not_validated",
            "limits": "one seed, small inner split of original training data; not paper/test performance"}


def run_trial(data_path: Path, output: Path, steps: int = 800):
    if steps < 1:
        raise ValueError("Positive step budget required")
    output.mkdir(parents=True, exist_ok=True)
    if (output / "trial.json").exists():
        raise FileExistsError("Trial already exists")
    torch.set_float32_matmul_precision("highest")
    records = read_records(data_path)
    train, holdout = split_inner(records)
    settings: dict = {"model": "t5-small", "device": "cuda" if torch.cuda.is_available() else "cpu",
                "dropout": .1, "prompt_length": 8, "coarse_weight": 1., "batch_size": 2,
                "max_lengths": [1024, 128, 128], "target_length": 512, "beams": 1}
    tokenizer = AutoTokenizer.from_pretrained(settings["model"])
    names, _, _, _ = label_catalog()
    for record in records:
        target = "; ".join(n for n in names if n in record["labels"])
        if len(tokenizer(target)["input_ids"]) > settings["target_length"]:
            raise ValueError("A gold target exceeds the fixed generation/label budget")
    knowledge = knowledge_tokens(tokenizer, settings["device"])
    rng = random.Random(123)
    order = [rng.randrange(len(train)) for _ in range(steps * settings["batch_size"])]
    protocol = {"seed_initialization": 2019, "seed_training": 123, "steps_per_arm": steps,
                "settings": settings, "lr": 5e-5, "gradient_clip_norm": 1.,
                "counts": {"train_admissions": len(train), "train_patients": len({r['subject_id'] for r in train}),
                           "holdout_admissions": len(holdout), "holdout_patients": len({r['subject_id'] for r in holdout})},
                "data_sha256": hashlib.sha256(data_path.read_bytes()).hexdigest(),
                "scope": "inner patient split within original training set; paper validation/test untouched",
                "candidate": "LayerNorm output times detached per-patient masked RMS of encoder H",
                "only_arm_difference": "fusion_mode; identical initial parameters, optimizer, batch order and budgets",
                "selection": "fixed final step only; no early stopping or tuning from diagnostic holdout",
                "pass_criteria": "positive train F1; holdout empties <=10% and no worse than legacy; improved holdout F1 and lower generation loss",
                "paper_relation": "stabilization variant; not claimed identical to paper",
                "runtime": {"torch": str(torch.__version__), "gpu": torch.cuda.get_device_name() if torch.cuda.is_available() else None}}
    (output / "protocol.json").write_text(json.dumps(protocol, indent=2), encoding="utf-8")
    print("TRIAL PROTOCOL", json.dumps(protocol), flush=True)
    result: dict = {"protocol": protocol, "arms": {}}
    initial_hash = None
    for mode in ("legacy", "scale_preserving"):
        torch.manual_seed(2019)
        arm_settings = settings | {"fusion_mode": mode}
        model = construct(arm_settings)
        fingerprint = parameter_hash(model)
        if initial_hash is None:
            initial_hash = fingerprint
        elif fingerprint != initial_hash:
            raise RuntimeError("Paired arms do not share identical initial parameters")
        arm_path = output / mode
        arm_path.mkdir(exist_ok=True)
        arm: dict = {"initial_parameter_sha256": fingerprint, "history": []}
        arm["initial"] = {"train_probe": measure(model, train[:8], tokenizer, knowledge, arm_settings, arm_path / "initial-train-probe.jsonl"),
                          "diagnostic_holdout": measure(model, holdout, tokenizer, knowledge, arm_settings,
                                                        arm_path / "initial-holdout.jsonl")}
        print("INITIAL", mode, json.dumps(arm["initial"]), flush=True)
        model.backbone.config.use_cache = False
        model.backbone.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        optimizer = torch.optim.Adam(model.parameters(), lr=5e-5)
        torch.manual_seed(123)
        for step in range(steps):
            model.train()
            selected = [train[i] for i in order[step * 2:step * 2 + 2]]
            batch = make_batch(selected, tokenizer, settings["device"], tuple(settings["max_lengths"]), 512)
            optimizer.zero_grad(set_to_none=True)
            losses = model(**batch, **knowledge)
            loss = losses["loss"]
            if not torch.isfinite(loss):
                raise FloatingPointError(f"Nonfinite loss in {mode} at {step}")
            loss.backward()
            grad_norm = torch.nn.utils.clip_grad_norm_(model.parameters(), 1., error_if_nonfinite=True)
            optimizer.step()
            if (step + 1) % 100 == 0:
                point = {"step": step + 1, "loss": float(loss.detach()),
                         "generation_loss": float(losses["generation_loss"].detach()),
                         "coarse_loss": float(losses["coarse_loss"].detach()),
                         "preclip_gradient_norm": float(grad_norm)}
                arm["history"].append(point)
                print("TRAIN", mode, json.dumps(point), flush=True)
            if step + 1 in (200, 400, steps):
                measurement = {"step": step + 1,
                               "train_probe": measure(model, train[:8], tokenizer, knowledge, arm_settings,
                                                      arm_path / f"step-{step + 1}-train-probe.jsonl")}
                if step + 1 == steps:
                    measurement["train"] = measure(model, train, tokenizer, knowledge, arm_settings,
                                                   arm_path / "final-train.jsonl")
                    measurement["diagnostic_holdout"] = measure(model, holdout, tokenizer, knowledge, arm_settings,
                                                                arm_path / "final-holdout.jsonl")
                arm.setdefault("measurements", []).append(measurement)
                (arm_path / "metrics.json").write_text(json.dumps(arm, indent=2), encoding="utf-8")
                print("MEASURE", mode, json.dumps(measurement), flush=True)
        arm["final"] = arm["measurements"][-1]
        atomic_save(bundle(model, arm_settings, trial_steps=steps, trial_scope=protocol["scope"]), arm_path / "final.pt")
        result["arms"][mode] = arm
        (output / "trial.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        del model, optimizer, batch, loss, losses
        gc.collect()
        torch.cuda.empty_cache()
    result["verdict"] = verdict(result["arms"])
    (output / "trial.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    rows = ["# Fusion verification — fixed-budget inner training split", "",
            "| Fusion | Train F1 | Diagnostic holdout F1 | Holdout empty fraction | Holdout mean EOS probability | Holdout generation loss |",
            "|---|---:|---:|---:|---:|---:|"]
    for mode, arm in result["arms"].items():
        final = arm["final"]
        h = final["diagnostic_holdout"]
        rows.append(f"| {mode} | {final['train']['micro_f1']:.4f} | {h['micro_f1']:.4f} | "
                    f"{h['empty_fraction']:.4f} | {h['mean_eos_probability']:.4f} | {h['generation_loss']:.4f} |")
    rows.extend(["", "Verdict: " + result["verdict"]["status"], "",
                 "One seed and a small inner split of original training data. These are not paper test scores.",
                 "Both arms share the same parameters at initialization, hyperparameters and batch order.",
                 "No forced labels, EOS suppression, minimum output length, parser relaxation or sampling.",
                 "No automatic full training follows this experiment."])
    (output / "results.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print("VERDICT", json.dumps(result["verdict"]), flush=True)
