# DS111.R11 · Nhật ký xử lý và hướng dẫn viết lại

Kịch bản thuyết trình nằm trong [bản Word người bán](Kich_ban_thuc_nghiem_nguoi_ban.docx). [Notebook người bán](../notebooks/eda_nguoi_ban.ipynb) có số liệu và code chạy được. [Power BI](../powerbi/GiaRao.pbip) đọc bảng đã chuẩn bị sẵn ở [tin_rao.csv](../powerbi/tin_rao.csv).

## Nguồn và phạm vi

- Đợt Bonbanh ngày 07/12/2026. [Repo ở commit 578f466](https://github.com/nguyenanfms/bonbanh-car-price-analysis/tree/578f466f0c703cdaa4eedff09b875e646d94b2b3) có bản sạch và quy trình thu thập. Trình tự là danh sách → xác minh mã và đọc chi tiết → ghép index với checkpoint → xuất CSV. [Notebook thu thập](../notebooks/crawl.ipynb) · [Từ điển 26 cột](bonbanh_data_dictionary.md)
- Bài Chợ Tốt của Bùi Quang Phú, Phạm Hoàng Phúc và Phạm Thế Sơn khảo sát 2.688 tin thô × 21 trường, lấy tin nhãn Partner và có khoảng 9,7% xe mới. Nhóm dùng cách khảo sát giá và kiểm tra trước phân tích của bài. Phân tích chính của nhóm giới hạn ở xe đã dùng còn rao. Mục 4.3 của bài báo ghi trung bình 619 triệu, trung vị 476 triệu, skewness 7,39, kurtosis 89,78. Bonbanh ghi 988,6 triệu, 550 triệu, 8,69 và excess kurtosis 243,26. Các số mô tả hai mẫu ở hai nguồn và thời điểm khác nhau. [Bài báo, mục 3, 4.1, 4.3](https://doi.org/10.5815/ijitcs.2026.01.07)
- Ghi chú lớp về dữ liệu thiếu, biến đổi đặc trưng và EDA được thể hiện trong nhật ký bên dưới. Notebook đi từ kiểm tra tệp đầu vào đến xử lý dữ liệu, vẽ biểu đồ, tính tương quan Spearman và kiểm định Welch ANOVA. Khi viết báo cáo nộp chính thức, dùng mẫu Word của lớp, 5–10 trang nội dung, ghi nguồn dữ liệu và việc dùng AI, đưa code ra notebook hoặc phụ lục.

## Nhật ký xử lý

Gemini vẫn trả “Không đề cập” theo schema. Khi lưu raw, quy nhãn này và nhãn cũ `not_mention` về ô trống trong năm thuộc tính khai báo. EDA giữ giá trị thiếu, còn Preprocess điền nhãn `missing`. Theo dõi tiến độ bằng trạng thái trích xuất, kể cả khi cả năm ô đều trống.

| Đầu vào | Xử lý và lý do | Đối soát |
|---|---|---|
| `bonbanh_raw.csv` | Kiểm tra loại dữ liệu, số giá trị khác nhau, mã trống, mã lặp và bảng chéo tình trạng × trạng thái. | 27.899 tin × 27 cột. Đủ mã, không trùng mã. |
| `condition`, `listing_status`, `price_vnd` | Giữ xe đã dùng còn rao, giá dương hữu hạn. | 22.305 tin, là mẫu chính của EDA. |
| `price_vnd` → `gia` | Chia một triệu để đọc cùng đơn vị trên notebook và dashboard. | Trung vị 550 triệu. 2.671 tin ngoài ngưỡng 1,5 × IQR toàn mẫu được gắn cờ, vẫn tham gia thống kê. |
| `brand`, `model` → `dong_xe` | Ghép hãng và mẫu để tránh nhập nhóm các mẫu trùng tên. | Dùng cùng cặp hãng–mẫu ở notebook và Power BI. |
| `mileage_km` | Chỉ dùng giá trị quan sát từ 1 đến 1.000.000 km cho phân tích theo km. | 18.733 có km và 3.572 thiếu trên 22.305 tin. |
| `fuel`, `engine_l`, `seats` | Chuẩn hóa `dầu` thành `diesel`. Dung tích xe điện không áp dụng. Ghế bằng 0 chuyển thành thiếu. | Trong 22.305 tin, trước chuẩn hóa đã có 0 nhãn `dầu`. Có 857 xe điện và 83 xe xăng/diesel thiếu dung tích (15 xăng, 68 diesel). Có 3 tin ghi 0 ghế. |
| `trim`, `province`, `mileage_km` khi thiếu | Nếu tin mẫu khuyết một trong ba trường, bỏ tiêu chí tương ứng và báo trên Power BI. | 55 ô `trim` trống trên 27.899 tin, trong đó 52 thuộc mẫu 22.305 tin. |
| `description_group_id` | Đếm các mã nhóm mô tả có thông tin. Hiển thị mốc giá khi có ít nhất 10 nhóm. Quy tắc này giảm rủi ro nhiều tin có nội dung lặp. | 45 tin cùng bản, đời, tỉnh có 44 nhóm. 25 tin khi thêm ±15.000 km có 24 nhóm. Lấy một trung vị cho mỗi nhóm vẫn ra trung vị 1.080 triệu. |
| `powerbi/tin_rao.csv` | Bảng đã chuẩn bị sẵn cho Power BI. | 22.305 dòng × 11 cột. Mã tin là text. Giá là triệu đồng. Năm, km và mã nhóm mô tả nhập kiểu số. |

## Viết lại notebook bằng bốn bước

1. Đọc CSV bằng `read_csv`. Kiểm tra mã tin với `is_unique`. Lọc xe đã dùng, `listed`, giá dương.
2. Dùng `groupby` với hãng–mẫu để đếm và `quantile([.25, .5, .75])` để tính mặt bằng. Chạy boxplot cho sáu dòng nhiều tin nhất.
3. Bỏ mã 7060662 rồi dùng `eq` cho bản, đời, tỉnh và `abs().le(15_000)` cho khoảng km. Mỗi lần lọc, đọc số tin, số tin có km, số nhóm mô tả, trung vị, Q1–Q3. Thử thay cửa sổ hoặc bỏ tỉnh và đọc lại.
4. Đọc kết luận ngay sau bảng và biểu đồ. Notebook dùng bonbanh_raw.csv của đợt 07/12 trong data/bonbanh.

## Các số dành cho phần hỏi đáp

| Phạm vi km–giá | n | Pearson (p) | Spearman (p) | Kendall (p) |
|---|---:|---:|---:|---:|
| Toàn bộ xe cũ đủ km | 18.733 | −0,204 (< 0,001) | −0,379 (< 0,001) | −0,267 (< 0,001) |
| Toàn dòng Kia Carnival | 347 | −0,446 (< 0,001) | −0,763 (< 0,001) | −0,572 (< 0,001) |
| Signature 2.2D đời 2024 | 67 | −0,374 (0,0018) | −0,409 (< 0,001) | −0,284 (< 0,001) |

Pearson mô tả tuyến tính, Spearman dùng hạng và Kendall đo mức nhất quán giữa các cặp. Mối liên hệ âm trong toàn dòng yếu đi khi giữ cùng bản và đời. Bảng cho thấy mối liên hệ quan sát, và p-value đi kèm giả định độc lập gần đúng giữa các tin.

| Đối chiếu đời xe cùng bản Signature 2.2D | Kết quả |
|---|---|
| Trung bình theo đời 2021 → 2025 (triệu đồng) | 853,9 → 923,3 → 1.010,5 → 1.172,4 → 1.320,0 |
| Số tin theo đời | 15 / 90 / 30 / 75 / 32 |
| Welch ANOVA | F = 356,20, p = 5,56 × 10⁻⁴³. Có bằng chứng ít nhất một trung bình khác biệt. |
| Hậu kiểm Games–Howell | Cặp 2022–2024 có p hiệu chỉnh < 0,001. Chênh trung bình 249,1 triệu. Xem bảng theo đời trong notebook. |

| Phương án tham chiếu, đã loại 7060662 | Số tin / Có km / Nhóm mô tả | Q1 | Trung vị | Q3 | Giá 1.079 trừ trung vị |
|---|---:|---:|---:|---:|---:|
| Cùng dòng | 390 / 346 / 380 | 910 | 1.030 | 1.253,75 | +49 |
| Cùng bản, đời, tỉnh | 45 / 38 / 44 | 1.075 | 1.199 | 1.260 | −120 |
| ±15.000 km, cùng tỉnh | 25 / 25 / 24 | 1.075 | 1.080 | 1.212 | −1 |
| ±10.000 km, cùng tỉnh | 20 / 20 / 19 | 1.073,75 | 1.080 | 1.203 | −1 |
| ±20.000 km, cùng tỉnh | 33 / 33 / 32 | 1.070 | 1.080 | 1.229 | −1 |
| ±15.000 km, bỏ tỉnh | 39 / 39 / 38 | 1.077 | 1.138 | 1.199,50 | −59 |

Trong 45 tin, bỏ riêng 7 tin thiếu km đưa trung vị từ 1.199 xuống 1.184,5 triệu. Lọc tiếp 13 tin ngoài cửa sổ đưa trung vị xuống 1.080 triệu. Trung vị km trong 38 tin có km là 40.000, thấp hơn xe mẫu 10.000 km. Chênh lệch này đến từ cách chọn tập đối chiếu. Khoảng ±15.000 km là ngưỡng demo. Phép ghép theo khoảng 20.000 km trong từ điển phục vụ phân tích khai báo tình trạng.

### Dự đoán giá rao

Dùng split của dự án với seed 42. Nhóm khóa theo hãng, mẫu, bản, đời, tỉnh, mã nhóm mô tả. Với tin thiếu mã nhóm mô tả, dùng mã tin trong khóa. Việc chia thực hiện trên nhóm theo tỷ lệ 70/15/15. Các mô hình ở bảng dưới fit trên train cùng cách, đánh giá trên 3.345 tin test. Cột Carnival dùng 45 tin test của dòng này.

| Mô hình | MAE toàn test (triệu) | R² toàn test | MAE Carnival (triệu) |
|---|---:|---:|---:|
| Mốc trung bình train | 798,4 | ≈ 0 | 169,9 |
| Hồi quy tuyến tính, tuổi xe | 758,4 | 0,067 | 210,4 |
| Hồi quy tuyến tính, tuổi, km và dòng xe | 286,2 | 0,828 | 122,8 |

**286,2 triệu** là MAE của hồi quy tuyến tính đa biến. XGBoost của bài Chợ Tốt báo R² 0,779 trên thiết kế riêng. [Cách chia và điền thiếu](../notebooks/preprocess.ipynb) · [Thử nghiệm XGBoost của repo](../notebooks/modeling.ipynb)

## Power BI Desktop

1. Mở `powerbi/GiaRao.pbip` và chọn **Home → Refresh**. Tham số `CsvPath` trỏ đến `powerbi/tin_rao.csv`. Khi chuyển repo, chỉnh **Transform data → Edit parameters → CsvPath** rồi Refresh.
2. Trang **Mặt bằng giá rao** dùng slicer hãng, dòng, tỉnh, nhiên liệu. Ở trang **Đặt giá rao cho xe**, chọn mã tin làm mẫu và nhập giá dự định bằng cách tìm số tiền trong slicer. Demo mặc định là tin 7060662 và giá 1.079 triệu. Khi xóa lựa chọn giá, báo cáo dùng giá của tin mẫu. Bấm hàng của phương án để xem cỡ mẫu, phần chênh và tiêu chí đã bỏ.
3. Nếu dựng tay, lấy Text/CSV, đặt tên bảng `Xe`, chọn đúng kiểu dữ liệu. Viết các measure cơ bản rồi gắn vào Card, Table, Line chart. Dùng locale English (United States) cho cột thập phân của CSV.

```dax
Số tin = COUNTROWS(Xe)
Trung vị giá = MEDIAN(Xe[gia])
Q1 giá = PERCENTILE.INC(Xe[gia], 0.25)
Q3 giá = PERCENTILE.INC(Xe[gia], 0.75)
Tỷ lệ có số km = DIVIDE(COUNT(Xe[mileage_km]), [Số tin])
```

Bảng `TinXem` tra tin mẫu, `CachSo` chọn cửa sổ km và tỉnh, `GiaNhap` chọn giá dự định tính bằng triệu. Ba bảng rời `Xe` để slicer cung cấp tham số cho measure. Thử dựng nhóm cố định trước bằng một measure độc lập. Số phải khớp 1.080 triệu.

```dax
Trung vị demo =
VAR Nhom =
    FILTER (
        Xe,
        Xe[listing_id] <> "7060662"
            && Xe[dong_xe] = "Kia Carnival"
            && Xe[trim] = "SIGNATURE 2.2D"
            && Xe[year] = 2024
            && Xe[province] = "Hà Nội"
            && Xe[mileage_km] >= 35000
            && Xe[mileage_km] <= 65000
    )
VAR CoMaNhom = FILTER (Nhom, NOT ISBLANK (Xe[description_group_id]) )
VAR SoNhom = COUNTROWS (SUMMARIZE (CoMaNhom, Xe[description_group_id]) )
RETURN IF (SoNhom >= 10, MEDIANX (Nhom, Xe[gia]) )
```

Bản động dùng các biến tương tự nhưng đọc từ slicer. [Measure Trung vị nhóm trong semantic model](../powerbi/GiaRao.SemanticModel/model.bim)