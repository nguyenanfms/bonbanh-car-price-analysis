"""Prepare Bonbanh's raw export using the original EDA normalization rules."""

import pandas as pd

from claim_columns import CLAIM_COLUMNS, resolve_claim_columns
CLAIM_MISSING_PATTERN = r"(?:không đề cập[.!]?|not_mention)?"

TRIM_ALIASES = {
    ("Mazda", "CX5"): {
        "PREMIUM 2.0 AT": "2.0 PREMIUM",
        "DELUXE 2.0 AT": "2.0 DELUXE",
        "LUXURY 2.0 AT": "2.0 LUXURY",
    },
    ("Mini", "Cooper"): {"3 DOOR JCW": "JCW 3 DOOR"},
    ("Toyota", "Innova"): {"VENTURER 2.0 AT": "2.0 VENTURER"},
    ("Mitsubishi", "Outlander"): {"PREMIUM 2.0 CVT": "2.0 CVT PREMIUM"},
    ("Mercedes Benz", "GLC"): {"300 COUPE 4MATIC": "300 4MATIC COUPE"},
}

CLAIM_PATTERNS = {
    "powertrain_claim": {
        "gearbox_repaired_engine_original": r"máy nguyên bản.*đã sửa hộp số",
        "engine_repaired_gearbox_original": r"máy đã sửa.*hộp số nguyên bản",
        "original": r"^(?:khai )?(?:máy|động cơ) và hộp số (?:nguyên bản|zin)$",
        "engine_original": r"^(?:chỉ )?(?:khai )?(?:máy|động cơ) nguyên bản$",
        "gearbox_original": r"^(?:chỉ )?(?:khai )?hộp số nguyên bản$",
        "not_overhauled": r"(?:máy|động cơ) và hộp số chưa đại tu",
        "engine_not_overhauled": r"(?:máy|động cơ) chưa đại tu",
        "engine_unrepaired": r"(?:máy|động cơ) chưa sửa",
        "engine_overhauled": r"(?:máy|động cơ) đã đại tu",
        "both_repaired": r"(?:máy|động cơ) và hộp số đã sửa|đã sửa (?:máy|động cơ) và hộp số",
        "engine_repaired": r"(?:máy|động cơ) đã sửa",
    },
    "accident_claim": {
        "no_frame_damage": r"không .*ảnh hưởng khung gầm",
        "no_driving_impact": r"không .*ảnh hưởng vận hành",
        "no_major_accident": r"^(?:chỉ )?cam kết không (?:đâm đụng|tai nạn|va chạm) nặng$",
        "no_accident": r"^(?:cam kết )?không (?:đâm đụng|tai nạn)(?: hoặc (?:đâm đụng|tai nạn))?$",
        "accident_reported": r"(?:va chạm|va quệt|đâm va).*(?:đã thay|đã sửa|giằng)|"
                             r"^(?:khai )?(?:từng |đã )?va chạm(?! nhẹ\b)|\bđâm va\b",
        "minor_contact": r"va quệt|va chạm nhẹ",
    },
    "paint_claim": {
        "partly_original": r"(?:zin|nguyên bản) một phần|phần nhựa còn nguyên bản",
        "original": r"^(?:khai )?sơn (?:zin|nguyên bản) toàn bộ$",
        "original_scope_unknown": r"^(?:khai )?sơn (?:zin|nguyên bản),? chưa rõ phạm vi$",
        "repainted": r"sơn lại|sơn không nguyên bản",
    },
    "flood_claim": {
        "no_floor_intrusion": r"(?:chưa|không)(?: bị)? (?:nước vào|vào sàn)",
        "no_overhaul_from_flood": r"không ngập nước.*bổ máy",
        "no_flood_damage": r"không ngập nước ảnh hưởng",
        "no_flood": r"^(?:cam kết )?không (?:ngập nước|thủy kích)(?: hoặc (?:ngập nước|thủy kích))?$",
        "flood_reported": r"(?:từng|đã) (?:bị nước vào|ngập nước)",
    },
    "service_claim": {
        "mixed_service": r"tại hãng.*tại gara|tại gara.*tại hãng",
        "dealer_service": r"bảo dưỡng(?: định kỳ)? tại hãng",
        "garage_service": r"bảo dưỡng(?: định kỳ)? tại gara",
        "service_shop_unknown": r"bảo dưỡng(?: định kỳ)?,? chưa rõ nơi|thay nhớt và bảo dưỡng",
    },
}


def normalize_trims(data):
    """Unify trim spelling within a make and model."""
    trims = (
        data["trim"].astype("string").str.normalize("NFKC").str.upper().str.strip()
        .str.replace(r"\s+", " ", regex=True)
        .str.replace(r"(?<=\d)\s*(?=(?:AT|MT|CVT|DCT|AMT)\b)", " ", regex=True)
        .str.replace(r"\bF\s*[-‐‑–]?\s*SPORT\b", "F-SPORT", regex=True)
    )
    for (brand, model), aliases in TRIM_ALIASES.items():
        same_model = data["brand"].eq(brand) & data["model"].eq(model)
        trims.loc[same_model] = trims.loc[same_model].replace(aliases)
    return trims


def prepare_raw_input(data):
    """Normalize trim and claim values, and replace descriptions with group IDs."""
    claim_sources = resolve_claim_columns(data.columns)
    claim_names = {source: CLAIM_COLUMNS[field] for field, source in claim_sources.items()}
    cleaned = data.rename(columns=claim_names).drop(columns="trang_thai_trich_xuat", errors="ignore")
    cleaned["trim"] = normalize_trims(cleaned)

    for column, patterns in CLAIM_PATTERNS.items():
        values = cleaned[column].astype("string").str.normalize("NFC").str.casefold().str.strip()
        values = values.str.replace(r"\s+", " ", regex=True)
        values = values.mask(values.str.fullmatch(CLAIM_MISSING_PATTERN, na=False))
        labels = values.where(values.isna(), "other")
        for label, pattern in patterns.items():
            matches = values.str.contains(pattern, regex=True, na=False)
            labels = labels.mask(labels.eq("other") & matches, label)
        cleaned[column] = labels

    descriptions = cleaned.pop("mo_ta").astype("string").str.split().str.join(" ").str.casefold()
    codes, _ = pd.factorize(descriptions.mask(descriptions.eq("")))
    cleaned["description_group_id"] = pd.Series(codes, index=cleaned.index, dtype="Int64").mask(codes == -1)
    return cleaned


def normalize_vehicle_fields(data):
    """Apply the shared EDA and modeling rules to vehicle fields in place."""
    mileage = pd.to_numeric(data["mileage_km"], errors="coerce")
    data["mileage_km"] = mileage.where(mileage.between(1, 1_000_000))

    data["fuel"] = data["fuel"].astype("string").str.strip().replace({"dầu": "diesel"})
    for column in ("origin", "transmission", "drivetrain"):
        values = data[column].astype("string").str.strip().str.casefold()
        data[column] = values.replace("", pd.NA)

    for column in ("seats", "doors"):
        values = pd.to_numeric(data[column], errors="coerce")
        data[column] = values.where(values.gt(0) & values.lt(float("inf")))

    engine = pd.to_numeric(data["engine_l"], errors="coerce")
    has_engine = data["fuel"].ne("điện").fillna(True)
    data["engine_l"] = engine.where(engine.gt(0) & engine.lt(float("inf")) & has_engine)
