"""Full-cohort training, diagnosis preflight, resumable checkpoints, real outputs."""
import argparse
import gc
import hashlib
import json
import random
import time
from pathlib import Path

import torch
from transformers import AutoTokenizer, T5Config, T5ForConditionalGeneration
from transformers.modeling_outputs import BaseModelOutput

from data import label_catalog, make_batch, read_records, require_disjoint
from metrics import evaluate_sets, parse_prediction
from model import EHRKnowGen


def knowledge_tokens(tokenizer, device):
    names, parents, _, _ = label_catalog()
    return {key: tokenizer(values, padding=True, return_tensors="pt").to(device)
            for key, values in (("fine", names), ("coarse", parents))}


def construct(settings, checkpoint=None):
    if checkpoint:
        backbone = T5ForConditionalGeneration(T5Config.from_dict(checkpoint["backbone_config"]))
    else:
        config = T5Config.from_pretrained(settings["model"])
        config.dropout_rate = settings["dropout"]
        backbone = T5ForConditionalGeneration.from_pretrained(settings["model"], config=config)
    names, parents, _, _ = label_catalog()
    model = EHRKnowGen(backbone, len(parents), len(names), settings["prompt_length"],
                      settings["coarse_weight"], fusion_mode=settings.get("fusion_mode", "legacy"))
    if checkpoint:
        if settings.get("fusion_mode", "legacy") != checkpoint["settings"].get("fusion_mode", "legacy"):
            raise ValueError("Checkpoint fusion mode mismatch; do not silently change the trained architecture")
        if checkpoint["fine_names"] != names or checkpoint["coarse_names"] != parents:
            raise ValueError("Checkpoint label catalog mismatch")
        model.load_state_dict(checkpoint["state_dict"])
    return model.to(settings["device"])


def bundle(model, settings, **extra):
    names, parents, _, _ = label_catalog()
    return {"state_dict": model.state_dict(), "settings": dict(settings) | {"fusion_mode": model.fusion_mode},
            "backbone_config": model.backbone.config.to_dict(),
            "fine_names": names, "coarse_names": parents, **extra}


def atomic_save(payload, path):
    temporary = Path(str(path) + ".tmp")
    torch.save(payload, temporary)
    temporary.replace(path)


@torch.no_grad()
def decoder_contract(model, batch, knowledge):
    """Check causal training and cached decoding against the same custom encoder memory."""
    model.eval()
    memory, mask, _, _ = model.encode(batch["modalities"], **knowledge)
    encoder = BaseModelOutput(last_hidden_state=memory)
    shifted = model.backbone._shift_right(batch["labels"])
    full = model.backbone(encoder_outputs=encoder, attention_mask=mask,
                          decoder_input_ids=shifted, use_cache=False).logits
    prefix = model.backbone(encoder_outputs=encoder, attention_mask=mask,
                            decoder_input_ids=shifted[:, :2], use_cache=False).logits
    error = float((full[:, :2] - prefix).abs().max())
    cached = model.backbone.generate(encoder_outputs=encoder, attention_mask=mask,
                                     max_new_tokens=12, do_sample=False, use_cache=True)
    uncached = model.backbone.generate(encoder_outputs=encoder, attention_mask=mask,
                                       max_new_tokens=12, do_sample=False, use_cache=False)
    same = torch.equal(cached, uncached)
    result = {"causal_prefix_max_error": error, "cached_uncached_equal": same}
    if error > 1e-3 or not same:
        raise RuntimeError(f"Decoder contract failed: {result}")
    return result


