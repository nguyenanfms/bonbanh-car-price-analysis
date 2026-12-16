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

Mở [Bonbanh.pbip](power-bi/Bonbanh.pbip) bằng Power BI Desktop và chọn **Refresh** để nạp dữ liệu đã nhúng. Hai ảnh dưới đây dùng bộ dữ liệu ngày 07/12/2026, cùng mốc với EDA.

### Tổng quan thị trường

![Power BI hiển thị số tin rao, tin đã bán và phân bố giá](assets/powerbi-overview.jpg)

### Định giá tham khảo

![Power BI so sánh giá rao của 19 tin Ford Ranger tương đồng](assets/powerbi-price-guide.jpg)

## Kết quả mô hình

XGBoost có thêm dung tích động cơ đạt MAE thấp nhất trên tập validation (**70,39 triệu đồng**) và được chọn để đánh giá trên tập test. MAE test là **73,23 triệu đồng**, thấp hơn khoảng 30% so với mốc trung vị theo nhóm.

![Biểu đồ so sánh MAE validation và test của chín mô hình dự đoán giá xe](assets/model-mae.png)

| Mô hình | MAE validation (triệu đồng) | MAE test (triệu đồng) |
| --- | ---: | ---: |
| XGBoost điều chỉnh + dung tích | **70,39** | **73,23** |
| XGBoost điều chỉnh Bonbanh | 73,11 | 75,07 |
| XGBoost theo cấu hình Chợ Tốt | 79,02 | 77,29 |
| Random Forest | 89,22 | 89,84 |
| XGBoost mặc định | 107,08 | 107,64 |
| CatBoost cơ bản | 105,33 | 114,42 |
| CatBoost thêm mô tả | 109,78 | 114,48 |
| Trung vị theo nhóm | 120,11 | 104,51 |
| Ridge | 134,50 | 127,54 |

Xem [notebook Modeling](notebooks/modeling.ipynb) để đọc phân tích sai số theo nhóm giá, SHAP và thử nghiệm khoảng Q25–Q75.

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
