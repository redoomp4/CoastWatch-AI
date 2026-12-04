"""Ekstraksi garis pantai sebagai vektor dari batas mask laut.

Metode: kontur iso 0.5 (marching squares, skimage.measure.find_contours) pada mask laut biner,
koordinat piksel -> koordinat peta (CRS meter raster). Titik kontur yang tepat berbatasan dengan
piksel NoData atau tepi raster dibuang menggunakan pemeriksaan dua piksel di kedua sisi tepi
(tanpa dilasi NoData berlebihan agar batas darat-air yang sah di dekat awan tetap utuh).
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
from shapely.geometry import LineString
from skimage import measure

from . import config as C

# Noise < 10 piksel (0.9 ha) sudah dibuang di segmentation.py; ambang 60 m (~2 piksel) menjaga
# pulau valid dan segmen yang terpotong awan agar tetap konsisten dengan pengukuran transek.
MIN_LINE_LENGTH_M = 60


def pixel_to_map(rows: np.ndarray, cols: np.ndarray, transform):
    # find_contours memberi koordinat pusat piksel (indeks), tambahkan 0.5 untuk ke pusat piksel peta.
    x = transform.c + (cols + 0.5) * transform.a
    y = transform.f + (rows + 0.5) * transform.e
    return x, y


def _edge_is_valid(r: np.ndarray, c: np.ndarray, valid: np.ndarray) -> np.ndarray:
    """Periksa apakah kedua piksel yang mengapit titik kontur iso-0.5 bernilai valid (bukan NoData/tepi)."""
    H, W = valid.shape
    r_half = np.abs(r - np.round(r)) > 0.25
    c_half = np.abs(c - np.round(c)) > 0.25
    r0 = np.where(r_half, np.floor(r).astype(int), np.round(r).astype(int))
    r1 = np.where(r_half, np.ceil(r).astype(int), np.round(r).astype(int))
    c0 = np.where(c_half, np.floor(c).astype(int), np.round(c).astype(int))
    c1 = np.where(c_half, np.ceil(c).astype(int), np.round(c).astype(int))
    in_b = (r0 >= 0) & (r1 < H) & (c0 >= 0) & (c1 < W)
    r0c, r1c = np.clip(r0, 0, H - 1), np.clip(r1, 0, H - 1)
    c0c, c1c = np.clip(c0, 0, W - 1), np.clip(c1, 0, W - 1)
    not_border = (r > 0.01) & (r < H - 1.01) & (c > 0.01) & (c < W - 1.01)
    return in_b & not_border & valid[r0c, c0c] & valid[r1c, c1c]


def extract_shoreline(sea_class: np.ndarray, transform, crs, year: int) -> gpd.GeoDataFrame:
    """sea_class: 0 darat, 1 laut, 255 NoData."""
    valid = sea_class != 255
    sea = (sea_class == 1).astype(float)
    lines = []
    for cont in measure.find_contours(sea, 0.5):
        r, c = cont[:, 0], cont[:, 1]
        ok = _edge_is_valid(r, c, valid)
        # pecah kontur pada titik tidak sah (batas NoData atau batas raster)
        start = None
        for i, flag in enumerate(np.append(ok, False)):
            if flag and start is None:
                start = i
            elif not flag and start is not None:
                if i - start >= 2:
                    x, y = pixel_to_map(r[start:i], c[start:i], transform)
                    ln = LineString(np.column_stack([x, y]))
                    if ln.length >= MIN_LINE_LENGTH_M:
                        lines.append(ln)
                start = None
    gdf = gpd.GeoDataFrame({"year": [year] * len(lines),
                            "length_m": [round(l.length, 1) for l in lines]},
                           geometry=lines, crs=crs)
    return gdf.sort_values("length_m", ascending=False).reset_index(drop=True)


def save_shoreline(gdf: gpd.GeoDataFrame, year: int):
    C.SHORELINE_DIR.mkdir(parents=True, exist_ok=True)
    path = C.SHORELINE_DIR / f"shoreline_{year}.geojson"
    gdf.to_file(path, driver="GeoJSON")
    return path
