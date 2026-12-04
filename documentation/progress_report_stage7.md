# Laporan Progres Tim — Tahap 7 Selesai (Segmentasi S2, Deteksi Tepi, Kontur, Chain Code, Fourier Descriptor)

**Tanggal:** 2026-12-04 · **Status:** selesai, tervalidasi (46/46 cek lulus), belum di-commit

## Ringkasnya

1. **Audit Tahap 1–6 dikonfirmasi:** seluruh preprocessing, masking awan/QA/SCL, offset `BOA_ADD_OFFSET`, CRS `EPSG:32649`, indeks NDWI/MNDWI, dan uji regresi (`smoke_test`, `sentinel2_test`, `sentinel2_validation` 66/66) berjalan dan lulus. 73 file baseline (Landsat, AOI/DRAFT, raw & mask mentah S2 Tahap 6, label) tidak berubah sebyte pun.
2. **Ketentuan 3–7 PCD kini berstatus PASS:** segmentasi final Sentinel-2, deteksi tepi (Sobel, Canny, Morfologi), kontur garis pantai Sentinel-2 vs Landsat, Freeman Chain Code 8-arah, dan Fourier Descriptor kompleks selesai dibangun dan diverifikasi.

## Hasil utama Tahap 7

- **Finalisasi Segmentasi Sentinel-2 (`src.sentinel2_segmentation`):**
  - **`MNDWI > 0` (`zero`) + morfologi (`3×3`, min 90 px = 0,90 ha) + `sea_mask`** ditetapkan sebagai metode utama Sentinel-2 (drift antar-tahun `0,0`; kesesuaian air dengan Landsat **97,48%** [2016] dan **98,35%** [2026]). Otsu/valley ditolak karena bergeser mengikuti kekeruhan 2026 (`0,24 → 0,30`).
- **Deteksi Tepi (`src.edge_detection`):**
  - Sobel, Canny (`σ=1,0` Landsat; `σ=1,5` Sentinel-2), dan batas morfologi 4-tetangga bebas bocor NoData (0 tepi palsu di batas awan). Sobel/Canny menangkap 94–99,9% batas pantai luar, namun juga mendeteksi pematang tambak (`precision` 19–47%).
- **Kontur Garis Pantai Sentinel-2 vs Landsat (`outputs/sentinel2/shoreline/`):**
  - Median jarak kontur antar-sensor **14,99 m** (2016) dan **15,00 m** (2026). Pada 2026, Sentinel-2 mampu menembus kanal timur di balik tanggul tol yang tertutup piksel 30 m pada Landsat.
- **Freeman Chain Code 8-Arah (`src.contour_representations`):**
  - Landsat (2.086 & 1.105 langkah) dan Sentinel-2 (9.340 & 10.242 langkah) terekstrak dengan **galat rekonstruksi = 0 piksel** (*lossless*). Arah dominan `E (0)`, `N (2)`, dan `S (6)`.
- **Fourier Descriptor Kompleks (`src.contour_representations`):**
  - $N=512$ titik, invarian translasi/skala/rotasi/titik awal, energi > 98,9% tertangkap pada $K \le 10$ harmonik, dan RMSE rekonstruksi menyusut menjadi **0,000 m** pada $K=256$.

## Status 8 ketentuan PCD

| Ketentuan | Status kini |
|---|---|
| 1. Citra Landsat & Sentinel-2 | ✅ PASS (dengan catatan pasut & AOI DRAFT) |
| 2. NDWI/MNDWI | ✅ PASS |
| 3. Thresholding | ✅ **PASS** (`MNDWI > 0` + morfologi + `sea_mask` S2 ditetapkan) |
| 4. Deteksi tepi | ✅ **PASS** (Sobel, Canny, Morfologi aman NoData) |
| 5. Garis pantai sebagai kontur | ✅ **PASS** (Landsat & Sentinel-2) |
| 6. Chain Code | ✅ **PASS** (Freeman 8-arah, galat rekonstruksi 0 px) |
| 7. Fourier Descriptor | ✅ **PASS** (FFT kompleks, invarian, rekonstruksi K=1..256) |
| 8. Pengukuran jarak antargaris | 🟡 PARTIAL (Landsat selesai; transek Sentinel-2 masuk Tahap 8) |

## Catatan Anggota 3 (Random Forest)

- Audit dataset & feature stack 8-kanal PASS (`200` titik kandidat, `85` blok 1 km).
- Baru `1` label manusia terisi (`point_id=152`, 2016 `LAND`), sehingga training RF final masih `BLOCKED` menunggu pelabelan visual melalui `python -m src.verification_app`.

## Cara menjalankan ulang

```bash
.venv/Scripts/python.exe -m src.stage7
.venv/Scripts/python.exe tests/stage7_test.py
```

Detail lengkap ada di `documentation/stage_7_edge_contour_chain_fourier_report.md`.
