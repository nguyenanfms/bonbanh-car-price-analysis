# Dữ liệu Bonbanh

Bản sạch, đầu ra modeling, bảng tổng hợp EDA và bộ đối chiếu có sẵn sau khi clone.

| Tệp | Nội dung |
| --- | --- |
| `bonbanh_eda_clean.csv` | Bộ chính, 27.899 tin đợt 07/12/2026. Giữ 5 trường tình trạng đã trích xuất. |
| `bonbanh_modeling.csv` | 22.305 xe cũ đang rao có giá hợp lệ, kèm nhãn train, validation và test. Bộ biến dùng loại nhiên liệu để phân biệt xe điện và loại dung tích động cơ vì trường này không áp dụng cho xe điện. |
| `bonbanh_modeling_features.json` | Danh sách biến, kiểu biến, số liệu điền thiếu từ train và seed dùng trong Modeling. |
| `dataset.csv` | Bản đối chiếu ngày 11/11/2026 do thành viên nhóm gửi, gồm 1.000 tin xe cũ và 18 cột. |
| [`eda/`](eda/) | Các CSV tổng hợp về giá rao, kiểm định và khai báo tình trạng xe. |

`bonbanh_raw.csv`, `bonbanh_eda.csv` và `bonbanh_eda_<RUN_ID>.csv` là CSV raw 27 cột, lưu trong nhóm vì mô tả có thể chứa thông tin liên hệ. Preprocess đối chiếu qua `listing_id` khi cần nhóm mô tả. Khi chỉ có bản phát hành, Preprocess dùng cột chia tập và cờ thiếu mô tả đã lưu trong `bonbanh_modeling.csv` nếu mã tin khớp. [Từ điển dữ liệu](../../outputs/bonbanh_data_dictionary.md)

Khi đọc được trang chi tiết đúng mã tin và URL, CSV raw ưu tiên giá và thông số của trang chi tiết. Số km của xe đã dùng ngoài khoảng 1–1.000.000 km được để trống.

`trang_thai_trich_xuat` ghi `Đã đọc` cho nhãn đọc trực tiếp, `Đã trích xuất bằng API` cho nhãn Gemini, `Chưa đọc` cho tin chờ xử lý và `Thiếu mô tả` khi mô tả trống. Với tin đã xử lý, `Không đề cập` nghĩa là mô tả không nêu thông tin cho trường đó. EDA sử dụng các trường khai báo để xác định tin có nhãn.

Mọi bản xuất mới dùng năm tên cột `powertrain_claim`, `accident_claim`, `paint_claim`, `flood_claim` và `service_claim`. Notebook EDA cũng đọc được bản raw cũ có tên tiếng Việt.

Để xuất lại một đợt, đặt `RUN_ID` tương ứng và bật `EXPORT_RAW` trong [notebook crawl](../../notebooks/crawl.ipynb). Nếu có CSV raw đã gán nhãn, crawl dùng lại nhãn khi mã tin và mô tả chuẩn hóa cùng khớp. Bật `EXTRACT_CLAIMS` và đặt `GEMINI_API_KEY` trong `.env` để gán các nhãn còn thiếu. Bộ nhãn được định nghĩa trong code và cấu trúc CSV 27 cột giống nhau giữa các đợt. Đặt cùng `RUN_ID` trong EDA để đọc bản xuất theo đợt.
