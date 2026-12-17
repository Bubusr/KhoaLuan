# Tiến độ chỉnh sửa Chương 2

## Trạng thái hiện tại

- **Bước 0 – Khảo sát:** Hoàn tất. Chương 2 đang được nạp từ `chapter2_v2.tex`; dàn ý đã được xác định.
- **A1:** Hoàn tất.
- **A1-X:** Hoàn tất — tác giả đã xác nhận.
- **A2:** Tách thành A2a (bố cục đề mục quanh 2.4.3/2.4.5) và A2b (công thức 2.1–2.4) — chưa làm, chờ duyệt.
- **A3:** Hoàn tất — đã hạ 15 đề mục cấp 2.x.x.x trong `2.2-foundation-llm.tex` và `2.4-medical-rag.tex` từ `\subsubsection` sang `\paragraph`; cặp 2.2.2.1/2.2.2.2 giữ nhãn "(a)/(b)".
- **Bước tiếp theo:** trình bày và chờ duyệt A2a.

## Các bước

### Giai đoạn A – Bố cục

- [x] **A1.** Tách các dòng "Đề xuất" khỏi Bảng 2.4, 2.5, 2.8, 2.10 và chuyển nội dung chưa có sang mục 2.6; giữ nguyên vị trí các bảng khảo sát. Giữ dòng ở Bảng 2.11 và diễn đạt các phần đề xuất dưới dạng mục tiêu thiết kế dự kiến, chưa thực nghiệm.
- [x] **A1-X.** Xác minh A1 khớp với bản biên dịch hiện hành — đã xác nhận.
- [x] **A2a.** Giữ nguyên 2.4.3 (thiết kế baseline B0–B5) và 2.4.5 (khung 4 tầng thước đo) tại Chương 2. Đổi tiêu đề thành “Khung baseline đối chuẩn dự kiến” và “Khung thước đo đánh giá RAG lâm sàng”; giữ nguyên cấp `\subsection`, nội dung, công thức, bảng, số liệu và nhãn `tab:rag_baselines`, `fig:rag_metrics`.
- [ ] **A2b.**
  - $Q_c$ và $\Delta$: trùng nội dung với Chương 3, chỉ khác định dạng (tập hợp vs. bộ có thứ tự; `u`/`q` cho câu hỏi). Đề xuất xoá định nghĩa lặp trong `2.6-tong-hop-gaps.tex`, thay bằng câu dẫn tới Chương 3 làm bản chuẩn; không đụng `chapter3.tex`. Kèm rà soát toàn khoá luận xem còn chỗ nào dùng `u` cho câu hỏi để liệt kê riêng.
  - $S_{evidence} = p_{rel} \times s_{appl}$ so với $S_{doc}(C)$ ở Chương 3: **chưa xử lý, chờ tác giả trả lời** — cùng một đại lượng (công thức đổi khi viết Chương 3) hay hai tầng khác nhau (cấp evidence $e_i$ riêng lẻ vs. cấp tài liệu $C$ tổng hợp)?
  - $u_{score} = \alpha u_{rag} + (1-\alpha) u_{llm}$ so với $Conf_{output}$ ở Chương 3: **chưa xử lý, chờ tác giả trả lời** — $u_{score}$ đã bị thay thế hoàn toàn, hay vẫn là khái niệm riêng dùng gián tiếp bên trong $Conf_{output}$?
  - Nhãn `tab:rag_baselines`, `fig:rag_metrics` giữ nguyên nếu có thay đổi liên quan.
- [x] **A3. (mở rộng — rà toàn bộ cấp đề mục 2.x.x.x trong Chương 2, không chỉ 2.4.7.1)**
  Đã rà soát và đối chiếu trực tiếp với phần Mục lục của bản PDF hiện hành: mục lục **đang hiển thị** toàn bộ các cấp này (trang 18–38), không phải nguy cơ lý thuyết. Phát hiện thêm: mục 2.3, 2.5, 2.6 **không có** đề mục cấp 2.x.x.x nào — các công trình/phương pháp riêng lẻ ở đó đã được trình bày bằng tiêu đề in đậm không đánh số (ví dụ UMLS/SNOMED-CT, Dao & Ly, Discuss-RAG, MedRAG). Đây là chuẩn đúng, chỉ 2.2 và 2.4 chưa theo. Danh sách đầy đủ 15 vị trí cần xử lý:

  | Vị trí | Tên mục | Thuộc mục con của |
  |---|---|---|
  | 2.2.2.1 | Mô hình mã nguồn đóng | 2.2.2 |
  | 2.2.2.2 | Mô hình trọng số mở | 2.2.2 |
  | 2.2.3.1 | Nhóm 1: Tiếp tục tiền huấn luyện trên y văn | 2.2.3 |
  | 2.2.3.2 | Nhóm 2: Tinh chỉnh chỉ thị trên dữ liệu y khoa | 2.2.3 |
  | 2.2.3.3 | Nhóm 3: Học tăng cường giảm ảo giác | 2.2.3 |
  | 2.2.3.4 | Nhóm 4: Suy luận trên hồ sơ bệnh án điện tử | 2.2.3 |
  | 2.2.3.5 | Nhóm 5: Mô hình và hệ thống chuyên khoa cơ xương khớp | 2.2.3 |
  | 2.4.1.1 | Mục tiêu và nguyên tắc phương pháp luận | 2.4.1 |
  | 2.4.1.2 | Hai trục phân loại độc lập của hệ thống RAG lâm sàng | 2.4.1 |
  | 2.4.4.1 | Myers et al. (JAMIA 2025) | 2.4.4 |
  | 2.4.4.2 | Ali et al. (2026) | 2.4.4 |
  | 2.4.4.3 | AlMannaa et al. (AACL-IJCNLP 2026) | 2.4.4 |
  | 2.4.4.4 | Myers et al. (JAMIA 2026) | 2.4.4 |
  | 2.4.4.5 | Các tiếp cận bổ trợ và hợp nhất dữ liệu lâm sàng không đồng nhất | 2.4.4 |
  | 2.4.7.1 | Đặc thù truy xuất trên EHR | 2.4.7 |

  **Hướng xử lý đề xuất (hướng 2 — hạ cấp thật, không chỉ ẩn khỏi mục lục):** đổi toàn bộ 15 mục trên từ đề mục đánh số (`\subsubsection`) sang tiêu đề in đậm không đánh số chạy liền đoạn văn (`\paragraph`), đồng bộ với cách 2.3/2.5/2.6 đang trình bày — không sửa `docs/main.tex`, không đụng `chapter3.tex`.
  *(Có xét hướng 1 — chỉ hạ `tocdepth` trong `main.tex` để ẩn khỏi mục lục mà không sửa thân bài — nhưng hướng này không giải quyết việc số thứ bậc vẫn hiện trong thân bài, và đụng ra ngoài phạm vi Chương 2 nên không chọn, trừ khi tác giả yêu cầu lại.)*

  **Đã chốt:** với riêng 2.2.2.1/2.2.2.2, giữ dạng "(a) Mô hình mã nguồn đóng / (b) Mô hình trọng số mở".
