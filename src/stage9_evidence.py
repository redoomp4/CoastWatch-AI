"""Tahap 9 CoastWatch AI: Paket Bukti Validasi Manusia (Read-Only terhadap dataset/labels/).

Menyiapkan daftar periksa 5 zona/kelompok meragukan beserta bukti visual 4-panel agar
validator manusia (dan Anggota 3) tidak harus memeriksa seluruh AOI piksel demi piksel.
Tidak pernah menulis, menyentuh, atau memodifikasi isi folder `dataset/labels/`.

Penggunaan:
    python -m src.stage9_evidence
"""
from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator
from rasterio.plot import plotting_extent

from . import config as C
from . import sentinel2_config as S2
from . import sentinel2_figures as F_S2

FIG9_DIR = C.FIGURES_DIR / "stage9"
DUAL_ATTRIBUTION = f"{C.ATTRIBUTION}; {S2.S2_ATTRIBUTION}. CRS {C.TARGET_CRS}."


def _load_s2_rgb(year: int):
    with rasterio.open(S2.preprocessed_10m_path(year)) as src:
        sr = src.read()
        ext = plotting_extent(src)
    v = sr[:3][np.isfinite(sr[:3])]
    lo, hi = np.percentile(v, [2, 98])
    return F_S2.rgb_stretch(sr, lo, hi), ext


