"""Train/evaluate prepared JSONL; smoke uses random tiny T5 without downloads."""
import argparse
import json
import random
from pathlib import Path

import torch
from transformers import AutoTokenizer, T5Config, T5ForConditionalGeneration

from data import label_catalog, make_batch, read_records, require_disjoint
from metrics import evaluate_sets, parse_prediction
from model import EHRKnowGen


def smoke():
    torch.manual_seed(2019)
    backbone = T5ForConditionalGeneration(T5Config(
        vocab_size=64, d_model=32, d_ff=64, d_kv=8, num_heads=4,
        num_layers=1, num_decoder_layers=1, dropout_rate=0.0,
        decoder_start_token_id=0, pad_token_id=0, eos_token_id=1))
    model = EHRKnowGen(backbone, n_coarse=2, n_fine=3, prompt_length=2)
    def tokens(n, length):
        ids = torch.randint(2, 64, (n, length))
        mask = torch.ones_like(ids)
        mask[:, -1] = 0
        ids[:, -1] = 0
        return {"input_ids": ids, "attention_mask": mask}
    batch = {"modalities": {k: tokens(2, 5) for k in ("notes", "events", "labs")},
             "fine": tokens(3, 4), "coarse": tokens(2, 4),
             "labels": torch.tensor([[3, 4, 1, -100], [5, 1, -100, -100]]),
             "coarse_targets": torch.tensor([[1., 0.], [0., 1.]])}
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
    output = model(**batch)
    assert torch.isfinite(output["loss"])
    output["loss"].backward()
    for name, parameter in model.named_parameters():
        if parameter.requires_grad:
            assert parameter.grad is not None and torch.isfinite(parameter.grad).all(), name
    optimizer.step()
    model.eval()
    inputs = {k: batch[k] for k in ("modalities", "fine", "coarse")}
    generated = model.generate(**inputs, max_new_tokens=5)
    assert generated.shape[0] == 2
    print(json.dumps({"smoke": "passed", "loss": float(output["loss"].detach()),
                      "generated_shape": list(generated.shape), "pretrained": False}))
    return model, batch


