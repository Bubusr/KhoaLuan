"""Package train-only checkpoint investigation; preserves completed training kernel."""
import base64
import hashlib
import json
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
files = {name: (ROOT / name).read_text(encoding="utf-8") for name in (
    "data.py", "model.py", "metrics.py", "full_train.py", "prepare_full.py", "prepare_mimic.py",
    "audit_local.py", "audit_ehr.py")}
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
code += """root = Path('/kaggle/working/audit-source')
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
checkpoints = [p for p in inputs.rglob('best.pt') if p.parent.name == 'full-run']
assert len(checkpoints) == 1, len(checkpoints)
checkpoint = checkpoints[0]
reference = json.loads((checkpoint.parent.parent / 'full-prepared' / 'manifest.json').read_text())
prepared = Path('/kaggle/working/audit-prepared')
output = Path('/kaggle/working/audit-results')
try:
    from prepare_full import prepare_full
    prepare_full(inputs, prepared, audit_train_cases=32, reference_manifest=reference)
    from audit_ehr import run_audit
    run_audit(checkpoint, prepared / 'train.jsonl', output, steps=200)
finally:
    os.chdir('/kaggle/working')
    for name in ('train.jsonl', 'validation.jsonl', 'test.jsonl', 'working.sqlite'):
        path = prepared / name
        if path.exists():
            path.unlink()
    if root.exists():
        shutil.rmtree(root)
print('Checkpoint audit complete. No full retraining performed.', flush=True)
"""
compile(code, "audit", "exec")
notebook = {"cells": [
    {"cell_type": "markdown", "id": "scope", "metadata": {}, "source": [
        "# EHR KnowGen EOS Investigation\n",
        "Read-only checkpoint diagnosis plus bounded learning controls on original training cases.\n",
        "No held-out test/validation tuning; no full retraining. Reuses original train-only IQR thresholds.\n",
        "Controls use eight training cases, 200 updates, identical text limits and dropout .3.\n",
        "Fresh plain T5 is a learning diagnostic, not a reported full-cohort baseline score.\n"]},
    {"cell_type": "code", "id": "investigate", "metadata": {}, "execution_count": None,
     "outputs": [], "source": code.splitlines(keepends=True)}],
    "metadata": {"kernelspec": {"display_name": "Python 3", "name": "python3", "language": "python"},
                 "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
destination = ROOT / "kaggle-audit"
destination.mkdir(exist_ok=True)
(destination / "audit.ipynb").write_text(json.dumps(notebook, indent=1), encoding="utf-8")
metadata = {"id": "trnnguynthinnh/ehr-knowgen-eos-investigation", "title": "EHR KnowGen EOS Investigation",
            "code_file": "audit.ipynb", "language": "python", "kernel_type": "notebook",
            "is_private": True, "enable_gpu": True, "enable_internet": True,
            "dataset_sources": ["chanhainguyen/mimic-iii"], "competition_sources": [],
            "kernel_sources": ["trnnguynthinnh/ehr-knowgen-full-admission-training"]}
(destination / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
print(destination)
