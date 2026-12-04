"""Akuisisi Landsat 8/9 C2 L2 lewat STAC Microsoft Planetary Computer (jalur alternatif GEE).

Data di Planetary Computer adalah salinan produk USGS Landsat Collection 2 Level-2
(Product ID dan nilai piksel sama dengan di USGS/GEE). Tidak perlu akun.

    python -m src.stac_acquisition

Langkah identik dengan src/gee_acquisition.py:
- query per tahun (hanya platform landsat-8/landsat-9 agar penomoran band sama),
- hitung fraksi AOI bersih dari QA_PIXEL (dibaca langsung dari COG pada window AOI),
- pilih scene dengan aturan select_scenes() yang sama,
- unduh SR_B2..SR_B7 + QA_PIXEL pada GRID ASLI Landsat (EPSG:32649 / UTM 49N, northing negatif di belahan selatan, 30 m), tanpa resampling,
  dengan window yang di-snap ke grid piksel sehingga kedua tahun memiliki grid identik.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import planetary_computer as pc
import pystac_client
import rasterio
import requests
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds

from . import config as C
from .gee_acquisition import select_scenes, write_metadata

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
ASSET_MAP = {"SR_B2": "blue", "SR_B3": "green", "SR_B4": "red", "SR_B5": "nir08",
             "SR_B6": "swir16", "SR_B7": "swir22", "QA_PIXEL": "qa_pixel"}


def aoi_bbox_wgs84() -> list[float]:
    gj = json.loads(C.AOI_PATH.read_text(encoding="utf-8"))
    xs, ys = zip(*gj["features"][0]["geometry"]["coordinates"][0])
    return [min(xs), min(ys), max(xs), max(ys)]


def snapped_bounds(src, bbox_wgs84):
    """Bounds AOI dalam CRS raster, di-snap ke tepi piksel grid Landsat."""
    l, b, r, t = transform_bounds("EPSG:4326", src.crs, *bbox_wgs84, densify_pts=21)
    tr = src.transform
    px, py = tr.a, -tr.e
    l = tr.c + np.floor((l - tr.c) / px) * px
    r = tr.c + np.ceil((r - tr.c) / px) * px
    t = tr.f - np.floor((tr.f - t) / py) * py
    b = tr.f - np.ceil((tr.f - b) / py) * py
    return l, b, r, t


def qa_clear_fraction(qa: np.ndarray) -> float:
    bad = np.zeros(qa.shape, bool)
    for bit in C.QA_MASK_BITS.values():
        bad |= (qa & (1 << bit)) != 0
    return float((~bad).mean())


def search_items(year: int):
    cat = pystac_client.Client.open(STAC_URL, modifier=pc.sign_inplace)
    s = cat.search(collections=["landsat-c2-l2"], bbox=aoi_bbox_wgs84(),
                   datetime=f"{year}-01-01/{year}-12-31",
                   query={"eo:cloud_cover": {"lt": C.MAX_SCENE_CLOUD},
                          "platform": {"in": ["landsat-8", "landsat-9"]}})
    return list(s.items())


def candidate_table(years) -> tuple[pd.DataFrame, dict]:
    rows, items = [], {}
    bbox = aoi_bbox_wgs84()
    for y in years:
        for it in search_items(y):
            if it.properties.get("landsat:collection_category") not in (None, "T1"):
                continue
            with rasterio.open(it.assets["qa_pixel"].href) as src:
                win = from_bounds(*snapped_bounds(src, bbox), transform=src.transform).round_offsets().round_lengths()
                qa = src.read(1, window=win)
                epsg = src.crs.to_epsg()
            p = it.properties
            rows.append({
                "year": y, "stac_item_id": it.id, "asset_id": f"planetarycomputer:landsat-c2-l2/{it.id}",
                "SPACECRAFT_ID": p.get("platform", "").upper().replace("-", "_"),
                "DATE_ACQUIRED": pd.Timestamp(it.datetime).tz_convert(None).normalize(),
                "SCENE_CENTER_TIME": pd.Timestamp(it.datetime).strftime("%H:%M:%S.%f"),
                "CLOUD_COVER": p.get("eo:cloud_cover"), "CLOUD_COVER_LAND": p.get("landsat:cloud_cover_land"),
                "WRS_PATH": int(p.get("landsat:wrs_path")), "WRS_ROW": int(p.get("landsat:wrs_row")),
                "SUN_ELEVATION": p.get("view:sun_elevation"), "PROCESSING_LEVEL": "L2SP",
                "COLLECTION_CATEGORY": p.get("landsat:collection_category"),
                "AOI_CLEAR_FRACTION": qa_clear_fraction(qa), "native_epsg": epsg,
            })
            items[it.id] = it
            print(f"  {it.id}  scene cloud {p.get('eo:cloud_cover'):6.2f}%  AOI clear {rows[-1]['AOI_CLEAR_FRACTION']:.3f}")
    df = pd.DataFrame(rows).sort_values("DATE_ACQUIRED").reset_index(drop=True)
    df["doy"] = df.DATE_ACQUIRED.dt.day_of_year
    df["month"] = df.DATE_ACQUIRED.dt.month
    return df, items


def fetch_product_id(item) -> dict:
    """Ambil LANDSAT_PRODUCT_ID resmi (berisi tanggal proses) dari file MTL scene."""
    mtl = requests.get(item.assets["mtl.json"].href, timeout=120).json()
    meta = mtl["LANDSAT_METADATA_FILE"]
    return {
        "LANDSAT_PRODUCT_ID": meta["PRODUCT_CONTENTS"]["LANDSAT_PRODUCT_ID"],
        "SCENE_CENTER_TIME": meta["IMAGE_ATTRIBUTES"]["SCENE_CENTER_TIME"],
        "CLOUD_COVER": float(meta["IMAGE_ATTRIBUTES"]["CLOUD_COVER"]),
        "SUN_ELEVATION": float(meta["IMAGE_ATTRIBUTES"]["SUN_ELEVATION"]),
        "PROCESSING_LEVEL": meta["PRODUCT_CONTENTS"]["PROCESSING_LEVEL"],
        "MTL_SR_MULT_B2": float(meta["LEVEL2_SURFACE_REFLECTANCE_PARAMETERS"]["REFLECTANCE_MULT_BAND_2"]),
        "MTL_SR_ADD_B2": float(meta["LEVEL2_SURFACE_REFLECTANCE_PARAMETERS"]["REFLECTANCE_ADD_BAND_2"]),
    }


def download_item(item, out_path) -> None:
    bbox = aoi_bbox_wgs84()
    arrays, profile = [], None
    for band in C.SR_BANDS + [C.QA_BAND]:
        with rasterio.open(item.assets[ASSET_MAP[band]].href) as src:
            bounds = snapped_bounds(src, bbox)
            win = from_bounds(*bounds, transform=src.transform).round_offsets().round_lengths()
            arrays.append(src.read(1, window=win))
            if profile is None:
                profile = {"driver": "GTiff", "dtype": "uint16", "crs": src.crs,
                           "transform": src.window_transform(win), "width": int(win.width),
                           "height": int(win.height), "count": 7, "nodata": 0,
                           "compress": "deflate", "tiled": True}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out_path, "w", **profile) as dst:
        for i, (band, arr) in enumerate(zip(C.SR_BANDS + [C.QA_BAND], arrays), start=1):
            dst.write(arr.astype("uint16"), i)
            dst.set_band_description(i, band)
        dst.update_tags(product_id=item.properties.get("landsat:scene_id", item.id), stac_item=item.id,
                        source="Microsoft Planetary Computer STAC landsat-c2-l2 (USGS Landsat C2 L2)",
                        values="DN asli C2 L2 (belum di-scale). SR = DN*0.0000275-0.2")


def main():
    C.ensure_dirs()
    print("Mencari kandidat scene ...")
    cands, items = candidate_table(C.YEARS)
    sel = select_scenes(cands, C.YEARS)
    extra = [fetch_product_id(items[i]) for i in sel.stac_item_id]
    for k in extra[0]:
        sel[k] = [e[k] for e in extra]
    cands.to_csv(C.CANDIDATES_CSV, index=False)
    write_metadata(sel, "Microsoft Planetary Computer STAC (landsat-c2-l2) - salinan USGS Landsat C2 L2")
    print(sel[["year", "LANDSAT_PRODUCT_ID", "DATE_ACQUIRED", "AOI_CLEAR_FRACTION", "selection_reason"]].to_string())
    for _, r in sel.iterrows():
        out = C.raw_path(int(r.year))
        download_item(items[r.stac_item_id], out)
        print("tersimpan:", out)


if __name__ == "__main__":
    main()
