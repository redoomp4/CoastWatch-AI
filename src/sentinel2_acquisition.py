"""Verifikasi kandidat, pemilihan scene, dan unduh AOI-windowed Sentinel-2 L2A via MPC STAC.

Penggunaan:
    python -m src.sentinel2_acquisition
    python -m src.sentinel2_acquisition --candidates-only
"""
from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import requests
from rasterio.features import geometry_mask
from rasterio.warp import transform_bounds, transform_geom
from rasterio.windows import from_bounds

from . import sentinel2_config as S2


def get_sas_token() -> str:
    r = requests.get(S2.SAS_TOKEN_URL, timeout=30)
    r.raise_for_status()
    return r.json()["token"]


def sign_url(href: str, token: str) -> str:
    sep = "&" if "?" in href else "?"
    return f"{href}{sep}{token}"


def load_aoi_wgs84() -> tuple[dict, list[float]]:
    gj = json.loads(S2.AOI_PATH.read_text(encoding="utf-8"))
    geom = gj["features"][0]["geometry"]
    xs, ys = zip(*geom["coordinates"][0])
    return geom, [min(xs), min(ys), max(xs), max(ys)]


def snapped_bounds_20m(src_20m, bbox_wgs84: list[float]) -> tuple[float, float, float, float]:
    """Snap bounds AOI ke tepi grid 20 m agar window 10 m dan 20 m tepat sejajar (rasio 2:1)."""
    l, b, r, t = transform_bounds("EPSG:4326", src_20m.crs, *bbox_wgs84, densify_pts=21)
    tr = src_20m.transform
    px, py = tr.a, -tr.e  # 20.0, 20.0
    l = tr.c + np.floor((l - tr.c) / px) * px
    r = tr.c + np.ceil((r - tr.c) / px) * px
    t = tr.f - np.floor((tr.f - t) / py) * py
    b = tr.f - np.ceil((tr.f - b) / py) * py
    return float(l), float(b), float(r), float(t)


def search_stac_items(year: int, bbox: list[float]) -> list[dict]:
    payload = {
        "collections": [S2.COLLECTION],
        "bbox": bbox,
        "datetime": f"{year}-05-01T00:00:00Z/{year}-10-31T23:59:59Z",
        "limit": 100,
    }
    r = requests.post(f"{S2.STAC_URL}/search", json=payload, timeout=30)
    r.raise_for_status()
    return r.json().get("features", [])


