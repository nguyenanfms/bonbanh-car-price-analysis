# Phân tích giá rao ô tô đã qua sử dụng trên Bonbanh

Đồ án DS111.R11 tìm cách giúp người bán đặt mức giá tham khảo khi đăng tin. Nhóm so sánh giá rao của các xe tương tự về dòng xe, phiên bản, năm sản xuất và số km đã đi. Mô tả tin bổ sung các thông tin người bán khai về máy số, đâm đụng, sơn, ngập nước và bảo dưỡng.

## Cấu trúc project

| Đường dẫn | Nội dung |
| --- | --- |
| [`data/bonbanh/`](data/bonbanh/README.md) | Vị trí đặt bộ EDA chính và bản đối chiếu ngày 11/11/2026. |
| [`notebooks/eda.ipynb`](notebooks/eda.ipynb) | Notebook phân tích khám phá. |
| [`notebooks/00_crawl_bonbanh_all.ipynb`](notebooks/00_crawl_bonbanh_all.ipynb) | Notebook thu thập 1.000 tin xe cũ do nhóm sử dụng cho đợt đầu. |
| [`notebooks/01_crawl_bonbanh_toan_bo.ipynb`](notebooks/01_crawl_bonbanh_toan_bo.ipynb) | Quy trình thu danh sách và trang chi tiết cho đợt 07/12/2026. |
| [`src/bonbanh/`](src/bonbanh/) | Mã thu thập, chuẩn hóa, ghép mô tả và xem tiến độ gán nhãn. |
| [`outputs/`](outputs/) | Kịch bản phân tích của nhóm. |

Các thư mục `archive/`, `lectures/`, `process/` và `tmp/` chứa bản lưu, tài liệu môn học, bài tập và tệp làm việc trên máy.

## Chạy EDA

1. Mở thư mục project trong VS Code và tạo môi trường Python 3.11. Tại PowerShell, chạy các lệnh từ thư mục gốc.

   ```powershell
   py -3.11 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. Lấy `bonbanh_eda.csv` từ nhóm và đặt vào `data/bonbanh/`. Bộ chính có 27.899 tin, gồm cả tin đã bán. Hai CSV được chia sẻ riêng trong nhóm.
3. Mở `notebooks/eda.ipynb`, chọn kernel `.venv` và chạy **Run All**. Notebook tìm dữ liệu khi mở từ thư mục gốc hoặc `notebooks/`.

Xem tiến độ gán nhãn đã lưu trong CSV từ PowerShell.

```powershell
.\.venv\Scripts\python.exe -X utf8 src/bonbanh/show_extraction_progress.py --once
```

`price_vnd` là giá rao bằng đồng Việt Nam. `listing_status` phân biệt `listed`, `sold` và `unverified`. Notebook thu thập chỉ cần mở khi muốn xem lại quy trình hoặc thu một đợt mới.
