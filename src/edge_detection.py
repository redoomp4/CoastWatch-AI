"""Tahap 7: ekstraksi kontur garis pantai Sentinel-2 & deteksi tepi citra (Sobel, Canny, Morfologi).

Diterapkan seragam pada Landsat 8 (30 m) dan Sentinel-2 (grid 10 m, MNDWI ef. 20 m)
untuk tahun 2016 dan 2026 dengan penanganan aman NoData/awan agar batas NoData
tidak pernah menghasilkan tepi palsu.

Penggunaan:
    python -m src.edge_detection
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from scipy import ndimage
from shapely.geometry import Point
from skimage import feature, morphology
from skimage.filters import threshold_otsu

from . import config as C
from . import sentinel2_config as S2
from . import shoreline

NODATA_U8 = 255
EDGES_DIR = C.OUTPUTS_DIR / "edges"


def prepare_valid_interior(
    mndwi: np.ndarray,
    sea_class: np.ndarray,
    radius_px: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Isi piksel invalid dengan nilai valid terdekat (nearest EDT) agar filter spasial bebas loncatan NaN,
    lalu erosi mask valid sejauh `radius_px` dari batas NoData dan tepi raster."""
    valid = np.isfinite(mndwi) & (sea_class != NODATA_U8)
    filled = mndwi.astype("float32", copy=True)
    if (~valid).any() and valid.any():
        _, idx = ndimage.distance_transform_edt(~valid, return_indices=True)
        filled = filled[idx[0], idx[1]]
    elif not valid.any():
        filled = np.zeros_like(filled)

    k = 2 * radius_px + 1
    interior = ndimage.binary_erosion(
        valid,
        structure=np.ones((k, k), dtype=bool),
        border_value=0,
    )
    return filled, interior


def sobel_edges(mndwi: np.ndarray, sea_class: np.ndarray) -> tuple[np.ndarray, np.ndarray, float, np.ndarray]:
    """Operator gradien Sobel pada MNDWI kontinu: kembalikan (mag_float32, bin_uint8, otsu_thr, interior)."""
    filled, interior = prepare_valid_interior(mndwi, sea_class, radius_px=1)
    gx = ndimage.sobel(filled, axis=1, mode="nearest") / 8.0
    gy = ndimage.sobel(filled, axis=0, mode="nearest") / 8.0
    mag = np.hypot(gx, gy).astype("float32")
    mag[~interior] = np.nan

    vals = mag[interior & (mag > 0.02)]
    thr = float(threshold_otsu(vals, nbins=256)) if vals.size >= 10 else 0.05
    raw_bin = np.zeros(mndwi.shape, dtype=bool)
    raw_bin[interior] = mag[interior] >= thr
    thinned = morphology.thin(raw_bin) & interior

    out_bin = np.full(mndwi.shape, NODATA_U8, dtype="uint8")
    out_bin[interior] = thinned[interior].astype("uint8")
    return mag, out_bin, thr, interior


def canny_edges(
    mndwi: np.ndarray,
    sea_class: np.ndarray,
    sigma: float,
    low_threshold: float = 0.08,
    high_threshold: float = 0.20,
) -> tuple[np.ndarray, np.ndarray]:
    """Deteksi tepi Canny pada MNDWI kontinu terskala [0, 1] dengan mask interior aman NoData."""
    radius = int(np.ceil(3.0 * sigma)) + 1
    filled, interior = prepare_valid_interior(mndwi, sea_class, radius_px=radius)
    img01 = np.clip((filled + 1.0) * 0.5, 0.0, 1.0).astype("float64")
    edges = feature.canny(
        img01,
        sigma=sigma,
        low_threshold=low_threshold,
        high_threshold=high_threshold,
        mask=interior,
    )
    edges &= interior
    out = np.full(mndwi.shape, NODATA_U8, dtype="uint8")
    out[interior] = edges[interior].astype("uint8")
    return out, interior


