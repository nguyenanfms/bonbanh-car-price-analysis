# Brief Power BI · Đối chiếu giá rao xe cũ Bonbanh

Dashboard phục vụ người chuẩn bị đăng xe. Họ cần biết giá dự định nằm ở đâu so với những tin gần giống chiếc xe của họ và còn bao nhiêu tin sau khi lọc.

## Nguồn và file bàn giao

- Dùng `powerbi/tin_rao.csv`. Bảng đã lọc **22.305 tin xe cũ đang rao có giá hợp lệ** ngày **07/12/2026**, một dòng mỗi mã. `gia` tính bằng **triệu đồng**. Các cột lọc gồm hãng, dòng, phiên bản, đời, tỉnh, số km và nhiên liệu. `description_group_id` dùng để đếm nhóm mô tả.
- Có thể mở [GiaRao.pbip](../powerbi/GiaRao.pbip) làm bản khởi đầu. Giữ nó cùng hai thư mục `GiaRao.Report` và `GiaRao.SemanticModel`. Chỉnh tham số `CsvPath` nếu đổi máy, rồi Refresh. Bản khởi đầu đã có hai trang và các measure chính. Cần bổ sung chế độ **cùng dòng**, quy tắc nới nhóm hoàn chỉnh và scatter của xe tương đồng.
- Bàn giao file Power BI mở và Refresh được trên máy khác, kèm `tin_rao.csv`. Một file `.pbix` hoặc trọn thư mục dự án `.pbip` đều được.

## Trang 1 · Mặt bằng giá rao

| Thành phần | Chi tiết |
|---|---|
| Bộ lọc | Tỉnh, hãng, dòng, đời và nhiên liệu. Chọn hãng thì danh sách dòng thu hẹp theo hãng. |
| KPI | Số tin, trung vị giá, Q1–Q3 và tỷ lệ tin có km. Các số cập nhật theo bộ lọc. |
| Biểu đồ | Trung vị theo đời sản xuất. Ghi rõ đây là các đời xe trong cùng đợt thu. Bảng theo dòng có số tin, Q1, trung vị, Q3. |
| Kiểm tra mặc định | **22.305 tin**, trung vị **550 triệu**, tỷ lệ có km **84,0%**. |

## Trang 2 · Đối chiếu giá dự định

Người dùng chọn **mã tin làm mẫu** và nhập **giá dự định** theo triệu đồng. Hiện hãng, dòng, bản, đời, tỉnh và km của tin mẫu. Nếu chưa chọn giá, dùng giá rao của tin mẫu.

1. Luôn loại chính mã tin mẫu khỏi tập đối chiếu. Tính **số tin**, **số nhóm mô tả có mã**, **Q1**, **trung vị**, **Q3** và **giá dự định trừ trung vị**.
2. Cho bấm ba mức để kể câu chuyện demo. **Cùng hãng và dòng** → **cùng bản, đời, tỉnh** → **thêm ±15.000 km**. Bộ lọc ở trang tổng quan không nên vô tình thu hẹp nhóm của trang này.
3. Tạo mức **đề xuất** theo thứ tự. Cùng hãng, dòng, bản, đời, tỉnh và ±15.000 km → cùng tỉnh và ±20.000 km → bỏ tỉnh và giữ ±20.000 km. Dừng ở mức đầu tiên có **ít nhất 10 nhóm mô tả có mã**. Hiện rõ phạm vi đang dùng, tiêu chí đã nới hoặc trường còn thiếu. Nếu thiếu bản, đời hoặc km, báo trường thiếu và để trống mốc đề xuất. Nếu chỉ thiếu tỉnh, báo thiếu tỉnh và thử mức bỏ tỉnh.
4. Nếu nhóm còn dưới ngưỡng, hiện số tin và nhóm mô tả, để trống các mốc giá và báo thiếu mẫu. Giá hợp lệ được gắn nhãn **dưới Q1**, **trong Q1–Q3** hoặc **trên Q3**.
5. Scatter đặt **km trên trục X** và **giá rao trên trục Y**. Hiện các tin dùng để so và đánh dấu xe mẫu hoặc giá dự định. Ghi số tin thiếu km ngoài hình để người xem hiểu vì sao số điểm ít hơn số tin.

## Số để đối chiếu khi bàn giao

Tin **7060662** là Kia Carnival Signature 2.2D đời 2024 ở Hà Nội, **50.000 km**. Nhập **1.079 triệu** và kiểm tra các hàng sau. Các số đã loại chính tin mẫu.

| Phương án | Số tin | Nhóm mô tả có mã | Q1 | Trung vị | Q3 | Chênh (triệu) |
|---|---:|---:|---:|---:|---:|---:|
| Cùng hãng và dòng | 390 | 380 | 910 | 1.030 | 1.253,75 | +49 |
| Cùng bản, đời và tỉnh | 45 | 44 | 1.075 | 1.199 | 1.260 | −120 |
| Thêm ±15.000 km | 25 | 24 | 1.075 | 1.080 | 1.212 | −1 |
| ±20.000 km, cùng tỉnh | 33 | 32 | 1.070 | 1.080 | 1.229 | −1 |
| ±20.000 km, bỏ tỉnh | 54 | 53 | 1.075 | 1.143 | 1.222,5 | −64 |

- Mức đề xuất phải dừng ở **±15.000 km, cùng tỉnh** cho Carnival. Đổi giá nhập lên **1.300 triệu** phải hiện **trên Q3, cao hơn trung vị 220 triệu** ở nhóm đó.
- Tin **7064805** (Land Cruiser) phải báo **0 tin** ở mức ghép sát và vẫn chưa đủ mẫu sau hai bước nới. Ba mốc giá của chế độ đề xuất để trống.
- Trên mỗi trang ghi nguồn Bonbanh, ngày thu và đơn vị **triệu đồng**. Phần nhận xét nói về vị trí trong dải **giá rao**. Dữ liệu giao dịch và thời gian bán nằm ngoài phạm vi dashboard.

Nếu đưa độ phủ lên dashboard, dùng số cố định từ 22.253 tin đủ thông tin trong EDA. Sau khi bỏ chính tin đang xét, tỷ lệ có ít nhất 10 mã mô tả là 96,3% khi cùng dòng, 47,9% khi thêm bản và đời, và 18,0% khi thêm tỉnh. Các tỷ lệ này tính trên mẫu EDA và giữ nguyên khi người xem lọc trang tổng quan.
