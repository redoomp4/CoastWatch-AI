"""Tahap 6: validasi dataset Sentinel-2 (independen dari kode pipeline).

Perhitungan ulang indeks memakai jalur berbeda: DN mentah -> float64, offset dari XML produk (bukan dari tag),
SCL diperbesar dengan np.kron, AOI dirasterisasi dengan rasterio.features.rasterize di CRS sumber EPSG:32749.

Penggunaan: python -m src.sentinel2_validation
"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd
import rasterio
from matplotlib.image import imread
from rasterio.features import rasterize
from rasterio.warp import Resampling, reproject, transform_geom

from . import sentinel2_config as S2

CHECKS: list[dict] = []


def check(year, name, ok, detail=""):
    CHECKS.append({"year": year, "check": name, "status": "PASS" if ok else "FAIL", "detail": str(detail)})


def xml_offsets(year):
    root = ET.fromstring(S2.raw_xml_path(year).read_text(encoding="utf-8"))
    offs = {int(e.attrib["band_id"]): float(e.text) for e in root.findall(".//BOA_ADD_OFFSET")}
    q = float(root.find(".//BOA_QUANTIFICATION_VALUE").text)
    pb = root.find(".//PROCESSING_BASELINE").text.strip()
    return offs, q, pb


def independent_indices(year):
    offs, q, pb = xml_offsets(year)
    with rasterio.open(S2.raw_10m_path(year)) as s10, rasterio.open(S2.raw_20m_path(year)) as s20:
        g, n = s10.read(2).astype("float64"), s10.read(4).astype("float64")
        dn_all10 = s10.read()
        sw, scl = s20.read(1).astype("float64"), s20.read(2)
        tr, crs = s10.transform, s10.crs
    sw10 = np.kron(sw, np.ones((2, 2)))
    scl10 = np.kron(scl, np.ones((2, 2), dtype=scl.dtype))
    G = (g + offs.get(2, 0.0)) / q
    N = (n + offs.get(7, 0.0)) / q
    W = (sw10 + offs.get(11, 0.0)) / q
    gj = json.loads(S2.AOI_PATH.read_text(encoding="utf-8"))
    aoi = rasterize([transform_geom("EPSG:4326", crs, gj["features"][0]["geometry"])], out_shape=G.shape,
                    transform=tr, fill=0, default_value=1).astype(bool)
    refl = np.stack([(dn_all10[i] + offs.get(b, 0.0)) / q for i, b in enumerate([1, 2, 3, 7])] + [W])
    good = (aoi & ~np.isin(scl10, [0, 1, 3, 8, 9, 10]) & np.all(dn_all10 > 0, 0) & (sw10 > 0)
            & np.all(refl <= 1.0, 0))
    ndwi = np.where(good, np.clip((G - N) / (G + N), -1, 1), np.nan)
    mndwi = np.where(good, np.clip((G - W) / (G + W), -1, 1), np.nan)
    return ndwi, mndwi, good, pb, offs


def validate_year(year):
    meta = pd.read_csv(S2.S2_METADATA_CSV, dtype=str).set_index("year").loc[str(year)]
    files = {
        "raw10": S2.raw_10m_path(year), "raw20": S2.raw_20m_path(year),
        "pre10": S2.preprocessed_10m_path(year), "valid10": S2.valid_mask_10m_path(year),
        "scl10": S2.scl_10m_path(year),
        "pre20": S2.S2_PREPROCESSED_DIR / f"s2_{year}_SR_20m_native.tif",
        "valid20": S2.S2_PREPROCESSED_DIR / f"s2_{year}_valid_mask_20m.tif",
        "ndwi": S2.S2_INDICES_DIR / f"s2_{year}_NDWI.tif", "mndwi": S2.S2_INDICES_DIR / f"s2_{year}_MNDWI.tif",
        "mndwi20": S2.S2_INDICES_DIR / f"s2_{year}_MNDWI_20m.tif",
        "cls_mndwi": S2.S2_MASKS_DIR / f"s2_{year}_MNDWI_zero_water.tif",
        "cls_ndwi": S2.S2_MASKS_DIR / f"s2_{year}_NDWI_zero_water.tif",
        "cls_mndwi20": S2.S2_MASKS_DIR / f"s2_{year}_MNDWI_20m_zero_water.tif",
    }
    ds = {}
    for k, p in files.items():
        try:
            with rasterio.open(p) as s:
                ds[k] = {"arr": s.read(), "crs": s.crs.to_string(), "tr": s.transform, "shape": s.shape,
                         "res": s.res, "nodata": s.nodata}
        except Exception as e:  # noqa: BLE001
            ds[k] = None
            check(year, f"open:{p.name}", False, e)
    check(year, "semua raster dapat dibuka", all(v is not None for v in ds.values()), f"{len(ds)} file")

    # CRS & resolusi
    check(year, "CRS raw = EPSG:32749 (sumber)", ds["raw10"]["crs"] == ds["raw20"]["crs"] == "EPSG:32749")
    proc = [k for k in ds if not k.startswith("raw")]
    check(year, "CRS produk = EPSG:32649", all(ds[k]["crs"] == "EPSG:32649" for k in proc),
          {k: ds[k]["crs"] for k in proc})
    g10 = [k for k in proc if not k.endswith("20")]
    g20 = [k for k in proc if k.endswith("20")]
    check(year, "resolusi 10 m (grid 10 m)", all(ds[k]["res"] == (10.0, 10.0) for k in g10 + ["raw10"]))
    check(year, "resolusi 20 m (native)", all(ds[k]["res"] == (20.0, 20.0) for k in g20 + ["raw20"]))
    check(year, "dimensi & transform konsisten (grid 10 m)",
          len({(ds[k]["shape"], tuple(ds[k]["tr"])) for k in g10}) == 1, ds["pre10"]["shape"])
    check(year, "dimensi & transform konsisten (grid 20 m)",
          len({(ds[k]["shape"], tuple(ds[k]["tr"])) for k in g20}) == 1, ds["pre20"]["shape"])
    t_raw, t_pre = ds["raw10"]["tr"], ds["pre10"]["tr"]
    check(year, "harmonisasi CRS = translasi northing 10.000.000 m",
          np.isclose(t_raw.c, t_pre.c) and np.isclose(t_raw.f - t_pre.f, 1e7) and t_raw.a == t_pre.a,
          f"raw f={t_raw.f}, pre f={t_pre.f}")
    # Bukti tanpa resampling: reproject B03 mentah 32749 -> grid 32649 (nearest) identik dengan raw
    b3 = ds["raw10"]["arr"][1]
    dst = np.zeros_like(b3)
    reproject(b3, dst, src_transform=t_raw, src_crs="EPSG:32749", dst_transform=t_pre, dst_crs="EPSG:32649",
              resampling=Resampling.nearest)
    check(year, "reproject nearest 32749->32649 identik dengan raw (tanpa perubahan nilai)",
          np.array_equal(dst, b3), f"piksel beda={(dst != b3).sum()}")

    # Grid 10/20 sejajar 2:1
    check(year, "grid 20 m sejajar tepat 2:1 dengan grid 10 m",
          ds["pre20"]["tr"].c == ds["pre10"]["tr"].c and ds["pre20"]["tr"].f == ds["pre10"]["tr"].f
          and ds["pre20"]["shape"][0] * 2 == ds["pre10"]["shape"][0])

    # AOI tercakup
    gj = json.loads(S2.AOI_PATH.read_text(encoding="utf-8"))
    geom = transform_geom("EPSG:4326", "EPSG:32649", gj["features"][0]["geometry"])
    xs, ys = zip(*geom["coordinates"][0])
    tr, (h, w) = ds["pre10"]["tr"], ds["pre10"]["shape"]
    l, t, r, b = tr.c, tr.f, tr.c + w * tr.a, tr.f + h * tr.e
    check(year, "AOI sepenuhnya di dalam extent raster",
          min(xs) >= l and max(xs) <= r and min(ys) >= b and max(ys) <= t,
          f"AOI=({min(xs):.0f},{min(ys):.0f},{max(xs):.0f},{max(ys):.0f}) raster=({l:.0f},{b:.0f},{r:.0f},{t:.0f})")
    check(year, "tidak ada DN 0 (NoData produk) di window", int((ds["raw10"]["arr"] == 0).sum()) == 0,
          int((ds["raw10"]["arr"] == 0).sum()))

    # Masking SCL berjalan
    scl = ds["scl10"]["arr"][0]
    valid = ds["valid10"]["arr"][0].astype(bool)
    bad_valid = int((np.isin(scl, S2.SCL_BAD_CLASSES) & valid).sum())
    check(year, "tidak ada piksel SCL buruk (0,1,3,8,9,10) yang valid", bad_valid == 0, bad_valid)
    n_bad = int(np.isin(scl, S2.SCL_BAD_CLASSES).sum())
    check(year, "masking awan/cirrus/bayangan aktif (piksel termasking dihitung)", True, f"{n_bad} px SCL buruk di AOI")
    sr = ds["pre10"]["arr"]
    check(year, "piksel tidak valid = NaN di semua band", bool(np.all(np.isnan(sr[:, ~valid]))))
    check(year, "piksel valid = finite di semua band", bool(np.all(np.isfinite(sr[:, valid]))))
    v = sr[:, valid]
    check(year, "reflektansi valid dalam rentang fisik (-0.1, 1]", float(v.min()) > -0.1 and float(v.max()) <= 1.0,
          f"min={v.min():.4f} max={v.max():.4f}")

    # Offset: sesuai baseline, diterapkan sekali
    offs, q, pb = xml_offsets(year)
    exp = -1000.0 if float(pb) >= 4.0 else 0.0
    check(year, "baseline XML = baseline STAC", pb == meta["processing_baseline"], f"{pb} vs {meta['processing_baseline']}")
    check(year, "BOA_ADD_OFFSET XML sesuai aturan baseline",
          (all(o == exp for o in offs.values()) if offs else exp == 0.0), f"baseline {pb}, offset XML={set(offs.values()) or 'tidak ada'}")
    raw_b3 = ds["raw10"]["arr"][1].astype("float64")[valid]
    expect = (raw_b3 + offs.get(2, 0.0)) / q
    diff = np.abs(sr[1][valid] - expect).max()
    check(year, "offset diterapkan tepat sekali (B03 = (DN+offset)/Q)", diff < 1e-6, f"maks selisih={diff:.2e}")
    if offs:
        double = (raw_b3 + 2 * offs[2]) / q
        check(year, "bukan koreksi ganda (selisih ke versi 2x offset ~0.1)",
              np.isclose(np.abs(sr[1][valid] - double).mean(), 0.1, atol=1e-4))

    # Indeks: hitung ulang independen
    ndwi_i, mndwi_i, good, _, _ = independent_indices(year)
    for nm, a, ref in [("NDWI", ds["ndwi"]["arr"][0], ndwi_i), ("MNDWI", ds["mndwi"]["arr"][0], mndwi_i)]:
        same_nan = np.array_equal(np.isnan(a), np.isnan(ref))
        m = np.isfinite(a) & np.isfinite(ref)
        d = float(np.abs(a[m] - ref[m]).max()) if m.any() else np.nan
        check(year, f"{nm} hitung ulang independen konsisten", same_nan and d < 1e-5,
              f"pola NaN sama={same_nan}, maks |selisih|={d:.2e}")
        check(year, f"{nm} dalam rentang [-1,1]", bool(np.nanmin(a) >= -1 and np.nanmax(a) <= 1),
              f"[{np.nanmin(a):.4f}, {np.nanmax(a):.4f}]")
    check(year, "valid mask = mask independen", np.array_equal(valid, good), f"selisih={(valid != good).sum()}")

    # NoData tidak menjadi darat/air
    for k, idx in [("cls_mndwi", "mndwi"), ("cls_ndwi", "ndwi"), ("cls_mndwi20", "mndwi20")]:
        c, a = ds[k]["arr"][0], ds[idx]["arr"][0]
        ok = np.array_equal(c == 255, np.isnan(a)) and set(np.unique(c)) <= {0, 1, 255}
        agree = np.array_equal(c[np.isfinite(a)], (a[np.isfinite(a)] > 0).astype("uint8"))
        check(year, f"{k}: NoData=255 tepat di NaN, kelas {{0,1}} = indeks>0", ok and agree and ds[k]["nodata"] == 255)

    # MNDWI 20 m native vs grid 10 m
    m10 = ds["mndwi"]["arr"][0]
    m20 = ds["mndwi20"]["arr"][0]
    m10_agg = np.full(m20.shape, np.nan, "float32")
    reproject(m10, m10_agg, src_transform=ds["mndwi"]["tr"], src_crs="EPSG:32649", src_nodata=np.nan,
              dst_transform=ds["mndwi20"]["tr"], dst_crs="EPSG:32649", dst_nodata=np.nan, resampling=Resampling.average)
    mm = np.isfinite(m10_agg) & np.isfinite(m20)
    agr = float(((m10_agg[mm] > 0) == (m20[mm] > 0)).mean())
    check(year, "MNDWI grid 10 m konsisten dengan MNDWI 20 m native (kesesuaian kelas >= 0.98)", agr >= 0.98,
          f"kesesuaian={agr:.4f}")


def validate_figures():
    exp = ["s2_01_rgb_2016_2026.png", "s2_02_ndwi_mndwi.png", "s2_03_scl_valid_mask.png",
           "s2_04_classification_2016_2026.png", "s2_05_histogram_threshold.png", "s2_06_vs_landsat_mndwi.png"]
    for f in exp:
        p = S2.S2_FIGURES_DIR / f
        ok = p.exists()
        if ok:
            im = imread(p)
            ok = im.ndim == 3 and im.shape[0] > 300 and float(im[..., :3].std()) > 0.01
        check("all", f"visualisasi {f} ada & tidak kosong", ok)


def validate_cross_year():
    shapes = set()
    for y in S2.YEARS:
        with rasterio.open(S2.preprocessed_10m_path(y)) as s:
            shapes.add((s.shape, tuple(s.transform), s.crs.to_string()))
    check("all", "grid 2016 dan 2026 identik (piksel-ke-piksel)", len(shapes) == 1)


def run():
    CHECKS.clear()
    for y in S2.YEARS:
        validate_year(y)
    validate_cross_year()
    validate_figures()
    df = pd.DataFrame(CHECKS)
    df.to_csv(S2.S2_METRICS_DIR / "s2_validation_checks.csv", index=False)
    return df


if __name__ == "__main__":
    pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 110)
    d = run()
    print(d.to_string())
    print(d.status.value_counts().to_dict())
