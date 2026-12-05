"""Unit & integrasi test Tahap 8 CoastWatch AI (python tests/stage8_test.py)."""
import sys
from pathlib import Path

import numpy as np
from rasterio.transform import from_origin
from shapely.geometry import LineString

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import measurement, stage8  # noqa: E402


def test_area_change_10m_vs_30m():
    s0 = np.zeros((20, 20), dtype="uint8")
    s1 = s0.copy()
    s1[:, 10:] = 1  # 200 piksel berubah darat -> air
    st30, _ = measurement.area_change(s0, s1, pixel_size_m=30.0)
    st10, _ = measurement.area_change(s0, s1, pixel_size_m=10.0)
    assert abs(st30["land_to_water_ha"] - 18.0) < 1e-6, st30
    assert abs(st10["land_to_water_ha"] - 2.0) < 1e-6, st10
    print("OK area_change mendukung pixel_size_m 10 m vs 30 m")


def test_s2_transect_cirrus_vs_nearshore_nodata():
    # Raster 10 m sepanjang sumbu X (0..5000 m), Y (-100..100 m)
    arr = np.ones((20, 500), dtype="uint8")
    arr[:, 400:] = 0  # daratan mulai x >= 4000 m
    tfm = from_origin(0.0, 100.0, 10.0, 10.0)
    shore = LineString([(4000.0, -50.0), (4000.0, 50.0)])

    class _Tr:
        base_x = 0.0
        base_y = 0.0
        lx = 1.0
        ly = 0.0
        geometry = LineString([(0.0, 0.0), (4900.0, 0.0)])

    # Kasus 1: cirrus lepas pantai jauh di x = 500..1200 m (> 500 m di luar pantai) -> tetap diterima
    arr_off = arr.copy()
    arr_off[:, 50:120] = 255
    d_off, f_off, _ = stage8.s2_first_shoreline_distance(shore, arr_off, tfm, _Tr)
    assert f_off == "ok_cirrus_lepas_pantai" and abs(d_off - 4000.0) < 1.0, (d_off, f_off)

    # Kasus 2: NoData dekat pantai (x = 3750..3850 m, hanya 150-250 m dari kontur) -> ditolak NaN
    arr_near = arr.copy()
    arr_near[:, 375:385] = 255
    d_near, f_near, _ = stage8.s2_first_shoreline_distance(shore, arr_near, tfm, _Tr)
    assert f_near == "nodata_dekat_pantai" and np.isnan(d_near), (d_near, f_near)
    print("OK s2_first_shoreline_distance menerima cirrus lepas pantai & menolak NoData dekat pantai")


def test_stage8_pipeline_and_checks():
    summ = stage8.run()
    assert summ["checks"]["fail"] == 0 and summ["checks"]["total_checks"] >= 20, summ["checks"]
    print(f"OK Tahap 8 validasi lulus: {summ['checks']['pass']}/{summ['checks']['total_checks']} PASS")


if __name__ == "__main__":
    test_area_change_10m_vs_30m()
    test_s2_transect_cirrus_vs_nearshore_nodata()
    test_stage8_pipeline_and_checks()
    print("SEMUA TEST TAHAP 8 LULUS")
