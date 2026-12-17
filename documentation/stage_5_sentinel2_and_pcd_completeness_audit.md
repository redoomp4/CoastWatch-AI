# Tahap 5 — Audit Kebutuhan Sentinel-2 dan Kelengkapan Fitur PCD — CoastWatch AI

> [!IMPORTANT]
> **STATUS TERKINI — SUDAH SELESAI 100% DI BRANCH `main`:**  
> Dokumen di bawah ini adalah **arsip audit historis tanggal 2026-12-04** (dibuat *sebelum* Tahap 6–11 dikerjakan). Seluruh item yang pada tanggal tersebut tertulis *"Belum dikerjakan"* **SUDAH SELESAI 100% dan SUDAH TER-MERGE ke `origin/main`**:
> 1. **Tahap 5–6 (Dataset & Pengolahan Sentinel-2 2016 & 2026):** **SELESAI** — 83 file output di `outputs/sentinel2/` (termasuk 7 gambar `s2_01..s2_07`), metadata di [`documentation/sentinel2_metadata.csv`](sentinel2_metadata.csv), dan laporan di [`documentation/stage_6_sentinel2_dataset_validation_report.md`](stage_6_sentinel2_dataset_validation_report.md).
> 2. **Tahap 7 (Deteksi Tepi Sobel/Canny/Morfologi, Kontur, Freeman Chain Code, & Fourier Descriptor):** **SELESAI** — 7 gambar di `outputs/figures/stage7/`, 6 CSV metrik (`edge_detection_evaluation.csv`, `chain_code_summary.csv`, `fourier_descriptors_summary.csv`, dll.), dan laporan di [`documentation/stage_7_edge_contour_chain_fourier_report.md`](stage_7_edge_contour_chain_fourier_report.md).
> 3. **Tahap 8–11 (Pengukuran 103 Transek, Validasi Manusia 400/400, & Random Forest Final):** **SELESAI** — dirangkum satu pintu di [`outputs/FINAL_SUMMARY/README.md`](../outputs/FINAL_SUMMARY/README.md) dan notebook Colab [`notebooks/CoastWatch_AI_Pipeline_Lengkap_Colab.ipynb`](../notebooks/CoastWatch_AI_Pipeline_Lengkap_Colab.ipynb).

> **Tanggal audit:** 2026-12-04  
> **Lingkup:** Audit **READ-ONLY** terhadap seluruh repository `CoastWatch-AI` (`main` @ `6b21d09` + perubahan kerja lokal tahap sebelumnya), pemeriksaan metadata katalog daring Sentinel-2 tanpa mengunduh aset, dan evaluasi kelengkapan 8 ketentuan materi Pengolahan Citra Digital (PCD) untuk penelitian perubahan garis pantai Desa Timbulsloko, Sayung, Demak (2016–2026).  
> **Aturan kepatuhan:** Tidak ada kode, raster, AOI, baseline, zona, label, atau hasil Landsat yang diubah, dihapus, atau ditimpa; tidak ada unduhan dataset; tidak ada proses berat atau commit/push.

---

## 1. Ringkasan Kondisi Proyek

Secara keseluruhan, pipeline **Landsat 8 OLI (2016 dan 2026)** sudah berjalan end-to-end hingga ekstraksi kontur garis pantai dan pengukuran transek/luas, serta dilengkapi jalur pelabelan dan eksperimen Random Forest eksploratif. Namun, dari sudut pandang **8 ketentuan tugas PCD** dan rencana penggunaan **Landsat + Sentinel-2 sebagai dataset wajib bersama**, proyek baru memenuhi sebagian ketentuan:

- **Sudah berjalan pada Landsat 8 (dengan catatan):** akuisisi dan preprocessing Landsat 8 (`2016` dan `2026`), perhitungan NDWI dan MNDWI, thresholding (`MNDWI > 0` sebagai metode utama, Otsu sebagai pembanding yang ditolak), ekstraksi kontur garis pantai iso-`0.5` pada mask laut, serta pengukuran jarak transek (`103` transek, `83` terukur) dan luas perubahan (`area_change_2016_2026.csv`).
- **Belum dikerjakan sama sekali (`FAIL`):**
  1. **Dataset & pipeline Sentinel-2** (`2016` dan `2026` belum tersedia secara lokal; belum ada kode akuisisi, penyamaan resolusi `10 m` vs `20 m`, maupun harmonisasi CRS/radiometrik Sentinel-2).
  2. **Deteksi tepi citra (*edge detection*)** (tidak ada operator gradien/tepi seperti Sobel, Canny, Prewitt, Scharr, Roberts, Laplacian, atau morphological gradient pada indeks/citra).
  3. **Representasi kontur menggunakan Chain Code** (belum ada implementasi Freeman Chain Code atau kode rantai lainnya).
  4. **Representasi kontur menggunakan Fourier Descriptor** (belum ada implementasi kontur kompleks `x + iy`, DFT/FFT kontur, maupun normalisasi deskriptor).
- **Catatan status kerja lokal yang sudah ada sebelum audit Tahap 5:** `git status` pada repository menunjukkan sejumlah berkas terubah dan belum terlacak dari tahap-tahap sebelumnya (Tahap 1–4, pembaruan Anggota 2, dan modul Anggota 3/aplikasi verifikasi). Seluruh berkas tersebut dipertahankan apa adanya.

---

## 2. Inventaris Dataset Landsat

Seluruh inventaris berikut diverifikasi langsung terhadap berkas lokal, header GeoTIFF (`rasterio`), CSV metrik, dan laporan validasi terdahulu (`documentation/dataset_validation_report.md`, `documentation/image_processing_validation_report.md`):

| Komponen | Tahun 2016 | Tahun 2026 | Lokasi / Bukti di Repository | Status |
|---|---|---|---|---|
| **Sensor / Produk** | Landsat 8 OLI/TIRS (`LC08`), C2 L2SP Tier 1 | Landsat 8 OLI/TIRS (`LC08`), C2 L2SP Tier 1 | `documentation/metadata.csv` | `PASS` |
| **Product ID resmi** | `LC08_L2SP_120065_20160904_20200906_02_T1` | `LC08_L2SP_120065_20260831_20260911_02_T1` | `documentation/metadata.csv` | `PASS` |
| **STAC Item ID** | `LC08_L2SP_120065_20160904_02_T1` | `LC08_L2SP_120065_20260831_02_T1` | `documentation/scene_candidates.csv`, tag TIF `stac_item` | `PASS` |
| **Legacy Scene ID (tag TIF)** | `LC81200652016248LGN01` | `LC81200652026243LGN00` | Tag `product_id` pada `*_raw_SR_QA.tif` | `PASS` (catatan format lama) |
| **Tanggal & Jam UTC** | `2016-09-04` (`02:48:19.5678260Z`) | `2026-08-31` (`02:47:56.5337250Z`) | `documentation/metadata.csv` | `PASS` |
| **Sumber Akuisisi** | Microsoft Planetary Computer STAC (`landsat-c2-l2`) | Sama | `src/stac_acquisition.py`, `documentation/metadata.csv` | `PASS` |
| **File Mentah** | `dataset/landsat_2016/landsat_2016_raw_SR_QA.tif` (`333×333×7`, `uint16`, `nodata=0`) | `dataset/landsat_2026/landsat_2026_raw_SR_QA.tif` (`333×333×7`, `uint16`, `nodata=0`) | `dataset/landsat_{2016,2026}/` | `PASS` |
| **Band Mentah** | `SR_B2, SR_B3, SR_B4, SR_B5, SR_B6, SR_B7, QA_PIXEL` | Sama | `src/config.py`, inspeksi `rasterio` | `PASS` |
| **CRS & Resolusi** | `EPSG:32649` (UTM 49N), `30 m × 30 m` | `EPSG:32649` (UTM 49N), `30 m × 30 m` | `outputs/preprocessed/landsat_*_SR_masked_clipped.tif` | `PASS` |
| **File Preprocessed** | `outputs/preprocessed/landsat_2016_SR_masked_clipped.tif` (`6×333×333`, `float32`, `nodata=NaN`) | `outputs/preprocessed/landsat_2026_SR_masked_clipped.tif` (`6×333×333`, `float32`, `nodata=NaN`) | `src/preprocessing.py`, `outputs/preprocessed/` | `PASS` |
| **Validitas AOI (`109.958` px)** | `109.901` valid (`99,9482%`), `57` NoData (`0,0518%`) | `107.060` valid (`97,3644%`), `2.898` NoData (`2,6356%`) | `outputs/metrics/preprocessing_stats.csv`, `dataset_validation_report.md` | `PASS` (2026 catatan gap awan) |
| **Kandidat Scene** | 14 kandidat 2016 | 35 kandidat 2026 (total 49, termasuk LC08 & LC09) | `documentation/scene_candidates.csv` | `PASS` |
| **File MTL / STAC JSON mentah** | Tidak tersimpan lokal | Tidak tersimpan lokal | `documentation/dataset_validation_report.md` (N02) | `NOT VERIFIED` |
| **Sinkronisasi kolom `tide_condition`** | Masih tertulis `BELUM DIKETAHUI` | Masih tertulis `BELUM DIKETAHUI` | `documentation/metadata.csv` vs `documentation/tidal_data_report.md` | `FAIL` (dokumentasi) |
| **Jalur Google Earth Engine (GEE)** | Skrip siap di `src/gee_acquisition.py`, belum dijalankan | Sama | `documentation/gee_integration_report.md`, `execution_log.md` | `NOT VERIFIED` / `BLOCKED` (belum ada kredensial lokal) |

