"""Unit test Tahap 6 (Sentinel-2) dengan data sintetis.  python tests/sentinel2_test.py"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from affine import Affine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import sentinel2_acquisition as A  # noqa: E402
from src import sentinel2_config as S2  # noqa: E402
from src import sentinel2_preprocessing as P  # noqa: E402


def test_offset_and_nodata():
    dn = np.array([0, 1000, 2000, 11000], "uint16")
    r = P.dn_to_reflectance(dn, -1000.0, 10000.0)  # baseline >= 04.00
    assert np.isnan(r[0]) and abs(r[1]) < 1e-7 and abs(r[2] - 0.1) < 1e-7 and abs(r[3] - 1.0) < 1e-7
    r0 = P.dn_to_reflectance(dn, 0.0, 10000.0)  # baseline 02.12
    assert abs(r0[2] - 0.2) < 1e-7
    assert P.expected_offset("05.12") == -1000.0 and P.expected_offset("02.12") == 0.0
    assert P.expected_offset("04.00") == -1000.0 and P.expected_offset("03.00") == 0.0
    print("OK offset BOA (sekali), NoData DN 0")


def test_xml_parser():
    xml = ("<r><PROCESSING_BASELINE>05.12</PROCESSING_BASELINE><BOA_QUANTIFICATION_VALUE>10000"
           "</BOA_QUANTIFICATION_VALUE><BOA_ADD_OFFSET band_id='2'>-1000</BOA_ADD_OFFSET>"
           "<BOA_ADD_OFFSET band_id='11'>-1000</BOA_ADD_OFFSET></r>")
    d = A.parse_boa_radiometric_xml(xml)
    assert d["boa_add_offset_by_band"]["B03"] == -1000 and d["boa_add_offset_by_band"]["B11"] == -1000
    assert d["boa_add_offset_present"] and d["xml_processing_baseline"] == "05.12"
    d0 = A.parse_boa_radiometric_xml("<r><PROCESSING_BASELINE>02.12</PROCESSING_BASELINE></r>")
    assert not d0["boa_add_offset_present"] and d0["boa_add_offset_by_band"]["B03"] == 0.0
    print("OK parser XML BOA_ADD_OFFSET")


def test_scl_mask():
    scl = np.arange(12)
    bad = P.scl_invalid(scl)
    assert list(np.where(bad)[0]) == [0, 1, 3, 8, 9, 10]
    print("OK SCL mask kelas 0,1,3,8,9,10")


def test_grid_ops():
    a = np.array([[1, 2], [3, 4]], "float32")
    up = P.upsample_nearest_2x(a, (4, 4))
    assert up.shape == (4, 4) and (up[:2, :2] == 1).all() and (up[2:, 2:] == 4).all()
    assert set(np.unique(up)) == {1, 2, 3, 4}  # nearest tidak menciptakan nilai baru
    agg = P.aggregate_mean_2x(up)
    assert np.array_equal(agg, a)
    t = P.south_to_north_transform(Affine(10, 0, 438120, 0, -10, 9241720))
    assert t.f == -758280 and t.c == 438120
    print("OK replikasi 2x2, agregasi 2x2, translasi UTM S->N")


def test_class_raster_nodata():
    idx = np.array([np.nan, -0.2, 0.0, 0.3], "float32")
    c = P.class_raster(idx, 0.0)
    assert list(c) == [255, 0, 0, 1]
    print("OK NoData tidak menjadi darat/air")


def test_selection_rule():
    base = dict(year=2026, has_required_bands=True, aoi_scl_nodata_px=0)
    rows = [
        dict(base, stac_item_id="far_best", date_acquired="2026-10-14", days_from_landsat=44,
             aoi_clear_fraction_scl=0.9999, coastal_300m_clear_fraction=0.9999, aoi_scl_cirrus_px=0),
        dict(base, stac_item_id="near_cloudy", date_acquired="2026-08-30", days_from_landsat=1,
             aoi_clear_fraction_scl=0.988, coastal_300m_clear_fraction=0.976, aoi_scl_cirrus_px=0),
        dict(base, stac_item_id="near_clear", date_acquired="2026-09-04", days_from_landsat=4,
             aoi_clear_fraction_scl=0.995, coastal_300m_clear_fraction=0.986, aoi_scl_cirrus_px=0),
        dict(base, stac_item_id="coast_bad", date_acquired="2026-08-31", days_from_landsat=0,
             aoi_clear_fraction_scl=0.95, coastal_300m_clear_fraction=0.90, aoi_scl_cirrus_px=0),
    ]
    sel = A.select_sentinel2_scenes(pd.DataFrame(rows), [2026])
    assert sel.stac_item_id.iloc[0] == "near_clear", sel.stac_item_id.iloc[0]
    print("OK aturan seleksi (kualitas pantai + jendela tanggal)")


if __name__ == "__main__":
    assert S2.TARGET_CRS == "EPSG:32649"
    for f in [test_offset_and_nodata, test_xml_parser, test_scl_mask, test_grid_ops, test_class_raster_nodata,
              test_selection_rule]:
        f()
    print("SEMUA TEST SENTINEL-2 LULUS")
