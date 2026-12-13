# EHR-KnowGen: bản tái tạo và Kaggle GPU pilot

Bản full-admission mới: xem `FULL_RUN.md` và
https://www.kaggle.com/code/trnnguynthinnh/ehr-knowgen-full-admission-training.
Diagnostic version 2 đã qua; cohort thực tế 21,836 admission / 17,016 bệnh nhân.
Chi tiết pilot dưới đây được giữ để đối chiếu, không phải cấu hình full mới.

Nguồn: Niu et al., *EHR-KnowGen: Knowledge-enhanced multimodal learning for
disease diagnosis generation*, Information Fusion 102 (2024) 102069,
https://doi.org/10.1016/j.inffus.2023.102069.

Mã tác giả: https://github.com/Healthcare-Data-Mining-Laboratory/EHR-KnowGen
đã tải vào `upstream/`, commit `003a96b52a2bb8880d7296be12e52ba18d050ad5`.
Giữ nguyên để đối chiếu; mã chạy mới nằm ngoài thư mục này.

## Trạng thái

- Có shared T5 encoder, 5 soft prompts (3 modality + 2 mức knowledge), fine
  knowledge attention, coarse classifier, weighted coarse embeddings, T5 decoder.
- Loss = generation CE + lambda * coarse BCE. Padding target dùng -100.
- Có train/validation, chọn checkpoint bằng validation micro F1, đánh giá test riêng.
- Có kiểm tra trùng bệnh nhân/admission giữa splits; không loại batch cuối.
- Đã kiểm tra bằng tiny T5 khởi tạo ngẫu nhiên, không tải pretrained, không dùng EHR thật.
- Có adapter raw MIMIC cho lượt pilot. Baseline và ablation chưa triển khai;
  không coi cohort pilot là cohort của paper.

## Dataset

Link người dùng: https://www.kaggle.com/datasets/shortyrex/mimic-iii.
Đã kiểm tra cả hai trang API `/api/v1/datasets/list/shortyrex/mimic-iii`
ngày 2026-10-30: tổng cộng 25 file, **không có NOTEEVENTS.csv**.
ADMISSIONS chỉ 26,823 bytes; không coi đây là full MIMIC-III.
Dataset cũ không đủ tái tạo tác vụ ba modality.

Đã chuyển sang https://www.kaggle.com/datasets/chanhainguyen/mimic-iii theo yêu
cầu người dùng. Đã kiểm tra đủ danh sách file: có NOTEEVENTS (~4GB), LABEVENTS,
INPUTEVENTS_CV/MV, DIAGNOSES_ICD, PROCEDURES_ICD và dictionaries. Đường dẫn
thực tế lồng dạng `NOTEEVENTS.csv/NOTEEVENTS.csv`; adapter tìm đệ quy, không
hardcode một cấp thư mục. Không dùng text nhãn ICD làm giả clinical notes.