**Catatan Landsat 9:** Dukungan query Landsat 9 (`LC09`) sudah ada di `src/config.py` (`GEE_COLLECTIONS["LC09"]`), `src/gee_acquisition.py`, dan `src/stac_acquisition.py` (`"platform": {"in": ["landsat-8", "landsat-9"]}`), dan kandidat LC09 muncul pada tahun 2026 di `documentation/scene_candidates.csv`. Namun, scene terpilih untuk 2016 dan 2026 keduanya adalah Landsat 8 (`LC08`) karena aturan seleksi `select_scenes()`.

---

## 3. Inventaris Dataset Sentinel-2

### 3.1 Status Ketersediaan Lokal di Repository (Data yang Benar-Benar Tersedia)

Pemeriksaan langsung terhadap direktori `dataset/`, `outputs/`, `src/`, `notebooks/`, `tests/`, dan `documentation/` menunjukkan:

| Pertanyaan Audit | Temuan Aktual di Repository | Status |
|---|---|---|
| Apakah dataset Sentinel-2 sudah tersedia lokal? | **Tidak ada.** Direktori `dataset/` hanya berisi `labels/`, `landsat_2016/`, dan `landsat_2026/`. | `FAIL` |
| Apakah terdapat data Sentinel-2 tahun 2016 lokal? | **Tidak ada** file raster, produk SAFE, maupun metadata Sentinel-2 tahun 2016. | `FAIL` |
| Apakah terdapat data Sentinel-2 tahun 2026 lokal? | **Tidak ada** file raster, produk SAFE, maupun metadata Sentinel-2 tahun 2026. | `FAIL` |
| Apakah metadata, tanggal akuisisi, resolusi, CRS, dan kualitas citra Sentinel-2 tersedia? | **Tidak ada** pada `documentation/metadata.csv` maupun `documentation/scene_candidates.csv`. | `FAIL` |
| Apakah ada kode untuk mengunduh atau memproses Sentinel-2? | **Tidak ada.** Pencarian pada seluruh `src/*.py`, `tests/*.py`, `tools/*.py`, dan sel kode `notebooks/*.ipynb` menghasilkan **0 kecocokan** untuk `sentinel`, `S2_`, `B03`, `B08`, `B11`, `B8A`, `SCL`, atau `COPERNICUS/S2_SR_HARMONIZED`. | `FAIL` |
| Apakah Sentinel-2 sudah terhubung dengan pipeline pengolahan yang ada? | **Belum.** `src/config.py`, `src/stac_acquisition.py`, `src/gee_acquisition.py`, `src/preprocessing.py`, dan `src/indices.py` masih terikat khusus pada skema band dan resolusi 30 m Landsat (`SR_B2..SR_B7`, `QA_PIXEL`). | `FAIL` |
| Referensi Sentinel-2 yang ada di repo | Hanya berupa catatan teks umum di `PRD_CoastWatch_AI_v2.md` §7.2 dan `AGENTS_v2.md` §5 (`COPERNICUS/S2_SR_HARMONIZED` sebagai pembanding opsional), serta status belum tersedia (`N01`/`N02`) di laporan Tahap 3 dan 4. | `PARTIAL` (hanya rencana teks) |

### 3.2 Hasil Pemeriksaan Ketersediaan Katalog Resmi (Data yang Direncanakan, Read-Only Tanpa Unduhan)

Untuk menjawab apakah Sentinel-2 tahun 2016 dan 2026 benar-benar tersedia untuk AOI yang sama (`aoi/timbulsloko.geojson`, bbox WGS84 `[110.44, -6.95, 110.53, -6.86]`), dilakukan kueri metadata **read-only** (HTTP POST ke STAC API tanpa mengunduh raster/aset apa pun) pada 2026-12-04:

1. **Microsoft Planetary Computer (MPC) STAC — koleksi `sentinel-2-l2a` (`https://planetarycomputer.microsoft.com/api/stac/v1/search`):**
   - **Tahun 2016:** tersedia **39 item** pada bbox AOI (`22` item pada musim kemarau Mei–Oktober), seluruhnya pada tile MGRS **`49MDN`** dengan **`proj:epsg = 32749`**. Contoh kandidat musim kemarau yang tercatat langsung dari respons STAC:
     - `S2A_MSIL2A_20160706T024552_R132_T49MDN_20210212T015040` (`2016-07-06T02:45:52Z`, `eo:cloud_cover = 3.97%`)
     - `S2A_MSIL2A_20160524T025952_R089_T49MDN_20210528T215804` (`2016-05-24T02:59:52Z`, `eo:cloud_cover = 6.44%`)
     - `S2A_MSIL2A_20160613T025942_R089_T49MDN_20210211T190358` (`2016-06-13T02:59:42Z`, `eo:cloud_cover = 9.85%`)
     - `S2A_MSIL2A_20160901T025942_R089_T49MDN_20210212T201306` (`2016-09-01T02:59:42Z`, `eo:cloud_cover = 11.63%`, `s2:processing_baseline = 02.12`)
     - `S2A_MSIL2A_20160812T025942_R089_T49MDN_20210212T132921` (`2016-08-12T02:59:42Z`, `eo:cloud_cover = 11.74%`)
   - **Tahun 2026:** tersedia **84 item** pada bbox AOI (`45` item pada musim kemarau Mei–Oktober), tile MGRS **`49MDN`**, **`proj:epsg = 32749`**. Contoh kandidat musim kemarau dari respons STAC:
     - `S2B_MSIL2A_20261014T023639_R089_T49MDN_20261014T053426` (`2026-10-14T02:36:39Z`, `eo:cloud_cover = 0.002%`)
     - `S2C_MSIL2A_20260611T023531_R089_T49MDN_20260611T062209` (`2026-06-11T02:35:31Z`, `eo:cloud_cover = 0.10%`)
     - `S2B_MSIL2A_20260726T023529_R089_T49MDN_20260726T053235` (`2026-07-26T02:35:29Z`, `eo:cloud_cover = 0.33%`)
     - `S2B_MSIL2A_20260914T023529_R089_T49MDN_20260914T061835` (`2026-09-14T02:35:29Z`, `eo:cloud_cover = 0.39%`)
     - `S2B_MSIL2A_20260825T023529_R089_T49MDN_20260825T053203` (`2026-08-25T02:35:29Z`, `eo:cloud_cover = 0.43%`, `s2:processing_baseline = 05.12`)
   - *Catatan verifikasi klaim lama:* angka `2016-09-01` (`11,63%`) dan `2026-08-25` (`0,43%`) yang sebelumnya berstatus `NOT VERIFIED (N01)` pada `dataset_validation_report.md` terbukti cocok dengan item nyata di katalog MPC `sentinel-2-l2a` (`11.626323%` dan `0.434032%`), namun **belum ada satu pun yang diunduh atau diaudit pada level piksel AOI**.

2. **Copernicus Data Space Ecosystem (CDSE) STAC — koleksi `sentinel-2-l2a` (`https://stac.dataspace.copernicus.eu/v1/search`):**
   - **Tahun 2016:** tersedia **32 item** (`18` item Mei–Oktober, tile `MGRS-49MDN`) yang telah diproses ulang dengan baseline seragam **`N0500`** (contoh: `S2A_MSIL2A_20160524T025952_N0500_R089_T49MDN_20231013T054848`, `cloud = 9.31%`; `S2A_MSIL2A_20160901T025942_N0500_R089_T49MDN_20230922T160958`, `cloud = 20.15%`).
   - **Tahun 2026 & `sentinel-2-l1c` pada CDSE:** permintaan CDSE 2026 belum selesai sebelum batas waktu kueri, sehingga jumlah pasti pada CDSE 2026 berstatus `NOT VERIFIED` pada audit ini (namun ketersediaan 2026 sudah terverifikasi di MPC).
   - **Google Earth Engine (`COPERNICUS/S2_SR_HARMONIZED`):** tidak dapat dikueri secara langsung dari lingkungan lokal karena tidak ada kredensial GEE (`NOT VERIFIED`).

3. **Temuan teknis penting dari metadata aset STAC MPC (wajib diperhatikan saat pengadaan Sentinel-2):**
   - **Perbedaan Processing Baseline & Offset Radiometrik:** item 2016 di MPC memakai `s2:processing_baseline = 02.12` (tanpa offset `+1000`), sedangkan item 2026 memakai `05.12` (mulai PB `04.00`, nilai DN BOA Sentinel-2 L2A memiliki `BOA_ADD_OFFSET = -1000`, sehingga `SR = (DN - 1000) / 10000`, berbeda dengan PB `< 04.00` yang `SR = DN / 10000`). Sebaliknya, CDSE `N0500` atau GEE `COPERNICUS/S2_SR_HARMONIZED` menyeragamkan baseline/offset. Jika mengunduh dari MPC, kode preprocessing **wajib** membaca baseline / `BOA_ADD_OFFSET` agar tidak terjadi bias `+0.1` pada reflektansi 2026.
   - **Perbedaan CRS dengan Landsat (`EPSG:32749` vs `EPSG:32649`):** aset Sentinel-2 tile `49MDN` memakai `EPSG:32749` (UTM 49S, northing positif, origin `[399960, 9300040]`), sedangkan Landsat lokal memakai `EPSG:32649` (UTM 49N, northing negatif). Perbedaannya adalah translasi murni `+10.000.000 m` pada sumbu Y, namun origin grid pikselnya berbeda.
   - **Perbedaan resolusi antarband (`10 m` vs `20 m`):** pada item MPC yang diperiksa, `B02`, `B03`, `B04`, `B08` beresolusi **`10 m`** (`10980×10980`), sedangkan `B11`, `B12`, dan `SCL` (Scene Classification Layer untuk cloud/shadow masking) beresolusi **`20 m`** (`5490×5490`).

