# Tóm tắt paper Xu et al. (2025)

Xu, X., Dumontier, M. và Sun, C. (2025). *Using Clinical Guidelines, Domain Ontology, and LLMs for Personalized Leukemia Treatment Recommendations*. SeWebMeDa@ESWC, CEUR Workshop Proceedings, tập 4001. [Toàn văn](https://ceur-ws.org/Vol-4001/paper3.pdf#page=1)

## Bài toán

Từ mô tả một ca bạch cầu lymphoblastic cấp (ALL), hệ thống cần sinh khuyến cáo điều trị phù hợp với hướng dẫn NCCN và giải thích các bước dẫn đến khuyến cáo. Tác giả khảo sát cách biểu diễn guideline ảnh hưởng đến chất lượng đầu ra của LLM. [Mục 1](https://ceur-ws.org/Vol-4001/paper3.pdf#page=1)

## Pipeline dựa trên đồ thị

1. **Chuẩn bị guideline.** Chuyển sơ đồ quyết định trong guideline NCCN thành đồ thị theo từng phân nhóm ALL. Tác giả kiểm tra thủ công logic phân nhánh, độ đầy đủ của các quy trình và các tham chiếu trong đồ thị.
2. **Liên kết ontology.** Gắn các khái niệm y khoa trong đồ thị với thực thể và định nghĩa từ Human Phenotype Ontology (HPO) và Orphanet Rare Disease Ontology (ORDO).
3. **Xử lý ca bệnh.** LLM trích các đặc điểm liên quan như tuổi, bệnh đồng mắc và đáp ứng điều trị. Các dữ kiện này được dùng để truy vấn đồ thị và chọn đường đi phù hợp.
4. **Sinh khuyến cáo.** LLM trình bày đặc điểm ca bệnh đã trích xuất, đường đi được chọn, lý do tại từng bước và tham chiếu guideline. [Mục 3](https://ceur-ws.org/Vol-4001/paper3.pdf#page=3) · [Hình 4](https://ceur-ws.org/Vol-4001/paper3.pdf#page=6)

## Thí nghiệm

**Dữ liệu.** Tác giả lấy các đường điều trị hợp lệ từ đồ thị guideline, dùng GPT-4o sinh mô tả tương ứng cho **20 ca tổng hợp** và tạo khuyến cáo tham chiếu dựa trên từng đường đi. Các cấu hình được thử trên GPT-3.5 Turbo, GPT-4 và Llama-2-70B, theo tên mô hình trong phần phương pháp và bảng kết quả. [Mục 3.2](https://ceur-ws.org/Vol-4001/paper3.pdf#page=4) · [Mục 4](https://ceur-ws.org/Vol-4001/paper3.pdf#page=6)

| Cấu hình | Đầu vào và cách sinh |
| --- | --- |
| Baseline | Mô tả ca bệnh và prompt chung |
| RAG văn bản | Truy xuất nội dung liên quan từ guideline ở dạng văn bản |
| Chain-of-thought (CoT) | Guideline ở dạng Markdown giữ cấu trúc và prompt suy luận từng bước |
| Dựa trên đồ thị | Truy vấn đồ thị guideline có liên kết ontology dựa trên đặc điểm ca bệnh |

**Chỉ số.** Bài đo độ liên quan của câu trả lời với đặc điểm ca bệnh, mức tuân thủ guideline, tỷ lệ bao phủ các bước điều trị và mức khớp thứ tự nút với đường đi tham chiếu. Các điểm nằm trong khoảng 0–1. [Mục 4.1](https://ceur-ws.org/Vol-4001/paper3.pdf#page=7)

## Kết quả và kết luận

| GPT-4 | Độ liên quan | Tuân thủ guideline | Đầy đủ bước điều trị | Khớp đường đi |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 0,513 | 0,475 | 0,462 | — |
| RAG văn bản | 0,580 | 0,549 | 0,541 | — |
| CoT | 0,642 | 0,631 | 0,628 | 0,639 |
| Dựa trên đồ thị | **0,690** | **0,662** | **0,685** | **0,698** |

Dấu gạch biểu thị chỉ số được ghi là N/A trong bài. Cấu hình đồ thị đạt điểm cao nhất trên cả ba LLM ở các chỉ số được báo cáo. Kết quả cho thấy trên bộ ca này, LLM dùng đồ thị theo sát các bước và đường điều trị tham chiếu hơn. [Bảng 1–3](https://ceur-ws.org/Vol-4001/paper3.pdf#page=8)

**Giới hạn.** Ca bệnh được sinh từ chính các đường đi trong đồ thị, nên thí nghiệm chủ yếu kiểm tra khả năng tái hiện logic guideline trên ca tổng hợp. Mức khái quát sang ca thật còn cần được đánh giá. Cấu hình đồ thị đưa vào cả cấu trúc quyết định và liên kết ontology, vì vậy các bảng kết quả chỉ cho thấy hiệu quả của cấu hình kết hợp. Tác giả cũng ghi nhận công đoạn sửa đồ thị thủ công và đề xuất đánh giá thêm với bác sĩ. [Mục 4](https://ceur-ws.org/Vol-4001/paper3.pdf#page=6) · [Mục 6](https://ceur-ws.org/Vol-4001/paper3.pdf#page=9)
