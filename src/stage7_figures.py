"""Tahap 7: 7 figur visualisasi untuk deteksi tepi, kontur Sentinel-2 vs Landsat, Chain Code, dan Fourier Descriptor."""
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
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
from rasterio.plot import plotting_extent

from . import config as C
from . import contour_representations as CR
from . import edge_detection as ED
from . import figures as F_LS
from . import sentinel2_config as S2
from . import sentinel2_figures as F_S2

FIG7_DIR = C.FIGURES_DIR / "stage7"


def _ext(src):
    return plotting_extent(src)


def _rgb_s2(year: int):
    with rasterio.open(S2.preprocessed_10m_path(year)) as src:
        sr = src.read()
        ext = _ext(src)
    v = sr[:3][np.isfinite(sr[:3])]
    lo, hi = np.percentile(v, [2, 98])
    return F_S2.rgb_stretch(sr, lo, hi), ext


def _rgb_ls(year: int):
    img, prof = F_LS.rgb(year)
    t = prof["transform"]
    ext = [t.c, t.c + t.a * prof["width"], t.f + t.e * prof["height"], t.f]
    return img, ext


def _read_band(path):
    with rasterio.open(path) as src:
        return src.read(1), _ext(src), src.transform


def _style_map_ax(ax, title: str):
    ax.set_title(title, fontsize=9)
    ax.set_xticks([])
    ax.set_yticks([])


def _save_fig(fig, name: str, footer: str, rect=(0, 0.05, 1, 0.94), h_pad: float | None = None) -> str:
    FIG7_DIR.mkdir(parents=True, exist_ok=True)
    fig.text(0.01, 0.008, footer, fontsize=7.5, color="0.35")
    if h_pad is not None:
        fig.tight_layout(rect=rect, h_pad=h_pad)
    else:
        fig.tight_layout(rect=rect)
    out = FIG7_DIR / name
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out.as_posix()


def _fig_edge_sensor(sensor_label: str, prefix: str, idx_dir, px_m: int, sigma: float, out_name: str, source_txt: str) -> str:
    fig, axs = plt.subplots(2, 4, figsize=(16, 8.2))
    bin_cmap = ListedColormap(["#111827", "#facc15"])
    morph_cmap = ListedColormap(["#111827", "#22d3ee"])

    for r_i, y in enumerate(S2.YEARS):
        mndwi, ext, _ = _read_band(idx_dir / f"{prefix}_{y}_MNDWI.tif")
        smag, _, _ = _read_band(ED.EDGES_DIR / f"{prefix}_{y}_sobel_mag.tif")
        sbin, _, _ = _read_band(ED.EDGES_DIR / f"{prefix}_{y}_sobel_bin.tif")
        canny, _, _ = _read_band(ED.EDGES_DIR / f"{prefix}_{y}_canny.tif")
        morph, _, _ = _read_band(ED.EDGES_DIR / f"{prefix}_{y}_morph_edge.tif")

        # Panel 1: MNDWI kontinu
        cm_m = plt.get_cmap("RdBu").copy()
        cm_m.set_bad("0.85")
        axs[r_i, 0].imshow(mndwi, cmap=cm_m, vmin=-1, vmax=1, extent=ext)
        _style_map_ax(axs[r_i, 0], f"{y}: MNDWI Kontinu ({px_m} m)")

        # Panel 2: Sobel Gradient Magnitude
        cm_s = plt.get_cmap("magma").copy()
        cm_s.set_bad("0.85")
        vmax = float(np.nanpercentile(smag, 99)) if np.isfinite(smag).any() else 0.5
        axs[r_i, 1].imshow(smag, cmap=cm_s, vmin=0, vmax=max(vmax, 0.2), extent=ext)
        _style_map_ax(axs[r_i, 1], f"{y}: Gradien Sobel |G| (abu = NoData)")

        # Panel 3: Canny Edges
        c_disp = np.where(canny == 255, np.nan, canny.astype(float))
        cm_b = bin_cmap.copy()
        cm_b.set_bad("0.85")
        axs[r_i, 2].imshow(c_disp, cmap=cm_b, vmin=0, vmax=1, extent=ext, interpolation="nearest")
        _style_map_ax(axs[r_i, 2], f"{y}: Tepi Canny (sigma={sigma})")

        # Panel 4: Batas Morfologi Laut vs Sobel Bin overlay
        m_disp = np.where(morph == 255, np.nan, morph.astype(float))
        cm_mo = morph_cmap.copy()
        cm_mo.set_bad("0.85")
        axs[r_i, 3].imshow(m_disp, cmap=cm_mo, vmin=0, vmax=1, extent=ext, interpolation="nearest")
        _style_map_ax(axs[r_i, 3], f"{y}: Batas Morfologi Laut-Daratan")

    handles = [
        Patch(color="#facc15", label="Tepi Canny (semua tepi air/tambak/daratan)"),
        Patch(color="#22d3ee", label="Batas morfologi laut terbuka (4-tetangga)"),
        Patch(color="0.85", label="NoData / zona aman tepi awan (255)"),
    ]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.045), ncol=3, fontsize=8.5, frameon=True)
    fig.suptitle(
        f"Deteksi Tepi Citra MNDWI ({sensor_label}, {px_m} m) — Perbandingan 2016 vs 2026",
        fontsize=11.5,
        fontweight="bold",
        y=0.98,
    )
    return _save_fig(fig, out_name, source_txt, rect=(0, 0.095, 1, 0.94), h_pad=1.8)


