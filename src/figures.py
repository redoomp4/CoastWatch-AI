"""Peta dan grafik. Semua figur memiliki judul, legenda/colorbar, satuan, tahun, dan atribusi."""
from __future__ import annotations

import inspect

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


def _finish(fig, name, rect=(0, 0.04, 1, 0.94), wspace=None, hspace=None):
    try:
        fig.tight_layout(rect=rect)
    except Exception:
        pass
    if wspace is not None or hspace is not None:
        fig.subplots_adjust(wspace=wspace, hspace=hspace)
    fig.text(0.01, 0.008, SRC_NOTE, fontsize=7, color="0.35")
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
    fig, axs = plt.subplots(2, len(years), figsize=(7.2 * len(years), 11))
    for j, y in enumerate(years):
        for i, name in enumerate(["NDWI", "MNDWI"]):
            with rasterio.open(C.INDICES_DIR / f"landsat_{y}_{name}.tif") as s:
                a = s.read(1); prof = s.profile
            im = axs[i, j].imshow(a, cmap="RdYlBu", vmin=-1, vmax=1, extent=_extent(prof))
            axs[i, j].set_title(f"{name} {y}"); _km_axes(axs[i, j])
            fig.colorbar(im, ax=axs[i, j], shrink=0.72, pad=0.03, label=f"{name} (tanpa satuan, -1..1)")
    fig.suptitle("Indeks air NDWI = (G-NIR)/(G+NIR) dan MNDWI = (G-SWIR1)/(G+SWIR1)", y=0.98)
    return _finish(fig, "02_ndwi_mndwi.png", rect=(0, 0.03, 1, 0.95), wspace=0.35, hspace=0.25)


def fig_histograms(seg: pd.DataFrame, years=C.YEARS):
    fig, axs = plt.subplots(1, 2, figsize=(13, 4.6))
    for ax, name in zip(axs, ["NDWI", "MNDWI"]):
        for y, col in zip(years, ["tab:blue", "tab:red"]):
            with rasterio.open(C.INDICES_DIR / f"landsat_{y}_{name}.tif") as s:
                v = s.read(1); v = v[np.isfinite(v)]
            ax.hist(v, bins=150, alpha=0.5, color=col, label=f"{y}")
            thr = seg[(seg.year == y) & (seg["index"] == name) & (seg.method == "otsu")].threshold.iloc[0]
            ax.axvline(thr, color=col, ls="--", lw=1.5, label=f"Otsu {y} = {thr:.3f}")
        ax.axvline(0.0, color="black", ls="-", lw=1.2, label="Ambang tetap = 0.0")
        ax.set_title(f"Histogram {name}"); ax.set_xlabel(f"Nilai {name}"); ax.set_ylabel("Jumlah piksel")
        ax.legend(fontsize=8)
    fig.suptitle("Distribusi nilai indeks, ambang Otsu, dan ambang tetap 0", y=0.99)
    return _finish(fig, "03_histogram_otsu.png", rect=(0, 0.07, 1, 0.93))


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
    fig, ax = plt.subplots(figsize=(13, 4.8))

    # Arsiran zona tanggul/tol mengikuti klasifikasi zona aktual per segmen kontigu (bukan min..max)
    tol_mask = df.zone.eq("tanggul_laut_tol").values
    ids = df.transect_id.values
    labeled_tol = False
    start = None
    for idx, is_tol in enumerate(np.append(tol_mask, False)):
        if is_tol and start is None:
            start = ids[idx]
        elif not is_tol and start is not None:
            end = ids[idx - 1]
            ax.axvspan(start - 0.5, end + 0.5, color="orange", alpha=0.16,
                       label="Zona tanggul/tol (antropogenik)" if not labeled_tol else None)
            labeled_tol = True
            start = None

    valid = df.distance_m.notna()
    ret = valid & (df.distance_m < 0)
    adv = valid & (df.distance_m > 0)
    zero = valid & (df.distance_m == 0)
    unm = ~valid

    if ret.any():
        ax.bar(df.loc[ret, "transect_id"], df.loc[ret, "distance_m"], color="#d7301f", width=0.95,
               label=f"Mundur ke darat (n={int(ret.sum())})")
    if adv.any():
        ax.bar(df.loc[adv, "transect_id"], df.loc[adv, "distance_m"], color="#1a9641", width=0.95,
               label=f"Maju ke laut (n={int(adv.sum())})")
    if zero.any():
        ax.scatter(df.loc[zero, "transect_id"], np.zeros(int(zero.sum())), color="navy", s=18, zorder=5,
                   label=f"Stabil 0 m (n={int(zero.sum())})")
    if unm.any():
        ax.scatter(df.loc[unm, "transect_id"], np.zeros(int(unm.sum())), marker="x", color="0.35", s=26, zorder=6,
                   label=f"Tidak terukur / NaN (n={int(unm.sum())})")

    ax.axhline(0, color="k", lw=0.7)
    ax.set_xlim(-1, len(df))
    ax.set_ylabel("Pergeseran garis pantai NSM (m)")
    ax.set_title(f"Pergeseran garis pantai {y0}-{y1} per transek (NSM aktual; silang abu-abu = tidak terukur, bukan 0 m)", fontsize=9.5)
    ax.set_xlabel(f"ID transek (0..{len(df)-1}, dari barat daya ke timur laut, spasi {C.TRANSECT_SPACING_M} m)")
    ax.legend(loc="lower right", fontsize=7.5, ncol=2)
    return _finish(fig, f"07_transect_distance_{y0}_{y1}.png", rect=(0, 0.08, 1, 0.96))