---

## 4. Audit NDWI dan MNDWI

| Aspek Pemeriksaan | Implementasi Landsat 8 (Aktual) | Rencana / Kesiapan Sentinel-2 | Status |
|---|---|---|---|
| **Formula NDWI** | `(Green - NIR) / (Green + NIR)` melalui `normalized_difference(a, b)` di `src/indices.py:12-20`. | Formula sama, belum ada kode untuk S2. | `PARTIAL` (Landsat `PASS`, S2 `FAIL`) |
| **Formula MNDWI** | `(Green - SWIR1) / (Green + SWIR1)` melalui `normalized_difference(a, b)` di `src/indices.py:12-20`. | Formula sama, belum ada kode untuk S2. | `PARTIAL` (Landsat `PASS`, S2 `FAIL`) |
| **Pemetaan Band Landsat** | `GREEN, NIR, SWIR1 = 1, 3, 4` (`src/indices.py:9`) pada urutan preprocessed `SR_B2..SR_B7` → `SR_B3` (Green), `SR_B5` (NIR), `SR_B6` (SWIR1). Terverifikasi tepat. | — | `PASS` |
| **Pemetaan Band Sentinel-2** | — | **Belum ada di kode.** Harus memetakan **Green = `B03` (10 m)**, **NIR = `B08` (10 m)**, **SWIR1 = `B11` (20 m)** (atau `B3`, `B8`, `B11` sesuai konvensi GEE/STAC). | `FAIL` |
| **Penyamaan Grid / Multi-resolusi S2** | Landsat seragam `30 m` tanpa resampling. | **Belum ada.** Karena `B3` dan `B8` beresolusi `10 m`, sedangkan `B11` (dan `SCL`) beresolusi `20 m`, NDWI (`B3, B8`) alami di `10 m`, sedangkan MNDWI (`B3, B11`) **tidak boleh** mencampur grid `10 m` dan `20 m` tanpa proses penyamaan grid yang terdokumentasi (mis. resampling `B11` bilinear/bicubic dan `SCL` nearest-neighbor ke grid `10 m`, atau agregasi ke `20 m`). | `FAIL` |
| **Penanganan Pembagi Nol & NoData** | `~np.isfinite(out)` atau `np.abs(den) < 1e-6` diset `np.nan` (`src/indices.py:18`) dan `np.clip(out, -1, 1)`. Audit Tahap 4 memverifikasi `max_abs_diff = 0` dan `0` pembagi nol. | Belum diterapkan untuk S2 (`SCL` cloud/shadow/nodata masking belum ada). | `PASS` (Landsat) |
| **Penyimpanan Raster Indeks** | `outputs/indices/landsat_{2016,2026}_{NDWI,MNDWI}.tif` (`float32`, 1 band, `nodata=NaN`, `EPSG:32649`, `333×333`). | Belum ada raster indeks Sentinel-2. | `PARTIAL` |
| **Visualisasi Hasil** | `outputs/figures/02_ndwi_mndwi.png` (`src/figures.py:66-76`) dan `outputs/visualization/image_processing/{01,02,05,06}_*.png`. | Belum ada visualisasi Sentinel-2. | `PARTIAL` |

**Catatan temuan Landsat (`image_processing_validation_report.md`):** NDWI Landsat mengalami saturasi `+1` pada `60,04%` (`2016`) dan `53,05%` (`2026`) piksel valid akibat reflektansi NIR negatif di air gelap, sedangkan MNDWI jauh lebih stabil (saturasi `+1` hanya `0,24%` dan `0,016%`).

---

## 5. Audit Thresholding

- **Implementasi (`src/segmentation.py` & `src/stage2.py`):**
  - `otsu_threshold(index)` (`src/segmentation.py:21-23`) menggunakan `skimage.filters.threshold_otsu(v, nbins=256)` hanya pada piksel `np.isfinite(index)` (NoData dikecualikan).
  - `water_mask(index, threshold, clean=True)` (`src/segmentation.py:26-39`) menguji ambang tetap `0.0` (`method="zero"`) dan ambang Otsu (`method="otsu"`) untuk kedua indeks (`NDWI` dan `MNDWI`) pada tahun `2016` dan `2026` (`8` kombinasi total).
  - Pembersihan morfologi yang diterapkan pada `clean=True`: `binary_opening` + `binary_closing` kernel `3×3` (`MORPH_KERNEL = 3`) dengan `np.pad(..., mode="edge")`, dilanjutkan `remove_small_objects(max_size=9)` dan `remove_small_holes(max_size=9)` (`MIN_OBJECT_PIXELS - 1 = 9`), lalu di-mask ulang `w & valid`.
  - `stage2.py:25-35` menambahkan `histogram_valley()` sebagai verifikasi independen posisi lembah histogram antara puncak darat (`< 0`) dan puncak air (`> 0`).
- **Hasil & Validasi pada Landsat (`outputs/metrics/segmentation_thresholds.csv`):**
  - `2016`: NDWI Otsu = `0.4102` (valley `0.235`), MNDWI Otsu = `0.2695` (valley `0.165`).
  - `2026`: NDWI Otsu = `0.4180` (valley `0.165`), MNDWI Otsu = `0.3164` (valley `0.025`).
  - **Metode utama (`MNDWI > 0`) vs Otsu:** Audit Tahap 4 menetapkan `MNDWI > 0` layak sebagai metode utama (`8.773,11 ha` air 2016; `8.373,96 ha` air 2026), sedangkan Otsu **ditolak** sebagai metode utama karena ketidakseimbangan kelas (~87–89% piksel valid adalah air) menarik ambang Otsu ke sisi distribusi air sehingga pada 2026 sebagian laut terbuka di barat terklasifikasi sebagai daratan (`7.091,91 ha`, selisih `-1.282,05 ha`).
  - **Penyimpanan & Visualisasi:** mask disimpan dengan nilai `0` (daratan), `1` (perairan/laut), `255` (NoData) di `outputs/masks/landsat_{2016,2026}_{NDWI,MNDWI}_{otsu,zero}_{water,sea}.tif`; divisualisasikan pada `03_histogram_otsu.png`, `04_mask_*.png`, `04b_before_after_ndwi_mndwi.png`, serta `outputs/visualization/image_processing/{03,04,07,09,10,11,12,14}_*.png`.
- **Kekurangan:**
  1. Belum dijalankan/diuji pada citra **Sentinel-2** (yang dengan resolusi `10 m`/`20 m` dan proporsi piksel campuran lebih kecil dapat memiliki perilaku histogram dan kebutuhan parameter morfologi yang berbeda dari `30 m`).
  2. Nilai `threshold` pada `outputs/metrics/segmentation_thresholds.csv` dibulatkan 4 desimal (temuan W09 Tahap 4).
  3. Tidak ada ground truth manusia yang cukup untuk menghitung akurasi klasifikasi (di `dataset/labels/reference_points.csv` baru ada `1` label 2016 non-null dan `0` label 2026; `dataset/labels/human_verification.csv` baru memiliki 3 keputusan pada audit Tahap 4).
- **Status Ketentuan Thresholding:** **`PARTIAL`** (`PASS` dan tervalidasi pada Landsat 8; belum diterapkan pada Sentinel-2).

---

## 6. Audit Deteksi Tepi (*Edge Detection*)

- **Pemeriksaan kode (`src/`, `tests/`, `tools/`, `notebooks/`):**
  - Pencarian menyeluruh untuk `canny`, `sobel`, `prewitt`, `roberts`, `scharr`, `laplacian`, `gradient`, `edge_detect`, dan pemanggilan `cv2` / `skimage.filters` (selain `threshold_otsu`) menghasilkan **0 kecocokan**.
  - Satu-satunya metode batas yang ada di repository adalah `skimage.measure.find_contours(sea, 0.5)` di `src/shoreline.py:50`, yang mengekstrak **kontur iso-0.5 pada mask biner `sea`** (hasil thresholding `MNDWI > 0` + morfologi + largest connected component), **bukan** operasi deteksi tepi citra (*edge detection*) pada citra grayscale/indeks kontinu (`NDWI`/`MNDWI`) maupun kanal spektral.
- **Evaluasi kesesuaian PCD:**
  - Dalam kurikulum PCD, deteksi tepi (mis. Sobel, Prewitt, Canny, Laplacian, atau morphological edge/gradient pada peta indeks kontinu atau perbandingan antara operator tepi dengan kontur biner) merupakan materi terpisah sebelum/mendampingi representasi kontur.
  - Saat ini repository belum memiliki fungsi, eksperimen, tabel perbandingan, maupun visualisasi deteksi tepi sama sekali.
