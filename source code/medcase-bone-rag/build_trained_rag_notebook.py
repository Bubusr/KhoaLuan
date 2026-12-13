"""Inference notebook using trained artifacts attached from the Kaggle training run."""

from pathlib import Path

import nbformat as nbf

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'kaggle-trained-rag'
OUT.mkdir(exist_ok=True)
cells = [nbf.v4.new_markdown_cell('''
# RAG bệnh xương — dùng retriever đã train

Notebook này **nạp model/index từ output notebook train**, không huấn luyện lại.
GPU + Internet ON → Run All → sửa câu hỏi ở cell cuối.
Truy vấn tiếng Việt trực tiếp. LLM Qwen 7B chưa fine-tune.
Nhãn train là nhãn tự sinh; model và câu trả lời chưa được kiểm định lâm sàng.
'''.strip())]


def code(text):
    cells.append(nbf.v4.new_code_cell(text.strip()))


code('''
import os
import subprocess
import sys
from pathlib import Path

os.environ['CUDA_VISIBLE_DEVICES'] = '0'
os.environ['USE_TF'] = '0'
os.environ['USE_FLAX'] = '0'
os.environ['TOKENIZERS_PARALLELISM'] = 'false'
subprocess.run([
    sys.executable, '-m', 'pip', 'install', '-q',
    'transformers==4.57.3', 'sentence-transformers[train]==5.1.1',
    'datasets==4.8.5', 'accelerate==1.14.0', 'bitsandbytes==0.50.2',
    'sentencepiece>=0.2,<0.3',
], check=True)
''')
code('''
import json

import numpy as np
import pandas as pd
from IPython.display import Markdown, display
from sentence_transformers import SentenceTransformer

manifests = [p for p in Path('/kaggle/input').rglob('training_manifest.json')
             if (p.parent / 'trained-retriever' / 'modules.json').exists()]
if len(manifests) != 1:
    raise RuntimeError('Attach exactly one completed output: MedCase Bone Retriever Training')
artifact_root = manifests[0].parent
source_root = artifact_root.parent / 'retriever-source'
if not (source_root / 'train_retriever.py').exists():
    raise RuntimeError('Missing exported inference helpers in training output')
sys.path.insert(0, str(source_root))
from train_retriever import (
    BASE_MODEL,
    BASE_REVISION,
    answer,
    load_teacher,
    release_gpu,
    search,
)

manifest = json.loads(manifests[0].read_text())
comparison = json.loads((artifact_root / 'retrieval_comparison.json').read_text())
assert comparison['global_steps'] > 0
assert comparison['parameter_before']['sha256'] != comparison['parameter_after']['sha256']
assert manifest['rag_embedder'] == 'trained-retriever'
retriever = SentenceTransformer(str(artifact_root / 'trained-retriever'), device='cpu')
vectors = np.load(artifact_root / 'trained_embeddings.npy')
chunks = json.loads((artifact_root / 'chunks.json').read_text(encoding='utf-8'))
cases = json.loads((artifact_root / 'cases.json').read_text(encoding='utf-8'))
assert vectors.shape[0] == len(chunks) and np.isfinite(vectors).all()
print('Loaded trained retriever:', artifact_root / 'trained-retriever')
display(pd.DataFrame([
    {'model': name, **comparison[name]['test']} for name in ['baseline', 'trained']
]))
''')
cells.append(nbf.v4.new_markdown_cell('''
Đối chiếu thêm truy xuất trước–sau cho ba câu hỏi tổng quát tiếng Việt, cùng corpus,
cùng cách tìm cosine và không dịch query. Đây là ví dụ định tính, không có gold labels.
'''.strip()))
code('''
baseline = SentenceTransformer(BASE_MODEL, revision=BASE_REVISION, device='cuda:0')
baseline_vectors = baseline.encode(['passage: ' + c['text'] for c in chunks],
    batch_size=16, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=True)
sample_questions = [
    'Những ca viêm tủy xương có triệu chứng và xét nghiệm nào?',
    'Loãng xương có biểu hiện và bằng chứng hình ảnh nào trong các ca tham khảo?',
    'Các ca osteosarcoma được mô tả có dấu hiệu hình ảnh nào?',
]
before_after_examples = []
for question in sample_questions:
    result = {
        'question': question,
        'baseline': search(question, baseline, baseline_vectors, chunks),
        'trained': search(question, retriever, vectors, chunks),
    }
    before_after_examples.append(result)
    display(Markdown('### ' + question))
    display(pd.DataFrame([
        {'model': name, 'rank': i, 'PMCID': s['case_id'], 'diagnosis': s['diagnosis']}
        for name in ['baseline', 'trained'] for i, s in enumerate(result[name], 1)
    ]))
Path('/kaggle/working/retrieval_before_after_examples.json').write_text(
    json.dumps(before_after_examples, ensure_ascii=False, indent=2), encoding='utf-8')
baseline.to('cpu')
del baseline, baseline_vectors
release_gpu()
''')
code('''
HF_TOKEN = os.environ.get('HF_TOKEN')
if not HF_TOKEN:
    try:
        from kaggle_secrets import UserSecretsClient
        HF_TOKEN = UserSecretsClient().get_secret('HF_TOKEN')
    except Exception:  # noqa: BLE001 -- optional secret for public model.
        HF_TOKEN = None
llm, tokenizer = load_teacher(HF_TOKEN)

def ask(question):
    result = answer(question, retriever, vectors, chunks, cases, llm, tokenizer)
    with Path('/kaggle/working/qa_history.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(result, ensure_ascii=False) + '\\n')
    display(Markdown(result['answer']))
    display(pd.DataFrame([
        {'source': i, 'PMCID': s['case_id'], 'diagnosis': s['diagnosis'],
         'cosine': s['score'], 'url': s['url']}
        for i, s in enumerate(result['sources'], 1)
    ]))
    print('Citation audit:', result['citation_audit'])
    return result
''')
code('''
demo_result = ask('Những ca viêm tủy xương có triệu chứng và xét nghiệm nào?')
Path('/kaggle/working/demo_result.json').write_text(
    json.dumps(demo_result, ensure_ascii=False, indent=2), encoding='utf-8')
''')
cells.append(nbf.v4.new_markdown_cell('''
Sửa câu hỏi dưới và bỏ comment để hỏi tiếp. Mỗi câu độc lập, không nhớ lịch sử.
Đọc nguồn để kiểm tra câu trả lời. Điểm cosine không phải độ tin cậy chẩn đoán.
'''.strip()))
code('''
# result = ask('Tìm ca bệnh có đau gót chân kéo dài và không chịu lực được.')
''')
notebook = nbf.v4.new_notebook(cells=cells, metadata={
    'kernelspec': {'display_name': 'Python 3', 'language': 'python', 'name': 'python3'},
    'language_info': {'name': 'python', 'version': '3.11.0'},
})
nbf.validate(notebook)
for i, cell in enumerate(cells):
    if cell.cell_type == 'code':
        compile(cell.source, f'inference_cell_{i}', 'exec')
nbf.write(notebook, OUT / 'bone_rag_trained.ipynb')
print('Built:', OUT / 'bone_rag_trained.ipynb')
