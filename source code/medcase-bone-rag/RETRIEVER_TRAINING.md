# Fine-tune retriever bệnh xương

Notebook riêng tư: https://www.kaggle.com/code/trnnguynthinnh/medcase-bone-retriever-training

Đã chạy đủ 5 epoch, 45 steps. Xem [RETRIEVER_RESULTS.md](RETRIEVER_RESULTS.md)
để đọc số đo và lỗi còn tồn tại. Notebook hỏi đáp nạp model đã train:
https://www.kaggle.com/code/trnnguynthinnh/medcase-bone-rag-trained

Khác với notebook demo chỉ tạo index, notebook này cập nhật trọng số của
`intfloat/multilingual-e5-base` bằng contrastive learning. Qwen 7B chỉ tạo dữ liệu
huấn luyện và sinh câu trả lời; không được fine-tune.

## Dữ liệu và nhãn

Nguồn là upstream split `train` của MedCaseReasoning, revision cố định trong code.
Lọc bệnh xương bằng luật hiện có; bộ lọc chưa được xác nhận lâm sàng.
Các bài được chia fit/dev/test 80/10/10 theo PMCID, sau khi gộp mô tả ca trùng nhau
theo nội dung đã chuẩn hóa. Chưa có cơ chế phát hiện ca gần trùng do diễn đạt khác.

Mỗi ca lấy chunk đầu làm positive. Teacher Qwen tạo một câu hỏi tiếng Việt có
ít nhất hai chi tiết của ca, rồi gán bài gốc là nguồn liên quan. Đây là nhãn tự sinh
(weak supervision), không phải cặp hỏi–tài liệu do chuyên gia gán nhãn.
Kiểm tra JSON, dấu tiếng Việt, chiều dài, lộ PMCID/URL và query trùng; không tự
khẳng định các câu đã vượt kiểm tra này đúng về mặt y khoa.

## Huấn luyện và đánh giá

- Base model và teacher dùng revision cố định.
- 5 epochs, LR `1e-5`, seed 42, batch 32, cached mini-batch 2, FP16, một GPU.
- `CachedMultipleNegativesRankingLoss`; dùng các positive khác trong batch làm
  negative, tránh text trùng trong batch. Negative có thể nhiễu nếu nhiều ca phù hợp.
- Chỉ cặp fit tham gia gradient. Dev dùng chọn checkpoint qua source MRR@10.
- Test dùng báo cáo trước–sau, không dùng chọn checkpoint/hyperparameter.
- Corpus tìm kiếm cố định có cả các bài held-out. Đây là đánh giá truy xuất:
  model không học bằng gradient trên cặp query/positive của các bài held-out.
- Source Recall@1/5/10, MRR@10, nDCG@10: gộp chunk theo bài trước khi tính rank.
- Mỗi query chỉ gán một nguồn liên quan tự sinh. Điểm không phản ánh đầy đủ các
  nguồn khác cũng có thể đúng, và không đo độ đúng câu trả lời lâm sàng.
- Ghi global step và SHA256 trọng số attention trước–sau để chứng minh có train.
- Nạp lại model đã xuất để đo metric và tạo index, tránh dùng nhầm model nền.
- Inference truy vấn tiếng Việt trực tiếp, không qua dịch sang tiếng Anh.

## Output Kaggle

Trong `/kaggle/working/bone-retriever/`:

| Artifact | Nội dung |
| --- | --- |
| `trained-retriever/` | Model đã fine-tune và tokenizer |
| `trained_embeddings.npy`, `chunks.json` | Index đã tạo lại bằng model đã train |
| `synthetic_queries.jsonl`, `usable_pairs.json` | Query tiếng Việt, positive chunk, source ID, split |
| `query_generation_manifest.json` | Teacher revision, prompt, chữ ký input |
| `source_splits.json` | PMCID nào thuộc fit/dev/test |
| `fit_pairs.json` | Đúng hai cột query/positive đã dùng để train |
| `baseline_metrics.json`, `retrieval_comparison.json` | Kết quả trước–sau và bằng chứng cập nhật trọng số |
| `validation_history.jsonl` | MRR và recall qua các epoch |
| `training_manifest.json` | Tham số, package version, số ca/query |
| `retrieval_trials.json`, `qa_trials.json` | Hỏi trực tiếp tiếng Việt sau train |

## Build và kiểm tra

```powershell
python build_training_notebook.py
python -m pytest test_core.py test_retriever_data.py -q
python -m mypy core.py retriever_data.py train_retriever.py --ignore-missing-imports --follow-imports=skip --check-untyped-defs
python -m ruff check core.py retriever_data.py train_retriever.py build_training_notebook.py test_core.py test_retriever_data.py kaggle-retriever-training/train_bone_retriever.ipynb --ignore E402
```

Các test cục bộ kiểm tra split, metric, kiểm tra nhãn và cột dữ liệu, không tải model
GPU. Kết quả train thực tế phải đọc từ output lần chạy Kaggle.

## Dùng model đã train, không train lại

Tải hoặc gắn output notebook train vào Kaggle. Nạp thư mục `trained-retriever/`
bằng `SentenceTransformer`, vector bằng `numpy.load`, chunk bằng JSON.
Query phải dùng prefix `query: `; passage khi tạo lại index dùng `passage: `.
Không tái sử dụng vector từ notebook demo vì model embedding đã thay đổi.

Tài liệu: [Sentence Transformers training](https://sbert.net/docs/sentence_transformer/training_overview.html),
[Cached contrastive loss source](https://github.com/huggingface/sentence-transformers/blob/v5.1.1/sentence_transformers/losses/CachedMultipleNegativesRankingLoss.py).
