"""Orchestrator dan validasi Tahap 7 CoastWatch AI.

Menjalankan:
1. Finalisasi segmentasi Sentinel-2 (evaluasi threshold, morfologi, sea_mask) -> src.sentinel2_segmentation
2. Ekstraksi kontur garis pantai Sentinel-2 & deteksi tepi (Sobel, Canny, Morfologi) -> src.edge_detection
3. Representasi kontur (Freeman Chain Code 8-arah & Fourier Descriptor kompleks) -> src.contour_representations
4. Visualisasi Tahap 7 (7 figur) -> src.stage7_figures
5. Pemeriksaan otomatis terpadu -> outputs/metrics/stage7_validation_checks.csv & stage7_summary.json

Penggunaan:
    python -m src.stage7
"""
from __future__ import annotations

import json

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from matplotlib.image import imread

from . import config as C
from . import contour_representations as CR
from . import edge_detection as ED
from . import sentinel2_config as S2
from . import sentinel2_segmentation as S2SEG
from . import stage7_figures as F7


def run_validation_checks(years=S2.YEARS) -> pd.DataFrame:
    checks: list[dict] = []

    def add(scope: str, name: str, ok: bool, detail: str = ""):
        checks.append({
            "scope": scope,
            "check": name,
            "status": "PASS" if ok else "FAIL",
            "detail": str(detail),
        })

    # 1. Proteksi raw masks Tahap 6 + validasi masks baru Sentinel-2
    for y in years:
        for idx_name in S2SEG.INDICES:
            raw_p = S2.S2_MASKS_DIR / f"s2_{y}_{idx_name}_zero_water.tif"
            idx_p = S2.S2_INDICES_DIR / f"s2_{y}_{idx_name}.tif"
            with rasterio.open(raw_p) as mr, rasterio.open(idx_p) as ir:
                m_raw = mr.read(1)
                idx = ir.read(1)
            ok_raw = (
                np.array_equal(m_raw == 255, np.isnan(idx))
                and np.array_equal(m_raw[np.isfinite(idx)], (idx[np.isfinite(idx)] > 0).astype("uint8"))
            )
            add(f"s2_{y}", f"mask mentah Tahap 6 {idx_name} tidak tertimpa", ok_raw)

        with rasterio.open(S2.S2_MASKS_DIR / f"s2_{y}_MNDWI_zero_clean_water.tif") as cw, \
             rasterio.open(S2.S2_MASKS_DIR / f"s2_{y}_MNDWI_zero_sea.tif") as se:
            cw_arr, se_arr = cw.read(1), se.read(1)
            add(
                f"s2_{y}",
                "clean_water & sea_mask kelas valid {0,1,255} dan sea subset clean_water",
                set(np.unique(cw_arr)) <= {0, 1, 255}
                and set(np.unique(se_arr)) <= {0, 1, 255}
                and int((se_arr == 1).sum()) > 0
                and bool(np.all((se_arr == 1) <= (cw_arr == 1))),
                f"sea_px={int((se_arr == 1).sum())}, water_px={int((cw_arr == 1).sum())}",
            )

    # 2. Kontur garis pantai Sentinel-2
    for y in years:
        p = S2.S2_SHORELINE_DIR / f"s2_shoreline_{y}.geojson"
        ok_exists = p.exists()
        if ok_exists:
            gdf = gpd.read_file(p)
            add(
                f"s2_{y}",
                "s2_shoreline GeoJSON non-kosong & EPSG:32649",
                len(gdf) > 0 and gdf.crs is not None and gdf.crs.to_string() == "EPSG:32649" and bool(gdf.geometry.is_valid.all()),
                f"segments={len(gdf)}, total_len_m={gdf.geometry.length.sum():.1f}",
            )
        else:
            add(f"s2_{y}", "s2_shoreline GeoJSON ada", False)

    # 3. Deteksi tepi bebas bocor NoData (Landsat & Sentinel-2)
    for sensor, prefix, mask_dir in [
        ("landsat", "landsat", C.MASKS_DIR),
        ("sentinel2", "s2", S2.S2_MASKS_DIR),
    ]:
        for y in years:
            with rasterio.open(mask_dir / f"{prefix}_{y}_MNDWI_zero_sea.tif") as ms:
                sea_valid = ms.read(1) != 255
            for op in ("sobel_bin", "canny", "morph_edge"):
                ep = ED.EDGES_DIR / f"{prefix}_{y}_{op}.tif"
                with rasterio.open(ep) as es:
                    arr = es.read(1)
                    crs_ok = es.crs.to_string() == "EPSG:32649"
                no_leak = bool(np.all(arr[~sea_valid] == 255))
                n_edges = int((arr == 1).sum())
                add(f"{sensor}_{y}", f"edge {op} CRS & NoData aman", crs_ok and no_leak and n_edges > 0, f"edges={n_edges}")

    # 4. Chain Code lossless (galat piksel == 0)
    for prefix in ("landsat", "s2"):
        for y in years:
            cp = CR.CONTOURS_DIR / f"{prefix}_{y}_chain_codes.json"
            data = json.loads(cp.read_text(encoding="utf-8"))
            s = data["summary"]
            codes_ok = all(set(seg["chain_code"]) <= set(range(8)) for seg in data["segments"])
            add(
                f"{prefix}_{y}",
                "Chain Code 8-arah & rekonstruksi lossless (err=0)",
                s["n_segments"] > 0 and s["max_reconstruction_pixel_error"] == 0 and codes_ok,
                f"segs={s['n_segments']}, steps={s['total_steps']}, len_m={s['total_freeman_length_m']}",
            )

    # 5. Fourier Descriptor konvergensi RMSE = 0 pada K = 256
    for prefix in ("landsat", "s2"):
        for y in years:
            fp = CR.CONTOURS_DIR / f"{prefix}_{y}_fourier_descriptors.json"
            data = json.loads(fp.read_text(encoding="utf-8"))
            for tname, tobj in data["targets"].items():
                last_rec = tobj["reconstructions_by_K"][-1]
                add(
                    f"{prefix}_{y}",
                    f"Fourier {tname}: N=512 & rekonstruksi penuh K=256",
                    tobj["n_points"] == 512 and last_rec["K"] == 256 and last_rec["rmse_m"] < 1e-3,
                    f"K10_E={tobj['energy_ratio_K10']:.4f}, K256_rmse={last_rec['rmse_m']}",
                )

    # 6. Semua figur Tahap 7 non-kosong
    figs = [
        S2.S2_FIGURES_DIR / "s2_07_threshold_morphology_sea.png",
        *[F7.FIG7_DIR / f for f in [
            "01_edge_detection_landsat.png",
            "02_edge_detection_sentinel2.png",
            "03_edge_vs_contour_overlay.png",
            "04_shoreline_contours_landsat_vs_s2.png",
            "05_chain_code_representation.png",
            "06_fourier_descriptors_reconstruction.png",
            "07_fourier_spectra_and_rmse.png",
        ]],
    ]
    for fp in figs:
        ok = fp.exists()
        if ok:
            im = imread(fp)
            ok = im.ndim == 3 and im.shape[0] > 300 and float(im[..., :3].std()) > 0.01
        add("figures", f"figur {fp.name} ada & tidak kosong", ok)

    df = pd.DataFrame(checks)
    df.to_csv(C.METRICS_DIR / "stage7_validation_checks.csv", index=False)
    return df