def fig_before_after_comparison(years=C.YEARS):
    """Perbandingan visual sebelum segmentasi (RGB) vs sesudah segmentasi (MNDWI zero, MNDWI Otsu, NDWI zero)."""
    cmap = ListedColormap(["#c9a96e", "#2b7bba"])
    panels = [("MNDWI", "zero", "MNDWI > 0 (Utama)"),
              ("MNDWI", "otsu", "MNDWI Otsu"),
              ("NDWI", "zero", "NDWI > 0")]
    fig, axs = plt.subplots(len(years), 4, figsize=(18, 4.8 * len(years)))
    for i, y in enumerate(years):
        img, prof = rgb(y)
        ext = _extent(prof)
        axs[i, 0].imshow(img, extent=ext)
        axs[i, 0].set_title(f"RGB Sebelum Segmentasi {y}", fontsize=10)
        _km_axes(axs[i, 0])
        for j, (idx_name, method, label) in enumerate(panels, start=1):
            with rasterio.open(C.MASKS_DIR / f"landsat_{y}_{idx_name}_{method}_water.tif") as s:
                m = s.read(1).astype(float)
            m[m == 255] = np.nan
            axs[i, j].imshow(m, cmap=cmap, vmin=0, vmax=1, extent=ext, interpolation="nearest")
            axs[i, j].set_title(f"{label} {y}", fontsize=10)
            _km_axes(axs[i, j])
    axs[0, 1].legend(handles=[Patch(color="#c9a96e", label="Daratan (0)"),
                              Patch(color="#2b7bba", label="Perairan (1)"),
                              Patch(color="white", label="NoData")], loc="lower left", fontsize=7)
    fig.suptitle("Evaluasi visual sebelum & sesudah segmentasi: MNDWI (>0 vs Otsu) dan NDWI (>0)", y=0.98)
    return _finish(fig, "04b_before_after_ndwi_mndwi.png", rect=(0, 0.04, 1, 0.95), wspace=0.25, hspace=0.25)


