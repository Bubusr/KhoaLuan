# Kiểm tra F1 bằng 0 — 2026-10-31

## Kết luận

Nguyên nhân trực tiếp của đầu ra rỗng là decoder chọn EOS ngay token đầu.
Có bằng chứng mạnh về conditioning/fusion thiếu ổn định, cùng sai lệch cấu hình
so với trainer tác giả. Chưa xác định một nguyên nhân duy nhất giải thích toàn bộ
F1 bằng 0; chưa có bản sửa EOS được xác nhận bằng kết quả held-out.

Audit đã hoàn tất tại:
https://www.kaggle.com/code/trnnguynthinnh/ehr-knowgen-eos-investigation

## Dữ liệu và giới hạn phép thử

- Khôi phục đúng cohort cũ: 21.836 admission / 17.016 bệnh nhân.
- Chọn 32 admission thuộc tập train gốc; không dùng validation/test để tune.
- Giữ nguyên mapping, split và ngưỡng IQR của lượt full. Có kiểm tra hash tài nguyên
  và số lượng từng split; không fit lại ngưỡng trên 32 ca.
- Kiểm tra checkpoint epoch 3, cùng token limits 1024/128/128.
- Đối chứng học ngắn: 8 ca train, 200 bước, batch 2, dropout .3,
  token limits 256/64/64. Đây là chẩn đoán tốc độ học, không phải baseline full-cohort.

## Bằng chứng từ checkpoint

- 31/32 dự đoán train rỗng; ca còn lại không khớp nhãn. F1 bằng 0.
- Tám ca được đo logits chi tiết đều có đúng một EOS trong target. Target không
  phải chuỗi rỗng hoặc chỉ có EOS.
- Cả 48 tên nhãn round-trip qua tokenizer đúng trên phép kiểm tra local.
- Cached/uncached greedy decoding khớp nhau trên ca được kiểm tra.
- Sai số prefix logits trên Kaggle: 4,58e-5; không thấy rò token tương lai.
- Gradient checkpointing bật/tắt: loss cùng 6,7270; sai số gradient tương đối
  3,05e-9; không có tham số mất gradient trong ca được kiểm tra.

Những kiểm tra này chưa phát hiện lỗi tokenizer, parser, cache hay gradient
checkpointing. Chúng không chứng minh mọi thành phần của mô hình đều đúng.

## Conditioning và normalization

Can thiệp trên cùng checkpoint, cùng tám input, cùng mask; chỉ so memory trước
và sau normalization, không retrain và không coi là mô hình đã sửa:

| Đại lượng | Trước normalization | Sau normalization đang dùng |
|---|---:|---:|
| RMS hidden state điển hình | khoảng 0,156 | khoảng 1,000 |
| Xác suất EOS đầu chuỗi, trung bình 8 ca | 2,15% | 17,90% |

Đây là dấu hiệu normalization/fusion đang làm decoder ưu tiên dừng sớm. Nó
không chứng minh bỏ normalization sẽ sinh đúng chẩn đoán. Phép thử local đổi
LayerNorm sang RMS normalization đơn thuần cũng không giải quyết đầu ra rỗng;
không áp dụng thay đổi đó vào mô hình chính.

Gradient norm trước clipping trong các checkpoint quan sát của EHR mới khởi tạo
ở LR 1e-5 nằm khoảng 1.899–7.434; T5 gốc khoảng 13,8–46,3 trong cùng đối chứng.
Điều này cho thấy quá trình tối ưu của bản EHR nhạy hơn nhiều; không được diễn
giải rằng clipping trực tiếp chia learning rate của Adam theo cùng tỷ lệ.

## Đối chứng học ngắn

| Nhánh | Loss sinh trước | Loss sinh sau 200 bước | Micro F1 sau |
|---|---:|---:|---:|
| Nối checkpoint EHR, LR 1e-5 | 5,4452 | 5,3734 | 0 |
| EHR mới từ pretrained, LR 1e-5 | 10,0248 | 9,6349 | 0 |
| T5 gốc mới từ pretrained, LR 1e-5 | 5,5556 | 4,4632 | 0 |
| EHR mới, LR 3e-4, chỉ để chẩn đoán | 10,0248 | 6,0302 | 0 |

T5 gốc có loss thấp hơn và không sinh rỗng ở tám ca sau phép thử, nhưng sinh
nội dung đầu vào thay vì các tên nhãn chuẩn. Không thể nói T5 baseline đã đạt
chẩn đoán tốt. Tăng LR giúp giảm loss của EHR, chưa đủ làm F1 khác 0 trong 200 bước.

