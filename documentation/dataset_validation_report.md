# Validasi Dataset Landsat 2016 dan 2026 — CoastWatch AI

**Tahap 3 — Finalisasi dan Validasi Dataset**  
**Tanggal:** 2026-12-04  
**Status:** **LAYAK DIGUNAKAN DENGAN CATATAN (READY WITH CONDITIONS)**  
**Prinsip:** audit read-only terhadap dataset aktual. Tidak ada raster, AOI, baseline, transek, zona, atau kode yang diubah; tidak ada unduhan data, preprocessing ulang, atau Random Forest.

---

## 1. Ringkasan Hasil Validasi

Validasi dilakukan langsung pada **28 TIFF** di `dataset/`, `outputs/preprocessed/`, `outputs/indices/`, dan `outputs/masks/`, ditambah `documentation/metadata.csv`, `documentation/scene_candidates.csv`, dan `documentation/tidal_data_report.md`. Angka lama di dokumentasi tidak dipakai sebagai pengganti pemeriksaan file.

| Komponen | 2016 | 2026 | Status |
|---|---|---|---|
| Scene | `LC08_L2SP_120065_20160904_20200906_02_T1` | `LC08_L2SP_120065_20260831_20260911_02_T1` | PASS |
| Sensor | Landsat 8 OLI/TIRS | Landsat 8 OLI/TIRS | PASS |
| Tanggal akuisisi | 2016-09-04 | 2026-08-31 | PASS |
| Resolusi / CRS | 30 m / EPSG:32649 | 30 m / EPSG:32649 | PASS |
| Ukuran / grid | 333 × 333, identik | 333 × 333, identik | PASS |
| Valid di AOI | 109.901 / 109.958 (99,9482%) | 107.060 / 109.958 (97,3644%) | PASS / WARNING |
| NoData di AOI | 57 (0,0518%) | 2.898 (2,6356%) | WARNING |
| Cloud/shadow | 15 cloud; 0 shadow | 581 cloud; 1.566 shadow; 1.486 dilated cloud | PASS masking; WARNING gap |
| Pasang surut | 1,0677 m | 1,6820 m | PASS nilai; WARNING datum |
| Kelayakan inti | Layak | Layak dengan valid mask | **LAYAK DENGAN CATATAN** |

**Rekap temuan:** **20 PASS**, **10 WARNING**, **1 FAIL**, **3 NOT VERIFIED** (total 34 temuan). Satu-satunya FAIL adalah **F01: kolom `tide_condition` di `documentation/metadata.csv` masih menyatakan “BELUM DIKETAHUI”**, padahal nilai pasang surut sudah terdokumentasi. FAIL ini bersifat dokumentasi, bukan kegagalan raster.

**Kesimpulan singkat:** dataset inti 2016 dan 2026 **layak digunakan** untuk ekstraksi garis pantai, analisis perubahan daratan/perairan, dan pengukuran transek **di dalam valid mask**. Dataset **belum layak** untuk klaim perubahan garis pantai absolut tanpa koreksi pasut/datum, perbandingan kuantitatif lintas sensor, atau klaim cakupan seluruh scene.

---

## 2. Identitas Kedua Dataset

| Atribut | 2016 | 2026 |
|---|---|---|
| Satelit / sensor | Landsat 8 OLI/TIRS (`LC08`) | Landsat 8 OLI/TIRS (`LC08`) |
| Product ID resmi | `LC08_L2SP_120065_20160904_20200906_02_T1` | `LC08_L2SP_120065_20260831_20260911_02_T1` |
| Legacy scene ID di tag TIF | `LC81200652016248LGN01` | `LC81200652026243LGN00` |
| STAC item ID | `LC08_L2SP_120065_20160904_02_T1` | `LC08_L2SP_120065_20260831_02_T1` |
| Path/row | 120/065 | 120/065 |
| Tanggal akuisisi | 2016-09-04 | 2026-08-31 |
| Waktu pusat scene (UTC) | 02:48:19.567826 | 02:47:56.533725 |
| Waktu pusat scene (WIB, UTC+7) | 09:48:19.567826 | 09:47:56.533725 |
| Tanggal pemrosesan produk | 2020-09-06 | 2026-09-11 |
| Processing level | L2SP | L2SP |
| Collection / tier | Collection 2 / Tier 1 | Collection 2 / Tier 1 |
| Band yang digunakan | SR_B2–SR_B7 + QA_PIXEL | SR_B2–SR_B7 + QA_PIXEL |
| Scaling reflektansi | DN × 0,0000275 − 0,2 | DN × 0,0000275 − 0,2 |
| Sumber | Microsoft Planetary Computer STAC `landsat-c2-l2`, salinan USGS Landsat C2 L2 | Sama |
| File mentah | `dataset/landsat_2016/landsat_2016_raw_SR_QA.tif` (1.176.024 byte) | `dataset/landsat_2026/landsat_2026_raw_SR_QA.tif` (1.190.179 byte) |
| File preprocessed | `outputs/preprocessed/landsat_2016_SR_masked_clipped.tif` (1.667.123 byte) | `outputs/preprocessed/landsat_2026_SR_masked_clipped.tif` (1.650.253 byte) |

