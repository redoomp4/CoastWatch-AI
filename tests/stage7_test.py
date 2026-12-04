"""Unit test Tahap 7 (segmentasi S2, deteksi tepi aman NoData, Chain Code, Fourier Descriptor).

Penggunaan:
    python tests/stage7_test.py
"""
import math
import sys
from pathlib import Path

import numpy as np
from affine import Affine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import contour_representations as CR  # noqa: E402
from src import edge_detection as ED  # noqa: E402
from src import sentinel2_config as S2  # noqa: E402
from src import sentinel2_segmentation as S2SEG  # noqa: E402
from src import segmentation  # noqa: E402


def test_edge_nodata_no_leak():
    """Lubang NoData (awan) di tengah air homogen tidak boleh memicu tepi Sobel maupun Canny."""
    mndwi = np.full((60, 60), 0.7, dtype="float32")
    mndwi[20:32, 20:32] = np.nan
    sea_class = np.where(np.isnan(mndwi), 255, 1).astype("uint8")

    mag, sbin, _, s_int = ED.sobel_edges(mndwi, sea_class)
    cbin, c_int = ED.canny_edges(mndwi, sea_class, sigma=1.5)
    mbin, _ = ED.morphological_boundary(sea_class)

    assert np.all(sbin[~s_int] == 255)
    assert np.all(cbin[~c_int] == 255)
    assert int((sbin == 1).sum()) == 0, f"Sobel bocor di sekitar NoData: {(sbin == 1).sum()}"
    assert int((cbin == 1).sum()) == 0, f"Canny bocor di sekitar NoData: {(cbin == 1).sum()}"
    assert int((mbin == 1).sum()) == 0, f"Morph edge bocor di sekitar NoData: {(mbin == 1).sum()}"
    print("OK edge detection aman terhadap lubang NoData (0 tepi palsu)")


def test_chain_code_exact_and_lossless():
    """Uji Freeman Chain Code 8-arah pada persegi panjang daratan di tengah laut & oktagon sintetis."""
    # Persegi panjang 10x10 daratan (0) di tengah laut (1), piksel 10 m
    sea_class = np.ones((30, 30), dtype="uint8")
    sea_class[10:20, 10:20] = 0
    tr = Affine(10.0, 0.0, 0.0, 0.0, -10.0, 300.0)

    res = CR.extract_chain_codes(sea_class, tr, pixel_size_m=10.0, sensor="test", year=2026, min_length_m=10.0)
    assert res["summary"]["n_segments"] == 1
    assert res["summary"]["n_closed_segments"] == 1
    assert res["summary"]["max_reconstruction_pixel_error"] == 0

    seg = res["segments"][0]
    assert seg["is_closed"] is True
    # Persegi 10x10 pada piksel sisi luar: pusat langkah 9x9 -> 36 langkah kardinal (atau 4 diagonal sudut = 32 + 4*sqrt(2))
    recon = CR.reconstruct_from_chain_code(tuple(seg["start_rc"]), seg["chain_code"])
    assert recon[0] == recon[-1]
    assert seg["even_steps"] + seg["odd_steps"] == seg["n_steps"]
    expected_len = (seg["even_steps"] + math.sqrt(2.0) * seg["odd_steps"]) * 10.0
    assert abs(seg["freeman_length_m"] - expected_len) < 0.05

    # Uji invariansi shape_number saat rotasi 90 derajat pada daftar kode rantai
    oct_codes = [0, 0, 7, 6, 6, 5, 4, 4, 3, 2, 2, 1]
    rot90_codes = [(c + 2) % 8 for c in oct_codes]
    d1 = CR.first_difference_code(oct_codes, is_closed=True)
    d2 = CR.first_difference_code(rot90_codes, is_closed=True)
    assert CR.shape_number(d1) == CR.shape_number(d2)
    print("OK Freeman Chain Code 8-arah, panjang, shape number, dan rekonstruksi lossless (err=0)")


def test_fourier_invariance_and_reconstruction():
    """Uji invariansi translasi, skala, rotasi, dan geser titik awal pada Fourier Descriptor."""
    t = np.linspace(0, 2 * np.pi, 128, endpoint=False)
    r = 100.0 + 30.0 * np.cos(2 * t) + 12.0 * np.sin(3 * t)
    xy = np.column_stack([r * np.cos(t), r * np.sin(t)])

    fd0 = CR.compute_fourier_descriptor(xy, is_closed=True, contour_mode="closed_polygon")
    # Translasi + skala 3.5x + rotasi 37 derajat + geser titik awal 19 langkah
    ang = math.radians(37.0)
    rot_m = np.array([[math.cos(ang), -math.sin(ang)], [math.sin(ang), math.cos(ang)]])
    xy_trans = np.roll(xy, 19, axis=0) @ rot_m.T * 3.5 + np.array([445000.0, -762000.0])
    fd1 = CR.compute_fourier_descriptor(xy_trans, is_closed=True, contour_mode="closed_polygon")

    s0 = np.array(fd0["normalized_spectrum_pos_1_to_32"])
    s1 = np.array(fd1["normalized_spectrum_pos_1_to_32"])
    assert np.max(np.abs(s0 - s1)) < 1e-4, f"Spektrum berubah: max diff={np.max(np.abs(s0 - s1))}"

    last0 = fd0["reconstructions_by_K"][-1]
    assert last0["K"] == 256 and last0["rmse_m"] < 1e-3 and last0["retained_energy_pct"] == 100.0
    print("OK Fourier Descriptor invarian (translasi/skala/rotasi/titik awal) & rekonstruksi tepat")


def test_s2_segmentation_nodata_and_sea():
    """Uji NaN->255, pemisahan tambak terputus oleh sea_mask, dan keutuhan file zero_water Tahap 6."""
    idx = np.full((80, 80), -0.4, dtype="float32")
    idx[:40, :] = 0.6        # laut terbuka di utara
    idx[55:70, 30:45] = 0.7  # tambak/kolam terputus di darat selatan
    idx[5:10, 5:10] = np.nan

    w = S2SEG.clean_water_mask(idx, threshold=0.0, min_object_pixels=90, morph_kernel=3)
    sea = segmentation.sea_mask(w)
    cls_w = segmentation.to_class_raster(w, np.isfinite(idx))
    cls_s = segmentation.to_class_raster(sea, np.isfinite(idx))

    assert np.all(cls_w[5:10, 5:10] == 255)
    assert np.all(cls_s[5:10, 5:10] == 255)
    assert bool(w[62, 37]) and not bool(sea[62, 37])  # tambak terputus masuk water, tidak masuk sea

    # Pastikan 6 mask mentah Tahap 6 tetap utuh bila tersedia
    for y in S2.YEARS:
        for nm in S2SEG.INDICES:
            p = S2.S2_MASKS_DIR / f"s2_{y}_{nm}_zero_water.tif"
            assert p.exists(), f"File Tahap 6 hilang: {p}"
    print("OK segmentasi Sentinel-2 (NoData=255, sea_mask pisahkan tambak, mask Tahap 6 utuh)")


if __name__ == "__main__":
    for fn in [
        test_edge_nodata_no_leak,
        test_chain_code_exact_and_lossless,
        test_fourier_invariance_and_reconstruction,
        test_s2_segmentation_nodata_and_sea,
    ]:
        fn()
    print("SEMUA TEST TAHAP 7 LULUS")