- **Status Deteksi Tepi:** **`FAIL`** (belum diimplementasikan).

---

## 7. Audit Ekstraksi Garis Pantai dan Kontur

- **Implementasi aktual (`src/shoreline.py` & `src/segmentation.py`):**
  - Input kontur adalah mask laut (`sea_class`, hasil `segmentation.sea_mask(w)` menggunakan `measure.label(water, connectivity=2)` — yaitu **komponen air terhubung-8 terbesar** dari mask `MNDWI > 0` yang telah dibersihkan secara morfologi).
  - `extract_shoreline()` (`src/shoreline.py:45-68`) memanggil `skimage.measure.find_contours(sea, 0.5)` (algoritma *marching squares* pada array biner `0.0/1.0`).
  - `pixel_to_map()` (`src/shoreline.py:22-26`) mengonversi koordinat indeks piksel ke koordinat peta `EPSG:32649` menggunakan offset `+0.5` piksel (`x = transform.c + (cols + 0.5) * transform.a`, `y = transform.f + (rows + 0.5) * transform.e`).
  - **Penanganan NoData dan tepi raster:** `_edge_is_valid()` (`src/shoreline.py:29-42`) memeriksa apakah **kedua piksel** yang mengapit titik kontur iso-0.5 bernilai valid (`sea_class != 255`) dan berada di dalam batas raster (`not_border`); kontur dipecah (*split*) di setiap titik tidak sah sehingga garis pantai tidak ditutup secara artifisial di sepanjang awan atau batas AOI.
  - **Pembersihan segmen non-pantai/noise:** objek air/lubang `< 10` piksel sudah dihapus di `segmentation.py`, `sea_mask()` membuang kolam/tambak yang terputus dari laut terbuka, lalu `extract_shoreline()` membuang segmen pendek dengan `MIN_LINE_LENGTH_M = 60` m (`src/shoreline.py:19`).
  - **Output (`outputs/shoreline/shoreline_{2016,2026}.geojson`):**
    - `2016`: **35** fitur `LineString` valid (`EPSG:32649`), panjang total **`73.720,3 m`** (`min = 102,4 m`, `max = 20.852,6 m`), terdiri dari `27` ring tertutup (pulau/pematang/lekukan di depan daratan yang tersambung/terpisah dari laut) dan `8` garis terbuka.
    - `2026`: **61** fitur `LineString` valid (`EPSG:32649`), panjang total **`41.260,6 m`** (`min = 60,0 m`, `max = 3.616,4 m`), hanya `1` ring tertutup.
- **Apakah hasil benar-benar mewakili batas laut dan daratan?**
  - **Ya untuk batas luar antara komponen laut terbuka (`sea`) dan daratan/tanggul pada citra Landsat**, dengan titik-titik tepi awan dan tepi AOI sudah diputus dengan benar (diverifikasi juga di `location_audit.md`: `35/35` dan `61/61` berada di dalam AOI, valid secara geometri).
  - **Namun terdapat keterbatasan penting:**
    1. **Air non-laut tidak masuk kontur:** pada 2026, `866,07 ha` perairan di belakang tanggul laut/tol terputus dari `sea_mask`, sehingga kontur mengikuti sisi luar badan tanggul/tol (yang tepat untuk garis pantai terluar, namun memutus batas internal tambak/laguna).
    2. **Fragmentasi akibat NoData 2026:** awan/bayangan di 2026 (`2.898` px) memutus garis pantai menjadi `61` segmen terpisah tanpa penyambungan atau rekonstruksi celah awan, sehingga panjang total `73,7 km` (2016) vs `41,3 km` (2026) **tidak** boleh dipakai membandingkan panjang pantai apalagi sebagai ukuran abrasi.
    3. **Belum ada kontur untuk Sentinel-2**, dan belum ada validasi akurasi posisi garis pantai terhadap survei GNSS/orthophoto (`N04` pada laporan Tahap 4).
    4. **Sinkronisasi artefak/dokumentasi:** `documentation/methodology.md` §5 masih mencatat angka lama (`33`/`29` segmen dan `< 300 m`) sedangkan output aktual adalah `35`/`61` segmen dan `MIN_LINE_LENGTH_M = 60`; file lama `outputs/shoreline/baseline.geojson` masih tersisa di folder output.
- **Status Ekstraksi Garis Pantai dan Kontur:** **`PARTIAL`** (berjalan baik pada Landsat `sea_mask` dengan penanganan NoData, tetapi belum tersedia untuk Sentinel-2, belum ada validasi posisi absolut, dan masih terfragmentasi awan 2026).

---

## 8. Audit Chain Code

Pemeriksaan seluruh file di `src/`, `tests/`, `tools/`, `notebooks/`, `outputs/`, dan `documentation/` menunjukkan:

| Komponen Chain Code | Kondisi Aktual | Bukti Pemeriksaan |
|---|---|---|
| Implementasi Freeman Chain Code (4-arah / 8-arah) atau metode kode rantai lain | **Belum ada.** | Pencarian `chain` / `freeman` pada seluruh `src/*.py`, `tests/*.py`, `tools/*.py`, dan `notebooks/*.ipynb` = **0 kecocokan**. |
| Konversi kontur piksel/garis pantai menjadi urutan arah | **Belum ada.** | `src/shoreline.py` hanya mengekspor vektor `LineString` GeoJSON. (Selain itu, `find_contours` menghasilkan koordinat sub-piksel marching squares, sehingga Freeman Chain Code standar memerlukan kontur diskret piksel 8-connected/4-connected atau kuantisasi langkah diskret terlebih dahulu.) |
| Penyimpanan hasil kode rantai (JSON/CSV/TXT) | **Belum ada.** | Tidak ada artefak chain code di `outputs/`. |
| Visualisasi atau contoh hasil kode rantai | **Belum ada.** | Tidak ada figur atau sel notebook untuk chain code. |

**Status Chain Code:** **`FAIL` (belum dikerjakan)**.

---

## 9. Audit Fourier Descriptor

Pemeriksaan seluruh file di `src/`, `tests/`, `tools/`, `notebooks/`, `outputs/`, dan `documentation/` menunjukkan:

| Komponen Fourier Descriptor | Kondisi Aktual | Bukti Pemeriksaan |
|---|---|---|
| Konversi kontur 2D `(x, y)` menjadi representasi bilangan kompleks `z = x + i·y` | **Belum ada.** | Pencarian `fourier` / `fft` pada seluruh `src/*.py`, `tests/*.py`, `tools/*.py`, dan `notebooks/*.ipynb` = **0 kecocokan** (juga tidak ada penggunaan `np.fft` atau `scipy.fft`). |
| Transformasi Fourier diskret pada kontur (`fft`) | **Belum ada.** | Tidak ada panggilan `fft` sama sekali (baik FFT biasa maupun Fourier Descriptor kontur). |
| Normalisasi deskriptor (invariansi translasi `F(0)=0`, skala magnitudo `abs(F(k)) / abs(F(1))`, rotasi/titik awal) serta rekonstruksi bentuk dari `K` koefisien | **Belum ada.** | Tidak ada fungsi atau metrik deskriptor bentuk kontur. |
| Penyimpanan & visualisasi hasil | **Belum ada.** | Tidak ada output CSV/JSON maupun figur spektrum/rekonstruksi Fourier Descriptor. |

*Catatan teknis penting untuk implementasi mendatang:* Fourier Descriptor klasik mengasumsikan kontur tertutup (kurva periodik) dengan resampling seragam $N$ titik; sementara kontur garis pantai di AOI terdiri dari campuran ring tertutup (`27` di 2016, `1` di 2026) dan segmen garis terbuka yang terpotong awan/batas AOI. Perencanaan implementasi harus menetapkan strategi yang jelas (misalnya memilih segmen kontur tertutup utama/pulau, atau menerapkan DCT/open-curve Fourier descriptor / penutupan segmen secara konsisten).

**Status Fourier Descriptor:** **`FAIL` (belum dikerjakan)**.

---

## 10. Audit Pengukuran Jarak Antargaris

Audit terhadap `src/measurement.py`, `src/stage2.py`, `aoi/baseline_offshore_DRAFT.geojson`, `aoi/zona_tanggul_tol_DRAFT.geojson`, `outputs/shoreline/transects_2016_2026.geojson`, `outputs/metrics/transect_distances_2016_2026.csv`, `outputs/metrics/stage2_summary.json`, dan `outputs/figures/{05,07,08,09}_*.png`:

| Aspek Pemeriksaan | Temuan Aktual & Bukti | Status |
|---|---|---|
| **Ketersediaan transek** | **Tersedia:** `103` transek (`T000–T102`), spasi `100 m`, panjang `7.000 m`, tegak lurus terhadap `aoi/baseline_offshore_DRAFT.geojson` (`10.282,5 m`, azimut `49,34°`). Tersimpan di `outputs/shoreline/transects_2016_2026.geojson`. | `PASS` (masih `DRAFT`) |
| **Ketersediaan garis pantai 2016 & 2026** | **Tersedia untuk Landsat 8:** `outputs/shoreline/shoreline_2016.geojson` (`35` segmen) dan `outputs/shoreline/shoreline_2026.geojson` (`61` segmen). **Belum tersedia untuk Sentinel-2.** | `PARTIAL` |
| **Satuan pengukuran dalam meter** | **Ya:** seluruh layer proyeksi berada di `EPSG:32649` (satuan meter). `NSM = dist_2016 - dist_2026` (`+` maju ke laut, `-` mundur ke darat) dan `EPR = NSM / 10` (`rate_m_per_yr`). Panjang total garis pantai **tidak** dianggap sebagai jarak abrasi. | `PASS` |
| **Perhitungan titik perpotongan transek–garis pantai** | `first_shoreline_distance()` (`src/measurement.py:69-92`) menghitung `t.geometry.intersection(shore_union)` lalu jarak terdekat ke titik pangkal baseline. Audit `location_audit.md` & `audit_fixes_report.md` membuktikan galat titik hit terhadap vektor `shoreline_*.geojson` maksimal **`0,048 m` (2016)** dan **`0,050 m` (2026)**. | `PASS` |
| **Penanganan NoData dan garis tidak valid** | `first_shoreline_distance()` memeriksa titik pangkal (`v0`) dan menelusuri sinar transek per `5 m` hingga `max(0, vec_dist - 15.0)` m untuk mendeteksi piksel `255` (NoData) sebelum kontur tercapai. Hasilnya: `83` transek terukur (`ok` di kedua tahun), `20` transek tercatat eksplisit sebagai `NaN` (`tidak terukur`): `14` karena NoData 2026, `2` karena NoData 2016, `3` tanpa daratan di kedua tahun, `1` tanpa daratan 2026. | `PASS` |
| **Tabel dan visualisasi hasil** | Tabel tersedia di `outputs/metrics/transect_distances_2016_2026.csv` (`103` baris, dilengkapi kolom `zone`, `offshore_island_{2016,2026}`, `change_context`, `distance_m`, `rate_m_per_yr`, `direction`) dan ringkasan di `outputs/metrics/stage2_summary.json`. Visualisasi tersedia di `05_shoreline_2016_2026.png`, `07_transect_distance_2016_2026.png` (`NaN` ditandai `×` abu-abu, bukan 0), `08_summary_charts_2016_2026.png`, dan `09_zone_baseline_validation.png`. | `PASS` |
| **Keterbatasan yang masih mengganjal** | (1) `baseline_offshore_DRAFT.geojson` dan `zona_tanggul_tol_DRAFT.geojson` masih berstatus **DRAFT**; rekomendasi revisi koridor zona tol (`T045–T047` di `zone_validation_report.md`) belum diterapkan; (2) tidak ada koreksi pasang surut terkalibrasi datum MSL/LWS lintas tahun (`tidal_data_report.md`); (3) belum ada pengukuran antargaris pantai Sentinel-2 maupun perbandingan jarak Landsat vs Sentinel-2. | `PARTIAL` (hambatan data & persetujuan) |

**Status Pengukuran Jarak Antargaris:** **`PARTIAL`** (secara teknis kuat pada Landsat 8, namun baseline/zona masih `DRAFT`, tanpa kalibrasi datum pasang surut, dan belum mencakup Sentinel-2).

---

## 11. Tabel Kesesuaian Terhadap Seluruh Ketentuan Tugas

| Ketentuan | Status | Bukti di repository | Kekurangan | Tindakan selanjutnya |
|---|---|---|---|---|
| 1. Citra Landsat 8/9 dan Sentinel-2 | **PARTIAL** | Landsat 8 2016 & 2026 tersedia dan tervalidasi (`dataset/landsat_{2016,2026}/*raw_SR_QA.tif`, `outputs/preprocessed/*`, `documentation/metadata.csv`, `documentation/scene_candidates.csv`, `src/stac_acquisition.py`, `src/gee_acquisition.py`, `src/preprocessing.py`). Katalog MPC STAC mengonfirmasi ketersediaan Sentinel-2 L2A 2016 & 2026 pada AOI yang sama (`49MDN`). | Tidak ada dataset lokal Sentinel-2 (2016 maupun 2026), tidak ada metadata Sentinel-2 di `metadata.csv`, dan tidak ada kode akuisisi/preprocessing Sentinel-2. Kolom `tide_condition` di `metadata.csv` masih FAIL sinkronisasi (`BELUM DIKETAHUI`). | Siapkan modul akuisisi & preprocessing Sentinel-2 (tangani `BOA_ADD_OFFSET` baseline >= 04.00, `SCL`, dan CRS `EPSG:32749` vs `32649`), unduh & validasi Sentinel-2 2016 dan 2026, serta sinkronkan `metadata.csv`. |
| 2. NDWI atau MNDWI | **PARTIAL** | `src/indices.py` (`normalized_difference`, `compute_indices`), `outputs/indices/landsat_{2016,2026}_{NDWI,MNDWI}.tif`, `outputs/figures/02_ndwi_mndwi.png`, `outputs/visualization/image_processing/{01,02,05,06}_*.png`. | Belum ada pemetaan band Sentinel-2 (`B3` Green 10 m, `B8` NIR 10 m, `B11` SWIR1 20 m), belum ada proses penyamaan grid 10 m vs 20 m, dan belum ada raster indeks Sentinel-2. | Implementasikan modul indeks Sentinel-2 dengan penyamaan grid terdokumentasi (`B11` & `SCL` disamakan ke grid `10 m` atau analisis pada resolusi bersama) serta verifikasi nilai NoData/saturasi. |
| 3. Thresholding | **PARTIAL** | `src/segmentation.py` (`otsu_threshold`, `water_mask`, `sea_mask`), `src/stage2.py` (`histogram_valley`), `outputs/masks/*.tif`, `outputs/metrics/segmentation_thresholds.csv`, `03_histogram_otsu.png`, `04_mask_*.png`, `04b_before_after_ndwi_mndwi.png`. | Belum diterapkan dan diuji pada Sentinel-2 (`10 m`/`20 m`); belum ada label ground truth manusia untuk validasi akurasi kuantitatif; `segmentation_thresholds.csv` membulatkan 4 desimal. | Jalankan perbandingan ambang `MNDWI > 0` dan Otsu pada Sentinel-2, sesuaikan evaluasi parameter morfologi untuk resolusi `10 m`, dan selesaikan verifikasi label referensi manusia. |
| 4. Deteksi tepi | **FAIL** | Pencarian pada seluruh `src/*.py`, `tests/*.py`, `tools/*.py`, dan `notebooks/*.ipynb` tidak menemukan Sobel, Canny, Prewitt, Roberts, Scharr, Laplacian, maupun gradien morfologi; hanya ada kontur biner `find_contours(sea, 0.5)`. | Belum ada implementasi deteksi tepi citra sama sekali pada citra spektral atau raster NDWI/MNDWI kontinu. | Tambahkan modul deteksi tepi (mis. Sobel/Canny/gradien pada MNDWI kontinu atau komposit) pada Landsat & Sentinel-2 beserta visualisasi dan perbandingan terhadap batas kontur segmentasi. |
| 5. Garis pantai sebagai kontur | **PARTIAL** | `src/shoreline.py` (`extract_shoreline`, `_edge_is_valid`, `pixel_to_map`), `outputs/shoreline/shoreline_{2016,2026}.geojson` (`35` segmen / `73.720,3 m` untuk 2016; `61` segmen / `41.260,6 m` untuk 2026, `EPSG:32649`), `05_shoreline_2016_2026.png`. | Belum ada ekstraksi kontur garis pantai Sentinel-2; kontur 2026 terfragmentasi oleh awan (`61` segmen); belum ada validasi posisi absolut (GNSS/orthophoto); `methodology.md` masih menulis angka lama (`33/29`, `<300 m`); artefak lama `baseline.geojson` masih ada. | Ekstrak kontur garis pantai Sentinel-2 2016 & 2026 dengan penanganan NoData `SCL`, perbandingkan geometri kontur Landsat vs Sentinel-2, dan sinkronkan `methodology.md`. |
| 6. Representasi kontur menggunakan Chain Code | **FAIL** | Tidak ada bukti di repository (`0` kecocokan `chain`/`freeman` pada kode, notebook, output, dan dokumentasi). | Belum ada konversi kontur garis pantai ke Freeman Chain Code (4/8-arah), belum ada penyimpanan urutan arah, dan belum ada contoh/visualisasi hasil. | Bangun modul representasi kontur Freeman Chain Code 8-arah pada kontur biner/terkuantisasi pantai utama (2016 & 2026, Landsat & Sentinel-2), simpan urutan kode/statistik arah, dan buat visualisasinya. |
| 7. Representasi kontur menggunakan Fourier Descriptor | **FAIL** | Tidak ada bukti di repository (`0` kecocokan `fourier`/`fft` pada kode, notebook, output, dan dokumentasi). | Belum ada konversi kontur ke bilangan kompleks `x + iy`, transformasi Fourier (`fft`), normalisasi deskriptor (translasi/skala/rotasi), rekonstruksi bentuk, maupun visualisasi. | Bangun modul Fourier Descriptor pada segmen kontur tertutup (atau kurva tersampling ulang dengan perlakuan segmen terbuka yang eksplisit), lakukan normalisasi + rekonstruksi dengan beberapa orde harmonik (`K`), dan visualisasikan. |
| 8. Pengukuran jarak antargaris pantai | **PARTIAL** | `src/measurement.py` (`build_transects`, `first_shoreline_distance`, `measure_transects`, `area_change`), `outputs/shoreline/transects_2016_2026.geojson`, `outputs/metrics/transect_distances_2016_2026.csv` (`103` transek, `83` terukur, `20` `NaN` karena NoData/tanpa daratan, galat vektor `< 0,05 m`), `07_transect_distance_2016_2026.png`, `08_summary_charts_2016_2026.png`. | `aoi/timbulsloko.geojson`, `baseline_offshore_DRAFT.geojson`, dan `zona_tanggul_tol_DRAFT.geojson` masih `DRAFT` (rekomendasi `T045–T047` belum diterapkan); belum ada koreksi datum pasang surut; belum ada pengukuran jarak antar-epoch Sentinel-2 maupun silang Landsat–Sentinel-2. | Mintakan persetujuan manusia atas AOI/baseline/zona tol, pertahankan pencatatan ketidakpastian pasang surut, dan jalankan pengukuran transek yang sama pada garis pantai Sentinel-2 setelah tersedia. |

