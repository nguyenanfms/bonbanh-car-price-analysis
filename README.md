# Phân tích giá rao ô tô đã qua sử dụng trên Bonbanh

Đồ án DS111.R11 tìm cách giúp người bán đặt mức giá tham khảo khi đăng tin. Nhóm so sánh giá rao của các xe tương tự về dòng xe, phiên bản, năm sản xuất và số km đã đi. Mô tả tin bổ sung các thông tin người bán khai về máy số, đâm đụng, sơn, ngập nước và bảo dưỡng.

## Cấu trúc project

| Đường dẫn | Nội dung |
| --- | --- |
| [`data/bonbanh/`](data/bonbanh/README.md) | Vị trí đặt bộ EDA chính và bản đối chiếu ngày 11/11/2026. |
| [`notebooks/eda.ipynb`](notebooks/eda.ipynb) | Notebook phân tích khám phá. |
| [`notebooks/preprocess.ipynb`](notebooks/preprocess.ipynb) | Notebook tiền xử lý dữ liệu. |
| [`notebooks/crawl_bonbanh_xuat_raw.ipynb`](notebooks/crawl_bonbanh_xuat_raw.ipynb) | Notebook chính để thu tin xe mới, xe cũ và xuất CSV raw cho EDA. |
| [`notebooks/luu_tru_crawl_bonbanh_1000_xe_cu.ipynb`](notebooks/luu_tru_crawl_bonbanh_1000_xe_cu.ipynb) | Bản lưu quy trình thu 1.000 tin xe cũ của đợt đầu. |
| [`src/bonbanh/`](src/bonbanh/) | Mã thu thập, chuẩn hóa, ghép mô tả và xem tiến độ gán nhãn. |
| [`outputs/`](outputs/) | Kịch bản phân tích và [từ điển dữ liệu](outputs/bonbanh_data_dictionary.md). |

`archive/bonbanh/` chứa dữ liệu thu thập đã lưu. `tmp/` chứa tệp làm việc cục bộ của đồ án.

## Chạy EDA

1. Mở thư mục gốc của đồ án trong VS Code. Tại PowerShell, chạy các lệnh từ thư mục này để tạo môi trường Python 3.11.

   ```powershell
   py -3.11 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

   Nếu đã có môi trường từ trước khi chuyển thư mục, dùng interpreter ở `..\.venv\Scripts\python.exe` trong VS Code và các lệnh bên dưới.

2. Lấy `bonbanh_eda.csv` từ nhóm và đặt vào `data/bonbanh/`, hoặc dùng CSV raw của một đợt mới. Bộ chính có 27.899 tin, gồm cả tin đã bán.
3. Mở `notebooks/eda.ipynb`, chọn kernel `.venv`, điền đường dẫn CSV đầu vào và đầu ra ở cell 2 rồi chạy **Run All**.

## Thu một đợt mới

Trong notebook `crawl_bonbanh_xuat_raw.ipynb`, đặt `RUN_ID` mới và `COLLECT = True`, rồi chạy các cell theo thứ tự. File raw được lưu tại `data/bonbanh/bonbanh_eda_<RUN_ID>.csv` với cùng 27 cột như bộ chính. Để xuất lại từ checkpoint đã có, chọn `COLLECT = False` và `EXPORT_RAW = True`.

Phần crawl lưu mô tả và để trống năm nhãn khai báo. Insight bảo dưỡng tại hãng trong EDA chạy khi có đủ tin đã gán nhãn ở cả hai nhóm so sánh.

## Gán nhãn mô tả

Xem tiến độ gán nhãn đã lưu trong CSV từ PowerShell.

```powershell
.\.venv\Scripts\python.exe -X utf8 src/bonbanh/show_extraction_progress.py --once
```

Nếu cần chạy phần trích xuất Gemini, đặt `GEMINI_API_KEY` trong `.env` cục bộ. Các script dưới đây gán nhãn cho `data/bonbanh/bonbanh_eda.csv` và dùng bộ tin đã gán nhãn để đánh giá. Lệnh trích xuất đọc những tin ở trạng thái `Chưa đọc` và tiếp tục từ những kết quả đã lưu trong `tmp/bonbanh_api_pilot/` khi chạy lại.

```powershell
.\.venv\Scripts\python.exe -X utf8 -u src/bonbanh/evaluate_description_api.py
.\.venv\Scripts\python.exe -X utf8 -u src/bonbanh/extract_descriptions_api.py
```

`price_vnd` là giá rao bằng đồng Việt Nam. `listing_status` phân biệt `listed`, `sold` và `unverified`. Notebook thu thập chỉ cần mở khi muốn xem lại quy trình hoặc thu một đợt mới.