def fig_edge_vs_contour_overlay() -> str:
    ev_df = pd.read_csv(C.METRICS_DIR / "edge_detection_evaluation.csv")
    fig = plt.figure(figsize=(15, 8.2))
    gs = fig.add_gridspec(2, 3, width_ratios=[1.1, 1.1, 1.0])

    # Zoom pesisir Timbulsloko + tanggul tol 2026 (EPSG:32649)
    zx0, zx1, zy0, zy1 = 442500, 447500, -766500, -761500

    for idx_s, (label, prefix, year, rgb_fn, sh_path) in enumerate([
        ("Landsat 8 (2026, 30 m)", "landsat", 2026, _rgb_ls, C.SHORELINE_DIR / "shoreline_2026.geojson"),
        ("Sentinel-2 (2026, grid 10 m)", "s2", 2026, _rgb_s2, S2.S2_SHORELINE_DIR / "s2_shoreline_2026.geojson"),
    ]):
        ax = fig.add_subplot(gs[:, idx_s])
        img, ext = rgb_fn(year)
        ax.imshow(img, extent=ext)

        sbin, _, tr = _read_band(ED.EDGES_DIR / f"{prefix}_{year}_sobel_bin.tif")
        canny, _, _ = _read_band(ED.EDGES_DIR / f"{prefix}_{year}_canny.tif")

        rs, cs = np.where(sbin == 1)
        xs_s = tr.c + (cs + 0.5) * tr.a
        ys_s = tr.f + (rs + 0.5) * tr.e
        ax.scatter(xs_s, ys_s, s=1.2, c="#f97316", alpha=0.75, label="Sobel (thinned)")

        rc, cc = np.where(canny == 1)
        xs_c = tr.c + (cc + 0.5) * tr.a
        ys_c = tr.f + (rc + 0.5) * tr.e
        ax.scatter(xs_c, ys_c, s=1.2, c="#facc15", alpha=0.80, label="Canny")

        sh = gpd.read_file(sh_path)
        sh.plot(ax=ax, color="#00ffff", lw=1.6, label="Kontur garis pantai (sea_mask)")
        ax.set_xlim(zx0, zx1)
        ax.set_ylim(zy0, zy1)
        ax.set_title(f"Zoom Pesisir & Tanggul Tol — {label}", fontsize=10)
        ax.set_xlabel("Easting (m)", fontsize=8)
        ax.set_ylabel("Northing (m)", fontsize=8)
        ax.ticklabel_format(style="plain")
        ax.tick_params(labelsize=7)
        if idx_s == 0:
            ax.legend(loc="upper left", fontsize=7.5, framealpha=0.9, markerscale=3.0)

    # Panel kanan atas: Recall batas laut (toleransi <= 2 px)
    ax_r = fig.add_subplot(gs[0, 2])
    sub = ev_df[ev_df["operator"].isin(["sobel_otsu_thin", "canny"])].copy()
    sub["lbl"] = sub["sensor"].map({"landsat": "LS", "sentinel2": "S2"}) + " " + sub["year"].astype(str)
    piv_r = sub.pivot(index="lbl", columns="operator", values="shore_recall_tol2px")
    piv_r.plot(kind="bar", ax=ax_r, color=["#facc15", "#f97316"], edgecolor="black", linewidth=0.5)
    ax_r.set_ylim(0, 1.12)
    ax_r.set_title("Recall Batas Laut (<= 2,5 piksel)", fontsize=9.5)
    ax_r.set_ylabel("Proporsi batas laut tertangkap", fontsize=8)
    ax_r.set_xlabel("")
    ax_r.tick_params(axis="x", rotation=0, labelsize=8)
    ax_r.legend(["Canny", "Sobel"], fontsize=8, loc="lower right")
    ax_r.grid(axis="y", alpha=0.3)

    # Panel kanan bawah: Precision tepi terhadap garis pantai luar
    ax_p = fig.add_subplot(gs[1, 2])
    piv_p = sub.pivot(index="lbl", columns="operator", values="edge_precision_tol2px")
    piv_p.plot(kind="bar", ax=ax_p, color=["#facc15", "#f97316"], edgecolor="black", linewidth=0.5)
    ax_p.set_ylim(0, 0.70)
    ax_p.set_title("Precision thd Pantai Luar (efek tambak)", fontsize=9.5)
    ax_p.set_ylabel("Fraksi piksel tepi di pantai luar", fontsize=8)
    ax_p.set_xlabel("")
    ax_p.tick_params(axis="x", rotation=0, labelsize=8)
    ax_p.legend(["Canny", "Sobel"], fontsize=8, loc="upper right")
    ax_p.grid(axis="y", alpha=0.3)

    fig.suptitle(
        "Overlay Deteksi Tepi (Sobel & Canny) vs Kontur Garis Pantai (sea_mask) — Zoom Pesisir Timbulsloko",
        fontsize=11.5,
        fontweight="bold",
        y=0.98,
    )
    return _save_fig(
        fig,
        "03_edge_vs_contour_overlay.png",
        f"Sumber: {C.ATTRIBUTION}; {S2.S2_ATTRIBUTION}. CRS EPSG:32649 (satuan meter). Sobel/Canny menangkap pematang tambak, sea_mask mengisolasi pantai luar.",
        rect=(0, 0.04, 1, 0.94),
    )