def fig_change_summary_chart(years=C.YEARS):
    """Grafik ringkasan luas perubahan global & per zona (ha) serta distribusi NSM per zona."""
    y0, y1 = years[0], years[-1]
    area_df = pd.read_csv(C.METRICS_DIR / f"area_change_{y0}_{y1}.csv").set_index("mask")
    w = area_df.loc["water"]
    tr = pd.read_csv(C.METRICS_DIR / f"transect_distances_{y0}_{y1}.csv").dropna(subset=["distance_m"])

    fig, axs = plt.subplots(1, 3, figsize=(17.5, 5.2))
    cats = ["Tetap\ndaratan", "Tetap\nperairan", f"Daratan {y0} ->\nperairan {y1}", f"Perairan {y0} ->\ndaratan {y1}"]
    vals = [w["stable_land_ha"], w["stable_water_ha"], w["land_to_water_ha"], w["water_to_land_ha"]]
    cols = ["#c9a96e", "#2b7bba", "#d7301f", "#1a9641"]
    bars = axs[0].bar(cats, vals, color=cols)
    for b, v in zip(bars, vals):
        axs[0].text(b.get_x() + b.get_width() / 2, v + 120, f"{v:,.1f} ha", ha="center", va="bottom", fontsize=8)
    axs[0].set_ylim(0, max(vals) * 1.14)
    axs[0].set_ylabel("Luas wilayah (hektare)")
    axs[0].set_title(f"Luas perubahan global {y0}-{y1}\n(MNDWI > 0, valid {w['valid_area_ha']:,.1f} ha)", fontsize=9.5)

    # Panel tengah: perbandingan perubahan daratan vs perairan Global vs Per Zona
    if "water_pesisir_alami" in area_df.index and "water_tanggul_laut_tol" in area_df.index:
        grp_keys = ["water", "water_pesisir_alami", "water_tanggul_laut_tol"]
        grp_labels = ["Global\n(seluruh AOI)", "Pesisir alami\n(luar zona tol)", "Zona tanggul\nlaut / tol (DRAFT)"]
        l2w = [area_df.loc[k, "land_to_water_ha"] for k in grp_keys]
        w2l = [area_df.loc[k, "water_to_land_ha"] for k in grp_keys]
        x_pos = np.arange(len(grp_keys))
        bw = 0.35
        b1 = axs[1].bar(x_pos - bw / 2, l2w, width=bw, color="#d7301f", label="Daratan -> perairan")
        b2 = axs[1].bar(x_pos + bw / 2, w2l, width=bw, color="#1a9641", label="Perairan -> daratan")
        for b in list(b1) + list(b2):
            v = b.get_height()
            axs[1].text(b.get_x() + b.get_width() / 2, v + 5, f"{v:.1f}", ha="center", va="bottom", fontsize=8)
        axs[1].set_xticks(x_pos); axs[1].set_xticklabels(grp_labels, fontsize=8.5)
        axs[1].set_ylim(0, max(l2w + w2l) * 1.16)
        axs[1].set_ylabel("Luas perubahan (hektare)")
        axs[1].set_title("Perbandingan luas perubahan:\nGlobal vs Pesisir Alami vs Zona Tol", fontsize=9.5)
        axs[1].legend(fontsize=8)

    z_order = ["pesisir_alami", "tanggul_laut_tol"]
    z_labels = ["Pesisir alami\n(non-tol)", "Zona tanggul\nlaut / tol"]
    data = [tr.loc[tr.zone == z, "distance_m"].values for z in z_order]
    _bp_kw = {"tick_labels": z_labels} if "tick_labels" in inspect.signature(axs[2].boxplot).parameters else {"labels": z_labels}
    bp = axs[2].boxplot(data, patch_artist=True, widths=0.45, **_bp_kw)
    for patch, col in zip(bp["boxes"], ["#6baed6", "#fdae6b"]):
        patch.set_facecolor(col)
    axs[2].axhline(0, color="k", lw=0.8, ls="--")
    for idx_z, d in enumerate(data, start=1):
        med = np.median(d) if len(d) else 0
        mean = np.mean(d) if len(d) else 0
        axs[2].text(idx_z + 0.25, med, f"n={len(d)}\nmed={med:+.0f} m\nmean={mean:+.0f} m",
                    va="center", fontsize=8, bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="0.7"))
    axs[2].set_xlim(0.5, 2.8)
    axs[2].set_ylabel("Pergeseran garis pantai NSM (m)")
    axs[2].set_title(f"Distribusi NSM {y0}-{y1} per zona\n(+ maju ke laut, - mundur ke darat)", fontsize=9.5)

    fig.suptitle(f"Ringkasan kuantitatif perubahan pesisir Timbulsloko–Sayung ({y0}-{y1})", y=0.98)
    return _finish(fig, f"08_summary_charts_{y0}_{y1}.png", rect=(0, 0.06, 1, 0.94))