def run(years=S2.YEARS) -> dict:
    s2_seg_df, s2_eval = S2SEG.run(years)
    contour_cmp_df, edge_df = ED.run(years)
    cc_sum_df, _, fd_sum_df, _ = CR.run(years)
    fig_paths = F7.run()
    val_df = run_validation_checks(years)

    n_pass = int((val_df["status"] == "PASS").sum())
    n_fail = int((val_df["status"] == "FAIL").sum())
    summary = {
        "stage": "Tahap 7 — Segmentasi Final S2, Deteksi Tepi, Kontur, Chain Code, Fourier Descriptor",
        "s2_primary_segmentation": {
            "index": s2_eval["primary_index"],
            "method": s2_eval["primary_method"],
            "threshold": s2_eval["primary_threshold"],
            "morph_kernel": s2_eval["morph_kernel"],
            "min_object_pixels_10m": s2_eval["min_object_pixels_10m"],
        },
        "contour_comparison_rows": len(contour_cmp_df),
        "edge_evaluation_rows": len(edge_df),
        "chain_code_summary": cc_sum_df.to_dict(orient="records"),
        "fourier_summary_rows": len(fd_sum_df),
        "figures": fig_paths,
        "validation": {
            "total_checks": int(len(val_df)),
            "pass": n_pass,
            "fail": n_fail,
        },
    }
    (C.METRICS_DIR / "stage7_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    res = run()
    print(json.dumps(res["validation"], indent=2))
    if res["validation"]["fail"] > 0:
        df = pd.read_csv(C.METRICS_DIR / "stage7_validation_checks.csv")
        print(df[df["status"] == "FAIL"].to_string(index=False))
        raise SystemExit(1)
    print("TAHAP 7 SELESAI DAN TERVALIDASI:", res["validation"])
