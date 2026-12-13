# Fusion verification — protocol fixed before execution

Kernel: https://www.kaggle.com/code/trnnguynthinnh/ehr-knowgen-fusion-verification

One private, bounded paired experiment. No automatic full run follows it.

- Source cohort and original train-only IQR fences are reconstructed/verified
  against the full run's manifest. Select 128 original training admissions.
- Split those admissions by patient: approximately 75% fit / 25% diagnostic
  holdout, seed 2019. The paper validation/test sets are not used for selection.
- Two arms: `legacy` and `scale_preserving`, both fresh from T5-small. Every
  initial parameter must have the same SHA256; mismatch aborts the trial.
- Same Adam LR 5e-5, dropout .1, batch 2, prompts 8, lambda 1, gradient clipping 1,
  token limits 1024/128/128, target/generation limit 512, greedy decoding.
- Same precomputed minibatch order and training RNG seed 123; exactly 800 updates
  per arm, no early stopping/model selection on intermediate holdout metrics.
- Training probes at 200/400 steps; final full fit/diagnostic evaluation at 800.
- Maximum remote session runtime: 5400 seconds (90 minutes), including preparation.

## Candidate change

Keep the existing LayerNorm and the same trainable parameters. Multiply its fused
output by the per-patient RMS of the encoder representation H, excluding padding.
The reference RMS is detached from autograd; H still receives gradients through
the ordinary fused representation. This prevents a fixed unit activation scale
from replacing the much smaller scale of the pretrained encoder.

This is an experimental stabilization variant, not an assertion that the released
paper uses it. Legacy behavior stays the default. Checkpoints record the fusion
mode and a mode mismatch is rejected on load; legacy checkpoints remain readable.

## Criteria fixed before seeing results

The candidate is validated in this small trial only if all hold:

1. Train exact-name micro F1 is positive.
2. Diagnostic holdout empty-output fraction is <=10% and no worse than legacy.
3. Final diagnostic holdout micro F1 improves over legacy.
4. Final diagnostic holdout generation loss is lower than legacy.
5. Both runs complete with finite losses/gradients and identical initial parameters.

EOS probability, native/memory RMS, coarse loss, gradient norm, raw predictions,
strict F1 and author-style substring metrics are retained. No EOS suppression,
forced labels, minimum output length, sampling or parser relaxation is introduced.

Passing is evidence for this small inner split and one seed. It does not establish
paper-level performance. Failing or only fixing empty outputs is not called a
successful diagnosis model.

## Local verification before upload

12 tests passed; lint/typecheck passed; notebook schema and compilation passed.
New tests check known native scales with extreme padding, detached scale reference,
unchanged legacy formula, checkpoint mode compatibility, patient-disjoint split
and rejection of a zero-F1 candidate by the result gate.

## Outputs

`fusion-results/protocol.json`, `trial.json`, `results.md`, and each arm's raw
predictions/metrics/final checkpoint. Derived patient text and temporary SQLite
are removed from notebook version outputs. The completed older runs stay separate.

## Completed result — Kaggle version 1

Kaggle status: COMPLETE. Both arms finished 800 updates on Tesla T4. The split was
96 patients/admissions for fitting and 32 independent patients/admissions for the
diagnostic holdout. Initial parameter SHA256 values match exactly.

| Measure at final step | Legacy | Scale preserving |
|---|---:|---:|
| Train strict micro F1 | 0.00% | 22.22% |
| Diagnostic holdout strict micro F1 | 0.00% | 17.72% |
| Diagnostic holdout macro F1 | 0.00% | 2.77% |
| Diagnostic holdout empty outputs | 6/32 (18.75%) | 0/32 (0%) |
| Diagnostic holdout generation loss | 6.0124 | 0.7760 |
| Diagnostic holdout memory RMS | 0.9998 | 0.1930 |

Verdict: `candidate_validated_in_small_trial`. All predefined criteria passed.
Raw saved predictions were parsed/scored again locally: the 96/32 case counts,
F1 values and empty-output counts agree with the remote report. Author substring
scoring agrees with strict scoring on this holdout (17.72%).

This supports the fusion scale change as a stabilization fix for this experiment.
Overall prediction quality remains low, especially macro F1; one small inner split
and one seed do not establish paper reproduction or full-cohort performance.
No full run was launched. A future candidate full run must explicitly select
`--fusion-mode scale_preserving`; default remains `legacy` for compatibility.

Downloaded evidence (relative to workspace root):

- `tmp/ehr-fusion-trial-results/fusion-results/trial.json`
- `tmp/ehr-fusion-trial-results/fusion-results/results.md`
- `tmp/ehr-fusion-trial-results/fusion-results/protocol.json`
- `tmp/ehr-fusion-trial-results/fusion-results/{legacy,scale_preserving}/final-{train,holdout}.jsonl`

Both final checkpoints remain in the private Kaggle version outputs; they were not
downloaded again locally. Preprocessed patient text/SQLite were cleaned up remotely.