**Catatan identitas:**

- `LC08` adalah Landsat 8; `L2SP` adalah Level-2 Surface Reflectance/Surface Temperature; angka `02` adalah Collection 2; `T1` adalah Tier 1.
- Product ID memuat tanggal pemrosesan produk. Tanggal **2020-09-06** untuk scene 2016 adalah tanggal reprocessing Collection 2, bukan tanggal akuisisi.
- Tag `product_id` di dalam TIF adalah **legacy scene ID**, bukan Product ID resmi. Product ID resmi ada di `documentation/metadata.csv` dan tabel kandidat.
- Sumber bukan unduhan langsung dari EarthExplorer; data adalah salinan USGS C2 L2 melalui STAC Microsoft Planetary Computer. Tidak ada file MTL/STAC JSON mentah di repository.
- Band yang dipakai: B2 (blue), B3 (green), B4 (red), B5 (NIR), B6 (SWIR1), B7 (SWIR2), ditambah QA_PIXEL. B1, B8, B9, B10, dan B11 tidak dipakai.

---

## 3. Tabel Perbandingan Metadata

| Parameter | 2016 | 2026 | Selisih / catatan |
|---|---|---|---|
| Path/row | 120/065 | 120/065 | Sama |
| Hari ke (DOY) | 248 | 243 | 5 hari lebih awal |
| Tanggal akuisisi | 2016-09-04 | 2026-08-31 | Musim kemarau, selisih 5 hari |
| Waktu pusat scene UTC | 02:48:19.567826 | 02:47:56.533725 | Keduanya sekitar 02:48 UTC |
| Cloud cover scene | 39,71% | 9,33% | Scene-level, bukan AOI |
| AOI clear (QA, metadata) | 0,9998 | 0,9739 | Estimasi jendela bbox |
| AOI clear (poligon final) | 0,999864 | 0,973717 | Rekomputasi langsung |
| Valid final di AOI | 99,9482% | 97,3644% | Selisih 2,5837 poin persentase |
| Sun elevation | 58,94578058° | 57,78612879° | Selisih 1,1597° |
| Ukuran raster | 333 × 333 | 333 × 333 | Identik |
| Resolusi | 30 m | 30 m | Identik |
| CRS | EPSG:32649 | EPSG:32649 | Identik |
| Transform | `(30, 0, 438105, 0, -30, -758295)` | Sama | Identik |
| Bounds UTM | 438.105–448.095 E; -768.285–-758.295 N | Sama | Identik |
| Jumlah band | 7 (6 SR + QA) | 7 (6 SR + QA) | Identik |
| NoData di AOI | 57 | 2.898 | 2026 lebih banyak |
| Pasang surut `prs` | 1,0677 m | 1,6820 m | 0,6143 m; bukan absolut |
| Raw file | 1.176.024 byte | 1.190.179 byte | — |
| Preprocessed file | 1.667.123 byte | 1.650.253 byte | — |

**Catatan metadata:**

- `documentation/scene_candidates.csv` berisi **49 kandidat** (14 untuk 2016, 35 untuk 2026); seluruh kandidat memiliki `native_epsg = 32649`. Scene 2016 dipilih karena fraksi AOI bersih tertinggi. Scene 2026 dipilih setelah filter AOI bersih ≥90% dan musim kemarau, lalu kandidat dengan AOI clear dalam 0,05 dari nilai maksimum (≥0,949991); di antara kandidat itu, DOY terdekat adalah 2026-08-31 (selisih 5 hari). Kandidat LC09 2026-09-08 (AOI clear 0,9372) lebih dekat DOY, tetapi berada di bawah ambang 0,949991 sehingga tidak dipilih. Aturan ini diterapkan di `src/gee_acquisition.py`; ini bukan klaim DOY terdekat dari seluruh kandidat.
- Scene 2026 bukan kandidat dengan AOI clear tertinggi (ada kandidat 0,99999), tetapi dipilih untuk kesesuaian musim/DOY. Ini adalah keputusan seleksi yang terdokumentasi, bukan kesalahan metadata.
- `selection_reason` 2026 di `documentation/metadata.csv` menyebut “DOY terdekat (selisih 5 hari)” tanpa menyebut ambang 0,05 dari AOI clear maksimum; angka 5 hari benar untuk subset kandidat yang lolos ambang tersebut (≥0,949991).
- `aoi_clear_fraction_qa` di `documentation/metadata.csv` dihitung pada jendela bbox saat akuisisi, bukan pada poligon AOI final. Nilai final poligon adalah 0,999864 (2016) dan 0,973717 (2026); selisihnya kecil, tetapi definisinya perlu dicatat.
- `scene_center_time_utc` ditulis sebagai waktu saja; tanggal harus diambil dari `date_acquired` atau Product ID agar tidak salah parse.
- Kolom `tide_condition` di `documentation/metadata.csv` masih “BELUM DIKETAHUI” untuk kedua tahun. Ini **F01** dan harus diperbaiki.

---

