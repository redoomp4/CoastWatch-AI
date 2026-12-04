# Laporan Audit Independen dan Validasi — CoastWatch AI

**Tanggal audit:** 2026-12-03  
**Auditor:** Agen Validasi Independen  
**Repository:** `CoastWatch-AI` (branch `main`, HEAD `6b21d09` + perubahan lokal belum di-commit dari sesi Anggota 2)  
**Lingkungan pengujian:** Windows 11, Python 3.12.6 (`rasterio`, `geopandas`, `shapely`, `pyproj`, `scikit-image`, `scipy`, `numpy`, `pandas`)  

> **Prinsip Audit:** Tidak ada hasil atau metrik yang dikarang. Seluruh angka di laporan ini diverifikasi langsung dengan pembacaan file lokal, inspeksi visual terhadap seluruh 13 figur, serta skrip perhitungan ulang independen tanpa mengubah atau menimpa output pipeline yang sudah ada.

---

## Ringkasan Eksekutif

Secara keseluruhan, pekerjaan **Anggota 1 (Akuisisi & Preprocessing)** dan fondasi pemrosesan raster **Anggota 2 (Indeks, Segmentasi, Ekstraksi Luas, dan Integrasi ke Anggota 3)** **benar secara matematis dan konsisten piksel demi piksel (`diff = 0`)**. Keputusan teknis mempertahankan CRS `EPSG:32649`, memilih `MNDWI > 0` dibanding Otsu akibat ketidakseimbangan kelas (~80% perairan), dan memakai mask `water` untuk luas perubahan terbukti valid oleh verifikasi independen.

Namun, audit menemukan **3 kesalahan teknis/konsistensi (`FAIL`)** pada modul pengukuran transek dan visualisasinya, **3 item yang memerlukan validasi manusia (`NEEDS HUMAN VALIDATION`)** terkait status `DRAFT` file geospasial serta interpretasi nilai perubahan ekstrem, dan **2 hambatan eksternal (`BLOCKED`)** (data pasang surut/GEE dan label referensi manusia).

| Status | Jumlah |
|---|---:|
| **PASS** | 17 |
| **FAIL** | 3 |
| **NEEDS HUMAN VALIDATION** | 3 |
| **BLOCKED** | 2 |
| **Total Pemeriksaan** | **25** |

---

## Tahap 1 — Audit Dataset dan Preprocessing

### 1.1 Metadata Citra, Product ID, dan Tanggal Akuisisi
- **File yang diperiksa:** `documentation/metadata.csv`, `documentation/scene_candidates.csv`, `dataset/landsat_2016/landsat_2016_raw_SR_QA.tif`, `dataset/landsat_2026/landsat_2026_raw_SR_QA.tif`
- **Metode pemeriksaan:** Pembacaan metadata CSV, inspeksi tag GeoTIFF mentah dengan `rasterio`, serta pengecekan aturan pemilihan scene di `src/gee_acquisition.py` (`select_scenes`).
- **Hasil aktual:**
  - **2016:** Sensor `LANDSAT_8`, Product ID `LC08_L2SP_120065_20160904_20200906_02_T1` (tag scene ID `LC81200652016248LGN01`, STAC item `LC08_L2SP_120065_20160904_02_T1`), akuisisi `2016-09-04 02:48:19.5678260Z`, WRS `120/65`, Level `L2SP` `T1`, cloud scene `39.71%`, AOI bersih `99.98%`.
  - **2026:** Sensor `LANDSAT_8`, Product ID `LC08_L2SP_120065_20260831_20260911_02_T1` (tag scene ID `LC81200652026243LGN00`, STAC item `LC08_L2SP_120065_20260831_02_T1`), akuisisi `2026-08-31 02:47:56.5337250Z`, WRS `120/65`, Level `L2SP` `T1`, cloud scene `9.33%`, AOI bersih `97.39%`.
  - Kedua citra berasal dari sensor identik (Landsat 8 OLI), musim kemarau yang sama, selisih *day-of-year* hanya 5 hari (`248` vs `243`).
- **Bukti pengujian:** Tag `stac_item` dan `product_id` pada kedua file `*_raw_SR_QA.tif` cocok dengan baris pada `documentation/metadata.csv` dan `documentation/scene_candidates.csv` (49 kandidat).
- **Status:** `PASS`
- **Rekomendasi tindakan:** Tidak perlu akuisisi ulang. Perjelas pada dokumentasi bahwa perbedaan string `product_id` di tag GeoTIFF (`LC8...LGN01`) vs `metadata.csv` (`LC08_L2SP_...`) hanyalah format Scene ID lama vs Product ID resmi MTL untuk scene yang sama.

### 1.2 Ketersediaan Band SR_B2–SR_B7 dan Nilai DN Mentah
- **File yang diperiksa:** `dataset/landsat_2016/landsat_2016_raw_SR_QA.tif`, `dataset/landsat_2026/landsat_2026_raw_SR_QA.tif`, `src/stac_acquisition.py`
- **Metode pemeriksaan:** Inspeksi `count`, `dtypes`, `descriptions`, dan `nodata` GeoTIFF mentah dengan `rasterio`.
- **Hasil aktual:** Kedua file mentah bertipe `uint16`, `nodata = 0.0`, memiliki tepat 7 band dengan urutan deskripsi `('SR_B2', 'SR_B3', 'SR_B4', 'SR_B5', 'SR_B6', 'SR_B7', 'QA_PIXEL')`, menyimpan nilai DN asli sebelum scaling.
- **Bukti pengujian:** `s.dtypes == ('uint16',)*7`, `s.descriptions == ('SR_B2', 'SR_B3', 'SR_B4', 'SR_B5', 'SR_B6', 'SR_B7', 'QA_PIXEL')` pada kedua tahun.
- **Status:** `PASS`
- **Rekomendasi tindakan:** Pertahankan file mentah sebagai arsip *read-only*.

### 1.3 QA_PIXEL dan Bit Masking
- **File yang diperiksa:** `src/config.py`, `src/preprocessing.py`, `dataset/landsat_*_raw_SR_QA.tif`, `outputs/preprocessed/landsat_*_valid_mask.tif`, `outputs/metrics/preprocessing_stats.csv`
- **Metode pemeriksaan:** Dekode bit `QA_PIXEL` USGS Collection 2 Level-2 secara independen (bit 0 Fill, bit 1 Dilated Cloud, bit 2 Cirrus, bit 3 Cloud, bit 4 Cloud Shadow, bit 5 Snow, bit 6 Clear, bit 7 Water) di dalam poligon AOI (`n = 109.958` piksel), lalu dibandingkan dengan `valid_mask.tif`.
- **Hasil aktual:**
  - **2016 (dalam AOI):** `fill=0`, `dilated_cloud=0`, `cirrus=0`, `cloud=15`, `cloud_shadow=0`, `snow=0`, `clear=109.943`, `water=92.652`.
  - **2026 (dalam AOI):** `fill=0`, `dilated_cloud=1.486`, `cirrus=0`, `cloud=581`, `cloud_shadow=1.566`, `snow=0`, `clear=107.891`, `water=90.770`.
  - Bit masking di `src/preprocessing.py` (`QA_MASK_BITS = {0, 1, 2, 3, 4}`) sesuai spesifikasi USGS C2 L2.