def inspect_candidates(years: list[int] = S2.YEARS) -> tuple[pd.DataFrame, dict[str, dict]]:
    """Periksa kandidat Sentinel-2 musim kemarau + sekitar tanggal Landsat menggunakan SCL pada AOI."""
    geom_wgs, bbox = load_aoi_wgs84()
    token = get_sas_token()
    rows, items = [], {}

    for year in years:
        ls_date = np.datetime64(S2.LANDSAT_REF_DATES[year])
        sh_path = S2.SHORELINE_DIR / f"shoreline_{year}.geojson"
        coast_union = gpd.read_file(sh_path).to_crs(S2.NATIVE_CRS).buffer(300).union_all() if sh_path.exists() else None

        feats = search_stac_items(year, bbox)
        picked = {}
        for f in feats:
            cc = f["properties"].get("eo:cloud_cover", 100.0)
            dt_day = np.datetime64(f["properties"]["datetime"][:10])
            days_ls = abs(int((dt_day - ls_date).astype(int)))
            if cc < 25.0 or (days_ls <= 15 and cc < S2.MAX_SCENE_CLOUD):
                picked[f["id"]] = f

        for iid, f in sorted(picked.items(), key=lambda kv: kv[1]["properties"]["datetime"]):
            p = f["properties"]
            scl_href = sign_url(f["assets"]["SCL"]["href"], token)
            with rasterio.open(scl_href) as src:
                bounds = snapped_bounds_20m(src, bbox)
                win = from_bounds(*bounds, transform=src.transform).round_offsets().round_lengths()
                scl = src.read(1, window=win)
                wtr = src.window_transform(win)
                geom_utm = transform_geom("EPSG:4326", src.crs, geom_wgs)
                inside = ~geometry_mask([geom_utm], out_shape=scl.shape, transform=wtr, invert=False)
                vals = scl[inside]
                n_in = int(vals.size)
                bad = np.isin(vals, S2.SCL_BAD_CLASSES)
                aoi_clear = float(1.0 - bad.mean()) if n_in > 0 else 0.0

                coast_clear = np.nan
                if coast_union is not None:
                    coast = inside & (~geometry_mask([coast_union], out_shape=scl.shape, transform=wtr, invert=False))
                    if coast.any():
                        coast_clear = float(1.0 - np.isin(scl[coast], S2.SCL_BAD_CLASSES).mean())

                scl_nodata = int((vals == 0).sum())
                scl_shadow = int((vals == 3).sum())
                scl_cloud = int(np.isin(vals, [8, 9]).sum())
                scl_cirrus = int((vals == 10).sum())
                scl_dark = int((vals == 2).sum())
                crs_str = src.crs.to_string()

            dt_str = p["datetime"]
            d_obj = pd.Timestamp(dt_str).tz_convert(None)
            days_ls = abs((d_obj.normalize() - pd.Timestamp(S2.LANDSAT_REF_DATES[year])).days)
            rows.append({
                "year": year,
                "stac_item_id": iid,
                "product_id": p.get("s2:granule_id") or iid,
                "platform": p.get("platform"),
                "datetime_utc": dt_str,
                "date_acquired": d_obj.strftime("%Y-%m-%d"),
                "doy": int(d_obj.day_of_year),
                "days_from_landsat": int(days_ls),
                "mgrs_tile": p.get("s2:mgrs_tile"),
                "processing_baseline": str(p.get("s2:processing_baseline")),
                "native_crs": crs_str,
                "cloud_cover_scene_pct": round(float(p.get("eo:cloud_cover", np.nan)), 4),
                "aoi_pixels_20m": n_in,
                "aoi_clear_fraction_scl": round(aoi_clear, 6),
                "coastal_300m_clear_fraction": round(coast_clear, 6) if np.isfinite(coast_clear) else np.nan,
                "aoi_scl_nodata_px": scl_nodata,
                "aoi_scl_shadow_px": scl_shadow,
                "aoi_scl_cloud_px": scl_cloud,
                "aoi_scl_cirrus_px": scl_cirrus,
                "aoi_scl_dark_px": scl_dark,
                "has_required_bands": all(b in f["assets"] for b in S2.BANDS_10M + S2.BANDS_20M),
            })
            items[iid] = f

    df = pd.DataFrame(rows).sort_values(["year", "date_acquired"]).reset_index(drop=True)
    return df, items


