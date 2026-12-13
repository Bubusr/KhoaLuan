"""Checkpoint and gradient diagnostics on explicitly synthetic inputs, not performance."""
import argparse
import json
from pathlib import Path

import torch
from transformers import AutoTokenizer
from transformers.modeling_outputs import BaseModelOutput

from data import label_catalog, make_batch
from full_train import construct, decoder_contract, knowledge_tokens


def gradient_parity(model, batch, knowledge):
    model.backbone.config.use_cache = False
    model.train()
    model.backbone.gradient_checkpointing_disable()
    model.zero_grad(set_to_none=True)
    torch.manual_seed(123)
    normal_loss = model(**batch, **knowledge)["loss"]
    normal_loss.backward()
    normal = {n: p.grad.detach().cpu().clone() for n, p in model.named_parameters() if p.grad is not None}
    model.zero_grad(set_to_none=True)
    model.backbone.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    torch.manual_seed(123)
    checkpoint_loss = model(**batch, **knowledge)["loss"]
    checkpoint_loss.backward()
    error, reference, missing = 0.0, 0.0, []
    groups = {}
    for name, parameter in model.named_parameters():
        if name not in normal or parameter.grad is None:
            missing.append(name)
            continue
        grad = parameter.grad.detach().cpu()
        error += float((grad - normal[name]).square().sum())
        reference += float(normal[name].square().sum())
        group = name.split(".")[0]
        groups[group] = groups.get(group, 0.0) + float(grad.square().sum())
    model.zero_grad(set_to_none=True)
    model.backbone.gradient_checkpointing_disable()
    return {"normal_loss": float(normal_loss.detach()), "checkpoint_loss": float(checkpoint_loss.detach()),
            "relative_gradient_l2_error": (error / max(reference, 1e-30)) ** .5,
            "missing_gradients": missing, "gradient_l2_by_group": {k: v ** .5 for k, v in groups.items()}}


def inspect_checkpoint(checkpoint_path, tokenizer_path, destination):
    torch.set_num_threads(2)
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    settings = checkpoint["settings"] | {"device": "cuda" if torch.cuda.is_available() else "cpu"}
    tokenizer = AutoTokenizer.from_pretrained(tokenizer_path, local_files_only=True)
    model = construct(settings, checkpoint)
    model.eval()
    knowledge = knowledge_tokens(tokenizer, settings["device"])
    names, _, _, _ = label_catalog()
    roundtrip = [n for n in names if tokenizer.decode(tokenizer(n)["input_ids"], skip_special_tokens=True) != n]
    records = [{"subject_id": "synthetic", "hadm_id": "synthetic", "notes": text,
                "events": "normal saline", "labs": "normal glucose", "labels": ["anemia unspecified"]}
               for text in ("Patient has anemia unspecified.", "Patient has diabetes and kidney disease.",
                            "The patient received treatment and was discharged home.")]
    outputs = []
    with torch.no_grad():
        for record in records:
            batch = make_batch([record], tokenizer, settings["device"], (32, 16, 16), 64)
            memory, mask, _, _ = model.encode(batch["modalities"], **knowledge)
            encoder = BaseModelOutput(last_hidden_state=memory)
            first = model.backbone(encoder_outputs=encoder, attention_mask=mask,
                                   decoder_input_ids=torch.full((1, 1), model.backbone.config.decoder_start_token_id,
                                                                device=memory.device), use_cache=False).logits[0, 0]
            probs = first.softmax(-1)
            top = probs.topk(5)
            raw = model.generate(batch["modalities"], **knowledge, max_new_tokens=24, use_cache=True)
            teacher = model.backbone(encoder_outputs=encoder, attention_mask=mask, labels=batch["labels"],
                                     use_cache=False)
            active = batch["labels"] != -100
            outputs.append({"input_kind": "synthetic", "raw_ids": raw[0].tolist(),
                            "decoded": tokenizer.decode(raw[0], skip_special_tokens=True),
                            "eos_probability_at_start": float(probs[tokenizer.eos_token_id]),
                            "gold_first_probability": float(probs[batch["labels"][0, 0]]),
                            "top5": [{"id": int(i), "token": tokenizer.decode([int(i)]), "prob": float(v)}
                                     for i, v in zip(top.indices, top.values)],
                            "teacher_loss": float(teacher.loss),
                            "teacher_token_accuracy": float((teacher.logits.argmax(-1)[active] == batch["labels"][active]).float().mean())})
    batch = make_batch(records[:1], tokenizer, settings["device"], (32, 16, 16), 64)
    contract = decoder_contract(model, batch, knowledge)
    parity = gradient_parity(model, batch, knowledge)
    report = {"scope": "synthetic-input checkpoint integrity audit; not EHR validation performance",
              "epoch": checkpoint.get("epoch"), "settings": settings,
              "nonfinite_parameter_tensors": [n for n, p in model.named_parameters() if not torch.isfinite(p).all()],
              "label_tokenizer_roundtrip_failures": roundtrip,
              "token_ids": {"pad": tokenizer.pad_token_id, "eos": tokenizer.eos_token_id,
                            "decoder_start": model.backbone.config.decoder_start_token_id},
              "synthetic_predictions": outputs, "decoder_contract": contract, "gradient_parity": parity}
    Path(destination).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"roundtrip_failures": roundtrip, "decoder_contract": contract,
                      "gradient_parity": parity, "synthetic_predictions": outputs}, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--tokenizer", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    inspect_checkpoint(args.checkpoint, args.tokenizer, args.output)
