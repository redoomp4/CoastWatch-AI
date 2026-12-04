"""Tahap 7 (jembatan dari Tahap 6): evaluasi threshold Sentinel-2, pembersihan morfologi, dan sea_mask.

Menjaga keluaran mentah Tahap 6 (`*_zero_water.tif`) tetap utuh agar validasi 66/66 tetap lulus.
Menghasilkan mask terbersihkan (`*_clean_water.tif`) dan mask laut terbuka (`*_sea.tif`) pada
grid 10 m (`MNDWI`, `NDWI`) dan grid 20 m native (`MNDWI_20m`) untuk tahun 2016 & 2026.

Penggunaan:
    python -m src.sentinel2_segmentation
"""
from __future__ import annotations

import json

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch
from rasterio.features import geometry_mask
from rasterio.plot import plotting_extent
from rasterio.warp import Resampling, reproject
from scipy import ndimage
from skimage import measure, morphology

from . import config as C
from . import segmentation
from . import sentinel2_config as S2
from . import stage2

NODATA = segmentation.NODATA
METHODS = ("zero", "valley", "otsu")
INDICES = ("MNDWI", "NDWI", "MNDWI_20m")


def clean_water_mask(
    index: np.ndarray,
    threshold: float,
    min_object_pixels: int,
    morph_kernel: int = S2.MORPH_KERNEL,
) -> np.ndarray:
    """Threshold air + opening/closing + pembuangan objek/lubang kecil setara luas Landsat."""
    valid = np.isfinite(index)
    w = np.zeros(index.shape, dtype=bool)
    w[valid] = index[valid] > threshold
    fp = morphology.footprint_rectangle((morph_kernel, morph_kernel))
    k = morph_kernel
    wp = np.pad(w, k, mode="edge")
    wp = ndimage.binary_closing(ndimage.binary_opening(wp, structure=fp), structure=fp)
    w = wp[k:-k, k:-k]
    w = morphology.remove_small_objects(w, max_size=max(0, min_object_pixels - 1))
    w = morphology.remove_small_holes(w, max_size=max(0, min_object_pixels - 1))
    return w & valid


def _coastal_buffer_mask(shape: tuple[int, int], transform, crs, buffer_m: float = 300.0) -> np.ndarray:
    """Mask boolean piksel dalam buffer `buffer_m` dari garis pantai Landsat 2016/2026."""
    geoms = []
    for y in C.YEARS:
        p = C.SHORELINE_DIR / f"shoreline_{y}.geojson"
        if p.exists():
            g = gpd.read_file(p).to_crs(crs)
            geoms.extend(g.geometry.buffer(buffer_m).tolist())
    if not geoms:
        return np.ones(shape, dtype=bool)
    return ~geometry_mask(geoms, out_shape=shape, transform=transform, invert=False)


def _agree_with_landsat(
    s2_mask_arr: np.ndarray,
    s2_profile: dict,
    landsat_mask_path,
    coastal_30m: np.ndarray,
) -> tuple[float, float, int]:
    """Agregasi mask S2 (0/1/255) ke grid 30 m Landsat via rata-rata fraksi air, lalu hitung kesesuaian."""
    with rasterio.open(landsat_mask_path) as ls_ds:
        ls = ls_ds.read(1)
        ls_tr = ls_ds.transform
        ls_crs = ls_ds.crs

    s2_ind = np.where(s2_mask_arr == NODATA, np.nan, (s2_mask_arr == 1).astype("float32"))
    s2_30 = np.full(ls.shape, np.nan, dtype="float32")
    reproject(
        s2_ind,
        s2_30,
        src_transform=s2_profile["transform"],
        src_crs=s2_profile["crs"],
        src_nodata=np.nan,
        dst_transform=ls_tr,
        dst_crs=ls_crs,
        dst_nodata=np.nan,
        resampling=Resampling.average,
    )
    both = np.isfinite(s2_30) & (ls != NODATA)
    s2_cls = s2_30 >= 0.5
    ls_cls = ls == 1
    agree_all = float((s2_cls[both] == ls_cls[both]).mean()) if both.any() else np.nan
    coast_both = both & coastal_30m
    agree_coast = float((s2_cls[coast_both] == ls_cls[coast_both]).mean()) if coast_both.any() else np.nan
    return round(agree_all, 4), round(agree_coast, 4), int(both.sum())


