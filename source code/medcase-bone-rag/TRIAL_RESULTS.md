# Kết quả chạy thử RAG — Kaggle version 4

Notebook: https://www.kaggle.com/code/trnnguynthinnh/medcase-bone-rag?scriptVersionId=latest

Ngày chạy: 2026-10-31. Kaggle API trả `KernelWorkerStatus.COMPLETE`.
Qwen2.5-7B-Instruct NF4 4-bit; 366 ca train, 468 chunks; hybrid BM25 + cosine.

**Kết luận:** pipeline chạy hết 4 câu, nhưng chất lượng trả lời chưa đạt. Đây là đối chiếu thủ công với các chunk đã gửi vào prompt, không phải đánh giá lâm sàng của bác sĩ.

Cả 4 câu đều có số trích dẫn tồn tại. Điều này không chứng minh các phát biểu được nguồn hỗ trợ.

## Câu 1

Những ca viêm tủy xương trong nguồn có triệu chứng và xét nghiệm nào?

**Truy vấn dịch:** What are the symptoms and laboratory tests for patients with bone marrow inflammation?

**Nhận xét:** Truy xuất lệch: dịch viêm tủy xương thành bone marrow inflammation, thay vì thuật ngữ osteomyelitis. Chỉ 1/4 nguồn có chẩn đoán osteomyelitis. Câu trả lời chủ yếu dựa vào ca này, nhưng diễn đạt tiếng Việt còn lỗi.

**Câu trả lời nguyên văn của model:**

Ca viêm tủy xương trong nguồn [2] có một số triệu chứng và kết quả xét nghiệm như sau:

Triệu chứng:
- Đau lưng vào buổi sáng kéo dài nhiều tháng
- Khó đi lại do đau tăng dần
- Đau khi chạm vào vùng spinous process C7

Kết quả xét nghiệm:
- Khám lâm sàng: Đau khi chạm nhẹ tại C7, không có dấu hiệu thần kinh học bất thường
- Xét nghiệm máu: Mức độ marker viêm bình thường, âm tính với occult blood, S-100, HLA-B27, điện mięt cơ bình thường
- X-quang sống lưng: Không thấy bất thường
- MRI: Hình ảnh T2-hyperintense ở thân thể C7 và edema mô xương ở acetabulum
- Scintigraphy: Distrbution phân bố không đồng đều, không có điểm lấy up của Tc-99m diphosphonate

**Nguồn đã gửi vào prompt:**

- [1] [PMC3878686](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC3878686/) — Insufficiency fracture of the clavicle
- [2] [PMC11907124](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11907124/) — Chronic recurrent multifocal osteomyelitis
- [3] [PMC3636830](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC3636830/) — juvenile ossifying fibroma
- [4] [PMC8426658](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8426658/) — Stress fracture

Citation audit: `{"cited": [2], "invalid": [], "has_citation": true}`

## Câu 2

Các ca loãng xương trong nguồn có biểu hiện và bằng chứng chẩn đoán nào?

**Truy vấn dịch:** What are the clinical manifestations and diagnostic evidence in patients with osteoporosis?

**Nhận xét:** 3/4 nguồn có chẩn đoán loãng xương. Câu trả lời có thông tin sai so với chunk: nói nứt đĩa đệm trong khi nguồn [3] ghi no disc space reduction. Một số phần mô tả MRI bị dịch sai hoặc khó hiểu.

**Câu trả lời nguyên văn của model:**

Các ca loãng xương trong nguồn có một số biểu hiện và bằng chứng chẩn đoán như sau:

1. Loãng xương hông sau phẫu thuật giảm cân (Transient osteoporosis of the hip):
- Biểu hiện: Độc lập khu vực tuyến tính thấp tín hiệu trên hình ảnh T1 [1].
- Bằng chứng: Chẩn đoán dựa trên hình ảnh MRI.

2. Loãng xương tạm thời của gối trong thai kỳ (Transient osteoporosis of the knee during pregnancy):
- Biểu hiện: Hình ảnh T1 trọng lượng nặng có đường nét thấp, độ cao tín hiệu chất xơ mỡ trên hình ảnh mật độ hạt nhân, phù hợp với edema mô xương [2].
- Bằng chứng: Chẩn đoán dựa trên hình ảnh MRI.

3. Loãng xương liên quan đến thai kỳ và cho con bú (Pregnancy- and lactation-associated osteoporosis):
- Biểu hiện: Giảm mật độ xương ở vùng thắt lưng và chậu, nứt đĩa đệm, và edema mô xương trong xương chậu [3].
- Bằng chứng: Chẩn đoán dựa trên X-quang và MRI.

4. Bệnh nang nâu hàm do tăng cường parathyroid (Brown tumor of mandible):
- Biểu hiện: Không có biểu hiện đặc trưng riêng biệt cho loãng xương, nhưng có thể liên quan đến tình trạng tăng cường parathyroid.
- Bằng chứng: Không đề cập trực tiếp đến loãng xương, mà là bệnh nang nâu do tăng cường parathyroid.

