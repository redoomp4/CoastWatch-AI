"""Tahap 8 CoastWatch AI: pengukuran transek Sentinel-2, perubahan luas, & evaluasi lintas sensor.

Menjaga keluaran Landsat Tahap 1-5 dan mask Tahap 6 tetap utuh. Menghasilkan:
- Transek Sentinel-2 (2016-2026) & sensitivitas (strict vs cirrus lepas pantai, 20m, NDWI 10m)
- Perubahan luas daratan/perairan Sentinel-2 (clean_water & sea)
- Perbandingan 4-way valid-bersama Landsat 8 vs Sentinel-2 (luas & transek berpasangan)
- Anggaran ketidakpastian (diskretisasi piksel, selisih tanggal akuisisi, konteks pasut BIG sema)
- 4 figur analisis di outputs/figures/stage8/
- Pemeriksaan validasi otomatis di outputs/metrics/stage8_validation_checks.csv & stage8_summary.json

Penggunaan:
    python -m src.stage8
"""
from __future__ import annotations

import inspect
import json
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from matplotlib.colors import ListedColormap
from matplotlib.image import imread
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from rasterio.plot import plotting_extent
from rasterio.warp import Resampling, reproject
from shapely.geometry import Point

from . import config as C
from . import measurement
from . import sentinel2_config as S2
from . import sentinel2_figures as F_S2
from . import sentinel2_segmentation as S2SEG

FIG8_DIR = C.FIGURES_DIR / "stage8"
DUAL_ATTRIBUTION = f"{C.ATTRIBUTION}; {S2.S2_ATTRIBUTION}. CRS {C.TARGET_CRS}."


def s2_first_shoreline_distance(
    shore_union,
    sea_class: np.ndarray,
    transform,
    t,
    nearshore_clear_m: float = 500.0,
    step: float = 5.0,
) -> tuple[float, str, float]:
    """Ukur jarak perpotongan pertama transek dengan kontur garis pantai Sentinel-2.

    Menolak piksel NoData atau daratan di zona dekat pantai (`< nearshore_clear_m` di depan kontur),
    sekaligus menerima cirrus jauh di laut lepas (> 500 m di luar garis pantai) — termasuk komponen
    air terisolasi atau halo cirrus di dalam cincin awan lepas pantai — selama koridor laut
    `nearshore_clear_m` tepat di depan pantai bersih 100% (`sea_class == 1`).
    """
    bp = Point(t.base_x, t.base_y)
    pts = measurement._extract_intersection_points(t.geometry.intersection(shore_union))
    vec_dist = min((bp.distance(pt) for pt in pts), default=np.nan)
    v0 = measurement._sample_class(sea_class, transform, t.base_x, t.base_y)

    if not np.isfinite(vec_dist):
        for d in np.arange(0.0, float(C.TRANSECT_LENGTH_M), step):
            v = measurement._sample_class(sea_class, transform, t.base_x + t.lx * d, t.base_y + t.ly * d)
            if v == 255:
                return np.nan, "nodata/di luar AOI", float(d)
        return np.nan, "tidak ada daratan", np.nan

    px_tol = max(5.0, 0.5 * abs(float(transform.a)))
    seaward_end = max(0.0, float(vec_dist) - px_tol)
    ds = np.arange(0.0, seaward_end + 1e-6, step) if seaward_end >= 0 else np.array([0.0])
    vals = np.array([measurement._sample_class(sea_class, transform, t.base_x + t.lx * d, t.base_y + t.ly * d) for d in ds])

    strict_end = max(0.0, float(vec_dist) - 15.0)
    ds_strict = np.arange(0.0, strict_end + 1e-6, step)
    vals_strict = np.array([measurement._sample_class(sea_class, transform, t.base_x + t.lx * d, t.base_y + t.ly * d) for d in ds_strict])

    nd_idx = np.flatnonzero(vals == 255)
    first_nd_dist = float(ds[nd_idx[0]]) if len(nd_idx) else np.nan
    if v0 == 1 and len(nd_idx) == 0 and not np.any(vals_strict == 0):
        return round(float(vec_dist), 1), "ok", np.nan

    near_start = max(0.0, float(vec_dist) - float(nearshore_clear_m))
    near_end = max(0.0, float(vec_dist) - px_tol)
    if near_end > near_start:
        ds_near = np.arange(near_start, near_end + 1e-6, step)
        vals_near = np.array([measurement._sample_class(sea_class, transform, t.base_x + t.lx * d, t.base_y + t.ly * d) for d in ds_near])
    else:
        vals_near = np.array([v0])

    off_mask = ds < near_start
    has_offshore_cirrus = bool(np.any(vals[off_mask] == 255)) if off_mask.any() else False
    if has_offshore_cirrus and len(vals_near) > 0 and bool(np.all(vals_near == 1)):
        return round(float(vec_dist), 1), "ok_cirrus_lepas_pantai", first_nd_dist

    if len(vals_near) and np.any(vals_near == 255):
        return np.nan, "nodata_dekat_pantai", first_nd_dist
    if np.any(vals_strict == 0):
        return np.nan, "baseline bukan di laut", np.nan
    if np.isfinite(first_nd_dist):
        return np.nan, "nodata_dekat_pantai", first_nd_dist
    return np.nan, "baseline bukan di laut", np.nan


