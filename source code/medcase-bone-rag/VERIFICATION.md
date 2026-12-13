# Kiểm chứng — 2026-10-31

Kaggle notebook riêng tư: https://www.kaggle.com/code/trnnguynthinnh/medcase-bone-rag

Version 3 chạy GPU xong, API trả `KernelWorkerStatus.COMPLETE`.
Đã tải và đọc `manifest.json`, `qa_history.jsonl` và log thực thi.

- Corpus: **366 ca train**, **468 chunks**. Không index val/test.
- Model: **Qwen/Qwen2.5-7B-Instruct**, NF4 4-bit.
- Model revision: `a09a35458c702b33eeacc393d103063234e8bc28`.
- Embedding revision: `d128750597153bb5987e10b1c3493a34e5a4502a`.
- Dataset revision: `469a5365bc534b5b2b9cfbc52b2ef2a10f43a339`.
- Runtime packages: torch `2.11.0+cu128`, transformers `4.57.3`,
  datasets `4.8.5`, sentence-transformers `5.1.1`, accelerate `1.14.0`,
  bitsandbytes `0.50.2`.
- Demo hỏi tiếng Việt về biểu hiện/bằng chứng chẩn đoán loãng xương.
- Top 4 sources đều là ca liên quan loãng xương:
  `PMC5635183`, `PMC6475654`, `PMC11700235`, `PMC10823825`.
- Câu trả lời tiếng Việt có `[1]`, `[2]`, `[3]`; không có số nguồn ngoài danh sách.

Kiểm tra cục bộ: 6 test đạt; Ruff đạt cho helper, builder, tests và notebook;
Mypy đạt cho helper; nbformat validation và compile toàn bộ code cell đạt.

## Giới hạn đã quan sát

Đây là xác minh pipeline, **không phải xác minh tính đúng y khoa**.
Demo còn dịch thuật ngữ giải phẫu chưa chính xác và có chi tiết gán nhầm ca.
Citation audit chỉ kiểm tra số nguồn tồn tại, không đo factual grounding.
Chunk truy xuất có thể thiếu phần đầu/cuối ca; xem bài gốc để đối chiếu.
Chưa có đánh giá tập câu hỏi độc lập, nhãn bác sĩ hay ngưỡng từ chối đã hiệu chuẩn.
Bộ lọc bảo thủ chưa được xác nhận lâm sàng; có thể bỏ sót hoặc giữ nhầm ca.

Trong hai lần smoke test trước, dense retrieval lẫn `osteoporosis` với
`osteopoikilosis`, model 3B còn diễn giải sai. Bản hiện tại dùng hybrid BM25 +
cosine và model 7B; một câu demo cải thiện không chứng minh chất lượng trên mọi câu hỏi.
