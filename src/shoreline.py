"""Ekstraksi garis pantai sebagai vektor dari batas mask laut.

Metode: kontur iso 0.5 (marching squares, skimage.measure.find_contours) pada mask laut biner,
koordinat piksel -> koordinat peta (CRS meter raster). Segmen yang menempel pada tepi AOI
atau area NoData dibuang karena itu batas data, bukan batas darat-air.
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
from scipy import ndimage
from shapely.geometry import LineString
from skimage import measure

from . import config as C

MIN_LINE_LENGTH_M = 300


def pixel_to_map(rows: np.ndarray, cols: np.ndarray, transform):
    # find_contours memberi koordinat pusat piksel (indeks), tambahkan 0.5 untuk ke pusat piksel peta.
    x = transform.c + (cols + 0.5) * transform.a
    y = transform.f + (rows + 0.5) * transform.e
    return x, y


def extract_shoreline(sea_class: np.ndarray, transform, crs, year: int) -> gpd.GeoDataFrame:
    """sea_class: 0 darat, 1 laut, 255 NoData."""
    valid = sea_class != 255
    sea = (sea_class == 1).astype(float)
    # Batas yang tidak sah: tepi raster dan tepi NoData (diperlebar 1 piksel).
    invalid = ndimage.binary_dilation(~valid, iterations=1)
    invalid[[0, -1], :] = True
    invalid[:, [0, -1]] = True
    lines = []
    for cont in measure.find_contours(sea, 0.5):
        r, c = cont[:, 0], cont[:, 1]
        ok = ~invalid[np.clip(np.round(r).astype(int), 0, sea.shape[0] - 1),
                      np.clip(np.round(c).astype(int), 0, sea.shape[1] - 1)]
        # pecah kontur pada titik tidak sah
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
