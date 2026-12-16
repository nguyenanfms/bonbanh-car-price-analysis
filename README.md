# Bonbanh Car Price Analysis

DS111.R11 analyzes asking prices on [Bonbanh](https://bonbanh.com/oto). The December 7, 2026 dataset contains 27,899 listings. The modeling dataset uses 22,434 used-car listings marked active or sold with valid asking prices.

## Docker demo

With Docker Desktop running, start the demo from this repository root.

```powershell
docker compose up -d --build --wait
```

Bản Docker có sẵn dữ liệu mẫu và model XGBoost. Chỉ số tổng giá trị xe đã bán cộng theo giá rao. Xem [hướng dẫn chạy Docker](deploy/README.md) để cấu hình và vận hành.

![Ảnh chụp trang Tổng quan của Bonbanh Analytics](deploy/overview.jpg)

*Ảnh minh họa chụp sau khi chốt dữ liệu cho EDA. Dashboard trong ảnh đã có dữ liệu cập nhật trên web. EDA dùng bộ 27.899 tin ngày 07/12/2026.*

## Data collection

![Four steps from fetching Bonbanh listings to exporting a CSV](assets/bonbanh-collection-overview.png)

[`collect_all.py`](src/bonbanh/collect_all.py) fetches listing pages with `urllib.request` and parses them with BeautifulSoup. [`collect_details.py`](src/bonbanh/collect_details.py) checks each listing ID and reads the price, specs, and description. [`export_eda_raw.py`](src/bonbanh/export_eda_raw.py) matches records by ID and URL, then writes one row per listing to a 27-column CSV.

[![Bonbanh listing page with vehicle filters and an example listing](assets/bonbanh-listings.png)](https://bonbanh.com/oto)

*Contact details are hidden in the screenshot.*

To collect a new batch, set `RUN_ID` and `COLLECT = True` in [`crawl.ipynb`](notebooks/crawl.ipynb). To export from a saved listing index and checkpoint, set `COLLECT = False` and `EXPORT_RAW = True`.

## Run the notebooks

From the repository root, install the tested Python 3.14 dependencies in PowerShell.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Chọn kernel `.venv` và chạy từ gốc repo hoặc thư mục `notebooks/`. Bản raw để tái lập đợt 07/12 đã có tại `data/bonbanh/bonbanh_raw.csv`. Chạy [Crawl](notebooks/crawl.ipynb) → [Preprocess](notebooks/preprocess.ipynb) → [EDA](notebooks/eda.ipynb) → [Modeling](notebooks/modeling.ipynb). Crawl mặc định đọc dữ liệu đã có với cả ba cờ thu thập, xuất raw và gán nhãn đều tắt. Modeling có thể chạy riêng với CSV và schema đã phát hành trong `data/bonbanh/`.

The modeling dataset keeps five features extracted from seller descriptions. Bản raw trên GitHub dùng mã nhóm thay cho nội dung mô tả gốc. Các mã giữ nguyên nhóm tin trùng mô tả để tái lập EDA và cách chia tập. Dùng bản nội bộ có văn bản gốc khi cần trích xuất lại nhãn. [Data files](data/bonbanh/README.md) · [Data dictionary](outputs/bonbanh_data_dictionary.md) · [Description labeling](#description-labeling)

## Power BI

The team's portable dashboard is available in [power-bi/](power-bi/README.md). The seller scenario also includes the project below.

Open `power-bi/Bonbanh.pbip` in Power BI Desktop and refresh the embedded dataset. The price guide uses active used-car listings.

## Kết quả

| Mô hình | MAE validation | MAE test |
| --- | ---: | ---: |
| XGBoost điều chỉnh + dung tích | **57,22** | **70,53** |
| XGBoost điều chỉnh Bonbanh | 63,47 | 72,15 |
| XGBoost theo cấu hình bài Chợ Tốt | 70,37 | 83,94 |
| Random Forest | 84,48 | 90,94 |
| XGBoost mặc định | 105,40 | 109,49 |
| CatBoost cơ bản | 110,13 | 113,77 |
| Trung vị theo nhóm | 115,42 | 110,54 |
| CatBoost thêm mô tả | 115,62 | 121,05 |
| Ridge | 135,58 | 133,15 |

MAE tính theo triệu đồng. Dòng in đậm là mô hình được chọn theo validation. Modeling phân tích sai số theo nhóm giá, giải thích mô hình đã chọn bằng SHAP và báo cáo thử nghiệm Q25–Q75. Khoảng Q25–Q75 của CatBoost bao phủ 43,0% trên test, dưới mức danh nghĩa 50%.

Trong ca Carnival, nhóm gần nhất có 25 tin và 24 mã mô tả. Giá dự định 1.079 triệu nằm trong Q1–Q3 từ 1.075 đến 1.212 triệu, sát trung vị 1.080 triệu. Levene và Welch ANOVA theo đời cho p < 0,001 trong cùng phiên bản Carnival. [Kịch bản thực nghiệm](outputs/Kich_ban_thuc_nghiem_nguoi_ban.docx)

## Description labeling

Gemini vẫn trả “Không đề cập” theo schema. Khi lưu raw, quy nhãn này và nhãn cũ `not_mention` về ô trống trong năm thuộc tính khai báo. EDA giữ giá trị thiếu, còn Preprocess điền nhãn `missing`. Theo dõi tiến độ bằng trạng thái trích xuất, kể cả khi cả năm ô đều trống.

Crawl đọc trạng thái trích xuất từ CSV raw. Trong 27.899 tin, 16.113 có trạng thái “Đã đọc”, 11.754 “Đã trích xuất bằng API” và 32 “Thiếu mô tả”. Độ chính xác của quá trình trích xuất năm thuộc tính từ mô tả chưa được kiểm chứng độc lập.

The standalone labeling scripts use `data/bonbanh/bonbanh_raw.csv` by default. Set `GEMINI_API_KEY` in `.env` before running the Gemini scripts.

```powershell
.\.venv\Scripts\python.exe -X utf8 src/bonbanh/show_extraction_progress.py --once
.\.venv\Scripts\python.exe -X utf8 -u src/bonbanh/evaluate_description_api.py
.\.venv\Scripts\python.exe -X utf8 -u src/bonbanh/extract_descriptions_api.py
```

To regenerate the clean CSV from raw, use the [original EDA notebook](https://github.com/nguyenanfms/bonbanh-car-price-analysis/blob/578f466f0c703cdaa4eedff09b875e646d94b2b3/notebooks/eda.ipynb). [Collection and processing code](src/bonbanh/)
