"""Peta dan grafik. Semua figur memiliki judul, legenda/colorbar, satuan, tahun, dan atribusi."""
from __future__ import annotations

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch

from . import config as C

SRC_NOTE = f"Sumber: Landsat 8 OLI C2 L2 (USGS). {C.ATTRIBUTION}. CRS {C.TARGET_CRS}, piksel 30 m."


def _extent(prof):
    t = prof["transform"]
    return [t.c, t.c + t.a * prof["width"], t.f + t.e * prof["height"], t.f]


def _finish(fig, name):
    fig.text(0.01, 0.005, SRC_NOTE, fontsize=7, color="0.35")
    C.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    p = C.FIGURES_DIR / name
    fig.savefig(p, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return p


def _km_axes(ax):
    ax.set_xlabel("Easting (m)"); ax.set_ylabel("Northing (m)")
    ax.ticklabel_format(style="plain"); ax.tick_params(labelsize=7)


def rgb(year, stretch=(2, 98)):
    with rasterio.open(C.preprocessed_path(year)) as s:
        sr = s.read(); prof = s.profile
    img = np.dstack([sr[2], sr[1], sr[0]])
    lo, hi = np.nanpercentile(img, stretch)
    img = np.clip((img - lo) / (hi - lo), 0, 1)
    img[np.isnan(img)] = 1
    return img, prof


def fig_rgb_pair(years=C.YEARS):
    fig, axs = plt.subplots(1, len(years), figsize=(6 * len(years), 6))
    for ax, y in zip(axs, years):
        img, prof = rgb(y)
        ax.imshow(img, extent=_extent(prof)); ax.set_title(f"Komposit RGB true color {y} (SR_B4/B3/B2)")
        _km_axes(ax)
    axs[0].legend(handles=[Patch(color="white", label="NoData (awan/bayangan)")], loc="lower left", fontsize=7)
    fig.suptitle("Citra Landsat 8 hasil preprocessing - AOI Timbulsloko, Demak")
    return _finish(fig, "01_rgb_2016_2026.png")


def fig_indices(years=C.YEARS):
    fig, axs = plt.subplots(2, len(years), figsize=(6 * len(years), 11))
    for j, y in enumerate(years):
        for i, name in enumerate(["NDWI", "MNDWI"]):
            with rasterio.open(C.INDICES_DIR / f"landsat_{y}_{name}.tif") as s:
                a = s.read(1); prof = s.profile
            im = axs[i, j].imshow(a, cmap="RdYlBu", vmin=-1, vmax=1, extent=_extent(prof))
            axs[i, j].set_title(f"{name} {y}"); _km_axes(axs[i, j])
            fig.colorbar(im, ax=axs[i, j], shrink=0.7, label=f"{name} (tanpa satuan, -1..1)")
    fig.suptitle("Indeks air NDWI = (G-NIR)/(G+NIR) dan MNDWI = (G-SWIR1)/(G+SWIR1)")
    return _finish(fig, "02_ndwi_mndwi.png")


def fig_histograms(seg: pd.DataFrame, years=C.YEARS):
    fig, axs = plt.subplots(1, 2, figsize=(12, 4))
    for ax, name in zip(axs, ["NDWI", "MNDWI"]):
        for y, col in zip(years, ["tab:blue", "tab:red"]):
            with rasterio.open(C.INDICES_DIR / f"landsat_{y}_{name}.tif") as s:
                v = s.read(1); v = v[np.isfinite(v)]
            ax.hist(v, bins=150, alpha=0.5, color=col, label=f"{y}")
            thr = seg[(seg.year == y) & (seg["index"] == name) & (seg.method == "otsu")].threshold.iloc[0]
            ax.axvline(thr, color=col, ls="--", label=f"Otsu {y} = {thr:.3f}")
        ax.set_title(f"Histogram {name}"); ax.set_xlabel(f"Nilai {name}"); ax.set_ylabel("Jumlah piksel")
        ax.legend(fontsize=8)
    fig.suptitle("Distribusi nilai indeks dan ambang Otsu")
    return _finish(fig, "03_histogram_otsu.png")


def fig_masks(index="MNDWI", method="otsu", years=C.YEARS):
    cmap = ListedColormap(["#c9a96e", "#2b7bba"])
    fig, axs = plt.subplots(1, len(years), figsize=(6 * len(years), 6))
    for ax, y in zip(axs, years):
        with rasterio.open(C.MASKS_DIR / f"landsat_{y}_{index}_{method}_water.tif") as s:
            m = s.read(1).astype(float); prof = s.profile
        m[m == 255] = np.nan
        ax.imshow(m, cmap=cmap, vmin=0, vmax=1, extent=_extent(prof), interpolation="nearest")
        ax.set_title(f"Segmentasi daratan/perairan {y} ({index} {method})"); _km_axes(ax)
    axs[0].legend(handles=[Patch(color="#c9a96e", label="Daratan (0)"), Patch(color="#2b7bba", label="Perairan (1)"),
                           Patch(color="white", label="NoData")], loc="lower left", fontsize=8)
    return _finish(fig, f"04_mask_{index}_{method}.png")


def fig_shorelines(years=C.YEARS, transects=True):
    y0, y1 = years[0], years[-1]
    img, prof = rgb(y1)
    fig, ax = plt.subplots(figsize=(9, 9))
    ax.imshow(img, extent=_extent(prof))
    for y, col in [(y0, "yellow"), (y1, "red")]:
        gpd.read_file(C.SHORELINE_DIR / f"shoreline_{y}.geojson").plot(ax=ax, color=col, lw=1.2, label=f"Garis pantai {y}")
    if transects:
        t = gpd.read_file(C.SHORELINE_DIR / f"transects_{y0}_{y1}.geojson")
        t.plot(ax=ax, color="white", lw=0.3, alpha=0.5)
        ok = t.dropna(subset=["distance_m"])
        for yy, col in [(y0, "yellow"), (y1, "red")]:
            d = ok[f"dist_baseline_{yy}_m"]
            ax.scatter(ok.base_x + ok.lx * d, ok.base_y + ok.ly * d, s=6, color=col, edgecolor="k", lw=0.2, zorder=5)
        gpd.read_file(C.BASELINE_PATH).plot(ax=ax, color="cyan", lw=1.5, label="Baseline lepas pantai (DRAFT)")
        gpd.read_file(C.ZONES_PATH).boundary.plot(ax=ax, color="orange", lw=1, ls="--", label="Zona tanggul/tol (DRAFT)")
    ax.set_xlim(_extent(prof)[:2]); ax.set_ylim(_extent(prof)[2:])
    ax.legend(loc="lower left", fontsize=8); _km_axes(ax)
    ax.set_title(f"Garis pantai {y0} (kuning) vs {y1} (merah) di atas RGB {y1}\n"
                 "garis putih = transek tiap 100 m; titik = posisi garis pantai terluar per transek", fontsize=10)
    return _finish(fig, f"05_shoreline_{y0}_{y1}.png")


def fig_change(years=C.YEARS, kind="water", index="MNDWI", method="ambang 0"):
    y0, y1 = years[0], years[-1]
    with rasterio.open(C.MASKS_DIR / f"change_{y0}_{y1}_{index}_{kind}.tif") as s:
        c = s.read(1).astype(float); prof = s.profile
    c[c == 255] = np.nan
    cmap = ListedColormap(["#e8dcc0", "#a6cbe3", "#d7301f", "#1a9641"])
    fig, ax = plt.subplots(figsize=(9, 9))
    ax.imshow(c, cmap=cmap, vmin=0, vmax=3, extent=_extent(prof), interpolation="nearest")
    ax.legend(handles=[Patch(color=c_, label=l) for c_, l in zip(cmap.colors,
              ["Tetap daratan", "Tetap perairan", f"Daratan {y0} -> perairan {y1}", f"Perairan {y0} -> daratan {y1}"])],
              loc="lower left", fontsize=8)
    ax.set_title(f"Peta perubahan daratan/perairan {y0}-{y1} ({index} {method}, mask: {kind})"); _km_axes(ax)
    return _finish(fig, f"06_change_map_{kind}.png")


def fig_transects(years=C.YEARS):
    y0, y1 = years[0], years[-1]
    df = pd.read_csv(C.METRICS_DIR / f"transect_distances_{y0}_{y1}.csv")
    fig, ax = plt.subplots(figsize=(12, 4))
    colors = np.where(df.distance_m < 0, "#d7301f", "#1a9641")
    tol = df.zone.eq("tanggul_laut_tol")
    if tol.any():
        ax.axvspan(df.transect_id[tol].min() - 0.5, df.transect_id[tol].max() + 0.5, color="orange", alpha=0.15,
                   label="garis pantai 2026 di zona tanggul/tol (antropogenik)")
    ax.bar(df.transect_id, df.distance_m.fillna(0), color=colors, width=1.0)
    ax.axhline(0, color="k", lw=0.6)
    ax.set_xlabel(f"ID transek (jarak antar transek {C.TRANSECT_SPACING_M} m sepanjang baseline {y0})")
    ax.set_ylabel("Pergeseran garis pantai (m)")
    ax.set_title(f"Pergeseran garis pantai {y0}-{y1} per transek (negatif/merah = mundur ke darat, "
                 f"positif/hijau = maju ke laut; kosong = tidak terukur)", fontsize=9)
    ax.set_xlabel(f"ID transek (dari barat daya ke timur laut, jarak antar transek {C.TRANSECT_SPACING_M} m)")
    if tol.any():
        ax.legend(fontsize=8)
    return _finish(fig, f"07_transect_distance_{y0}_{y1}.png")
