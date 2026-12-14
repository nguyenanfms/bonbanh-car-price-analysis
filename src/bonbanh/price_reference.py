"""Leave-one-out asking-price references from comparable Bonbanh listings."""

import numpy as np
import pandas as pd


def reference_prices(listings, fields, km_window=None, min_groups=10):
    """Find peer counts and quartiles for each listing using observed group keys.

    The candidate pool and the queries are the rows in listings, with one row
    per ID. Exclude the row being scored. Count known description groups, and
    use the original per-listing prices when taking quantiles.
    """
    prices = listings["gia"].to_numpy(dtype=float)
    odometer = listings["mileage_km"].to_numpy(dtype=float, na_value=np.nan)
    descriptions, _ = pd.factorize(listings["description_group_id"])
    quartiles = np.full((len(listings), 3), np.nan)
    counts = np.zeros((len(listings), 2), dtype=int)

    for positions in listings.groupby(fields, sort=False, dropna=True).indices.values():
        if km_window is not None:
            positions = positions[np.isfinite(odometer[positions])]
            positions = positions[np.argsort(odometer[positions])]
            km = odometer[positions]
            starts = np.searchsorted(km, km - km_window, side="left")
            ends = np.searchsorted(km, km + km_window, side="right")

        for location, row in enumerate(positions):
            peers = positions if km_window is None else positions[starts[location]:ends[location]]
            peers = peers[peers != row]
            groups = descriptions[peers]
            known_groups = len(np.unique(groups[groups >= 0]))
            counts[row] = (len(peers), known_groups)
            if known_groups >= min_groups:
                quartiles[row] = np.quantile(prices[peers], [.25, .5, .75])

    result = pd.DataFrame(quartiles, columns=["Q1", "Trung vị", "Q3"], index=listings.index)
    result[["Số tin", "Nhóm mô tả"]] = counts
    return result
