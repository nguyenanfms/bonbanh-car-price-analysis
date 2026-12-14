"""Column names and missing labels shared by the description tools."""

import re
from unicodedata import normalize

CLAIM_COLUMNS = {
    'may_so': 'powertrain_claim',
    'dam_dung': 'accident_claim',
    'son': 'paint_claim',
    'ngap_nuoc': 'flood_claim',
    'bao_duong': 'service_claim',
}


CLAIM_MISSING_PATTERN = r"(?:không đề cập[.!]?|not_mention)?"


def raw_claim_value(value):
    """Serialize a missing claim as an empty CSV field."""
    if value is None:
        return ""
    normalized = normalize("NFC", value).strip().casefold()
    normalized = " ".join(normalized.split())
    return "" if re.fullmatch(CLAIM_MISSING_PATTERN, normalized) else value


def resolve_claim_columns(columns):
    """Read the English header or its equivalent in an older raw CSV."""
    columns = set(columns)
    resolved = {}
    for field, current in CLAIM_COLUMNS.items():
        candidates = columns.intersection((current, f'{field}_khai_bao'))
        if len(candidates) != 1:
            raise ValueError(f'CSV cần đúng một cột cho {current}.')
        resolved[field] = candidates.pop()
    return resolved
