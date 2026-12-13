# Full admission run

Requested: the paper's whole-admission diagnosis task, no pilot sampling cap.
Kernel: https://www.kaggle.com/code/trnnguynthinnh/ehr-knowgen-full-admission-training
Private; attached raw dataset and completed pilot checkpoint.

## Scope and evidence

The pilot completed on Tesla T4: 285 train / 35 validation / 36 test admissions,
one epoch, strict F1 zero. It did not save prediction strings. The full job first
rebuilds the same pilot cohort, loads its checkpoint and saves prediction strings
before/after isolated memorization on eight training cases. This verifies that
the model/tokenizer/parser can learn exact names; these are diagnostic training
scores, not held-out performance. Diagnostic weights are discarded before full training.

The full job processes every admission carrying at least one released target
code, having non-error medical notes, and present in the cited benchmark's
patient list. No 600-row cap, no 48-hour cutoff. All three modalities are real.

## What matches published/released information

- Shared T5-small, hidden dimension 512, separate modality and knowledge prompts.
- Prompt length 8 and lambda 1 from released trainer.
- Forty-eight diagnosis/procedure labels and five parent groups, released names.
- English alphabetic notes/events, released stopword file, unique clinical events.
- Numeric signs: 1.5 IQR fences fit only on train, grouped by source/item/unit.
- Includes CHARTEVENTS and LABEVENTS, using ready numeric mappings from the
  MIMIC benchmark cited as reference 41.
- Uses that benchmark's published test flags. The paper's actual cohort-specific
  split IDs are not supplied, so equivalence to its test set is not established.
- Version 2 used Adam LR 1e-5 and dropout .3 from the comparative-model paragraph.
  The subsequent audit found this does not match the released proposed-model
  trainer (Adam 5e-5, T5-small default dropout .1). See the correction below.
- Released trainer batch size 3. Greedy decoding (one beam), as in its active code.
- Micro/Macro Precision, Recall, F1, subset accuracy. Strict semicolon matching
  and released-trainer substring scoring are reported separately.

## Details that prevent an exact replication claim

- The author dataloader is missing; cohort selection, exact note selection,
  temporal aggregation and item selection are not completely specified.
- Full job merges associated notes, prioritizes discharge notes then timestamps,
  and retains at most 120000 cleaned characters. Retrospective notes can contain
  diagnosis terms. This is not the earlier prospective 48h task.
- Twelve numeric benchmark variable groups are selected; distributions remain
  separate per ITEMID/unit, without guessing cross-unit conversions. All distinct
  low/normal/high signs observed in the encounter are retained.
- Ten percent of non-test patients form an inner validation split for selection.
  The published outer flags are approximately 4:1, not exact admission counts.
- Conv1d kernel/channels and per-disease-name pooling remain reconstruction
  choices because paper and released average-pooling code differ.
- Kaggle T4 has ~14.56GiB usable VRAM; paper used two A100-80GB GPUs. Full run
  uses token limits 1024/128/128, target limit 512 and gradient checkpointing.
  This is shorter than the released trainer's 10000-token ceiling.
- Up to 50 epochs, patience 5, four-hour training budget. Budget stop is recorded
  as `time_budget_checkpointed`, never claimed as convergence. Quota at launch
  was approximately 5h55 remaining out of a 6-hour allowance.
- Main model only. Baselines, ablations, sensitivity sweeps and N2C2 are not part
  of this job. Published scores are reference rows, not rerun results.

## Outputs

- `diagnostics/summary.json`, before/after raw label predictions.
- `full-prepared/manifest.json`: counts, preprocessing, resource hashes, IQR fences.
- `full-run/history.jsonl`, best-validation/test metrics, raw test predictions.
- `full-run/best.pt` and `last.pt`: last includes optimizer, cursor and RNG state.
- `full-run/report/table2_metrics.csv`, `results.md`, learning curves,
  per-label CSV/F1 plot, least-common-label summaries, coarse score heatmap.
- Patient text JSONL and temporary SQLite are removed from version outputs.

`build_full_notebook.py` bundles reviewed code/resources, with a payload hash,
into `kaggle-full/ehr_knowgen_full.ipynb`. Pilot notebook is retained separately.
Benchmark resource license is included in `resources/MIMIC_BENCHMARK_LICENSE`.

## Audit and configuration correction (2026-10-31)

The full epoch-three checkpoint was downloaded and tested directly. On three
explicitly synthetic inputs it emitted raw IDs `[0,1]` (decoder start then EOS),
with EOS probability 0.5098-0.7086 at the first token. This establishes the immediate
mechanism of empty decoding on those inputs, not the cause of the learned bias.

All 48 label names round-trip through the tokenizer. Cached and uncached greedy
outputs match; teacher-forced prefix logits agree within 7.63e-6. With the same
dropout RNG seed, gradient checkpointing enabled/disabled gives identical loss
and gradients (relative gradient error 0, no missing gradients). A train-only
Kaggle audit is additionally reconstructing 32 original training admissions,
using frozen original IQR thresholds, and running bounded T5/learning-rate controls.

Source inspection found a training-configuration mismatch: the released
`trainer_mimic_ehrknowgen.py:488` sets Adam LR to 5e-5, and its model loads
T5-small without changing dropout (upstream config .1). The 1e-5/.3 paragraph
in the article describes comparative models; applying it as the proposed-model
configuration was not faithful to the released trainer.