def select_sentinel2_scenes(cands: pd.DataFrame, years: list[int] = S2.YEARS) -> pd.DataFrame:
    """Pilih 1 scene Sentinel-2 per tahun berdasarkan cakupan AOI penuh, kualitas piksel pantai/AOI,
    nol/minim cirrus, dan kedekatan musim dengan Landsat serta pasangan tahunnya."""
    chosen = []
    for year in years:
        d = cands[
            (cands.year == year)
            & (cands.has_required_bands)
            & (cands.aoi_scl_nodata_px == 0)
            & (cands.aoi_clear_fraction_scl >= S2.MIN_AOI_CLEAR_FRACTION)
        ].copy()
        if d.empty:
            raise RuntimeError(f"Tidak ada kandidat Sentinel-2 layak untuk tahun {year}.")

        # Tahap 6 (revisi aturan): objek penelitian adalah garis pantai, sehingga kualitas piksel
        # zona pantai (buffer 300 m garis pantai Landsat) lebih menentukan daripada fraksi AOI total
        # (yang bisa turun karena cirrus tipis di daratan jauh dari pantai). Urutan aturan:
        #  1) AOI penuh (0 nodata), aoi_clear >= MIN_AOI_CLEAR_FRACTION, coast_clear >= MIN_COAST_CLEAR;
        #  2) utamakan kandidat dalam jendela +-DATE_WINDOW_DAYS dari tanggal Landsat (pasang surut &
        #     kondisi tambak paling mirip); bila kosong, pakai semua kandidat lolos;
        #  3) di dalam jendela, ambil kandidat dengan coast_clear >= (maks - COAST_TOL),
        #     lalu pilih yang paling dekat tanggal Landsat.
        d = d[d.coastal_300m_clear_fraction >= S2.MIN_COAST_CLEAR_FRACTION]
        if d.empty:
            raise RuntimeError(f"Tidak ada kandidat dengan coast_clear >= {S2.MIN_COAST_CLEAR_FRACTION} ({year}).")
        in_win = d[d.days_from_landsat <= S2.DATE_WINDOW_DAYS]
        pool = in_win if not in_win.empty else d
        best_coast = pool.coastal_300m_clear_fraction.max()
        high_q = pool[pool.coastal_300m_clear_fraction >= best_coast - S2.COAST_CLEAR_TOL]
        high_q = high_q.sort_values(["days_from_landsat", "coastal_300m_clear_fraction"], ascending=[True, False])
        pick = high_q.iloc[0].to_dict()
        others = ", ".join(
            f"{r.date_acquired} (selisih {int(r.days_from_landsat)} h, coast={r.coastal_300m_clear_fraction:.4f}, "
            f"aoi={r.aoi_clear_fraction_scl:.4f})"
            for r in pool.itertuples() if r.stac_item_id != pick["stac_item_id"]
        )
        pick["selection_reason"] = (
            f"AOI penuh (0 nodata); dalam jendela +-{S2.DATE_WINDOW_DAYS} hari Landsat {S2.LANDSAT_REF_DATES[year]} "
            f"(selisih {int(pick['days_from_landsat'])} hari); coast_clear={pick['coastal_300m_clear_fraction']:.4f} "
            f"(>= maks jendela {best_coast:.4f} - {S2.COAST_CLEAR_TOL}); aoi_clear={pick['aoi_clear_fraction_scl']:.4f}"
            + (f"; pembanding di jendela: {others}" if others else "")
        )
        chosen.append(pick)
    return pd.DataFrame(chosen)


# band_id pada MTD_MSIL2A.xml (0-based): B01=0 ... B08=7, B8A=8, B09=9, B10=10, B11=11, B12=12
S2_BAND_IDS = {"B02": 1, "B03": 2, "B04": 3, "B08": 7, "B11": 11}


def parse_boa_radiometric_xml(xml_text: str) -> dict:
    """Baca BOA_QUANTIFICATION_VALUE dan BOA_ADD_OFFSET langsung dari MTD_MSIL2A.xml."""
    root = ET.fromstring(xml_text)
    pb_el = root.find(".//PROCESSING_BASELINE")
    quant_el = root.find(".//BOA_QUANTIFICATION_VALUE")
    offsets = {}
    for el in root.findall(".//BOA_ADD_OFFSET"):
        bid = el.attrib.get("band_id")
        if bid is not None and el.text is not None:
            offsets[int(bid)] = float(el.text)
    return {
        "xml_processing_baseline": pb_el.text.strip() if pb_el is not None and pb_el.text else None,
        "boa_quantification_value": float(quant_el.text) if quant_el is not None and quant_el.text else 10000.0,
        "boa_add_offset_by_band_id": offsets,
        # Baseline < 04.00 tidak memiliki elemen BOA_ADD_OFFSET -> offset 0 (bukan dikarang).
        "boa_add_offset_default": next(iter(offsets.values()), 0.0),
        "boa_add_offset_by_band": {b: offsets.get(i, 0.0) for b, i in S2_BAND_IDS.items()},
        "boa_add_offset_present": bool(offsets),
    }


