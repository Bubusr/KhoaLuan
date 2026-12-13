# MedCase Bone RAG — Kaggle

**Fine-tune retriever:** xem [RETRIEVER_TRAINING.md](RETRIEVER_TRAINING.md).
Notebook train riêng: https://www.kaggle.com/code/trnnguynthinnh/medcase-bone-retriever-training
Notebook hỏi đáp dùng model đã train, không train lại:
https://www.kaggle.com/code/trnnguynthinnh/medcase-bone-rag-trained
Kết quả trước–sau và giới hạn: [RETRIEVER_RESULTS.md](RETRIEVER_RESULTS.md).
Phần dưới mô tả bản demo ban đầu dùng embedding chưa fine-tune.

Notebook riêng tư: https://www.kaggle.com/code/trnnguynthinnh/medcase-bone-rag

Version 3 đã chạy GPU hoàn tất: **366 ca**, **468 chunks**. Xem
[VERIFICATION.md](VERIFICATION.md) để biết bằng chứng và giới hạn quan sát được.

## Dùng thử

1. Mở link bằng tài khoản Kaggle `trnnguynthinnh`, chọn **Edit**.
2. Bật **Internet**, chọn **GPU T4**, rồi **Run All**.
3. Cell cuối: bỏ comment và thay câu hỏi:

```python
question = 'Những ca viêm tủy xương trong nguồn có biểu hiện nào?'
show_answer(ask(question, top_k=4))
```

Mỗi câu độc lập. Có thể hỏi tiếng Việt hoặc tiếng Anh. Lần đầu cần tải dataset,
embedding và LLM. Không cần API LLM trả phí. Nếu Hugging Face yêu cầu token,
thêm secret `HF_TOKEN` trong Kaggle và cho notebook quyền đọc; không ghi token vào code.
Dataset và model hiện là nguồn công khai.

## Phạm vi

- Dataset `zou-lab/MedCaseReasoning`, revision cố định trong `core.py`.
- Chỉ `train` làm corpus. Không nạp `val` hoặc `test`.
- Lọc bệnh xương theo `final_diagnosis`, không lọc bằng từ khóa trong toàn bài.
- Tên u mơ hồ cần thêm vị trí xương trong chẩn đoán/tiêu đề.
- Loại các nhãn u ngoài xương, u bao gân, tổn thương mắt và ca động vật nhận diện
  được từ tiêu đề. U và đa u tủy cần vị trí xương trong chẩn đoán/tiêu đề;
  cách lọc bảo thủ này có thể bỏ sót ca thực sự có tổn thương xương.
- Không mở rộng sang bệnh khớp, cơ, gân. Đây là bộ lọc luật chưa được xác nhận
  lâm sàng, có thể bỏ sót và còn nhầm. Kiểm tra CSV audit trước khi dùng nghiên cứu.
- Deduplicate PMCID; chunk theo token. Mỗi chunk có tiêu đề, chẩn đoán và mô tả ca.
- Không index `diagnostic_reasoning`. Không coi hỏi đáp demo là benchmark chẩn đoán.
- Embedding `intfloat/multilingual-e5-base`, chuẩn hóa L2. Hybrid retrieval: 35%
  cosine + 65% BM25 chuẩn hóa theo điểm cao nhất của truy vấn; nếu BM25 bằng 0
  thì dùng cosine. Trọng số là baseline thủ công, chưa tune trên tập đánh giá.
- Câu hỏi tiếng Việt được LLM chuyển thành truy vấn tiếng Anh trước retrieval.
  Truy vấn được hiển thị và lưu để phát hiện dịch sai thuật ngữ.
- LLM `Qwen/Qwen2.5-7B-Instruct`, NF4 4-bit, một GPU; không fine-tune.
- Trích dẫn theo chunk thực gửi vào prompt. Citation audit chỉ kiểm tra số nguồn,
  không xác minh nội dung câu trả lời. Điểm cosine không phải độ tin cậy y khoa.

## Output

Trong `/kaggle/working/bone-rag/`:

| File | Nội dung |
| --- | --- |
| `filter_audit.csv` | Toàn bộ train: giữ/loại và luật khớp |
| `bone_cases.jsonl` | Ca bệnh xương sau lọc và loại trùng |
| `chunks.json` | Các đoạn truy xuất, PMCID, link bài gốc |
| `embeddings.npy` | Vector index |
| `manifest.json` | Dataset/model revision, package version, số ca/chunk |
| `qa_history.jsonl` | Câu hỏi, câu trả lời, nguồn và citation audit |

Không nhập dữ liệu nhận dạng bệnh nhân. Case report không phải clinical guideline;
notebook dùng thử nghiệm học thuật, không thay thế chẩn đoán/điều trị.
Không có ngưỡng từ chối retrieval đã hiệu chuẩn; cần đọc nguồn khi đánh giá câu trả lời.

## Build và kiểm tra cục bộ

```powershell
python build_notebook.py
python -m pytest test_core.py -q
python -m ruff check core.py build_notebook.py test_core.py medcase_bone_rag.ipynb --ignore E402
python -m mypy core.py --ignore-missing-imports --check-untyped-defs
```

Builder kiểm tra nbformat và compile từng code cell. Test không tải model, không
chứng minh chất lượng y khoa. Cần chạy notebook trên Kaggle để kiểm tra GPU end-to-end.

## Tài liệu

- [Dataset](https://huggingface.co/datasets/zou-lab/MedCaseReasoning)
- [Multilingual E5 và prefix retrieval](https://huggingface.co/intfloat/multilingual-e5-base)
- [Qwen2.5-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct)
- [Hugging Face Datasets](https://huggingface.co/docs/datasets/loading)
