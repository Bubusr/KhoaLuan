"""Build an auditable full-cohort GPU job, retaining the completed pilot kernel."""
import argparse
import base64
import hashlib
import json
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--scale-preserving", action="store_true",
                    help="Build a separate full run using the verified fusion variant")
args = parser.parse_args()
files = {name: (ROOT / name).read_text(encoding="utf-8") for name in (
    "model.py", "data.py", "metrics.py", "run.py", "prepare_mimic.py", "prepare_full.py",
    "full_train.py", "report_results.py")}
for name in ("label_ccs_icd_d.json", "label_ccs_icd_p.json", "label_ccs_target.json", "stopwods.csv"):
    files[f"upstream/{name}"] = (ROOT / "upstream" / name).read_text(encoding="utf-8")
for name in ("itemid_to_variable_map.csv", "testset.csv", "MIMIC_BENCHMARK_LICENSE"):
    files[f"resources/{name}"] = (ROOT / "resources" / name).read_text(encoding="utf-8")
payload = json.dumps(files, ensure_ascii=False).encode("utf-8")
compressed = base64.b64encode(zlib.compress(payload, 9)).decode("ascii")
assert json.loads(zlib.decompress(base64.b64decode(compressed))) == files


def cell(kind, identifier, source):
    result = {"cell_type": kind, "id": identifier, "metadata": {},
              "source": source.splitlines(keepends=True)}
    if kind == "code":
        result.update(execution_count=None, outputs=[])
    return result