- **Bukti pengujian:** Perhitungan ulang independen cocok persis dengan `outputs/metrics/preprocessing_stats.csv` (`masked_cloud=15` pada 2016; `masked_dilated_cloud=1486`, `masked_cloud=581`, `masked_cloud_shadow=1566` pada 2026) serta `vmask_diff = 0` terhadap `valid_mask.tif`.
- **Status:** `PASS`
- **Rekomendasi tindakan:** Tidak ada perbaikan kode.

### 1.4 Rumus Scaling Collection 2 Level-2 dan Penanganan Reflektansi Non-Fisik
- **File yang diperiksa:** `src/config.py`, `src/preprocessing.py`, `outputs/preprocessed/landsat_{2016,2026}_SR_masked_clipped.tif`, `outputs/metrics/preprocessing_stats.csv`
- **Metode pemeriksaan:** Menghitung ulang `SR = DN * 0.0000275 - 0.2` (`DN == 0 -> NaN`, `SR > 1.0 -> NaN`), lalu membandingkan seluruh array `float32` 6-band dengan file hasil preprocessing.
- **Hasil aktual:**
  - Rumus `SR_SCALE = 0.0000275`, `SR_OFFSET = -0.2` sesuai katalog resmi USGS/GEE C2 L2.
  - Piksel `DN == 0` dalam AOI: `3` piksel (2016), `1` piksel (2026). Piksel `SR > 1.0`: `39` piksel (2016), `7` piksel (2026).
  - Nilai sedikit negatif (umumnya `SR_B5` dan `SR_B4` di air gelap akibat koreksi atmosfer) dipertahankan (`66.119` piksel pada 2016; `58.659` piksel pada 2026) dan didokumentasikan.
- **Bukti pengujian:** Perbandingan piksel demi piksel terhadap `landsat_{2016,2026}_SR_masked_clipped.tif` menghasilkan `max_abs_sr_diff = 0.0` dan `prep_nan_diff = 0` untuk kedua tahun; statistik min/mean/max tiap band cocok dengan `preprocessing_stats.csv`.
- **Status:** `PASS`
- **Rekomendasi tindakan:** Tidak ada. (Catatan metodologis: nilai `SR_B5 < 0` memicu saturasi NDWI di `+1.0`, yang telah ditangani di Tahap 3).

### 1.5 Piksel Valid, NoData, serta Kesamaan Grid, Dimensi, Transformasi, dan CRS
- **File yang diperiksa:** `outputs/preprocessed/landsat_{2016,2026}_SR_masked_clipped.tif`, `outputs/preprocessed/landsat_{2016,2026}_valid_mask.tif`
- **Metode pemeriksaan:** Inspeksi `crs`, `res`, `shape`, `transform`, `bounds`, `nodata`, dan jumlah piksel valid antara 2016 dan 2026.
- **Hasil aktual:**
  - Kedua tahun identik sempurna: `CRS = EPSG:32649`, `shape = (6, 333, 333)`, `res = (30.0, 30.0)`, `transform = (30.0, 0.0, 438105.0, 0.0, -30.0, -758295.0)`, `bounds = (438105.0, -768285.0, 448095.0, -758295.0)`, `dtype = float32`, `nodata = nan`.
  - Piksel di dalam poligon AOI: `109.958` (dari `110.889` piksel grid; `931` piksel tepi berada di luar poligon AOI).
  - Piksel valid: `109.901 (99,95%)` pada 2016 dan `107.060 (97,36%)` pada 2026.
- **Bukti pengujian:** Verifikasi `rasterio` + `check_alignment()` mengonfirmasi keselarasan grid tanpa resampling.
- **Status:** `PASS`
- **Rekomendasi tindakan:** Tidak ada.

### 1.6 Autentikasi Google Earth Engine & Data Pasang Surut saat Akuisisi
- **File yang diperiksa:** `src/gee_acquisition.py`, `src/stac_acquisition.py`, `documentation/metadata.csv`, `documentation/execution_log.md`
- **Metode pemeriksaan:** Pemeriksaan status autentikasi GEE dan kolom `tide_condition` di `metadata.csv`.
- **Hasil aktual:**
  - Jalur STAC Planetary Computer sudah berhasil mengunduh salinan resmi produk USGS C2 L2, sehingga pipeline tidak terhenti; namun jalur verifikasi silang GEE (`src/gee_acquisition.py`) belum dijalankan karena belum ada kredensial GEE.
  - Data pasang surut untuk `2016-09-04 ~02:48 UTC` dan `2026-08-31 ~02:48 UTC` (`~09:48 WIB`) masih `BELUM DIKETAHUI`.
  - **Ketidaksesuaian dokumentasi kode kecil:** Docstring `src/gee_acquisition.py` baris 15 tertulis `EPSG:32749` (padahal kode memakai `C.TARGET_CRS = "EPSG:32649"`), dan docstring `src/stac_acquisition.py` baris 12 tertulis `UTM 49S` (padahal `EPSG:32649` adalah `UTM 49N`).
- **Bukti pengujian:** `documentation/metadata.csv` kolom `tide_condition` = `BELUM DIKETAHUI`; `execution_log.md` tahap 3 & 7 berstatus `BLOCKED`.
- **Status:** `BLOCKED`
- **Rekomendasi tindakan:** (1) Cari data elevasi pasang surut stasiun terdekat (BIG/Ina-Sealevel/Semarang) untuk `2016-09-04 02:48 UTC` dan `2026-08-31 02:48 UTC`; (2) Perbaiki typo docstring `EPSG:32749` -> `EPSG:32649` di `src/gee_acquisition.py` dan `UTM 49S` -> `UTM 49N` di `src/stac_acquisition.py`.

---

## Tahap 2 — Audit Geospasial

### 2.1 AOI `timbulsloko.geojson` dan Kesesuaian Lokasi Wilayah Timbulsloko, Demak
- **File yang diperiksa:** `aoi/timbulsloko.geojson`
- **Metode pemeriksaan:** Pembacaan geometri dengan `geopandas`, transformasi koordinat referensi Desa Timbulsloko (`110.5125° BT, -6.8989° LS`), dan perhitungan luas dalam meter persegi.
- **Hasil aktual:**
  - Bounding box `EPSG:4326`: `[110.44, -6.95]` hingga `[110.53, -6.86]`.
  - Luas terukur: `98,928 km²` (~10 × 10 km, memenuhi batas PRD `<= 20 × 20 km`).
  - Titik referensi Desa Timbulsloko (`110,5125° BT, -6,8989° LS` -> `446.142,98 m E; -762.600,16 m N` di `EPSG:32649`) terkonfirmasi berada di dalam poligon AOI (`contains == True`). Mencakup pesisir Timbulsloko, Bedono, Surodadi, dan sebagian Sayung.
  - Status pada properti GeoJSON masih tertulis `DRAFT - menunggu persetujuan kelompok/dosen`.
- **Bukti pengujian:** Hasil eksekusi `aoi_utm.contains(Point(tx, ty)) == True` dan `area = 98.928232 km²`.
- **Status:** `NEEDS HUMAN VALIDATION`
- **Rekomendasi tindakan:** Minta persetujuan resmi kelompok/dosen atas batas kotak AOI `110,44–110,53 BT; 6,95–6,86 LS`, lalu hapus label `DRAFT` setelah disetujui.