Cần MIMIC-III v1.4 (https://physionet.org/content/mimiciii/1.4/), hoặc bản prepared
của tác giả có cohort/splits. Dữ liệu raw cần đối chiếu:

- NOTEEVENTS, ADMISSIONS, PATIENTS, ICUSTAYS.
- DIAGNOSES_ICD, PROCEDURES_ICD và dictionary tương ứng.
- INPUTEVENTS_CV/MV và D_ITEMS cho discrete clinical events (cần xác nhận mapping).
- LABEVENTS/D_LABITEMS; CHARTEVENTS/D_ITEMS cho các sinh hiệu trong ví dụ paper.

Paper báo 22,220 EHR / 19,017 bệnh nhân nhưng không cung cấp đầy đủ tiêu chí
chọn cohort, cửa sổ thời gian, item IDs, cách gộp notes hoặc split IDs. Không
thể cam kết tái tạo đúng các con số chỉ từ CSV raw. Nếu dùng IQR để textualize
labs, chỉ fit ngưỡng trên train, cố định đơn vị đo rồi áp dụng validation/test.

## Các lựa chọn triển khai được công khai

1. PDF Eq.5/Fig.4: Conv-ReLU-MaxPool. Mã tác giả lại avg-pool disease similarity.
   Bản này chọn Conv1d kernel 3, padding 1, 32 channels theo trục token, rồi
   max-pool channels. Các kích thước này là lựa chọn tái tạo, không được paper
   xác nhận. Có thể thay sau khi đối chiếu tác giả.
2. Eq.2/11 không nêu cách rút tên nhiều token thành vector. Bản này prompt từng
   tên, shared encoder, masked mean các token tên. Mã công khai dùng hai lượt
   encode và có chỉ số prompt hardcode 8. Không tuyên bố tương đương số học.
3. Query/key có chiều d_model, scale sqrt(d_model), đúng ký hiệu paper;
   mã tác giả dùng d_kv và không scale tại đoạn attention công khai.
4. Concat memory theo trục sequence [H, Hf, Hc], LayerNorm. Mask truyền suốt
   encoder/decoder và masked mean; không lặp coarse embedding bệnh nhân đầu
   sang mọi bệnh nhân như đoạn mã công khai.
5. 48 fine labels/5 coarse groups lấy nguyên catalog công khai, gồm cả thủ thuật.
   Dùng `label_ccs_icd_d.json` + `label_ccs_icd_p.json` theo trainer tác giả,
   thay cho các tên bị rút ngắn trong `target_disease.json` của bản khởi đầu.
6. Sinh tên nhãn ngăn bằng `;`, exact matching, báo unknown fragments. Mã gốc
   dùng substring matching. Macro tính trên đủ 48 nhãn, zero_division=0;
   ACC là subset accuracy. Các lựa chọn này có thể làm score khác paper.
7. t5-small, prompt 8, lambda 1; default text limits 512/128/128 để thử pipeline.
   Đây không phải cấu hình tái lập kết quả paper. Paper và trainer công khai
   khác learning rate; CLI mặc định 1e-5, trainer công khai 5e-5. Dropout giữ
   config pretrained (t5-small thường 0.1), không tự áp 0.3 cho toàn bộ model.
8. Dùng patient-disjoint train/validation/test. Paper nêu train/test 4:1 nhưng
   thiếu danh sách split. Không dò siêu tham số bằng test.

## Chạy local

Từ thư mục này, cài requirements vào môi trường riêng. PyTorch GPU cần bản
phù hợp CUDA; kiểm thử local dùng torch 2.8.0+cu128, transformers 4.57.3.

```powershell
python run.py smoke
python -m pytest -q
python -m ruff check .
python -m mypy
python prepare_mimic.py --input PATH_TO_MIMIC --output data/pilot --max-admissions 600
python run.py validate --train data/train.jsonl --validation data/validation.jsonl --test data/test.jsonl
python run.py train --train data/train.jsonl --validation data/validation.jsonl --output runs/first
python run.py evaluate --checkpoint runs/first/best.pt --test data/test.jsonl
```

JSONL: một admission mỗi dòng; IDs bắt buộc, labels là **tên** trong catalog.
events/labs là text đã tiền xử lý, có thể rỗng. Notes bắt buộc có thật.
Ví dụ dưới đây chỉ minh họa schema, không phải dữ liệu train:

```json
{"subject_id":"synthetic-1","hadm_id":"synthetic-visit-1","notes":"Synthetic note for schema illustration only.","events":"","labs":"","labels":["anemia unspecified"]}
```

Train lưu settings, tokenizer, checkpoint và metrics; không overwrite run cũ.
Checkpoint chưa có optimizer state nên chưa hỗ trợ resume. Giữ model/tokenizer
cache hoặc mạng khi evaluate. Chưa có AMP/gradient accumulation; giảm text
length/batch size nếu thiếu VRAM và ghi lại cấu hình thực tế.

## Kaggle

`ehr_knowgen_kaggle.ipynb` tự chứa mã, catalog và preprocessing. Metadata gắn
dataset `chanhainguyen/mimic-iii`, bật GPU/Internet, notebook riêng tư tại:
https://www.kaggle.com/code/trnnguynthinnh/ehr-knowgen-mimic-iii-gpu-pilot

Lượt thử: tối đa 600 admission có ít nhất một nhãn đích, seed 2019, notes thực
trong 48h đầu; CHARTTIME và STORETIME hợp lệ, loại discharge/errors. Giữ notes
sớm nhất tối đa 12000 ký tự, không bỏ stopwords để giữ phủ định. Chia bệnh nhân
80/10/10 sau khi lọc notes. Clinical events là tên input items có AMOUNT > 0,
loại rewritten/cancelled MV, khử trùng lặp. Labs là giá trị cuối theo item/unit
trong cửa sổ; dùng hàng rào 1.5 IQR fit trên train với >=20 quan sát/item/unit.
Low/normal/high ở đây là dấu hiệu thống kê, không phải khoảng tham chiếu lâm sàng.
Không đọc CHARTEVENTS ở lượt đầu; khác paper ở modality lab/sinh hiệu.

Train 1 epoch, t5-small, batch 2, LR 5e-5, lengths 256/64/64, target 256.
Không dùng multi-GPU dù kernel T4 x2; model chạy GPU đầu. Giữ checkpoint tốt
nhất theo validation micro F1 rồi chạy test đúng một lượt. Không log text EHR.
Output giữ manifest, tokenizer, settings, validation/test metrics, checkpoint;
xóa JSONL bệnh nhân sau lượt thành công. Nếu lỗi, JSONL có thể còn trong output
riêng tư phục vụ debug; không publish kernel hoặc output dữ liệu bệnh nhân.

Đã kiểm thử adapter bằng fixture CSV nhiều bảng, gồm giữ leading-zero ICD,
cửa sổ notes, lọc input bị hủy, patient split và ngưỡng lab chỉ fit train.
Kết quả chạy Kaggle cần xem log/metrics; push thành công không đồng nghĩa train
thành công. Không tuyên bố đạt điểm paper từ lượt pilot này.

## Kiểm chứng fusion trước lần chạy dài

Đã hoàn tất paired trial trên Kaggle: 96 bệnh nhân train/32 holdout từ train gốc,
800 bước/nhánh, cùng initialization và hyperparameter. Fusion scale-preserving
đạt holdout micro F1 17.72% (legacy 0%), output rỗng 0/32 (legacy 6/32).
Đây là thử nghiệm nhỏ, không phải điểm paper; chưa chạy full tiếp.
Protocol, giới hạn và đường dẫn evidence ở [FUSION_VERIFICATION.md](FUSION_VERIFICATION.md).