## 4. Hasil Pemeriksaan Kualitas Citra

### 4.1 Resolusi, CRS, ukuran, transformasi, dan bounds

| Parameter | Nilai aktual | Status |
|---|---|---|
| Resolusi | 30 m × 30 m | PASS |
| CRS | EPSG:32649 (WGS 84 / UTM 49N) | PASS |
| Ukuran | 333 × 333 piksel | PASS |
| Transform | `Affine(30, 0, 438105, 0, -30, -758295)` | PASS |
| Bounds | 438.105–448.095 E; -768.285–-758.295 N | PASS |
| Jumlah band raw | 7 (SR_B2–B7, QA_PIXEL) | PASS |
| Jumlah band preprocessed | 6 (SR_B2–B7, float32, NaN = NoData) | PASS |
| Grid 2016 vs 2026 | Identik (CRS, transform, width, height) | PASS |

**CRS:** `EPSG:32649` adalah CRS asli produk Landsat C2 L2 untuk path/row 120/065. Nilai northing negatif adalah konsekuensi lokasi di belahan bumi selatan, bukan kesalahan. `EPSG:32649` dan `EPSG:32749` memakai proyeksi Transverse Mercator yang sama; perbedaannya hanya +10.000.000 m pada northing. Tidak ada reproyeksi atau resampling yang diterapkan.

**AOI dan cakupan:**

- Batas AOI WGS84: **110,44–110,53 BT; -6,95–-6,86 LS**.
- Batas AOI UTM: **438.128,21–448.081,94 E; -768.258,13–-758.297,84 N**.
- Luas poligon: **98,928 km²**.
- Piksel AOI: **109.958**; luas rasterisasi 109.958 × 900 m² = **98,962 km²**, selisih 0,034 km² (0,034%) dari luas poligon karena rasterisasi piksel.
- AOI berada di dalam raster. Margin: **23,21 m** (barat), **26,87 m** (selatan), **13,06 m** (timur), **2,84 m** (utara). Margin utara sangat sempit; perubahan AOI sedikit dapat mengurangi cakupan (W08).

### 4.2 Validitas dan NoData di dalam AOI

| Tahun | Piksel AOI | Valid | Valid % | NoData | NoData % | QA non-bad | QA non-bad % |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2016 | 109.958 | 109.901 | 99,9482 | 57 | 0,0518 | 109.943 | 99,9864 |
| 2026 | 109.958 | 107.060 | 97,3644 | 2.898 | 2,6356 | 107.068 | 97,3717 |

**Rincian NoData:**

| Tahun | Cloud | Dilated cloud | Cloud shadow | Fill | Cirrus | DN SR = 0 | Nonfisik > 1 | Total invalid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2016 | 15 | 0 | 0 | 0 | 0 | 3 | 39 | 57 |
| 2026 | 581 | 1.486 | 1.566 | 0 | 0 | 1 | 7 | 2.898 |

- Kolom cloud/dilated/shadow **saling tumpang tindih**; jangan menjumlahkannya. Union bad untuk 2016 = 15 dan 2026 = **2.890**. Total invalid 2026 = 2.890 + 1 DN nol + 7 nonfisik = **2.898**.
- Untuk 2016: 15 cloud + 3 DN nol + 39 nonfisik = **57**. Untuk 2026: 2.890 bad union + 1 DN nol + 7 nonfisik = **2.898**.
- **QA non-bad** di tabel adalah komplemen union bit 0–4, bukan bit 6 “Clear”. Bit 6 tidak dipakai sebagai mask karena pada 2026 masih terpasang pada 823 piksel AOI yang juga memiliki bit cloud/shadow; nilai bit 6 saja adalah 107.891, sedangkan QA non-bad adalah 107.068.
- `outputs/metrics/preprocessing_stats.csv` mencatat flag per bit, bukan union. Ini benar sebagai statistik per flag, tetapi tidak boleh dijumlahkan sebagai total NoData (W10).

### 4.3 Cloud, cloud shadow, dan kualitas QA

- **High-confidence cloud** 2016: 15 piksel; semuanya masuk bad mask. **High-confidence cloud** 2026: 581 piksel; semuanya masuk bad mask.
- **High-confidence shadow** 2026: 1.566 piksel; semuanya masuk bad mask. Shadow 2016: 0.
- **High-confidence cirrus** 0 pada kedua tahun; **snow** 0 pada kedua tahun; **fill** 0 di dalam AOI.
- **Medium-confidence cloud yang tidak dimask:** 111 piksel (0,10%) pada 2016 dan 509 piksel (0,46%) pada 2026. Ini berpotensi awan tipis/tepi awan dan menjadi W02. Masking yang dipakai memang hanya bit 0–4, bukan bit confidence.
- **NoData 2026** terdiri dari 166 komponen; komponen terbesar 784 piksel (70,56 ha). Terhadap `outputs/shoreline/shoreline_2026.geojson` (hasil Tahap 2, masih DRAFT), jarak minimum adalah **31,82 m**; 137 piksel (4,73%) berada dalam 60 m dari shoreline. Tidak ada NoData yang tepat menyentuh garis pantai, tetapi beberapa bercak berada dekat pantai.
- **NoData 2016** terdiri dari 22 komponen; komponen terbesar 7 piksel. Terhadap `outputs/shoreline/shoreline_2016.geojson` (hasil Tahap 2, masih DRAFT), jarak minimum adalah **74,25 m**; tidak ada yang berada dalam 60 m.
- **Catatan QA bit 6:** pada 2026, 823 piksel AOI memiliki bit 6 “Clear” sekaligus bit cloud/shadow, sehingga bit 6 tidak dapat dipakai sebagai satu-satunya mask. Mask yang dipakai tetap bit 0–4.