### 2.2 Vektor `baseline_offshore_DRAFT.geojson`, `zona_tanggul_tol_DRAFT.geojson`, dan Artefak Sisa `baseline.geojson`
- **File yang diperiksa:** `aoi/baseline_offshore_DRAFT.geojson`, `aoi/zona_tanggul_tol_DRAFT.geojson`, `outputs/shoreline/baseline.geojson`
- **Metode pemeriksaan:** Pemeriksaan CRS, koordinat, panjang, luas, posisi terhadap mask laut `2016/2026`, serta keterkaitan dengan `src/stage2.py`.
- **Hasil aktual:**
  - `baseline_offshore_DRAFT.geojson`: LineString `EPSG:32649` dari `(438200, -765000)` ke `(446000, -758300)`, panjang `10.282,51 m`, azimut `49,34°`. Titik awal, tengah, dan akhir seluruhnya berada pada `sea = 1` (laut terbuka) pada 2016 dan 2026.
  - `zona_tanggul_tol_DRAFT.geojson`: Poligon kotak `EPSG:32649` `[438105, -768300, 444600, -764900]`, luas `22,083 km²`. Batas timur berhenti di `x = 444600` (memotong ujung segmen tanggul yang tertutup awan) dan batas utara di `y = -764900` (~100 m di utara puncak lengkungan tol). Akibatnya, pulau sisa tahun 2016 di `y ≈ -764231..-764508` berada di luar kotak tol (memengaruhi T038, T039, T043 — lihat pemeriksaan 4.4).
  - **Temuan artefak sisa:** Terdapat file `outputs/shoreline/baseline.geojson` (`baseline_2016_smoothed`, panjang `12.149,5 m`) dari versi pipeline lama yang tidak lagi dihasilkan atau dipakai oleh `src/stage2.py`.
- **Bukti pengujian:** Inspeksi GeoJSON dan pembacaan `src/stage2.py` (hanya membaca `C.BASELINE_PATH` = `aoi/baseline_offshore_DRAFT.geojson`).
- **Status:** `NEEDS HUMAN VALIDATION`
- **Rekomendasi tindakan:** (1) Minta persetujuan tim/dosen terhadap geometri baseline dan poligon zona tanggul/tol (pertimbangkan apakah zona tol perlu mengikuti bentuk badan jalan/tanggul daripada kotak besar yang juga mencakup pulau 2016 atau laguna); (2) Hapus atau arsipkan `outputs/shoreline/baseline.geojson` agar tidak membingungkan.

### 2.3 Audit CRS `EPSG:32649` vs `EPSG:32749` dan Dampak Transformasi
- **File yang diperiksa:** `src/config.py`, `documentation/methodology.md`, `documentation/scene_candidates.csv`, seluruh raster & vektor.
- **Metode pemeriksaan:** Transformasi koordinat dan perbandingan metrik panjang serta luas antara `EPSG:32649` dan `EPSG:32749` menggunakan `pyproj` dan `geopandas`.
- **Hasil aktual:**
  - Seluruh 49 kandidat scene Landsat C2 L2 memiliki `native_epsg = 32649` (UTM Zona 49N, northing negatif di belahan selatan).
  - Transformasi `EPSG:32649 -> EPSG:32749` pada `(438105.0, -758295.0)` menghasilkan `(438105.000000, 9241705.000000)`: pergeseran murni `dx = 0,000000 m`, `dy = +10.000.000,000000 m`.
  - Luas AOI identik (`98,928232 km²` di kedua CRS); panjang baseline identik (`10.282,509 m` di kedua CRS).
  - Mempertahankan `EPSG:32649` menghindarkan resampling nilai piksel asli USGS.
- **Bukti pengujian:** Output `pyproj.Transformer` dan `geopandas.area / length` menunjukkan nol distorsi antara `32649` dan `32749`.
- **Status:** `PASS`
- **Rekomendasi tindakan:** Keputusan mempertahankan `EPSG:32649` valid secara matematis dan geospasial; tidak perlu mengubah CRS. Pastikan jika kelak menggabungkan layer eksternal ber-CRS `EPSG:32749` (mis. peta RBI/BIG), dilakukan reproyeksi eksplisit (translasi 10.000.000 m pada northing).

---

## Tahap 3 — Audit Indeks dan Segmentasi

### 3.1 Perhitungan NDWI, MNDWI, NoData, Pembagi Nol, dan Clamping `[-1, 1]`
- **File yang diperiksa:** `src/indices.py`, `outputs/indices/landsat_{2016,2026}_{NDWI,MNDWI}.tif`
- **Metode pemeriksaan:** Menghitung ulang secara independen `NDWI = (SR_B3 - SR_B5)/(SR_B3 + SR_B5)` dan `MNDWI = (SR_B3 - SR_B6)/(SR_B3 + SR_B6)` dari raster `SR_masked_clipped.tif`, memeriksa pembagi mendekati nol (`|den| < 1e-6`), kuantifikasi piksel terpotong `[-1, 1]`, dan selisih terhadap file output.
- **Hasil aktual:**
  - Jumlah piksel valid identik (`109.901` pada 2016; `107.060` pada 2026), `near_zero_den = 0`.
  - **Saturasi NDWI:** Akibat `SR_B5` (NIR) bernilai sedikit negatif di air gelap, sebanyak **65.981 piksel (60,04%)** pada 2016 dan **56.800 piksel (53,05%)** pada 2026 menghasilkan nilai mentah `> 1,0` dan ter-clamp ke `+1,0` oleh `np.clip(out, -1, 1)`.
  - **MNDWI jauh lebih bersih:** Piksel mentah `> 1,0` hanya **264 (0,24%)** pada 2016 dan **17 (0,02%)** pada 2026.
- **Bukti pengujian:** Perbandingan dengan `outputs/indices/*.tif` memberi `max_abs_diff = 0.0` dan `nan_diff = 0` untuk keempat file.
- **Status:** `PASS`
- **Rekomendasi tindakan:** Tidak ada perubahan kode. Penjelasan saturasi NDWI pada `documentation/methodology.md` §4 terbukti tepat.

### 3.2 Otsu Thresholding, Ambang `MNDWI > 0`, Morfologi, dan Kesepakatan NDWI vs MNDWI
- **File yang diperiksa:** `src/segmentation.py`, `outputs/masks/*.tif`, `outputs/metrics/segmentation_thresholds.csv`, `outputs/metrics/ndwi_vs_mndwi_agreement.csv`
- **Metode pemeriksaan:** Menghitung ulang `threshold_otsu(v, nbins=256)`, operasi morfologi `opening + closing` kernel `3×3` dengan padding `edge`, `remove_small_objects(max_size=9)`, `remove_small_holes(max_size=9)`, komponen terbesar `sea_mask` (8-connectivity), serta memeriksa silang terhadap bit `water` (bit 7) pada `QA_PIXEL`.
- **Hasil aktual:**
  - Otsu MNDWI = `0,2695` (2016) dan `0,3164` (2026); Otsu NDWI = `0,4102` (2016) dan `0,4180` (2026). Karena ~80% AOI berupa air, ambang Otsu MNDWI bergeser masuk ke dalam mode air sehingga plume sedimen/air keruh di laut terbuka terklasifikasi salah sebagai daratan (terlihat jelas pada `04_mask_MNDWI_otsu.png`).
  - Kesepakatan `MNDWI > 0` dengan `NDWI > 0`: `94,91%` (2016) dan `96,13%` (2026) — sesuai `ndwi_vs_mndwi_agreement.csv`.
  - Pemeriksaan silang independen terhadap flag `water` bawaan USGS `QA_PIXEL` (bit 7) menunjukkan kesepakatan **94,46%** (2016) dan **95,59%** (2026) dengan `MNDWI > 0`.
