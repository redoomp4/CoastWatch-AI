# Tahap 7 — Audit Tahap 1–6, Finalisasi Segmentasi Sentinel-2, Deteksi Tepi, Kontur, Chain Code, dan Fourier Descriptor

> **Tanggal:** 2026-12-04  
> **Lingkup:** (1) Verifikasi empiris kelengkapan Tahap 1–6 & kesiapan Anggota 3 (Random Forest), (2) Penetapan threshold final + morfologi + `sea_mask` Sentinel-2, (3) Deteksi tepi (Sobel, Canny, Morfologi) pada Landsat & Sentinel-2, (4) Ekstraksi kontur garis pantai Sentinel-2 & perbandingan lintas sensor, serta (5) Representasi kontur **Freeman Chain Code 8-arah** dan **Fourier Descriptor kompleks**.  
> **Kepatuhan:** Seluruh 73 file baseline terlindungi (AOI/baseline/zona DRAFT, dataset & output Landsat, file raw/preprocessed/indeks/mask mentah Sentinel-2 Tahap 6, label, `requirements.txt`) diverifikasi SHA-256 dengan **0 perubahan**. Tidak ada `git commit` atau `git push`.

---

## 1. Audit Verifikasi Tahap 1–6 (Termasuk Preprocessing)

Pemeriksaan langsung kode, raster, CSV, dan pengujian otomatis pada `.venv` menunjukkan **Tahap 1–6 sudah terlaksana secara teknis**, dengan catatan terbuka yang dicatat jujur:

| Tahap | Kondisi Aktual | Bukti Verifikasi | Catatan Terbuka |
|---|---|---|---|
| **1. Audit proyek** | DONE | Laporan audit & `stage_5_sentinel2_and_pcd_completeness_audit.md` | — |
| **2. Lokasi penelitian** | DONE | `aoi/timbulsloko.geojson`, `baseline_offshore_DRAFT.geojson`, `zona_tanggul_tol_DRAFT.geojson`, `outputs/visualization/location_audit/` | Ketiga GeoJSON spasial masih berstatus `DRAFT` (menunggu persetujuan manusia) |
| **3. Finalisasi dataset Landsat** | DONE (dengan catatan) | `dataset/landsat_{2016,2026}/*_raw_SR_QA.tif`, `documentation/metadata.csv`, `documentation/tidal_data_report.md` | Data pasut IOC `sema` (`1,0677 m` & `1,6820 m`) ada di laporan terpisah tanpa kalibrasi datum 2022; kolom `tide_condition` di `metadata.csv` masih `BELUM DIKETAHUI` |
| **4. Pengolahan citra Landsat** | DONE | `outputs/preprocessed/landsat_*` (`333×333`, `30 m`, `EPSG:32649`), `NDWI`/`MNDWI`, `MNDWI > 0` + morfologi + `sea_mask`, `tests/smoke_test.py` LULUS | Akurasi kuantitatif berbasis label manusia belum dihitung |
| **5. Dataset Sentinel-2** | DONE | `dataset/sentinel2/raw/{2016,2026}/` (2016-09-01 baseline `02.12`, 2026-09-04 baseline `05.12`), `tests/sentinel2_test.py` 6/6 LULUS | 2016 kehilangan 8,72% AOI (cirrus di laut lepas); zona pantai bersih 97,94% (2016) & 98,60% (2026) |
| **6. Pengolahan citra Sentinel-2** | DONE (awal) | `BOA_ADD_OFFSET` (`0` / `-1000` dari XML, 1× aplikasi), masking SCL, translasi CRS `32749→32649` tanpa resampling, `NDWI`/`MNDWI`/`MNDWI_20m`, `src.sentinel2_validation` **66/66 PASS** | Threshold final, morfologi, dan `sea_mask` S2 diselesaikan pada Tahap 7 (§2 laporan ini) |
| **Anggota 3 (ML & Verifikasi)** | PARTIAL / READY | `src.member3_audit` PASS (200 titik, stack 8 fitur, 85 blok 1 km); `src.exploratory_rf qa` 46/47 PASS (`EXPLORATORY_PROVISIONAL`); `src.classification validate` | Baru **1** label manusia terisi (`point_id=152`, 2016 `LAND` oleh `Thopan`); `reference_points.csv` belum mencapai minimal 100–200 label sehingga training RF final `BLOCKED` |

---

## 2. Finalisasi Segmentasi Sentinel-2 (Ketentuan 3 → PASS)