def download_selected_scene(item: dict, year: int, token: str) -> dict:
    """Unduh hanya band 10 m (B02, B03, B04, B08) dan 20 m (B11, SCL) dalam window AOI tersnap,
    plus simpan STAC item JSON dan MTD_MSIL2A.xml untuk provenance."""
    _, bbox = load_aoi_wgs84()

    # Simpan STAC JSON dan XML metadata resmi
    S2.raw_stac_json_path(year).write_text(json.dumps(item, indent=2), encoding="utf-8")
    xml_href = sign_url(item["assets"]["product-metadata"]["href"], token)
    xml_text = requests.get(xml_href, timeout=60).text
    S2.raw_xml_path(year).write_text(xml_text, encoding="utf-8")
    rad = parse_boa_radiometric_xml(xml_text)

    # Tentukan bounds tepat pada grid 20 m (juga kelipatan tepat grid 10 m)
    with rasterio.open(sign_url(item["assets"]["SCL"]["href"], token)) as ref20:
        bounds = snapped_bounds_20m(ref20, bbox)

    # Unduh band 10 m
    arr10, prof10 = [], None
    for b in S2.BANDS_10M:
        with rasterio.open(sign_url(item["assets"][b]["href"], token)) as src:
            win = from_bounds(*bounds, transform=src.transform).round_offsets().round_lengths()
            arr10.append(src.read(1, window=win))
            if prof10 is None:
                prof10 = {
                    "driver": "GTiff",
                    "dtype": "uint16",
                    "crs": src.crs,
                    "transform": src.window_transform(win),
                    "width": int(win.width),
                    "height": int(win.height),
                    "count": len(S2.BANDS_10M),
                    "nodata": 0,
                    "compress": "deflate",
                    "tiled": True,
                }
    with rasterio.open(S2.raw_10m_path(year), "w", **prof10) as dst:
        for i, (b, a) in enumerate(zip(S2.BANDS_10M, arr10), start=1):
            dst.write(a.astype("uint16"), i)
            dst.set_band_description(i, b)
        dst.update_tags(
            stac_item_id=item["id"],
            datetime_utc=item["properties"]["datetime"],
            processing_baseline=str(item["properties"].get("s2:processing_baseline")),
            boa_quantification_value=str(rad["boa_quantification_value"]),
            boa_add_offset=str(rad["boa_add_offset_default"]),
            boa_add_offset_present=str(rad["boa_add_offset_present"]),
            attribution=S2.S2_ATTRIBUTION,
        )
        for i, b in enumerate(S2.BANDS_10M, start=1):
            dst.update_tags(i, boa_add_offset=str(rad["boa_add_offset_by_band"][b]))

    # Unduh band 20 m (B11, SCL)
    arr20, prof20 = [], None
    for b in S2.BANDS_20M:
        with rasterio.open(sign_url(item["assets"][b]["href"], token)) as src:
            win = from_bounds(*bounds, transform=src.transform).round_offsets().round_lengths()
            arr20.append(src.read(1, window=win))
            if prof20 is None:
                prof20 = {
                    "driver": "GTiff",
                    "dtype": "uint16",
                    "crs": src.crs,
                    "transform": src.window_transform(win),
                    "width": int(win.width),
                    "height": int(win.height),
                    "count": len(S2.BANDS_20M),
                    "nodata": 0,
                    "compress": "deflate",
                    "tiled": True,
                }
    with rasterio.open(S2.raw_20m_path(year), "w", **prof20) as dst:
        for i, (b, a) in enumerate(zip(S2.BANDS_20M, arr20), start=1):
            dst.write(a.astype("uint16"), i)
            dst.set_band_description(i, b)
        dst.update_tags(
            stac_item_id=item["id"],
            datetime_utc=item["properties"]["datetime"],
            processing_baseline=str(item["properties"].get("s2:processing_baseline")),
            boa_quantification_value=str(rad["boa_quantification_value"]),
            boa_add_offset=str(rad["boa_add_offset_default"]),
            boa_add_offset_present=str(rad["boa_add_offset_present"]),
            attribution=S2.S2_ATTRIBUTION,
        )
        dst.update_tags(1, boa_add_offset=str(rad["boa_add_offset_by_band"]["B11"]))

    return {
        "raw_10m_shape": f"{prof10['height']}x{prof10['width']}",
        "raw_20m_shape": f"{prof20['height']}x{prof20['width']}",
        "boa_quantification_value": rad["boa_quantification_value"],
        "boa_add_offset": rad["boa_add_offset_default"],
        "boa_add_offset_present": rad["boa_add_offset_present"],
        "boa_add_offset_by_band": json.dumps(rad["boa_add_offset_by_band"]),
        "xml_processing_baseline": rad["xml_processing_baseline"],
    }