def fig_shoreline_contours_ls_vs_s2() -> str:
    fig = plt.figure(figsize=(15, 8.8))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.25, 1.0])

    # Baris atas: Peta AOI penuh 2016 & 2026
    for j, y in enumerate(S2.YEARS):
        ax = fig.add_subplot(gs[0, j])
        img, ext = _rgb_s2(y)
        ax.imshow(img, extent=ext)
        ls = gpd.read_file(C.SHORELINE_DIR / f"shoreline_{y}.geojson")
        s2 = gpd.read_file(S2.S2_SHORELINE_DIR / f"s2_shoreline_{y}.geojson")
        ls.plot(ax=ax, color="#facc15", lw=1.8, label=f"Landsat 8 (30 m, {len(ls)} segmen)")
        s2.plot(ax=ax, color="#00ffff", lw=1.1, label=f"Sentinel-2 (10 m/ef. 20 m, {len(s2)} segmen)")
        ax.set_title(f"Kontur Garis Pantai {y}: Landsat vs Sentinel-2", fontsize=10)
        ax.set_xlabel("Easting (m)", fontsize=8)
        ax.set_ylabel("Northing (m)", fontsize=8)
        ax.ticklabel_format(style="plain")
        ax.tick_params(labelsize=7)
        ax.legend(loc="lower left", fontsize=7.5, framealpha=0.9)

    # Baris bawah: 2 inset detail (kiri: pesisir alami utara 2016; kanan: tanggul tol 2026)
    insets = [
        (0, 2016, (444500, 448000, -763000, -759000), "Inset 2016: Pesisir Alami & Pulau Timbulsloko"),
        (1, 2026, (441000, 446500, -768000, -763500), "Inset 2026: Tanggul Laut / Tol & Kanal Timur"),
    ]
    for j, y, (x0, x1, y0, y1), title in insets:
        ax = fig.add_subplot(gs[1, j])
        img, ext = _rgb_s2(y)
        ax.imshow(img, extent=ext)
        ls = gpd.read_file(C.SHORELINE_DIR / f"shoreline_{y}.geojson")
        s2 = gpd.read_file(S2.S2_SHORELINE_DIR / f"s2_shoreline_{y}.geojson")
        ls.plot(ax=ax, color="#facc15", lw=2.2, label="Landsat (30 m)")
        s2.plot(ax=ax, color="#00ffff", lw=1.3, label="Sentinel-2 (grid 10 m)")
        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("Easting (m)", fontsize=8)
        ax.set_ylabel("Northing (m)", fontsize=8)
        ax.ticklabel_format(style="plain")
        ax.locator_params(axis="x", nbins=4)
        ax.tick_params(labelsize=7)
        ax.legend(loc="upper left", fontsize=7.5, framealpha=0.9)

    fig.suptitle(
        "Perbandingan Kontur Garis Pantai Multi-Sensor: Landsat 8 (30 m) vs Sentinel-2 (grid 10 m, MNDWI > 0)",
        fontsize=11.5,
        fontweight="bold",
        y=0.98,
    )
    return _save_fig(
        fig,
        "04_shoreline_contours_landsat_vs_s2.png",
        f"Sumber: {C.ATTRIBUTION}; {S2.S2_ATTRIBUTION}. CRS EPSG:32649. Median jarak kontur antar-sensor ~15 m.",
        rect=(0, 0.04, 1, 0.94),
    )