- **Bukti pengujian:** Seluruh 16 GeoTIFF mask (`{2016,2026} × {NDWI,MNDWI} × {otsu,zero} × {water,sea}`) identik `diff = 0` piksel dengan perhitungan ulang independen.
- **Status:** `PASS`
- **Rekomendasi tindakan:** Pemilihan `MNDWI > 0` sebagai metode segmentasi utama sangat kuat dan tervalidasi.

### 3.3 Verifikasi Klaim `histogram_valley` terhadap Implementasi Kode dan Distribusi
- **File yang diperiksa:** `src/stage2.py` (baris 19–34), `documentation/methodology.md` (§4), `outputs/metrics/segmentation_thresholds.csv`
- **Metode pemeriksaan:** Inspeksi fungsi `histogram_valley(index, bins=200)` dan pencetakan nilai frekuensi histogram terhaluskan bin demi bin pada rentang `[-0,10, +0,30]`.
- **Hasil aktual:**
  - Implementasi `histogram_valley` mencari indeks minimum pada histogram terhaluskan (boxcar 9-bin, `np.convolve(..., mode="same")`) di antara `argmax(c < 0)` dan `argmax(c > 0)`.
  - Nilai terukur persis: MNDWI `0,165` (2016) dan `0,025` (2026); NDWI `0,235` (2016) dan `0,165` (2026).
  - Pada MNDWI 2016, lantai lembah pada rentang `[-0,035 .. +0,185]` memang lebar dan datar (`161,8 – 167,9` piksel/bin, selisih `2.738` piksel atau `2,49%` antara ambang `0,0` dan `0,165`). Pada MNDWI 2026, lembah `0,025` (`138,3` piksel/bin) sangat berdekatan dengan `0,0` (`142,0` piksel/bin, selisih hanya `337` piksel atau `0,31%`).
  - **Catatan minor implementasi:** (a) Komentar `stage2.py` baris 21 menyebut *"Ambang 0 berada di lembah histogram (lihat histogram_valley)"* — penjelasannya di `methodology.md` §4 (*lembah lebar dan datar, lembah otomatis 0,165 & 0,025*) lebih akurat daripada komentar di `stage2.py`; (b) Untuk NDWI, `mode="same"` dengan *zero-padding* menggeser puncak artifisial `+0,995` menjadi `0,955`, namun tidak mengubah nilai minimum lembah.
- **Bukti pengujian:** Nilai `histogram_valley` independen identik 100% dengan `segmentation_thresholds.csv` (`0.235, 0.165, 0.165, 0.025`).
- **Status:** `PASS`
- **Rekomendasi tindakan:** Perhalus kalimat komentar di `src/stage2.py` baris 20–21 agar konsisten dengan `methodology.md` §4 (bahwa `0.0` berada pada lantai lembah yang lebar/datar, sedangkan titik minimum numerik berada di `0,165` pada 2016 dan `0,025` pada 2026).

---

## Tahap 4 — Audit Garis Pantai dan Perubahan

### 4.1 Geometri dan Panjang Garis Pantai (`shoreline_2016.geojson`, `shoreline_2026.geojson`)
- **File yang diperiksa:** `src/shoreline.py`, `outputs/shoreline/shoreline_2016.geojson`, `outputs/shoreline/shoreline_2026.geojson`
- **Metode pemeriksaan:** Validasi topologi Shapely (`is_valid`), CRS, jumlah segmen, total panjang, jumlah kurva tertutup vs terbuka, serta pemeriksaan pemotongan di dekat tepi NoData.
- **Hasil aktual:**
  - `shoreline_2016.geojson`: `33` segmen (`26` loop tertutup di pulau/pematang lepas pantai + `7` garis terbuka), total panjang `72.554,81 m` (penjumlahan kolom `length_m` terbulatkan: `72.554,7 m`), seluruh geometri valid, `EPSG:32649`, panjang min `409,7 m`, maks `20.810,1 m`.
  - `shoreline_2026.geojson`: `29` segmen (`1` loop tertutup + `28` garis terbuka), total panjang `35.223,40 m`, seluruh geometri valid, `EPSG:32649`, panjang min `307,3 m`, maks `3.586,4 m`.
  - Penurunan panjang total dari `72,6 km` ke `35,2 km` nyata secara fisik karena badan tanggul laut/tol menutup puluhan lekukan tambak terfragmentasi tahun 2016 (dan sebagian garis 2026 terputus oleh awan).
- **Bukti pengujian:** Pemeriksaan `geopandas` dan kesesuaian terhadap `stage2_summary.json`.
- **Status:** `PASS`
- **Rekomendasi tindakan:** Tidak ada kesalahan geometri pada file GeoJSON. Catatan efek pemotongan segmen `< 300 m` dan dilasi NoData dibahas pada pemeriksaan 4.3.

### 4.2 Geometri Baseline dan Pembuatan Transek
- **File yang diperiksa:** `src/measurement.py` (`build_transects`), `outputs/shoreline/transects_2016_2026.geojson`
- **Metode pemeriksaan:** Verifikasi jarak antar-transek, vektor arah darat (`landward = [t[1], -t[0]]`), panjang transek `7.000 m`, dan ortogonalitas terhadap baseline `10.282,51 m`.
- **Hasil aktual:** Terbentuk `103` transek berjarak `100 m` (`transect_id` `0..102`) mengarah tegak lurus ke tenggara (`lx = 0,6516, ly = -0,7586`, azimut `139,34°`).
- **Bukti pengujian:** Pembangunan ulang transek independen identik dengan `transects_2016_2026.geojson`.
- **Status:** `PASS`
- **Rekomendasi tindakan:** Tidak ada kesalahan geometri transek (dengan catatan baseline masih berstatus `DRAFT`).

### 4.3 Titik Perpotongan Garis Pantai dengan Transek dan Perhitungan NSM
- **File yang diperiksa:** `src/measurement.py` (`first_land_distance`), `outputs/metrics/transect_distances_2016_2026.csv`, `outputs/shoreline/shoreline_{2016,2026}.geojson`
- **Metode pemeriksaan:** (1) Rekomputasi `first_land_distance` pada raster `sea`; (2) Perbandingan silang terhadap perpotongan geometris langsung antara garis transek dan vektor `shoreline_2016.geojson` / `shoreline_2026.geojson`.
- **Hasil aktual:**
  - Rekomputasi `first_land_distance` cocok `max_abs_diff = 0.0` dengan `transect_distances_2016_2026.csv`.
  - **KESALAHAN TEKNIS / KETIDAKKONSISTENAN METODE DITEMUKAN:** `first_land_distance` **tidak memotong vektor garis pantai (`shoreline_*.geojson`)**, melainkan menelusuri raster `sea_class` per `5 m` hingga piksel `0` (daratan) pertama. Karena `shoreline.py` membuang segmen `< 300 m` dan mendilasi area NoData 1 piksel, sedangkan `first_land_distance` tetap berhenti pada pulau kecil (`>= 10` piksel namun keliling `< 300 m`) dan piksel yang menempel NoData, terdapat **13 transek dengan selisih > 50 m** antara jarak yang dilaporkan CSV dengan perpotongan vektor `shoreline_*.geojson`:
    - **T011 (2016):** `dist = 2.985 m` vs perpotongan vektor `4.247,1 m` (selisih **1.262 m** — disebabkan pulau/pematang kecil `4×5` piksel di `(440979, -766548)` yang dibuang di `shoreline_2016.geojson`!).
    - **T052 (2026):** `dist = 5.875 m` vs vektor `6.780,2 m` (selisih **905 m**).
    - **T076 (2026):** `dist = 2.150 m` vs vektor `2.793,0 m` (selisih **643 m**).
    - **T050 & T051 (2026):** selisih **393 m** dan **473 m**.
    - **T016 & T068 (2026):** raster `first_land_distance` terukur (`2.700 m` dan `3.265 m`), tetapi perpotongan dengan `shoreline_2026.geojson` kosong (`NaN`) karena kontur terpotong oleh dilasi NoData di sebelah piksel darat.
  - Selain itu, `first_land_distance` memberi resolusi tepi piksel (`step = 5 m`) alih-alih kontur iso-0.5 sub-piksel.