def main(candidates_only: bool = False) -> pd.DataFrame:
    S2.ensure_s2_dirs()
    cands, items = inspect_candidates(S2.YEARS)
    cands.to_csv(S2.S2_CANDIDATES_CSV, index=False)
    sel = select_sentinel2_scenes(cands, S2.YEARS)
    print("=== KANDIDAT TERPILIH ===")
    print(sel[["year", "stac_item_id", "date_acquired", "processing_baseline", "cloud_cover_scene_pct",
               "aoi_clear_fraction_scl", "coastal_300m_clear_fraction", "days_from_landsat"]].to_string(index=False))

    if candidates_only:
        return sel

    token = get_sas_token()
    meta_rows = []
    for _, r in sel.iterrows():
        y = int(r["year"])
        it = items[r["stac_item_id"]]
        dl_info = download_selected_scene(it, y, token)
        meta_rows.append({
            "year": y,
            "sensor": str(r["platform"]),
            "stac_item_id": r["stac_item_id"],
            "product_id": it["properties"].get("s2:product_uri") or r["stac_item_id"],
            "granule_id": it["properties"].get("s2:granule_id"),
            "date_acquired": r["date_acquired"],
            "datetime_utc": r["datetime_utc"],
            "doy": int(r["doy"]),
            "days_from_landsat": int(r["days_from_landsat"]),
            "mgrs_tile": r["mgrs_tile"],
            "processing_baseline": r["processing_baseline"],
            "boa_quantification_value": dl_info["boa_quantification_value"],
            "boa_add_offset": dl_info["boa_add_offset"],
            "boa_add_offset_present_in_xml": dl_info["boa_add_offset_present"],
            "boa_add_offset_by_band": dl_info["boa_add_offset_by_band"],
            "xml_processing_baseline": dl_info["xml_processing_baseline"],
            "cloud_cover_scene_pct": r["cloud_cover_scene_pct"],
            "aoi_clear_fraction_scl": r["aoi_clear_fraction_scl"],
            "coastal_300m_clear_fraction": r["coastal_300m_clear_fraction"],
            "native_crs": r["native_crs"],
            "target_crs": S2.TARGET_CRS,
            "bands_10m": ",".join(S2.BANDS_10M),
            "bands_20m": ",".join(S2.BANDS_20M),
            "raw_10m_file": str(S2.raw_10m_path(y).relative_to(S2.ROOT)).replace("\\", "/"),
            "raw_20m_file": str(S2.raw_20m_path(y).relative_to(S2.ROOT)).replace("\\", "/"),
            "source": "Microsoft Planetary Computer STAC (sentinel-2-l2a)",
            "downloaded_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "selection_reason": r["selection_reason"],
        })
    pd.DataFrame(meta_rows).to_csv(S2.S2_METADATA_CSV, index=False)
    print(f"Metadata disimpan: {S2.S2_METADATA_CSV}")
    return pd.DataFrame(meta_rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates-only", action="store_true")
    args = ap.parse_args()
    main(candidates_only=args.candidates_only)