---

## 12. Daftar Kekurangan dan Risiko

1. **Ketiadaan Sentinel-2 lokal dan risiko harmonisasi multi-sensor (Tinggi):**
   - Belum ada data, metadata, atau skrip Sentinel-2 lokal.
   - **Risiko radiometrik:** pada katalog MPC, data 2016 menggunakan processing baseline `02.12` sedangkan 2026 menggunakan `05.12` (`BOA_ADD_OFFSET = -1000`). Kegagalan menerapkan koreksi baseline akan menggeser nilai reflektansi 2026 sebesar `+0.1` dan merusak nilai MNDWI/NDWI. (Alternatif lebih aman: CDSE `N0500` atau GEE `COPERNICUS/S2_SR_HARMONIZED`, tetap perlu verifikasi skala/offset.)
   - **Risiko resolusi campuran:** pada Sentinel-2, `B03` dan `B08` beresolusi `10 m`, sedangkan `B11` dan `SCL` beresolusi `20 m`. MNDWI dan masking awan tidak boleh dijalankan tanpa penyamaan grid (mis. resampling `B11` bilinear dan `SCL` nearest-neighbor ke `10 m`) yang terdokumentasi.
   - **Risiko CRS & grid:** tile `49MDN` memakai `EPSG:32749` (UTM 49S), berbeda konvensi northing dengan Landsat `EPSG:32649` (UTM 49N, beda `+10.000.000 m` pada Y) serta memiliki origin piksel yang berbeda.
2. **Kekosongan 3 fitur wajib PCD (Tinggi):**
   - **Deteksi tepi**, **Chain Code**, dan **Fourier Descriptor** belum ada sama sekali (`0%`). Jika proyek dievaluasi terhadap seluruh daftar 8 materi PCD, ketiga komponen ini saat ini merupakan celah mutlak.
   - Risiko teknis Fourier Descriptor: kontur garis pantai pesisir tidak semuanya berupa kurva tertutup sederhana (pada 2026 hanya `1` dari `61` segmen `LineString` yang berupa ring tertutup akibat terpotong batas AOI dan awan). Perlu aturan pemilihan/penutupan kontur agar Fourier Descriptor valid secara matematis.
   - Risiko teknis Chain Code: `skimage.measure.find_contours` menghasilkan koordinat kontinu sub-piksel (kelipatan `0.5` piksel), sedangkan Freeman Chain Code membutuhkan langkah diskret antar-piksel berurutan pada grid raster (`4`- atau `8`-connectivity).
3. **Risiko data & validasi yang masih terbuka dari tahap sebelumnya (Sedang–Tinggi):**
   - **Status DRAFT layer spasial:** `aoi/timbulsloko.geojson`, `aoi/baseline_offshore_DRAFT.geojson`, dan `aoi/zona_tanggul_tol_DRAFT.geojson` belum disetujui manusia; revisi zona tol (`T045–T047`) dari `zone_validation_report.md` belum diterapkan.
   - **Gap awan Landsat 2026 (`2,64%` AOI):** menyebabkan `14` transek tidak terukur di 2026 dan fragmentasi garis pantai (`61` segmen). Sentinel-2 2026 kandidat seperti `2026-08-25` (`cloud = 0.43%` scene) berpotensi jauh lebih bersih untuk verifikasi silang area yang tertutup awan Landsat.
   - **Pasang surut & datum:** data `prs` stasiun `sema` menunjukkan kedua citra Landsat berada pada fase pasang tinggi (`1,0677 m` dan `1,6820 m`), tetapi datum tidak terkalibrasi (re-instalasi 2022 + subsidensi) dan kolom `tide_condition` di `documentation/metadata.csv` masih belum disinkronkan (`F01` Tahap 3).
   - **Ground truth manusia masih kosong:** `reference_points.csv` (`1/200` label 2016, `0/200` label 2026) sehingga akurasi kuantitatif dan Random Forest final masih `BLOCKED`.
   - **Ketidaksinkronan dokumentasi kecil:** `documentation/methodology.md` masih memuat angka versi lama (`33/29` segmen, `< 300 m`) dan `outputs/shoreline/baseline.geojson` adalah artefak sisa.

---

## 13. Rekomendasi Urutan Pekerjaan Selanjutnya

Agar pekerjaan terstruktur, tidak merusak hasil Landsat yang sudah valid, dan memenuhi seluruh 8 ketentuan PCD:

1. **Langkah 1 — Persetujuan & Sinkronisasi Manusia (Prasyarat keputusan):**
   - Putuskan persetujuan atau revisi `aoi/timbulsloko.geojson`, `aoi/baseline_offshore_DRAFT.geojson`, dan `aoi/zona_tanggul_tol_DRAFT.geojson` (termasuk rekomendasi koridor tol `T045–T047`), serta sinkronisasi `tide_condition` di `documentation/metadata.csv` (tidak menyentuh raster Landsat).
2. **Langkah 2 — Pengadaan dan Validasi Dataset Sentinel-2 (2016 & 2026):**
   - Pilih sumber katalog resmi yang konsisten secara radiometrik (disarankan **Microsoft Planetary Computer `sentinel-2-l2a`** dengan penanganan eksplisit `BOA_ADD_OFFSET` PB `>= 04.00`, atau **CDSE `N0500`** / **GEE `COPERNICUS/S2_SR_HARMONIZED`** jika kredensial tersedia).
   - Buat skrip akuisisi & metadata terpisah untuk Sentinel-2 (mis. `src/sentinel2_acquisition.py` dan `documentation/sentinel2_metadata.csv`) pada AOI yang sama (`aoi/timbulsloko.geojson`), memprioritaskan musim kemarau dengan fraksi AOI bebas awan tinggi (mis. memverifikasi kandidat seperti `2016-09-01` / `2016-07-06` dan `2026-08-25` / `2026-09-14`).
   - Lakukan validasi dataset Sentinel-2 (CRS, baseline offset, cloud masking berbasis `SCL` + bit kualitas, dan statistik NoData di AOI) sebelum pengolahan indeks.
3. **Langkah 3 — Preprocessing Grid Sentinel-2 & Indeks Air / Thresholding:**
   - Implementasikan penyamaan grid yang terdokumentasi (`B3` & `B8` `10 m`; `B11` & `SCL` `20 m` → disamakan ke grid `10 m` dengan resampling kontinu untuk reflektansi dan nearest-neighbor untuk `SCL`, serta penyamaan CRS `EPSG:32749` ↔ `EPSG:32649` hanya dengan translasi atau transformasi eksplisit).
   - Hitung NDWI, MNDWI, `MNDWI > 0`, dan Otsu pada Sentinel-2, lalu bandingkan dengan hasil Landsat 8.
4. **Langkah 4 — Kelengkapan Fitur PCD pada Landsat dan Sentinel-2:**
   - **Deteksi tepi:** implementasikan operator deteksi tepi (mis. Sobel & Canny pada peta MNDWI kontinu / citra) dan bandingkan hasilnya terhadap batas segmen air–daratan.
   - **Kontur & garis pantai Sentinel-2:** ekstrak garis pantai Sentinel-2 (`EPSG:32649` agar sebanding dalam meter) dan ukur jarak transek `T000–T102` (serta evaluasi selisih posisi garis pantai Landsat `30 m` vs Sentinel-2 `10 m`).
   - **Chain Code:** implementasikan Freeman Chain Code 8-arah pada kontur biner garis pantai utama (2016 & 2026), simpan kode rantai + histogram arah, dan buat visualisasi.
   - **Fourier Descriptor:** implementasikan konversi kontur tertutup ke bidang kompleks `z = x + iy`, FFT, normalisasi (invariansi translasi, skala, rotasi), serta rekonstruksi bentuk dari jumlah koefisien harmonik berbeda beserta visualisasi dan analisis bentuknya.