- **Bukti pengujian:** Skrip audit `audit_stage4_6.py` dan inspeksi patch `7×7` T016 serta `9×9` T011 di `audit_details.py`.
- **Status:** `FAIL`
- **Rekomendasi tindakan:** Samakan definisi garis pantai antara ekstraksi vektor dan pengukuran transek: (a) Jika standar DSAS vektor yang dipilih, hitung perpotongan transek langsung terhadap `shoreline_{2016,2026}.geojson` (dan tangani pemutusan NoData/pulau kecil secara konsisten); atau (b) Jika metode *first-land-pixel* pada raster `sea` dipertahankan, turunkan ambang `MIN_LINE_LENGTH_M` / sesuaikan pemfilteran di `shoreline.py` agar setiap titik *hit* transek pada `05_shoreline_2016_2026.png` benar-benar berada pada garis pantai vektor, serta dokumentasikan perbedaannya.

### 4.4 Pemisahan Zona Pesisir Alami dan Tanggul/Tol pada Transek
- **File yang diperiksa:** `src/measurement.py` (baris 72–77), `outputs/metrics/transect_distances_2016_2026.csv`, `outputs/metrics/stage2_summary.json`
- **Metode pemeriksaan:** Audit logika penentuan kolom `zone` untuk seluruh 103 transek.
- **Hasil aktual:**
  - **KESALAHAN TEKNIS (BUG) DITEMUKAN:** Pada `measurement.py` baris 72–77, `zone` diisi default `"pesisir_alami"` apabila `d1` (`dist_baseline_2026_m`) bernilai `NaN` (`if zones is not None and np.isfinite(d1)`). Akibatnya, **Transek 29 (`transect_id = 29`)** — yang terletak tepat di tengah zona tanggul/tol antara T028 dan T030 dan gagal terukur pada 2026 akibat awan — masuk ke kelompok **`pesisir_alami`** (`n_transects: 60` seharusnya `59`), sehingga memicu inkonsistensi dengan visualisasi Figure 07 (yang mengarsir T000–T043 termasuk T029 sebagai zona tol).
  - **Anomali konseptual T038, T039, T043 (`-750 m`, `-830 m`, `-1.470 m` di dalam `tanggul_laut_tol`):** Karena pengecekan zona hanya melihat posisi `d1` (2026), ketiga transek ini diklasifikasikan sebagai `tanggul_laut_tol`, padahal nilai negatifnya terjadi karena **pada 2016 terdapat pulau/tanggul tambak di lepas pantai (`y ≈ -764.231..-764.508`, di luar kotak tol)** yang hilang pada 2026, sementara garis pantai 2026 berada di badan tol lebih ke darat (`y ≈ -765.077..-765.346`).
- **Bukti pengujian:** Tabel `transect_distances_2016_2026.csv` baris T027–T031 dan inspeksi koordinat `h16`/`h26` untuk T038, T039, T043.
- **Status:** `FAIL`
- **Rekomendasi tindakan:** Perbaiki logika `zone` di `src/measurement.py` agar transek yang melintasi atau berujung di zona tol (termasuk yang terblokir awan seperti T029) tidak jatuh ke `pesisir_alami`, serta tambahkan flag khusus jika titik 2016 berada di pulau lepas pantai di luar badan tol (T038, T039, T043).

### 4.5 Perhitungan Luas Perubahan, Investigasi Nilai Ekstrem, dan Interpretasi Non-Abrasi
- **File yang diperiksa:** `src/measurement.py` (`area_change`), `outputs/metrics/area_change_2016_2026.csv`, `outputs/masks/change_2016_2026_MNDWI_{water,sea}.tif`, `documentation/methodology.md` (§6)
- **Metode pemeriksaan:** Penghitungan ulang piksel perubahan pada mask `water` dan `sea`, pemecahan luas perubahan berdasarkan di dalam vs di luar `zona_tanggul_tol_DRAFT.geojson`, dan pemeriksaan nilai reflektansi `SR_B3–SR_B6` serta `MNDWI` pada lokasi perubahan ekstrem (`T048–T055` dan `T087–T095`).
- **Hasil aktual:**
  - Angka `area_change_2016_2026.csv` terverifikasi tepat (area valid `9.630,45 ha`):
    - Mask `water`: `stable_land = 886,77 ha`, `stable_water = 8.178,30 ha`, `land_to_water = 195,66 ha`, `water_to_land = 369,72 ha`, `net = +174,06 ha`.
    - Mask `sea`: `water_to_land = 1.087,83 ha` (terinflasi oleh ~866 ha laguna/tambak yang terkurung di belakang tanggul tol sehingga terputus dari komponen laut terbuka; keputusan `methodology.md` memakai mask `water` untuk luas sudah tepat).
  - **Temuan pemisahan luas per zona (belum ada di `area_change_2016_2026.csv`):** Perhitungan independen pada mask `water` menunjukkan:
    - Di dalam `zona_tanggul_tol_DRAFT`: `land->water = 16,56 ha`, `water->land = 227,07 ha` (**61,4%** dari seluruh penambahan daratan!).
    - Di luar zona tol (`pesisir_alami`): `land->water = 179,10 ha` (**91,5%** dari seluruh kehilangan daratan!), `water->land = 142,65 ha` (selisih bersih **−36,45 ha**).
  - **Investigasi nilai transek ekstrem:**
    - **Kemunduran ekstrem T048–T055 (`-2.685` s/d `-3.835 m`):** Bukan error geometri. Di `(443670, -763848)` nilai spektral berubah dari daratan bervegetasi pada 2016 (`NIR=0,206, MNDWI=-0,096`) menjadi air terbuka pada 2026 (`NIR=-0,001, MNDWI=0,740`). Hilangnya pulau sisa tersebut memindahkan titik *hit* pertama transek ke daratan utama di belakang perairan/tambak.
    - **Kemajuan ekstrem T087–T095 & T100–T102 (`+490` s/d `+1.505 m` di `pesisir_alami` timur laut):** Bukan error geometri. Di `(445960, -760068)` dan `(446065, -760037)` muncul pematang/lumpur/mangrove di atas ambang air pada 2026 (`MNDWI` bergeser dari `0,385–0,765` menjadi `-0,046 s/d -0,102`), mencegat transek 1–1,5 km di depan garis pantai 2016. Kemungkinan melibatkan rehabilitasi mangrove/pematang tambak, sedimentasi, atau beda pasang surut.
  - `methodology.md` §6 sudah membedakan abrasi dari *land subsidence*, rob, tambak, dan tanggul tol, namun **belum menjelaskan lonjakan `+1.505 m` di timur laut (`T089–T092`)** dan **belum menyajikan tabel luas perubahan per zona**.
