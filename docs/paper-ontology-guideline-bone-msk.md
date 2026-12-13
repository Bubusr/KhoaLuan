# Áp dụng đồ thị guideline và ontology vào Bone/MSK QA

**Bài tham chiếu.** Xu, X., Dumontier, M. & Sun, C. (2025). *Using Clinical Guidelines, Domain Ontology, and LLMs for Personalized Leukemia Treatment Recommendations*. SeWebMeDa@ESWC, CEUR Workshop Proceedings, tập 4001. [Toàn văn](https://ceur-ws.org/Vol-4001/paper3.pdf#page=1)

## Bài báo làm gì?

Nhóm tác giả chuyển các sơ đồ quyết định trong guideline NCCN về bạch cầu lymphoblastic cấp thành đồ thị và liên kết các khái niệm y khoa với ontology. Khi nhận mô tả ca bệnh, hệ thống trích xuất các đặc điểm lâm sàng, tìm đường đi phù hợp trong đồ thị, rồi dùng các bước quyết định và tham chiếu guideline để giải thích khuyến cáo. [Phương pháp, Mục 3](https://ceur-ws.org/Vol-4001/paper3.pdf#page=3)

Bài so sánh bốn cấu hình: LLM cơ sở, RAG văn bản, suy luận từng bước trên guideline đã cấu trúc và phương pháp dựa trên đồ thị. Trên **20 ca tổng hợp** được sinh từ các đường đi hợp lệ trong guideline, GPT-4 đạt điểm tuân thủ guideline **0,662 với đồ thị** và **0,549 với RAG văn bản**. Đây là kết quả sơ bộ trên bộ ca tổng hợp của nghiên cứu. [Thiết kế thí nghiệm](https://ceur-ws.org/Vol-4001/paper3.pdf#page=6) · [Kết quả, Bảng 3](https://ceur-ws.org/Vol-4001/paper3.pdf#page=8)

## Vì sao phù hợp với Bone/MSK v3?

Hai hệ thống cùng cần nối **dữ kiện của ca bệnh → điều kiện trong guideline → khuyến cáo có nguồn**. Trong v3, Stage 4 tìm bằng chứng bằng văn bản và đồ thị. Stage 5 đánh giá khả năng áp dụng dựa trên vị trí giải phẫu, nhóm bệnh lý, mức độ và các ràng buộc như tuổi hay chống chỉ định. Cách biểu diễn đường đi của Xu và cộng sự giúp cụ thể hóa phần giải thích của Stage 5: điều kiện nào trong guideline đã dẫn tới kết luận cho ca này. [Bài báo, Hình 4](https://ceur-ws.org/Vol-4001/paper3.pdf#page=6) · [Stage 5 của Bone/MSK v3](../bone_msk_qa_full_system_v3.md#stage-5--evidence-evaluation-relevance--applicability-giữ-nguyên--mới)

## Gap và cách áp dụng

Bài Xu dùng ontology chủ yếu để liên kết thực thể và bổ sung định nghĩa. Bài chưa báo cáo phép thử có kiểm soát trong đó một dữ kiện quyết định bị đổi hoặc lược bỏ để xem hệ thống có đổi kết luận đúng hay không. V3 đã dự kiến điều kiện có cấu trúc và kiểm thử phản thực. Hướng phát triển là **kiểm tra từng điều kiện của khuyến cáo và lưu lại dữ kiện làm căn cứ cho kết quả kiểm tra**. [Giới hạn của bài, Mục 6](https://ceur-ws.org/Vol-4001/paper3.pdf#page=9)

1. **Stage 2:** Chọn một guideline cơ xương khớp. Tách từng khuyến cáo, lưu phiên bản, mục hoặc trang nguồn. Mã hóa điều kiện bắt buộc, điều kiện thay thế và ngoại lệ. Liên kết các khái niệm xuất hiện trong điều kiện với ontology Bone/MSK.
2. **Stage 5:** Đối chiếu dữ kiện từ `CaseInput` với từng điều kiện của các khuyến cáo Stage 4 tìm được. Với mỗi điều kiện, ghi `đạt`, `vi phạm` hoặc `chưa đủ dữ kiện`, kèm đoạn guideline và dữ kiện trong ca làm căn cứ.
3. **Stage 6–7:** Nếu thiếu một dữ kiện có thể làm đổi kết luận, chuyển trường đó sang Stage 6 để tìm hoặc hỏi bổ sung. Stage 7 dùng kết quả kiểm tra và đoạn guideline gốc khi diễn giải khả năng áp dụng.

## Thí nghiệm đề xuất

Giữ cố định câu hỏi, guideline và danh sách ứng viên Stage 4. Với mỗi ca, tạo ba phiên bản chỉ khác một dữ kiện quyết định: **thỏa điều kiện**, **vi phạm** và **bị lược bỏ**. So sánh cách chấm Stage 5 hiện tại trong đặc tả với bộ kiểm tra theo từng điều kiện. Dùng khuyến cáo gốc và nhãn do chuyên gia duyệt để đo **tỷ lệ kết luận áp dụng sai**, **tỷ lệ giữ được khuyến cáo thực sự phù hợp** và **tỷ lệ xác định đúng dữ kiện còn thiếu**.

**Câu hỏi nghiên cứu.** Kiểm tra từng điều kiện guideline bằng ontology có giảm lỗi kết luận khuyến cáo áp dụng được khi hồ sơ cơ xương khớp thiếu dữ kiện, đồng thời giữ được các khuyến cáo phù hợp hay không? Đóng góp dự kiến nằm ở cách kiểm tra, truy vết và đánh giá trên Bone/MSK QA. Biểu diễn guideline dưới dạng luật thực thi được đã có tiền lệ. [Gupta và cộng sự, 2026](https://onlinelibrary.wiley.com/doi/full/10.1002/lrh2.70114)
