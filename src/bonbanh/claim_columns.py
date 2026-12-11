"""Column names shared by the raw export and the description label tools."""

CLAIM_COLUMNS = {
    'may_so': 'powertrain_claim',
    'dam_dung': 'accident_claim',
    'son': 'paint_claim',
    'ngap_nuoc': 'flood_claim',
    'bao_duong': 'service_claim',
}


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
