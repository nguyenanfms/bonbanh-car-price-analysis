"""Train the XGBoost price model using the notebook's train split."""
import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder
from xgboost import XGBRegressor

PROJECT = Path(__file__).resolve().parents[2]
DATA = PROJECT / "data" / "bonbanh"


def main():
    schema = json.loads((DATA / "bonbanh_modeling_features.json").read_text(encoding="utf-8"))
    categories = schema["categorical_features"]
    features = schema["base_features"] + schema["engine_features"]
    categorical = [name for name in schema["base_features"] if name in categories]
    data = pd.read_csv(DATA / "bonbanh_modeling.csv", dtype={name: str for name in categories})
    train = data.loc[data["split"].eq("train")]
    preprocessor = ColumnTransformer([
        ("categorical", OneHotEncoder(handle_unknown="ignore", min_frequency=2), categorical)
    ], remainder="passthrough")
    model = make_pipeline(preprocessor, XGBRegressor(
        random_state=schema["split_seed"], n_jobs=6, n_estimators=450,
        max_depth=14, learning_rate=0.1, gamma=0.3, colsample_bytree=0.7,
        reg_alpha=1, reg_lambda=1, min_child_weight=1,
    ))
    model.fit(train[features], train[schema["target"]])
    output = PROJECT / "models" / "xgboost_price.joblib"
    output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "schema": schema, "features": features}, output)
    test = data.loc[data["split"].eq("test")]
    error = (model.predict(test[features]) - test[schema["target"]]).abs().mean()
    print(f"Saved {output}; test MAE = {error:.2f} million VND")


if __name__ == "__main__":
    main()