**Interpretasi:** kualitas 2016 sangat baik. Kualitas 2026 masih baik untuk analisis, tetapi memiliki gap awan/bayangan 2,64% yang tidak boleh diinterpolasi atau dianggap daratan/perairan. Scene-level cloud cover 2016 yang 39,71% tidak mewakili AOI: hanya 15 piksel cloud high-confidence di AOI (111 medium-confidence terpisah). Sebaliknya, scene-level 2026 9,33% tetap menghasilkan 2,64% NoData di AOI.

### 4.4 Kelengkapan file dan integritas

- **28/28 TIFF** yang relevan berhasil dibuka dan seluruh band berhasil dibaca; tidak ada file terpotong atau gagal decode.
- Raw 2016/2026: 333 × 333 × 7, uint16, NoData 0.
- Preprocessed 2016/2026: 333 × 333 × 6, float32, NoData NaN.
- Valid mask 2016/2026: 333 × 333 × 1, uint8, nilai 0/1.
- NDWI/MNDWI 2016/2026: 333 × 333 × 1, float32, NaN di luar valid mask.
- Semua mask segmentasi/change: 333 × 333 × 1, uint8, nilai 0/1/255.
- **Tidak tersedia:** MTL `.txt`/`.json`, STAC item JSON, atau bundel scene asli. Yang tersimpan hanya TIF hasil unduhan dan tabel metadata turunan. Ini tidak menghalangi analisis raster, tetapi membatasi verifikasi independen provenance (W05/N02).

### 4.5 Kesimpulan kualitas citra

- Tidak ada indikasi pergeseran grid, perbedaan CRS, atau resampling antar-tahun.
- Tidak ada nilai reflektansi valid > 1; nilai negatif kecil dipertahankan dan dijelaskan.
- 2016 dapat dipakai sebagai tahun acuan dengan validitas hampir penuh.
- 2026 dapat dipakai dengan **valid mask** dan pelaporan NoData; area NoData tidak boleh diisi secara arbitrer.

---

## 5. Hasil Pemeriksaan Preprocessing dan Cloud Masking

Pipeline yang tertulis di `src/preprocessing.py` dan terbukti dari file aktual:

1. Baca raw 7 band: SR_B2–SR_B7 + QA_PIXEL.
2. Scaling: `SR = DN × 0,0000275 − 0,2`.
3. Mask bit QA_PIXEL: **0 fill, 1 dilated cloud, 2 cirrus, 3 cloud, 4 cloud shadow**.
4. DN 0 pada band SR diubah menjadi NaN.
5. Reflektansi nonfisik > 1 diubah menjadi NaN.
6. Mask poligon AOI; piksel di luar AOI menjadi NaN.
7. Ekspor float32 dengan NoData NaN dan valid mask 0/1.

| Pemeriksaan | Hasil aktual | Status |
|---|---|---|
| Scaling diterapkan persis | Max selisih absolut = **0,0** pada seluruh piksel valid; nilai identik dengan hitung ulang | PASS |
| DN 0 menjadi NaN | 3 piksel (2016), 1 piksel (2026) | PASS |
| Nonfisik > 1 menjadi NaN | 39 piksel (2016), 7 piksel (2026); tidak ada nilai valid > 1 | PASS |
| QA bit 0–4 diterapkan | Valid mask 2016 = 109.901; 2026 = 107.060; sama persis dengan rekomputasi | PASS |
| Piksel invalid = NaN | Seluruh posisi invalid bernilai NaN di semua band | PASS |
| Piksel valid = finite | Tidak ada NaN pada posisi valid | PASS |
| Di luar AOI = NaN | Seluruh piksel di luar AOI bernilai NaN | PASS |
| Tag raster | `scaling`, `qa_masked_bits`, `units`, `year`, `attribution` ada | PASS |
| `outputs/metrics/preprocessing_stats.csv` | Seluruh field utama cocok dengan hitung ulang | PASS |
| Cloud high-confidence | Semua cloud/shadow high-confidence masuk mask | PASS |
| Medium-confidence cloud | 111/509 piksel tidak dimask | WARNING |
| Reflektansi negatif | 66.119 (60,16%) pada 2016; 58.659 (54,79%) pada 2026 | WARNING |
| NDWI saturation | NDWI = +1 pada 60,04% (2016) dan 53,05% (2026) piksel valid | WARNING |
| MNDWI | Finite count sama dengan valid mask; MNDWI = +1 hanya 0,24% / 0,016% | PASS |