## Sai lệch cấu hình đã xác nhận và sửa công thức local

Lượt full v2 dùng LR 1e-5, dropout .3. Đoạn paper dẫn các giá trị này nói về
comparative models. Trainer proposed-model công khai lại có:

- `upstream/engine/trainer_mimic_ehrknowgen.py:488`: Adam LR 5e-5.
- `upstream/models/model_mimic_ehrknowgen.py:24`: nạp T5-small không override dropout.
- Config T5-small gốc: dropout_rate .1; đã tải và đối chiếu trực tiếp.
  https://huggingface.co/google-t5/t5-small/raw/main/config.json

Việc dùng 1e-5/.3 cho proposed-model trong lượt full trước chưa bám sát trainer
tác giả. Đã sửa default `full_train.py` thành LR 5e-5, thêm `--dropout` mặc định .1,
và sửa builder full để truyền rõ hai giá trị đó. Chưa launch full với công thức
đã sửa. Kết quả v2 và checkpoint cũ được giữ nguyên, không đổi nhãn cấu hình.

Các đối chứng ở trên đều dùng dropout .3; chưa chạy riêng nhánh 5e-5/.1. Vì vậy
chưa có bằng chứng rằng chỉ sửa hai hyperparameter sẽ giải quyết EOS/F1.

## Bước sửa cần kiểm chứng tiếp

1. Đối chiếu khối fusion/normalization với mã tác giả, đặc biệt T5LayerNorm và
   pre-normalization của Q/K/V; giữ riêng checkpoint legacy của bản dựng cũ.
2. Kiểm tra học nhãn với cấu hình proposed-model 5e-5/.1 và initialization phù hợp
   với scale pretrained. Mọi biến thể ổn định hóa phải ghi rõ khác paper/source.
3. Chỉ dùng train/validation để chọn sửa đổi; giữ test cho đánh giá sau lựa chọn.
4. Sau khi hết hiện tượng rỗng và học được nhãn ở phép thử nhỏ, mới chạy dài.

Không tăng điểm bằng cách nới parser, ép tên nhãn hay chặn EOS rồi coi là đã sửa.

## Artifacts và kiểm tra

- `D:/CODE/KhoaLuan/tmp/ehr-eos-audit/audit-results/audit.json`: số liệu đầy đủ.
- `checkpoint-audit.json`, `checkpoint-predictions.jsonl`: kiểm tra checkpoint.
- `controls.json`: bốn nhánh đối chứng, loss và gradient norm từng mốc.
- `D:/CODE/KhoaLuan/tmp/ehr-full-v2-results/local-audit.json`: phép thử local.
- `local-conditioning-probe.json`, `local-rms-sensitivity.json`: kiểm tra độ nhạy
  trên input giả, không phải điểm EHR.

9 tests qua, gồm audit subset chỉ thuộc train, tái sử dụng ngưỡng gốc và gradient
parity có dropout; lint/typecheck qua. Notebook audit qua schema/compile và đã
chạy COMPLETE trên Kaggle. Các kiểm tra kỹ thuật không đồng nghĩa tái lập paper.

## Kiểm chứng sửa scale fusion — đã hoàn tất

Xem `FUSION_VERIFICATION.md` cho protocol cố định và evidence. Một job riêng tư,
hai nhánh fresh T5-small có cùng hash trọng số ban đầu, LR 5e-5/dropout .1,
800 bước/nhánh. Chọn 128 ca thuộc train cũ, chia theo bệnh nhân thành 96/32;
không dùng validation/test gốc để chọn biến thể.

Candidate giữ LayerNorm nhưng nhân output với RMS encoder H có mask, detach scale
tham chiếu. Đây là biến thể ổn định hóa, không tuyên bố giống mã tác giả.
Kết quả holdout: micro F1 0→17.72%, output rỗng 6/32→0/32, generation loss
6.0124→0.7760. Train F1 0→22.22%. Tất cả tiêu chí đăng ký trước đã qua.
Hash khởi tạo và metric từ raw predictions được đối chiếu lại cục bộ.

12 tests qua (73.37s), lint/typecheck và notebook schema/compile qua. Kaggle
version 1 COMPLETE. Chưa chạy dài; macro F1 holdout chỉ 2.77%, chưa phải kết quả
paper. Default `legacy` giữ để tương thích; lần chạy candidate cần chỉ rõ
`--fusion-mode scale_preserving`.