Local `full_train.py` now defaults to 5e-5 and exposes `--dropout` (default .1),
and the full notebook builder explicitly requests those settings. This corrected
full recipe has not been launched. Completed version-two metrics and checkpoint
remain unchanged; they still describe the old 1e-5/.3 run. The config mismatch
alone does not prove it explains all zero F1; the bounded controls investigate that.

## Resume

Regenerate the same prepared dataset from the same raw dataset version, seed and
resources. Run `full_train.py` with the same settings and `--resume last.pt`.
Data SHA256 and critical training settings must match. Carry over the preceding
`best.pt`, `best-validation.json`, and `history.jsonl` into the run directory so
model selection and learning curves retain the earlier history. No test-driven tuning.
For a faithful resume of version 2, explicitly pass `--lr 1e-5 --dropout .3`;
the corrected defaults intentionally do not silently change a legacy checkpoint's settings.

## Diagnostic finding and version 2

Version 1 deliberately stopped at its gate after 400 diagnostic steps. Raw
predictions repeated tokens (`classified`, `iron`, `other`) rather than emitting
valid complete labels. Generation loss fell from 8.3631 to 1.6472; strict and
substring F1 stayed zero. This rules out a delimiter-only explanation, but does
not by itself prove the underlying cause.

Version 2 checks decoder causality (teacher-forced prefix logits against prefix-only
logits) and equality of cached/uncached greedy decoding using custom encoder memory.
It allows up to 1600 diagnostic steps, still scores exact names and stops before
full training if the model cannot memorize the small training subset. It enables
decoder cache explicitly for evaluation while keeping training checkpointing.
No published/test score is optimized to pass this gate.

Version 2 live evidence: Kaggle T4 causal-prefix maximum error was
0.0004799366 (<0.001); cached/uncached greedy outputs matched. The isolated
eight-training-case diagnostic reached strict micro F1 0.6667 and generation
loss 0.3545 at 600 steps and passed. Full-admission preprocessing then started.
This is not a held-out score and the diagnostic weights are discarded.

Full preprocessing live count: 21,836 admissions / 17,016 patients. This differs
from the paper's 22,220 / 19,017; no subsampling/duplication is used to force a match.

## Retrieved results (2026-10-31)

Kaggle version 2 reports COMPLETE, but training status is
`time_budget_checkpointed`, not convergence. Training completed three epochs and
part of epoch four, then evaluated the selected epoch-three checkpoint on test.
The training/evaluation process took 248.08 minutes (excluding preparation).

- Admissions: train 16,610; validation 1,916; test 3,310.
- Train loss by complete epoch: 9.7308, 7.8281, 7.0237.
- Validation loss: 7.1985, 6.3976, 6.0135; strict micro/macro F1 zero throughout.
- Test strict precision/recall/F1 and subset accuracy: all zero.
- Released-trainer substring metrics: also all zero, so delimiter matching alone
  does not explain the result.
- Of 3,310 test predictions, 3,181 decoded to empty text; the other 129 were
  unmatched fragments (commonly `spec`, `a`, `i`). No recognized label set.
- Log contains no traceback or CUDA out-of-memory error.

This is a failed diagnosis-generation result, despite decreasing teacher-forced
loss. It is not a successful reproduction of the paper. The cause of empty/partial
generation is not established by these outputs; do not assume more epochs alone
will resolve it. Inspect decoder/EOS behavior and compare a plain T5 control before
committing another long GPU run. Downloaded reports and metrics are under
`D:/CODE/KhoaLuan/tmp/ehr-full-v2-results/` (checkpoints remain on Kaggle).

## Validation before upload

Eight tests passed; lint passed; typecheck passed for eight source modules.
Tests cover full-visit discharge retention, published patient split, leading-zero
ICD namespaces, train-only lab thresholds, gradient flow, padding, generation,
catalog mismatch rejection, checkpoint serialization, decoder causality/cache
equivalence and real/reference row separation.
Notebook schema and all code-cell compilation passed. These checks do not imply
that the long GPU job has converged or reproduces the reported paper scores.

## Full scale-preserving run submitted (2026-10-31)

User authorized full training after the paired fusion verification passed.
Private new kernel (older failed run and paired trial retained):
https://www.kaggle.com/code/trnnguynthinnh/ehr-knowgen-full-fusion-training

Version 1 submitted. Fresh T5-small, explicit `--fusion-mode scale_preserving`,
Adam 5e-5/dropout .1, batch 3, input lengths 1024/128/128, target 512, prompts 8,
lambda 1. Full eligible cohort; expected train/validation/test 16610/1916/3310.
The original manifest's counts/resource hashes/train-only IQR thresholds must match
before training. Attached paired trial must have a passing verdict and equal
initial parameter hashes. Small-trial weights are not carried into full training.

Training: up to 50 epochs, validation patience 5, 3.75-hour training budget.
Kaggle session limit: 18000 seconds (5 hours). Available GPU quota checked before
submission: about 5h07m. Reserve covers preparation, validation/test and reports;
time-budget stop is not convergence. Last checkpoint includes optimizer and RNG
state for continuation. Best checkpoint selected on validation; test after selection.

Build with `python build_full_notebook.py --scale-preserving` into
`kaggle-full-fusion/`. Notebook schema/code, lint and model/trainer typecheck passed.
Model/trainer code matches the paired trial that passed 12 tests. Full-run results
are pending; submission is not a successful reproduction of the paper.