cells = [cell("markdown", "protocol", """# EHR KnowGen Full Admission Training
Full eligible MIMIC-III cohort, retrospective diagnosis generation over the whole admission.
This is a documented reconstruction; exact author cohort, note selection, CNN dimensions
and split IDs were not released. No guarantee of reproducing paper scores.

- No 600-admission cap, no first-48h window.
- Shared t5-small (512 hidden), five prompts of length 8, fine attention/coarse calibration.
- Notes: English alphabetic tokens, released author stopwords, discharge-prioritized full-visit notes.
- Unique input events; numeric LABEVENTS and CHARTEVENTS using the cited benchmark's ready mappings.
- Low/normal/high signs using 1.5 IQR fit only on train, separate ITEMID/unit distributions.
- Published benchmark test flags (reference 41); inner validation from training patients only.
- Released proposed-model trainer: Adam 5e-5, T5-small dropout .1, batch 3, lambda 1.
- Notes/events/labs 1024/128/128 tokens. This corrected configuration has not been run full yet.
- Token limits and T4 hardware differ from released trainer's 10000-token ceiling/A100 80GB setup.
- Up to 50 epochs, validation patience 5, four-hour training budget, resumable optimizer checkpoints.
- An isolated eight-training-case memorization gate runs first. Diagnostic weights are discarded.
- Strict labels and original-trainer substring scores exported separately; held-out test after selection.
- Output: real Table-2-style metrics, per-label scores, rare-label analysis, learning curves,
  coarse score heatmap, prediction strings, best/last checkpoint and protocol manifest.
- No baseline, ablation or sensitivity scores are fabricated. Paper reference row is labelled reported.

Paper DOI: https://doi.org/10.1016/j.inffus.2023.102069
Author code: Healthcare-Data-Mining-Laboratory/EHR-KnowGen @ 003a96b52a2bb8880d7296be12e52ba18d050ad5
Benchmark resources: YerevaNN/mimic3-benchmarks (MIT; bundled license).
"""), cell("code", "dependencies", """import base64
import gc
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zlib
from pathlib import Path

os.environ['USE_TF'] = '0'
os.environ['USE_FLAX'] = '0'
os.environ['TOKENIZERS_PARALLELISM'] = 'false'
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'transformers==4.57.3',
                'sentencepiece>=0.2,<0.3', 'pandas>=2.2,<3', 'matplotlib>=3.8,<4'], check=True)
"""), cell("code", "bundle",
           f"payload = zlib.decompress(base64.b64decode({compressed!r}))\n"
           f"assert hashlib.sha256(payload).hexdigest() == {hashlib.sha256(payload).hexdigest()!r}\n"
           "files = json.loads(payload)\n"
           "root = Path('/kaggle/working/ehr-knowgen')\nroot.mkdir(parents=True, exist_ok=True)\n"
           "for name, text in files.items():\n"
           "    destination = root / name\n    destination.parent.mkdir(parents=True, exist_ok=True)\n"
           "    destination.write_text(text, encoding='utf-8')\n"
           "del files, payload\ngc.collect()\nos.chdir(root)\nsys.path.insert(0, str(root))\n"), cell("code", "hardware", """import torch

assert torch.cuda.is_available(), 'GPU required'
hardware = {'torch': str(torch.__version__), 'gpu': torch.cuda.get_device_name(),
            'vram_gb': torch.cuda.get_device_properties(0).total_memory / 1024**3}
print(json.dumps(hardware), flush=True)
Path('/kaggle/working/hardware.json').write_text(json.dumps(hardware, indent=2))
subprocess.run([sys.executable, '-u', 'run.py', 'smoke'], check=True)
"""), cell("code", "pipeline", """input_root = Path('/kaggle/input')
diagnostic_data = Path('/kaggle/working/diagnostic-data')
prepared = Path('/kaggle/working/full-prepared')
run = Path('/kaggle/working/full-run')
diagnostics = Path('/kaggle/working/diagnostics')
pilot = list(input_root.rglob('best.pt'))
assert len(pilot) == 1, f'Expected the completed pilot checkpoint, found {len(pilot)}'
try:
    subprocess.run([sys.executable, '-u', 'prepare_mimic.py', '--input', str(input_root),
                    '--output', str(diagnostic_data), '--max-admissions', '600'], check=True)
    from full_train import preflight
    preflight(diagnostic_data / 'train.jsonl', diagnostics, pilot[0])
    print('DIAGNOSTIC PASSED: starting full-admission preprocessing', flush=True)
    subprocess.run([sys.executable, '-u', 'prepare_full.py', '--input', str(input_root),
                    '--output', str(prepared)], check=True)
    subprocess.run([sys.executable, '-u', 'full_train.py', '--data', str(prepared),
                    '--output', str(run), '--epochs', '50', '--patience', '5',
                    '--hours', '4', '--batch-size', '3', '--lr', '5e-5', '--dropout', '0.1'], check=True)
    subprocess.run([sys.executable, '-u', 'report_results.py', '--run', str(run),
                    '--prepared', str(prepared)], check=True)
finally:
    # Keep only aggregate manifest, diagnostics, reports and checkpoints as outputs.
    os.chdir('/kaggle/working')
    if diagnostic_data.exists():
        shutil.rmtree(diagnostic_data)
    for split_name in ('train', 'validation', 'test'):
        path = prepared / (split_name + '.jsonl')
        if path.exists():
            path.unlink()
    temporary_db = prepared / 'working.sqlite'
    if temporary_db.exists():
        temporary_db.unlink()
    if root.exists():
        shutil.rmtree(root)
print('Completed full-cohort job. Check run-summary.json for convergence/time-budget status.', flush=True)
""")]
if args.scale_preserving:
    protocol = "".join(cells[0]["source"])
    protocol = protocol.replace("# EHR KnowGen Full Admission Training", "# EHR KnowGen Full Scale-Preserving Fusion")
    protocol = protocol.replace("This corrected configuration has not been run full yet.",
                                "Fusion variant passed the separate paired 800-step trial.")
    protocol = protocol.replace("four-hour training budget", "3.75-hour training budget")
    protocol = protocol.replace(
        "- An isolated eight-training-case memorization gate runs first. Diagnostic weights are discarded.",
        "- Require the completed paired trial's passing verdict and identical initialization hashes.\n"
        "- Fresh T5-small initialization; no pilot, failed full-run or small-trial weights loaded.\n"
        "- Scale-preserving fusion: existing LayerNorm times detached masked encoder RMS.\n"
        "- This stabilization variant differs from the released paper implementation.\n"
        "- Full cohort/split/resource hashes and train-only IQR thresholds checked against the prior run.")
    cells[0] = cell("markdown", "protocol", protocol)
    cells[-1] = cell("code", "pipeline", """input_root = Path('/kaggle/input')
prepared = Path('/kaggle/working/full-prepared')
run = Path('/kaggle/working/full-run')
trials = list(input_root.rglob('trial.json'))
assert len(trials) == 1, f'Expected one completed fusion trial, found {len(trials)}'
trial = json.loads(trials[0].read_text())
assert trial['verdict']['status'] == 'candidate_validated_in_small_trial'
assert trial['arms']['legacy']['initial_parameter_sha256'] == trial['arms']['scale_preserving']['initial_parameter_sha256']
assert trial['protocol']['steps_per_arm'] == 800
assert trial['protocol']['settings']['dropout'] == .1 and trial['protocol']['lr'] == 5e-5
references = [p for p in input_root.rglob('manifest.json') if p.parent.name == 'full-prepared']
assert len(references) == 1, f'Expected one original full manifest, found {len(references)}'
reference = json.loads(references[0].read_text())
try:
    print('PAIRED FUSION GATE VERIFIED: preparing full cohort; starting fresh weights', flush=True)
    subprocess.run([sys.executable, '-u', 'prepare_full.py', '--input', str(input_root),
                    '--output', str(prepared)], check=True)
    actual = json.loads((prepared / 'manifest.json').read_text())
    for key in ('counts', 'split_sha256', 'mapping_sha256', 'lab_thresholds'):
        assert actual[key] == reference[key], f'Full preparation differs from original: {key}'
    proof = {'fusion_mode': 'scale_preserving', 'initialization': 'fresh t5-small',
             'trial_verdict': trial['verdict'], 'trial_protocol': trial['protocol'],
             'trial_sha256': hashlib.sha256(trials[0].read_bytes()).hexdigest(),
             'verified_original_manifest_keys': ['counts', 'split_sha256', 'mapping_sha256', 'lab_thresholds'],
             'training_hours': 3.75, 'session_limit_seconds': 18000}
    Path('/kaggle/working/full-fusion-protocol.json').write_text(json.dumps(proof, indent=2))
    subprocess.run([sys.executable, '-u', 'full_train.py', '--data', str(prepared),
                    '--output', str(run), '--epochs', '50', '--patience', '5',
                    '--hours', '3.75', '--batch-size', '3', '--lr', '5e-5', '--dropout', '0.1',
                    '--fusion-mode', 'scale_preserving'], check=True)
    subprocess.run([sys.executable, '-u', 'report_results.py', '--run', str(run),
                    '--prepared', str(prepared)], check=True)
finally:
    os.chdir('/kaggle/working')
    for split_name in ('train', 'validation', 'test'):
        path = prepared / (split_name + '.jsonl')
        if path.exists():
            path.unlink()
    temporary_db = prepared / 'working.sqlite'
    if temporary_db.exists():
        temporary_db.unlink()
    if root.exists():
        shutil.rmtree(root)
print('Full fusion job finished. Inspect run-summary.json for convergence/time-budget status.', flush=True)
""")

