"""Tahap 6: visualisasi Sentinel-2 (RGB, NDWI/MNDWI, SCL & masking, klasifikasi air-daratan,
histogram threshold, perbandingan 2016 vs 2026, dan perbandingan dengan Landsat)."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import rasterio  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from rasterio.plot import plotting_extent  # noqa: E402
from rasterio.warp import Resampling, reproject  # noqa: E402

from . import config as C  # noqa: E402
from . import sentinel2_config as S2  # noqa: E402

YEARS = S2.YEARS
F = S2.S2_FIGURES_DIR


def _r(path, band=None):
    with rasterio.open(path) as s:
        return (s.read(band) if band else s.read()), s


def _km(ax):
    ax.ticklabel_format(useOffset=False, style="plain")
    ax.set_xticks([]); ax.set_yticks([])


def rgb_stretch(sr, lo, hi):
    rgb = np.stack([sr[2], sr[1], sr[0]], -1)  # B04,B03,B02
    out = np.clip((rgb - lo) / (hi - lo), 0, 1)
    out[~np.all(np.isfinite(rgb), -1)] = 0.6  # NoData abu-abu
    return out


def fig_rgb():
    srs = {y: _r(S2.preprocessed_10m_path(y)) for y in YEARS}
    allv = np.concatenate([srs[y][0][:3][np.isfinite(srs[y][0][:3])] for y in YEARS])
    lo, hi = np.percentile(allv, [2, 98])
    meta = pd.read_csv(S2.S2_METADATA_CSV, dtype=str).set_index("year")
    fig, axs = plt.subplots(1, 2, figsize=(13, 6.5))
    for ax, y in zip(axs, YEARS):
        sr, s = srs[y]
        ax.imshow(rgb_stretch(sr, lo, hi), extent=plotting_extent(s)); _km(ax)
        ax.set_title(f"Sentinel-2 L2A {y} — RGB (B4,B3,B2) 10 m\n{meta.loc[str(y), 'date_acquired']} (baseline {meta.loc[str(y), 'processing_baseline']})")
    fig.suptitle(f"Komposit warna asli (stretch bersama 2–98%: {lo:.3f}–{hi:.3f}); abu-abu = NoData/termasking")
    fig.text(0.01, 0.008, f"Sumber: {S2.S2_ATTRIBUTION}. CRS {S2.TARGET_CRS}, piksel 10 m.", fontsize=7, color="0.35")
    fig.tight_layout(rect=(0, 0.04, 1, 0.95)); fig.savefig(F / "s2_01_rgb_2016_2026.png", dpi=130); plt.close(fig)


def fig_indices():
    fig, axs = plt.subplots(2, 2, figsize=(12, 11))
    for j, y in enumerate(YEARS):
        for i, name in enumerate(["NDWI", "MNDWI"]):
            a, s = _r(S2.S2_INDICES_DIR / f"s2_{y}_{name}.tif", 1)
            cm = plt.get_cmap("RdBu").copy(); cm.set_bad("0.6")
            im = axs[i, j].imshow(a, cmap=cm, vmin=-1, vmax=1, extent=plotting_extent(s)); _km(axs[i, j])
            res = "10 m" if name == "NDWI" else "grid 10 m (efektif 20 m)"
            axs[i, j].set_title(f"{name} S2 {y} — {res}", fontsize=10)
    fig.colorbar(im, ax=axs, shrink=0.6, label="nilai indeks (abu-abu = NoData)")
    fig.text(0.01, 0.008, f"Sumber: {S2.S2_ATTRIBUTION}. CRS {S2.TARGET_CRS}.", fontsize=7, color="0.35")
    fig.savefig(F / "s2_02_ndwi_mndwi.png", dpi=120, bbox_inches="tight"); plt.close(fig)


SCL_COLORS = {0: "#000000", 1: "#ff0000", 2: "#404040", 3: "#7a4b00", 4: "#2ca02c", 5: "#d8b365", 6: "#1f78b4",
              7: "#b0b0b0", 8: "#e0e0e0", 9: "#ffffff", 10: "#ff7fbf", 11: "#00ffff"}


def fig_scl():
    cmap = ListedColormap([SCL_COLORS[k] for k in range(12)])
    fig, axs = plt.subplots(2, 2, figsize=(12, 12))
    for j, y in enumerate(YEARS):
        scl, s = _r(S2.scl_10m_path(y), 1)
        sm = np.ma.masked_equal(scl, 255)
        axs[0, j].imshow(sm, cmap=cmap, vmin=-0.5, vmax=11.5, interpolation="nearest", extent=plotting_extent(s))
        axs[0, j].set_title(f"SCL Sentinel-2 {y} (AOI)"); _km(axs[0, j])
        v, _ = _r(S2.valid_mask_10m_path(y), 1)
        disp = np.where(scl == 255, 2, v)
        axs[1, j].imshow(disp, cmap=ListedColormap(["#d62728", "#2ca02c", "white"]), vmin=0, vmax=2,
                         interpolation="nearest", extent=plotting_extent(s)); _km(axs[1, j])
        axs[1, j].set_title(f"Mask valid {y}: hijau = valid, merah = termasking ({(v[scl != 255] == 0).mean():.2%})")
    h = [Patch(color=SCL_COLORS[k], label=f"{k} {S2.SCL_CLASS_NAMES[k]}") for k in range(12)]
    fig.legend(handles=h, loc="lower center", bbox_to_anchor=(0.5, 0.03), ncol=4, fontsize=8)
    fig.text(0.01, 0.006, f"Sumber: {S2.S2_ATTRIBUTION}. CRS {S2.TARGET_CRS}.", fontsize=7, color="0.35")
    fig.tight_layout(rect=(0, 0.10, 1, 1)); fig.savefig(F / "s2_03_scl_valid_mask.png", dpi=110); plt.close(fig)


def fig_classification():
    cls = {y: _r(S2.S2_MASKS_DIR / f"s2_{y}_MNDWI_zero_water.tif", 1) for y in YEARS}
    cmap = ListedColormap(["#c8a165", "#2b7bba", "#9e9e9e"])
    fig, axs = plt.subplots(1, 3, figsize=(18, 7.5))
    for ax, y in zip(axs, YEARS):
        a, s = cls[y]
        ax.imshow(np.where(a == 255, 2, a), cmap=cmap, vmin=0, vmax=2, interpolation="nearest",
                  extent=plotting_extent(s)); _km(ax)
        ax.set_title(f"Klasifikasi awal MNDWI > 0 — {y}\n(tanpa morfologi; abu-abu = NoData)")
    a0, a1 = cls[YEARS[0]][0], cls[YEARS[1]][0]
    ch = np.full(a0.shape, 4, "uint8")
    both = (a0 != 255) & (a1 != 255)
    ch[both & (a0 == 0) & (a1 == 0)] = 0
    ch[both & (a0 == 1) & (a1 == 1)] = 1
    ch[both & (a0 == 0) & (a1 == 1)] = 2
    ch[both & (a0 == 1) & (a1 == 0)] = 3
    cm2 = ListedColormap(["#e8d9b5", "#a6cee3", "#e31a1c", "#33a02c", "#9e9e9e"])
    axs[2].imshow(ch, cmap=cm2, vmin=-0.5, vmax=4.5, interpolation="nearest", extent=plotting_extent(cls[2016][1]))
    _km(axs[2]); axs[2].set_title("Perbandingan visual 2016 → 2026 (MNDWI > 0)")
    px = 0.01  # ha per piksel 10 m
    h = [Patch(color="#e8d9b5", label="darat→darat"), Patch(color="#a6cee3", label="air→air"),
         Patch(color="#e31a1c", label=f"darat→air ({(ch == 2).sum() * px:.0f} ha)"),
         Patch(color="#33a02c", label=f"air→darat ({(ch == 3).sum() * px:.0f} ha)"),
         Patch(color="#9e9e9e", label="NoData salah satu tahun")]
    axs[2].legend(handles=h, loc="lower left", fontsize=8)
    fig.text(0.01, 0.008, f"Sumber: {S2.S2_ATTRIBUTION}. CRS {S2.TARGET_CRS}.", fontsize=7, color="0.35")
    fig.tight_layout(rect=(0, 0.04, 1, 0.97)); fig.savefig(F / "s2_04_classification_2016_2026.png", dpi=120); plt.close(fig)


def fig_hist():
    st = pd.read_csv(S2.S2_METRICS_DIR / "s2_index_stats.csv")
    fig, axs = plt.subplots(1, 2, figsize=(13, 4.5), sharey=True)
    for ax, y in zip(axs, YEARS):
        for name, col in [("NDWI", "#7f7f7f"), ("MNDWI", "#1f77b4")]:
            a, _ = _r(S2.S2_INDICES_DIR / f"s2_{y}_{name}.tif", 1)
            ax.hist(a[np.isfinite(a)], bins=200, range=(-1, 1), histtype="step", color=col, label=name, density=True)
            o = st[(st.year == y) & (st["index"] == name)].otsu_threshold.iloc[0]
            ax.axvline(o, color=col, ls=":", label=f"Otsu {name} = {o:.3f}")
        ax.axvline(0, color="k", ls="--", label="threshold 0")
        ax.set_title(f"Histogram indeks Sentinel-2 {y}"); ax.set_xlabel("nilai indeks"); ax.legend(fontsize=8)
    axs[0].set_ylabel("densitas")
    fig.text(0.01, 0.008, f"Sumber: {S2.S2_ATTRIBUTION}. CRS {S2.TARGET_CRS}.", fontsize=7, color="0.35")
    fig.tight_layout(rect=(0, 0.04, 1, 1)); fig.savefig(F / "s2_05_histogram_threshold.png", dpi=120); plt.close(fig)


def fig_landsat_compare():
    fig, axs = plt.subplots(2, 3, figsize=(17, 11))
    cm = plt.get_cmap("RdBu").copy(); cm.set_bad("0.6")
    for i, y in enumerate(YEARS):
        ls, sl = _r(C.INDICES_DIR / f"landsat_{y}_MNDWI.tif", 1)
        s2, ss = _r(S2.S2_INDICES_DIR / f"s2_{y}_MNDWI.tif", 1)
        s2_30 = np.full(ls.shape, np.nan, "float32")
        reproject(s2, s2_30, src_transform=ss.transform, src_crs=ss.crs, src_nodata=np.nan,
                  dst_transform=sl.transform, dst_crs=sl.crs, dst_nodata=np.nan, resampling=Resampling.average)
        axs[i, 0].imshow(ls, cmap=cm, vmin=-1, vmax=1, extent=plotting_extent(sl))
        axs[i, 0].set_title(f"MNDWI Landsat 8 {y} (30 m)")
        axs[i, 1].imshow(s2, cmap=cm, vmin=-1, vmax=1, extent=plotting_extent(ss))
        axs[i, 1].set_title(f"MNDWI Sentinel-2 {y} (grid 10 m, efektif 20 m)")
        d = np.full(ls.shape, 4, "uint8")
        ok = np.isfinite(ls) & np.isfinite(s2_30)
        ws, wl = s2_30 > 0, ls > 0
        d[ok & ws & wl] = 1; d[ok & ~ws & ~wl] = 0; d[ok & ws & ~wl] = 2; d[ok & ~ws & wl] = 3
        axs[i, 2].imshow(d, cmap=ListedColormap(["#e8d9b5", "#a6cee3", "#e31a1c", "#ff7f00", "#9e9e9e"]),
                         vmin=-0.5, vmax=4.5, interpolation="nearest", extent=plotting_extent(sl))
        axs[i, 2].set_title(f"Kesesuaian MNDWI>0 di grid 30 m {y}: {(ws[ok] == wl[ok]).mean():.2%}")
        for ax in axs[i]:
            _km(ax)
    h = [Patch(color="#e8d9b5", label="darat (keduanya)"), Patch(color="#a6cee3", label="air (keduanya)"),
         Patch(color="#e31a1c", label="air hanya di S2"), Patch(color="#ff7f00", label="air hanya di Landsat"),
         Patch(color="#9e9e9e", label="NoData")]
    fig.legend(handles=h, loc="lower center", bbox_to_anchor=(0.5, 0.03), ncol=5)
    fig.text(0.01, 0.006, f"Sumber: {S2.S2_ATTRIBUTION}; {C.ATTRIBUTION}. CRS {S2.TARGET_CRS}.", fontsize=7, color="0.35")
    fig.tight_layout(rect=(0, 0.07, 1, 1)); fig.savefig(F / "s2_06_vs_landsat_mndwi.png", dpi=110); plt.close(fig)


def run():
    F.mkdir(parents=True, exist_ok=True)
    for f in [fig_rgb, fig_indices, fig_scl, fig_classification, fig_hist, fig_landsat_compare]:
        f()
    return sorted(p.name for p in F.glob("s2_*.png"))


if __name__ == "__main__":
    print(run())