def morphological_boundary(sea_class: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Batas piksel diskret antara laut terbuka (1) dan daratan valid (0) di sisi darat (4-tetangga)."""
    valid = sea_class != NODATA_U8
    interior = ndimage.binary_erosion(valid, structure=np.ones((3, 3), dtype=bool), border_value=0)
    sea = sea_class == 1
    dil4 = ndimage.binary_dilation(sea, structure=ndimage.generate_binary_structure(2, 1))
    edge = (~sea) & dil4 & interior
    out = np.full(sea_class.shape, NODATA_U8, dtype="uint8")
    out[interior] = edge[interior].astype("uint8")
    return out, interior


def evaluate_edges(
    edge_arr: np.ndarray,
    ref_shore_arr: np.ndarray,
    pixel_size_m: float,
) -> dict:
    """Evaluasi kedekatan tepi terdeteksi terhadap batas laut-daratan referensi dalam meter."""
    eval_mask = (edge_arr != NODATA_U8) & (ref_shore_arr != NODATA_U8)
    e_bin = (edge_arr == 1) & eval_mask
    r_bin = (ref_shore_arr == 1) & eval_mask
    n_e = int(e_bin.sum())
    n_r = int(r_bin.sum())
    if n_e == 0 or n_r == 0:
        return {
            "edge_pixels": n_e,
            "ref_shore_pixels": n_r,
            "shore_to_edge_mean_m": np.nan,
            "shore_to_edge_median_m": np.nan,
            "shore_to_edge_p90_m": np.nan,
            "shore_recall_tol1px": 0.0,
            "shore_recall_tol2px": 0.0,
            "edge_precision_tol2px": 0.0,
        }
    dist_to_edge = ndimage.distance_transform_edt(~e_bin, sampling=pixel_size_m)
    dist_to_ref = ndimage.distance_transform_edt(~r_bin, sampling=pixel_size_m)
    d_sr = dist_to_edge[r_bin]
    d_er = dist_to_ref[e_bin]
    return {
        "edge_pixels": n_e,
        "ref_shore_pixels": n_r,
        "shore_to_edge_mean_m": round(float(d_sr.mean()), 2),
        "shore_to_edge_median_m": round(float(np.median(d_sr)), 2),
        "shore_to_edge_p90_m": round(float(np.percentile(d_sr, 90)), 2),
        "shore_recall_tol1px": round(float((d_sr <= 1.5 * pixel_size_m).mean()), 4),
        "shore_recall_tol2px": round(float((d_sr <= 2.5 * pixel_size_m).mean()), 4),
        "edge_precision_tol2px": round(float((d_er <= 2.5 * pixel_size_m).mean()), 4),
    }


def _write_raster(path, arr: np.ndarray, profile: dict, dtype: str, nodata, desc: str, tags: dict) -> None:
    p = profile.copy()
    p.update(driver="GTiff", count=1, dtype=dtype, nodata=nodata, compress="deflate", tiled=True,
             blockxsize=256, blockysize=256)
    with rasterio.open(path, "w", **p) as dst:
        dst.write(arr.astype(dtype), 1)
        dst.set_band_description(1, desc)
        dst.update_tags(**{k: str(v) for k, v in tags.items()})


def extract_s2_shorelines(years=S2.YEARS) -> dict[int, gpd.GeoDataFrame]:
    """Ekstrak kontur garis pantai Sentinel-2 (utama MNDWI > 0 + sensitivitas NDWI 10 m & MNDWI 20 m)."""
    S2.ensure_s2_dirs()
    primary_shores = {}
    configs = [
        ("MNDWI", "zero", lambda y: S2.S2_SHORELINE_DIR / f"s2_shoreline_{y}.geojson"),
        ("NDWI", "zero", lambda y: S2.S2_SHORELINE_DIR / f"s2_shoreline_{y}_NDWI_10m.geojson"),
        ("MNDWI_20m", "zero", lambda y: S2.S2_SHORELINE_DIR / f"s2_shoreline_{y}_MNDWI_20m.geojson"),
    ]
    for y in years:
        for idx_name, method, out_fn in configs:
            sea_path = S2.S2_MASKS_DIR / f"s2_{y}_{idx_name}_{method}_sea.tif"
            with rasterio.open(sea_path) as src:
                sea_class = src.read(1)
                tr, crs = src.transform, src.crs
            gdf = shoreline.extract_shoreline(sea_class, tr, crs, y)
            gdf["sensor"] = "sentinel2"
            gdf["index"] = idx_name
            gdf["is_closed"] = [
                bool(len(g.coords) >= 4 and np.allclose(g.coords[0], g.coords[-1]))
                for g in gdf.geometry
            ]
            out_path = out_fn(y)
            gdf.to_file(out_path, driver="GeoJSON")
            if idx_name == "MNDWI":
                primary_shores[y] = gdf
    return primary_shores


def _sample_contour_points(gdf: gpd.GeoDataFrame, step_m: float = 10.0) -> list[Point]:
    pts: list[Point] = []
    for geom in gdf.geometry:
        n = max(2, int(np.ceil(geom.length / step_m)) + 1)
        for d in np.linspace(0.0, geom.length, n):
            pts.append(geom.interpolate(d))
    return pts


def _is_valid_near(pt: Point, valid_arr: np.ndarray, tr, tol_px: int = 1) -> bool:
    c = int((pt.x - tr.c) / tr.a)
    r = int((pt.y - tr.f) / tr.e)
    H, W = valid_arr.shape
    r0, r1 = max(0, r - tol_px), min(H, r + tol_px + 1)
    c0, c1 = max(0, c - tol_px), min(W, c + tol_px + 1)
    if r0 >= r1 or c0 >= c1:
        return False
    return bool(valid_arr[r0:r1, c0:c1].all())


def compare_shoreline_contours(years=S2.YEARS) -> pd.DataFrame:
    """Bandingkan geometri kontur garis pantai Landsat (30 m) vs Sentinel-2 (grid 10 m / ef. 20 m)."""
    rows = []
    for y in years:
        ls_gdf = gpd.read_file(C.SHORELINE_DIR / f"shoreline_{y}.geojson")
        s2_gdf = gpd.read_file(S2.S2_SHORELINE_DIR / f"s2_shoreline_{y}.geojson")
        s2_ndwi_gdf = gpd.read_file(S2.S2_SHORELINE_DIR / f"s2_shoreline_{y}_NDWI_10m.geojson")
        s2_20_gdf = gpd.read_file(S2.S2_SHORELINE_DIR / f"s2_shoreline_{y}_MNDWI_20m.geojson")

        with rasterio.open(C.MASKS_DIR / f"landsat_{y}_MNDWI_zero_sea.tif") as lsrc:
            ls_valid = lsrc.read(1) != NODATA_U8
            ls_tr = lsrc.transform
        with rasterio.open(S2.S2_MASKS_DIR / f"s2_{y}_MNDWI_zero_sea.tif") as ssrc:
            s2_valid = ssrc.read(1) != NODATA_U8
            s2_tr = ssrc.transform

        ls_union = ls_gdf.geometry.union_all()
        s2_union = s2_gdf.geometry.union_all()

        # Sampel per 10 m pada segmen yang valid di kedua sensor agar celah awan tidak membiaskan jarak
        s2_pts = _sample_contour_points(s2_gdf, step_m=10.0)
        d_s2_to_ls = [
            pt.distance(ls_union)
            for pt in s2_pts
            if _is_valid_near(pt, ls_valid, ls_tr, tol_px=1) and _is_valid_near(pt, s2_valid, s2_tr, tol_px=1)
        ]
        ls_pts = _sample_contour_points(ls_gdf, step_m=10.0)
        d_ls_to_s2 = [
            pt.distance(s2_union)
            for pt in ls_pts
            if _is_valid_near(pt, ls_valid, ls_tr, tol_px=1) and _is_valid_near(pt, s2_valid, s2_tr, tol_px=1)
        ]
        d_s2_arr = np.asarray(d_s2_to_ls, dtype=float)
        d_ls_arr = np.asarray(d_ls_to_s2, dtype=float)
        sym_arr = np.concatenate([d_s2_arr, d_ls_arr]) if (d_s2_arr.size and d_ls_arr.size) else np.array([np.nan])

        for label, gdf, px_m, ref_comp in [
            ("landsat_MNDWI_30m", ls_gdf, 30, False),
            ("sentinel2_MNDWI_10m_eff20m", s2_gdf, 10, True),
            ("sentinel2_NDWI_10m", s2_ndwi_gdf, 10, False),
            ("sentinel2_MNDWI_20m_native", s2_20_gdf, 20, False),
        ]:
            closed_cnt = sum(
                1 for g in gdf.geometry if len(g.coords) >= 4 and np.allclose(g.coords[0], g.coords[-1])
            )
            row = {
                "year": y,
                "product": label,
                "grid_px_m": px_m,
                "n_segments": int(len(gdf)),
                "n_closed_rings": int(closed_cnt),
                "n_open_segments": int(len(gdf) - closed_cnt),
                "total_length_m": round(float(gdf.geometry.length.sum()), 1),
                "max_segment_m": round(float(gdf.geometry.length.max()), 1) if len(gdf) else 0.0,
                "min_segment_m": round(float(gdf.geometry.length.min()), 1) if len(gdf) else 0.0,
            }
            if ref_comp:
                row.update({
                    "s2_to_ls_samples": int(d_s2_arr.size),
                    "s2_to_ls_mean_m": round(float(d_s2_arr.mean()), 2),
                    "s2_to_ls_median_m": round(float(np.median(d_s2_arr)), 2),
                    "s2_to_ls_p90_m": round(float(np.percentile(d_s2_arr, 90)), 2),
                    "ls_to_s2_median_m": round(float(np.median(d_ls_arr)), 2),
                    "symmetric_mean_m": round(float(sym_arr.mean()), 2),
                    "symmetric_median_m": round(float(np.median(sym_arr)), 2),
                    "symmetric_rmse_m": round(float(np.sqrt(np.mean(sym_arr ** 2))), 2),
                })
            rows.append(row)

    out_df = pd.DataFrame(rows)
    out_df.to_csv(C.METRICS_DIR / "shoreline_contour_comparison.csv", index=False)
    return out_df


def run(years=S2.YEARS) -> tuple[pd.DataFrame, pd.DataFrame]:
    EDGES_DIR.mkdir(parents=True, exist_ok=True)
    C.METRICS_DIR.mkdir(parents=True, exist_ok=True)

    extract_s2_shorelines(years)
    contour_cmp = compare_shoreline_contours(years)

    edge_rows = []
    specs = [
        ("landsat", "landsat", 30.0, 1.0, C.INDICES_DIR, C.MASKS_DIR),
        ("sentinel2", "s2", 10.0, 1.5, S2.S2_INDICES_DIR, S2.S2_MASKS_DIR),
    ]
    for sensor_name, prefix, px_m, sigma, idx_dir, mask_dir in specs:
        for y in years:
            with rasterio.open(idx_dir / f"{prefix}_{y}_MNDWI.tif") as isrc:
                mndwi = isrc.read(1)
                prof = isrc.profile
            with rasterio.open(mask_dir / f"{prefix}_{y}_MNDWI_zero_sea.tif") as msrc:
                sea_class = msrc.read(1)

            sobel_mag, sobel_bin, sobel_thr, sobel_int = sobel_edges(mndwi, sea_class)
            canny_bin, canny_int = canny_edges(mndwi, sea_class, sigma=sigma)
            morph_bin, morph_int = morphological_boundary(sea_class)

            base_tags = {"sensor": sensor_name, "year": y, "source_index": "MNDWI", "pixel_size_m": px_m}
            _write_raster(
                EDGES_DIR / f"{prefix}_{y}_sobel_mag.tif",
                sobel_mag,
                prof,
                "float32",
                np.nan,
                f"Sobel gradient magnitude MNDWI ({sensor_name} {y})",
                {**base_tags, "operator": "sobel_magnitude"},
            )
            _write_raster(
                EDGES_DIR / f"{prefix}_{y}_sobel_bin.tif",
                sobel_bin,
                prof,
                "uint8",
                NODATA_U8,
                f"Sobel thinned edges MNDWI ({sensor_name} {y})",
                {**base_tags, "operator": "sobel_otsu_thin", "otsu_grad_thr": round(sobel_thr, 4)},
            )
            _write_raster(
                EDGES_DIR / f"{prefix}_{y}_canny.tif",
                canny_bin,
                prof,
                "uint8",
                NODATA_U8,
                f"Canny edges MNDWI sigma={sigma} ({sensor_name} {y})",
                {**base_tags, "operator": "canny", "sigma": sigma, "low": 0.08, "high": 0.20},
            )
            _write_raster(
                EDGES_DIR / f"{prefix}_{y}_morph_edge.tif",
                morph_bin,
                prof,
                "uint8",
                NODATA_U8,
                f"Morphological outer sea-land boundary ({sensor_name} {y})",
                {**base_tags, "operator": "morph_4conn_sea_boundary"},
            )

            for op_name, arr, param_str in [
                ("sobel_otsu_thin", sobel_bin, f"otsu_grad={sobel_thr:.4f}"),
                ("canny", canny_bin, f"sigma={sigma},low=0.08,high=0.20"),
                ("morph_sea_boundary", morph_bin, "4-conn sea-land interface"),
            ]:
                ev = evaluate_edges(arr, morph_bin, px_m)
                edge_rows.append({
                    "sensor": sensor_name,
                    "year": y,
                    "pixel_size_m": int(px_m),
                    "operator": op_name,
                    "parameters": param_str,
                    **ev,
                })

    edge_df = pd.DataFrame(edge_rows)
    edge_df.to_csv(C.METRICS_DIR / "edge_detection_evaluation.csv", index=False)
    return contour_cmp, edge_df


if __name__ == "__main__":
    pd.set_option("display.width", 220)
    cc, ed = run()
    print("=== PERBANDINGAN KONTUR GARIS PANTAI ===")
    print(cc.to_string(index=False))
    print("\n=== EVALUASI DETEKSI TEPI ===")
    print(ed.to_string(index=False))
