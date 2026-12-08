# Dữ liệu Bonbanh

Đặt hai tệp CSV của nhóm vào thư mục này sau khi clone.

| Tệp | Nội dung |
| --- | --- |
| `bonbanh_eda.csv` | Bộ chính, 27.899 tin từ đợt 07/12/2026. Gồm 20 cột gốc, mô tả, trạng thái trích xuất và 5 cột tình trạng do người bán khai báo. |
| `dataset.csv` | Bản đối chiếu ngày 11/11/2026 do thành viên nhóm gửi, gồm 1.000 tin xe cũ và 18 cột. |

Chia sẻ CSV trong kênh nội bộ của nhóm để giữ nguyên dữ liệu nguồn và tiến độ gán nhãn. Mô tả tin có thể chứa số điện thoại hoặc thông tin liên hệ.

`trang_thai_trich_xuat` có ba giá trị `Đã đọc`, `Chưa đọc` và `Thiếu mô tả`. Với tin đã đọc, `Không đề cập` nghĩa là mô tả không nêu thông tin cho trường đó. Dùng cột trạng thái để lọc phạm vi khi phân tích năm trường trích xuất.
