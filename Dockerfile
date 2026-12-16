FROM python:3.11-slim

WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY deploy/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY src/bonbanh/ ./src/bonbanh/
COPY deploy/*.py ./deploy/
COPY models/xgboost_price.joblib ./models/xgboost_price.joblib
COPY data/bonbanh/bonbanh_modeling.csv data/bonbanh/bonbanh_eda_clean.csv data/bonbanh/bonbanh_posted_dates.csv data/bonbanh/bonbanh_source_urls.csv ./data/bonbanh/
RUN useradd --system --uid 10001 analytics && mkdir /state && chown analytics /state
USER analytics
ENV PYTHONPATH=/app/deploy:/app/src/bonbanh STATE_DIR=/state PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "api:app", "--host", "0.0.0.0"]
