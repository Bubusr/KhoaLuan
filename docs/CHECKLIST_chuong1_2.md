# Checklist sửa Chương 1 & Chương 2

> Lập ngày 2026-12-06, từ đợt rà soát Chương 1 (`content/chapter1/1.1`–`1.5`) và Chương 2 (`chapter2_v2` → `2.1`–`2.6`).
> Thứ tự: **chốt quyết định trước → sửa Chương 1 → sửa Chương 2 → dọn dẹp → biên dịch lại**.

---

## A. Các quyết định cần chốt (làm trước, vì mọi sửa đổi phía sau phụ thuộc vào đây)

- [ ] **A1. Bài toán chính là gì?**
  - (a) Hỏi–đáp trên **tài liệu y khoa** (giáo trình, phác đồ), theo Chương 1 hiện tại, hay
  - (b) Hỗ trợ lâm sàng trên **bệnh án EHR** cơ xương khớp ($\mathcal{P}, \mathcal{M}_{clin}, \mathcal{M}_{img}, \mathcal{L}$), theo Chương 2–3 hiện tại, hay
  - (c) Kết hợp cả hai: hỏi trên kho phác đồ **có kèm** bối cảnh bệnh nhân.
  - Gợi ý: chọn (c) hoặc (b), để không phải viết lại Chương 2–3.
  - Lưu ý: code `source code/medcase-bone-rag/` dùng loại dữ liệu nào thì chọn theo loại đó.
- [ ] **A2. Ai là người dùng?** Chỉ bác sĩ/sinh viên y, hay cả người bệnh? Nếu có người bệnh thì cần thêm yêu cầu dễ đọc và lời lẽ đồng cảm. Nếu không thì bỏ hẳn khỏi Chương 1.
- [ ] **A3. Hệ thống có bao nhiêu hành động?**
  - Chương 1 dùng 3 hành động: Answer / Abstain / Escalate.
  - Chương 2–3 dùng 4 hành động: ANSWER_CLEAN / ANSWER_WITH_WARNING / ASK_MORE / ABSTAIN.
  - Cần chốt một tập duy nhất. Nếu muốn giữ "chuyển chuyên gia" thì có thể thêm ESCALATE thành 5 hành động, nhưng phải sửa cả Chương 3.
- [ ] **A4. Truy xuất lai kết hợp điểm bằng cách nào?** Cộng tuyến tính $\alpha s_{dense} + (1-\alpha)s_{sparse}$ (Chương 1) hay RRF (Chương 2)? Code thực tế dùng cách nào thì ghi theo cách đó.
- [ ] **A5. Thực tế phần nào được huấn luyện?**
  - Có huấn luyện bộ truy xuất (với $\mathcal{L}_{ret}$, mẫu âm khó) không?
  - Có SFT/QLoRA LLaMA-3.1-8B không?
  - $\psi$ được học hay chỉ là ngưỡng đặt tay?
  - Phần nào chưa làm thì bỏ khỏi mục 1.4, hoặc ghi rõ là "định hướng".
- [ ] **A6. Có giữ song ngữ Việt–Anh và hội thoại nhiều lượt làm đóng góp không?** Nếu giữ thì Chương 2 phải khảo sát thêm hai hướng này (hiện gần như chưa có).
- [ ] **A7. Chốt bảng ký hiệu chung cho Chương 1–3** (xem mục B4).

---

## B. Chương 1

- [ ] **B1.** Đổi tên chương: "Tổng quan nghiên cứu" → **"Giới thiệu"** (`Chapter1-introduction.tex:1`).
- [ ] **B2.** Xóa tiểu mục "Thách thức và khoảng trống nghiên cứu" trong `1.1`, vì nó trùng với `1.3` (đang ghi 5 nhóm, trong khi `1.3` ghi 4 nhóm). Đoạn kết của `1.1` chỉ nên dẫn sang `1.2`.
- [ ] **B3.** Viết lại `1.4-Phat-bieu-bai-toan.tex` theo các quyết định A1, A3, A4, A5:
  - Đầu vào: thêm bệnh án hoặc các cờ xét nghiệm nếu chọn (b) hoặc (c).
  - Đầu ra: dùng tập $\Delta$ đã chốt ở A3.
  - Pipeline suy diễn: thêm các bước tách 5 khía cạnh $Q_c$, duyệt đồ thị tri thức 6 tầng, chấm $p_{rel}\times s_{appl}$, tính $u_{score}$ và gắn trạng thái mệnh đề, cho khớp với Chương 3.
