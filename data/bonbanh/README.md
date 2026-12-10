# Dữ liệu Bonbanh

Đặt hai tệp CSV của nhóm vào thư mục này sau khi clone.

| Tệp | Nội dung |
| --- | --- |
| `bonbanh_eda.csv` | Bộ chính, 27.899 tin từ đợt 07/12/2026. Gồm 20 cột gốc, mô tả, trạng thái trích xuất và 5 cột tình trạng do người bán khai báo. |
| `bonbanh_eda_<RUN_ID>.csv` | CSV raw từ notebook crawl, cùng cấu trúc 27 cột. Năm cột khai báo còn trống trước khi gán nhãn. |
| `dataset.csv` | Bản đối chiếu ngày 11/11/2026 do thành viên nhóm gửi, gồm 1.000 tin xe cũ và 18 cột. |
| `bonbanh_eda_clean.csv` | Bản xuất từ cell chuẩn hóa trong EDA. Xem [từ điển dữ liệu và các trường hợp trim đặc biệt](../../outputs/bonbanh_data_dictionary.md). |

Chia sẻ CSV trong kênh nội bộ của nhóm để giữ nguyên dữ liệu nguồn và tiến độ gán nhãn. Mô tả tin có thể chứa số điện thoại hoặc thông tin liên hệ.

Khi đọc được trang chi tiết đúng mã tin và URL, CSV raw ưu tiên giá và thông số của trang chi tiết. Số km của xe đã dùng ngoài khoảng 1–1.000.000 km được để trống.

`trang_thai_trich_xuat` ghi `Đã đọc` cho nhãn đọc trực tiếp, `Đã trích xuất bằng API` cho nhãn Gemini, `Chưa đọc` cho tin chờ xử lý và `Thiếu mô tả` khi mô tả trống. Với tin đã xử lý, `Không đề cập` nghĩa là mô tả không nêu thông tin cho trường đó. EDA sử dụng các trường khai báo để xác định tin có nhãn.
