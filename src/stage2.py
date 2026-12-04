"""Tahap 2 (Anggota 2): indeks -> segmentasi -> garis pantai -> pengukuran perubahan.

    python -m src.stage2
"""
from __future__ import annotations

import json

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio

from . import config as C
from . import indices, measurement, segmentation, shoreline

PRIMARY_INDEX = "MNDWI"
PRIMARY_METHOD = "zero"
# Alasan: histogram MNDWI bimodal tetapi sangat tidak seimbang (air ~80% AOI); Otsu jatuh di dalam
# mode air (0.27-0.32) dan mengklasifikasikan plume air keruh sebagai daratan. Ambang 0 (Xu 2006)
# terletak pada lantai lembah yang lebar dan datar (minimum numerik histogram_valley di 0.165 [2016]
# dan 0.025 [2026]; lihat segmentation_thresholds.csv).


def histogram_valley(index, bins=200):
    """Ambang lembah: frekuensi minimum (histogram dihaluskan) di antara puncak darat (nilai < 0)
    dan puncak air (nilai > 0). Dipakai sebagai pemeriksaan independen terhadap ambang 0."""
    v = index[np.isfinite(index)]
    h, e = np.histogram(v, bins=bins, range=(-1, 1))
    h = np.convolve(h, np.ones(9) / 9, mode="same")
    c = (e[:-1] + e[1:]) / 2
    land_peak = np.argmax(np.where(c < 0, h, -1))
    water_peak = np.argmax(np.where(c > 0, h, -1))
    i = land_peak + np.argmin(h[land_peak:water_peak + 1])
    return round(float(c[i]), 3)


def run(years=C.YEARS):
    C.ensure_dirs()
    seg_rows, shores = [], {}
    for y in years:
        idx = indices.compute_indices(y)
        _, prof = indices.load_index(y, "NDWI")
        seg_rows += segmentation.segment_year(y, idx, prof)
    seg = pd.DataFrame(seg_rows)
    seg["histogram_valley"] = [histogram_valley(indices.load_index(r.year, r["index"])[0]) for _, r in seg.iterrows()]
    seg.to_csv(C.METRICS_DIR / "segmentation_thresholds.csv", index=False)

    # Kesepakatan NDWI vs MNDWI (ambang 0 dan Otsu) per tahun
    agree = []
    for method in ["zero", "otsu"]:
        for y in years:
            a, _ = segmentation.load_mask(y, "NDWI", method)
            b, _ = segmentation.load_mask(y, "MNDWI", method)
            v = (a != 255) & (b != 255)
            agree.append({"year": y, "method": method,
                          "pixel_agreement": round(float((a[v] == b[v]).mean()), 4),
                          "ndwi_water_mndwi_land": int(((a == 1) & (b == 0)).sum()),
                          "ndwi_land_mndwi_water": int(((a == 0) & (b == 1)).sum())})
    pd.DataFrame(agree).to_csv(C.METRICS_DIR / "ndwi_vs_mndwi_agreement.csv", index=False)

    for y in years:
        sea, prof = segmentation.load_mask(y, PRIMARY_INDEX, PRIMARY_METHOD, "sea")
        gdf = shoreline.extract_shoreline(sea, prof["transform"], prof["crs"], y)
        shoreline.save_shoreline(gdf, y)
        shores[y] = gdf

    y0, y1 = years[0], years[-1]
    sea_arr = {}
    for y in (y0, y1):
        sea_arr[y], prof = segmentation.load_mask(y, PRIMARY_INDEX, PRIMARY_METHOD, "sea")
    baseline = gpd.read_file(C.BASELINE_PATH).to_crs(prof["crs"]).geometry.iloc[0]
    zones = gpd.read_file(C.ZONES_PATH).to_crs(prof["crs"])
    tr = measurement.build_transects(baseline, prof["crs"])
    res = measurement.measure_transects(tr, sea_arr, prof["transform"], (y0, y1), zones, shores=shores)
    res.to_file(C.SHORELINE_DIR / f"transects_{y0}_{y1}.geojson", driver="GeoJSON")
    res.drop(columns="geometry").to_csv(C.METRICS_DIR / f"transect_distances_{y0}_{y1}.csv", index=False)
    tsum = {"semua": measurement.transect_summary(res)}
    for z, g in res.groupby("zone"):
        tsum[z] = measurement.transect_summary(g)

    area = {}
    tol_mask = measurement.zone_raster_mask(zones, (prof["height"], prof["width"]), prof["transform"])
    for kind in ["water", "sea"]:
        m0, _ = segmentation.load_mask(y0, PRIMARY_INDEX, PRIMARY_METHOD, kind)
        m1, _ = segmentation.load_mask(y1, PRIMARY_INDEX, PRIMARY_METHOD, kind)
        s, chg = measurement.area_change(m0, m1)
        area[kind] = s
        if kind == "water":
            s_tol, _ = measurement.area_change(m0, m1, region_mask=tol_mask)
            s_nat, _ = measurement.area_change(m0, m1, region_mask=~tol_mask)
            area["water_tanggul_laut_tol"] = s_tol
            area["water_pesisir_alami"] = s_nat
        p = prof.copy(); p.update(dtype="uint8", nodata=255, count=1, compress="deflate")
        with rasterio.open(C.MASKS_DIR / f"change_{y0}_{y1}_{PRIMARY_INDEX}_{kind}.tif", "w", **p) as d:
            d.write(chg, 1)
            d.update_tags(classes="0 tetap darat,1 tetap air,2 darat->air,3 air->darat,255 NoData")
    pd.DataFrame(area).T.rename_axis("mask").to_csv(C.METRICS_DIR / f"area_change_{y0}_{y1}.csv")

    summary = {"primary": f"{PRIMARY_INDEX} {PRIMARY_METHOD}", "years": [y0, y1],
               "baseline_length_m": round(baseline.length, 1), "baseline": "aoi/baseline_offshore_DRAFT.geojson",
               "transects": tsum, "area_change_ha": area,
               "shoreline_segments": {str(y): int(len(g)) for y, g in shores.items()},
               "shoreline_total_length_m": {str(y): round(float(g.length_m.sum()), 1) for y, g in shores.items()}}
    (C.METRICS_DIR / "stage2_summary.json").write_text(json.dumps(summary, indent=2, default=float), encoding="utf-8")
    return seg, pd.DataFrame(agree), summary


if __name__ == "__main__":
    seg, agree, summ = run()
    print(seg.to_string()); print(agree.to_string()); print(json.dumps(summ, indent=2, default=float))