**Catatan penting:**

- Nilai reflektansi negatif pada band air gelap adalah hal yang mungkin setelah koreksi atmosfer C2 L2. Pipeline sengaja mempertahankannya dan memotong indeks ke [−1, 1]. Ini bukan error raster, tetapi membatasi NDWI; MNDWI tetap menjadi indeks utama.
- Kolom `masked_*` di `outputs/metrics/preprocessing_stats.csv` adalah hitungan per flag. Untuk 2026, 1.486 + 581 + 1.566 = 3.633, tetapi union bad hanya 2.890 karena tumpang tindih. Total invalid 2.898. Jangan memakai penjumlahan kolom sebagai total NoData.
- Tidak ada preprocessing ulang dalam audit ini. Semua angka dihitung dari file yang sudah ada.

---

## 6. Audit Pasang Surut

### 6.1 Sumber dan identitas stasiun

| Atribut | Nilai |
|---|---|
| Sumber | UNESCO/IOC Sea Level Station Monitoring Facility, stasiun `sema` |
| Operator | Badan Informasi Geospasial (BIG) / Ina-Sealevel |
| Kode stasiun | `sema` (WMO/GTS `SZID53`; OT12 `ID-SEMA-12`), Semarang |
| Koordinat | 110,42012° BT; -6,9479° LS → 435.943,51 E; -768.028,61 N (EPSG:32649) |
| Jarak | 2,21 km dari sudut barat daya AOI; 11,55 km dari titik referensi Timbulsloko (Wikipedia) |
| Sensor utama | `prs` (pressure); `pr2` dan `rad` tersedia tetapi tidak dipakai sebagai nilai utama |
| Interval | 1 menit |
| Zona waktu | UTC |
| Datum | Datum sensor lokal; tidak terkalibrasi ke MSL/LWS lintas tahun |

### 6.2 Nilai dan waktu

| Tanggal | Waktu akuisisi UTC | Nilai `prs` | Sampel bersih/hari | Min / max harian | Rata-rata harian | Posisi relatif |
|---|---|---:|---:|---:|---:|---:|
| 2016-09-04 | 02:48:19.567826 | **1,0677 m** | 1.440 | 0,502 / 1,173 m | 0,857 m | +0,211 m; 84,3% rentang; pasang tinggi |
| 2026-08-31 | 02:47:56.533725 | **1,6820 m** | 1.316 | 1,076 / 1,732 m | 1,373 m | +0,309 m; 92,4% rentang; pasang tinggi |

- **Sampel:** 1.440 (2016) dan 1.316 (2026) adalah jumlah sampel bersih per hari setelah QC, bukan jumlah menit mentah.
- **Selisih nilai:** 1,6820 − 1,0677 = **0,6143 m**.
- **Waktu interpolasi:** 2016 02:48:20 UTC; 2026 02:47:57 UTC.
- **Selisih waktu terhadap pusat scene:** 0,43 detik (2016) dan 0,47 detik (2026).
- **Fase:** kedua citra terekam pada fase pasang tinggi yang berdekatan (84,3% vs 92,4% rentang harian; selisih relatif terhadap rata-rata harian sekitar 0,098 m). Ini mengurangi risiko perbedaan ekstrem pasang-surut, tetapi bukan koreksi.

### 6.3 Keterbatasan dan status

| Pemeriksaan | Hasil | Status |
|---|---|---|
| Ketersediaan data kedua tanggal | Data `prs` 1 menit tersedia untuk kedua tanggal | PASS |
| Kesesuaian waktu | Selisih < 0,5 detik dari pusat scene | PASS |
| Aritmetika nilai | 0,6143 m sesuai | PASS |
| Datum vertikal antar-tahun | Tidak harmonis; re-instalasi stasiun 2022-04-25 “same location, but elevated”; wilayah Semarang mengalami land subsidence | WARNING |
| Jeda data 2026 | Jeda di sekitar waktu akuisisi: 02:33–02:47 UTC; interpolasi memakai 02:32 dan 02:48 | WARNING |
| Respons API mentah | Tidak diarsipkan di repository; hanya laporan turunan | NOT VERIFIED |
| Koreksi pasut/horizontal | Tidak diterapkan; sesuai batasan audit | PASS (tidak diterapkan) |

**Kesimpulan pasut:** nilai 1,0677 m dan 1,6820 m valid sebagai nilai `prs` pada waktu yang sesuai; nilai 2026 adalah interpolasi melintasi jeda 02:33–02:47 UTC. Namun **0,6143 m tidak boleh ditafsirkan sebagai kenaikan muka air laut absolut**, karena datum stasiun berubah akibat re-instalasi 2022 dan land subsidence. Tidak ada koreksi garis pantai yang dibuat. Ketidakpastian ini harus dibawa ke interpretasi perubahan garis pantai.

---

## 7. Catatan Sentinel-2

Sentinel-2 tetap berstatus **data pembanding potensial**, bukan dataset utama.