Implementasi: [`src/sentinel2_segmentation.py`](../src/sentinel2_segmentation.py) (`python -m src.sentinel2_segmentation`). Seluruh 6 mask mentah Tahap 6 (`*_zero_water.tif`) tetap dibiarkan utuh; keluaran baru disimpan sebagai `*_clean_water.tif` dan `*_sea.tif`.

### 2.1 Evaluasi Threshold (`MNDWI` grid 10 m, ef. 20 m) pada Domain Valid Bersama (`898.896 px` = `8.988,96 ha`)

| Metode | Threshold 2016 | Threshold 2026 | Drift Antar-Tahun | Sea Area 2016 (ha) | Sea Area 2026 (ha) | Kesesuaian `clean_water` vs Landsat (all / coast 300 m) |
|---|---:|---:|---:|---:|---:|---|
| **`zero` (`MNDWI > 0`) — UTAMA** | **0,0000** | **0,0000** | **0,0000** | **7.757,11** | **7.479,57** | **2016:** 97,48% / 95,04% · **2026:** 98,35% / 96,01% |
| `valley` (lembah histogram) | 0,0850 | 0,3250 | 0,2400 | 7.667,83 | 6.317,39 | **2016:** 97,16% / 94,27% · **2026:** 96,33% / 91,09% |
| `otsu` | 0,2359 | 0,3036 | 0,0677 | 7.448,84 | 6.326,64 | **2016:** 96,86% / 93,64% · **2026:** 88,39% / 95,24% |

**Keputusan metodologis:**
- **`MNDWI > 0` (`zero`) + morfologi (`MORPH_KERNEL=3`, `min_object_pixels=90` px @ 10 m = `0,90 ha`) + `sea_mask`** ditetapkan sebagai metode segmentasi utama Sentinel-2.
- **Alasan:** Ambang `0,0` tidak bergeser antar-tahun (`drift = 0`), konsisten secara fisik dengan Landsat, mencapai kesesuaian tertinggi terhadap mask air Landsat bersih (97,48% dan 98,35%), serta menghindari pergeseran Otsu/valley akibat dominasi kelas air (~88%) dan perubahan kekeruhan 2026.
- **Temuan resolusi 10 m vs 30 m:** Pada Sentinel-2 2026, kanal sungai di sisi timur tanggul tol tetap terbuka (`water = 1`) sehingga `sea_mask` Sentinel-2 mencakup cekungan timur (`common_sea_ha = 7.479,57 ha`), sedangkan pada Landsat 30 m kanal sempit itu tertutup oleh piksel campuran dan morfologi 90 m.
- **Bukti:** [`s2_segmentation_thresholds.csv`](../outputs/sentinel2/metrics/s2_segmentation_thresholds.csv), [`s2_threshold_evaluation.json`](../outputs/sentinel2/metrics/s2_threshold_evaluation.json), [`s2_07_threshold_morphology_sea.png`](../outputs/sentinel2/figures/s2_07_threshold_morphology_sea.png).

---

## 3. Deteksi Tepi Citra (Ketentuan 4 → PASS)

Implementasi: [`src/edge_detection.py`](../src/edge_detection.py) diterapkan pada MNDWI kontinu Landsat (`30 m`) dan Sentinel-2 (`10 m` grid) tahun 2016 & 2026.

- **Perlindungan NoData:** Sebelum konvolusi Sobel/Canny, piksel invalid diisi sementara menggunakan nilai valid terdekat (*Euclidean Distance Transform*), lalu mask valid dierosi sejauh radius kernel (`3×3` untuk Sobel/Morfologi; `ceil(3σ)+1` untuk Canny). Uji sintetis membuktikan **0 tepi palsu** di sekitar lubang awan/NoData.
- **Operator:** (1) Sobel (`|G| / 8` + threshold Otsu pada gradien `> 0,02` + `thin`), (2) Canny (`σ = 1,0` pada Landsat 30 m; `σ = 1,5` pada Sentinel-2 10 m, `low = 0,08`, `high = 0,20`), dan (3) Batas morfologi 4-tetangga antarmuka laut–daratan sebagai acuan diskret pantai luar.