- [ ] **A4.** Lập danh sách các đoạn lặp ở mục 2.4 dự kiến cắt/gộp để tác giả duyệt; chưa tự cắt trước khi được duyệt.
 - [x] **A4.** Đã rút gọn các câu dẫn lặp trong mục 2.4; giữ nguyên cấu trúc, bảng, công thức, số liệu, nhãn và các phân mục chính.
- [ ] **A5.** Đề xuất dàn ý bổ sung cho mục 2.3, nhưng chưa tự viết nội dung mới. Tác giả đã chọn ghi nhận Bảng 2.5 chỉ có so sánh định tính là giới hạn phương pháp luận. Bước bổ sung khi có benchmark chung cần tài liệu nguồn có số liệu định lượng từ tác giả; chưa cung cấp nên chưa mở rộng mục 2.3 hoặc bổ sung số liệu.

### Giai đoạn B – Lập luận

- [x] **B1.** Đã chốt phương án: mô hình nền được để mở giữa các ứng viên phù hợp và chỉ chốt sau thí nghiệm. Chưa sửa nội dung Chương 1–3 ở bước này; chưa xác định mô hình thay thế cụ thể.
- [x] **B2.** Đã thu hẹp phát biểu tại Khoảng trống 4.2: `Knowing When to Abstain` chủ yếu hai nhánh, KnowGuard đã có ba nhánh, MediQ được ghi nhận là công trình hỏi-thêm nhưng chưa đưa vào đối chiếu định lượng. Không thay đổi Bảng 2.10.
- [x] **B3.** Đã chốt: benchmark cơ xương khớp tiếng Việt được ghi là giới hạn, không tuyên bố tự xây benchmark trong Chương 2. Đồng bộ sang Chương 1 cần xác nhận kế hoạch thực nghiệm riêng.
- [ ] **B4.** Đề xuất hạ mức khẳng định khi so sánh OrthoPilot với CHEESE-32B do nhiều thành phần gây nhiễu.
- [ ] **B5.** Rà kết luận về MedGemma, AlMannaa và con số 13–38% sau khi tác giả đối chiếu bài gốc.
- [ ] **B6.** Đề xuất sửa các diễn giải số liệu 48,73%–59,2% và nhóm mô hình đạt 80–85%.
- [ ] **B7.** Rà câu khẳng định tuyệt đối; hỏi tác giả phương pháp tìm tài liệu hoặc thu hẹp phạm vi phát biểu khi thiếu thông tin.
- [ ] **B8.** Lập bảng đối chiếu Khoảng trống → Giải pháp ở mục 2.6 → Mục Chương 3 → Cách đánh giá; chỉ ra ô còn trống. Dùng bảng này như cơ chế tự rà soát chung: sau mỗi bước A hoặc B làm thay đổi một bảng số liệu hay một khoảng trống, đối chiếu lại xem có ô nào trở nên mâu thuẫn hoặc bỏ sót hay không, thay vì chỉ chạy một lần ở cuối.

## Quy ước thực hiện

- Mỗi phiên đọc lại `prompt-sua-chuong-2.md`; chi tiết từng bước lấy theo file này.
- Mỗi lượt chỉ làm một bước (hoặc một mục con, như A2a/A2b); trước khi sửa nội dung phải nêu file, vị trí, vấn đề và phương án để tác giả duyệt.
- Chỉ sửa file thuộc Chương 2. Không sửa `chapter3.tex` hay bất kỳ file nào ngoài Chương 2 (kể cả `docs/main.tex` để đổi `tocdepth`), trừ khi tác giả duyệt riêng ngoài phạm vi này.
- Không tự thêm nguồn, số liệu, kết quả hoặc trích dẫn; giữ nguyên `\label` và không sửa `.bib`.
- "Đối chiếu chéo" nghĩa là kiểm tra lại tính nhất quán của số liệu/bảng biểu/cấu trúc đề mục đã có sẵn trong Chương 2 — không phải đi tìm hoặc suy ra nội dung mới chưa có trong tài liệu gốc.
- Khi một công thức/khái niệm trong Chương 2 có thể trùng hoặc mâu thuẫn với Chương 3, không tự suy đoán ý nghĩa toán học — nêu rõ các khả năng và chờ tác giả xác nhận trước khi sửa.
- Chỉ sửa file thuộc Chương 2; cập nhật trạng thái sau mỗi bước được duyệt.