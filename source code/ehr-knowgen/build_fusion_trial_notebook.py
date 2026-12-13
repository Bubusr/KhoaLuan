"""One paired, bounded verification job; old artifacts remain untouched."""
import base64
import hashlib
import json
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
files = {name: (ROOT / name).read_text(encoding="utf-8") for name in (
    "data.py", "model.py", "metrics.py", "full_train.py", "prepare_full.py", "prepare_mimic.py", "fusion_trial.py")}
for name in ("label_ccs_icd_d.json", "label_ccs_icd_p.json", "label_ccs_target.json", "stopwods.csv"):
    files[f"upstream/{name}"] = (ROOT / "upstream" / name).read_text(encoding="utf-8")
for name in ("itemid_to_variable_map.csv", "testset.csv", "MIMIC_BENCHMARK_LICENSE"):
    files[f"resources/{name}"] = (ROOT / "resources" / name).read_text(encoding="utf-8")
payload = json.dumps(files).encode()
encoded = base64.b64encode(zlib.compress(payload, 9)).decode()
assert json.loads(zlib.decompress(base64.b64decode(encoded))) == files
code = """import base64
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
                'sentencepiece>=0.2,<0.3', 'pandas>=2.2,<3'], check=True)
"""
code += f"payload = zlib.decompress(base64.b64decode({encoded!r}))\n"
code += f"assert hashlib.sha256(payload).hexdigest() == {hashlib.sha256(payload).hexdigest()!r}\n"
code += """root = Path('/kaggle/working/trial-source')
root.mkdir(parents=True, exist_ok=True)
for name, text in json.loads(payload).items():
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
del payload
gc.collect()
sys.path.insert(0, str(root))
os.chdir(root)
import torch

assert torch.cuda.is_available()
inputs = Path('/kaggle/input')
reference_paths = [p for p in inputs.rglob('manifest.json') if p.parent.name == 'full-prepared']
assert len(reference_paths) == 1, len(reference_paths)
reference = json.loads(reference_paths[0].read_text())
prepared = Path('/kaggle/working/trial-prepared')
output = Path('/kaggle/working/fusion-results')
try:
    from prepare_full import prepare_full
    prepare_full(inputs, prepared, audit_train_cases=128, reference_manifest=reference)
    from fusion_trial import run_trial
    run_trial(prepared / 'train.jsonl', output, steps=800)
finally:
    os.chdir('/kaggle/working')
    for name in ('train.jsonl', 'validation.jsonl', 'test.jsonl', 'working.sqlite'):
        path = prepared / name
        if path.exists():
            path.unlink()
    if root.exists():
        shutil.rmtree(root)
print('Paired fusion verification finished. No automatic long training.', flush=True)
"""
compile(code, "fusion_trial", "exec")
notebook = {"cells": [
    {"cell_type": "markdown", "id": "protocol", "metadata": {}, "source": [
        "# EHR KnowGen Fusion Verification\n",
        "One fixed-budget paired experiment, not full training or paper test performance.\n",
        "128 original training admissions, inner patient-disjoint fit/diagnostic split.\n",
        "Legacy vs scale-preserving fusion; identical initial parameters and batch order.\n",
        "Both: Adam 5e-5, dropout .1, batch 2, 800 steps, prompts 8, lambda 1, input 1024/128/128.\n",
        "Candidate retains LayerNorm and multiplies by detached masked per-patient encoder RMS.\n",
        "No EOS suppression, label constraints, parser changes or sampling.\n",
        "Final fixed-step comparison only; no early stopping on the diagnostic holdout.\n",
        "Candidate must learn train labels, avoid >10% empty predictions, and improve held-out F1/loss.\n",
        "Scale-preserving fusion is an experimental stabilization variant, not the original paper.\n"]},
    {"cell_type": "code", "id": "verify", "metadata": {}, "execution_count": None,
     "outputs": [], "source": code.splitlines(keepends=True)}],
    "metadata": {"kernelspec": {"display_name": "Python 3", "name": "python3", "language": "python"},
                 "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
destination = ROOT / "kaggle-fusion-trial"
destination.mkdir(exist_ok=True)
(destination / "trial.ipynb").write_text(json.dumps(notebook, indent=1), encoding="utf-8")
metadata = {"id": "trnnguynthinnh/ehr-knowgen-fusion-verification", "title": "EHR KnowGen Fusion Verification",
            "code_file": "trial.ipynb", "language": "python", "kernel_type": "notebook",
            "is_private": True, "enable_gpu": True, "enable_internet": True,
            "dataset_sources": ["chanhainguyen/mimic-iii"], "competition_sources": [],
            "kernel_sources": ["trnnguynthinnh/ehr-knowgen-full-admission-training"]}
(destination / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
print(destination)