| Sensor & Tahun | Operator | Piksel Tepi | Median Jarak ke Pantai Luar (m) | Recall ≤ 2,5 px | Precision thd Pantai Luar |
|---|---|---:|---:|---:|---:|
| Landsat 2016 (30 m) | `sobel_otsu_thin` (`thr=0,1940`) | 5.188 | 30,0 | 98,76% | 46,78% |
| Landsat 2016 (30 m) | `canny` (`σ=1,0`) | 9.348 | 30,0 | 99,80% | 30,05% |
| Landsat 2026 (30 m) | `sobel_otsu_thin` (`thr=0,1789`) | 4.577 | 30,0 | 99,91% | 29,01% |
| Landsat 2026 (30 m) | `canny` (`σ=1,0`) | 4.423 | 30,0 | 98,45% | 19,22% |
| Sentinel-2 2016 (10 m) | `sobel_otsu_thin` (`thr=0,1090`) | 24.546 | 10,0 | 94,34% | 38,22% |
| Sentinel-2 2016 (10 m) | `canny` (`σ=1,5`) | 28.039 | 10,0 | 94,28% | 26,65% |
| Sentinel-2 2026 (10 m) | `sobel_otsu_thin` (`thr=0,1210`) | 24.701 | 10,0 | 94,95% | 42,56% |
| Sentinel-2 2026 (10 m) | `canny` (`σ=1,5`) | 30.271 | 10,0 | 94,70% | 33,95% |

**Interpretasi:** Sobel dan Canny menangkap 94–99,9% batas pantai luar, tetapi memiliki *precision* 19–47% karena operator tepi gradien juga mendeteksi pematang tambak, saluran air, dan jalan di dalam daratan. Hal ini menjelaskan mengapa ekstraksi garis pantai tetap memerlukan segmentasi `sea_mask` sebelum kontur dibentuk.

---

## 4. Kontur Garis Pantai Sentinel-2 vs Landsat (Ketentuan 5 → PASS)

Keluaran: `outputs/sentinel2/shoreline/s2_shoreline_{2016,2026}.geojson` (plus sensitivitas `NDWI_10m` dan `MNDWI_20m`) menggunakan fungsi `shoreline.extract_shoreline()` yang sama dengan Landsat.

| Tahun | Produk | Segmen | Ring Tertutup | Panjang Total (m) | Median Jarak S2→LS (m) | Median Jarak Simetris (m) |
|---|---|---:|---:|---:|---:|---:|
| 2016 | Landsat `MNDWI` (30 m) | 35 | 27 | 73.720,3 | — | — |
| 2016 | Sentinel-2 `MNDWI` (10 m / ef. 20 m) | 80 | 14 | 105.493,4 | **15,26** | **14,99** |
| 2026 | Landsat `MNDWI` (30 m) | 61 | 1 | 41.260,8 | — | — |
| 2026 | Sentinel-2 `MNDWI` (10 m / ef. 20 m) | 57 | 19 | 112.877,2 | 35,00 (`LS→S2` **7,07**) | **15,00** |

*Catatan:* Panjang total kontur dipengaruhi fragmentasi awan (terutama Landsat 2026) dan resolusi pematang/kanal (2026 S2 menangkap cekungan timur di balik tol sehingga `p90 S2→LS = 1.763,7 m`), sehingga panjang total bukan ukuran abrasi.

---

## 5. Representasi Kontur — Freeman Chain Code 8-Arah (Ketentuan 6 → PASS)

Implementasi: [`src/contour_representations.py`](../src/contour_representations.py) menggunakan pelacakan batas 8-terhubung *Moore-Neighbor* yang dipecah aman di titik NoData/tepi raster (≥ 60 m).

| Sensor & Tahun | Segmen | Tertutup / Terbuka | Total Langkah (Genap / Ganjil) | Panjang Freeman Total (m) | Entropi Arah (bit) | Galat Rekonstruksi Maks |
|---|---:|---|---:|---:|---:|---:|
| Landsat 2016 (30 m) | 35 | 27 / 8 | 2.086 (1.462 / 624) | 70.334,1 | 2,7888 | **0 piksel** |
| Landsat 2026 (30 m) | 48 | 1 / 47 | 1.105 (796 / 309) | 36.989,8 | 2,7702 | **0 piksel** |
| Sentinel-2 2016 (10 m) | 92 | 14 / 78 | 9.340 (7.306 / 2.034) | 101.825,1 | 2,7266 | **0 piksel** |
| Sentinel-2 2026 (10 m) | 46 | 19 / 27 | 10.242 (8.279 / 1.963) | 110.551,0 | 2,6879 | **0 piksel** |

- Arah paling dominan di semua sensor dan tahun adalah `0 (E)` (~22–26%), `2 (N)` (~19–20%), dan `6 (S)` (~16–18%), konsisten dengan orientasi pesisir Timbulsloko–Sayung yang memanjang barat daya–timur laut serta pematang/tanggul timur–barat.
- *First-difference code* dan *shape number* (rotasi siklik minimum) tersimpan di `outputs/contours/{landsat,s2}_{2016,2026}_chain_codes.json`.

