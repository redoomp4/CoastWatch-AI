"""NDWI (McFeeters 1996) dan MNDWI (Xu 2006) dari raster hasil preprocessing."""
from __future__ import annotations

import numpy as np
import rasterio

from . import config as C

GREEN, NIR, SWIR1 = 1, 3, 4  # indeks band (0-based) dalam file preprocessed SR_B2..SR_B7


def normalized_difference(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """(a - b) / (a + b); pembagi ~0 atau NaN -> NaN. Hasil dipotong ke [-1, 1]."""
    a = a.astype("float32"); b = b.astype("float32")
    den = a + b
    with np.errstate(divide="ignore", invalid="ignore"):
        out = (a - b) / den
    out[~np.isfinite(out) | (np.abs(den) < 1e-6)] = np.nan
    # Reflektansi negatif kecil bisa membuat nilai keluar [-1,1]; nilai itu tidak fisik.
    return np.clip(out, -1, 1)


def compute_indices(year: int) -> dict[str, np.ndarray]:
    with rasterio.open(C.preprocessed_path(year)) as s:
        sr = s.read()
        prof = s.profile
    idx = {"NDWI": normalized_difference(sr[GREEN], sr[NIR]),
           "MNDWI": normalized_difference(sr[GREEN], sr[SWIR1])}
    prof.update(count=1, dtype="float32", nodata=np.nan)
    C.INDICES_DIR.mkdir(parents=True, exist_ok=True)
    for name, arr in idx.items():
        with rasterio.open(C.INDICES_DIR / f"landsat_{year}_{name}.tif", "w", **prof) as d:
            d.write(arr, 1)
            d.set_band_description(1, name)
    return idx


def load_index(year: int, name: str):
    with rasterio.open(C.INDICES_DIR / f"landsat_{year}_{name}.tif") as s:
        return s.read(1), s.profile
