"""Pengukuran perubahan garis pantai: transek (jarak, m) dan overlay mask (luas, ha).

Konvensi tanda transek (seperti Net Shoreline Movement pada DSAS):
  jarak > 0  -> garis pantai tahun akhir bergeser ke arah LAUT (akresi/penambahan daratan)
  jarak < 0  -> garis pantai tahun akhir bergeser ke arah DARAT (mundur: abrasi dan/atau genangan)
Baseline = garis lurus lepas pantai (DRAFT, aoi/baseline_offshore_DRAFT.geojson) sejajar tren pantai,
seperti baseline DSAS. Posisi garis pantai per tahun diukur dengan perpotongan geometris langsung
terhadap vektor garis pantai terluar (shoreline_<tahun>.geojson) dan diperiksa terhadap mask NoData
sepanjang sinar transek agar konsisten 100% antara garis vektor dan titik transek.
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
from rasterio.features import geometry_mask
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


def _extract_intersection_points(inter) -> list[Point]:
    if inter.is_empty:
        return []
    if inter.geom_type == "Point":
        return [inter]
    if inter.geom_type == "MultiPoint":
        return list(inter.geoms)
    pts: list[Point] = []
    if hasattr(inter, "geoms"):
        for g in inter.geoms:
            pts.extend(_extract_intersection_points(g))
    elif hasattr(inter, "coords"):
        pts.extend(Point(c) for c in inter.coords)
    return pts


def first_shoreline_distance(shore_union, sea_class: np.ndarray, transform, t, step: float = 5.0):
    """Perpotongan geometris pertama antara transek dan vektor garis pantai.
    Mengembalikan (jarak_m, flag, jarak_nodata_m). NaN jika titik awal bukan laut,
    transek menemui NoData sebelum mencapai garis pantai, atau tidak memotong garis pantai."""
    v0 = _sample_class(sea_class, transform, t.base_x, t.base_y)
    if v0 == 255:
        return np.nan, "nodata/di luar AOI", 0.0
    if v0 != 1:
        return np.nan, "baseline bukan di laut", np.nan

    bp = Point(t.base_x, t.base_y)
    pts = _extract_intersection_points(t.geometry.intersection(shore_union))
    vec_dist = min((bp.distance(pt) for pt in pts), default=np.nan)

    # Periksa apakah sinar transek melewati piksel NoData sebelum mencapai kontur (toleransi 0.5 piksel = 15 m).
    limit = max(0.0, vec_dist - 15.0) if np.isfinite(vec_dist) else float(C.TRANSECT_LENGTH_M)
    for d in np.arange(0.0, limit, step):
        v = _sample_class(sea_class, transform, t.base_x + t.lx * d, t.base_y + t.ly * d)
        if v == 255:
            return np.nan, "nodata/di luar AOI", float(d)

    if np.isfinite(vec_dist):
        return round(float(vec_dist), 1), "ok", np.nan
    return np.nan, "tidak ada daratan", np.nan


def _is_offshore_detached(sea_class: np.ndarray, transform, t, d_hit: float,
                          water_gap_m: float = 1000.0, step: float = 15.0) -> bool:
    """True jika di belakang titik hit pertama terdapat perairan laut terbuka >= water_gap_m
    (menandakan pulau/pematang lepas pantai terpisah dari daratan utama)."""
    if not np.isfinite(d_hit):
        return False
    in_water_run = 0.0
    left_initial = False
    for d in np.arange(d_hit + 30.0, C.TRANSECT_LENGTH_M, step):
        v = _sample_class(sea_class, transform, t.base_x + t.lx * d, t.base_y + t.ly * d)
        if v == 255:
            break
        if v == 1:
            left_initial = True
            in_water_run += step
            if in_water_run >= water_gap_m:
                return True
        elif left_initial:
            in_water_run = 0.0
    return False


def _assign_zone(t, d0: float, d1: float, nd1: float, zones: gpd.GeoDataFrame | None) -> str:
    """Tentukan zona geografis berdasarkan lokasi transek & poligon zona (terpisah dari tanda NSM).
    Jika d1 NaN akibat awan (mis. T029), periksa titik perjumpaan NoData/awan atau posisi 2016."""
    if zones is None or zones.empty:
        return "pesisir_alami"
    if np.isfinite(d1):
        hit = Point(t.base_x + t.lx * d1, t.base_y + t.ly * d1)
        z = zones[zones.contains(hit)]
        if len(z):
            return str(z.iloc[0]["zone"])
        return "pesisir_alami"
    if np.isfinite(nd1):
        nd_pt = Point(t.base_x + t.lx * nd1, t.base_y + t.ly * nd1)
        z_nd = zones[zones.contains(nd_pt)]
        if len(z_nd):
            return str(z_nd.iloc[0]["zone"])
    if np.isfinite(d0):
        h0 = Point(t.base_x + t.lx * d0, t.base_y + t.ly * d0)
        z0 = zones[zones.contains(h0)]
        if len(z0):
            return str(z0.iloc[0]["zone"])
    return "pesisir_alami"


def measure_transects(transects: gpd.GeoDataFrame, sea: dict, transform, years, zones=None,
                      shores: dict | None = None) -> gpd.GeoDataFrame:
    if shores is None:
        raise ValueError("Parameter 'shores' (vektor shoreline per tahun) wajib disediakan agar pengukuran konsisten.")
    y0, y1 = years
    sh_u = {y: shores[y].geometry.union_all() for y in (y0, y1)}
    out = []
    for _, t in transects.iterrows():
        d0, f0, _ = first_shoreline_distance(sh_u[y0], sea[y0], transform, t)
        d1, f1, nd1 = first_shoreline_distance(sh_u[y1], sea[y1], transform, t)
        zone = _assign_zone(t, d0, d1, nd1, zones)
        isl0 = _is_offshore_detached(sea[y0], transform, t, d0)
        isl1 = _is_offshore_detached(sea[y1], transform, t, d1)
        if zone == "tanggul_laut_tol" and isl0:
            context = "pulau_2016_ke_tanggul_2026"
        elif zone == "tanggul_laut_tol":
            context = "konstruksi_tanggul_tol"
        elif isl0 and not isl1 and np.isfinite(d1):
            context = "hilang_pulau_lepas_pantai"
        elif isl1 and not isl0 and np.isfinite(d0):
            context = "muncul_pematang_lepas_pantai"
        else:
            context = "pesisir_kontinu"
        nsm = round(d0 - d1, 1) if (np.isfinite(d0) and np.isfinite(d1)) else np.nan
        out.append({**t.drop("geometry"), f"dist_baseline_{y0}_m": d0, f"dist_baseline_{y1}_m": d1,
                    f"flag_{y0}": f0, f"flag_{y1}": f1, "zone": zone,
                    f"offshore_island_{y0}": isl0, f"offshore_island_{y1}": isl1,
                    "change_context": context,
                    # NSM: + = garis pantai maju ke laut (jarak dari baseline lepas pantai mengecil)
                    "distance_m": nsm})
    df = gpd.GeoDataFrame(out, geometry=transects.geometry.values, crs=transects.crs)
    df["rate_m_per_yr"] = (df.distance_m / (y1 - y0)).round(2)  # End Point Rate (asumsi perubahan linier)
    df["direction"] = np.select([df.distance_m > 0, df.distance_m < 0], ["maju ke laut (akresi)", "mundur ke darat"],
                                np.where(df.distance_m == 0, "tidak berubah", "tidak terukur"))
    return df


def transect_summary(df: pd.DataFrame) -> dict:
    d = df.distance_m.dropna()
    return {
        "n_transects": int(len(df)), "n_measured": int(len(d)),
        "n_unmeasured": int(len(df) - len(d)),
        "mean_m": round(float(d.mean()), 1) if len(d) else np.nan,
        "median_m": round(float(d.median()), 1) if len(d) else np.nan,
        "min_m": round(float(d.min()), 1) if len(d) else np.nan,
        "max_m": round(float(d.max()), 1) if len(d) else np.nan,
        "n_retreat": int((d < 0).sum()), "n_advance": int((d > 0).sum()),
        "n_zero": int((d == 0).sum()),
        "mean_retreat_m": round(float(d[d < 0].mean()), 1) if (d < 0).any() else np.nan,
        "mean_advance_m": round(float(d[d > 0].mean()), 1) if (d > 0).any() else np.nan,
        "mean_rate_m_per_yr": round(float(df.rate_m_per_yr.dropna().mean()), 2) if len(d) else np.nan,
    }


def area_change(
    start: np.ndarray,
    end: np.ndarray,
    region_mask: np.ndarray | None = None,
    pixel_size_m: float = C.PIXEL_SIZE_M,
) -> tuple[dict, np.ndarray]:
    """start/end: 0 darat, 1 air, 255 NoData. Kembalikan ringkasan (ha) dan raster kelas perubahan.
    Kelas perubahan: 0 tetap darat, 1 tetap air, 2 darat->air, 3 air->darat, 255 NoData."""
    valid = (start != 255) & (end != 255)
    if region_mask is not None:
        valid &= region_mask
    chg = np.full(start.shape, 255, "uint8")
    chg[valid & (start == 0) & (end == 0)] = 0
    chg[valid & (start == 1) & (end == 1)] = 1
    chg[valid & (start == 0) & (end == 1)] = 2
    chg[valid & (start == 1) & (end == 0)] = 3
    ha = (float(pixel_size_m) ** 2) / 1e4
    s = {"stable_land_ha": (chg == 0).sum() * ha, "stable_water_ha": (chg == 1).sum() * ha,
         "land_to_water_ha": (chg == 2).sum() * ha, "water_to_land_ha": (chg == 3).sum() * ha,
         "valid_area_ha": valid.sum() * ha}
    s["net_land_change_ha"] = s["water_to_land_ha"] - s["land_to_water_ha"]
    return {k: round(float(v), 2) for k, v in s.items()}, chg


def zone_raster_mask(zones: gpd.GeoDataFrame, shape: tuple[int, int], transform) -> np.ndarray:
    """Boolean mask True = piksel di dalam poligon zona tanggul/tol."""
    return ~geometry_mask(zones.geometry, out_shape=shape, transform=transform, invert=False)
