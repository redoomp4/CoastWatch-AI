"""Pencarian, verifikasi, dan unduh scene Landsat 8/9 C2 L2 lewat Google Earth Engine.

Cara pakai (setelah autentikasi, lihat documentation/gee_auth.md):
    python -m src.gee_acquisition --project <ID_CLOUD_PROJECT>

Alur:
1. Query koleksi LC08 (+LC09 untuk tahun >= 2022) pada AOI dan tahun target.
2. Untuk setiap scene, hitung fraksi piksel AOI yang bersih dari QA_PIXEL
   (bukan hanya CLOUD_COVER seluruh scene).
3. Simpan semua kandidat ke documentation/scene_candidates.csv.
4. Pilih scene: AOI bersih >= MIN_AOI_CLEAR_FRACTION, utamakan musim kemarau,
   dan untuk tahun kedua pilih tanggal (day-of-year) terdekat dengan tahun pertama
   agar kondisi musim sebanding.
5. Unduh band SR_B2..SR_B7 + QA_PIXEL (nilai DN asli, bukan thumbnail) dalam
   EPSG:32649 (CRS asli USGS Landsat C2) 30 m, region AOI, ke dataset/landsat_<tahun>/.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import zipfile

import pandas as pd
import requests

from . import config as C


def init_ee(project: str | None):
    import ee
    project = project or os.environ.get("EE_PROJECT")
    ee.Initialize(project=project) if project else ee.Initialize()
    return ee


def aoi_geometry(ee):
    gj = json.loads(C.AOI_PATH.read_text(encoding="utf-8"))
    return ee.Geometry(gj["features"][0]["geometry"])


def _qa_clear(ee, img):
    qa = img.select(C.QA_BAND)
    bad = 0
    for bit in C.QA_MASK_BITS.values():
        bad = qa.bitwiseAnd(1 << bit).neq(0) if bad == 0 else bad.Or(qa.bitwiseAnd(1 << bit).neq(0))
    return bad.Not()


def collection_for_year(ee, year: int, aoi):
    ids = ["LC08"] + (["LC09"] if year >= 2022 else [])
    col = None
    for sid in ids:
        c = (ee.ImageCollection(C.GEE_COLLECTIONS[sid])
             .filterBounds(aoi)
             .filterDate(f"{year}-01-01", f"{year + 1}-01-01")
             .filter(ee.Filter.lt("CLOUD_COVER", C.MAX_SCENE_CLOUD)))
        col = c if col is None else col.merge(c)
    return col


def scene_table(ee, year: int, aoi) -> pd.DataFrame:
    col = collection_for_year(ee, year, aoi)

    def add_stats(img):
        clear = _qa_clear(ee, img).rename("clear")
        frac = clear.reduceRegion(ee.Reducer.mean(), aoi, 30, maxPixels=1e9).get("clear")
        return img.set("AOI_CLEAR_FRACTION", frac)

    props = ["LANDSAT_PRODUCT_ID", "SPACECRAFT_ID", "DATE_ACQUIRED", "SCENE_CENTER_TIME",
             "CLOUD_COVER", "CLOUD_COVER_LAND", "WRS_PATH", "WRS_ROW", "SUN_ELEVATION",
             "PROCESSING_LEVEL", "COLLECTION_CATEGORY", "AOI_CLEAR_FRACTION"]
    fc = col.map(add_stats)
    info = fc.toList(500).map(lambda im: ee.Image(im).toDictionary(props).set("system_index",
                              ee.Image(im).get("system:index")).set("asset_id", ee.Image(im).get("system:id"))).getInfo()
    df = pd.DataFrame(info)
    if df.empty:
        return df
    df["year"] = year
    df["DATE_ACQUIRED"] = pd.to_datetime(df["DATE_ACQUIRED"])
    df["doy"] = df["DATE_ACQUIRED"].dt.day_of_year
    df["month"] = df["DATE_ACQUIRED"].dt.month
    return df.sort_values("DATE_ACQUIRED").reset_index(drop=True)


def select_scenes(cands: pd.DataFrame, years: list[int]) -> pd.DataFrame:
    """Pilih satu scene per tahun dengan aturan yang terdokumentasi."""
    chosen = []
    ref_doy = None
    for y in years:
        d = cands[(cands.year == y) & (cands.AOI_CLEAR_FRACTION >= C.MIN_AOI_CLEAR_FRACTION)].copy()
        reason = f"AOI bersih >= {C.MIN_AOI_CLEAR_FRACTION:.0%}"
        if d.empty:
            d = cands[cands.year == y].copy()
            reason = "TIDAK ADA scene memenuhi ambang AOI bersih; dipilih fraksi bersih tertinggi"
        dry = d[d.month.isin(C.PREFERRED_MONTHS)]
        if not dry.empty:
            d, reason = dry, reason + "; musim kemarau (Mei-Okt)"
        if ref_doy is None:
            pick = d.sort_values(["AOI_CLEAR_FRACTION", "CLOUD_COVER"], ascending=[False, True]).iloc[0]
            reason += "; fraksi AOI bersih tertinggi (tahun acuan)"
        else:
            d["doy_diff"] = (d.doy - ref_doy).abs()
            d = d[d.AOI_CLEAR_FRACTION >= d.AOI_CLEAR_FRACTION.max() - 0.05]
            pick = d.sort_values(["doy_diff", "AOI_CLEAR_FRACTION"], ascending=[True, False]).iloc[0]
            reason += f"; day-of-year terdekat dengan tahun acuan (selisih {int(pick.doy_diff)} hari)"
        ref_doy = ref_doy or int(pick.doy)
        row = pick.to_dict()
        row["selection_reason"] = reason
        chosen.append(row)
    return pd.DataFrame(chosen)


def download_scene(ee, asset_id: str, aoi, out_path) -> None:
    img = ee.Image(asset_id).select(C.SR_BANDS + [C.QA_BAND]).toUint16()
    url = img.getDownloadURL({"region": aoi, "scale": C.PIXEL_SIZE_M, "crs": C.TARGET_CRS,
                              "format": "GEO_TIFF", "filePerBand": False})
    r = requests.get(url, timeout=600)
    r.raise_for_status()
    data = r.content
    if data[:2] == b"PK":  # kadang dikirim sebagai zip
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            data = z.read([n for n in z.namelist() if n.endswith(".tif")][0])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(data)


def write_metadata(sel: pd.DataFrame, source: str) -> None:
    md = pd.DataFrame({
        "year": sel.year,
        "sensor": sel.SPACECRAFT_ID,
        "product_id": sel.LANDSAT_PRODUCT_ID,
        "date_acquired": pd.to_datetime(sel.DATE_ACQUIRED).dt.strftime("%Y-%m-%d"),
        "scene_center_time_utc": sel.SCENE_CENTER_TIME,
        "wrs_path_row": sel.WRS_PATH.astype(int).astype(str) + "/" + sel.WRS_ROW.astype(int).astype(str),
        "processing_level": sel.PROCESSING_LEVEL,
        "collection_category": sel.COLLECTION_CATEGORY,
        "cloud_cover_scene_pct": sel.CLOUD_COVER,
        "aoi_clear_fraction_qa": sel.AOI_CLEAR_FRACTION.round(4),
        "sun_elevation_deg": sel.SUN_ELEVATION,
        "bands": ",".join(C.SR_BANDS + [C.QA_BAND]),
        "pixel_size_m": C.PIXEL_SIZE_M,
        "crs_export": C.TARGET_CRS,
        "source": source,
        "asset_or_item_id": sel.asset_id,
        "raw_file": [str(C.raw_path(int(y)).relative_to(C.ROOT)).replace("\\", "/") for y in sel.year],
        "tide_condition": "BELUM DIKETAHUI - perlu data pasang surut (BIG/ina-sealevel) untuk jam akuisisi",
        "selection_reason": sel.selection_reason,
    })
    md.to_csv(C.METADATA_CSV, index=False)


def check_gee_status(project: str | None = None) -> dict:
    """Periksa ketersediaan library earthengine-api dan status autentikasi tanpa meminta kredensial."""
    try:
        import ee
    except ImportError as exc:
        return {"library_installed": False, "authenticated": False, "status": "BLOCKED",
                "detail": f"Library earthengine-api belum terpasang di Python ini: {exc}"}
    try:
        proj = project or os.environ.get("EE_PROJECT")
        ee.Initialize(project=proj) if proj else ee.Initialize()
        return {"library_installed": True, "authenticated": True, "ee_version": ee.__version__,
                "project": proj, "status": "READY"}
    except Exception as exc:
        return {"library_installed": True, "authenticated": False, "ee_version": ee.__version__,
                "status": "BLOCKED", "detail": f"{type(exc).__name__}: {exc}"}


def cross_check_with_local_metadata(ee, project: str | None = None) -> pd.DataFrame:
    """Bandingkan metadata scene lokal (STAC Planetary Computer) dengan katalog GEE secara non-destruktif."""
    aoi = aoi_geometry(ee)
    gee_cands = pd.concat([scene_table(ee, y, aoi) for y in C.YEARS], ignore_index=True)
    local_meta = pd.read_csv(C.METADATA_CSV)
    merged = local_meta[["year", "product_id", "date_acquired", "cloud_cover_scene_pct", "aoi_clear_fraction_qa"]].merge(
        gee_cands[["year", "LANDSAT_PRODUCT_ID", "CLOUD_COVER", "AOI_CLEAR_FRACTION"]],
        left_on=["year", "product_id"], right_on=["year", "LANDSAT_PRODUCT_ID"], how="left"
    )
    return merged


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=None, help="Google Cloud project ID terdaftar di Earth Engine")
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--check-only", action="store_true", help="Hanya periksa status library & autentikasi GEE")
    a = ap.parse_args()
    if a.check_only:
        import json
        print(json.dumps(check_gee_status(a.project), indent=2))
        return
    C.ensure_dirs()
    ee = init_ee(a.project)
    aoi = aoi_geometry(ee)
    cands = pd.concat([scene_table(ee, y, aoi) for y in C.YEARS], ignore_index=True)
    cands.to_csv(C.CANDIDATES_CSV, index=False)
    print(cands[["year", "LANDSAT_PRODUCT_ID", "DATE_ACQUIRED", "CLOUD_COVER", "AOI_CLEAR_FRACTION"]].to_string())
    sel = select_scenes(cands, C.YEARS)
    write_metadata(sel, "Google Earth Engine (LANDSAT/LC0x/C02/T1_L2)")
    print(sel[["year", "LANDSAT_PRODUCT_ID", "selection_reason"]].to_string())
    if not a.no_download:
        for _, r in sel.iterrows():
            out = C.raw_path(int(r.year))
            download_scene(ee, r.asset_id, aoi, out)
            print("tersimpan:", out)


if __name__ == "__main__":
    main()