def _measure_s2_transects_variant(
    transects: gpd.GeoDataFrame,
    zones: gpd.GeoDataFrame,
    mask_paths: dict[int, Path],
    shore_paths: dict[int, Path],
    years: list[int] = S2.YEARS,
) -> gpd.GeoDataFrame:
    y0, y1 = years[0], years[-1]
    sea_arr, shores, tfms = {}, {}, {}
    for y in (y0, y1):
        with rasterio.open(mask_paths[y]) as src:
            sea_arr[y] = src.read(1)
            tfms[y] = src.transform
        shores[y] = gpd.read_file(shore_paths[y]).to_crs(transects.crs)

    sh_u = {y: shores[y].geometry.union_all() for y in (y0, y1)}
    rows = []
    for _, t in transects.iterrows():
        d0, f0, nd0 = s2_first_shoreline_distance(sh_u[y0], sea_arr[y0], tfms[y0], t)
        d1, f1, nd1 = s2_first_shoreline_distance(sh_u[y1], sea_arr[y1], tfms[y1], t)
        zone = measurement._assign_zone(t, d0, d1, nd1, zones)
        isl0 = measurement._is_offshore_detached(sea_arr[y0], tfms[y0], t, d0)
        isl1 = measurement._is_offshore_detached(sea_arr[y1], tfms[y1], t, d1)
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

        nsm = round(float(d0 - d1), 1) if (np.isfinite(d0) and np.isfinite(d1)) else np.nan
        nsm_strict = round(float(d0 - d1), 1) if (f0 == "ok" and f1 == "ok" and np.isfinite(nsm)) else np.nan
        rows.append({
            **t.drop("geometry"),
            f"dist_baseline_{y0}_m": d0,
            f"dist_baseline_{y1}_m": d1,
            f"flag_{y0}": f0,
            f"flag_{y1}": f1,
            f"nodata_dist_{y0}_m": round(float(nd0), 1) if np.isfinite(nd0) else np.nan,
            f"nodata_dist_{y1}_m": round(float(nd1), 1) if np.isfinite(nd1) else np.nan,
            "zone": zone,
            f"offshore_island_{y0}": isl0,
            f"offshore_island_{y1}": isl1,
            "change_context": context,
            "distance_m": nsm,
            "distance_strict_m": nsm_strict,
        })
    gdf = gpd.GeoDataFrame(rows, geometry=transects.geometry.values, crs=transects.crs)
    gdf["rate_m_per_yr"] = (gdf["distance_m"] / float(y1 - y0)).round(2)
    gdf["direction"] = np.select(
        [gdf["distance_m"] > 0, gdf["distance_m"] < 0],
        ["maju ke laut (akresi)", "mundur ke darat"],
        np.where(gdf["distance_m"] == 0, "tidak berubah", "tidak terukur"),
    )
    return gdf


def _variant_summary_rows(variant: str, df: pd.DataFrame, dist_col: str = "distance_m") -> list[dict]:
    out = []
    sub_all = df.copy()
    sub_all["distance_m"] = sub_all[dist_col]
    sub_all["rate_m_per_yr"] = (sub_all["distance_m"] / 10.0).round(2)
    for scope, g in [("semua", sub_all), *[(z, grp) for z, grp in sub_all.groupby("zone")]]:
        s = measurement.transect_summary(g)
        out.append({"variant": variant, "zone": scope, **s})
    return out


def _save_change_geotiff(path: Path, arr: np.ndarray, profile: dict, desc: str) -> None:
    p = profile.copy()
    p.update(driver="GTiff", count=1, dtype="uint8", nodata=255, compress="deflate", tiled=True,
             blockxsize=256, blockysize=256)
    with rasterio.open(path, "w", **p) as dst:
        dst.write(arr.astype("uint8"), 1)
        dst.set_band_description(1, desc)
        dst.update_tags(classes="0=tetap_darat,1=tetap_air,2=darat_ke_air,3=air_ke_darat,255=NoData")


def _reproject_landsat_mask_to_s2(ls_path: Path, s2_profile: dict) -> np.ndarray:
    with rasterio.open(ls_path) as src:
        src_arr = src.read(1)
        src_tfm = src.transform
        src_crs = src.crs
    dst = np.full((s2_profile["height"], s2_profile["width"]), 255, dtype="uint8")
    reproject(
        src_arr,
        dst,
        src_transform=src_tfm,
        src_crs=src_crs,
        src_nodata=255,
        dst_transform=s2_profile["transform"],
        dst_crs=s2_profile["crs"],
        dst_nodata=255,
        resampling=Resampling.nearest,
    )
    return dst


