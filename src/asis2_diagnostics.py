"""Diagnostik & Visualisasi Tindak Lanjut Notulensi Asistensi ke-2 PCD B4.

Menghasilkan secara non-destruktif (tanpa menimpa raster/mask utama Tahap 1-8):
1. outputs/metrics/asis2_reflectance_and_histogram_audit.csv
   Audit skala reflektansi SR_B2..SR_B7, proporsi SR < 0, serta penyebab tumpukan NDWI == 1.0.
2. outputs/figures/asis2_01_sr_reflectance_histograms.png
   Histogram distribusi Surface Reflectance (SR_B2..SR_B7) tahun 2016 vs 2026.
3. outputs/figures/asis2_02_true_vs_false_color.png
   Eksplorasi komposit True Color (B4-B3-B2) vs False Color (SWIR1-NIR-Red) 2016 & 2026.
4. outputs/figures/asis2_03_histogram_diagnosis_ndwi_mndwi.png
   Diagnosis visual mengapa histogram NDWI menumpuk di 1.0 vs MNDWI yang bersih & perbandingan ambang 0 vs Otsu.
5. outputs/metrics/asis2_median_filter_sensitivity.csv & outputs/figures/asis2_04_median_filter_comparison.png
   Uji sensitivitas opsional filter median 3x3 sebelum thresholding MNDWI (ambang 0 & Otsu).

Jalankan:
    .venv\\Scripts\\python.exe -m src.asis2_diagnostics
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch
from scipy.ndimage import generic_filter, median_filter

from . import config as C
from .figures import SRC_NOTE, _extent, _finish, _km_axes
from .segmentation import otsu_threshold, water_mask


def _nan_safe_median_3x3(arr: np.ndarray) -> np.ndarray:
    """Filter median 3x3 yang aman terhadap NaN (tidak merembeskan NaN ke piksel valid).

    Piksel valid dikelilingi tetangga valid memakai scipy median_filter yang cepat;
    piksel yang bertetangga langsung dengan NaN dihitung memakai np.nanmedian 3x3.
    """
    valid = np.isfinite(arr)
    if np.all(valid):
        return median_filter(arr, size=3, mode="nearest").astype("float32")

    # Isi NaN sementara dengan median global untuk filter cepat pada interior valid
    filled = np.where(valid, arr, np.nanmedian(arr)).astype("float32")
    fast = median_filter(filled, size=3, mode="nearest").astype("float32")

    # Deteksi piksel valid yang memiliki minimal 1 tetangga NaN dalam jendela 3x3
    nan_count = median_filter((~valid).astype("uint8"), size=3, mode="constant", cval=1)
    # Gunakan dilasi biner sederhana lewat konvolusi / shift agar tepat menangkap tetangga NaN
    padded_nan = np.pad(~valid, 1, mode="edge")
    has_nan_neighbor = (
        padded_nan[:-2, :-2] | padded_nan[:-2, 1:-1] | padded_nan[:-2, 2:]
        | padded_nan[1:-1, :-2] | padded_nan[1:-1, 1:-1] | padded_nan[1:-1, 2:]
        | padded_nan[2:, :-2] | padded_nan[2:, 1:-1] | padded_nan[2:, 2:]
    )
    edge_valid = valid & has_nan_neighbor
    out = fast.copy()
    if np.any(edge_valid):
        # Hitung nanmedian persis pada piksel tepi NaN (jumlah piksel kecil -> sangat cepat)
        rs, cs = np.nonzero(edge_valid)
        padded_arr = np.pad(arr, 1, mode="constant", constant_values=np.nan)
        for r, c in zip(rs, cs):
            patch = padded_arr[r : r + 3, c : c + 3]
            out[r, c] = float(np.nanmedian(patch))
    out[~valid] = np.nan
    return out


def _stretch_rgb(sr: np.ndarray, band_indices: tuple[int, int, int], pct=(2, 98)) -> np.ndarray:
    img = np.dstack([sr[i] for i in band_indices]).astype("float32")
    lo, hi = np.nanpercentile(img, pct)
    out = np.clip((img - lo) / max(hi - lo, 1e-6), 0.0, 1.0)
    out[np.isnan(out)] = 1.0
    return out


def audit_reflectance_and_histograms(years=C.YEARS) -> tuple[pd.DataFrame, dict]:
    """Audit skala nilai reflektansi SR_B2..SR_B7 dan distribusi NDWI/MNDWI per tahun."""
    rows = []
    cache: dict[int, dict] = {}
    for y in years:
        with rasterio.open(C.preprocessed_path(y)) as s:
            sr = s.read().astype("float32")
            prof = s.profile
        with rasterio.open(C.INDICES_DIR / f"landsat_{y}_NDWI.tif") as s:
            ndwi = s.read(1).astype("float32")
        with rasterio.open(C.INDICES_DIR / f"landsat_{y}_MNDWI.tif") as s:
            mndwi = s.read(1).astype("float32")

        valid = np.all(np.isfinite(sr), axis=0) & np.isfinite(ndwi) & np.isfinite(mndwi)
        n_val = int(valid.sum())
        row = {
            "year": y,
            "valid_pixels": n_val,
            "ndwi_eq_1_pixels": int((ndwi[valid] == 1.0).sum()),
            "ndwi_eq_1_pct": round(float(100.0 * (ndwi[valid] == 1.0).mean()), 2),
            "ndwi_gt_095_pct": round(float(100.0 * (ndwi[valid] > 0.95).mean()), 2),
            "mndwi_eq_1_pixels": int((mndwi[valid] == 1.0).sum()),
            "mndwi_eq_1_pct": round(float(100.0 * (mndwi[valid] == 1.0).mean()), 2),
            "mndwi_gt_095_pct": round(float(100.0 * (mndwi[valid] > 0.95).mean()), 2),
            "ndwi_otsu": round(otsu_threshold(ndwi), 4),
            "mndwi_otsu": round(otsu_threshold(mndwi), 4),
        }
        for i, b in enumerate(C.SR_BANDS):
            v = sr[i][valid]
            row[f"{b}_neg_pixels"] = int((v < 0).sum())
            row[f"{b}_neg_pct"] = round(float(100.0 * (v < 0).mean()), 2)
            row[f"{b}_min"] = round(float(np.min(v)), 5)
            row[f"{b}_p05"] = round(float(np.percentile(v, 5)), 5)
            row[f"{b}_median"] = round(float(np.median(v)), 5)
            row[f"{b}_mean"] = round(float(np.mean(v)), 5)
            row[f"{b}_p95"] = round(float(np.percentile(v, 95)), 5)
            row[f"{b}_max"] = round(float(np.max(v)), 5)
        rows.append(row)
        cache[y] = {"sr": sr, "prof": prof, "ndwi": ndwi, "mndwi": mndwi, "valid": valid}

    df = pd.DataFrame(rows)
    C.METRICS_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(C.METRICS_DIR / "asis2_reflectance_and_histogram_audit.csv", index=False)
    return df, cache


def fig_sr_reflectance_histograms(audit_df: pd.DataFrame, cache: dict, years=C.YEARS):
    """Figur 1 Asis-2: Histogram skala reflektansi SR_B2..SR_B7 per tahun."""
    fig, axs = plt.subplots(2, 3, figsize=(15, 8.2))
    colors = {years[0]: "#1f77b4", years[-1]: "#d62728"}
    for i, b in enumerate(C.SR_BANDS):
        ax = axs[i // 3, i % 3]
        for y in years:
            v = cache[y]["sr"][i][cache[y]["valid"]]
            # Fokuskan sumbu X pada p0.5..p99.5 agar puncak laut & daratan terlihat jelas
            v_clip = np.clip(v, -0.05, 0.35)
            neg_pct = audit_df.loc[audit_df.year == y, f"{b}_neg_pct"].iloc[0]
            ax.hist(v_clip, bins=90, alpha=0.48, color=colors[y], label=f"{y} (SR<0: {neg_pct:.1f}%)")
        ax.axvline(0.0, color="black", ls="--", lw=1.2, label="SR = 0.0")
        ax.set_title(f"{b} — {C.BAND_NAMES[b]}", fontsize=10, fontweight="bold")
        ax.set_xlabel("Surface Reflectance (tanpa satuan, zoom -0,05..0,35)", fontsize=8)
        ax.set_ylabel("Jumlah piksel", fontsize=8)
        ax.grid(alpha=0.25)
        ax.legend(fontsize=7.5, loc="upper right")
    fig.suptitle(
        "Audit Skala Reflektansi Permukaan Landsat 8 C2 L2 (2016 vs 2026)\n"
        "Perhatikan SR_B5 (NIR) negatif pada 53–60% piksel laut gelap (over-koreksi LaSRC), sedangkan SR_B6 (SWIR1) hampir selalu > 0",
        fontsize=11,
        fontweight="bold",
        y=0.98,
    )
    return _finish(fig, "asis2_01_sr_reflectance_histograms.png", rect=(0, 0.03, 1, 0.92))


def fig_true_vs_false_color(cache: dict, years=C.YEARS):
    """Figur 2 Asis-2: Eksplorasi True Color (B4-B3-B2) dan False Color (SWIR1-NIR-Red)."""
    meta = pd.read_csv(C.METADATA_CSV).set_index("year") if C.METADATA_CSV.exists() else None
    fig, axs = plt.subplots(len(years), 2, figsize=(12.5, 5.8 * len(years)))
    for row_idx, y in enumerate(years):
        sr = cache[y]["sr"]
        prof = cache[y]["prof"]
        ext = _extent(prof)
        tc = _stretch_rgb(sr, (2, 1, 0))
        fc = _stretch_rgb(sr, (4, 3, 2))  # SWIR1-NIR-Red: air gelap/hitam, vegetasi hijau, lahan terang

        info_str = ""
        if meta is not None and y in meta.index:
            dt = str(meta.loc[y, "date_acquired"])
            utc = str(meta.loc[y, "scene_center_time_utc"])[:8]
            clr = float(meta.loc[y, "aoi_clear_fraction_qa"]) * 100.0
            cld = 100.0 - clr
            info_str = f"\nAkuisisi: {dt} {utc} UTC (~09:48 WIB) | Awan/Bayangan AOI: {cld:.2f}%"

        axs[row_idx, 0].imshow(tc, extent=ext)
        axs[row_idx, 0].set_title(f"True Color {y} (R=B4, G=B3, B=B2){info_str}", fontsize=9.5)
        _km_axes(axs[row_idx, 0])

        axs[row_idx, 1].imshow(fc, extent=ext)
        axs[row_idx, 1].set_title(f"False Color {y} (R=SWIR1, G=NIR, B=Red — air gelap){info_str}", fontsize=9.5)
        _km_axes(axs[row_idx, 1])

    axs[0, 0].legend(handles=[Patch(color="white", label="NoData (awan/bayangan QA_PIXEL)")], loc="lower left", fontsize=8)
    fig.suptitle("Eksplorasi Visual Citra Landsat 8: Komposit True Color vs False Color (2016 & 2026)", fontsize=12, fontweight="bold", y=0.98)
    return _finish(fig, "asis2_02_true_vs_false_color.png", rect=(0, 0.03, 1, 0.94))


def fig_histogram_diagnosis(audit_df: pd.DataFrame, cache: dict, years=C.YEARS):
    """Figur 3 Asis-2: Diagnosis mengapa histogram NDWI menumpuk di 1.0 vs MNDWI & ambang 0 vs Otsu."""
    fig, axs = plt.subplots(2, len(years), figsize=(13.5, 8.6))
    for col_idx, y in enumerate(years):
        row = audit_df.loc[audit_df.year == y].iloc[0]
        ndwi = cache[y]["ndwi"][cache[y]["valid"]]
        mndwi = cache[y]["mndwi"][cache[y]["valid"]]

        # Panel atas: NDWI (menunjukkan tumpukan di 1.0 akibat NIR < 0)
        ax_top = axs[0, col_idx]
        ax_top.hist(ndwi, bins=120, range=(-1, 1), color="#2b7bba", alpha=0.72, edgecolor="none")
        ax_top.axvline(0.0, color="black", lw=1.4, label="Ambang tetap = 0,0")
        ax_top.axvline(row["ndwi_otsu"], color="#d62728", ls="--", lw=1.6, label=f"Otsu = {row['ndwi_otsu']:.3f}")
        ax_top.annotate(
            f"Menumpuk di 1,0:\n{int(row['ndwi_eq_1_pixels']):,} px ({row['ndwi_eq_1_pct']:.1f}%)\n"
            f"karena SR_B5 (NIR) < 0\n({row['SR_B5_neg_pct']:.1f}% piksel)",
            xy=(0.98, ax_top.get_ylim()[1] * 0.65),
            xytext=(0.22, ax_top.get_ylim()[1] * 0.62),
            arrowprops={"arrowstyle": "->", "color": "#b91c1c", "lw": 1.3},
            fontsize=8,
            bbox={"boxstyle": "round,pad=0.3", "fc": "#fef2f2", "ec": "#dc2626"},
        )
        ax_top.set_title(f"NDWI {y} — Terjadi Tumpukan Artifisial di 1,0", fontsize=10, fontweight="bold")
        ax_top.set_xlabel("Nilai NDWI (-1 s/d 1)")
        ax_top.set_ylabel("Jumlah piksel")
        ax_top.grid(alpha=0.25)
        ax_top.legend(loc="upper left", fontsize=8)

        # Panel bawah: MNDWI (bersih, tidak menumpuk di 1.0)
        ax_bot = axs[1, col_idx]
        ax_bot.hist(mndwi, bins=120, range=(-1, 1), color="#0f766e", alpha=0.75, edgecolor="none")
        ax_bot.axvline(0.0, color="black", lw=1.6, label="Ambang tetap = 0,0 (DIPILIH)")
        ax_bot.axvline(row["mndwi_otsu"], color="#d62728", ls="--", lw=1.6, label=f"Otsu = {row['mndwi_otsu']:.3f} (bergeser ke puncak air)")
        ax_bot.text(
            -0.95,
            ax_bot.get_ylim()[1] * 0.68,
            f"MNDWI == 1,0: hanya {int(row['mndwi_eq_1_pixels']):,} px ({row['mndwi_eq_1_pct']:.2f}%)\n"
            f"SR_B6 (SWIR1) < 0: {row['SR_B6_neg_pct']:.2f}%\n"
            f"Ambang 0 lebih dekat lembah darat-air",
            fontsize=8,
            bbox={"boxstyle": "round,pad=0.3", "fc": "#f0fdfa", "ec": "#0f766e"},
        )
        ax_bot.set_title(f"MNDWI {y} — Distribusi Bersih (Dipakai Sebagai Indeks Utama)", fontsize=10, fontweight="bold")
        ax_bot.set_xlabel("Nilai MNDWI (-1 s/d 1)")
        ax_bot.set_ylabel("Jumlah piksel")
        ax_bot.grid(alpha=0.25)
        ax_bot.legend(loc="upper left", fontsize=8)

    fig.suptitle(
        "Diagnosis Histogram Indeks Air (Asistensi ke-2): Mengapa NDWI Menumpuk di 1,0 & Alasan Pemilihan MNDWI Ambang 0",
        fontsize=11.5,
        fontweight="bold",
        y=0.98,
    )
    return _finish(fig, "asis2_03_histogram_diagnosis_ndwi_mndwi.png", rect=(0, 0.03, 1, 0.94))


def evaluate_median_filter_sensitivity(cache: dict, years=C.YEARS) -> pd.DataFrame:
    """Uji sensitivitas opsional: filter median 3x3 pada MNDWI sebelum thresholding 0 dan Otsu."""
    rows = []
    fig, axs = plt.subplots(len(years), 3, figsize=(15, 5.2 * len(years)))
    cmap_bin = ListedColormap(["#c9a96e", "#2b7bba"])
    cmap_diff = ListedColormap(["#e5e7eb", "#d7301f", "#1a9641"])  # 0=sama, 1=air hanya tanpa median, 2=air hanya dgn median

    for row_idx, y in enumerate(years):
        mndwi = cache[y]["mndwi"]
        valid = cache[y]["valid"]
        prof = cache[y]["prof"]
        ext = _extent(prof)

        mndwi_med = _nan_safe_median_3x3(mndwi)
        otsu_raw = otsu_threshold(mndwi)
        otsu_med = otsu_threshold(mndwi_med)

        # Bandingkan mask air tanpa median vs dengan median 3x3 (keduanya memakai morfologi standar)
        for method, t_raw, t_med in [("zero", 0.0, 0.0), ("otsu", otsu_raw, otsu_med)]:
            w_raw = water_mask(mndwi, t_raw, clean=True)
            w_med = water_mask(mndwi_med, t_med, clean=True)
            agree_pct = float(100.0 * np.mean(w_raw[valid] == w_med[valid]))
            px_area_ha = C.PIXEL_SIZE_M ** 2 / 1e4
            rows.append({
                "year": y,
                "index": "MNDWI",
                "method": method,
                "threshold_no_median": round(t_raw, 4),
                "threshold_with_median3x3": round(t_med, 4),
                "water_ha_no_median": round(float(w_raw.sum() * px_area_ha), 2),
                "water_ha_with_median3x3": round(float(w_med.sum() * px_area_ha), 2),
                "diff_water_ha": round(float((int(w_med.sum()) - int(w_raw.sum())) * px_area_ha), 2),
                "pixel_agreement_pct": round(agree_pct, 3),
                "changed_pixels": int(np.sum(w_raw[valid] != w_med[valid])),
            })

            if method == "zero":
                diff_map = np.full(mndwi.shape, np.nan, dtype="float32")
                diff_map[valid] = 0
                diff_map[valid & w_raw & (~w_med)] = 1
                diff_map[valid & (~w_raw) & w_med] = 2

                m1 = np.where(valid, w_raw.astype(float), np.nan)
                m2 = np.where(valid, w_med.astype(float), np.nan)
                axs[row_idx, 0].imshow(m1, cmap=cmap_bin, vmin=0, vmax=1, extent=ext, interpolation="nearest")
                axs[row_idx, 0].set_title(f"{y} MNDWI > 0 Tanpa Median\n(Air: {w_raw.sum()*px_area_ha:.2f} ha)", fontsize=9.5)
                _km_axes(axs[row_idx, 0])

                axs[row_idx, 1].imshow(m2, cmap=cmap_bin, vmin=0, vmax=1, extent=ext, interpolation="nearest")
                axs[row_idx, 1].set_title(f"{y} Median 3x3 + MNDWI > 0\n(Air: {w_med.sum()*px_area_ha:.2f} ha)", fontsize=9.5)
                _km_axes(axs[row_idx, 1])

                axs[row_idx, 2].imshow(diff_map, cmap=cmap_diff, vmin=0, vmax=2, extent=ext, interpolation="nearest")
                axs[row_idx, 2].set_title(f"{y} Selisih Piksel\n(Kesesuaian: {agree_pct:.2f}% | Ubah: {int(np.sum(w_raw[valid] != w_med[valid]))} px)", fontsize=9.5)
                _km_axes(axs[row_idx, 2])

    axs[0, 2].legend(
        handles=[
            Patch(color="#e5e7eb", label="Sama"),
            Patch(color="#d7301f", label="Air hanya tanpa median"),
            Patch(color="#1a9641", label="Air hanya dengan median 3x3"),
        ],
        loc="lower left",
        fontsize=7.5,
    )
    fig.suptitle(
        "Uji Sensitivitas Filter Median 3x3 Sebelum Thresholding MNDWI > 0 (2016 & 2026)",
        fontsize=12,
        fontweight="bold",
        y=0.98,
    )
    _finish(fig, "asis2_04_median_filter_comparison.png", rect=(0, 0.03, 1, 0.94))

    df = pd.DataFrame(rows)
    df.to_csv(C.METRICS_DIR / "asis2_median_filter_sensitivity.csv", index=False)
    return df


def run(years=C.YEARS):
    C.ensure_dirs()
    audit_df, cache = audit_reflectance_and_histograms(years)
    p1 = fig_sr_reflectance_histograms(audit_df, cache, years)
    p2 = fig_true_vs_false_color(cache, years)
    p3 = fig_histogram_diagnosis(audit_df, cache, years)
    med_df = evaluate_median_filter_sensitivity(cache, years)
    return {
        "audit_df": audit_df,
        "median_df": med_df,
        "figures": [str(p1), str(p2), str(p3), str(C.FIGURES_DIR / "asis2_04_median_filter_comparison.png")],
    }


if __name__ == "__main__":
    out = run()
    print("=== AUDIT REFLEKTANSI & HISTOGRAM ===")
    print(out["audit_df"][[
        "year", "valid_pixels", "SR_B5_neg_pct", "ndwi_eq_1_pct", "SR_B6_neg_pct",
        "mndwi_eq_1_pct", "ndwi_otsu", "mndwi_otsu"
    ]].to_string(index=False))
    print("\n=== UJI SENSITIVITAS FILTER MEDIAN 3x3 ===")
    print(out["median_df"].to_string(index=False))
    print("\nFigur tersimpan:", out["figures"])