- Tidak ada file raster, MTL, atau metadata Sentinel-2 di repository.
- Pencarian teks untuk `11.63`, `11,63`, `2016-09-01`, `2026-08-25`, `25 Agustus`, dan `1 September` tidak menemukan kandidat Sentinel-2.
- Referensi Sentinel-2 hanya ditemukan sebagai deskripsi umum di `PRD_CoastWatch_AI_v2.md` dan `AGENTS_v2.md`; tidak ada item ID, tanggal kandidat, cloud cover, atau tautan aset.
- Klaim “2016-09-01 cloud 11,63%” dan “2026-08-25 cloud 0,43%” yang diminta diverifikasi **tidak ditemukan sebagai metadata Sentinel-2**; angka 0,43 memang muncul di file label/metrik lain, tetapi bukan item S2. Klaim tidak dapat dibuktikan tanpa unduhan baru; sesuai aturan, tidak ada unduhan.
- Tidak ada pencampuran kuantitatif Landsat–Sentinel-2.

**Status:** **NOT VERIFIED (N01)**. Sentinel-2 tidak dipakai dalam analisis ini. Jika comparator ingin dipakai, manusia harus menyediakan item ID/MTL, cloud mask, dan tanggal yang dapat diaudit.

---

## 8. Daftar PASS, WARNING, FAIL, dan NOT VERIFIED

### 8.1 PASS (20)

| ID | Temuan | Bukti |
|---|---|---|
| P01 | Product ID, legacy scene ID, path/row, dan tanggal konsisten | `documentation/metadata.csv`; tag TIF `LC81200652016248LGN01` / `LC81200652026243LGN00`; WRS 120/065 |
| P02 | Satelit, sensor, level, collection, tier konsisten | `LC08`, `L2SP`, Collection 2, `T1`; `documentation/scene_candidates.csv` |
| P03 | Tanggal dan waktu akuisisi UTC konsisten | 2016-09-04 02:48:19.567826; 2026-08-31 02:47:56.533725 |
| P04 | Tanggal pemrosesan produk terbaca | 2020-09-06 dan 2026-09-11 dari Product ID |
| P05 | Band lengkap dan berurutan | Raw 7 band SR_B2–B7 + QA; preprocessed 6 band SR_B2–B7 |
| P06 | Scaling/offset diterapkan persis | `SR = DN×0,0000275 − 0,2`; max diff 0,0 |
| P07 | Resolusi/CRS/ukuran/transform/bounds konsisten | 30 m; EPSG:32649; 333×333; transform dan bounds sama |
| P08 | Grid 2016 dan 2026 identik | Semua raster kunci memiliki transform, CRS, width, height sama |
| P09 | AOI berada di dalam raster | Margin 23,21 / 26,87 / 13,06 / 2,84 m |
| P10 | Jumlah piksel dan luas AOI konsisten | 109.958 piksel; 98,928 km² poligon; 98,962 km² rasterisasi |
| P11 | Validitas 2016 sangat tinggi | 109.901/109.958 = 99,9482% |
| P12 | QA_PIXEL bit 0–4 dan valid mask cocok | Rekomputasi 100% sama; invalid = NaN |
| P13 | Cloud/shadow high-confidence tertangkap | 2016: 15 cloud; 2026: 581 cloud + 1.566 shadow; 0 lolos |
| P14 | Tidak ada raster rusak | 28/28 TIFF berhasil dibuka dan dibaca |
| P15 | NDWI/MNDWI konsisten dengan valid mask | Finite 109.901 / 107.060; luar valid = NaN |
| P16 | Metadata inti cocok dengan tabel kandidat | Cloud 39,71/9,33%; sun 58,94578058/57,78612879; path/row 120/65 |
| P17 | Nilai pasut dan aritmetika konsisten | 1,6820 − 1,0677 = 0,6143 m; `prs`; UTC |
| P18 | Waktu pasut sesuai akuisisi | Selisih 0,43 detik (2016) dan 0,47 detik (2026) |
| P19 | EPSG:32649 ekuivalen dengan EPSG:32749 | Easting sama; northing +10.000.000 m; tanpa reproyeksi |
| P20 | Tidak ada reflektansi valid > 1 | Preprocessed > 1 = 0; nilai negatif kecil dipertahankan dan dicatat sebagai W03 |

### 8.2 WARNING (10)

| ID | Temuan | Dampak | Bukti |
|---|---|---|---|
| W01 | Validitas 2026 lebih rendah dari 2016 | Gap 2,64% di AOI; perlu valid mask | 107.060/109.958 valid; 2.898 NoData |
| W02 | Medium-confidence cloud tidak dimask | Potensi awan tipis | 111 piksel (2016); 509 piksel (2026) |
| W03 | Reflektansi negatif dan NDWI jenuh | NDWI terbatas; MNDWI tetap primer | 60,16%/54,79% negatif; NDWI=+1 60,04%/53,05% |
| W04 | `aoi_clear_fraction_qa` adalah estimasi bbox | Metadata tidak sama dengan AOI poligon | CSV 0,9998/0,9739; final 0,999864/0,973717 |
| W05 | Tidak ada MTL/STAC JSON mentah | Provenance tidak dapat diaudit ulang secara penuh | Hanya TIF dan tabel turunan |
| W06 | Datum pasut tidak harmonis | 0,6143 m bukan perubahan muka air laut absolut | Re-instalasi 2022; land subsidence |
| W07 | Jeda data pasut 2026 | Nilai 1,6820 m memiliki ketidakpastian | Gap 02:33–02:47 UTC |
| W08 | Margin utara AOI hanya 2,84 m | Perubahan AOI dapat mengurangi cakupan | AOI max northing -758.297,84 vs raster -758.295,00 |
| W09 | Tag `product_id` TIF adalah legacy scene ID | Potensi kebingungan dengan Product ID resmi | `LC81200652016248LGN01` / `LC81200652026243LGN00` |
| W10 | Kolom `masked_*` tumpang tindih | Penjumlahan kolom bukan total NoData | 2026: 3.633 vs union 2.890 |