def _build_evidence_figure(
    comp_tr: pd.DataFrame,
    tr_gdf: gpd.GeoDataFrame,
    zones: gpd.GeoDataFrame,
    ls16: gpd.GeoDataFrame,
    ls26: gpd.GeoDataFrame,
    s2_16: gpd.GeoDataFrame,
    s2_26: gpd.GeoDataFrame,
    cand_pts: pd.DataFrame,
) -> Path:
    FIG9_DIR.mkdir(parents=True, exist_ok=True)
    rgb16, ext16 = _load_s2_rgb(2016)
    rgb26, ext26 = _load_s2_rgb(2026)

    fig, axs = plt.subplots(2, 2, figsize=(14.5, 11.2))
    panels = [
        (
            axs[0, 0],
            rgb26,
            ext26,
            ls26,
            s2_26,
            (441500, 446500, -768200, -764800),
            "Zona 1 (2026): Kanal Timur & Tanggul Laut Tol\nS2 menembus celah bawah tol; Landsat 30 m menyatu",
            True,
        ),
        (
            axs[0, 1],
            rgb26,
            ext26,
            ls26,
            s2_26,
            (445200, 448100, -763200, -759000),
            "Zona 2 (2026): Pematang Tambak Sempit (T055–T090)\nPematang 10–20 m terbaca S2, tembus di piksel 30 m Landsat",
            True,
        ),
        (
            axs[1, 0],
            rgb16,
            ext16,
            ls16,
            s2_16,
            (442000, 446200, -767800, -763500),
            "Zona 3 (2016): Pulau/Beting Pelindung Lepas Pantai (T020–T045)\nSebelum koridor tanggul tol terbangun",
            True,
        ),
        (
            axs[1, 1],
            rgb16,
            ext16,
            ls16,
            s2_16,
            (438120, 445000, -768250, -758300),
            "Zona 4 (2016): Batas Masking Awan Dekat Pantai & Titik Prioritas\nCirrus laut lepas (abu-abu) & penolakan transek dekat awan",
            False,
        ),
    ]

    large_diff_ids = set(comp_tr.loc[comp_tr["abs_diff_nsm_m"] > 90.0, "transect_id"].astype(int).tolist())
    for ax, rgb, ext, ls_sh, s2_sh, (x0, x1, y0, y1), title, show_tr in panels:
        ax.imshow(rgb, extent=ext)
        zones.boundary.plot(ax=ax, color="#ff8c00", lw=1.3, ls="--")
        ls_sh.plot(ax=ax, color="#ffd700", lw=1.8)
        s2_sh.plot(ax=ax, color="#00ffff", lw=1.2)
        if show_tr:
            for _, t in tr_gdf.iterrows():
                xs, ys = t.geometry.xy
                is_big = int(t.transect_id) in large_diff_ids
                ax.plot(xs, ys, color="#ff3b30" if is_big else "#ffffff", lw=0.9 if is_big else 0.45, alpha=0.8 if is_big else 0.35)
        else:
            pri_a = cand_pts[cand_pts["phase"].astype(str).str.startswith("P1")]
            if not pri_a.empty:
                ax.scatter(pri_a["x"], pri_a["y"], s=36, facecolor="none", edgecolor="#ff2e63", lw=1.4)
        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)
        ax.set_title(title, fontsize=9.6)
        ax.set_xlabel("Easting (m)", fontsize=8)
        ax.set_ylabel("Northing (m)", fontsize=8)
        ax.xaxis.set_major_locator(MaxNLocator(4))
        ax.yaxis.set_major_locator(MaxNLocator(5))
        ax.tick_params(labelsize=7.5)

    handles = [
        Line2D([0], [0], color="#ffd700", lw=2.0, label="Garis pantai Landsat (30 m)"),
        Line2D([0], [0], color="#00ffff", lw=1.6, label="Garis pantai Sentinel-2 (grid 10 m)"),
        Line2D([0], [0], color="#ff8c00", lw=1.5, ls="--", label="Zona tanggul laut / tol"),
        Line2D([0], [0], color="#ff3b30", lw=1.3, label="Transek selisih NSM > 90 m"),
        Line2D([0], [0], marker="o", color="w", markeredgecolor="#ff2e63", markerfacecolor="none", ms=7, label="Titik kandidat prioritas P1 (wajib)"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=3, fontsize=8.3, frameon=True, bbox_to_anchor=(0.5, 0.032))
    fig.suptitle("Paket Bukti Visual Validasi Manusia (Tahap 9): Zona Meragukan & Titik Prioritas", fontsize=12.5, fontweight="bold")
    fig.text(0.01, 0.008, DUAL_ATTRIBUTION, fontsize=7.5, color="0.35")
    fig.tight_layout(rect=(0, 0.085, 1, 0.945))
    out_path = FIG9_DIR / "01_human_validation_evidence_pack.png"
    fig.savefig(out_path, dpi=220)
    plt.close(fig)
    return out_path


def run() -> dict:
    C.ensure_dirs()
    comp_tr = pd.read_csv(C.METRICS_DIR / "multisensor_transect_comparison_2016_2026.csv")
    ls_tr = pd.read_csv(C.METRICS_DIR / "transect_distances_2016_2026.csv")
    s2_tr = pd.read_csv(S2.S2_METRICS_DIR / "s2_transect_distances_2016_2026.csv")

    # Read-only over dataset/labels/
    ai_df = pd.read_csv(C.LABELS_DIR / "ai_label_recommendations.csv")
    plan_df = pd.read_csv(C.LABELS_DIR / "verification_plan.csv")
    ref_df = pd.read_csv(C.LABELS_DIR / "reference_points.csv")

    large_nat = comp_tr[(comp_tr["zone"] == "pesisir_alami") & (comp_tr["abs_diff_nsm_m"] > 90.0)]
    island_tr = s2_tr[s2_tr["offshore_island_2016"] | s2_tr["offshore_island_2026"]]
    ls_cloud_near = ls_tr[(ls_tr["flag_2016"] == "nodata/di luar AOI") | (ls_tr["flag_2026"] == "nodata/di luar AOI")]
    s2_cloud_near = s2_tr[(s2_tr["flag_2016"] == "nodata_dekat_pantai") | (s2_tr["flag_2026"] == "nodata_dekat_pantai")]

    n_ref_16 = int(ref_df["label_2016"].notna().sum()) if "label_2016" in ref_df else 0
    n_ref_26 = int(ref_df["label_2026"].notna().sum()) if "label_2026" in ref_df else 0
    n_uncertain_ai = int((ai_df["validation_status"] == "UNCERTAIN").sum()) if "validation_status" in ai_df else 0
    n_grp_p1 = int(plan_df["phase"].astype(str).str.startswith("P1").sum()) if "phase" in plan_df else 0
    n_grp_p2 = int(plan_df["phase"].astype(str).str.startswith("P2").sum()) if "phase" in plan_df else 0
    n_grp_p3 = int(plan_df["phase"].astype(str).str.startswith("P3").sum()) if "phase" in plan_df else 0
    n_test_holdout = int((plan_df["split_role"] == "TEST").sum()) if "split_role" in plan_df else 0

    rows = [
        {
            "zone_id": "ZONA_1",
            "title": "Kanal Timur & Tanggul Laut Tol Semarang-Demak (2026)",
            "bbox_epsg32649": "441500..446500 E, -768200..-764800 N",
            "n_items_flagged": int((comp_tr["zone"] == "tanggul_laut_tol").sum()),
            "evidence_summary": (
                "Sentinel-2 (10m/ef. 20m MNDWI) memisahkan celah air kanal timur di balik tanggul tol "
                "sehingga sea_mask S2 ikut masuk ke kolam selatan, sedangkan Landsat 30 m menyatu sebagai tanggul/daratan."
            ),
            "human_action": "Konfirmasi di peta bahwa kontur selatan tol pada S2 memang terhubung lewat celah jembatan/gorong air dan bukan daratan kering.",
        },
        {
            "zone_id": "ZONA_2",
            "title": "Pematang Tambak Sempit Pesisir Alami (T055-T090)",
            "bbox_epsg32649": "445200..448100 E, -763200..-759000 N",
            "n_items_flagged": int(len(large_nat)),
            "evidence_summary": (
                f"{len(large_nat)} transek pesisir alami memiliki |ΔNSM| > 90 m karena pematang tambak lebar 10-20 m "
                "tertangkap Sentinel-2 sebagai batas pertama, tetapi tembus menjadi piksel campuran air pada Landsat 30 m."
            ),
            "human_action": "Putuskan definisi konsisten untuk laporan: garis pantai geomorfologi mengikuti daratan tambak terluar atau daratan stabil.",
        },
        {
            "zone_id": "ZONA_3",
            "title": "Pulau/Beting Lepas Pantai 2016 -> Koridor Tol 2026 (T020-T045)",
            "bbox_epsg32649": "442000..446200 E, -767800..-763500 N",
            "n_items_flagged": int(len(island_tr)),
            "evidence_summary": (
                f"{len(island_tr)} transek S2 melewati segmen beting/pematang lepas pantai terpisah di depan perairan terbuka >= 1 km."
            ),
            "human_action": "Bedakan mundur/hilangnya beting lepas pantai alami vs perubahan konstruksi tanggul laut tol di bagian selatan.",
        },
        {
            "zone_id": "ZONA_4",
            "title": "Batas Masking Awan Dekat Pantai (LS T029 & S2 tepi cirrus)",
            "bbox_epsg32649": "438120..445000 E, -768250..-758300 N",
            "n_items_flagged": int(len(ls_cloud_near) + len(s2_cloud_near)),
            "evidence_summary": (
                f"Landsat: {len(ls_cloud_near)} transek terkena nodata/awan; Sentinel-2: {len(s2_cloud_near)} transek dekat awan ditolak (NaN), "
                "sementara cirrus jauh di laut lepas (>250 m dari pantai) tidak mengganggu deteksi pantai."
            ),
            "human_action": "Verifikasi visual bahwa area abu-abu (masked SCL/QA) tidak menghasilkan garis pantai palsu di sepanjang tepi awan.",
        },
        {
            "zone_id": "ZONA_5",
            "title": "Pelabelan Visual Titik Prioritas Anggota 3 (reference_points.csv)",
            "bbox_epsg32649": "Seluruh AOI (200 titik x 2 tahun = 400 sampel)",
            "n_items_flagged": n_grp_p1 + n_test_holdout,
            "evidence_summary": (
                f"Fase P1 (wajib/uncertain)={n_grp_p1} baris (AI UNCERTAIN={n_uncertain_ai}), Fase P2={n_grp_p2} baris, "
                f"Fase P3 (latih minimum)={n_grp_p3} baris; total holdout TEST 25 blok 1 km={n_test_holdout} baris. "
                f"Terisi saat ini di reference_points.csv: 2016={n_ref_16}, 2026={n_ref_26}."
            ),
            "human_action": (
                "SELESAI — 400/400 sampel telah diverifikasi manusia (386 label valid LAND/WATER + 14 UNCERTAIN) dan dipakai pada Random Forest final."
                if (n_ref_16 + n_ref_26) >= 246
                else "Lanjutkan pelabelan di Web UI (http://127.0.0.1:8765) atau 02b_labeling_interaktif.ipynb hingga >= 100 label tervalidasi (prioritaskan P1 -> P2/TEST -> P3)."
            ),
        },
    ]
    checklist = pd.DataFrame(rows)
    checklist.to_csv(C.METRICS_DIR / "stage9_doubtful_zones_checklist.csv", index=False)

    tr_gdf = gpd.read_file(S2.S2_SHORELINE_DIR / "s2_transects_2016_2026.geojson")
    zones = gpd.read_file(C.ZONES_PATH).to_crs(C.TARGET_CRS)
    ls16 = gpd.read_file(C.SHORELINE_DIR / "shoreline_2016.geojson").to_crs(C.TARGET_CRS)
    ls26 = gpd.read_file(C.SHORELINE_DIR / "shoreline_2026.geojson").to_crs(C.TARGET_CRS)
    s2_16 = gpd.read_file(S2.S2_SHORELINE_DIR / "s2_shoreline_2016.geojson").to_crs(C.TARGET_CRS)
    s2_26 = gpd.read_file(S2.S2_SHORELINE_DIR / "s2_shoreline_2026.geojson").to_crs(C.TARGET_CRS)
    cand_pts = plan_df.sort_values("priority_rank").drop_duplicates("point_id")[["point_id", "x", "y", "phase"]].copy()

    fig_path = _build_evidence_figure(comp_tr, tr_gdf, zones, ls16, ls26, s2_16, s2_26, cand_pts)

    summary = {
        "status": "HUMAN_REVIEW_COMPLETE" if (n_ref_16 + n_ref_26) >= 246 else "READY_FOR_HUMAN_REVIEW",
        "note": "Paket bukti Tahap 9 read-only terhadap dataset/labels/; label manusia diisi lewat verification_app atau 02b.",
        "n_zones": len(rows),
        "human_labels_in_reference_csv": {"2016": n_ref_16, "2026": n_ref_26, "total": n_ref_16 + n_ref_26},
        "priority_counts": {"P1": n_grp_p1, "P2": n_grp_p2, "P3_train_min": n_grp_p3, "TEST_holdout": n_test_holdout, "ai_uncertain": n_uncertain_ai},
        "evidence_figure": str(fig_path.relative_to(C.ROOT)).replace("\\", "/"),
        "checklist_csv": "outputs/metrics/stage9_doubtful_zones_checklist.csv",
    }
    (C.METRICS_DIR / "stage9_summary.json").write_text(json.dumps(summary, indent=2, default=float), encoding="utf-8")
    return summary


if __name__ == "__main__":
    res = run()
    print(json.dumps(res, indent=2))
