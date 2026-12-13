"""Build the separate private Kaggle retriever-training job."""

from pathlib import Path

import nbformat as nbf

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'kaggle-retriever-training'
OUT.mkdir(exist_ok=True)
cells = []


def md(text):
    cells.append(nbf.v4.new_markdown_cell(text.strip()))


def code(text):
    cells.append(nbf.v4.new_code_cell(text.strip()))


md('''
# Train retriever — bệnh xương, Việt → Anh

Đây là **fine-tune model embedding có cập nhật trọng số**, không chỉ tạo index.
Base: multilingual E5. Query tiếng Việt, positive là đoạn ca bệnh tiếng Anh.
Loss: contrastive CachedMultipleNegativesRankingLoss, 5 epochs, một GPU T4.

Dataset chỉ lấy `zou-lab/MedCaseReasoning` upstream `train`, lọc bệnh xương.
Chia fit/dev/test 80/10/10 theo bài gốc, gộp các case prompt trùng nhau trước khi chia.
Các câu hỏi do Qwen 7B tạo từ ca gốc là **weak labels**, chưa được bác sĩ xác nhận.
Đánh giá khả năng tìm lại bài gốc từ câu hỏi tự sinh, không phải độ đúng chẩn đoán.
Corpus tìm kiếm gồm cả bài held-out; các bài này không tham gia gradient huấn luyện.
Chọn checkpoint bằng MRR@10 trên dev. Test chỉ dùng báo cáo trước–sau, không chọn model.

Sau train: xuất model, tạo lại vector index, hỏi trực tiếp tiếng Việt không qua bước dịch.
LLM sinh câu trả lời vẫn là Qwen 7B gốc; notebook này không fine-tune LLM.
''')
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
md('''
## 1. Mã nguồn và cấu hình

Các module dưới đây được nhúng từ project; xuất ra Output để kiểm tra và tái sử dụng.
Internet ON, GPU ON. Secret `HF_TOKEN` chỉ cần nếu Hugging Face yêu cầu đăng nhập.
''')
source_code = "source_root = Path('/kaggle/working/retriever-source')\nsource_root.mkdir(exist_ok=True)\n"
for name in ('core.py', 'retriever_data.py', 'train_retriever.py'):
    source = (ROOT / name).read_text(encoding='utf-8')
    compile(source, name, 'exec')
    source_code += f"(source_root / {name!r}).write_text({source!r}, encoding='utf-8')\n"
