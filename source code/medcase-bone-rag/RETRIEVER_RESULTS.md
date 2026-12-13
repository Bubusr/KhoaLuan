# Kết quả fine-tune retriever — 2026-10-31

Train run: https://www.kaggle.com/code/trnnguynthinnh/medcase-bone-retriever-training

Notebook inference: https://www.kaggle.com/code/trnnguynthinnh/medcase-bone-rag-trained

Training version 1 hoàn tất trên Tesla T4. Base multilingual E5, loss CachedMultipleNegativesRankingLoss, 5 epochs, 45 optimizer steps. Checkpoint epoch 2 được chọn bằng validation MRR@10.

Corpus: 366 ca, 468 chunks. Nguồn được chia trước khi tạo nhãn: 292 fit / 36 dev / 38 test. Sau kiểm tra query còn 264 cặp fit / 30 dev / 36 test.

## Test trước–sau

**Đây là tìm lại bài gốc cho 36 câu hỏi tiếng Việt tự sinh có chi tiết ca bệnh. Không phải đánh giá chẩn đoán, độ đúng câu trả lời hay benchmark câu hỏi tổng quát.**

| Metric | Model nền | Sau fine-tune |
| --- | ---: | ---: |
| Recall@1 | 0.5833 | 0.9722 |
| Recall@5 | 0.8056 | 1.0000 |
| Recall@10 | 0.8056 | 1.0000 |
| MRR@10 | 0.6662 | 0.9861 |
| nDCG@10 | 0.7008 | 0.9897 |

Test không được dùng chọn checkpoint. Không có thử lại hyperparameter sau khi xem test. Mỗi query chỉ có một nguồn liên quan tự gán; nguồn khác phù hợp cũng có thể bị tính là sai.

## Bằng chứng huấn luyện và tái sử dụng

- Đã chạy đủ 45 steps, model xuất ra được nạp lại để tính metric và tạo index.
- Trọng số attention đã thay đổi, không chỉ tính lại embedding bằng model nền.
- SHA256 trước: `de931209fcf71ff7be7ef45e505bc47ccd13a7a096ae0e55977e5ffeab2da604`.
- SHA256 sau: `e4a926b954419fd50c6b3929fc861bba70f57a244d368e25e92f64bd8f1b7efb`.
- File model: `bone-retriever/trained-retriever/` trong Output notebook train.
- Index mới: `trained_embeddings.npy` và `chunks.json`.
- Notebook inference gắn trực tiếp Output notebook train, không chạy huấn luyện lại.

## Kiểm tra câu hỏi tổng quát sau train

| Câu hỏi | Truy xuất | Câu trả lời LLM |
| --- | --- | --- |
| Viêm tủy xương | 4/4 nguồn có nhãn osteomyelitis | Trả lời nhưng thiếu số trích dẫn, còn lỗi dịch |
| Loãng xương | 0/4 nguồn có chẩn đoán osteoporosis; trả về các bệnh khác | Báo không có đủ nguồn phù hợp |
| Osteosarcoma | 4/4 nguồn có nhãn osteosarcoma | Có số trích dẫn nhưng phần lớn trả lời bằng tiếng Trung |

Model cải thiện rõ trên bài toán source recovery tự sinh; chưa xử lý tốt mọi câu hỏi bệnh học tổng quát. Không coi con số Recall@1 97.2% là chất lượng hỏi đáp y khoa 97.2%.

## Giới hạn dữ liệu

Qwen tạo query Việt từ ca Anh. Kiểm tra định dạng không đảm bảo dịch đúng y khoa: một số câu còn từ ngữ giải phẫu sai, pha ngôn ngữ hoặc diễn đạt tuổi chưa chuẩn. Cần chuyên gia rà soát cặp hỏi–tài liệu và tập câu hỏi độc lập trước khi kết luận dùng thực tế. Bộ lọc bệnh xương ban đầu cũng là bộ lọc luật chưa xác nhận lâm sàng.

## Kiểm tra phần mềm

- 10 unit tests đạt; Ruff đạt; Mypy kiểm tra helper và training module đạt.
- Builder kiểm tra nbformat và compile toàn bộ code cell.
- Smoke test CPU bằng tiny BERT thực hiện 4 bước train, cached loss, chọn best checkpoint và reload đạt; đây chỉ là kiểm tra vòng train, không phải metric model bệnh xương.
- Notebook train thực tế hoàn tất GPU, đo metric trên model đã xuất và chạy 3 câu QA thử.

Chi tiết metric, manifest, validation theo epoch và QA nguyên văn nằm trong `training-results/`.

## Xác nhận notebook inference độc lập

Notebook `medcase-bone-rag-trained` version 1 cũng đạt `KernelWorkerStatus.COMPLETE`. Đã xác nhận nạp model từ Output notebook train và dùng index đã xuất, không train lại. Câu thử viêm tủy xương trả 4/4 nguồn thuộc nhóm osteomyelitis; LLM vẫn thiếu số trích dẫn và còn lỗi ngôn ngữ.

Đối chiếu ba câu hỏi tổng quát, cùng corpus/cosine và không dịch query: cả baseline và trained đều tìm đúng nhóm viêm tủy xương/osteosarcoma, cả hai đều lệch ở câu loãng xương. Vì vậy các ví dụ tổng quát này không chứng minh có cải thiện; mức tăng 58.3% → 97.2% chỉ áp dụng cho tập source-recovery tự sinh được mô tả ở trên.