5. **Langkah 5 — Pelabelan Manusia & Finalisasi ML (paralel/lanjutan):**
   - Lengkapi verifikasi label manusia melalui `python -m src.verification_app` (target minimal `246`, disarankan `400` baris) untuk membuka blokir Random Forest final (`src.classification train`), lalu sinkronkan dokumentasi final (`methodology.md`, `execution_log.md`).

---

## 14. Keputusan Kesiapan Menuju Tahap Pengadaan dan Validasi Dataset Sentinel-2

**KEPUTUSAN: SIAP DILANJUTKAN (READY TO PROCEED) ke tahap pengadaan dan validasi dataset Sentinel-2 (2016 dan 2026), dengan syarat tetap menjaga seluruh output Landsat sebagai baseline yang tidak ditimpa.**

Alasan keputusan:
1. Fondasi **AOI (`aoi/timbulsloko.geojson`)** dan seluruh pipeline **Landsat 8 (2016 & 2026)** telah diaudit dan tervalidasi pada Tahap 3 dan Tahap 4 (`EPSG:32649`, grid identik, `MNDWI > 0` terverifikasi, `83/103` transek terukur dengan galat vektor `< 0,05 m`).
2. Pemeriksaan STAC katalog resmi membuktikan bahwa citra **Sentinel-2 L2A tahun 2016 dan 2026 tersedia** pada AOI yang sama (`tile 49MDN`) di Microsoft Planetary Computer (dan 2016 terverifikasi pula di CDSE `N0500`), sehingga pengadaan data tidak terhambat oleh kekosongan arsip.
3. Lingkungan repository telah memiliki pustaka yang dibutuhkan di `requirements.txt` (`pystac-client`, `planetary-computer`, `rasterio`, `geopandas`, `scikit-image`, `numpy`, `scipy`) serta pola skrip akuisisi STAC/GEE yang jelas (`src/stac_acquisition.py`, `src/gee_acquisition.py`).
4. Pengadaan dan validasi Sentinel-2 merupakan prasyarat langsung sebelum melengkapi implementasi **NDWI/MNDWI Sentinel-2 (10 m vs 20 m)**, **Deteksi Tepi**, **Kontur Sentinel-2**, **Chain Code**, **Fourier Descriptor**, dan **pengukuran jarak antargaris pantai multi-sensor**.

---

## Lampiran — Pemeriksaan Integritas Audit (Read-Only)

- **Pemeriksaan kode & notebook:** seluruh file `.py` di `src/`, `tests/`, `tools/` serta sel sumber `.ipynb` di `notebooks/` diperiksa secara read-only; tidak ada implementasi Sentinel-2, deteksi tepi, Chain Code, maupun Fourier Descriptor.
- **Pemeriksaan formatter:** tidak ada formatter Markdown (`prettier`, `markdownlint`, `mdformat`) yang terpasang atau dikonfigurasi di repository; hanya `ruff` (linter Python) yang tersedia di lingkungan lokal.
- **Kepatuhan git:** satu-satunya file baru yang ditambahkan oleh Tahap 5 adalah `documentation/stage_5_sentinel2_and_pcd_completeness_audit.md`; perubahan/file lain yang muncul pada `git status` berasal dari tahap-tahap pekerjaan sebelumnya dan tidak diubah atau dikembalikan.

---

## Laporan Progres — 2026-12-04 (Anggota 2, setelah sinkron dengan `origin/main` @ `24db2b4`)

> **Catatan sinkronisasi:** Pekerjaan lokal sebelumnya (modul Sentinel-2, deteksi tepi, Chain Code, dan Fourier versi lokal) dibuat **sebelum** commit `24db2b4` diambil dari GitHub, sehingga tumpang tindih dengan pekerjaan tim. Atas keputusan Anggota 2, seluruh pekerjaan lokal tersebut **dibuang** (tidak pernah di-commit atau di-push). Repository kini identik dengan `origin/main` @ `24db2b4`. Laporan ini hanya mencatat status berdasarkan kode terbaru, tanpa perubahan kode.

| Tahap (rencana tim) | Status | Bukti di repository terbaru | Yang masih kurang |
|---|---|---|---|
| 1. Audit proyek | DONE | Dokumen ini, `independent_validation_report.md`, `audit_fixes_report.md` | — |
| 2. Pastikan lokasi penelitian | DONE | `location_audit.md`, `outputs/visualization/location_audit/01–04_*.png` | Persetujuan manusia atas AOI, baseline, dan zona (masih DRAFT) |
| 3. Finalisasi dataset | PARTIAL | `dataset_validation_report.md`, `tidal_data_report.md`, `metadata.csv` | Datum pasang surut belum terkalibrasi; `tide_condition` belum disinkronkan |
| 4. Finalisasi pengolahan citra (Landsat) | DONE | `image_processing_validation_report.md`, `outputs/visualization/image_processing/` | Validasi akurasi dengan label manusia |
| 5. Dataset Sentinel-2 | PARTIAL | `src/sentinel2_acquisition.py`, `src/sentinel2_config.py` sudah ada | Data **belum diunduh**: `dataset/sentinel2/` dan `documentation/sentinel2_scene_candidates.csv` belum ada |
| 6. Pengolahan citra Sentinel-2 | NOT RUN | — | Preprocessing (offset BOA, SCL, grid 10/20 m, CRS 32749→32649), NDWI/MNDWI, threshold |
| 7. Deteksi tepi, Chain Code, Fourier | NOT RUN (FAIL) | Tidak ada implementasi di `src/` | Seluruh modul (lihat §6, §8, §9) |
| 8. Pengukuran & evaluasi | PARTIAL | Transek dan luas Landsat (`measurement.py`) | Pengukuran Sentinel-2, perbandingan Landsat vs Sentinel-2 |
| 9. Validasi manusia | PARTIAL | `src/verification_app.py`, `verification_guide.md` | Label referensi belum diisi tim |
| 10. Random Forest (opsional) | BLOCKED | `classification.py`, `exploratory_rf.py`, `member_3_random_forest_report.md` | Label manusia |
| 11. Laporan & presentasi | NOT RUN | — | Naskah laporan dan slide |
| 12. Integrasi Colab | NOT RUN | Notebook 01, 02, 02b, 03 | Belum diuji di Colab |

**Langkah berikutnya untuk Anggota 2** (menunggu persetujuan sebelum mengubah kode): jalankan `python -m src.sentinel2_acquisition` dari modul tim yang sudah ada, lalu lanjutkan Tahap 6 dan Tahap 7 dengan **memperluas modul tim**, bukan membuat modul paralel.

---

## Pembaruan Status Setelah Tahap 6 — 2026-12-04

> Bagian ini **menambah**, tidak mengganti, hasil audit di atas. Rincian lengkap: `documentation/stage_6_sentinel2_dataset_validation_report.md`.

### Perubahan status 8 ketentuan tugas PCD

| Ketentuan | Status sebelum | **Status kini** | Bukti baru | Yang masih kurang |
|---|---|---|---|---|
| 1. Citra Landsat 8/9 dan Sentinel-2 | PARTIAL | **PASS** (dengan catatan) | `dataset/sentinel2/raw/{2016,2026}/` (S2A 2016-09-01 baseline 02.12; S2B 2026-09-04 baseline 05.12), `documentation/sentinel2_metadata.csv`, `documentation/sentinel2_scene_candidates.csv`, `src/sentinel2_acquisition.py`, `src/sentinel2_preprocessing.py`; validasi 66/66 PASS | `tide_condition` masih belum diketahui untuk Landsat dan Sentinel-2; baseline S2 berbeda antar-tahun |
| 2. NDWI atau MNDWI | PARTIAL | **PASS** | `outputs/sentinel2/indices/s2_{2016,2026}_{NDWI,MNDWI,MNDWI_20m}.tif`, `s2_02_ndwi_mndwi.png`; band B03/B08/B11; B11 & SCL disamakan ke grid 10 m dengan *nearest* (resolusi efektif MNDWI 20 m); indeks dihitung ulang secara independen (selisih maks. ≤ 1,4·10⁻⁷) | — |
| 3. Thresholding | PARTIAL | **PARTIAL** (maju) | `outputs/sentinel2/masks/*_zero_water.tif` (MNDWI > 0, tanpa morfologi), Otsu S2 = 0,236 (2016) / 0,304 (2026), `s2_05_histogram_threshold.png`; kesesuaian MNDWI > 0 dengan Landsat 97,46 % / 98,95 % | Threshold final S2 belum ditetapkan; morfologi dan `sea_mask` belum diterapkan pada S2; belum ada akurasi berbasis label manusia |
| 4. Deteksi tepi | FAIL | FAIL | — | Belum dikerjakan (Tahap 7) |
| 5. Garis pantai sebagai kontur | PARTIAL | PARTIAL | — | Kontur garis pantai S2 belum diekstraksi |
| 6. Chain Code | FAIL | FAIL | — | Belum dikerjakan |
| 7. Fourier Descriptor | FAIL | FAIL | — | Belum dikerjakan |
| 8. Pengukuran jarak antargaris | PARTIAL | PARTIAL | — | Belum ada pengukuran transek S2 maupun perbandingan Landsat vs S2 |

### Pembaruan tabel progres tim