def _write_mask(path, arr: np.ndarray, profile: dict, desc: str, tags: dict) -> None:
    p = profile.copy()
    p.update(driver="GTiff", count=1, dtype="uint8", nodata=NODATA, compress="deflate", tiled=True,
             blockxsize=256, blockysize=256)
    with rasterio.open(path, "w", **p) as dst:
        dst.write(arr.astype("uint8"), 1)
        dst.set_band_description(1, desc)
        dst.update_tags(classes="0=daratan,1=perairan,255=NoData", **{k: str(v) for k, v in tags.items()})


def load_s2_mask(year: int, index: str = "MNDWI", method: str = "zero", kind: str = "sea"):
    path = S2.S2_MASKS_DIR / f"s2_{year}_{index}_{method}_{kind}.tif"
    with rasterio.open(path) as src:
        return src.read(1), src.profile


def _connectivity_stats(water: np.ndarray, sea: np.ndarray) -> dict:
    lab = measure.label(water, connectivity=2)
    sizes = np.bincount(lab.ravel())
    sizes[0] = 0
    nonzero = np.sort(sizes[sizes > 0])[::-1]
    sea_px = int(sea.sum())
    water_px = int(water.sum())
    return {
        "n_water_components": int(len(nonzero)),
        "largest_component_frac_of_water": round(float(sea_px / water_px), 4) if water_px else 0.0,
        "second_component_px": int(nonzero[1]) if len(nonzero) > 1 else 0,
    }


