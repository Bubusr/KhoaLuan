# Ghi chú hiện trạng RAG (kiểm tra ngày 2026-11-15)

Workspace có **2 hệ RAG tách biệt**, không dùng chung dữ liệu hay model.

| | A. Web demo `versions/v0.1.0` | B. `medcase-bone-rag` (Kaggle) |
|---|---|---|
| Dạng chạy | Flask web, `app.py`, `http://127.0.0.1:5001` | Notebook Kaggle (GPU T4) |
| Có train không | **Không.** Không fine-tune embedding hay LLM | **Có**, fine-tune retriever (embedding) |
| Dữ liệu | `data/corpus/corpus.json`: 1000 chunk tự sinh | Dataset công khai `zou-lab/MedCaseReasoning` (ca bệnh PubMed Central) |
| Embedding | `neuml/pubmedbert-base-embeddings` (gốc) | `intfloat/multilingual-e5-base` → đã fine-tune |
| LLM | g4f (OperaAria, miễn phí) → fallback mock rule-based; Gemini đang bị tắt trong code | `Qwen/Qwen2.5-7B-Instruct` 4-bit, không fine-tune |

---

## A. Web demo `versions/v0.1.0` (đây là "web RAG")

### Đang làm gì
Sandbox so sánh 3 mức RAG cho câu hỏi bệnh xương khớp (tiếng Anh/Việt). Mỗi câu hỏi chạy song song:
- **Level 0 – Vanilla Hybrid**: dense cosine (PubMedBERT) + BM25, `alpha=0.5`, lấy top-k → LLM.
- **Level 1 – Concept filter**: parser trích khái niệm, cộng điểm chunk có khái niệm khớp.
- **Level 2 – Ontology-guided**: reranker dùng `data/ontology/ontology.json` (58 concept, 26 relation) để boost theo tuổi/giai đoạn/intent và **phạt nặng chunk vi phạm chống chỉ định**.

Luồng: `ClinicalParser` → `HybridRetriever` → `OntologyReranker` → `ClinicalGenerator` (`src/pipeline.py`). Có Langfuse tracing nếu điền key trong `.env`.

### "Train" cái gì
Không có bước huấn luyện. Vector được tính lúc khởi động từ `corpus.json`, giữ in-memory (numpy). Bảng changelog cũng ghi rõ không fine-tune.

Lưu ý thực tế trong code:
- **Parser** đang `use_llm = False`, nên chỉ nhận diện bằng **luật từ khóa** (`_mock_parse`), không gọi LLM.
- **Generator**: Gemini bị comment out ("Gemini disabled by user"). Với câu hỏi y khoa, code luôn đi vào `_mock_generate`: câu trả lời là **ghép lại nội dung chunk, không có LLM**. g4f/OperaAria chỉ được gọi cho câu hỏi ngoài chủ đề. README vẫn ghi `gemini-3.6-flash`, chỗ này đã lệch. (Đã xác nhận khi chạy web ngày 2026-11-15: câu trả lời trùng nguyên văn chunk P0001.)

### Dữ liệu lấy từ đâu
- `corpus.json` và `ontology.json` được **sinh bằng script** `scripts/generate_scaled_benchmark.py`, không crawl từ tài liệu thật. `src/crawler.py` cũng chỉ là list 5 đoạn viết tay, tên gọi "crawler" nhưng không crawl.
- Gồm khoảng 73 đoạn nội dung soạn tay (tóm tắt kiến thức kiểu guideline, 12 bệnh xương khớp + vài ca đa bệnh như OA + loét dạ dày, gút + suy thận). Phần còn lại tới đủ 1000 chunk là **template lặp**: điền tên bệnh + tên guideline (ACR, EULAR, IOF, AAOS, KDIGO, Endocrine Society, OARSI, BSR) vào 6 mẫu câu chung chung.
- Đã kiểm tra: **1000 chunk nhưng chỉ có 73 `text` khác nhau**. Nhiều chunk trùng hệt nhau, chỉ khác tiêu đề và ID.
- Tên guideline gắn vào chunk là nhãn trong template, **không phải trích dẫn thật** (không có URL, trang, hay đoạn gốc). Changelog nhắc WHO 2020, AAOS 2018, ACR làm nguồn tham khảo, nhưng trong repo không có file gốc hay bước trích xuất nào từ chúng.
- Test: `tests/test_cases.json` có 50 ca vignette, cũng do script sinh.

### Tài liệu lệch nhau, cần sửa trước khi đưa vào luận văn
- README gốc ghi "9 đoạn ngữ liệu, 7 ca". Changelog ghi "200 chunks", embedding `all-MiniLM-L6-v2`. Thực tế: 1000 chunk (73 duy nhất), 50 test case, PubMedBERT.
- README ghi model Gemini, code thực tế dùng g4f/mock.

---

## B. `medcase-bone-rag` (bản có train thật)

### Train cái gì
Fine-tune **retriever** `intfloat/multilingual-e5-base` bằng contrastive learning (`CachedMultipleNegativesRankingLoss`, 5 epoch, 45 step, LR 1e-5, batch 32, chọn checkpoint epoch 2 theo dev MRR@10). Qwen 7B **chỉ** dùng làm teacher sinh câu hỏi và sinh câu trả lời, không được train. Có SHA256 trọng số trước/sau chứng minh đã train (`RETRIEVER_RESULTS.md`).

### Dữ liệu
- `zou-lab/MedCaseReasoning`, chỉ split `train`, revision cố định `469a536…`.
- Lọc bệnh xương theo `final_diagnosis` bằng luật (chưa được xác nhận lâm sàng), bỏ trùng theo PMCID → **366 ca, 468 chunk**. Không index `diagnostic_reasoning`.
- Nhãn huấn luyện là **weak supervision**: Qwen sinh 1 câu hỏi tiếng Việt cho mỗi ca, gán bài gốc làm positive. Chia 292/36/38 bài (fit/dev/test) → 264/30/36 cặp hỏi–đáp.

### Kết quả (36 câu test tự sinh)
Recall@1 0.58 → 0.97, MRR@10 0.67 → 0.99. Đây chỉ là đo khả năng tìm lại đúng bài gốc, không đo độ đúng câu trả lời. Với câu hỏi tổng quát, kết quả còn yếu: hỏi "loãng xương" thì 0/4 nguồn đúng, vì corpus gần như không có ca loãng xương.

### Đang làm gì
Hỏi đáp trên ca bệnh có trích dẫn chunk, chạy ở notebook Kaggle `medcase-bone-rag-trained` (nạp model đã train, không train lại). Model và index nằm trong Output của notebook Kaggle, **không có trong repo**.

---

## Kết luận ngắn
- Web demo (A) **chưa train gì**. Nó là pipeline RAG + ontology chạy trên corpus tổng hợp/template, dùng để so sánh 3 level.
- Phần "đã train" duy nhất là **retriever của B**, trên ca bệnh thật từ MedCaseReasoning, nhưng **chưa được tích hợp vào web A**.