def fig_zone_baseline_validation(years=C.YEARS):
    """Peta validasi geospasial: baseline, seluruh 103 transek berlabel ID & zona, zona DRAFT,
    serta konteks pulau lepas pantai 2016 untuk tinjauan persetujuan manusia."""
    from shapely.geometry import Polygon
    y0, y1 = years[0], years[-1]
    img, prof = rgb(y1)
    tr = gpd.read_file(C.SHORELINE_DIR / f"transects_{y0}_{y1}.geojson")
    base = gpd.read_file(C.BASELINE_PATH).to_crs(prof["crs"])
    zones = gpd.read_file(C.ZONES_PATH).to_crs(prof["crs"])

    # Poligon rekomendasi koridor tanggul/tol (hanya visualisasi rekomendasi untuk persetujuan manusia)
    rec_poly = Polygon([
        (438105, -768285), (438105, -767200), (441500, -765450),
        (443400, -764920), (444500, -765250), (446000, -766600),
        (446000, -768285), (438105, -768285),
    ])

    fig, ax = plt.subplots(figsize=(10.5, 10))
    ax.imshow(img, extent=_extent(prof))
    gpd.read_file(C.SHORELINE_DIR / f"shoreline_{y0}.geojson").plot(ax=ax, color="yellow", lw=0.9, alpha=0.8, label=f"Garis pantai {y0}")
    gpd.read_file(C.SHORELINE_DIR / f"shoreline_{y1}.geojson").plot(ax=ax, color="red", lw=1.0, alpha=0.9, label=f"Garis pantai {y1}")

    tr[tr.zone == "tanggul_laut_tol"].plot(ax=ax, color="#ff9900", lw=0.65, alpha=0.65, label="Transek zona tanggul/tol")
    tr[tr.zone == "pesisir_alami"].plot(ax=ax, color="#66d9ff", lw=0.55, alpha=0.45, label="Transek pesisir alami")
    base.plot(ax=ax, color="cyan", lw=2.0, label="Baseline lepas pantai (DRAFT)")
    zones.boundary.plot(ax=ax, color="orange", lw=1.6, ls="--", label="Batas zona tanggul/tol (DRAFT saat ini)")
    gpd.GeoSeries([rec_poly], crs=prof["crs"]).boundary.plot(
        ax=ax, color="lime", lw=1.8, ls="-.", label="Rekomendasi revisi batas koridor tol (untuk persetujuan)")

    # Tandai titik hit 2016 yang terpisah perairan >= 1 km & label ID transek tanpa tumpang tindih
    key_ids = set(range(0, len(tr), 10)) | {29, 38, 44, 48, 55, 92, 102}
    for _, r in tr.iterrows():
        tid = int(r.transect_id)
        if tid in key_ids:
            off_x = -260 if tid in {29, 38, 44, 48} else -110
            off_y = 140 if tid in {30, 44, 92} else 70
            ax.text(r.base_x + off_x, r.base_y + off_y, f"T{tid}", fontsize=6.5, color="white",
                    bbox=dict(boxstyle="round,pad=0.12", fc="black", alpha=0.6, lw=0))
        if r.get("offshore_island_2016") and np.isfinite(r[f"dist_baseline_{y0}_m"]):
            d = r[f"dist_baseline_{y0}_m"]
            ax.scatter(r.base_x + r.lx * d, r.base_y + r.ly * d, s=16, color="magenta", edgecolor="k", lw=0.3, zorder=6)

    ax.scatter([], [], s=24, color="magenta", edgecolor="k", label="Hit 2016 terpisah perairan >= 1 km (pulau/tambak)")
    ax.set_xlim(_extent(prof)[:2]); ax.set_ylim(_extent(prof)[2:])
    ax.legend(loc="lower left", fontsize=7.5, framealpha=0.88); _km_axes(ax)
    ax.set_title("Validasi Geospasial: Baseline, 103 Transek, Zona DRAFT vs Rekomendasi Koridor Tol", fontsize=10.5)
    return _finish(fig, "09_zone_baseline_validation.png")


def generate_all_stage2(seg: pd.DataFrame | None = None, years=C.YEARS) -> list:
    if seg is None:
        seg = pd.read_csv(C.METRICS_DIR / "segmentation_thresholds.csv")
    paths = [
        fig_rgb_pair(years),
        fig_indices(years),
        fig_histograms(seg, years),
        fig_masks("MNDWI", "zero", years),
        fig_masks("MNDWI", "otsu", years),
        fig_masks("NDWI", "zero", years),
        fig_masks("NDWI", "otsu", years),
        fig_before_after_comparison(years),
        fig_shorelines(years, transects=True),
        fig_change(years, kind="water"),
        fig_change(years, kind="sea"),
        fig_transects(years),
        fig_change_summary_chart(years),
        fig_zone_baseline_validation(years),
    ]
    return paths


if __name__ == "__main__":
    for p in generate_all_stage2():
        print("tersimpan:", p)