- **Bukti pengujian:** Hasil `audit_stage4_6.py` dan `audit_points.py`.
- **Status:** `NEEDS HUMAN VALIDATION`
- **Rekomendasi tindakan:** (1) Tambahkan pemecahan luas `area_change` per zona (`pesisir_alami` vs `zona_tanggul_tol`) ke `stage2.py`; (2) Tim/dosen menyepakati apakah pulau lepas pantai yang hilang (`T048–T055`) dan punggungan lumpur/mangrove baru (`T087–T095`) dihitung dalam statistik NSM utama atau dipisahkan sebagai pulau/pematang lepas pantai; (3) Tambahkan penjelasan atas `T089–T092` dan validasi pasang surut pada `methodology.md`.

---

## Tahap 5 — Audit Visualisasi (13 Figur pada `outputs/figures/`)

### 5.1 Figur RGB, Indeks Air, dan Histogram (`01_rgb_2016_2026.png`, `02_ndwi_mndwi.png`, `03_histogram_otsu.png`)
- **File yang diperiksa:** `outputs/figures/01_rgb_2016_2026.png`, `02_ndwi_mndwi.png`, `03_histogram_otsu.png`, `src/figures.py`
- **Metode pemeriksaan:** Inspeksi visual langsung terhadap ketiga file PNG dan pencocokan terhadap raster serta `segmentation_thresholds.csv`.
- **Hasil aktual:**
  - `01_rgb_2016_2026.png`: Komposit RGB B4/B3/B2 tajam, NoData putih konsisten dengan masker awan/bayangan 2026 dan titik non-fisik 2016, sumbu Easting/Northing dalam meter, atribusi USGS tercantum.
  - `02_ndwi_mndwi.png`: Grid 2×2 rapi tanpa tumpang tindih label/colorbar, skala `[-1, 1]` seragam, memperlihatkan saturasi NDWI biru tua (+1) di laut vs gradasi kekeruhan pada MNDWI.
  - `03_histogram_otsu.png`: Menampilkan lonjakan NDWI di `+1,0` dan kurva bimodal MNDWI, lengkap dengan garis vertikal Otsu (`0,410 / 0,418` dan `0,270 / 0,316`) serta garis hitam `Ambang tetap = 0.0` yang tepat sesuai angka tabel.
- **Bukti pengujian:** Pembacaan visual langsung ke-3 gambar dan pencocokan angka dengan `segmentation_thresholds.csv`.
- **Status:** `PASS`
- **Rekomendasi tindakan:** Tidak ada.

### 5.2 Figur Mask Segmentasi dan Evaluasi Sebelum/Sesudah (`04_mask_*.png` dan `04b_before_after_ndwi_mndwi.png`)
- **File yang diperiksa:** `outputs/figures/04_mask_MNDWI_zero.png`, `04_mask_MNDWI_otsu.png`, `04_mask_NDWI_zero.png`, `04_mask_NDWI_otsu.png`, `04b_before_after_ndwi_mndwi.png`
- **Metode pemeriksaan:** Inspeksi visual langsung 5 file PNG dan perbandingan dengan `01_rgb_2016_2026.png` serta GeoTIFF mask.
- **Hasil aktual:** Seluruh 5 figur sesuai dengan data raster GeoTIFF masing-masing. `04_mask_MNDWI_otsu.png` dan `04b_before_after_ndwi_mndwi.png` membuktikan secara visual kegagalan Otsu pada MNDWI 2026 (plume perairan barat laut terklasifikasi sebagai dua blok besar daratan), sedangkan `MNDWI > 0` memisahkan daratan, tambak, tanggul tol 2026, dan laut dengan bersih. Legenda, satuan, CRS, dan atribusi lengkap.
- **Bukti pengujian:** Pembacaan visual langsung ke-5 gambar.
- **Status:** `PASS`
- **Rekomendasi tindakan:** Tidak ada.

### 5.3 Figur Garis Pantai, Peta Perubahan, dan Grafik Ringkasan (`05_shoreline_2016_2026.png`, `06_change_map_water.png`, `06_change_map_sea.png`, `08_summary_charts_2016_2026.png`)
- **File yang diperiksa:** `outputs/figures/05_shoreline_2016_2026.png`, `06_change_map_water.png`, `06_change_map_sea.png`, `08_summary_charts_2016_2026.png`
- **Metode pemeriksaan:** Inspeksi visual langsung dan verifikasi silang angka pada grafik terhadap `area_change_2016_2026.csv` dan `stage2_summary.json`.
- **Hasil aktual:**
  - `05_shoreline_2016_2026.png`: Posisi baseline (cyan), zona tol (oranye putus-putus), garis pantai 2016 (kuning), 2026 (merah), transek (putih), dan titik *hit* terluar tergambar sesuai data vektor/CSV (sekaligus menyingkap ketidakkonsistenan data pada pemeriksaan 4.3 di mana beberapa titik *hit* terletak pada pulau `< 300 m` atau tepi NoData yang tidak memiliki garis vektor).
  - `06_change_map_water.png` & `06_change_map_sea.png`: Warna tidak menyesatkan; kontras antara mask `water` vs `sea` memperlihatkan bahwa area hijau luas di belakang tanggul pada `06_change_map_sea.png` adalah laguna terkurung.
  - `08_summary_charts_2016_2026.png`: Angka bar chart (`886.8 ha`, `8,178.3 ha`, `195.7 ha`, `369.7 ha`, valid `9,630.5 ha`) dan boxplot (`n=42, med=-15 m, mean=-276 m`; `n=43, med=+1570 m, mean=+1244 m`) cocok persis dengan `area_change_2016_2026.csv` dan `stage2_summary.json` (tunduk pada catatan T029 di pemeriksaan 4.4).
- **Bukti pengujian:** Pembacaan visual langsung ke-4 gambar dan pencocokan numerik dengan JSON/CSV.
- **Status:** `PASS`
- **Rekomendasi tindakan:** Setelah `4.3` dan `4.4` diperbaiki, jalankan ulang `src/figures.py` agar `05_shoreline_2016_2026.png` dan `08_summary_charts_2016_2026.png` ikut terbarui.