def _build_stage8_figures(
    s2_tr: gpd.GeoDataFrame,
    comp_tr: pd.DataFrame,
    area_comp: pd.DataFrame,
    s2_chg_clean: np.ndarray,
    s2_chg_sea: np.ndarray,
    s2_area: dict,
    s2_prof: dict,
    zones: gpd.GeoDataFrame,
    shores_s2: dict[int, gpd.GeoDataFrame],
) -> list[str]:
    FIG8_DIR.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []

    with rasterio.open(S2.preprocessed_10m_path(2026)) as src:
        sr26 = src.read()
        ext = plotting_extent(src)
    v26 = sr26[:3][np.isfinite(sr26[:3])]
    lo26, hi26 = np.percentile(v26, [2, 98])
    rgb26 = F_S2.rgb_stretch(sr26, lo26, hi26)

    # Figur 1: Peta Transek Sentinel-2 & Profil NSM T000-T102
    fig, axs = plt.subplots(1, 2, figsize=(15.5, 6.8), gridspec_kw={"width_ratios": [1.05, 1.15]})
    axs[0].imshow(rgb26, extent=ext)
    zones.boundary.plot(ax=axs[0], color="#fdae6b", lw=1.6, ls="--")
    shores_s2[2016].plot(ax=axs[0], color="#ffd700", lw=1.4)
    shores_s2[2026].plot(ax=axs[0], color="#00ffff", lw=1.4)
    for _, r in s2_tr.iterrows():
        d = r["distance_m"]
        col = "#9e9e9e" if pd.isna(d) else ("#2ca25f" if d > 0 else ("#de2d26" if d < 0 else "#ffffff"))
        alpha = 0.45 if pd.isna(d) else 0.78
        xs, ys = r.geometry.xy
        axs[0].plot(xs, ys, color=col, lw=0.9, alpha=alpha)
    axs[0].set_title("Sentinel-2 (10 m): Garis Pantai 2016 vs 2026 & Transek", fontsize=10.5)
    axs[0].set_xlabel("Easting (m)"); axs[0].set_ylabel("Northing (m)")
    axs[0].tick_params(labelsize=8)
    leg_el = [
        Line2D([0], [0], color="#ffd700", lw=1.8, label="Garis pantai S2 2016"),
        Line2D([0], [0], color="#00ffff", lw=1.8, label="Garis pantai S2 2026"),
        Line2D([0], [0], color="#de2d26", lw=1.5, label="NSM < 0 (mundur)"),
        Line2D([0], [0], color="#2ca25f", lw=1.5, label="NSM > 0 (maju)"),
        Line2D([0], [0], color="#fdae6b", lw=1.5, ls="--", label="Zona tanggul laut/tol"),
    ]
    axs[0].legend(handles=leg_el, loc="lower left", fontsize=7.5, framealpha=0.92)

    tids = s2_tr["transect_id"].values
    nsm = s2_tr["distance_m"].values
    tol_mask_tr = (s2_tr["zone"] == "tanggul_laut_tol").values
    if tol_mask_tr.any():
        tol_ids = tids[tol_mask_tr]
        axs[1].axvspan(tol_ids.min() - 0.5, tol_ids.max() + 0.5, color="#fdae6b", alpha=0.22, label="Zona tanggul laut / tol")
    cols_bar = ["#2ca25f" if (np.isfinite(v) and v > 0) else "#de2d26" for v in nsm]
    axs[1].bar(tids, np.nan_to_num(nsm, nan=0.0), color=cols_bar, width=0.85, alpha=0.85)
    miss = ~np.isfinite(nsm)
    if miss.any():
        axs[1].scatter(tids[miss], np.zeros(miss.sum()), marker="x", s=18, color="#555555", label="Tidak terukur (awan/tanpa hit)")
    axs[1].axhline(0, color="k", lw=0.9)
    axs[1].set_xlim(-1, len(tids))
    axs[1].set_title("Profil Net Shoreline Movement (NSM) Sentinel-2 Sepanjang T000–T102", fontsize=10.5)
    axs[1].set_xlabel("Nomor Transek (selatan/barat daya → utara/timur laut)")
    axs[1].set_ylabel("NSM 2016–2026 (m)  [+ maju ke laut, − mundur ke darat]")
    axs[1].grid(axis="y", ls=":", alpha=0.5)
    axs[1].legend(loc="upper right", fontsize=8, framealpha=0.9)

    fig.suptitle("Analisis Transek Garis Pantai Sentinel-2 Timbulsloko–Sayung (2016–2026)", fontsize=12.5, fontweight="bold")
    fig.text(0.01, 0.008, DUAL_ATTRIBUTION, fontsize=7.5, color="0.35")
    fig.tight_layout(rect=(0, 0.04, 1, 0.94))
    p1 = FIG8_DIR / "01_s2_transects_and_nsm_2016_2026.png"
    fig.savefig(p1, dpi=220); plt.close(fig); saved.append(p1.name)

    # Figur 2: Peta Perubahan Luas Sentinel-2 (clean_water vs sea)
    fig, axs = plt.subplots(1, 2, figsize=(14.5, 6.8))
    cmap_chg = ListedColormap(["#d9c79e", "#8fbcd4", "#d73027", "#1a9850"])
    for ax, arr, kind_lbl, stats_key in [
        (axs[0], s2_chg_clean, "Semua Perairan Bersih (clean_water)", "clean_water_all"),
        (axs[1], s2_chg_sea, "Mask Laut Terbuka (sea_mask)", "sea_all"),
    ]:
        disp = np.ma.masked_where(arr == 255, arr)
        ax.imshow(disp, extent=ext, cmap=cmap_chg, vmin=0, vmax=3, interpolation="nearest")
        zones.boundary.plot(ax=ax, color="#ff8c00", lw=1.4, ls="--")
        st = s2_area[stats_key]
        ax.set_title(
            f"Perubahan S2 2016–2026 ({kind_lbl})\n"
            f"Darat→Air: {st['land_to_water_ha']:.1f} ha | Air→Darat: {st['water_to_land_ha']:.1f} ha | Net: {st['net_land_change_ha']:+.1f} ha",
            fontsize=9.5,
        )
        ax.set_xlabel("Easting (m)"); ax.set_ylabel("Northing (m)"); ax.tick_params(labelsize=8)
    patches = [
        Patch(facecolor="#d9c79e", label="Tetap daratan"),
        Patch(facecolor="#8fbcd4", label="Tetap perairan"),
        Patch(facecolor="#d73027", label="Daratan → Perairan (mundur/genangan)"),
        Patch(facecolor="#1a9850", label="Perairan → Daratan (maju/timbunan/reklamasi)"),
        Patch(facecolor="#e8e8e8", edgecolor="#888888", label="NoData / awan (tidak dihitung)"),
    ]
    fig.legend(handles=patches, loc="lower center", ncol=3, fontsize=8, frameon=True, bbox_to_anchor=(0.5, 0.035))
    fig.suptitle("Peta Perubahan Tutupan Daratan–Perairan Sentinel-2 (10 m/ef. 20 m MNDWI, 2016–2026)", fontsize=12, fontweight="bold")
    fig.text(0.01, 0.008, DUAL_ATTRIBUTION, fontsize=7.5, color="0.35")
    fig.tight_layout(rect=(0, 0.11, 1, 0.94))
    p2 = FIG8_DIR / "02_s2_change_map_2016_2026.png"
    fig.savefig(p2, dpi=220); plt.close(fig); saved.append(p2.name)

    # Figur 3: Perbandingan Transek Landsat 8 vs Sentinel-2
    fig = plt.figure(figsize=(15.5, 7.6))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.1, 1.0], hspace=0.36, wspace=0.25)
    ax_prof = fig.add_subplot(gs[0, :])
    ax_scat = fig.add_subplot(gs[1, 0])
    ax_box = fig.add_subplot(gs[1, 1])

    both_tr = comp_tr.dropna(subset=["nsm_ls_m", "nsm_s2_m"]).copy()
    if tol_mask_tr.any():
        tol_ids = tids[tol_mask_tr]
        ax_prof.axvspan(tol_ids.min() - 0.5, tol_ids.max() + 0.5, color="#fdae6b", alpha=0.2, label="Zona tanggul laut / tol")
    ax_prof.plot(comp_tr["transect_id"], comp_tr["nsm_ls_m"], color="#d95f02", lw=1.6, marker="o", ms=2.8, label="Landsat 8 (30 m)")
    ax_prof.plot(comp_tr["transect_id"], comp_tr["nsm_s2_m"], color="#1b9e77", lw=1.6, marker="s", ms=2.6, label="Sentinel-2 (grid 10 m)")
    ax_prof.axhline(0, color="k", lw=0.8, ls="--")
    ax_prof.set_xlim(-1, len(comp_tr))
    ax_prof.set_title("Profil NSM Sepanjang Pesisir (T000–T102): Landsat 8 vs Sentinel-2", fontsize=10.5)
    ax_prof.set_xlabel("Nomor Transek"); ax_prof.set_ylabel("NSM 2016–2026 (m)")
    ax_prof.grid(ls=":", alpha=0.5); ax_prof.legend(loc="upper right", fontsize=8.5)

    for z_name, z_col, z_lbl in [("pesisir_alami", "#2b7bba", "Pesisir alami"), ("tanggul_laut_tol", "#d95f02", "Zona tanggul tol")]:
        sub_z = both_tr[both_tr["zone"] == z_name]
        ax_scat.scatter(sub_z["nsm_ls_m"], sub_z["nsm_s2_m"], s=28, alpha=0.8, color=z_col, label=f"{z_lbl} (n={len(sub_z)})")
    lim_lo = float(min(both_tr["nsm_ls_m"].min(), both_tr["nsm_s2_m"].min()) - 120)
    lim_hi = float(max(both_tr["nsm_ls_m"].max(), both_tr["nsm_s2_m"].max()) + 120)
    ax_scat.plot([lim_lo, lim_hi], [lim_lo, lim_hi], "k--", lw=1.0, label="Garis 1:1")
    corr = float(both_tr["nsm_ls_m"].corr(both_tr["nsm_s2_m"])) if len(both_tr) > 1 else np.nan
    mae_nsm = float(both_tr["abs_diff_nsm_m"].mean()) if len(both_tr) else np.nan
    med_diff = float(both_tr["diff_nsm_m"].median()) if len(both_tr) else np.nan
    ax_scat.set_xlim(lim_lo, lim_hi); ax_scat.set_ylim(lim_lo, lim_hi)
    ax_scat.set_title(f"Korelasi NSM Lintas Sensor (n={len(both_tr)}, r={corr:.3f}, MAE={mae_nsm:.1f} m)", fontsize=10)
    ax_scat.set_xlabel("NSM Landsat 8 (m)"); ax_scat.set_ylabel("NSM Sentinel-2 (m)")
    ax_scat.grid(ls=":", alpha=0.5); ax_scat.legend(fontsize=8, loc="upper left")
    ax_scat.text(0.97, 0.05, f"Median ΔNSM (S2−LS): {med_diff:+.1f} m", transform=ax_scat.transAxes,
                 ha="right", va="bottom", fontsize=8, bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="0.7"))

    box_data = [
        comp_tr.loc[comp_tr["zone"] == "pesisir_alami", "nsm_ls_m"].dropna().values,
        comp_tr.loc[comp_tr["zone"] == "pesisir_alami", "nsm_s2_m"].dropna().values,
        comp_tr.loc[comp_tr["zone"] == "tanggul_laut_tol", "nsm_ls_m"].dropna().values,
        comp_tr.loc[comp_tr["zone"] == "tanggul_laut_tol", "nsm_s2_m"].dropna().values,
    ]
    box_labels = ["Alami\nLandsat", "Alami\nSentinel-2", "Tol\nLandsat", "Tol\nSentinel-2"]
    _bp_kw = {"tick_labels": box_labels} if "tick_labels" in inspect.signature(ax_box.boxplot).parameters else {"labels": box_labels}
    bp = ax_box.boxplot(box_data, patch_artist=True, widths=0.5, **_bp_kw)
    for patch, col in zip(bp["boxes"], ["#fdae6b", "#66c2a5", "#d95f02", "#1b9e77"]):
        patch.set_facecolor(col)
    ax_box.axhline(0, color="k", lw=0.8, ls="--")
    ax_box.set_title("Distribusi NSM per Zona dan Sensor (2016–2026)", fontsize=10)
    ax_box.set_ylabel("NSM (m)"); ax_box.grid(axis="y", ls=":", alpha=0.5)

    fig.suptitle("Evaluasi Konsistensi Transek Garis Pantai: Landsat 8 (30 m) vs Sentinel-2 (10 m)", fontsize=12.5, fontweight="bold")
    fig.text(0.01, 0.008, DUAL_ATTRIBUTION, fontsize=7.5, color="0.35")
    fig.subplots_adjust(left=0.06, right=0.97, top=0.89, bottom=0.11, hspace=0.38, wspace=0.24)
    p3 = FIG8_DIR / "03_landsat_vs_sentinel2_transects.png"
    fig.savefig(p3, dpi=220); plt.close(fig); saved.append(p3.name)

    # Figur 4: Perbandingan Perubahan Luas Landsat vs Sentinel-2 (Valid-Bersama 4-Way)
    fig, axs = plt.subplots(1, 2, figsize=(14.2, 5.8))
    sub_cw = area_comp[area_comp["mask_family"] == "water_vs_clean_water"]
    sub_sea = area_comp[area_comp["mask_family"] == "sea"]
    scope_order = ["all_common_valid", "pesisir_alami_common_valid", "tanggul_laut_tol_common_valid"]
    scope_lbls = ["AOI Valid-Bersama", "Pesisir Alami", "Zona Tanggul Tol"]

    for ax, sub, title_suffix in [
        (axs[0], sub_cw, "Semua Perairan (Landsat water vs S2 clean_water)"),
        (axs[1], sub_sea, "Laut Terbuka (sea_mask)"),
    ]:
        x = np.arange(len(scope_order))
        w = 0.2
        ls_l2w = [float(sub.loc[(sub["scope"] == sc) & (sub["sensor"] == "landsat"), "land_to_water_ha"].iloc[0]) for sc in scope_order]
        s2_l2w = [float(sub.loc[(sub["scope"] == sc) & (sub["sensor"] == "sentinel2"), "land_to_water_ha"].iloc[0]) for sc in scope_order]
        ls_w2l = [float(sub.loc[(sub["scope"] == sc) & (sub["sensor"] == "landsat"), "water_to_land_ha"].iloc[0]) for sc in scope_order]
        s2_w2l = [float(sub.loc[(sub["scope"] == sc) & (sub["sensor"] == "sentinel2"), "water_to_land_ha"].iloc[0]) for sc in scope_order]

        b1 = ax.bar(x - 1.5 * w, ls_l2w, w, color="#e6550d", label="LS Darat→Air")
        b2 = ax.bar(x - 0.5 * w, s2_l2w, w, color="#fdae6b", label="S2 Darat→Air")
        b3 = ax.bar(x + 0.5 * w, ls_w2l, w, color="#2b7bba", label="LS Air→Darat")
        b4 = ax.bar(x + 1.5 * w, s2_w2l, w, color="#66c2a5", label="S2 Air→Darat")
        for bars in (b1, b2, b3, b4):
            for b in bars:
                val = b.get_height()
                ax.text(b.get_x() + b.get_width() / 2, val + 6, f"{val:.0f}", ha="center", va="bottom", fontsize=7.5)
        ax.set_xticks(x); ax.set_xticklabels(scope_lbls, fontsize=8.5)
        ax.set_ylim(0, max(ls_l2w + s2_l2w + ls_w2l + s2_w2l) * 1.18)
        ax.set_ylabel("Luas perubahan (hektare)")
        ax.set_title(title_suffix, fontsize=9.8)
        ax.grid(axis="y", ls=":", alpha=0.5); ax.legend(fontsize=7.5, ncol=2)

    fig.suptitle("Perbandingan Perubahan Luas Daratan–Perairan Pada Mask Valid-Bersama 4-Citra (2016–2026)", fontsize=12, fontweight="bold")
    fig.text(0.01, 0.008, DUAL_ATTRIBUTION, fontsize=7.5, color="0.35")
    fig.tight_layout(rect=(0, 0.04, 1, 0.94))
    p4 = FIG8_DIR / "04_landsat_vs_sentinel2_area_change.png"
    fig.savefig(p4, dpi=220); plt.close(fig); saved.append(p4.name)
    return saved


