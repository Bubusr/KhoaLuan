"""Bundle source and public catalog into an executable, private Kaggle GPU pilot."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
files = {name: (ROOT / name).read_text(encoding="utf-8")
         for name in ("model.py", "data.py", "metrics.py", "run.py", "prepare_mimic.py")}
for name in ("label_ccs_icd_d.json", "label_ccs_icd_p.json", "label_ccs_target.json"):
    files[f"upstream/{name}"] = (ROOT / "upstream" / name).read_text(encoding="utf-8")


def cell(kind, source, identifier):
    result = {"cell_type": kind, "id": identifier, "metadata": {},
              "source": source.splitlines(keepends=True)}
    if kind == "code":
        result.update(execution_count=None, outputs=[])
    return result


cells = [cell("markdown", """# EHR KnowGen MIMIC III GPU Pilot
Dataset: chanhainguyen/mimic-iii. Private notebook, three modalities.
Paper: https://doi.org/10.1016/j.inffus.2023.102069
Original code commit: 003a96b52a2bb8880d7296be12e52ba18d050ad5

This is a bounded pipeline experiment, not reproduction of reported paper scores.
Up to 600 admissions with target codes; real notes/events/labs in first 48 hours;
80/10/10 patient-disjoint split; train-only IQR lab thresholds.
Excluded: discharge notes, erroneous notes, notes stored after cutoff, rewritten
MetaVision input rows. Initial run omits the 35GB CHARTEVENTS vital-sign table.
Fine label names follow the original trainer's diagnosis/procedure dictionaries.
Conv1d details and per-disease pooling are documented reconstruction choices.
One epoch of pretrained t5-small, batch 2, lengths 256/64/64, target 256, LR 5e-5.
Outputs: preparation manifest, validation metrics, test metrics, selected checkpoint.
""", "overview"), cell("code", """import os
import subprocess
import sys
from pathlib import Path

os.environ['USE_TF'] = '0'
os.environ['USE_FLAX'] = '0'
os.environ['TOKENIZERS_PARALLELISM'] = 'false'
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q',
                'transformers==4.57.3', 'sentencepiece>=0.2,<0.3', 'pandas>=2.2,<3'], check=True)
""", "dependencies"), cell("code",
           "root = Path('/kaggle/working/ehr-knowgen')\nroot.mkdir(parents=True, exist_ok=True)\n"
           f"files = {files!r}\n"
           "for name, content in files.items():\n"
           "    destination = root / name\n    destination.parent.mkdir(parents=True, exist_ok=True)\n"
           "    destination.write_text(content, encoding='utf-8')\n"
           "os.chdir(root)\n", "sources"), cell("code", """import torch

print('torch', torch.__version__, 'cuda', torch.cuda.is_available(), flush=True)
assert torch.cuda.is_available(), 'GPU required for this pilot'
print(torch.cuda.get_device_name(), flush=True)
subprocess.run([sys.executable, '-u', 'run.py', 'smoke'], check=True)
""", "smoke"), cell("code", """input_root = Path('/kaggle/input')
required = ['ADMISSIONS', 'NOTEEVENTS', 'DIAGNOSES_ICD', 'PROCEDURES_ICD',
            'LABEVENTS', 'D_LABITEMS', 'INPUTEVENTS_CV', 'INPUTEVENTS_MV', 'D_ITEMS']
for name in required:
    matches = [p for p in input_root.rglob('*') if p.is_file()
               and p.name.upper() in (name + '.CSV', name + '.CSV.GZ')]
    assert len(matches) == 1, (name, len(matches))
    print(name, matches[0].stat().st_size, 'bytes', flush=True)
prepared = Path('/kaggle/working/prepared')
subprocess.run([sys.executable, '-u', 'prepare_mimic.py', '--input', str(input_root),
                '--output', str(prepared), '--max-admissions', '600'], check=True)
""", "prepare"), cell("code", """train = str(prepared / 'train.jsonl')
validation = str(prepared / 'validation.jsonl')
test = str(prepared / 'test.jsonl')
run = Path('/kaggle/working/ehr-run')
subprocess.run([sys.executable, '-u', 'run.py', 'validate', '--train', train,
                '--validation', validation, '--test', test], check=True)
subprocess.run([sys.executable, '-u', 'run.py', 'train', '--train', train,
                '--validation', validation, '--epochs', '1', '--batch-size', '2',
                '--max-lengths', '256', '64', '64', '--target-length', '256',
                '--lr', '5e-5', '--output', str(run)], check=True)
""", "train"), cell("code", """subprocess.run([sys.executable, '-u', 'run.py', 'evaluate', '--test', test,
                '--batch-size', '2', '--checkpoint', str(run / 'best.pt'),
                '--metrics-output', str(run / 'test-metrics.json')], check=True)
print('Completed pilot; inspect manifest and metrics before interpreting scores.', flush=True)
""", "test"), cell("code", """# Retain metrics, manifest, tokenizer, checkpoint; remove derived patient rows.
import shutil

os.chdir('/kaggle/working')
for name in ('train.jsonl', 'validation.jsonl', 'test.jsonl'):
    (prepared / name).unlink()
shutil.rmtree(root)
print('Retained artifacts:', [str(p) for p in Path('/kaggle/working').rglob('*')
                              if p.is_file()], flush=True)
""", "artifacts")]
notebook = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3",
            "language": "python", "name": "python3"}, "language_info": {"name": "python"}},
            "nbformat": 4, "nbformat_minor": 5}
destination = ROOT / "ehr_knowgen_kaggle.ipynb"
destination.write_text(json.dumps(notebook, ensure_ascii=False, indent=1), encoding="utf-8")
for i, entry in enumerate(cells):
    if entry["cell_type"] == "code":
        compile("".join(entry["source"]), f"cell-{i}", "exec")
metadata = {"id": "trnnguynthinnh/ehr-knowgen-mimic-iii-gpu-pilot",
            "title": "EHR KnowGen MIMIC III GPU Pilot", "code_file": destination.name,
            "language": "python", "kernel_type": "notebook", "is_private": True,
            "enable_gpu": True, "enable_internet": True,
            "dataset_sources": ["chanhainguyen/mimic-iii"],
            "competition_sources": [], "kernel_sources": []}
(ROOT / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
print(destination)