### 5.4 Figur Grafik Pergeseran Per Transek (`07_transect_distance_2016_2026.png`)
- **File yang diperiksa:** `outputs/figures/07_transect_distance_2016_2026.png`, `src/figures.py` (baris 147–164), `outputs/metrics/transect_distances_2016_2026.csv`
- **Metode pemeriksaan:** Inspeksi visual dan audit kode `fig_transects()` terhadap tabel jarak transek.
- **Hasil aktual:** **KETIDAKSESUAIAN DATA VS VISUAL (`FAIL`):** Baris `ax.axvspan(df.transect_id[tol].min() - 0.5, df.transect_id[tol].max() + 0.5, ...)` mengarsir seluruh rentang `0..43` sebagai `"garis pantai 2026 di zona tanggul/tol (antropogenik)"`, yang secara visual mengikutsertakan **Transek 29**, padahal dalam `transect_distances_2016_2026.csv` dan `stage2_summary.json`, Transek 29 tercatat sebagai `pesisir_alami`! Selain itu, legenda bar merah dan hijau hanya tercantum di judul, dan nilai `NaN` diplot dengan tinggi `0` sehingga tampak identik dengan transek bernilai `0.0 m` (mis. T079, T097) jika tidak memperhatikan celah antar batang.
- **Bukti pengujian:** Perbandingan `07_transect_distance_2016_2026.png` (arsiran oranye penuh di indeks 29) vs `transect_distances_2016_2026.csv` baris 31 (`zone = pesisir_alami`).
- **Status:** `FAIL`
- **Rekomendasi tindakan:** Perbaiki penetapan zona pada T029 di `src/measurement.py` (pemeriksaan 4.4) dan pada `fig_transects()` warnai arsiran per transek (atau segmen kontigu `zone == "tanggul_laut_tol"`), serta tandai transek `NaN` secara berbeda (mis. tidak digambar bar-nya alih-alih `fillna(0)`).

---

## Tahap 6 — Audit Integrasi Anggota 3

### 6.1 Feature Stack 2016 dan 2026 (8 Fitur, Grid, dan NoData)
- **File yang diperiksa:** `src/classification.py` (`feature_stack`, `FEATURES`), `outputs/preprocessed/*`, `outputs/indices/*`
- **Metode pemeriksaan:** Memanggil `CL.feature_stack(2016)` dan `CL.feature_stack(2026)` serta memverifikasi `shape`, `dtype`, urutan band, dan keseragaman posisi `NaN` pada ke-8 kanal.
- **Hasil aktual:**
  - Kedua tahun menghasilkan tensor `(8, 333, 333)` bertipe `float32` dengan urutan tepat `['SR_B2', 'SR_B3', 'SR_B4', 'SR_B5', 'SR_B6', 'SR_B7', 'NDWI', 'MNDWI']`.
  - Piksel valid identik di seluruh 8 kanal (`same_NaN_across_8_bands = True`): `109.901` piksel pada 2016 dan `107.060` piksel pada 2026.
- **Bukti pengujian:** Hasil eksekusi langsung `audit_stage4_6.py`.
- **Status:** `PASS`
- **Rekomendasi tindakan:** Tidak ada. Feature stack siap dipakai Anggota 3.

### 6.2 Template `reference_points.csv`, GeoJSON Template, dan Lembar Bantu Labeling
- **File yang diperiksa:** `dataset/labels/reference_points.csv`, `dataset/labels/reference_points_TEMPLATE.geojson`, `dataset/labels/labeling_sheet_{2016,2026}.png`, `documentation/labeling_guide.md`
- **Metode pemeriksaan:** Validasi isi CSV, ekstraksi fitur pada ke-200 titik untuk 2016 & 2026, pemeriksaan blok spasial 1 km, serta inspeksi visual kedua lembar bantu PNG.
- **Hasil aktual:**
  - Berisi `200` titik kandidat (`140 acak` + `60 pesisir`), seluruh kolom `label_2016`, `label_2026`, `labeler`, `confidence`, `notes` masih kosong (`0/200` terisi).
  - Seluruh **200/200 titik** jatuh pada piksel valid (semua 8 fitur bernilai finite) baik pada tahun 2016 maupun 2026, tersebar di **85 blok spasial 1 km** yang berbeda.
  - Kedua lembar bantu `labeling_sheet_2016.png` dan `labeling_sheet_2026.png` menampilkan komposit RGB dan False Color SWIR1-NIR-Red dengan nomor titik terbaca jelas tanpa menyertakan bocoran mask MNDWI.
- **Bukti pengujian:** Hasil `audit_stage4_6.py` (`points with all 8 finite features in 2016: 200/200`, `2026: 200/200`, `n_unique_blocks = 85`) dan inspeksi visual kedua PNG.
- **Status:** `PASS`
- **Rekomendasi tindakan:** Jika AOI `timbulsloko.geojson` berubah saat validasi tim/dosen, generate ulang template sebelum pelabelan; jika AOI disetujui apa adanya, template siap diisi.

### 6.3 Kesiapan Pipeline Random Forest dan Verifikasi Tidak Ada Label/Metrik Palsu
- **File yang diperiksa:** `src/classification.py`, `notebooks/03_random_forest_training.ipynb`, `tests/smoke_test.py`, `outputs/classification/`, `outputs/model/`
- **Metode pemeriksaan:** Inspeksi isi folder `outputs/classification/` dan `outputs/model/`, pembacaan output tersimpan di `notebooks/03_random_forest_training.ipynb`, serta eksekusi `python tests/smoke_test.py`.
- **Hasil aktual:**
  - Tidak ada file model palsu maupun metrik evaluasi sintetis di `outputs/classification/`, `outputs/model/`, maupun `outputs/metrics/`.
  - Notebook 03 berhenti dengan status `"BLOCKED"` yang jujur.
  - `tests/smoke_test.py` lulus seluruhnya (`OK scaling & QA bit`, `OK normalized difference`, `OK segmentasi & area change 22.5 ha`, `OK RF pipeline berjalan (TEST ONLY, n_train=258, n_test=142)`), dan output uji sintetis hanya ditulis ke direktori sementara sistem (`AppData/Local/Temp`).
  - **Catatan penyempurnaan kecil untuk Anggota 3 (`src/classification.py`):** (a) `check_labels` menggunakan `.all()` pada kolom `labeler` kosong (hanya menolak jika *semua* baris kosong, bukan jika ada baris berlabel yang `labeler`-nya kosong); (b) `train_and_evaluate` menggabungkan sampel 2016 & 2026 menjadi satu set uji tanpa melaporkan metrik per tahun secara terpisah.
- **Bukti pengujian:** Folder `outputs/classification` dan `outputs/model` kosong (`[]`); eksekusi `tests/smoke_test.py` exit code `0`.
- **Status:** `PASS`
- **Rekomendasi tindakan:** Pertimbangkan memperketat validasi `labeler` per baris berlabel dan menambahkan rincian metrik per tahun (2016 dan 2026) pada `src/classification.py`.

### 6.4 Pelabelan Referensi Manusia dan Training/Evaluasi Random Forest
- **File yang diperiksa:** `dataset/labels/reference_points.csv`
- **Metode pemeriksaan:** Pengecekan fungsi `CL.check_labels()`.
- **Hasil aktual:** `0` label terisi (syarat minimum `MIN_LABELS = 100`, target PRD `100–200` titik/poligon berlabel visual manusia), kolom `labeler` kosong.
- **Bukti pengujian:** Output `notebooks/03_random_forest_training.ipynb` sel 4: `status: "BLOCKED"`.
- **Status:** `BLOCKED`
- **Rekomendasi tindakan:** Anggota 3 bersama tim melakukan pelabelan manual pada `dataset/labels/reference_points.csv` mengikuti `documentation/labeling_guide.md`, dengan pemeriksaan silang ~20% titik oleh anggota lain, sebelum menjalankan `python -m src.classification train`.

---

## Ringkasan Akhir dan Keputusan

### 1. Ringkasan Jumlah Status
- **PASS:** 17 pemeriksaan
- **FAIL:** 3 pemeriksaan (`4.3`, `4.4`, `5.4`)
- **NEEDS HUMAN VALIDATION:** 3 pemeriksaan (`2.1`, `2.2`, `4.5`)
- **BLOCKED:** 2 pemeriksaan (`1.6`, `6.4`)