def _plot_threshold_figure(years=S2.YEARS):
    fig, axs = plt.subplots(2, 4, figsize=(16, 8.2))
    cmap_cls = ListedColormap(["#c9a96e", "#2b7bba"])
    cmap_diff = ListedColormap(["#d73027", "#2b7bba", "#fdae61"])  # 0=only zero land, 1=same, etc.

    for r_idx, y in enumerate(years):
        m_raw, prof = load_s2_mask(y, "MNDWI", "zero", "water")
        m_clean, _ = load_s2_mask(y, "MNDWI", "zero", "clean_water")
        m_sea, _ = load_s2_mask(y, "MNDWI", "zero", "sea")
        m_otsu, _ = load_s2_mask(y, "MNDWI", "otsu", "sea")
        t = prof["transform"]
        ext = [t.c, t.c + t.a * prof["width"], t.f + t.e * prof["height"], t.f]

        # Panel 1: MNDWI > 0 mentah vs bersih (tampilkan clean_water & soroti noise yang dibuang)
        panels = [
            (m_raw, f"S2 {y}: MNDWI > 0 Mentah\n(tanpa morfologi)"),
            (m_clean, f"S2 {y}: MNDWI > 0 + Morfologi\n(kernel 3x3, min {S2.MIN_OBJECT_PIXELS_10M} px = 0,9 ha)"),
            (m_sea, f"S2 {y}: Mask Laut Terbuka (sea_mask)\n(tambak terputus dipisahkan)"),
            (m_otsu, f"S2 {y}: Pembanding Otsu sea_mask\n(tertarik ke mode air -> laut barat terpotong)"),
        ]
        for c_idx, (arr, title) in enumerate(panels):
            disp = arr.astype(float)
            disp[disp == NODATA] = np.nan
            cm = cmap_cls.copy()
            cm.set_bad("0.88")
            axs[r_idx, c_idx].imshow(disp, cmap=cm, vmin=0, vmax=1, extent=ext, interpolation="nearest")
            axs[r_idx, c_idx].set_title(title, fontsize=9)
            axs[r_idx, c_idx].set_xticks([])
            axs[r_idx, c_idx].set_yticks([])

        # Tambah pembeda tambak terputus pada panel sea_mask
        inland_pond = (m_clean == 1) & (m_sea == 0)
        if inland_pond.any():
            overlay = np.where(inland_pond, 1.0, np.nan)
            axs[r_idx, 2].imshow(overlay, cmap=ListedColormap(["#f59e0b"]), extent=ext, interpolation="nearest")

    handles = [
        Patch(color="#c9a96e", label="Daratan (0)"),
        Patch(color="#2b7bba", label="Perairan / Laut (1)"),
        Patch(color="#f59e0b", label="Perairan non-laut / tambak terputus (panel 3)"),
        Patch(color="0.88", label="NoData / awan / cirrus (255)"),
    ]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.045), ncol=4, fontsize=8.5, frameon=True)
    fig.suptitle(
        "Evaluasi Thresholding, Morfologi, dan Mask Laut Sentinel-2 L2A (2016 vs 2026) — Grid 10 m (MNDWI ef. 20 m)",
        fontsize=11,
        fontweight="bold",
        y=0.98,
    )
    fig.text(
        0.01,
        0.01,
        f"Sumber: {S2.S2_ATTRIBUTION}. CRS {S2.TARGET_CRS}. Catatan: MNDWI > 0 ditetapkan sebagai metode utama.",
        fontsize=7.5,
        color="0.35",
    )
    fig.tight_layout(rect=(0, 0.10, 1, 0.94))
    out_fig = S2.S2_FIGURES_DIR / "s2_07_threshold_morphology_sea.png"
    fig.savefig(out_fig, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out_fig


def run(years=S2.YEARS) -> tuple[pd.DataFrame, dict]:
    S2.ensure_s2_dirs()

    # Siapkan buffer pantai 300 m pada grid Landsat 30 m untuk evaluasi lintas sensor di zona pesisir
    with rasterio.open(C.MASKS_DIR / f"landsat_{years[0]}_MNDWI_zero_sea.tif") as ls_ref:
        coastal_30m = _coastal_buffer_mask(ls_ref.shape, ls_ref.transform, ls_ref.crs, buffer_m=300.0)

    # Pre-load common valid mask 2016 & 2026 (10 m & 20 m) untuk perbandingan luas bebas bias awan
    common_valid_10m = None
    common_valid_20m = None
    for y in years:
        with rasterio.open(S2.valid_mask_10m_path(y)) as s10:
            v10 = s10.read(1).astype(bool)
            common_valid_10m = v10 if common_valid_10m is None else (common_valid_10m & v10)
        with rasterio.open(S2.S2_PREPROCESSED_DIR / f"s2_{y}_valid_mask_20m.tif") as s20:
            v20 = s20.read(1).astype(bool)
            common_valid_20m = v20 if common_valid_20m is None else (common_valid_20m & v20)

    rows = []
    for y in years:
        for idx_name in INDICES:
            idx_path = S2.S2_INDICES_DIR / f"s2_{y}_{idx_name}.tif"
            with rasterio.open(idx_path) as src:
                idx = src.read(1)
                prof = src.profile
            valid = np.isfinite(idx)
            px_m = abs(prof["transform"].a)
            px_ha = (px_m ** 2) / 1e4
            min_obj = S2.MIN_OBJECT_PIXELS_20M if idx_name == "MNDWI_20m" else S2.MIN_OBJECT_PIXELS_10M
            c_valid = common_valid_20m if idx_name == "MNDWI_20m" else common_valid_10m

            thresholds = {
                "zero": 0.0,
                "valley": float(stage2.histogram_valley(idx)),
                "otsu": float(segmentation.otsu_threshold(idx)),
            }

            ls_idx = "NDWI" if idx_name == "NDWI" else "MNDWI"
            for method, thr in thresholds.items():
                w = clean_water_mask(idx, thr, min_object_pixels=min_obj, morph_kernel=S2.MORPH_KERNEL)
                sea = segmentation.sea_mask(w)
                c_stats = _connectivity_stats(w, sea)

                w_raster = segmentation.to_class_raster(w, valid)
                sea_raster = segmentation.to_class_raster(sea, valid)

                tags_base = {
                    "year": y,
                    "index": idx_name,
                    "method": method,
                    "threshold": round(thr, 6),
                    "morph_kernel": S2.MORPH_KERNEL,
                    "min_object_pixels": min_obj,
                }
                _write_mask(
                    S2.S2_MASKS_DIR / f"s2_{y}_{idx_name}_{method}_clean_water.tif",
                    w_raster,
                    prof,
                    f"S2 {idx_name} > {thr:.4f} ({method}) clean water",
                    tags_base,
                )
                _write_mask(
                    S2.S2_MASKS_DIR / f"s2_{y}_{idx_name}_{method}_sea.tif",
                    sea_raster,
                    prof,
                    f"S2 laut terbuka {idx_name} {method}",
                    tags_base,
                )

                # Kesesuaian lintas sensor terhadap Landsat 30 m (bandingkan metode setara bila ada, dan vs Landsat primary MNDWI_zero)
                ls_method = "otsu" if method == "otsu" else "zero"
                agr_w_all, agr_w_coast, n_common_30 = _agree_with_landsat(
                    w_raster, prof, C.MASKS_DIR / f"landsat_{y}_{ls_idx}_{ls_method}_water.tif", coastal_30m
                )
                agr_s_all, agr_s_coast, _ = _agree_with_landsat(
                    sea_raster, prof, C.MASKS_DIR / f"landsat_{y}_{ls_idx}_{ls_method}_sea.tif", coastal_30m
                )
                agr_vs_ls_prim_all, agr_vs_ls_prim_coast, _ = _agree_with_landsat(
                    sea_raster, prof, C.MASKS_DIR / f"landsat_{y}_MNDWI_zero_sea.tif", coastal_30m
                )

                rows.append({
                    "year": y,
                    "index": idx_name,
                    "pixel_size_m": int(px_m),
                    "method": method,
                    "threshold": round(thr, 6),
                    "min_object_pixels": min_obj,
                    "valid_pixels": int(valid.sum()),
                    "water_pixels": int(w.sum()),
                    "water_ha": round(float(w.sum() * px_ha), 2),
                    "sea_pixels": int(sea.sum()),
                    "sea_ha": round(float(sea.sum() * px_ha), 2),
                    "non_sea_water_ha": round(float((w & ~sea).sum() * px_ha), 2),
                    "common_valid_px": int(c_valid.sum()),
                    "common_water_ha": round(float((w & c_valid).sum() * px_ha), 2),
                    "common_sea_ha": round(float((sea & c_valid).sum() * px_ha), 2),
                    "common_land_ha": round(float((~w & c_valid).sum() * px_ha), 2),
                    "common_30m_px": n_common_30,
                    "agree_landsat_same_water_all": agr_w_all,
                    "agree_landsat_same_water_coast300m": agr_w_coast,
                    "agree_landsat_same_sea_all": agr_s_all,
                    "agree_landsat_same_sea_coast300m": agr_s_coast,
                    "agree_landsat_primary_sea_all": agr_vs_ls_prim_all,
                    "agree_landsat_primary_sea_coast300m": agr_vs_ls_prim_coast,
                    **c_stats,
                })

    df = pd.DataFrame(rows)
    df.to_csv(S2.S2_METRICS_DIR / "s2_segmentation_thresholds.csv", index=False)

    # Ringkasan evaluasi penetapan threshold final Sentinel-2
    mndwi_rows = df[df["index"] == "MNDWI"].copy()
    method_eval = {}
    for m in METHODS:
        sub = mndwi_rows[mndwi_rows["method"] == m].set_index("year")
        t16, t26 = float(sub.loc[years[0], "threshold"]), float(sub.loc[years[1], "threshold"])
        method_eval[m] = {
            "threshold_2016": t16,
            "threshold_2026": t26,
            "interannual_threshold_drift": round(abs(t26 - t16), 6),
            "common_sea_ha_2016": float(sub.loc[years[0], "common_sea_ha"]),
            "common_sea_ha_2026": float(sub.loc[years[1], "common_sea_ha"]),
            "common_land_ha_2016": float(sub.loc[years[0], "common_land_ha"]),
            "common_land_ha_2026": float(sub.loc[years[1], "common_land_ha"]),
            "agree_landsat_same_water_all_2016": float(sub.loc[years[0], "agree_landsat_same_water_all"]),
            "agree_landsat_same_water_all_2026": float(sub.loc[years[1], "agree_landsat_same_water_all"]),
            "agree_landsat_same_water_coast300m_2016": float(sub.loc[years[0], "agree_landsat_same_water_coast300m"]),
            "agree_landsat_same_water_coast300m_2026": float(sub.loc[years[1], "agree_landsat_same_water_coast300m"]),
            "agree_landsat_primary_sea_coast300m_2016": float(sub.loc[years[0], "agree_landsat_primary_sea_coast300m"]),
            "agree_landsat_primary_sea_coast300m_2026": float(sub.loc[years[1], "agree_landsat_primary_sea_coast300m"]),
            "largest_component_frac_2016": float(sub.loc[years[0], "largest_component_frac_of_water"]),
            "largest_component_frac_2026": float(sub.loc[years[1], "largest_component_frac_of_water"]),
        }

    evaluation = {
        "primary_index": "MNDWI",
        "primary_method": "zero",
        "primary_threshold": 0.0,
        "morph_kernel": S2.MORPH_KERNEL,
        "min_object_pixels_10m": S2.MIN_OBJECT_PIXELS_10M,
        "min_object_pixels_20m": S2.MIN_OBJECT_PIXELS_20M,
        "decision_rationale": (
            "Ambang tetap MNDWI > 0 (Xu, 2006) ditetapkan sebagai metode utama Sentinel-2 karena: "
            "(1) tidak bergeser antar-tahun akibat perbedaan kekeruhan air (drift=0,0 vs Otsu +0,0677 "
            "dan valley +0,240), (2) ketidakseimbangan kelas air ~87-88% menarik Otsu ke mode air "
            "(0,2359 pada 2016; 0,3036 pada 2026) sehingga memotong perairan pantai dangkal/keruh, "
            "(3) menjaga definisi fisik identik dengan baseline Landsat (MNDWI > 0) dengan kesesuaian "
            "sea_mask zona pantai 300 m sangat tinggi, dan (4) area-matched morphology (90 px @ 10 m = 0,90 ha) "
            "+ sea_mask menjaga laut Jawa sebagai 1 komponen kontinu meski ada cirrus lepas pantai 2016."
        ),
        "method_comparison_MNDWI_10m": method_eval,
        "outputs_preserved": "s2_{year}_{index}_zero_water.tif Tahap 6 tidak disentuh.",
    }
    (S2.S2_METRICS_DIR / "s2_threshold_evaluation.json").write_text(
        json.dumps(evaluation, indent=2), encoding="utf-8"
    )
    fig_path = _plot_threshold_figure(years)
    evaluation["figure"] = fig_path.as_posix()
    return df, evaluation


if __name__ == "__main__":
    pd.set_option("display.width", 220)
    df, ev = run()
    print(df[["year", "index", "method", "threshold", "common_water_ha", "common_sea_ha",
              "agree_landsat_primary_sea_all", "agree_landsat_primary_sea_coast300m",
              "largest_component_frac_of_water"]].to_string(index=False))
    print("\nKeputusan utama:", ev["primary_index"], ev["primary_method"], ev["primary_threshold"])