@torch.no_grad()
def assess(model, records, tokenizer, knowledge, settings, destination=None):
    model.eval()
    names, _, _, _ = label_catalog()
    truths, predictions, authors_predictions, rows = [], [], [], []
    total_loss, total_gen, total_coarse = 0.0, 0.0, 0.0
    bs = settings["batch_size"]
    for start in range(0, len(records), bs):
        selected = records[start:start + bs]
        batch = make_batch(selected, tokenizer, settings["device"],
                           tuple(settings["max_lengths"]), settings["target_length"])
        losses = model(**batch, **knowledge)
        total_loss += float(losses["loss"]) * len(selected)
        total_gen += float(losses["generation_loss"]) * len(selected)
        total_coarse += float(losses["coarse_loss"]) * len(selected)
        generated = model.generate(batch["modalities"], **knowledge,
                                   max_new_tokens=settings["target_length"],
                                   num_beams=settings.get("beams", 1), do_sample=False, use_cache=True)
        texts = tokenizer.batch_decode(generated, skip_special_tokens=True)
        for i, (record, text) in enumerate(zip(selected, texts)):
            matched, unknown = parse_prediction(text, names)
            # Report the released trainer's substring scoring separately, never replace strict scoring.
            authors = {name for name in names if name in text}
            truths.append(set(record["labels"]))
            predictions.append(matched)
            authors_predictions.append(authors)
            rows.append({"case": start + i, "truth": record["labels"], "text": text,
                         "matched": sorted(matched), "unknown": unknown,
                         "authors_substring_matched": sorted(authors),
                         "coarse_probabilities": losses["coarse_logits"][i].sigmoid().cpu().tolist()})
        if start and start % (bs * 100) == 0:
            print(json.dumps({"evaluation_cases": start, "total": len(records)}), flush=True)
    result = evaluate_sets(truths, predictions, names)
    result.update(unknown_fragments=sum(len(r["unknown"]) for r in rows), cases=len(records),
                  loss=total_loss / len(records), generation_loss=total_gen / len(records),
                  coarse_loss=total_coarse / len(records),
                  authors_substring=evaluate_sets(truths, authors_predictions, names))
    if destination:
        Path(destination).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return result