### 8.3 FAIL (1)

| ID | Temuan | Bukti | Tindakan |
|---|---|---|---|
| F01 | `documentation/metadata.csv` kolom `tide_condition` tidak sinkron | Masih “BELUM DIKETAHUI” untuk 2016/2026, padahal `documentation/tidal_data_report.md` memuat 1,0677 m dan 1,6820 m | Perbaiki metadata sebelum publikasi; raster tidak perlu diubah |

**Catatan:** F01 adalah FAIL dokumentasi. Tidak ada FAIL pada raster, grid, valid mask, atau integritas file.

### 8.4 NOT VERIFIED (3)

| ID | Temuan | Alasan | Bukti |
|---|---|---|---|
| N01 | Kandidat Sentinel-2 yang disebut tidak ditemukan | Tidak ada file S2 atau metadata kandidat | Pencarian `11.63`, `2016-09-01`, `2026-08-25` = 0 hit; hanya referensi umum |
| N02 | Processing date dan scene center time tidak dapat dicek ke MTL/STAC asli | MTL/STAC JSON tidak tersimpan | Nilai berasal dari Product ID dan `documentation/scene_candidates.csv` |
| N03 | Respons API IOC mentah tidak diarsipkan | Hanya laporan turunan | `documentation/tidal_data_report.md`; tidak ada JSON/CSV pengamatan |

### 8.5 Rekap

| Status | Jumlah |
|---|---:|
| PASS | 20 |
| WARNING | 10 |
| FAIL | 1 |
| NOT VERIFIED | 3 |
| **Total** | **34** |

---

## 9. Keterbatasan Dataset

1. **Gap 2026:** 2,64% piksel AOI adalah NoData, terutama cloud/dilated cloud/shadow. Ada 166 komponen; komponen terbesar 70,56 ha; 4,73% NoData berada dalam 60 m dari shoreline DRAFT. Tidak ada yang tepat menyentuh shoreline DRAFT (jarak minimum 31,82 m), tetapi analisis pesisir harus memakai valid mask.
2. **Perbedaan validitas antar-tahun:** 2016 99,9482% vs 2026 97,3644% (selisih 2,5837 poin persentase). Perbandingan luas dan garis pantai harus memakai area valid yang sama atau pelaporan NoData yang eksplisit.
3. **Medium-confidence cloud:** 111 piksel (2016) dan 509 piksel (2026) tidak dimask; berpotensi awan tipis. Tidak ada reprocessing dalam audit ini.
4. **Reflektansi negatif dan NDWI:** 60,16%/54,79% piksel valid memiliki setidaknya satu band negatif; NDWI jenuh pada 60,04%/53,05%. MNDWI adalah indeks utama; NDWI hanya pembanding.
5. **Datum pasut:** stasiun `sema` mengalami re-instalasi/elevasi 2022 dan berada di wilayah land subsidence. Tidak ada datum MSL/LWS bersama; 0,6143 m bukan kenaikan muka air absolut.
6. **Jeda pasut 2026:** ada jeda data di sekitar waktu akuisisi (02:33–02:47 UTC); nilai 1,6820 m diinterpolasi dari 02:32 dan 02:48. Ketidakpastian ini tidak dikoreksi.
7. **Provenance:** tidak ada MTL/STAC JSON mentah; processing date dan scene center time berasal dari Product ID/tabel turunan. Sumber tetap dapat dilacak ke Microsoft Planetary Computer/USGS C2 L2, tetapi tidak dapat diverifikasi ulang tanpa file asli atau unduhan.
8. **Cakupan:** raster 333 × 333 adalah clip AOI-bbox, bukan full scene. Analisis di luar AOI tidak dapat dilakukan dari file ini.
9. **Margin AOI:** sisi utara hanya 2,84 m dari tepi raster; perubahan AOI sedikit dapat mengurangi cakupan.
10. **Sentinel-2:** tidak terverifikasi dan tidak dipakai. Tidak ada pencampuran sensor.
11. **Metadata:** F01 (`tide_condition`), W04 (`aoi_clear` bbox), W09 (legacy product tag), dan W10 (kolom mask overlap) adalah isu dokumentasi yang perlu diperbaiki; tidak mengubah raster.
12. **Di luar dataset:** status DRAFT AOI/baseline/zona, batas desa resmi, dan label/RF adalah keputusan Tahap 2/A3, bukan bagian dari validasi dataset ini.