- [ ] **B4.** Sửa các ký hiệu đang bị dùng trùng nghĩa:
  - $u$: bối cảnh bệnh nhân (Ch1) ≠ "câu hỏi lâm sàng $u$" (`2.6`). Đề xuất dùng $q$ cho câu hỏi.
  - $\alpha$: hệ số truy xuất lai ≠ hệ số trong $u_{score}$. Đề xuất đổi một trong hai thành $\beta$.
  - $d$: tài liệu $d_j$ ≠ quyết định $d$. Đề xuất ký hiệu quyết định là $a\in\Delta$.
- [ ] **B5.** Viết lại `1.5-Dong-gop.tex` để có các đóng góp thật của khóa luận: đồ thị tri thức 6 tầng (có tầng chống chỉ định và cờ đỏ u xương), thẩm định bằng chứng hai chiều $p_{rel}\times s_{appl}$, $u_{score}$ cùng cổng quyết định, trích dẫn cấp câu với 6 trạng thái mệnh đề, chạy tại chỗ bằng 8B + QLoRA, và đánh giá ba tầng.
- [ ] **B6.** Kiểm tra lại các trích dẫn có vẻ không đỡ được luận điểm:
  - `who2022musculoskeletal` cho câu "biên độ sai sót tiệm cận 0" (`1.3`).
  - `xiong2024mirage` cho câu "mâu thuẫn giữa phác đồ quốc tế và quy trình bệnh viện Việt Nam" (`1.3`).
  - `medrag2024` cho câu "bất đồng tên thuốc" và "chênh lệch Việt–Anh" (`1.3`).
- [ ] **B7.** Bỏ "Từ chối quá mức" khỏi danh sách "4 dạng ảo giác" (`1.3`), hoặc đổi tên nhóm thành "4 dạng lỗi".
- [ ] **B8.** Nếu chốt A2 là chỉ bác sĩ: bỏ các câu về người bệnh tự tra cứu, cùng ý "đồng cảm, dễ đọc với người bệnh".

---

## C. Chương 2

### C1. Lỗi cần sửa ngay (ít tốn công)
- [ ] `2.4`: thay toàn bộ `Hit\@10` → `Hit@10`, vì `\@` không in ra ký tự "@" nên PDF đang hiện "Hit10".
- [ ] `2.2`: sửa "thêm **10.7** điểm" → **10.47** (59.2 − 48.73).
- [ ] `2.2`: câu "DeepSeek-R1 … không cần dữ liệu SFT ban đầu" đang mô tả **R1-Zero**. Bản R1 có dùng SFT khởi động (cold-start), cần sửa lại.
- [ ] `2.2`: kiểm tra thông số "Qwen3 ngữ cảnh 128K–1M" (bản gốc là 32K, mở rộng lên 128K).
- [ ] `2.4`: đổi "+14.0%" → "+14.0 điểm phần trăm", "+3.8%" → "+3.8 điểm phần trăm".
- [ ] Bảng `tab:llm_master_survey`: ô "AUROC .790 (14B)" ở dòng Qwen3-32B đang mượn số của mô hình khác; ô "Qua logit" ở dòng LLaMA không phải kết quả đo. Thay bằng "--" hoặc ghi chú rõ.
- [ ] `2.4`: `fig:rag_metrics` thực chất là bảng, cần chuyển sang môi trường `table` và đổi nhãn thành `tab:`.

### C2. Tài liệu tham khảo
- [ ] Gộp các mục bị trùng trong `ref/ref.tex`:
  - `xiong2024mirage` ≡ `xiong2024medrag` (cùng bài, nhưng số trang khác nhau: 6233–6251 và 6271–6290). Giữ một mục và tra lại số trang đúng.
  - `microsoft2024` ≡ `edge2024graphrag`.
- [ ] Phân biệt rõ hai bài cùng tên "MedRAG": `medrag2024` (MedRAG dùng đồ thị tri thức, arXiv 2025) và bài của Xiong (ACL Findings 2024, benchmark MIRAGE). Trong `2.4`, đổi tên gọi thành "Xiong et al. (MIRAGE/MedRAG toolkit)".
- [ ] Bổ sung trích dẫn còn thiếu: Qwen3, LLaMA-4, Baichuan-M3, EHR-R1, HealthBench, EHR-Bench/EHRSHOT, Self-RAG, CRAG, Adaptive-RAG, ColBERT, UMLS, SNOMED-CT, RadLex, BGE (bài gốc, thay cho việc trích qua Myers), MYCIN, Conformal Prediction (dòng trong `tab:uq_detailed_comparison`).
- [ ] Thêm nguồn cho câu "độ tự tin 0.91–0.99 vs độ chính xác 0.61–0.76" (`2.2`).
- [ ] (Không bắt buộc) Đổi các key bib bị sai năm cho dễ quản lý: `knowguard2024`, `medprm2024`, `das2025clinicalkg`, `clirag2024`.

