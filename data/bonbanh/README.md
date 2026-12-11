# Dữ liệu Bonbanh

Bản sạch, đầu ra modeling, bảng tổng hợp EDA và bộ đối chiếu có sẵn sau khi clone.

| Tệp | Nội dung |
| --- | --- |
| `bonbanh_eda_clean.csv` | Bộ chính, 27.899 tin đợt 07/12/2026. Giữ 5 trường tình trạng đã trích xuất và mã nhóm mô tả dùng khi chia tập. |
| `bonbanh_modeling.csv` | 22.305 xe cũ đang rao có giá hợp lệ, kèm nhãn train, validation và test. |
| `bonbanh_modeling_features.json` | Danh sách biến, kiểu biến, số liệu điền thiếu từ train và seed dùng trong Modeling. |
| `dataset.csv` | Bản đối chiếu ngày 11/11/2026 do thành viên nhóm gửi, gồm 1.000 tin xe cũ và 18 cột. |
| [`eda/`](eda/) | Các CSV tổng hợp về giá rao, kiểm định và khai báo tình trạng xe. |

`bonbanh_eda.csv` và `bonbanh_eda_<RUN_ID>.csv` là CSV raw 27 cột, lưu trong nhóm vì mô tả có thể chứa thông tin liên hệ. Khi tạo bản sạch, notebook EDA thay nội dung mô tả bằng `description_group_id`. Mã này chỉ ghi nhận các mô tả giống nhau trong cùng bộ dữ liệu để giữ cách chia nhóm của Preprocess. [Từ điển dữ liệu](../../outputs/bonbanh_data_dictionary.md)

Khi đọc được trang chi tiết đúng mã tin và URL, CSV raw ưu tiên giá và thông số của trang chi tiết. Số km của xe đã dùng ngoài khoảng 1–1.000.000 km được để trống.

`trang_thai_trich_xuat` ghi `Đã đọc` cho nhãn đọc trực tiếp, `Đã trích xuất bằng API` cho nhãn Gemini, `Chưa đọc` cho tin chờ xử lý và `Thiếu mô tả` khi mô tả trống. Với tin đã xử lý, `Không đề cập` nghĩa là mô tả không nêu thông tin cho trường đó. EDA sử dụng các trường khai báo để xác định tin có nhãn.