---

## 10. Keputusan Kelayakan Dataset untuk Penelitian

### 10.1 Layak digunakan untuk

- Ekstraksi garis pantai dan analisis perubahan daratan/perairan **di dalam valid mask**.
- Perhitungan MNDWI dan pengukuran transek, dengan area NoData dilaporkan dan tidak diinterpolasi.
- Analisis 2016 sebagai tahun acuan dan 2026 sebagai tahun pembanding, selama perbedaan validitas 2,58 poin persentase diperhitungkan.
- Audit internal dan reproduksi preprocessing dari raw TIF + kode yang ada.

### 10.2 Tidak layak digunakan untuk

- Klaim perubahan garis pantai **absolut** tanpa koreksi pasut/datum.
- Menafsirkan selisih pasut 0,6143 m sebagai kenaikan muka air laut atau perubahan garis pantai murni.
- Perbandingan kuantitatif Landsat–Sentinel-2; Sentinel-2 belum terverifikasi.
- Klaim cakupan seluruh scene atau seluruh pesisir Demak; raster hanya clip AOI 333 × 333.
- Menganggap piksel NoData 2026 sebagai daratan atau perairan.

### 10.3 Syarat penggunaan

1. Gunakan `outputs/preprocessed/landsat_2016_valid_mask.tif` dan `outputs/preprocessed/landsat_2026_valid_mask.tif`; laporkan jumlah/persentase NoData.
2. Jangan interpolasi atau mengisi NoData secara arbitrer.
3. Jangan terapkan koreksi pasut tanpa datum yang terkalibrasi; tulis ketidakpastian.
4. Gunakan MNDWI sebagai indeks utama; NDWI hanya pembanding.
5. Perbaiki F01 dan klarifikasi W04 sebelum publikasi metadata; jangan ubah raster.
6. Jangan memakai Sentinel-2 sampai item ID/MTL dan cloud mask tersedia.
7. Pertahankan status DRAFT AOI/baseline/zona sampai disetujui manusia.

**Kesimpulan:** dataset inti **layak digunakan dengan catatan**. Tahap 3 selesai pada tingkat audit teknis dan dokumentasi; keputusan manusia pada Bagian 11 masih diperlukan sebelum dataset dianggap final secara ilmiah/administratif.

---

## 11. Daftar Hal yang Masih Membutuhkan Keputusan Manusia

1. **Menerima status “layak dengan catatan”** atau meminta reprocessing/penggantian scene 2026.
2. **Memperbaiki F01:** menyinkronkan `tide_condition` di `documentation/metadata.csv` dengan `documentation/tidal_data_report.md` (1,0677 m / 1,6820 m).
3. **Mengklarifikasi W04:** mendefinisikan `aoi_clear_fraction_qa` sebagai estimasi bbox atau menggantinya dengan nilai poligon final.
4. **Menyediakan MTL/STAC JSON asli** jika verifikasi independen processing date, scene center time, dan sun elevation diperlukan (N02).
5. **Menentukan apakah validitas 2026 97,3644% cukup** atau perlu scene alternatif. Kandidat yang lebih bersih ada; LC09 2026-09-08 lebih dekat DOY (3 hari) tetapi AOI clear 0,9372, di bawah ambang seleksi 0,949991; kandidat LC08 yang lebih bersih DOY-nya lebih jauh. Keputusan ini menyangkut kompromi kualitas vs kesesuaian musim.
6. **Menentukan apakah 509 piksel medium-confidence cloud 2026 perlu dimask ulang** (W02). Ini memerlukan perubahan preprocessing dan tidak dilakukan dalam audit.
7. **Menerima keterbatasan datum pasut** atau menyediakan offset BIG/SRGI yang terkalibrasi. Tanpa itu, tidak boleh ada koreksi pasut absolut (W06/W07).
8. **Menentukan status Sentinel-2:** menyediakan item ID/MTL/cloud mask untuk verifikasi, atau menghapusnya dari rencana pembanding (N01).
9. **Menyetujui AOI, baseline, dan zona tol DRAFT** dari Tahap 2; keputusan ini mempengaruhi interpretasi, bukan kualitas raster.
10. **Menyetujui sinkronisasi dokumentasi lain** (`documentation/methodology.md`, `documentation/execution_log.md`, `README.md`) dan keputusan label/RF. Keduanya di luar Tahap 3 dan tidak dijalankan.

**Tidak ada keputusan otomatis yang diambil dalam audit ini.** Tidak ada commit, push, unduhan, preprocessing ulang, atau Random Forest.

---

### Catatan verifikasi

- Sumber data dan kode tidak diubah; hash seluruh file dataset, geometri penelitian, metrik, dan modul preprocessing diperiksa sebelum/sesudah pembuatan laporan.
- Seluruh angka dalam laporan ini berasal dari pembacaan file aktual per 2026-12-04, bukan dari dokumentasi lama.
- Laporan ini memiliki 11 bagian sesuai permintaan Tahap 3.