@torch.no_grad()
def evaluate(model, records, tokenizer, knowledge, settings):
    model.eval()
    predictions, unknown = [], 0
    names, _, _, _ = label_catalog()
    for start in range(0, len(records), settings["batch_size"]):
        batch = make_batch(records[start:start + settings["batch_size"]], tokenizer,
                           settings["device"], tuple(settings["max_lengths"]),
                           settings["target_length"])
        generated = model.generate(batch["modalities"], **knowledge,
                                   max_new_tokens=settings["target_length"], do_sample=False)
        for text in tokenizer.batch_decode(generated, skip_special_tokens=True):
            labels, unmatched = parse_prediction(text, names)
            predictions.append(labels)
            unknown += len(unmatched)
    result = evaluate_sets([set(r["labels"]) for r in records], predictions, names)
    result["unknown_fragments"] = unknown
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["smoke", "validate", "train", "evaluate"])
    parser.add_argument("--train")
    parser.add_argument("--validation")
    parser.add_argument("--test")
    parser.add_argument("--checkpoint")
    parser.add_argument("--metrics-output")
    parser.add_argument("--output", default="runs/first")
    parser.add_argument("--model", default="t5-small")
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--lr", type=float, default=1e-5)
    parser.add_argument("--prompt-length", type=int, default=8)
    parser.add_argument("--coarse-weight", type=float, default=1.0)
    parser.add_argument("--max-lengths", type=int, nargs=3, default=[512, 128, 128])
    parser.add_argument("--target-length", type=int, default=512)
    parser.add_argument("--seed", type=int, default=2019)
    args = parser.parse_args()
    if args.command == "smoke":
        smoke()
        return
    if min(args.batch_size, args.epochs, args.prompt_length, args.target_length,
           *args.max_lengths) < 1 or args.lr <= 0 or args.coarse_weight < 0:
        parser.error("Lengths, batch size, epochs and LR must be positive; weight nonnegative")
    if args.command in ("validate", "train"):
        if not args.train or not args.validation:
            parser.error("--train and --validation required")
        train, validation = read_records(args.train), read_records(args.validation)
        test = read_records(args.test) if args.test else []
        require_disjoint(train, validation, test)
        print(json.dumps({"train": len(train), "validation": len(validation), "test": len(test)}))
        if args.command == "validate":
            return
        if args.checkpoint:
            parser.error("Resume is not implemented; evaluate supports --checkpoint")
    else:
        if not args.checkpoint or not args.test:
            parser.error("--checkpoint and --test required")
        test = read_records(args.test)

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    settings = vars(args).copy()
    checkpoint = None
    if args.command == "evaluate":
        checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
        settings = checkpoint["settings"] | {"device": args.device, "batch_size": args.batch_size}
    tokenizer = AutoTokenizer.from_pretrained(settings["model"])
    if checkpoint:
        backbone = T5ForConditionalGeneration(T5Config.from_dict(checkpoint["backbone_config"]))
    else:
        backbone = T5ForConditionalGeneration.from_pretrained(settings["model"])
    names, parents, _, _ = label_catalog()
    if checkpoint and (names != checkpoint["fine_names"] or parents != checkpoint["coarse_names"]):
        raise ValueError("Checkpoint label catalog differs from current catalog")
    model = EHRKnowGen(backbone, len(parents), len(names), settings["prompt_length"],
                      settings["coarse_weight"]).to(args.device)
    knowledge = {key: tokenizer(values, padding=True, return_tensors="pt").to(args.device)
                 for key, values in (("fine", names), ("coarse", parents))}
    if checkpoint:
        model.load_state_dict(checkpoint["state_dict"])
        result = evaluate(model, test, tokenizer, knowledge, settings)
        print(json.dumps(result, indent=2), flush=True)
        if args.metrics_output:
            Path(args.metrics_output).write_text(json.dumps(result, indent=2), encoding="utf-8")
        return
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    if (output / "best.pt").exists() or (output / "metrics.jsonl").exists():
        raise FileExistsError("Output already contains a run; choose another --output")
    (output / "settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    tokenizer.save_pretrained(output / "tokenizer")
    optimizer = torch.optim.Adam(model.parameters(), lr=args.lr)
    best = -1.0
    for epoch in range(args.epochs):
        model.train()
        order = train.copy()
        random.shuffle(order)
        total_loss, count = 0.0, 0
        for start in range(0, len(order), args.batch_size):
            batch = make_batch(order[start:start + args.batch_size], tokenizer, args.device,
                               tuple(args.max_lengths), args.target_length)
            optimizer.zero_grad(set_to_none=True)
            loss = model(**batch, **knowledge)["loss"]
            if not torch.isfinite(loss):
                raise FloatingPointError("Non-finite training loss")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
            optimizer.step()
            n = batch["labels"].shape[0]
            total_loss += float(loss.detach()) * n
            count += n
            if count % (args.batch_size * 20) == 0:
                print(json.dumps({"epoch": epoch + 1, "trained": count,
                                  "running_loss": total_loss / count}), flush=True)
        result = evaluate(model, validation, tokenizer, knowledge, settings)
        result.update(epoch=epoch + 1, train_loss=total_loss / count)
        print(json.dumps(result), flush=True)
        with (output / "metrics.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(result) + "\n")
        if result["micro_f1"] > best:
            best = result["micro_f1"]
            torch.save({"state_dict": model.state_dict(), "settings": settings,
                        "backbone_config": backbone.config.to_dict(),
                        "fine_names": names, "coarse_names": parents}, output / "best.pt")
    # Test only through the explicit evaluate command after selecting on validation.


if __name__ == "__main__":
    main()