def fig_chain_code_representation() -> str:
    hist_df = pd.read_csv(C.METRICS_DIR / "chain_code_direction_histograms.csv")
    s2_cc_2026 = json.loads((CR.CONTOURS_DIR / "s2_2026_chain_codes.json").read_text(encoding="utf-8"))
    ls_cc_2016 = json.loads((CR.CONTOURS_DIR / "landsat_2016_chain_codes.json").read_text(encoding="utf-8"))

    fig = plt.figure(figsize=(15.5, 7.8))
    gs = fig.add_gridspec(1, 3, width_ratios=[1.15, 1.05, 1.15])

    # Panel 1: Peta segmen chain code di pesisir (Sentinel-2 2026)
    ax1 = fig.add_subplot(gs[0, 0])
    img, ext = _rgb_s2(2026)
    ax1.imshow(img, extent=ext)
    with rasterio.open(S2.S2_MASKS_DIR / "s2_2026_MNDWI_zero_sea.tif") as src:
        tr = src.transform
    for idx_seg, seg in enumerate(s2_cc_2026["segments"][:10]):
        pts_rc = CR.reconstruct_from_chain_code(tuple(seg["start_rc"]), seg["chain_code"])
        rs = np.array([p[0] for p in pts_rc])
        cs = np.array([p[1] for p in pts_rc])
        xs = tr.c + (cs + 0.5) * tr.a
        ys = tr.f + (rs + 0.5) * tr.e
        col = "#00ffff" if idx_seg == 0 else ("#facc15" if seg["is_closed"] else "#fb7185")
        ax1.plot(xs, ys, color=col, lw=1.2 if idx_seg == 0 else 0.9)
    # Kotak zoom untuk Panel 2
    ax1.add_patch(Rectangle((445600, -762400), 650, 650, fill=False, edgecolor="#22c55e", lw=2.0))
    ax1.set_title("Rekonstruksi Chain Code S2 2026\n(kotak hijau = area zoom kisi piksel)", fontsize=9.5)
    ax1.set_xlabel("Easting (m)", fontsize=8)
    ax1.set_ylabel("Northing (m)", fontsize=8)
    ax1.ticklabel_format(style="plain")
    ax1.tick_params(labelsize=7)
    ax1.legend(
        handles=[
            Line2D([0], [0], color="#00ffff", lw=2, label="Segmen utama terpanjang"),
            Line2D([0], [0], color="#facc15", lw=2, label="Segmen tertutup (pulau)"),
            Line2D([0], [0], color="#fb7185", lw=2, label="Segmen terbuka lainnya"),
            Patch(facecolor="none", edgecolor="#22c55e", lw=1.5, label="Zoom panel tengah"),
        ],
        loc="lower left",
        fontsize=7.2,
        framealpha=0.9,
    )

    # Panel 2: Zoom grid piksel Landsat 2016 dengan label kode arah Freeman 0..7
    ax2 = fig.add_subplot(gs[0, 1])
    with rasterio.open(C.MASKS_DIR / "landsat_2016_MNDWI_zero_sea.tif") as src:
        sea16 = src.read(1)
        tr_ls = src.transform
    # Pilih segmen utama Landsat 2016 dan ambil potongan 18 langkah di pesisir tengah
    seg0 = ls_cc_2016["segments"][0]
    pts0 = CR.reconstruct_from_chain_code(tuple(seg0["start_rc"]), seg0["chain_code"])
    codes0 = seg0["chain_code"]
    mid = min(max(10, len(codes0) // 4), len(codes0) - 18)
    sub_pts = pts0[mid:mid + 18]
    sub_codes = codes0[mid:mid + 17]
    r_min = max(0, min(p[0] for p in sub_pts) - 3)
    r_max = min(sea16.shape[0], max(p[0] for p in sub_pts) + 4)
    c_min = max(0, min(p[1] for p in sub_pts) - 3)
    c_max = min(sea16.shape[1], max(p[1] for p in sub_pts) + 4)
    patch = sea16[r_min:r_max, c_min:c_max].astype(float)
    patch[patch == 255] = np.nan
    cm_p = ListedColormap(["#d4b483", "#3b82f6"])
    cm_p.set_bad("0.85")
    ax2.imshow(patch, cmap=cm_p, vmin=0, vmax=1, interpolation="nearest")
    # Garis kisi piksel
    ax2.set_xticks(np.arange(-0.5, c_max - c_min, 1), minor=True)
    ax2.set_yticks(np.arange(-0.5, r_max - r_min, 1), minor=True)
    ax2.grid(which="minor", color="white", linewidth=0.5, alpha=0.6)
    # Plot langkah Chain Code + angka arah
    pr = [p[0] - r_min for p in sub_pts]
    pc = [p[1] - c_min for p in sub_pts]
    ax2.plot(pc, pr, color="#ef4444", lw=2.0, marker="o", markersize=4, label="Jejak piksel kontur")
    for i, code in enumerate(sub_codes):
        mx = 0.5 * (pc[i] + pc[i + 1])
        my = 0.5 * (pr[i] + pr[i + 1])
        ax2.text(mx, my, str(code), color="white", fontsize=7.5, fontweight="bold",
                 ha="center", va="center",
                 bbox=dict(boxstyle="circle,pad=0.15", fc="#111827", ec="none", alpha=0.85))
    ax2.set_title("Ilustrasi Freeman 8-Arah pada Kisi 30 m\n(0:E, 1:NE, 2:N, 3:NW, 4:W, 5:SW, 6:S, 7:SE)", fontsize=9.5)
    ax2.set_xlabel("Kolom piksel relatif", fontsize=8)
    ax2.set_ylabel("Baris piksel relatif", fontsize=8)
    ax2.tick_params(labelsize=7)
    ax2.legend(loc="lower right", fontsize=7.5, framealpha=0.9)

    # Panel 3: Distribusi fraksi 8 arah Freeman (Landsat & Sentinel-2, 2016 vs 2026)
    ax3 = fig.add_subplot(gs[0, 2])
    x_pos = np.arange(8)
    w = 0.20
    series = [
        ("landsat", 2016, "#1d4ed8", "Landsat 2016"),
        ("landsat", 2026, "#60a5fa", "Landsat 2026"),
        ("sentinel2", 2016, "#b45309", "Sentinel-2 2016"),
        ("sentinel2", 2026, "#fbbf24", "Sentinel-2 2026"),
    ]
    for k, (sens, yr, col, lbl) in enumerate(series):
        sub = hist_df[(hist_df["sensor"] == sens) & (hist_df["year"] == yr)].sort_values("code")
        ax3.bar(x_pos + (k - 1.5) * w, sub["fraction"] * 100.0, width=w, color=col, label=lbl)
    ax3.set_xticks(x_pos)
    ax3.set_xticklabels([f"{d}\n({CR.FREEMAN_NAMES[d]})" for d in range(8)], fontsize=8)
    ax3.set_ylabel("Persentase langkah (%)", fontsize=8.5)
    ax3.set_title("Distribusi Arah Freeman Chain Code\n(galat rekonstruksi = 0 piksel di semua sensor)", fontsize=9.5)
    ax3.grid(axis="y", alpha=0.3)
    ax3.legend(fontsize=7.8, loc="upper right")

    fig.suptitle(
        "Representasi Kontur Garis Pantai dengan Freeman Chain Code 8-Arah (Landsat 8 & Sentinel-2, 2016–2026)",
        fontsize=11.5,
        fontweight="bold",
        y=0.98,
    )
    return _save_fig(
        fig,
        "05_chain_code_representation.png",
        f"Sumber: {C.ATTRIBUTION}; {S2.S2_ATTRIBUTION}. CRS EPSG:32649. Pelacakan Moore-Neighbor pada antarmuka laut-daratan valid.",
        rect=(0, 0.05, 1, 0.93),
    )


def fig_fourier_reconstructions() -> str:
    fd_ls16 = json.loads((CR.CONTOURS_DIR / "landsat_2016_fourier_descriptors.json").read_text(encoding="utf-8"))
    fd_ls26 = json.loads((CR.CONTOURS_DIR / "landsat_2026_fourier_descriptors.json").read_text(encoding="utf-8"))
    fd_s216 = json.loads((CR.CONTOURS_DIR / "s2_2016_fourier_descriptors.json").read_text(encoding="utf-8"))
    fd_s226 = json.loads((CR.CONTOURS_DIR / "s2_2026_fourier_descriptors.json").read_text(encoding="utf-8"))

    fig, axs = plt.subplots(2, 2, figsize=(13.5, 11.5))
    k_styles = [
        ("2", "#ef4444", "--", "K = 2 harmonik"),
        ("5", "#f59e0b", "-.", "K = 5 harmonik"),
        ("10", "#10b981", "-", "K = 10 harmonik"),
        ("32", "#3b82f6", "-", "K = 32 harmonik"),
        ("64", "#8b5cf6", "-", "K = 64 harmonik"),
    ]

    cases = [
        (axs[0, 0], fd_ls16["targets"]["closed_mainland_polygon"], "Landsat 2016 — Poligon Daratan Tertutup"),
        (axs[0, 1], fd_ls26["targets"]["closed_mainland_polygon"], "Landsat 2026 — Poligon Daratan Tertutup"),
        (axs[1, 0], fd_s216["targets"]["closed_mainland_polygon"], "Sentinel-2 2016 — Poligon Daratan Tertutup"),
        (axs[1, 1], fd_s226["targets"]["closed_mainland_polygon"], "Sentinel-2 2026 — Poligon Daratan Tertutup"),
    ]

    for ax, fd_obj, title in cases:
        ox = np.array(fd_obj["sampled_xy_m"]["x"])
        oy = np.array(fd_obj["sampled_xy_m"]["y"])
        ax.plot(np.append(ox, ox[0]), np.append(oy, oy[0]), color="black", lw=2.2, label="Kontur asli (N=512)")
        for k_str, col, ls, lbl in k_styles:
            rk = fd_obj["reconstructed_xy_by_K"][k_str]
            rx = np.array(rk["x"])
            ry = np.array(rk["y"])
            ax.plot(np.append(rx, rx[0]), np.append(ry, ry[0]), color=col, ls=ls, lw=1.25, label=lbl, alpha=0.9)
        ax.set_aspect("equal", adjustable="box")
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("Easting (m)", fontsize=8)
        ax.set_ylabel("Northing (m)", fontsize=8)
        ax.ticklabel_format(style="plain")
        ax.tick_params(labelsize=7)
        ax.grid(alpha=0.25)

    handles, labels = axs[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", bbox_to_anchor=(0.5, 0.04), ncol=6, fontsize=8.2, frameon=True)
    fig.suptitle(
        "Rekonstruksi Bentuk Kontur dengan Fourier Descriptor Kompleks (Orde Harmonik K = 2, 5, 10, 32, 64)",
        fontsize=11.5,
        fontweight="bold",
        y=0.98,
    )
    return _save_fig(
        fig,
        "06_fourier_descriptors_reconstruction.png",
        f"Sumber: {C.ATTRIBUTION}; {S2.S2_ATTRIBUTION}. CRS EPSG:32649 (satuan meter). Kontur diambil dari domain valid bersama 2016–2026.",
        rect=(0, 0.08, 1, 0.94),
    )


def fig_fourier_spectra_and_rmse() -> str:
    rec_df = pd.read_csv(C.METRICS_DIR / "fourier_reconstruction_errors.csv")
    fd_ls16 = json.loads((CR.CONTOURS_DIR / "landsat_2016_fourier_descriptors.json").read_text(encoding="utf-8"))
    fd_ls26 = json.loads((CR.CONTOURS_DIR / "landsat_2026_fourier_descriptors.json").read_text(encoding="utf-8"))
    fd_s216 = json.loads((CR.CONTOURS_DIR / "s2_2016_fourier_descriptors.json").read_text(encoding="utf-8"))
    fd_s226 = json.loads((CR.CONTOURS_DIR / "s2_2026_fourier_descriptors.json").read_text(encoding="utf-8"))

    fig, axs = plt.subplots(1, 3, figsize=(15.5, 5.0))

    # Panel 1: Spektrum magnitudo ternormalisasi log10(|Z[k]| / |Z[1]|)
    ks = np.arange(1, 33)
    for fd_obj, col, ls, lbl in [
        (fd_ls16["targets"]["closed_mainland_polygon"], "#1d4ed8", "-", "Landsat 2016"),
        (fd_ls26["targets"]["closed_mainland_polygon"], "#60a5fa", "--", "Landsat 2026"),
        (fd_s216["targets"]["closed_mainland_polygon"], "#b45309", "-", "Sentinel-2 2016"),
        (fd_s226["targets"]["closed_mainland_polygon"], "#f59e0b", "--", "Sentinel-2 2026"),
    ]:
        spec = np.array(fd_obj["normalized_spectrum_pos_1_to_32"])
        axs[0].plot(ks, np.log10(np.maximum(spec, 1e-6)), color=col, ls=ls, lw=1.6, marker="o", ms=3, label=lbl)
    axs[0].set_title("Spektrum Magnitudo Ternormalisasi\n(invarian translasi, skala, rotasi)", fontsize=9.5)
    axs[0].set_xlabel("Orde Harmonik Positif (k)", fontsize=8.5)
    axs[0].set_ylabel("log10(|Z[k]| / |Z[1]|)", fontsize=8.5)
    axs[0].grid(alpha=0.3)
    axs[0].legend(fontsize=8)

    # Panel 2: RMSE Rekonstruksi (m) vs K
    sub_main = rec_df[(rec_df["target"] == "closed_mainland_polygon") & (rec_df["K"] < 256)]
    for (sens, yr), col, ls, lbl in [
        (("landsat", 2016), "#1d4ed8", "-", "Landsat 2016"),
        (("landsat", 2026), "#60a5fa", "--", "Landsat 2026"),
        (("sentinel2", 2016), "#b45309", "-", "Sentinel-2 2016"),
        (("sentinel2", 2026), "#f59e0b", "--", "Sentinel-2 2026"),
    ]:
        d = sub_main[(sub_main["sensor"] == sens) & (sub_main["year"] == yr)].sort_values("K")
        axs[1].plot(d["K"], d["rmse_m"], color=col, ls=ls, lw=1.6, marker="o", ms=3.5, label=lbl)
    axs[1].set_xscale("log", base=2)
    axs[1].set_yscale("log")
    axs[1].set_title("Galat Rekonstruksi Kontur (RMSE) vs K\n(poligon daratan utama)", fontsize=9.5)
    axs[1].set_xlabel("Jumlah Harmonik (K, skala log2)", fontsize=8.5)
    axs[1].set_ylabel("RMSE posisi (meter, skala log)", fontsize=8.5)
    axs[1].grid(True, which="both", alpha=0.25)
    axs[1].legend(fontsize=8)

    # Panel 3: Energi spektral tertahan (%) vs K (K = 1..64)
    sub_en = sub_main[sub_main["K"] <= 64]
    for (sens, yr), col, ls, lbl in [
        (("landsat", 2016), "#1d4ed8", "-", "Landsat 2016"),
        (("landsat", 2026), "#60a5fa", "--", "Landsat 2026"),
        (("sentinel2", 2016), "#b45309", "-", "Sentinel-2 2016"),
        (("sentinel2", 2026), "#f59e0b", "--", "Sentinel-2 2026"),
    ]:
        d = sub_en[(sub_en["sensor"] == sens) & (sub_en["year"] == yr)].sort_values("K")
        axs[2].plot(d["K"], d["retained_energy_pct"], color=col, ls=ls, lw=1.6, marker="o", ms=3.5, label=lbl)
    axs[2].axhline(99.0, color="0.4", ls=":", lw=1.2, label="Ambang 99% energi")
    axs[2].set_title("Energi Spektral Tertahan (%) vs K\n(>99% bentuk tertangkap pada K <= 10)", fontsize=9.5)
    axs[2].set_xlabel("Jumlah Harmonik (K)", fontsize=8.5)
    axs[2].set_ylabel("Energi Spektral Tertahan (%)", fontsize=8.5)
    axs[2].set_ylim(84, 100.5)
    axs[2].grid(alpha=0.3)
    axs[2].legend(fontsize=7.8, loc="lower right")

    fig.suptitle(
        "Analisis Spektrum & Konvergensi Rekonstruksi Fourier Descriptor (Landsat 8 & Sentinel-2, 2016–2026)",
        fontsize=11.5,
        fontweight="bold",
        y=0.99,
    )
    return _save_fig(
        fig,
        "07_fourier_spectra_and_rmse.png",
        f"Sumber: {C.ATTRIBUTION}; {S2.S2_ATTRIBUTION}. CRS EPSG:32649, N=512 titik seragam per kontur.",
        rect=(0, 0.06, 1, 0.91),
    )


def run() -> list[str]:
    FIG7_DIR.mkdir(parents=True, exist_ok=True)
    paths = [
        _fig_edge_sensor(
            "Landsat 8 OLI",
            "landsat",
            C.INDICES_DIR,
            30,
            1.0,
            "01_edge_detection_landsat.png",
            f"Sumber: Landsat 8 OLI C2 L2 (USGS). {C.ATTRIBUTION}. CRS {C.TARGET_CRS}, piksel 30 m.",
        ),
        _fig_edge_sensor(
            "Sentinel-2 L2A",
            "s2",
            S2.S2_INDICES_DIR,
            10,
            1.5,
            "02_edge_detection_sentinel2.png",
            f"Sumber: {S2.S2_ATTRIBUTION}. CRS {S2.TARGET_CRS}, grid 10 m (MNDWI ef. 20 m).",
        ),
        fig_edge_vs_contour_overlay(),
        fig_shoreline_contours_ls_vs_s2(),
        fig_chain_code_representation(),
        fig_fourier_reconstructions(),
        fig_fourier_spectra_and_rmse(),
    ]
    return paths


if __name__ == "__main__":
    for p in run():
        print("OK:", p)