source_code += "sys.path.insert(0, str(source_root))\n"
code(source_code)
code('''
import pandas as pd
from IPython.display import Markdown, display

from train_retriever import (
    WORK,
    answer,
    generate_pairs,
    load_teacher,
    prepare,
    save_json,
    search,
    train,
)

HF_TOKEN = os.environ.get('HF_TOKEN')
if not HF_TOKEN:
    try:
        from kaggle_secrets import UserSecretsClient
        HF_TOKEN = UserSecretsClient().get_secret('HF_TOKEN')
    except Exception:  # noqa: BLE001 -- optional Kaggle secret, public models/data.
        HF_TOKEN = None
cases, chunks, assignments = prepare(HF_TOKEN)
''')
md('''
## 2. Tạo cặp train có nhãn tự sinh

Mỗi câu hỏi cần hai chi tiết riêng của ca. Query lỗi JSON, không phải tiếng Việt,
hoặc lộ PMCID bị loại và thử lại một lần. Câu hỏi trùng nhau bị loại để tránh nhãn mơ hồ.
File `usable_pairs.json` ghi query, positive chunk, source ID và split để kiểm tra.
Không coi các bài khác là đã được bác sĩ xác nhận không liên quan; in-batch negatives có thể nhiễu.
''')
code('''
pairs = generate_pairs(chunks, assignments, HF_TOKEN)
display(pd.DataFrame(pairs)[['case_id', 'split', 'question_vi']].head(12))
''')
md('''
## 3. Đo baseline → train → chọn checkpoint trên dev → đo test

Đánh giá dense retriever thuần để đo tác động cập nhật trọng số, không trộn BM25
hay dịch query. Recall@k và MRR@10 tính ở mức bài gốc sau khi loại chunk trùng nguồn.
SHA256 của trọng số attention trước/sau phải khác và global step phải lớn hơn 0.
Không mặc định train sẽ tốt hơn baseline. Báo cáo cả delta âm nếu có.
''')
code('''
retriever, vectors, comparison = train(pairs, chunks, assignments, HF_TOKEN)
rows = []
for model_name in ['baseline', 'trained']:
    for split in ['dev', 'test']:
        rows.append({'model': model_name, 'split': split, **comparison[model_name][split]})
display(pd.DataFrame(rows))
print('Exported:', WORK / 'trained-retriever')
''')
md('''
## 4. Truy xuất tiếng Việt bằng model đã train

Không dịch câu hỏi sang tiếng Anh. Hiển thị top bài để đọc mức liên quan.
Điểm cosine không phải xác suất bệnh, chưa có ngưỡng từ chối được hiệu chuẩn.
''')
code('''
trial_questions = [
    'Những ca viêm tủy xương có triệu chứng và xét nghiệm nào?',
    'Loãng xương có biểu hiện và bằng chứng hình ảnh nào trong các ca tham khảo?',
    'Các ca osteosarcoma được mô tả có dấu hiệu hình ảnh nào?',
]
retrieval_trials = []
for question in trial_questions:
    sources = search(question, retriever, vectors, chunks)
    retrieval_trials.append({'question': question, 'sources': sources})
    display(Markdown('### ' + question))
    display(pd.DataFrame([{'PMCID': s['case_id'], 'diagnosis': s['diagnosis'],
                           'cosine': s['score'], 'url': s['url']} for s in sources]))
save_json(WORK / 'retrieval_trials.json', retrieval_trials)
''')
md('''
## 5. Hỏi đáp với LLM

LLM nhận cả mô tả ca của các bài truy xuất, trong ngân sách context 4096 token.
Lỗi diễn giải và trích dẫn vẫn có thể xảy ra; cải thiện retrieval không tự sửa hết lỗi LLM.
''')
code('''
llm, tokenizer = load_teacher(HF_TOKEN)
qa_trials = []
for question in trial_questions:
    result = answer(question, retriever, vectors, chunks, cases, llm, tokenizer)
    qa_trials.append(result)
    display(Markdown('### ' + question))
    display(Markdown(result['answer']))
    print('Citation audit:', result['citation_audit'])
save_json(WORK / 'qa_trials.json', qa_trials)
print('Training, evaluation, exported-model reload, index and QA smoke test complete.')
''')
md('''
## 6. Hỏi câu riêng

Sau Run All, sửa câu hỏi dưới và bỏ comment. Output `bone-retriever/` chứa model,
index đã tạo lại, dữ liệu nhãn tự sinh, split IDs, training manifest và metrics trước–sau.
Để inference lần sau không cần train lại: load `trained-retriever` bằng SentenceTransformer,
load `trained_embeddings.npy` và `chunks.json`; dùng cùng prefix query/passsage.
''')
code('''
# question = 'Bệnh nhân đau gót chân và không chịu lực được có ca bệnh xương nào tương tự?'
# result = answer(question, retriever, vectors, chunks, cases, llm, tokenizer)
# display(Markdown(result['answer']))
''')
notebook = nbf.v4.new_notebook(cells=cells, metadata={
    'kernelspec': {'display_name': 'Python 3', 'language': 'python', 'name': 'python3'},
    'language_info': {'name': 'python', 'version': '3.11.0'},
})
nbf.validate(notebook)
for i, cell in enumerate(cells):
    if cell.cell_type == 'code':
        compile(cell.source, f'training_cell_{i}', 'exec')
nbf.write(notebook, OUT / 'train_bone_retriever.ipynb')
print('Built:', OUT / 'train_bone_retriever.ipynb')