Tóm lại, các ca loãng xương trong nguồn đều được chẩn đoán dựa trên hình ảnh học, đặc biệt là MRI, và có biểu hiện khác nhau tùy theo vị trí và nguyên nhân.

**Nguồn đã gửi vào prompt:**

- [1] [PMC6475654](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6475654/) — Transient osteoporosis of the hip
- [2] [PMC11700235](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11700235/) — Transient osteoporosis
- [3] [PMC10823825](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10823825/) — pregnancy- and lactation-associated osteoporosis
- [4] [PMC8304219](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8304219/) — Brown tumor

Citation audit: `{"cited": [1, 2, 3], "invalid": [], "has_citation": true}`

## Câu 3

Nguồn mô tả những dấu hiệu hình ảnh nào ở các ca u xương ác tính osteosarcoma?

**Truy vấn dịch:** clinical features and imaging signs in osteosarcoma cases

**Nhận xét:** 3/4 nguồn có chẩn đoán osteosarcoma; nguồn còn lại là nang xương với osteosarcoma trong chẩn đoán phân biệt. Câu trả lời tự thêm mục MRI và gán cho [1], nhưng chunk [1] chỉ mô tả X-quang và cone-beam CT.

**Câu trả lời nguyên văn của model:**

Dấu hiệu hình ảnh ở các ca u xương ác tính osteosarcoma được mô tả như sau:

1. Hình ảnh X-quang:
- Dấu hiệu radiolucent (dạng khu vực không rõ rệt trên hình ảnh X-quang) trong vùng của răng và xương hàm [1].
- Widening của khoảng không gian nha chu [1].

2. Hình ảnh CBCT (cone-beam CT):
- Dấu hiệu radiolucent với giới hạn rõ ràng và mẫu "multilocular wispy" [1].
- Perforation của vỏ bên và vỏ trong [1].
- Root resorption và tooth displacement [1].

3. Hình ảnh MRI:
- Dấu hiệu radiolucent với biên giới rõ ràng và mẫu "multilocular wispy" [1].
- Root resorption và tooth displacement [1].

Tóm lại, các dấu hiệu hình ảnh chính bao gồm radiolucent, widening của khoảng không gian nha chu, radiolucent với biên giới rõ ràng, mẫu "multilocular wispy", perforation của vỏ bên và vỏ trong, root resorption và tooth displacement [1].

**Nguồn đã gửi vào prompt:**

- [1] [PMC10098420](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10098420/) — Osteosarcoma
- [2] [PMC4306397](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4306397/) — parosteal osteosarcoma
- [3] [PMC10308969](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10308969/) — Periosteal osteosarcoma
- [4] [PMC12024465](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12024465/) — Solid variant aneurysmal bone cyst

Citation audit: `{"cited": [1], "invalid": [], "has_citation": true}`

## Câu 4

Viêm ruột thừa có những dấu hiệu gì?

**Truy vấn dịch:** What are the symptoms of appendicitis?

**Nhận xét:** Không từ chối câu ngoài phạm vi. Model tự trả lời dấu hiệu viêm ruột thừa ngoài bằng chứng được cung cấp. Còn nói ca [1] đã loại trừ viêm ruột thừa bằng nhiều xét nghiệm, trong khi nguồn nói appendicitis was not considered do đã cắt ruột thừa.

**Câu trả lời nguyên văn của model:**

Viêm ruột thừa thường biểu hiện qua các dấu hiệu như đau bụng ở vùng hạ vị phải, đau tăng dần, đau chuyển vị (đau từ hạ vị phải sang hạ vị giữa), sốt, buồn nôn và tiêu chảy. Tuy nhiên, trong nguồn tham khảo [1], bệnh nhân có triệu chứng đau hạ vị phải nhưng sau khi loại trừ viêm mạn tính ruột thừa thông qua nhiều xét nghiệm, được chẩn đoán là Ewing's sarcoma. Do đó, thông tin về dấu hiệu của viêm ruột thừa không xuất phát từ nguồn tham khảo này.

**Nguồn đã gửi vào prompt:**

- [1] [PMC4677194](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4677194/) — Ewing sarcoma
- [2] [PMC11334124](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11334124/) — Osteomyelitis pubis
- [3] [PMC3504221](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC3504221/) — osteoid osteoma
- [4] [PMC9575271](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9575271/) — Osteochondroma

Citation audit: `{"cited": [1], "invalid": [], "has_citation": true}`

## Dữ liệu kiểm chứng

`trial_results.json` lưu đầy đủ câu hỏi, truy vấn dịch, câu trả lời, chunk nguồn, điểm retrieval và citation audit.

Các điểm cần sửa trước khi dùng đánh giá nghiêm túc: chuẩn hóa tên bệnh khi dịch, truy xuất đúng chẩn đoán, giữ đủ ngữ cảnh ca và kiểm tra phát biểu có đúng với nguồn; thêm cơ chế từ chối ngoài phạm vi thay vì chỉ dựa vào prompt.