---

## 6. Representasi Kontur — Fourier Descriptor Kompleks (Ketentuan 7 → PASS)

Setiap kontur di-resample seragam sepanjang busur Euclidean menjadi $N = 512$ titik kompleks $z[n] = x[n] + i\,y[n]$, lalu ditransformasi dengan FFT. Untuk kontur terbuka (`open_main_shoreline_retraced`), dilakukan pelipatan balik simetris (*palindrome retracing*) agar bebas loncatan ujung.

| Sensor & Tahun | Target Kontur | Mode | Panjang (m) | Energi K=10 | Kekasaran (>K10) | RMSE K=10 (m) | RMSE K=32 (m) | RMSE K=256 (m) |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Landsat 2016 | `closed_mainland_polygon` | Tertutup | 31.170,8 | 99,73% | 0,00274 | 134,3 | 33,7 | **0,000** |
| Landsat 2026 | `closed_mainland_polygon` | Tertutup | 29.075,6 | 99,93% | 0,00070 | 85,8 | 25,5 | **0,000** |
| Sentinel-2 2016 | `closed_mainland_polygon` | Tertutup | 48.092,0 | 99,33% | 0,00667 | 195,9 | 54,4 | **0,000** |
| Sentinel-2 2026 | `closed_mainland_polygon` | Tertutup | 70.700,4 | 98,92% | 0,01075 | 253,8 | 88,8 | **0,000** |

- Pada Landsat (30 m), kekasaran frekuensi tinggi (`> K10`) turun drastis dari `0,00274` (2016) ke `0,00070` (2026) seiring berdirinya garis tanggul laut/tol yang lurus dan halus. Sebaliknya, pada Sentinel-2 (10 m), kekasaran naik dari `0,00667` ke `0,01075` karena kanal sungai di balik tol tetap terdeteksi sehingga poligon daratan utama membentuk lekukan dalam.
- Uji invariansi sintetis membuktikan spektrum magnitudo ternormalisasi $|Z[k]| / |Z[1]|$ invarian terhadap translasi, skala, rotasi, dan pergeseran titik awal ($\max |\Delta D| < 10^{-4}$).

---

## 7. Ringkasan Validasi & Daftar Output Baru

| Pemeriksaan | Hasil |
|---|---|
| `python -m src.stage7` | **46 / 46 PASS** (`outputs/metrics/stage7_validation_checks.csv`) |
| `python tests/stage7_test.py` | **4 / 4 unit test LULUS** |
| `python -m src.sentinel2_validation` (regresi Tahap 6) | **66 / 66 PASS** |
| `python tests/sentinel2_test.py` & `tests/smoke_test.py` | **LULUS semua** |
| Integritas SHA-256 baseline (73 file terlindungi) | **0 file berubah, 0 hilang** |

**Artefak baru:**
- Kode: `src/sentinel2_segmentation.py`, `src/edge_detection.py`, `src/contour_representations.py`, `src/stage7_figures.py`, `src/stage7.py`, `tests/stage7_test.py`, pembaruan `src/sentinel2_config.py`.
- Output Sentinel-2: `outputs/sentinel2/masks/*_{clean_water,sea}.tif`, `outputs/sentinel2/shoreline/s2_shoreline_*.geojson`, `outputs/sentinel2/metrics/s2_segmentation_thresholds.csv`, `s2_threshold_evaluation.json`, `outputs/sentinel2/figures/s2_07_threshold_morphology_sea.png`.
- Output Tahap 7: `outputs/edges/*.tif` (16 raster), `outputs/contours/*.json` (8 file), `outputs/metrics/{edge_detection_evaluation,shoreline_contour_comparison,chain_code_summary,chain_code_direction_histograms,fourier_descriptors_summary,fourier_reconstruction_errors,stage7_validation_checks}.csv`, `stage7_summary.json`, dan 7 figur di `outputs/figures/stage7/01..07_*.png`.

**Langkah selanjutnya (Tahap 8 & Anggota 3):**
1. **Tahap 8:** Ukur jarak antargaris pantai Sentinel-2 pada transek `T000–T102`, hitung perubahan luas daratan valid-bersama, serta bandingkan NSM/EPR Landsat vs Sentinel-2.
2. **Anggota 3 (Muhammad Ridho):** Lengkapi verifikasi label manusia melalui `python -m src.verification_app`, lalu jalankan `python -m src.classification validate` dan `train --holdout-plan dataset/labels/verification_plan.csv` untuk menghasilkan evaluasi RF final + perbandingan MNDWI/Otsu.
