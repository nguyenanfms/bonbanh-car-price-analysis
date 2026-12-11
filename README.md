# Bonbanh Car Price Analysis

DS111.R11 analyzes asking prices on [Bonbanh](https://bonbanh.com/oto). The December 7, 2026 dataset contains 27,899 listings. The modeling dataset uses 22,305 active used-car listings with valid prices.

## Data collection

![Four steps from fetching Bonbanh listings to exporting a CSV](assets/bonbanh-collection-overview.png)

[`collect_all.py`](src/bonbanh/collect_all.py) fetches listing pages with `urllib.request` and parses them with BeautifulSoup. [`collect_details.py`](src/bonbanh/collect_details.py) checks each listing ID and reads the price, specs, and description. [`export_eda_raw.py`](src/bonbanh/export_eda_raw.py) matches records by ID and URL, then writes one row per listing to a 27-column CSV.

[![Bonbanh listing page with vehicle filters and an example listing](assets/bonbanh-listings.png)](https://bonbanh.com/oto)

*Contact details are hidden in the screenshot.*

To collect a new batch, set `RUN_ID` and `COLLECT = True` in [`crawl.ipynb`](notebooks/crawl.ipynb). To export from a saved listing index and checkpoint, set `COLLECT = False` and `EXPORT_RAW = True`.

## Run the notebooks

From the repository root, install the Python 3.11 dependencies in PowerShell.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Select the `.venv` kernel and run [EDA](notebooks/eda.ipynb), [Preprocess](notebooks/preprocess.ipynb), then [Modeling](notebooks/modeling.ipynb). EDA uses the published clean CSV if the raw file is unavailable. To reproduce the model results directly, run Modeling with the included modeling CSV and feature schema.

The clean CSV keeps five features extracted from seller descriptions. Raw descriptions stay local. [Data files](data/bonbanh/README.md) · [Data dictionary](outputs/bonbanh_data_dictionary.md) · [Description labeling](#description-labeling)

## Results

| Model | Validation MAE | Test MAE |
| --- | ---: | ---: |
| Random Forest | 67.10 | 77.95 |
| XGBoost with the Cho Tot study settings | 64.44 | 77.25 |
| XGBoost tuned on Bonbanh | **56.08** | **71.40** |

MAE is in millions of VND. All three models use the same grouped split, and model selection uses validation MAE. The modeling notebook also reports a Q25–Q75 price interval and SHAP results for CatBoost.

## Description labeling

For a local raw CSV, set `GEMINI_API_KEY` in `.env` before running the Gemini scripts.

```powershell
.\.venv\Scripts\python.exe -X utf8 src/bonbanh/show_extraction_progress.py --once
.\.venv\Scripts\python.exe -X utf8 -u src/bonbanh/evaluate_description_api.py
.\.venv\Scripts\python.exe -X utf8 -u src/bonbanh/extract_descriptions_api.py
```

Run EDA again to export the clean CSV. [Collection and processing code](src/bonbanh/)
