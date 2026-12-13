"""Export real metrics and paper reference separately, with reproducibility notes."""
import argparse
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from data import label_catalog

KEYS = ["micro_precision", "micro_recall", "micro_f1", "macro_precision", "macro_recall",
        "macro_f1", "subset_accuracy"]
PUBLISHED = dict(zip(KEYS, [.2742, .3228, .2965, .2354, .2537, .2376, .3813]))


def export_report(run: Path, prepared: Path):
    output = run / "report"
    output.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((prepared / "manifest.json").read_text(encoding="utf-8"))
    status = json.loads((run / "run-summary.json").read_text(encoding="utf-8"))
    settings = json.loads((run / "settings.json").read_text(encoding="utf-8"))
    if not (run / "test-metrics.json").exists():
        (output / "INCOMPLETE.md").write_text(
            "No selected checkpoint/test metrics yet. Resume from last.pt.\n" + json.dumps(status, indent=2),
            encoding="utf-8")
        return
    actual = json.loads((run / "test-metrics.json").read_text(encoding="utf-8"))
    with (output / "table2_metrics.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["model", "source", "modality", *KEYS])
        writer.writeheader()
        writer.writerow({"model": "EHR-KnowGen", "source": "paper Table 2, reported reference",
                         "modality": "M,E,L", **PUBLISHED})
        writer.writerow({"model": "EHR-KnowGen reconstruction", "source": "this run, strict delimiter scoring",
                         "modality": "M,E,L", **{k: actual[k] for k in KEYS}})
        writer.writerow({"model": "EHR-KnowGen reconstruction", "source": "this run, released trainer substring scoring",
                         "modality": "M,E,L", **{k: actual["authors_substring"][k] for k in KEYS}})
    predictions = [json.loads(line) for line in (run / "test-predictions.jsonl").read_text(encoding="utf-8").splitlines()]
    names, parents, _, _ = label_catalog()
    train_frequency = dict.fromkeys(names, 0)
    with (prepared / "train.jsonl").open(encoding="utf-8") as f:
        for line in f:
            for name in json.loads(line)["labels"]:
                train_frequency[name] += 1
    per_label: list[dict] = []
    for name in names:
        tp = sum(name in r["truth"] and name in r["matched"] for r in predictions)
        fp = sum(name not in r["truth"] and name in r["matched"] for r in predictions)
        fn = sum(name in r["truth"] and name not in r["matched"] for r in predictions)
        per_label.append({"label": name, "train_frequency": train_frequency[name], "test_support": tp + fn,
                          "precision": tp / (tp + fp) if tp + fp else 0,
                          "recall": tp / (tp + fn) if tp + fn else 0,
                          "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0})
    with (output / "per_label.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(per_label[0]))
        writer.writeheader()
        writer.writerows(per_label)
    rare = sorted(per_label, key=lambda r: (r["train_frequency"], r["label"]))
    rare_result = {f"least_common_{percent}_percent": {
        "labels": max(1, round(len(rare) * percent / 100)),
        "macro_f1": sum(r["f1"] for r in rare[:max(1, round(len(rare) * percent / 100))]) /
                    max(1, round(len(rare) * percent / 100))} for percent in (10, 30)}
    (output / "rare_labels.json").write_text(json.dumps(rare_result, indent=2), encoding="utf-8")
    history = [json.loads(line) for line in (run / "history.jsonl").read_text(encoding="utf-8").splitlines()]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), constrained_layout=True)
    epochs = [h["epoch"] for h in history]
    axes[0].plot(epochs, [h["train_loss"] for h in history], label="Train")
    axes[0].plot(epochs, [h["loss"] for h in history], label="Validation")
    axes[0].set(xlabel="Epoch", ylabel="Loss")
    axes[1].plot(epochs, [h["micro_f1"] for h in history], label="Micro F1")
    axes[1].plot(epochs, [h["macro_f1"] for h in history], label="Macro F1")
    axes[1].set(xlabel="Epoch", ylabel="Validation F1", ylim=(0, 1))
    for ax in axes:
        ax.legend()
        ax.grid(alpha=.2)
    fig.savefig(output / "learning_curves.png", dpi=200)
    fig.savefig(output / "learning_curves.pdf")
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(11, 10), constrained_layout=True)
    ax.barh(range(len(names)), [r["f1"] for r in per_label])
    ax.set_yticks(range(len(names)), names, fontsize=6)
    ax.set(xlabel="Test F1 (strict)", xlim=(0, 1))
    fig.savefig(output / "per_label_f1.png", dpi=200)
    plt.close(fig)
    # Coarse scores are model outputs, not causal evidence or clinical explanations.
    fig, ax = plt.subplots(figsize=(9, 3), constrained_layout=True)
    examples = predictions[:3]
    image = ax.imshow([r["coarse_probabilities"] for r in examples], vmin=0, vmax=1, cmap="Blues")
    ax.set_xticks(range(len(parents)), parents, rotation=20, ha="right", fontsize=7)
    ax.set_yticks(range(len(examples)), [f"Case {i + 1}" for i in range(len(examples))])
    fig.colorbar(image, ax=ax, label="Predicted coarse probability")
    fig.savefig(output / "coarse_case_scores.png", dpi=200)
    plt.close(fig)
    rows = ["| Source | Micro P | Micro R | Micro F1 | Macro P | Macro R | Macro F1 | ACC |",
            "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for label, values in (("Paper (reported)", PUBLISHED), ("This run (strict)", actual),
                          ("This run (author substring)", actual["authors_substring"])):
        rows.append("| " + label + " | " + " | ".join(f"{values[k]:.4f}" for k in KEYS) + " |")
    text = "# EHR-KnowGen full-cohort run\n\n" + "\n".join(rows)
    text += f"\n\nStatus: {status['status']}. Full cohort counts: {json.dumps(manifest['counts'])}.\n"
    text += "\nPaper cohort: 22,220 EHR / 19,017 patients. Scores above are not a paired reproduction comparison.\n"
    text += "\nPaper hardware: two A100 80GB. This run: Kaggle T4; notes/events/labs token budgets " + str(settings["max_lengths"]) + ".\n"
    text += "\nKnown unresolved protocol details:\n" + "\n".join("- " + s for s in manifest["unresolved"])
    text += "\n- Conv width/channel count and label-name pooling are reconstructed, not released settings."
    text += "\n- Training uses validation early stopping/time budget; not the released trainer's 10000-epoch ceiling."
    text += "\n- The released trainer's 10000-token input ceiling cannot be matched at this batch size on T4."
    text += "\n- Baselines, ablations, sensitivity sweeps, and N2C2 are not run in this job; no fabricated rows.\n"
    text += f"\nUnknown generated fragments: {actual['unknown_fragments']}. ACC means exact-set subset accuracy.\n"
    text += "\nThe coarse heatmap shows model scores only. No causal or clinical interpretation is established.\n"
    (output / "results.md").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--prepared", required=True, type=Path)
    args = parser.parse_args()
    export_report(args.run, args.prepared)