### 2. Daftar Kesalahan yang Wajib Diperbaiki (`FAIL` + Bug Kecil Terkait)
1. **Ketidakkonsistenan Pengukuran Transek vs Vektor Garis Pantai (`src/measurement.py` & `src/shoreline.py`):** Menyamakan definisi garis pantai antara ekstraksi vektor (`shoreline_*.geojson`) dan pengukuran jarak transek (`first_land_distance`) agar tidak terjadi selisih hingga `1.262 m` (T011) dan `905 m` (T052) atau titik *hit* tanpa garis vektor (T016, T068).
2. **Bug Klasifikasi Zona pada Transek NoData (`src/measurement.py` baris 72–77):** Mengubah logika penetapan `zone` agar transek yang berada di zona tanggul/tol tetapi terkena awan (`T029`) tidak otomatis masuk ke `pesisir_alami`, serta menangani kasus `T038, T039, T043` di mana titik 2016 memotong pulau lepas pantai di luar zona tol.
3. **Ketidaksesuaian Visual Zona pada `07_transect_distance_2016_2026.png` (`src/figures.py` `fig_transects`):** Memperbaiki shading zona tol agar tidak mengarsir T029 sebagai zona tol ketika data CSV menyebutnya alami, serta membedakan batang `NaN` (tidak terukur) dari `0 m`.
4. **Perbaikan Minor Dokumentasi & Pembersihan Artefak (non-kritis):**
   - Perbaiki typo docstring `EPSG:32749` -> `EPSG:32649` di `src/gee_acquisition.py` baris 15 dan `UTM 49S` -> `UTM 49N` di `src/stac_acquisition.py` baris 12.
   - Perhalus komentar `histogram_valley` di `src/stage2.py` baris 20–21 agar sesuai dengan `documentation/methodology.md` §4.
   - Hapus/arsipkan file sisa `outputs/shoreline/baseline.geojson` yang tidak lagi dipakai pipeline.
   - Tambahkan rincian luas perubahan (`area_change_2016_2026.csv`) per zona (`pesisir_alami` vs `zona_tanggul_tol`) agar kehilangan daratan alami (`-36,45 ha` bersih) tidak tertutup penambahan daratan konstruksi tol (`+227,07 ha`).

### 3. Daftar Keputusan yang Harus Disetujui Tim / Dosen
1. **Finalisasi AOI `aoi/timbulsloko.geojson` (`DRAFT`):** Menyetujui kotak 10×10 km `110,44–110,53 BT; 6,95–6,86 LS` atau merevisinya ke batas desa/wilayah studi spesifik.
2. **Finalisasi `aoi/baseline_offshore_DRAFT.geojson` dan `aoi/zona_tanggul_tol_DRAFT.geojson` (`DRAFT`):** Menyetujui garis baseline lepas pantai dan batas poligon tanggul/tol (termasuk keputusan apakah zona tol mengikuti bentuk koridor badan jalan/tanggul daripada kotak besar).
3. **Kebijakan Transek Terhadap Pulau/Pematang Lepas Pantai (`T048–T055` dan `T087–T095`):** Memutuskan apakah lompatan transek akibat hilangnya pulau sisa (`-2,7 s/d -3,8 km`) dan munculnya punggungan lumpur/mangrove baru (`+0,49 s/d +1,51 km`) dimasukkan langsung dalam statistik NSM utama atau dilaporkan terpisah dari garis pantai daratan utama.
4. **Penetapan Aturan Metode Transek:** Memilih apakah NSM resmi diukur terhadap **vektor `shoreline_*.geojson`** (standar DSAS) atau **piksel daratan pertama raster `sea`** (dengan penyesuaian filter segmen di `shoreline.py`).
5. **Ketersediaan Data Pasang Surut / Verifikasi GEE:** Menentukan apakah data pasang surut BIG/Ina-Sealevel untuk `2016-09-04` dan `2026-08-31` (~`02:48 UTC`) tersedia atau dicatat secara eksplisit sebagai keterbatasan penelitian.

### 4. Daftar Pekerjaan yang Sudah Benar dan Tidak Perlu Diulang
- **Akuisisi dan Verifikasi Scene (`src/stac_acquisition.py`, `documentation/metadata.csv`, `documentation/scene_candidates.csv`):** Tidak perlu diulang. Kedua scene Landsat 8 C2 L2 T1 valid, bebas dari pemalsuan, dan berasal dari sumber resmi.
- **Preprocessing (`src/preprocessing.py`, `outputs/preprocessed/*`, `outputs/metrics/preprocessing_stats.csv`):** Tidak perlu diulang. Bit masking QA_PIXEL, scaling `0.0000275 * DN - 0.2`, clipping, penanganan `SR > 1` / negatif, serta keselarasan grid `EPSG:32649` `333×333` terverifikasi `diff = 0.0`.
- **Keputusan CRS `EPSG:32649`:** Tidak perlu diubah/direproyeksi.
- **Perhitungan Indeks & Segmentasi (`src/indices.py`, `src/segmentation.py`, `outputs/indices/*`, `outputs/masks/*`, `segmentation_thresholds.csv`, `ndwi_vs_mndwi_agreement.csv`):** Tidak perlu diulang. Seluruh 4 raster indeks dan 16 raster mask terverifikasi `diff = 0`, serta alasan pemilihan `MNDWI > 0` atas Otsu dan NDWI terbukti kuat.
- **Perhitungan Luas Total Mask `water` & `sea` (`area_change_2016_2026.csv`):** Angka global (`195,66 ha` daratan->perairan dan `369,72 ha` perairan->daratan pada mask `water`) sudah benar secara matematis (hanya perlu tambahan pemisahan per zona).
- **Pipeline dan Feature Stack Anggota 3 (`src/classification.py`, `tests/smoke_test.py`, `notebooks/03_random_forest_training.ipynb`):** Feature stack `(8, 333, 333)` dan mekanisme split spasial blok 1 km sudah siap dan bersih dari metrik palsu.

### 5. Keputusan Kesiapan Menuju Pelabelan dan Random Forest Anggota 3
**SIAP DILANJUTKAN DENGAN SYARAT (CONDITIONAL GO):**
1. **Pelabelan manual oleh Anggota 3 dan tim pada `dataset/labels/reference_points.csv` DAPAT DIMULAI SEKARANG** *hanya jika* tim menyetujui AOI `aoi/timbulsloko.geojson` tidak lagi berubah — karena input untuk Random Forest (raster preprocessing `SR_B2–SR_B7`, indeks `NDWI/MNDWI`, `feature_stack`, serta 200 titik valid di `reference_points.csv`) **sudah tervalidasi 100% benar** dan tidak bergantung pada bug transek (`4.3`, `4.4`, `5.4`). (Catatan: 60 titik strata `pesisir` disampling dalam radius 300 m dari `shoreline_{2016,2026}`, namun hal ini hanya menentukan lokasi kandidat acak yang tetap dilabeli secara visual dari citra asli, bukan dari mask).
2. **Eksekusi final laporan Tahap 2 (angka NSM/transek & figur `05`, `07`, `08`) BELUM FINAL** dan wajib menjalankan ulang `src/stage2.py` serta `src/figures.py` setelah 3 temuan `FAIL` (`4.3`, `4.4`, `5.4`) diperbaiki dan file vektor `DRAFT` disetujui tim/dosen.