def _run_validation_checks(
    s2_tr: gpd.GeoDataFrame,
    comp_tr: pd.DataFrame,
    s2_area: dict,
    area_comp: pd.DataFrame,
    sensitivity: pd.DataFrame,
    figs: list[str],
) -> pd.DataFrame:
    checks: list[dict] = []

    def add(scope: str, check: str, ok: bool, detail: str = "") -> None:
        checks.append({"scope": scope, "check": check, "status": "PASS" if ok else "FAIL", "detail": str(detail)})

    add("s2_transects", "jumlah transek = 103 & CRS EPSG:32649", len(s2_tr) == 103 and s2_tr.crs.to_string() == "EPSG:32649", f"n={len(s2_tr)}")
    add("s2_transects", "minimal 75% transek terukur lintas 2016-2026", int(s2_tr["distance_m"].notna().sum()) >= 75, f"measured={int(s2_tr['distance_m'].notna().sum())}/103")
    add("s2_transects", "transek dengan NoData dekat pantai (<500m) ditolak sebagai NaN", bool(s2_tr.loc[(s2_tr["flag_2016"] == "nodata_dekat_pantai") | (s2_tr["flag_2026"] == "nodata_dekat_pantai"), "distance_m"].isna().all()))
    add("s2_transects", "rata-rata NSM zona tanggul tol > zona pesisir alami", float(s2_tr.loc[s2_tr["zone"] == "tanggul_laut_tol", "distance_m"].mean()) > float(s2_tr.loc[s2_tr["zone"] == "pesisir_alami", "distance_m"].mean()))

    # Cek konservasi luas pada seluruh tabel area S2 & 4-way
    for k, st in s2_area.items():
        tot = st["stable_land_ha"] + st["stable_water_ha"] + st["land_to_water_ha"] + st["water_to_land_ha"]
        add("s2_area", f"konservasi luas {k}", abs(tot - st["valid_area_ha"]) <= 0.1, f"sum={tot:.2f} vs valid={st['valid_area_ha']:.2f}")

    for _, r in area_comp.iterrows():
        tot = r["stable_land_ha"] + r["stable_water_ha"] + r["land_to_water_ha"] + r["water_to_land_ha"]
        add("multisensor_area", f"konservasi 4-way {r['mask_family']}:{r['scope']}:{r['sensor']}", abs(tot - r["valid_area_ha"]) <= 0.1, f"valid={r['valid_area_ha']:.2f}")

    for sc in ("all_common_valid", "pesisir_alami_common_valid", "tanggul_laut_tol_common_valid"):
        for fam in ("water_vs_clean_water", "sea"):
            vals = area_comp.loc[(area_comp["scope"] == sc) & (area_comp["mask_family"] == fam), "valid_area_ha"].values
            add("multisensor_area", f"luas valid-bersama identik antara LS dan S2 ({fam}:{sc})", len(vals) == 2 and abs(vals[0] - vals[1]) < 0.01)

    both = comp_tr.dropna(subset=["nsm_ls_m", "nsm_s2_m"])
    corr = float(both["nsm_ls_m"].corr(both["nsm_s2_m"]))
    same_dir = float(both["same_direction"].mean())
    add("multisensor_tr", "jumlah transek berpasangan LS vs S2 >= 65", len(both) >= 65, f"n_paired={len(both)}")
    add("multisensor_tr", "korelasi NSM Landsat vs Sentinel-2 r >= 0.70", corr >= 0.70, f"r={corr:.4f}")
    add("multisensor_tr", "kesesuaian arah perubahan >= 75%", same_dir >= 0.75, f"agree={same_dir:.4f}")

    for fn in figs:
        fp = FIG8_DIR / fn
        ok_fig = fp.exists() and fp.stat().st_size > 10000 and imread(fp).size > 0
        add("figures", f"figur {fn} ada & valid", ok_fig, f"bytes={fp.stat().st_size if fp.exists() else 0}")

    for p_req in [
        C.METRICS_DIR / "transect_distances_2016_2026.csv",
        C.METRICS_DIR / "area_change_2016_2026.csv",
        C.METRICS_DIR / "stage2_summary.json",
        S2.S2_SHORELINE_DIR / "s2_transects_2016_2026.geojson",
        S2.S2_METRICS_DIR / "s2_transect_distances_2016_2026.csv",
        S2.S2_METRICS_DIR / "s2_area_change_2016_2026.csv",
        S2.S2_METRICS_DIR / "s2_transect_sensitivity_2016_2026.csv",
        C.METRICS_DIR / "multisensor_transect_comparison_2016_2026.csv",
        C.METRICS_DIR / "multisensor_area_comparison_2016_2026.csv",
        C.METRICS_DIR / "stage8_uncertainty_budget.csv",
    ]:
        add("artifacts", f"file {p_req.name} tersedia", p_req.exists())

    add("sensitivity", "tabel sensitivitas mencakup 5 varian (termasuk Landsat)", sensitivity["variant"].nunique() == 5, f"variants={sensitivity['variant'].nunique()}")
    return pd.DataFrame(checks)