def preflight(train_path, output, pilot_checkpoint=None):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(2019)
    records = read_records(train_path)[:8]
    settings = {"model": "t5-small", "device": "cuda" if torch.cuda.is_available() else "cpu",
                "dropout": 0.1, "prompt_length": 8, "coarse_weight": 1.0,
                "batch_size": 2, "max_lengths": [256, 64, 64], "target_length": 512, "beams": 1}
    tokenizer = AutoTokenizer.from_pretrained(settings["model"])
    checkpoint = torch.load(pilot_checkpoint, map_location="cpu", weights_only=True) if pilot_checkpoint else None
    model = construct(settings, checkpoint)
    knowledge = knowledge_tokens(tokenizer, settings["device"])
    contract_batch = make_batch(records[:2], tokenizer, settings["device"],
                                tuple(settings["max_lengths"]), settings["target_length"])
    contract = decoder_contract(model, contract_batch, knowledge)
    print("DECODER CONTRACT", json.dumps(contract), flush=True)
    before = assess(model, records, tokenizer, knowledge, settings, output / "before.jsonl")
    optimizer = torch.optim.Adam(model.parameters(), lr=3e-4)
    after = before
    for step in range(1600):
        model.train()
        batch_records = [records[(step * 2 + j) % len(records)] for j in range(2)]
        batch = make_batch(batch_records, tokenizer, settings["device"], tuple(settings["max_lengths"]),
                           settings["target_length"])
        optimizer.zero_grad(set_to_none=True)
        loss = model(**batch, **knowledge)["loss"]
        if not torch.isfinite(loss):
            raise FloatingPointError("Nonfinite diagnostic loss")
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
        optimizer.step()
        if (step + 1) % 100 == 0:
            after = assess(model, records, tokenizer, knowledge, settings, output / "after.jsonl")
            print(json.dumps({"diagnostic_step": step + 1, "memorization_f1": after["micro_f1"],
                              "generation_loss": after["generation_loss"]}), flush=True)
            if after["micro_f1"] >= .5 and after["generation_loss"] < before["generation_loss"] * .65:
                break
    passed = after["micro_f1"] > 0 and after["generation_loss"] < before["generation_loss"] * .65
    summary = {"passed": passed, "steps": step + 1, "before": before, "after": after,
               "decoder_contract": contract,
               "interpretation": "train-set memorization diagnostic only; not validation/test performance",
               "pilot_checkpoint_loaded": bool(pilot_checkpoint)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    del model, optimizer, checkpoint
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    if not passed:
        raise RuntimeError("Memorization preflight failed; inspect raw predictions before full training")


def train(args):
    start_time = time.monotonic()
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    train_records, validation, test = [read_records(Path(args.data) / f"{s}.jsonl")
                                       for s in ("train", "validation", "test")]
    require_disjoint(train_records, validation, test)
    settings = vars(args).copy()
    settings["model"] = "t5-small"
    settings["device"] = "cuda" if torch.cuda.is_available() else "cpu"
    settings.update(prompt_length=8, coarse_weight=1.0, dropout=args.dropout, beams=1)
    settings["data_sha256"] = {}
    for split_name in ("train", "validation", "test"):
        digest = hashlib.sha256()
        with (Path(args.data) / f"{split_name}.jsonl").open("rb") as source:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
        settings["data_sha256"][split_name] = digest.hexdigest()
    random.seed(args.seed)
    torch.manual_seed(args.seed)
    checkpoint = torch.load(args.resume, map_location="cpu", weights_only=True) if args.resume else None
    if checkpoint:
        for key in ("max_lengths", "target_length", "lr", "batch_size", "seed", "dropout", "data_sha256"):
            if settings[key] != checkpoint["settings"][key]:
                raise ValueError(f"Resume configuration differs: {key}")
    elif (output / "last.pt").exists():
        raise FileExistsError("Use --resume to continue an existing full run")
    tokenizer = AutoTokenizer.from_pretrained(settings["model"])
    tokenizer.save_pretrained(output / "tokenizer")
    # Validate every target before spending GPU time; never silently truncate truth.
    _, _, codes, _ = label_catalog()
    for split_records in (train_records, validation, test):
        for r in split_records:
            target = "; ".join(name for name in codes if name in r["labels"])
            if len(tokenizer(target)["input_ids"]) > args.target_length:
                raise ValueError("Target too long; increase --target-length")
    model = construct(settings, checkpoint)
    model.backbone.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.backbone.config.use_cache = False
    optimizer = torch.optim.Adam(model.parameters(), lr=args.lr)
    if checkpoint:
        optimizer.load_state_dict(checkpoint["optimizer"])
        torch.set_rng_state(checkpoint["torch_rng"])
        if torch.cuda.is_available() and checkpoint.get("cuda_rng") is not None:
            torch.cuda.set_rng_state_all(checkpoint["cuda_rng"])
    epoch_start = checkpoint.get("epoch", 0) if checkpoint else 0
    cursor_start = checkpoint.get("cursor", 0) if checkpoint else 0
    best = checkpoint.get("best", -1.0) if checkpoint else -1.0
    best_loss = checkpoint.get("best_loss", float("inf")) if checkpoint else float("inf")
    stale = checkpoint.get("stale", 0) if checkpoint else 0
    knowledge = knowledge_tokens(tokenizer, settings["device"])
    (output / "settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    status = "epoch_limit"
    history_path = output / "history.jsonl"
    for epoch in range(epoch_start, args.epochs):
        model.train()
        order = list(range(len(train_records)))
        random.Random(args.seed + epoch).shuffle(order)
        total_loss, count = 0.0, 0
        interrupted = False
        for cursor in range(cursor_start if epoch == epoch_start else 0, len(order), args.batch_size):
            if time.monotonic() - start_time > args.hours * 3600:
                status, interrupted = "time_budget_checkpointed", True
                break
            batch = make_batch([train_records[i] for i in order[cursor:cursor + args.batch_size]],
                               tokenizer, settings["device"], tuple(args.max_lengths), args.target_length)
            optimizer.zero_grad(set_to_none=True)
            loss = model(**batch, **knowledge)["loss"]
            if not torch.isfinite(loss):
                raise FloatingPointError("Nonfinite full training loss")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
            optimizer.step()
            n = batch["labels"].shape[0]
            count += n
            total_loss += float(loss.detach()) * n
            if (cursor // args.batch_size + 1) % 100 == 0:
                print(json.dumps({"epoch": epoch + 1, "admissions": cursor + n,
                                  "train_loss": total_loss / count,
                                  "elapsed_minutes": (time.monotonic() - start_time) / 60}), flush=True)
            if (cursor // args.batch_size + 1) % 500 == 0:
                atomic_save(bundle(model, settings, optimizer=optimizer.state_dict(), epoch=epoch,
                                   cursor=cursor + n, best=best, best_loss=best_loss, stale=stale,
                                   torch_rng=torch.get_rng_state(),
                                   cuda_rng=torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None),
                            output / "last.pt")
        next_cursor = cursor if interrupted else 0
        next_epoch = epoch if interrupted else epoch + 1
        if not interrupted:
            metrics = assess(model, validation, tokenizer, knowledge, settings,
                             output / "validation-predictions.jsonl")
            metrics.update(epoch=epoch + 1, train_loss=total_loss / max(count, 1),
                           elapsed_minutes=(time.monotonic() - start_time) / 60)
            with history_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(metrics) + "\n")
            print(json.dumps(metrics), flush=True)
            improved = metrics["micro_f1"] > best or (metrics["micro_f1"] == best and metrics["loss"] < best_loss)
            if improved:
                best, best_loss, stale = metrics["micro_f1"], metrics["loss"], 0
                atomic_save(bundle(model, settings, epoch=epoch + 1, validation=metrics), output / "best.pt")
                (output / "best-validation.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
            else:
                stale += 1
        atomic_save(bundle(model, settings, optimizer=optimizer.state_dict(), epoch=next_epoch,
                           cursor=next_cursor, best=best, best_loss=best_loss, stale=stale,
                           torch_rng=torch.get_rng_state(),
                           cuda_rng=torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None),
                    output / "last.pt")
        if interrupted:
            break
        if stale >= args.patience:
            status = "early_stopped"
            break
    del optimizer, model, checkpoint
    gc.collect()
    torch.cuda.empty_cache()
    if (output / "best.pt").exists():
        best_checkpoint = torch.load(output / "best.pt", map_location="cpu", weights_only=True)
        model = construct(settings, best_checkpoint)
        result = assess(model, test, tokenizer, knowledge, settings, output / "test-predictions.jsonl")
        (output / "test-metrics.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print("TEST", json.dumps(result), flush=True)
    summary = {"status": status, "best_validation_micro_f1": best,
               "elapsed_minutes": (time.monotonic() - start_time) / 60,
               "counts": {"train": len(train_records), "validation": len(validation), "test": len(test)},
               "reproduction": "full eligible cohort, documented protocol gaps; not exact author cohort"}
    (output / "run-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--resume")
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--patience", type=int, default=5)
    parser.add_argument("--hours", type=float, default=4.5)
    parser.add_argument("--batch-size", type=int, default=3)
    parser.add_argument("--lr", type=float, default=5e-5)
    parser.add_argument("--dropout", type=float, default=.1)
    parser.add_argument("--fusion-mode", choices=["legacy", "scale_preserving"], default="legacy")
    parser.add_argument("--max-lengths", nargs=3, type=int, default=[1024, 128, 128])
    parser.add_argument("--target-length", type=int, default=512)
    parser.add_argument("--seed", type=int, default=2019)
    args = parser.parse_args()
    if min(args.epochs, args.patience, args.batch_size, args.hours, args.lr,
           args.target_length, *args.max_lengths) <= 0:
        parser.error("Positive training settings required")
    if not 0 <= args.dropout < 1:
        parser.error("Dropout must be in [0, 1)")
    train(args)