### C3. Cấu trúc và nội dung
- [ ] Chuyển phần thiết kế thực nghiệm trong `2.4` (bảng baseline $B_0$–$B_5$, baseline phụ, "điều kiện kiểm soát bắt buộc") sang chương thực nghiệm. Chương 2 chỉ giữ phần khảo sát.
- [ ] Viết lại văn phong `2.4` cho giống `2.2`:
  - Bỏ các cụm cường điệu như "toàn diện, có hệ thống", "bước ngoặt", "hàng đầu", "cầu nối tri thức động".
  - Đổi tiêu đề viết hoa kiểu tiếng Anh thành viết hoa chữ đầu câu.
  - Giảm từ tiếng Anh, chỉ giữ thuật ngữ trong ngoặc ở lần xuất hiện đầu tiên.
- [ ] Bổ sung `2.3` (ontology và đồ thị tri thức):
  - Thêm số liệu cho KnowGen, Das et al.
  - Thêm 1–2 công trình đồ thị tri thức y sinh có số liệu cụ thể (ví dụ PrimeKG, KG-RAG y khoa).
  - Thêm đoạn "Nhận xét chung" như ở `2.2` và `2.4`.
- [ ] Bổ sung `2.5`: thêm số liệu cho KnowGuard, Trust-Align, Knowing When to Abstain và Med-PRM, cùng một đoạn "Nhận xét chung".
- [ ] Bỏ câu "13–38%" bị lặp, chỉ giữ ở một nơi (`2.2` hoặc `2.5`).
- [ ] Sửa câu "RAG cơ bản chỉ dựa vào độ tương đồng cosine" (`2.1`), vì BM25 cũng là một dạng RAG cơ bản.
- [ ] Nếu chốt A6 là giữ: thêm một tiểu mục khảo sát truy xuất song ngữ/đa ngôn ngữ và RAG hội thoại (viết lại truy vấn, cô đọng lịch sử).
- [ ] Kiểm tra các dòng "Đề xuất" trong các bảng so sánh: chỉ ghi ✓ cho những gì Chương 3–4 thực sự làm và đo được, phần còn lại ghi "Mục tiêu".

---

## D. Dọn dẹp và kiểm tra cuối

- [ ] Chuyển các file không được `\input` vào thư mục `content/_archive/`:
  - Chương 1: `1.3-Khoang-trong-nghien-cuu`, `1.3-Phat-bieu-bai-toan`, `1.4-Dong-gop`.
  - Chương 2: `2.1-overview`, `2.2-sota`, `2.3-summary`, `2.4-gap`, `chapter2.tex`, `chapter2_proposed.tex`.
- [ ] Đổi nhãn `chap:chapter2_v2` thành `chap:chapter2`, và sửa các `\ref` liên quan.
- [ ] Biên dịch lại `main.tex`, rồi kiểm tra `main.log`:
  - Không còn `undefined reference` hay `Citation ... undefined`.
  - Không còn cảnh báo bảng tràn lề.
- [ ] Đọc lại PDF ở các bảng của `2.2`, `2.4` và `2.6` (font 7–7.5pt, có thể khó đọc khi in).
- [ ] Rà chéo lần cuối: ký hiệu, tập hành động và danh sách đóng góp phải khớp giữa Ch1 ↔ Ch2 (`2.6`) ↔ Ch3.

---

## Chốt tiếp theo (mốc đề xuất)

| Mốc | Nội dung | Điều kiện hoàn thành |
|---|---|---|
| **Chốt 1** | Trả lời A1–A7 | Có một đoạn "phạm vi bài toán" và một bảng ký hiệu được thống nhất, nên hỏi ý kiến GVHD |
| **Chốt 2** | Sửa xong mục C1 và C2 (lỗi nhỏ, tài liệu tham khảo) | Biên dịch không lỗi trích dẫn, PDF không còn "Hit10" |
| **Chốt 3** | Viết lại Chương 1 (B1–B8) | Đóng góp ở `1.5` khớp 1–1 với các khối giải pháp ở `2.6` và các mô-đun ở Chương 3 |
| **Chốt 4** | Tái cấu trúc Chương 2 (C3) | Bốn công đoạn có cùng bố cục: khảo sát → bảng so sánh → nhận xét → khoảng trống |
| **Chốt 5** | Dọn dẹp và rà chéo (D) | Gửi bản PDF cho GVHD duyệt |