def run() -> dict:
    C.ensure_dirs()
    S2.S2_SHORELINE_DIR.mkdir(parents=True, exist_ok=True)
    S2.S2_METRICS_DIR.mkdir(parents=True, exist_ok=True)
    FIG8_DIR.mkdir(parents=True, exist_ok=True)

    baseline = gpd.read_file(C.BASELINE_PATH).to_crs(S2.TARGET_CRS).geometry.iloc[0]
    zones = gpd.read_file(C.ZONES_PATH).to_crs(S2.TARGET_CRS)
    transects = measurement.build_transects(baseline, S2.TARGET_CRS)

    # 1. Transek utama Sentinel-2 (10m grid MNDWI > 0 + morfologi + sea_mask)
    mask_primary = {y: S2.S2_MASKS_DIR / f"s2_{y}_MNDWI_zero_sea.tif" for y in S2.YEARS}
    shore_primary = {y: S2.S2_SHORELINE_DIR / f"s2_shoreline_{y}.geojson" for y in S2.YEARS}
    s2_tr = _measure_s2_transects_variant(transects, zones, mask_primary, shore_primary, S2.YEARS)
    s2_tr.to_file(S2.S2_SHORELINE_DIR / "s2_transects_2016_2026.geojson", driver="GeoJSON")
    s2_tr.drop(columns="geometry").to_csv(S2.S2_METRICS_DIR / "s2_transect_distances_2016_2026.csv", index=False)

    # 2. Analisis sensitivitas transek (MNDWI 10m primary, strict_ok, MNDWI 20m native, NDWI 10m, Landsat 30m)
    sens_rows = []
    sens_rows.extend(_variant_summary_rows("S2_MNDWI_10m_primary", s2_tr, "distance_m"))
    sens_rows.extend(_variant_summary_rows("S2_MNDWI_10m_strict_ok", s2_tr, "distance_strict_m"))

    s2_tr_20 = _measure_s2_transects_variant(
        transects, zones,
        {y: S2.S2_MASKS_DIR / f"s2_{y}_MNDWI_20m_zero_sea.tif" for y in S2.YEARS},
        {y: S2.S2_SHORELINE_DIR / f"s2_shoreline_{y}_MNDWI_20m.geojson" for y in S2.YEARS},
        S2.YEARS,
    )
    sens_rows.extend(_variant_summary_rows("S2_MNDWI_20m_native", s2_tr_20, "distance_m"))

    s2_tr_ndwi = _measure_s2_transects_variant(
        transects, zones,
        {y: S2.S2_MASKS_DIR / f"s2_{y}_NDWI_zero_sea.tif" for y in S2.YEARS},
        {y: S2.S2_SHORELINE_DIR / f"s2_shoreline_{y}_NDWI_10m.geojson" for y in S2.YEARS},
        S2.YEARS,
    )
    sens_rows.extend(_variant_summary_rows("S2_NDWI_10m", s2_tr_ndwi, "distance_m"))

    ls_tr = pd.read_csv(C.METRICS_DIR / "transect_distances_2016_2026.csv")
    sens_rows.extend(_variant_summary_rows("Landsat8_MNDWI_30m", ls_tr, "distance_m"))
    sensitivity = pd.DataFrame(sens_rows)
    sensitivity.to_csv(S2.S2_METRICS_DIR / "s2_transect_sensitivity_2016_2026.csv", index=False)

    # 3. Perubahan luas Sentinel-2 (grid 10 m)
    with rasterio.open(S2.S2_MASKS_DIR / "s2_2016_MNDWI_zero_clean_water.tif") as src:
        s2_prof = src.profile
    tol_s2 = measurement.zone_raster_mask(zones, (s2_prof["height"], s2_prof["width"]), s2_prof["transform"])
    s2_area: dict[str, dict] = {}
    s2_chg_map: dict[str, np.ndarray] = {}
    for kind, label_k in [("clean_water", "s2_change_2016_2026_MNDWI_clean_water.tif"), ("sea", "s2_change_2016_2026_MNDWI_sea.tif")]:
        m0, _ = S2SEG.load_s2_mask(2016, "MNDWI", "zero", kind)
        m1, _ = S2SEG.load_s2_mask(2026, "MNDWI", "zero", kind)
        st_all, chg_all = measurement.area_change(m0, m1, pixel_size_m=float(S2.ANALYSIS_PIXEL_SIZE_M))
        st_nat, _ = measurement.area_change(m0, m1, region_mask=~tol_s2, pixel_size_m=float(S2.ANALYSIS_PIXEL_SIZE_M))
        st_tol, _ = measurement.area_change(m0, m1, region_mask=tol_s2, pixel_size_m=float(S2.ANALYSIS_PIXEL_SIZE_M))
        s2_area[f"{kind}_all"] = st_all
        s2_area[f"{kind}_pesisir_alami"] = st_nat
        s2_area[f"{kind}_tanggul_laut_tol"] = st_tol
        s2_chg_map[kind] = chg_all
        _save_change_geotiff(S2.S2_MASKS_DIR / label_k, chg_all, s2_prof, f"S2 change 2016-2026 MNDWI zero {kind}")
    pd.DataFrame(s2_area).T.rename_axis("mask_scope").to_csv(S2.S2_METRICS_DIR / "s2_area_change_2016_2026.csv")

    # 4. Perbandingan luas 4-way valid-bersama (Landsat di-resample nearest ke grid 10 m S2 hanya untuk masking identik)
    area_comp_rows = []
    for fam, ls_kind, s2_kind in [("water_vs_clean_water", "water", "clean_water"), ("sea", "sea", "sea")]:
        ls16 = _reproject_landsat_mask_to_s2(C.MASKS_DIR / f"landsat_2016_MNDWI_zero_{ls_kind}.tif", s2_prof)
        ls26 = _reproject_landsat_mask_to_s2(C.MASKS_DIR / f"landsat_2026_MNDWI_zero_{ls_kind}.tif", s2_prof)
        s2_16, _ = S2SEG.load_s2_mask(2016, "MNDWI", "zero", s2_kind)
        s2_26, _ = S2SEG.load_s2_mask(2026, "MNDWI", "zero", s2_kind)
        common_all = (ls16 != 255) & (ls26 != 255) & (s2_16 != 255) & (s2_26 != 255)
        for scope_name, rmask in [
            ("all_common_valid", common_all),
            ("pesisir_alami_common_valid", common_all & (~tol_s2)),
            ("tanggul_laut_tol_common_valid", common_all & tol_s2),
        ]:
            st_ls, chg_ls = measurement.area_change(ls16, ls26, region_mask=rmask, pixel_size_m=float(S2.ANALYSIS_PIXEL_SIZE_M))
            st_s2, chg_s2 = measurement.area_change(s2_16, s2_26, region_mask=rmask, pixel_size_m=float(S2.ANALYSIS_PIXEL_SIZE_M))
            agree_pct = round(float((chg_ls[rmask] == chg_s2[rmask]).mean() * 100.0), 2) if rmask.any() else np.nan
            for sensor, st in [("landsat", st_ls), ("sentinel2", st_s2)]:
                area_comp_rows.append({
                    "mask_family": fam,
                    "scope": scope_name,
                    "sensor": sensor,
                    "transition_agreement_pct": agree_pct,
                    **st,
                })
    area_comp = pd.DataFrame(area_comp_rows)
    area_comp.to_csv(C.METRICS_DIR / "multisensor_area_comparison_2016_2026.csv", index=False)

    # 5. Perbandingan transek berpasangan Landsat vs Sentinel-2
    m_ls = ls_tr[["transect_id", "zone", "change_context", "dist_baseline_2016_m", "dist_baseline_2026_m", "flag_2016", "flag_2026", "distance_m"]].rename(columns={
        "dist_baseline_2016_m": "d2016_ls",
        "dist_baseline_2026_m": "d2026_ls",
        "flag_2016": "flag_2016_ls",
        "flag_2026": "flag_2026_ls",
        "distance_m": "nsm_ls_m",
        "change_context": "context_ls",
    })
    m_s2 = s2_tr[["transect_id", "dist_baseline_2016_m", "dist_baseline_2026_m", "flag_2016", "flag_2026", "distance_m", "distance_strict_m", "change_context"]].rename(columns={
        "dist_baseline_2016_m": "d2016_s2",
        "dist_baseline_2026_m": "d2026_s2",
        "flag_2016": "flag_2016_s2",
        "flag_2026": "flag_2026_s2",
        "distance_m": "nsm_s2_m",
        "distance_strict_m": "nsm_s2_strict_m",
        "change_context": "context_s2",
    })
    comp_tr = m_ls.merge(m_s2, on="transect_id", how="inner")
    comp_tr["diff_2016_m"] = (comp_tr["d2016_s2"] - comp_tr["d2016_ls"]).round(1)
    comp_tr["diff_2026_m"] = (comp_tr["d2026_s2"] - comp_tr["d2026_ls"]).round(1)
    comp_tr["diff_nsm_m"] = (comp_tr["nsm_s2_m"] - comp_tr["nsm_ls_m"]).round(1)
    comp_tr["abs_diff_nsm_m"] = comp_tr["diff_nsm_m"].abs().round(1)
    comp_tr["same_direction"] = np.where(
        comp_tr["nsm_ls_m"].notna() & comp_tr["nsm_s2_m"].notna(),
        np.sign(comp_tr["nsm_ls_m"]) == np.sign(comp_tr["nsm_s2_m"]),
        pd.NA,
    )
    comp_tr["discrepancy_flag"] = np.where(comp_tr["abs_diff_nsm_m"] > 90.0, "SELISIH_BESAR_GT_90M", "")
    comp_tr.to_csv(C.METRICS_DIR / "multisensor_transect_comparison_2016_2026.csv", index=False)

    # 6. Anggaran ketidakpastian Tahap 8
    uncertainty = pd.DataFrame([
        {
            "component": "Diskretisasi spasial piksel (Landsat 8 OLI)",
            "magnitude": "±30 m per tanggal (teoretis ~±42 m pada selisih NSM 2 tanggal)",
            "source_evidence": "config.PIXEL_SIZE_M = 30 m; sub-piksel marching squares tetap bergantung pada grid 30 m",
            "impact_note": "Pematang tambak lebar < 30 m atau kanal tol sempit dapat menyatu sebagai piksel campuran.",
        },
        {
            "component": "Diskretisasi spasial piksel (Sentinel-2 L2A)",
            "magnitude": "±10 m grid analisis; ±20 m resolusi efektif MNDWI (B11 20 m)",
            "source_evidence": "sentinel2_config.py; B11 20 m direplikasi nearest 2x2 agar tidak interpolasi spektral",
            "impact_note": "Sensitif mendeteksi tambak 10-20 m & celah kanal timur di bawah tanggul tol 2026.",
        },
        {
            "component": "Selisih tanggal akuisisi antar-sensor",
            "magnitude": "3 hari (2016: S2 09-01 vs LS 09-04); 4 hari (2026: LS 08-31 vs S2 09-04)",
            "source_evidence": "documentation/sentinel2_metadata.csv & documentation/metadata.csv",
            "impact_note": "Kondisi musim kemarau sebanding (DOY 245 vs 248 [2016]; DOY 243 vs 247 [2026]).",
        },
        {
            "component": "Konteks pasang surut stasiun BIG sema (Semarang)",
            "magnitude": "2016-09-04: 1,0677 m (84,3% rentang harian); 2026-08-31: 1,6820 m (92,4% rentang harian)",
            "source_evidence": "documentation/tidal_data_report.md (IOC sema sensor prs, beda relatif harian +0,098 m)",
            "impact_note": "Kedua citra berada pada fase pasang tinggi serupa; koreksi datum vertikal tidak dilakukan karena stasiun re-instalasi 2022-04-25.",
        },
    ])
    uncertainty.to_csv(C.METRICS_DIR / "stage8_uncertainty_budget.csv", index=False)

    # 7. Visualisasi & validasi akhir Tahap 8
    shores_s2 = {y: gpd.read_file(shore_primary[y]).to_crs(S2.TARGET_CRS) for y in S2.YEARS}
    figs = _build_stage8_figures(
        s2_tr, comp_tr, area_comp, s2_chg_map["clean_water"], s2_chg_map["sea"],
        s2_area, s2_prof, zones, shores_s2,
    )
    checks_df = _run_validation_checks(s2_tr, comp_tr, s2_area, area_comp, sensitivity, figs)
    checks_df.to_csv(C.METRICS_DIR / "stage8_validation_checks.csv", index=False)

    both = comp_tr.dropna(subset=["nsm_ls_m", "nsm_s2_m"])
    both_nat = both[both["zone"] == "pesisir_alami"]
    both_tol = both[both["zone"] == "tanggul_laut_tol"]
    summary = {
        "status": "DONE" if int((checks_df["status"] == "FAIL").sum()) == 0 else "FAIL",
        "checks": {
            "total_checks": int(len(checks_df)),
            "pass": int((checks_df["status"] == "PASS").sum()),
            "fail": int((checks_df["status"] == "FAIL").sum()),
        },
        "s2_transects": {
            "semua": measurement.transect_summary(s2_tr),
            "pesisir_alami": measurement.transect_summary(s2_tr[s2_tr["zone"] == "pesisir_alami"]),
            "tanggul_laut_tol": measurement.transect_summary(s2_tr[s2_tr["zone"] == "tanggul_laut_tol"]),
            "flags_2016": {str(k): int(v) for k, v in s2_tr["flag_2016"].value_counts().items()},
            "flags_2026": {str(k): int(v) for k, v in s2_tr["flag_2026"].value_counts().items()},
        },
        "multisensor_transect_comparison": {
            "n_paired": int(len(both)),
            "pearson_r_nsm": round(float(both["nsm_ls_m"].corr(both["nsm_s2_m"])), 4),
            "mae_nsm_m": round(float(both["abs_diff_nsm_m"].mean()), 1),
            "median_diff_nsm_m": round(float(both["diff_nsm_m"].median()), 1),
            "same_direction_pct": round(float(both["same_direction"].mean() * 100.0), 2),
            "n_discrepancy_gt_90m": int((both["abs_diff_nsm_m"] > 90.0).sum()),
            "pesisir_alami_paired_n": int(len(both_nat)),
            "pesisir_alami_mean_ls_m": round(float(both_nat["nsm_ls_m"].mean()), 1),
            "pesisir_alami_mean_s2_m": round(float(both_nat["nsm_s2_m"].mean()), 1),
            "tanggul_tol_paired_n": int(len(both_tol)),
            "tanggul_tol_mean_ls_m": round(float(both_tol["nsm_ls_m"].mean()), 1),
            "tanggul_tol_mean_s2_m": round(float(both_tol["nsm_s2_m"].mean()), 1),
        },
        "s2_area_change_ha": s2_area,
        "figures": figs,
    }
    (C.METRICS_DIR / "stage8_summary.json").write_text(json.dumps(summary, indent=2, default=float), encoding="utf-8")
    return summary


if __name__ == "__main__":
    out = run()
    print(json.dumps(out["checks"], indent=2))
    if out["checks"]["fail"] != 0:
        raise SystemExit(1)
    print("TAHAP 8 SELESAI DAN TERVALIDASI:", out["checks"])
