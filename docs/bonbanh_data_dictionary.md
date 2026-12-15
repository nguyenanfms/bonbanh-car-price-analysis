# Từ điển dữ liệu Bốn Bánh

Mỗi dòng là một tin rao. [Notebook EDA của repo gốc](https://github.com/nguyenanfms/bonbanh-car-price-analysis/blob/578f466f0c703cdaa4eedff09b875e646d94b2b3/notebooks/eda.ipynb) đọc `bonbanh_eda.csv` ở cell 2 và xuất `bonbanh_eda_clean.csv` ở cell chuẩn hóa ngay sau đó. Bản raw cục bộ bonbanh_raw.csv của đợt 07/12/2026 có 27.899 dòng và 27 cột. Preprocess tái tạo cấu trúc sạch 26 cột trong bộ nhớ.

[Notebook crawl](../notebooks/crawl.ipynb) xuất `bonbanh_eda_<RUN_ID>.csv` theo cấu trúc raw 27 cột. Bản raw dùng `mo_ta` cho mô tả, có cột trạng thái `trang_thai_trich_xuat` và dùng cùng năm tên cột tiếng Anh với bản sạch. Crawl dùng lại nhãn khi mã tin và mô tả chuẩn hóa khớp. Với tin cần gán nhãn, trạng thái là `Chưa đọc` nếu có mô tả hoặc `Thiếu mô tả` nếu mô tả trống.

## Các cột trong CSV sạch

| Cột | Kiểu | Ý nghĩa |
| --- | --- | --- |
| `listing_id` | Số nguyên | Mã tin rao trên Bốn Bánh. |
| `price_vnd` | Số nguyên | Giá rao bằng VND. |
| `brand` | Văn bản | Hãng xe. |
| `model` | Văn bản | Dòng xe trong hãng. |
| `trim` | Văn bản | Phiên bản hoặc cấu hình tách từ tên tin, đã chuẩn hóa cách viết. |
| `province` | Văn bản | Tỉnh hoặc thành phố ghi trên tin. |
| `year` | Số nguyên | Năm sản xuất. |
| `mileage_km` | Số | Số km đã đi. |
| `origin` | Nhãn | `Nhập khẩu` hoặc `Lắp ráp trong nước`. |
| `body_type` | Nhãn | Kiểu thân xe, ví dụ `SUV`, `Sedan` hoặc `Hatchback`. |
| `transmission` | Nhãn | `Số tự động` hoặc `Số tay`. |
| `fuel` | Nhãn | Loại nhiên liệu, ví dụ `xăng`, `điện`, `hybrid`, `diesel` hoặc `dầu`. |
| `engine_l` | Số | Dung tích động cơ tính bằng lít. |
| `drivetrain` | Nhãn | Kiểu dẫn động, gồm FWD (cầu trước), RFD (cầu sau, theo nhãn nguồn), AWD và 4WD. |
| `seats` | Số nguyên, có thể trống | Số chỗ ngồi. |
| `doors` | Số nguyên, có thể trống | Số cửa. |
| `exterior_color` | Văn bản | Màu ngoại thất. |
| `interior_color` | Văn bản | Màu nội thất. |
| `condition` | Nhãn | `Xe mới` hoặc `Xe đã dùng`. |
| `listing_status` | Nhãn | `listed` (đang rao), `sold` (đã bán), `unverified` (chưa xác minh). |
| `description_group_id` | Số nguyên, có thể trống | Mã nội bộ cho các mô tả trùng nhau sau khi chuẩn hóa khoảng trắng và chữ hoa/thường. Dùng để nhóm tin khi chia tập; ô trống biểu thị tin thiếu mô tả. |
| `powertrain_claim` | Nhãn | Khai báo về động cơ và hộp số. |
| `accident_claim` | Nhãn | Khai báo về va chạm và tai nạn. |
| `paint_claim` | Nhãn | Khai báo về sơn. |
| `flood_claim` | Nhãn | Khai báo về ngập nước hoặc thủy kích. |
| `service_claim` | Nhãn | Khai báo về bảo dưỡng. |

### Cách đọc nhãn khai báo

Gemini vẫn trả “Không đề cập” theo schema. Khi lưu raw, quy nhãn này và nhãn cũ `not_mention` về ô trống trong năm thuộc tính khai báo. EDA giữ giá trị thiếu, còn Preprocess điền nhãn `missing`. Theo dõi tiến độ bằng trạng thái trích xuất, kể cả khi cả năm ô đều trống. Nhãn `other` dùng cho nội dung ngoài danh mục chuẩn hóa và được loại khỏi tử số khi tính tỷ lệ khai báo cụ thể.

| Cột | Ý nghĩa của các nhãn |
| --- | --- |
| `powertrain_claim` | `original` (máy và hộp số nguyên bản), `engine_original`, `gearbox_original` (chỉ khai một bộ phận nguyên bản), `engine_not_overhauled` (máy chưa đại tu), `not_overhauled` (cả hai chưa đại tu), `engine_unrepaired` (máy chưa sửa), `engine_repaired`, `engine_overhauled`, `both_repaired` (máy đã sửa, máy đã đại tu hoặc cả hai bộ phận đã sửa), `gearbox_repaired_engine_original`, `engine_repaired_gearbox_original` (một bộ phận đã sửa, bộ phận kia nguyên bản). |
| `accident_claim` | `no_accident` (khai không tai nạn), `no_frame_damage` (không tai nạn ảnh hưởng khung gầm), `no_driving_impact` (không tai nạn ảnh hưởng vận hành), `no_major_accident` (không tai nạn nặng), `minor_contact` (có va quệt nhẹ), `accident_reported` (có khai va chạm). |
| `paint_claim` | `original` (zin toàn bộ), `partly_original` (zin một phần), `original_scope_unknown` (zin, chưa rõ phạm vi), `repainted` (đã sơn lại hoặc khai sơn không nguyên bản). |
| `flood_claim` | `no_flood` (khai không ngập hoặc thủy kích), `flood_reported` (khai từng bị ngập hoặc nước vào sàn), `no_floor_intrusion` (nước không vào sàn), `no_overhaul_from_flood` (không ngập đến mức phải bổ máy), `no_flood_damage` (không ngập gây hư máy hoặc kết cấu). |
| `service_claim` | `dealer_service` (bảo dưỡng tại hãng), `garage_service` (bảo dưỡng tại gara), `mixed_service` (có lịch sử ở cả hai), `service_shop_unknown` (có bảo dưỡng, chưa rõ nơi). |

## Trường hợp đặc biệt của `trim`

Notebook chuẩn hóa chữ hoa, dấu gạch trong `F-SPORT` và khoảng trắng, ví dụ `1.2MT` thành `1.2 MT`. Phiên bản viết khác thứ tự từ được gộp theo **hãng và dòng xe** trong bảng sau. Cột số tin đếm các dòng đã đổi tên ở đợt dữ liệu này.

| Hãng và dòng | Tên trước khi gộp | Tên chuẩn | Số tin đổi | Căn cứ |
| --- | --- | --- | ---: | --- |
| Mazda CX-5 | `PREMIUM 2.0 AT` | `2.0 PREMIUM` | 89 | Hai nhóm cùng máy 2.0L, số tự động, cầu trước. Một tin đời 2020 dùng cả hai cách gọi. [Tin Bonbanh](https://bonbanh.com/xe-mazda-cx5-2.0-premium-2020-7110929) |
| Mazda CX-5 | `DELUXE 2.0 AT` | `2.0 DELUXE` | 49 | Cấu hình khớp trong CSV. [Tên phiên bản THACO](https://www.thacoauto.vn/thaco-auto-ra-mat-new-mazda-cx-5-nang-tam-dang-cap) |
| Mazda CX-5 | `LUXURY 2.0 AT` | `2.0 LUXURY` | 46 | Cấu hình khớp trong CSV. [Tên phiên bản THACO](https://www.thacoauto.vn/thaco-auto-ra-mat-new-mazda-cx-5-nang-tam-dang-cap) |
| MINI Cooper | `3 DOOR JCW` | `JCW 3 DOOR` | 1 | Cùng xuất hiện ở đời 2026 với máy 2.0L, số tự động, 3 cửa. [Tên mẫu BMW Group](https://www.press.bmwgroup.com/canada/article/attachment/T0455410EN/643487#page=2) |
| Toyota Innova | `VENTURER 2.0 AT` | `2.0 VENTURER` | 5 | Hai cách ghi cùng xuất hiện ở đời 2020. Catalogue xác nhận số tự động 6 cấp. [Catalogue Toyota](https://www.toyota.com.vn/PDFs/E4615C895ABE4B688CC73CDEDB58D7A4.pdf#page=1) |
| Mitsubishi Outlander | `PREMIUM 2.0 CVT` | `2.0 CVT PREMIUM` | 14 | Cùng cụm tên và cấu hình đã ghi, với hai nhóm đời 2017–2020 và 2021–2023. [Thông tin Mitsubishi](https://www.mitsubishi-motors.com.vn/en/news/mitsubishi-outlander-20-moi-ra-mat-khach-hang-gia-chi-tu-825-trieu-vnd-n51308.html) |
| Mercedes-Benz GLC | `300 COUPE 4MATIC` | `300 4MATIC COUPE` | 4 | Cùng cụm tên, kiểu Coupé và cấu hình 2.0L, số tự động, AWD trong CSV. Các tin thuộc đời 2018–2019 và 2021. |

- **Nissan X-Trail.** Giữ riêng `2.5 SV 4WD PREMIUM` và `2.5 SV PREMIUM 4WD`. Danh mục đời 2018 phân biệt bản Premium thường và bản Premium Facelift. Tin 7102840 thuộc nhóm thứ hai ghi V-Series trong mô tả. [Danh mục Bốn Bánh](https://bonbanh.com/thong-so-ky-thuat-xe-nissan-x_trail-nam-2018)
- **Ký hiệu và gói trang bị.** Giữ dấu `+` trong `PREMIUM+` hoặc `250+`, và giữ các gói như `SPORT`, `EXCLUSIVE`. Với CX-5 Signature Premium, tiếp tục phân biệt `2WD` với `AWD`. [Gói trang bị CX-5 của THACO](https://www.thacoauto.vn/thaco-auto-ra-mat-new-mazda-cx-5-nang-tam-dang-cap)
- **Thiếu phiên bản.** Giữ ô trống nếu dữ liệu nguồn chưa có nhãn. Đợt này có 55 tin trống `trim`.

Phần giá tham chiếu ghép theo `brand`, `model`, `trim`, `year` và khoảng 20.000 km, với ít nhất 10 tin mỗi nhóm. Sau khi cập nhật bảy cặp tên, 3.052 tin xe đã dùng có nhãn mô tả vẫn ghép được giá tham chiếu, và trung vị của từng nhóm giữ nguyên.