| Tahap (rencana tim) | Status kini | Catatan |
|---|---|---|
| 5. Dataset Sentinel-2 | **DONE** | Data diunduh (hanya window AOI, ±12 MB) dan tervalidasi |
| 6. Pengolahan citra Sentinel-2 | **DONE** | Offset BOA (dibaca dari XML, diterapkan sekali), masking SCL, CRS 32749→32649 lewat translasi tanpa resampling, NDWI/MNDWI, klasifikasi awal; *threshold* final masih terbuka |
| 7. Deteksi tepi, Chain Code, Fourier | NOT RUN | Tahap berikutnya |
| 8. Pengukuran & evaluasi | PARTIAL | Perbandingan MNDWI Landsat vs S2 sudah ada (`outputs/sentinel2/metrics/s2_vs_landsat_mndwi.csv`); pengukuran jarak S2 belum |

**Langkah berikutnya:**
1. Tetapkan threshold air–darat untuk Sentinel-2, lalu terapkan morfologi dan `sea_mask` hanya pada piksel yang valid di kedua tahun.
2. Lanjutkan Tahap 7 (deteksi tepi → kontur → Chain Code → Fourier Descriptor) untuk Landsat dan Sentinel-2.

---

## Pembaruan Status Setelah Tahap 7 — 2026-12-04

> Bagian ini **menambah**, tidak mengganti, hasil audit di atas. Rincian lengkap: `documentation/stage_7_edge_contour_chain_fourier_report.md`.

### Perubahan status 8 ketentuan tugas PCD

| Ketentuan | Status sebelum (Tahap 6) | **Status kini (Tahap 7)** | Bukti baru | Yang masih kurang |
|---|---|---|---|---|
| 1. Citra Landsat 8/9 dan Sentinel-2 | PASS (dengan catatan) | **PASS** (dengan catatan) | Tetap terverifikasi (`sentinel2_validation` 66/66 PASS; `smoke_test` PASS; 73 file baseline SHA-256 utuh) | `tide_condition` di `metadata.csv` & kalibrasi datum pasut; AOI masih `DRAFT` |
| 2. NDWI atau MNDWI | PASS | **PASS** | Sama seperti Tahap 6 | — |
| 3. Thresholding | PARTIAL | **PASS** | `src/sentinel2_segmentation.py`, `s2_{2016,2026}_{MNDWI,NDWI,MNDWI_20m}_{zero,valley,otsu}_{clean_water,sea}.tif`, `s2_segmentation_thresholds.csv`, `s2_threshold_evaluation.json`, `s2_07_threshold_morphology_sea.png`; `MNDWI > 0` + morfologi + `sea_mask` ditetapkan sebagai metode utama S2 (kesesuaian air vs Landsat 97,48% & 98,35%) | Evaluasi akurasi berbasis label manusia menunggu pelabelan Anggota 3 |
| 4. Deteksi tepi | FAIL | **PASS** | `src/edge_detection.py`, `outputs/edges/{landsat,s2}_{2016,2026}_{sobel_mag,sobel_bin,canny,morph_edge}.tif` (16 raster), `outputs/metrics/edge_detection_evaluation.csv`, figur `stage7/01–03_*.png`; bebas bocor NoData (uji sintetis 0 tepi palsu) | — |
| 5. Garis pantai sebagai kontur | PARTIAL | **PASS** | `outputs/sentinel2/shoreline/s2_shoreline_{2016,2026}.geojson` (+ sensitivitas `NDWI_10m` & `MNDWI_20m`), `outputs/metrics/shoreline_contour_comparison.csv`, figur `stage7/04_*.png`; median jarak antar-sensor ~15,0 m | Validasi posisi absolut GNSS/orthophoto (keterbatasan data lapangan) |
| 6. Chain Code | FAIL | **PASS** | `src/contour_representations.py`, `outputs/contours/{landsat,s2}_{2016,2026}_chain_codes.json`, `outputs/metrics/chain_code_{summary,direction_histograms}.csv`, figur `stage7/05_*.png`; Freeman 8-arah Moore-Neighbor lossless (`max_reconstruction_pixel_error = 0` di semua sensor) | — |
| 7. Fourier Descriptor | FAIL | **PASS** | `src/contour_representations.py`, `outputs/contours/{landsat,s2}_{2016,2026}_fourier_descriptors.json`, `outputs/metrics/fourier_{descriptors_summary,reconstruction_errors}.csv`, figur `stage7/06–07_*.png`; N=512, invarian translasi/skala/rotasi/titik awal, RMSE K=256 = `0,000 m` | — |
| 8. Pengukuran jarak antargaris | PARTIAL | **PARTIAL** | Perbandingan kontur & overlap air sudah ada; Landsat 103 transek siap | Pengukuran transek `T000–T102` pada garis pantai Sentinel-2 & perbandingan NSM/EPR lintas sensor (Tahap 8) |

### Pembaruan tabel progres tim

| Tahap (rencana tim) | Status kini | Catatan |
|---|---|---|
| 1–6 | **DONE** (terverifikasi) | Seluruh pipeline & uji regresi lulus; catatan terbuka hanya pada AOI/baseline/zona `DRAFT`, datum pasut, dan label manusia |
| 7. Deteksi tepi, Chain Code, Fourier | **DONE** | 46/46 cek validasi Tahap 7 PASS + 4/4 unit test `tests/stage7_test.py` lulus + 7 figur di `outputs/figures/stage7/` |
| 8. Pengukuran & evaluasi | PARTIAL | Siap dilanjutkan untuk pengukuran transek Sentinel-2 vs Landsat |
| 9–10. Validasi manusia & Random Forest | BLOCKED (siap) | Audit dataset label Anggota 3 PASS (`200` titik, `85` blok); baru `1` label manusia terisi; menunggu pelabelan via `src.verification_app` |

**Langkah berikutnya:**
1. Lanjutkan **Tahap 8**: pengukuran jarak transek Sentinel-2, perbandingan luas daratan valid-bersama, serta perbandingan NSM/EPR Landsat vs Sentinel-2.
2. Untuk **Anggota 3 (Muhammad Ridho)**: lengkapi label manusia via `python -m src.verification_app`, lalu jalankan `python -m src.classification validate` dan `train --holdout-plan dataset/labels/verification_plan.csv`.

---

## Pembaruan Status Setelah Tahap 8–12 — 2026-12-05

> Bagian ini **menambah**, tidak mengganti, riwayat audit di atas. Rincian lengkap: `documentation/stage_8_measurement_and_multisensor_evaluation.md`, `documentation/stage_9_human_validation_pack.md`, dan `documentation/stage_11_final_report.md`.

### Perubahan status 8 ketentuan tugas PCD

| Ketentuan | Status sebelum (Tahap 7) | **Status kini (Tahap 8–12)** | Bukti baru | Catatan terbuka |
|---|---|---|---|---|
| 1–7. Citra, NDWI/MNDWI, Thresholding, Deteksi tepi, Kontur, Chain Code, Fourier | **PASS** | **PASS** (terjaga) | Tervalidasi ulang (`sentinel2_validation` 66/66, `stage7` 46/46) | AOI/baseline/zona masih `DRAFT`; datum pasut belum terkalibrasi |
| 8. Pengukuran jarak antargaris | PARTIAL | **PASS** | `src/stage8.py`, `outputs/sentinel2/shoreline/s2_transects_2016_2026.geojson`, `s2_transect_distances_2016_2026.csv`, `s2_transect_sensitivity_2016_2026.csv`, `multisensor_transect_comparison_2016_2026.csv`, `multisensor_area_comparison_2016_2026.csv`, figur `stage8/01..04_*.png`; **46/46 PASS** (`r=0,9638`, `88,73%` kesesuaian arah pada 71 transek berpasangan) | Validasi posisi GNSS/orthophoto lapangan di luar lingkup data tersedia |

### Pembaruan tabel progres tim (Tahap 1–12)

| Tahap (rencana tim) | Status kini | Catatan |
|---|---|---|
| 1–7 | **DONE** | Seluruh pipeline akuisisi, preprocessing, segmentasi, deteksi tepi, kontur, Chain Code, dan Fourier Descriptor Landsat & Sentinel-2 tervalidasi |
| 8. Pengukuran & evaluasi lintas sensor | **DONE** | 46/46 cek `stage8` PASS + `tests/stage8_test.py` LULUS |
| 9. Validasi manusia & paket bukti | **READY / IN PROGRESS** | `src/stage9_evidence.py` (5 zona meragukan + figur bukti `stage9/01_*.png`) + UI lokal/Colab (`http://127.0.0.1:8765/`); pelabelan manusia oleh tim sedang berlangsung |
| 10. Random Forest (Anggota 3) | **READY (BLOCKED oleh ambang label)** | Pipeline final (`classification.py`, `03_random_forest_training.ipynb`) dan QA eksploratif 47/47 PASS siap; otomatis terbuka begitu `>= 100` label manusia terisi |
| 11. Laporan & presentasi | **DONE (draf lengkap)** | `documentation/stage_11_final_report.md` & `documentation/stage_11_presentation_outline.md` (12 slide, siap diperbarui angka RF final setelah Tahap 10) |
| 12. Integrasi Google Colab | **DONE** | Ke-5 notebook (`01`, `02`, `02b`, `03`, `04_ringkasan_akhir_tahap1_12.ipynb`) berjalan end-to-end dengan auto-sync Drive & `scikit-image` cross-version compat |
