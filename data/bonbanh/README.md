# Dữ liệu Bonbanh

CSV raw để tái lập đợt 07/12/2026 có sẵn cùng đầu ra Modeling và các bảng tổng hợp EDA.

| Tệp | Nội dung |
| --- | --- |
| `bonbanh_raw.csv` | Bản raw phát hành gồm 27.899 tin × 27 cột. Cột `mo_ta` chứa mã nhóm cho tin có mô tả. Crawl, EDA và Preprocess dùng tệp này. |
| `bonbanh_modeling.csv` | 22.434 xe cũ đang rao hoặc được đánh dấu đã bán, có giá rao hợp lệ, kèm nhãn train, validation và test. Bộ biến cơ bản loại dung tích. Ba cột `engine_l`, `engine_l_is_missing` và `engine_l_is_electric` dùng trong cấu hình XGBoost bổ sung dung tích được so trên cả validation và test. |
| `bonbanh_modeling_features.json` | Danh sách biến, kiểu biến, số liệu điền thiếu từ train và seed dùng trong Modeling. |
| [`eda/`](eda/) | Các bảng tổng hợp lưu từ đợt phân tích trước. Bảng đối chiếu theo khai báo dùng cột “Tin không đề cập” theo quy ước cũ. Xem EDA người bán để lấy tỷ lệ khai báo và tỷ lệ thiếu hiện tại. |

`bonbanh_raw.csv` giữ số dòng, mã tin, nhãn khai báo, trạng thái trích xuất và các cột khác của đợt 07/12. Giá trị giống nhau sau chuẩn hóa mô tả nhận cùng một mã, còn mô tả thiếu vẫn để trống. Cách này giữ nguyên `description_group_id` khi chạy notebook. Dùng bản nội bộ có mô tả gốc nếu cần đọc hoặc gán lại nhãn. [Từ điển dữ liệu](../../outputs/bonbanh_data_dictionary.md)

Khi đọc được trang chi tiết đúng mã tin và URL, CSV raw ưu tiên giá và thông số của trang chi tiết. Số km của xe đã dùng ngoài khoảng 1–1.000.000 km được để trống.

`trang_thai_trich_xuat` ghi `Đã đọc` cho nhãn đọc trực tiếp, `Đã trích xuất bằng API` cho nhãn Gemini, `Chưa đọc` cho tin chờ xử lý và `Thiếu mô tả` khi mô tả trống. Gemini vẫn trả “Không đề cập” theo schema. Khi lưu raw, quy nhãn này và nhãn cũ `not_mention` về ô trống trong năm thuộc tính khai báo. EDA giữ giá trị thiếu, còn Preprocess điền nhãn `missing`. Theo dõi tiến độ bằng trạng thái trích xuất, kể cả khi cả năm ô đều trống.

Mọi bản xuất mới dùng năm tên cột `powertrain_claim`, `accident_claim`, `paint_claim`, `flood_claim` và `service_claim`. [Notebook EDA của repo gốc](https://github.com/nguyenanfms/bonbanh-car-price-analysis/blob/578f466f0c703cdaa4eedff09b875e646d94b2b3/notebooks/eda.ipynb) cũng đọc được bản raw cũ có tên tiếng Việt.

Để xuất lại một đợt, đặt `RUN_ID` tương ứng và bật `EXPORT_RAW` trong [notebook crawl](../../notebooks/crawl.ipynb). Nếu có CSV raw đã gán nhãn, crawl dùng lại nhãn khi mã tin và mô tả chuẩn hóa cùng khớp. Bật `EXTRACT_CLAIMS` và đặt `GEMINI_API_KEY` trong `.env` để gán các nhãn còn thiếu. Bộ nhãn được định nghĩa trong code và cấu trúc CSV 27 cột giống nhau giữa các đợt. Notebook EDA đọc `bonbanh_raw.csv`. Preprocess dùng cùng đầu vào hoặc dùng bản sạch đã phát hành nếu thư mục dữ liệu chỉ có bản đó.
