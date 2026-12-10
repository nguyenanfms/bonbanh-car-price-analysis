"""Fill the EDA description column from the normalized description export."""

import csv
from tempfile import NamedTemporaryFile
from pathlib import Path

from collect_descriptions import ARCHIVE, ROOT


def main():
    source = ARCHIVE / 'mo_ta_bonbanh/bonbanh_mo_ta.csv'
    with source.open(encoding='utf-8-sig', newline='') as stream:
        descriptions = {}
        for row in csv.DictReader(stream):
            listing_id = row['listing_id']
            if listing_id in descriptions:
                raise ValueError(f'Duplicate description listing ID: {listing_id}')
            descriptions[listing_id] = row['description']

    path = ROOT / 'data/bonbanh/bonbanh_eda.csv'
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        columns = reader.fieldnames
        rows = list(reader)
    ids = {row['listing_id'] for row in rows}
    if len(ids) != len(rows) or ids != descriptions.keys():
        raise ValueError('EDA and description listing IDs do not match.')
    if 'mo_ta' not in columns:
        columns.append('mo_ta')
    for row in rows:
        row['mo_ta'] = descriptions[row['listing_id']]
    temp_path = None
    try:
        with NamedTemporaryFile(dir=path.parent, suffix='.tmp', delete=False,
                                encoding='utf-8-sig', newline='', mode='w') as stream:
            temp_path = Path(stream.name)
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
        temp_path.replace(path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    print(f"{sum(bool(row['mo_ta']) for row in rows)}/{len(rows)} tin co mo ta.")


if __name__ == '__main__':
    main()
