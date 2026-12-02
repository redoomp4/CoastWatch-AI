"""Pengukuran perubahan garis pantai: transek (jarak, m) dan overlay mask (luas, ha).

Konvensi tanda transek (seperti Net Shoreline Movement pada DSAS):
  jarak > 0  -> garis pantai tahun akhir bergeser ke arah LAUT (akresi/penambahan daratan)
  jarak < 0  -> garis pantai tahun akhir bergeser ke arah DARAT (mundur: abrasi dan/atau genangan)
Baseline = garis lurus lepas pantai (DRAFT, aoi/baseline_offshore_DRAFT.geojson) sejajar tren pantai,
seperti baseline DSAS. Posisi garis pantai per tahun = piksel daratan pertama yang ditemui saat
menelusuri transek dari laut ke darat pada mask laut (MNDWI). Ini mengukur garis pantai TERLUAR
(batas laut terbuka), bukan batas tambak di belakangnya.
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import LineString, Point

from . import config as C


def _smooth(xy: np.ndarray, win: int = 7) -> np.ndarray:
    if len(xy) < win:
        return xy
    k = np.ones(win) / win
    pad = win // 2
    p = np.pad(xy, ((pad, pad), (0, 0)), mode="edge")
    return np.column_stack([np.convolve(p[:, i], k, mode="valid") for i in range(2)])


def _sample_class(arr, transform, x, y):
    col = int((x - transform.c) / transform.a)
    row = int((y - transform.f) / transform.e)
    if 0 <= row < arr.shape[0] and 0 <= col < arr.shape[1]:
        return arr[row, col]
    return 255


def build_transects(baseline: LineString, crs, zones=None) -> gpd.GeoDataFrame:
    """Transek tegak lurus baseline lepas pantai, tiap TRANSECT_SPACING_M, mengarah ke DARAT.
    Arah darat = sisi kanan baseline (baseline digambar dari BD ke TL, darat di tenggara)."""
    (x0, y0), (x1, y1) = baseline.coords[0], baseline.coords[-1]
    t = np.array([x1 - x0, y1 - y0]); t /= np.linalg.norm(t)
    landward = np.array([t[1], -t[0]])
    rows = []
    for i, d in enumerate(np.arange(0, baseline.length + 1e-6, C.TRANSECT_SPACING_M)):
        p = np.array(baseline.interpolate(d).coords[0])
        rows.append({"transect_id": i, "base_x": p[0], "base_y": p[1], "lx": landward[0], "ly": landward[1],
                     "geometry": LineString([p, p + landward * C.TRANSECT_LENGTH_M])})
    return gpd.GeoDataFrame(rows, crs=crs)


def first_land_distance(sea_class: np.ndarray, transform, t, step: float = 5.0):
    """Telusuri transek dari baseline ke darat; kembalikan jarak (m) ke piksel non-laut pertama.
    NaN jika (a) titik awal bukan laut, (b) menemui NoData sebelum daratan, (c) tidak ada daratan."""
    for k, dist in enumerate(np.arange(0, C.TRANSECT_LENGTH_M, step)):
        v = _sample_class(sea_class, transform, t.base_x + t.lx * dist, t.base_y + t.ly * dist)
        if v == 255:
            return np.nan, "nodata/di luar AOI"
        if k == 0 and v != 1:
            return np.nan, "baseline bukan di laut"
        if v == 0:
            return float(dist), "ok"
    return np.nan, "tidak ada daratan"


def measure_transects(transects: gpd.GeoDataFrame, sea: dict, transform, years, zones=None) -> gpd.GeoDataFrame:
    y0, y1 = years
    out = []
    for _, t in transects.iterrows():
        d0, f0 = first_land_distance(sea[y0], transform, t)
        d1, f1 = first_land_distance(sea[y1], transform, t)
        zone = "pesisir_alami"
        if zones is not None and np.isfinite(d1):
            hit = Point(t.base_x + t.lx * d1, t.base_y + t.ly * d1)
            z = zones[zones.contains(hit)]
            if len(z):
                zone = str(z.iloc[0]["zone"])
        out.append({**t.drop("geometry"), f"dist_baseline_{y0}_m": d0, f"dist_baseline_{y1}_m": d1,
                    f"flag_{y0}": f0, f"flag_{y1}": f1, "zone": zone,
                    # NSM: + = garis pantai maju ke laut (jarak dari baseline lepas pantai mengecil)
                    "distance_m": d0 - d1})
    df = gpd.GeoDataFrame(out, geometry=transects.geometry.values, crs=transects.crs)
    df["rate_m_per_yr"] = df.distance_m / (y1 - y0)  # End Point Rate (asumsi perubahan linier)
    df["direction"] = np.select([df.distance_m > 0, df.distance_m < 0], ["maju ke laut (akresi)", "mundur ke darat"],
                                "tidak berubah / tidak terukur")
    return df


def transect_summary(df: pd.DataFrame) -> dict:
    d = df.distance_m.dropna()
    return {
        "n_transects": int(len(df)), "n_measured": int(len(d)),
        "mean_m": round(d.mean(), 1), "median_m": round(d.median(), 1),
        "min_m": round(d.min(), 1), "max_m": round(d.max(), 1),
        "n_retreat": int((d < 0).sum()), "n_advance": int((d > 0).sum()),
        "mean_retreat_m": round(d[d < 0].mean(), 1) if (d < 0).any() else np.nan,
        "mean_advance_m": round(d[d > 0].mean(), 1) if (d > 0).any() else np.nan,
        "mean_rate_m_per_yr": round(df.rate_m_per_yr.dropna().mean(), 2),
    }


def area_change(start: np.ndarray, end: np.ndarray) -> tuple[dict, np.ndarray]:
    """start/end: 0 darat, 1 air, 255 NoData. Kembalikan ringkasan (ha) dan raster kelas perubahan.
    Kelas perubahan: 0 tetap darat, 1 tetap air, 2 darat->air, 3 air->darat, 255 NoData."""
    valid = (start != 255) & (end != 255)
    chg = np.full(start.shape, 255, "uint8")
    chg[valid & (start == 0) & (end == 0)] = 0
    chg[valid & (start == 1) & (end == 1)] = 1
    chg[valid & (start == 0) & (end == 1)] = 2
    chg[valid & (start == 1) & (end == 0)] = 3
    ha = C.PIXEL_SIZE_M ** 2 / 1e4
    s = {"stable_land_ha": (chg == 0).sum() * ha, "stable_water_ha": (chg == 1).sum() * ha,
         "land_to_water_ha": (chg == 2).sum() * ha, "water_to_land_ha": (chg == 3).sum() * ha,
         "valid_area_ha": valid.sum() * ha}
    s["net_land_change_ha"] = s["water_to_land_ha"] - s["land_to_water_ha"]
    return {k: round(float(v), 2) for k, v in s.items()}, chg