notebook = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "name": "python3",
            "language": "python"}, "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
destination = ROOT / ("kaggle-full-fusion" if args.scale_preserving else "kaggle-full")
destination.mkdir(exist_ok=True)
(destination / "ehr_knowgen_full.ipynb").write_text(json.dumps(notebook, ensure_ascii=False, indent=1), encoding="utf-8")
metadata = {"id": "trnnguynthinnh/ehr-knowgen-full-admission-training",
            "title": "EHR KnowGen Full Admission Training", "code_file": "ehr_knowgen_full.ipynb",
            "language": "python", "kernel_type": "notebook", "is_private": True,
            "enable_gpu": True, "enable_internet": True, "dataset_sources": ["chanhainguyen/mimic-iii"],
            "competition_sources": [], "kernel_sources": ["trnnguynthinnh/ehr-knowgen-mimic-iii-gpu-pilot"]}
if args.scale_preserving:
    metadata.update(id="trnnguynthinnh/ehr-knowgen-full-fusion-training",
                    title="EHR KnowGen Full Fusion Training",
                    kernel_sources=["trnnguynthinnh/ehr-knowgen-full-admission-training",
                                    "trnnguynthinnh/ehr-knowgen-fusion-verification"])
(destination / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
for entry in cells:
    if entry["cell_type"] == "code":
        compile("".join(entry["source"]), entry["id"], "exec")
print(destination)
