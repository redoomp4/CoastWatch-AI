# Tahap 6 — Pengadaan, Harmonisasi, dan Validasi Dataset Sentinel-2 — CoastWatch AI

> **Tanggal:** 2026-12-04
> **Lingkup:** Pengadaan Sentinel-2 L2A 2016 dan 2026 untuk AOI Timbulsloko (`aoi/timbulsloko.geojson`), preprocessing, harmonisasi grid/CRS, NDWI/MNDWI, klasifikasi awal air–daratan, dan validasi. **Tidak** mencakup deteksi tepi, Chain Code, Fourier Descriptor, finalisasi garis pantai, pengukuran jarak, maupun Random Forest.
> **Kepatuhan:** Dataset dan keluaran Landsat Tahap 1–5, AOI, baseline, transek, dan zona tanggul/tol **tidak diubah**. Hal ini diverifikasi dengan hash SHA-256 (§11.3). Semua keluaran Sentinel-2 berada di direktori terpisah. Tidak ada kredensial pribadi yang dipakai karena token SAS Planetary Computer bersifat anonim. Tidak ada commit atau push.

---

## Ringkasan

| Aspek | Hasil |
|---|---|
| Citra terpilih 2016 | Sentinel-2A, **2016-09-01** 02:59 UTC, baseline **02.12**, selisih 3 hari dari Landsat 2016-09-04 |
| Citra terpilih 2026 | Sentinel-2B, **2026-09-04** 02:35 UTC, baseline **05.12**, selisih 4 hari dari Landsat 2026-08-31 |
| BOA_ADD_OFFSET | 2016: tidak ada di XML → 0; 2026: −1000 (semua band). Diterapkan **tepat sekali** |
| Grid analisis | EPSG:32649, 10 m, 998 × 998 piksel, identik untuk 2016 dan 2026 |
| Harmonisasi CRS | EPSG:32749 → EPSG:32649 berupa translasi *false northing* murni (tanpa resampling; terbukti identik) |
| B11/SCL 20 m → 10 m | *Nearest neighbour* (replikasi 2×2). Resolusi efektif MNDWI tetap **20 m** |
| Piksel valid AOI | 2016: 91,28 % (zona pantai 97,94 %); 2026: 99,58 % (zona pantai 98,60 %) |
| Kesesuaian MNDWI>0 dengan Landsat (grid 30 m) | 2016: **97,46 %**; 2026: **98,95 %** |
| Validasi | **66/66 PASS**; unit test 6/6 lulus; smoke test lama tetap lulus |
| **Keputusan** | **Sentinel-2 LAYAK** dipakai pada tahap berikutnya, dengan catatan di §13 |

---

## 1. Sumber Data dan Product ID

- **Sumber:** Microsoft Planetary Computer (MPC), STAC API `https://planetarycomputer.microsoft.com/api/stac/v1`, collection `sentinel-2-l2a`. Akses memakai token SAS anonim (`/api/sas/v1/token/sentinel-2-l2a`) tanpa akun.
- **Atribusi:** Copernicus Sentinel-2 L2A data via Microsoft Planetary Computer.

| Tahun | STAC item ID | Product ID (SAFE) | Granule ID |
|---|---|---|---|
| 2016 | `S2A_MSIL2A_20160901T025942_R089_T49MDN_20210212T201306` | `S2A_MSIL2A_20160901T025942_N0212_R089_T49MDN_20210212T201306.SAFE` | `S2A_OPER_MSI_L2A_TL_ESRI_20210212T201307_A006235_T49MDN_N02.12` |
| 2026 | `S2B_MSIL2A_20260904T023549_R089_T49MDN_20260904T061659` | `S2B_MSIL2A_20260904T023549_N0512_R089_T49MDN_20260904T061659.SAFE` | `S2B_OPER_MSI_L2A_TL_2BPS_20260904T061659_A049593_T49MDN_N05.12` |

Seluruh metadata tersimpan di:
- `documentation/sentinel2_metadata.csv`
- `dataset/sentinel2/raw/<tahun>/s2_<tahun>_stac_item.json`
- `dataset/sentinel2/raw/<tahun>/s2_<tahun>_product_metadata.xml` (salinan resmi `MTD_MSIL2A.xml`)

## 2. Tanggal Citra yang Dipilih

| | Landsat 8 (Tahap 1–5) | Sentinel-2 (Tahap 6) | Selisih |
|---|---|---|---|
| 2016 | 2016-09-04 02:48 UTC (DOY 248) | **2016-09-01** 02:59 UTC (DOY 245) | 3 hari |
| 2026 | 2026-08-31 02:47 UTC (DOY 243) | **2026-09-04** 02:35 UTC (DOY 247) | 4 hari |

Selisih DOY antara kedua citra Sentinel-2 hanya 2 hari, sehingga kondisi musim pada kedua tahun sebanding.

## 3. Alasan Pemilihan Citra

### 3.1 Prosedur verifikasi ulang

Kandidat dicari ulang melalui STAC untuk bbox AOI pada bulan Mei–Oktober (musim kemarau, sama dengan aturan Landsat). Hasilnya **10 kandidat 2016** dan **36 kandidat 2026**, semuanya tile 49MDN. Untuk setiap kandidat, hanya window AOI dari aset SCL (20 m) yang dibaca, tanpa mengunduh scene. Dari window itu dihitung:

- `aoi_clear_fraction_scl`: fraksi piksel AOI di luar kelas SCL 0, 1, 3, 8, 9, 10.
- `coastal_300m_clear_fraction`: fraksi bersih di buffer 300 m garis pantai Landsat Tahap 4. **Ini kriteria terpenting** karena objek penelitian adalah garis pantai.
- Jumlah piksel nodata, awan, cirrus, dan bayangan di AOI.
- Ketersediaan band, CRS, baseline, dan selisih hari dari Landsat.

Tabel lengkapnya ada di `documentation/sentinel2_scene_candidates.csv`.

### 3.2 Aturan seleksi (direvisi pada Tahap 6)

1. AOI tercakup penuh (0 piksel nodata), `aoi_clear ≥ 0,90`, `coast_clear ≥ 0,95`, dan semua band tersedia.
2. Utamakan kandidat dalam jendela **±7 hari** dari tanggal Landsat, agar kondisi pasang surut, tambak, dan musim paling mirip dan perbandingan lintas sensor paling adil.
3. Di dalam jendela tersebut, ambil kandidat dengan `coast_clear ≥ maks − 0,005`, lalu pilih yang **paling dekat** ke tanggal Landsat.

> Aturan bawaan kode akuisisi sebelumnya mengurutkan kandidat berdasarkan fraksi AOI total dan memilih **2016-08-12** (selisih 23 hari). Kandidat itu justru memiliki `coast_clear` lebih rendah (0,9561) daripada 2016-09-01 (0,9796). Penurunan fraksi AOI pada 2016-09-01 hanya disebabkan cirrus tipis di laut lepas yang jauh dari pantai (lihat §5). Karena itu aturan direvisi. Aturan baru diuji oleh `tests/sentinel2_test.py::test_selection_rule`.

### 3.3 Perbandingan kandidat utama

| Tanggal | Selisih dari Landsat | Cloud scene (%) | AOI clear | Coast clear | Cirrus AOI (px 20 m) | Keterangan |
|---|---|---|---|---|---|---|
| 2016-08-12 | 23 | 11,74 | 0,9768 | 0,9561 | 0 | pilihan kode lama; coast clear lebih rendah, tanggal jauh |
| **2016-09-01** | **3** | 11,63 | 0,9128 | **0,9796** | 18 143 | **terpilih**; kandidat Tahap 5 terkonfirmasi |
| 2016-09-11 | 7 | 49,53 | 0,3504 | 0,2537 | 158 369 | ditolak (cirrus menutupi pantai) |
| 2026-08-25 | 6 | **0,43** | 0,9967 | 0,9859 | 0 | kandidat Tahap 5; kualitas setara |
| 2026-08-30 | 1 | 19,37 | 0,9886 | 0,9768 | 0 | terdekat, tetapi coast clear lebih rendah 0,009 |
| **2026-09-04** | **4** | 3,53 | 0,9959 | **0,9860** | 1 | **terpilih** |

**2016.** Kandidat Tahap 5 (2016-09-01) **dikonfirmasi**. Kandidat ini paling dekat dengan Landsat dan memiliki kejernihan pantai terbaik di jendela ±7 hari.

**2026.** Kandidat Tahap 5 (2026-08-25, cloud cover scene terendah) **tidak dipilih**. Kejernihan pantainya praktis sama dengan 2026-09-04 (0,9859 vs 0,9860). Namun 09-04 lebih dekat ke Landsat (4 vs 6 hari) dan lebih dekat secara musiman dengan Sentinel-2 2016 (DOY 247 vs 245, bukan 237). Ini menunjukkan bahwa *cloud cover* scene saja tidak memadai sebagai kriteria: angka itu mencakup seluruh tile 110 × 110 km, bukan AOI.

## 4. Metadata dan Processing Baseline

| Atribut | 2016 | 2026 |
|---|---|---|
| Platform | Sentinel-2A | Sentinel-2B |
| Tile MGRS / orbit relatif | 49MDN / R089 | 49MDN / R089 |
| Processing baseline (STAC = XML) | **02.12** (diproses ulang 2021-02-12, produsen granule ESRI) | **05.12** |
| CRS sumber | EPSG:32749 (UTM 49S) | EPSG:32749 |
| `BOA_QUANTIFICATION_VALUE` | 10000 | 10000 |
| `BOA_ADD_OFFSET` di XML | **tidak ada** | **−1000** untuk semua band |
| Band diunduh (10 m) | B02, B03, B04, B08 | B02, B03, B04, B08 |
| Band diunduh (20 m) | B11, SCL | B11, SCL |
| Window AOI (tersnap ke grid 20 m) | 998 × 998 px @10 m; 499 × 499 px @20 m | sama |
| Ukuran unduhan | ±5,6 MB | ±5,7 MB |

Band yang diunduh hanya yang diperlukan: B03, B08, B11, dan SCL untuk indeks dan masking, ditambah B02 dan B04 untuk komposit RGB yang diwajibkan di bagian validasi. Aset lain (B01, B05–B07, B8A, B09, B12, AOT, WVP, TCI, dan sebagainya) tidak diunduh. Pembacaan dibatasi pada window AOI dari COG.

## 5. Kondisi Awan dan Kualitas Piksel

Distribusi kelas SCL di dalam AOI (dihitung pada grid 10 m; 989 278 piksel AOI):

| Kelas SCL | 2016 | 2026 | Diperlakukan |
|---|---|---|---|
| 0 No data | 0 | 0 | dibuang |
| 1 Saturated/defective | 0 | 0 | dibuang |
| 2 Dark area pixels | 39 784 | 4 | **dipertahankan** (lihat bawah) |
| 3 Cloud shadow | 7 330 | 2 820 | dibuang |
| 4 Vegetation | 24 350 | 16 346 | dipertahankan |
| 5 Not vegetated | 48 713 | 102 313 | dipertahankan |
| 6 Water | 763 443 | 861 445 | dipertahankan |
| 7 Unclassified | 26 780 | 5 062 | dipertahankan |
| 8 Cloud medium prob. | 2 818 | 1 284 | dibuang |
| 9 Cloud high prob. | 3 566 | 0 | dibuang |
| 10 Thin cirrus | 72 494 | 4 | dibuang |

**Zona pantai** (buffer 300 m garis pantai Landsat):

| | Piksel | Fraksi valid | Cirrus | Bayangan | Awan (8+9) | Dark area |
|---|---|---|---|---|---|---|
| 2016 | 297 610 | **97,94 %** | **0** | 2 658 | 3 416 | 31 458 |
| 2026 | 194 768 | **98,60 %** | 4 | 1 802 | 929 | 0 |

Pengamatan:

- Cirrus 2016 seluruhnya berada di **laut lepas bagian barat laut dan barat**. Tidak satu piksel pun jatuh di zona pantai (`s2_03_scl_valid_mask.png`). Pada komposit RGB, area itu tampak hampir jernih. Kemungkinan SCL baseline 02.12 terlalu konservatif di sana. Piksel tersebut tetap dibuang demi kehati-hatian.
- Kelas 2 (*dark area*) pada 2016 berada di tambak dan mangrove pesisir. Nilai MNDWI-nya bersifat campuran (median 0,168; 72,5 % > 0). Kelas ini dipertahankan karena membuangnya akan melubangi zona garis pantai. Kelas 2 bukan kelas awan dalam spesifikasi SCL.

## 6. Proses Masking dan Preprocessing

Implementasinya ada di `src/sentinel2_preprocessing.py`, dengan urutan berikut:

1. **Pembacaan dan pemeriksaan metadata.** Deskripsi band, CRS (harus EPSG:32749), tag `processing_baseline`, `BOA_QUANTIFICATION_VALUE`, dan offset per band (tag band ditulis saat unduh dari XML). Pipeline menolak berjalan (`ValueError`) bila offset tidak sesuai aturan baseline (§7).
2. **Konversi reflektansi:** `ρ = (DN + BOA_ADD_OFFSET) / 10000`. DN = 0 (NoData produk) menjadi NaN.
3. **Masking SCL** pada 20 m untuk kelas {0, 1, 3, 8, 9, 10}, lalu direplikasi *nearest* ke 10 m. Piksel juga dibuang bila DN B11 = 0.
4. **NoData:** piksel dengan DN = 0 pada band mana pun dibuang (terhitung 0 piksel di window AOI).
5. **Pemeriksaan reflektansi:** piksel dengan ρ > 1 pada band mana pun dianggap non-fisik dan dibuang (2016: 70 piksel, umumnya atap logam terang; 2026: 0). Reflektansi negatif akan dipertahankan dan dicatat, mengikuti aturan Landsat; terhitung 0 piksel.
6. **Clipping AOI:** poligon AOI dirasterisasi pada grid EPSG:32649. Piksel di luar AOI menjadi NaN.
7. **Ekspor:** GeoTIFF float32 (NaN = NoData), mask valid uint8, dan SCL 10 m (255 = di luar AOI).

Statistik reflektansi piksel valid (`outputs/sentinel2/metrics/s2_preprocessing_stats.csv`):

| Band | 2016 median (p1–p99) | 2026 median (p1–p99) |
|---|---|---|
| B02 Blue | 0,070 (0,047–0,175) | 0,095 (0,055–0,189) |
| B03 Green | 0,088 (0,044–0,192) | 0,106 (0,056–0,216) |
| B04 Red | 0,058 (0,025–0,203) | 0,065 (0,036–0,253) |
| B08 NIR | 0,030 (0,020–0,349) | 0,030 (0,023–0,322) |
| B11 SWIR1 | 0,017 (0,012–0,321) | 0,014 (0,010–0,342) |

Rentang kedua tahun sebanding. Ini indikasi bahwa offset 2026 sudah benar: tanpa offset, median B03 2026 akan bernilai 0,206, sekitar dua kali nilai 2016.

## 7. Penanganan BOA_ADD_OFFSET

- Spesifikasi ESA: sejak **processing baseline 04.00** (25 Januari 2022), DN L2A disimpan dengan offset radiometrik `BOA_ADD_OFFSET = −1000`. Elemen ini tercantum di `MTD_MSIL2A.xml` per `band_id`. Produk dengan baseline sebelumnya tidak memiliki offset.
- **MPC menyajikan DN apa adanya**, tanpa harmonisasi. Karena itu koreksi wajib dilakukan pada pipeline ini.
- Nilai offset **dibaca dari XML produk aktual**, bukan diasumsikan:
  - 2016 (02.12): XML **tidak memuat** `BOA_ADD_OFFSET`, sehingga offset = 0.
  - 2026 (05.12): XML memuat −1000 untuk semua band.
- **Pengaman koreksi ganda:**
  1. File raw tidak pernah diubah.
  2. Offset hanya diterapkan di satu fungsi (`dn_to_reflectance`).
  3. Pipeline membandingkan offset XML dengan aturan baseline (`expected_offset`) dan berhenti bila berbeda.
  4. Validasi membuktikan `B03 = (DN + offset)/10000` dengan selisih maksimum 3·10⁻⁸, dan bahwa hasilnya tidak sama dengan versi offset 2× (selisih rata-rata tepat 0,1).

## 8. Harmonisasi Resolusi dan CRS

### 8.1 CRS

EPSG:32749 (UTM 49S) dan EPSG:32649 (UTM 49N) memakai zona, meridian sentral, dan faktor skala yang sama. Perbedaannya hanya pada *false northing* sebesar 10 000 000 m. Harmonisasi dilakukan dengan menggeser `transform.f` sebesar −10 000 000 m: 9 241 720 menjadi −758 280.

Langkah ini **bukan resampling**. Validasi membuktikan bahwa `rasterio.warp.reproject` (nearest) dari raw EPSG:32749 ke grid EPSG:32649 menghasilkan array yang **identik bit-per-bit** (0 piksel berbeda).

### 8.2 Grid analisis

- **Grid 10 m native Sentinel-2:** EPSG:32649, origin (438 120; −758 280), 998 × 998 piksel, identik untuk 2016 dan 2026. Grid ini mencakup AOI sepenuhnya.
- Grid ini **tidak** disnap ke grid Landsat 30 m. Tepi piksel Landsat berada di koordinat …105 (offset 5 m dari kelipatan 10 m), sehingga penyamaan ke grid Landsat akan memaksa resampling pada data sumber. Resampling ke grid Landsat hanya dilakukan sementara untuk perbandingan (§12).

### 8.3 Resolusi (B11 dan SCL 20 m)

| Produk | Metode | Alasan |
|---|---|---|
| B03, B08 (10 m) | tidak di-resample | resolusi asli |
| **B11 → grid 10 m** | **nearest neighbour** (replikasi 2×2) | Grid 20 m dan 10 m sejajar tepat 2:1 (origin sama), sehingga *nearest* = duplikasi tepat. Tidak ada nilai reflektansi sintetis, dan sifat 20 m tetap terlihat jujur sebagai blok 2×2 |
| **SCL → grid 10 m** | **nearest neighbour** | Data kategorikal; interpolasi tidak valid |
| B03 → grid 20 m (produk pembanding) | rata-rata 2×2 | Agregasi area yang konsisten secara fisik untuk MNDWI 20 m native |

**Uji sensitivitas bilinear.** MNDWI dihitung juga dengan B11 hasil interpolasi bilinear. Kesesuaian kelas MNDWI > 0 dengan versi *nearest* adalah 99,15 % (2016) dan 98,93 % (2026), dengan rata-rata |ΔMNDWI| 0,012–0,013. Perbedaannya hanya pada piksel tepi air–darat. Bilinear tidak dipilih karena menciptakan nilai SWIR yang tidak pernah diukur sensor.

> ⚠️ **MNDWI pada grid 10 m bukan informasi 10 m asli.** Resolusi efektifnya tetap **20 m**, dibatasi oleh B11. NDWI (B03 dan B08) adalah satu-satunya indeks dengan resolusi efektif 10 m. Produk `s2_<tahun>_MNDWI_20m.tif` (20 m native) disediakan sebagai acuan. Kesesuaian kelasnya dengan MNDWI grid 10 m yang diagregasi adalah 99,97 % untuk kedua tahun.

Resolusi asli tetap tersedia sebagai data sumber di `dataset/sentinel2/raw/` (10 m dan 20 m, EPSG:32749, DN asli) dan `outputs/sentinel2/preprocessed/s2_<tahun>_SR_20m_native.tif`.

## 9. Hasil NDWI dan MNDWI

Formula yang dipakai:

- NDWI = (B03 − B08) / (B03 + B08) (McFeeters, 1996)
- MNDWI = (B03 − B11) / (B03 + B11) (Xu, 2006)

Keduanya memakai fungsi `src.indices.normalized_difference` yang sama dengan Landsat: pembagi |den| < 10⁻⁶ atau NaN menghasilkan NaN, lalu hasil di-*clip* ke [−1, 1]. Jumlah piksel yang **benar-benar** keluar dari [−1, 1] sebelum *clip* adalah **0** untuk semua indeks, karena tidak ada reflektansi negatif.

| Tahun | Indeks | Grid | Min | Median | Maks | Air (>0) | Luas air >0 (ha) | Otsu | Kesesuaian 0 vs Otsu |
|---|---|---|---|---|---|---|---|---|---|
| 2016 | NDWI | 10 m | −0,743 | 0,446 | 0,727 | 85,2 % | 7 692,6 | 0,132 | 96,7 % |
| 2016 | MNDWI | 10 m (ef. 20 m) | −0,786 | 0,605 | 0,854 | 88,0 % | 7 950,3 | 0,236 | 96,0 % |
| 2016 | MNDWI | 20 m native | −0,665 | 0,606 | 0,853 | 88,1 % | 7 937,1 | 0,240 | 96,0 % |
| 2026 | NDWI | 10 m | −0,736 | 0,519 | 0,702 | 84,1 % | 8 280,4 | 0,177 | 97,3 % |
| 2026 | MNDWI | 10 m (ef. 20 m) | −0,671 | 0,729 | 0,903 | 87,5 % | 8 619,7 | 0,304 | 95,6 % |
| 2026 | MNDWI | 20 m native | −0,525 | 0,730 | 0,899 | 87,5 % | 8 600,2 | 0,307 | 95,7 % |

Sumber: `outputs/sentinel2/metrics/s2_index_stats.csv`. Luas air 2016 dan 2026 **tidak dapat langsung dibandingkan** karena luas valid 2016 lebih kecil 8,2 % (mask cirrus).

### 9.1 Evaluasi threshold MNDWI > 0

- `MNDWI > 0` dipakai sebagai metode awal pembanding agar konsisten dengan Landsat. Mask disimpan sebagai `outputs/sentinel2/masks/s2_<tahun>_<indeks>_zero_water.tif` (0 = darat, 1 = air, 255 = NoData; threshold mentah tanpa morfologi).
- **Threshold terbaik untuk Sentinel-2 belum tentu 0.** Histogram (`s2_05_histogram_threshold.png`) bersifat bimodal dengan lembah lebar dan datar sekitar −0,05 hingga 0,35, yang berisi piksel campuran tambak, lumpur, dan mangrove. Nilai 0 maupun Otsu (0,236 pada 2016; 0,304 pada 2026) sama-sama jatuh di lembah ini.
- Otsu bergeser dari tahun ke tahun (+0,07), sejalan dengan mode air 2026 yang lebih tinggi (median 0,73 vs 0,61). Pergeseran ini konsisten dengan perbedaan kekeruhan dan kondisi air, bukan hanya kesalahan kalibrasi.
- Pilihan threshold memengaruhi 3–4,5 % piksel. Penentuan threshold final untuk Sentinel-2 perlu dievaluasi pada tahap berikutnya, misalnya terhadap titik referensi terverifikasi di `dataset/labels/` atau melalui sensitivitas posisi garis pantai. Tahap ini **tidak** menetapkannya.

### 9.2 Perbandingan visual 2016 vs 2026

`s2_04_classification_2016_2026.png` menunjukkan perubahan yang jelas: struktur **tanggul laut/jalan tol** di selatan AOI muncul sebagai air→darat pada 2026. Ada juga perubahan darat→air (279 ha) dan air→darat (357 ha) pada piksel yang valid di kedua tahun. Angka luas ini **hanya indikatif** dari threshold mentah. Angka tersebut belum memperhitungkan morfologi, pemisahan laut dan tambak, pasang surut, maupun NoData, sehingga **tidak boleh dilaporkan sebagai hasil perubahan garis pantai**.

## 10. Statistik NoData

| | 2016 | 2026 |
|---|---|---|
| Piksel AOI (10 m) | 989 278 | 989 278 |
| Dibuang karena SCL (0, 1, 3, 8, 9, 10) | 86 208 (8,71 %) | 4 108 (0,42 %) |
| Dibuang karena DN = 0 | 0 | 0 |
| Dibuang karena ρ > 1 | 70 | 0 |
| **Total NoData dalam AOI** | **86 278 (8,72 %)** | **4 108 (0,42 %)** |
| **Piksel valid** | **903 000 (91,28 %)** | **985 170 (99,58 %)** |
| NoData di zona pantai 300 m | 6 144 (2,06 %) | 2 735 (1,40 %) |
| Piksel AOI / valid @20 m | 247 460 / 225 307 | 247 460 / 245 816 |
| NoData di raster indeks (termasuk luar AOI) | 93 004 | 10 834 |

NoData **tidak pernah** diklasifikasikan sebagai darat atau air. Nilai 255 pada mask tepat berada di lokasi NaN indeks (§11).

## 11. Tabel Validasi

### 11.1 Validasi dataset (`python -m src.sentinel2_validation`)

Hasil lengkapnya ada di `outputs/sentinel2/metrics/s2_validation_checks.csv`: **66 PASS, 0 FAIL**. Ringkasan per tahun (2016 dan 2026 identik statusnya):

| # | Pemeriksaan | 2016 | 2026 |
|---|---|---|---|
| 1 | Semua raster (13 per tahun) dapat dibuka | PASS | PASS |
| 2 | CRS raw = EPSG:32749; seluruh produk = EPSG:32649 | PASS | PASS |
| 3 | Resolusi 10 m (grid 10 m) dan 20 m (native) | PASS | PASS |
| 4 | Dimensi dan transform konsisten antar-produk (grid 10 m dan 20 m) | PASS | PASS |
| 5 | Harmonisasi CRS = translasi 10 000 000 m; reproject nearest identik (0 piksel beda) | PASS | PASS |
| 6 | Grid 20 m sejajar tepat 2:1 dengan grid 10 m | PASS | PASS |
| 7 | AOI sepenuhnya di dalam extent raster; tidak ada DN 0 | PASS | PASS |
| 8 | Tidak ada piksel SCL buruk yang lolos sebagai valid (0 piksel) | PASS | PASS |
| 9 | Piksel tidak valid = NaN di semua band; piksel valid = finite | PASS | PASS |
| 10 | Reflektansi valid dalam (−0,1; 1] | PASS (0,010–0,997) | PASS (0,008–0,844) |
| 11 | Baseline XML = STAC; offset XML sesuai aturan baseline | PASS | PASS |
| 12 | Offset diterapkan tepat sekali (maks selisih ≤ 3·10⁻⁸) | PASS | PASS |
| 13 | Bukan koreksi ganda | n/a (offset 0) | PASS |
| 14 | NDWI dan MNDWI dihitung ulang secara independen: pola NaN sama, maks selisih ≤ 1,4·10⁻⁷ | PASS | PASS |
| 15 | NDWI dan MNDWI dalam [−1, 1] | PASS | PASS |
| 16 | Mask valid = mask independen (0 piksel beda) | PASS | PASS |
| 17 | Mask klasifikasi: 255 tepat di NaN; kelas {0, 1} = indeks > 0 (3 mask) | PASS | PASS |
| 18 | MNDWI grid 10 m vs 20 m native: kesesuaian kelas ≥ 98 % | PASS (99,97 %) | PASS (99,97 %) |
| 19 | Grid 2016 dan 2026 identik piksel-ke-piksel | PASS | PASS |
| 20 | 6 visualisasi ada dan tidak kosong (juga diperiksa secara visual) | PASS | PASS |

**Verifikasi formula secara independen.** `src/sentinel2_validation.py` tidak memakai fungsi pipeline. Indeks dihitung ulang dengan jalur berbeda:

- DN mentah diubah ke float64.
- Offset dibaca langsung dari XML per `band_id`.
- SCL diperbesar memakai `np.kron`.
- AOI dirasterisasi di CRS sumber EPSG:32749 memakai `rasterize`.

### 11.2 Pengujian kode

| Perintah | Hasil |
|---|---|
| `python tests/sentinel2_test.py` (baru; 6 test sintetis: offset dan NoData, parser XML, kelas SCL, replikasi/agregasi/translasi, NoData≠kelas, aturan seleksi) | **lulus semua** |
| `python tests/smoke_test.py` (lama, regresi Landsat) | **lulus semua** |

### 11.3 Integritas Landsat

Hash SHA-256 diambil sebelum Tahap 6 dan dicek ulang setelahnya. **10/10 file OK (tidak berubah):**

- `dataset/landsat_{2016,2026}/landsat_*_raw_SR_QA.tif`
- `outputs/preprocessed/landsat_*` (4 file)
- `outputs/indices/landsat_*` (4 file)

`git status` juga tidak menunjukkan perubahan pada direktori Landsat, AOI, baseline, transek, maupun zona.

## 12. Perbandingan dengan Dataset Landsat

| Aspek | Landsat 8 OLI C2 L2 | Sentinel-2 L2A |
|---|---|---|
| Tanggal 2016 / 2026 | 2016-09-04 / 2026-08-31 | 2016-09-01 / 2026-09-04 |
| Resolusi Green/NIR/SWIR1 | 30 / 30 / 30 m | 10 / 10 / **20** m |
| CRS / grid | EPSG:32649, 30 m, origin x = 438 105 | EPSG:32649, 10 m, origin x = 438 120 (bergeser 5 m terhadap grid Landsat) |
| Skala | DN·2,75e−5 − 0,2 | (DN + offset)/10000 |
| Masking | QA_PIXEL (fill, dilated cloud, cirrus, cloud, shadow) | SCL (0, 1, 3, 8, 9, 10) |
| Piksel valid AOI | 2016: 99,98 % (QA); 2026: 97,39 % (QA) | 2016: 91,28 %; 2026: 99,58 % |

**Perbandingan kuantitatif MNDWI.** MNDWI Sentinel-2 diagregasi ke grid Landsat 30 m dengan resampling `average` (hanya untuk perbandingan, tidak disimpan). Kedua sisi memakai threshold mentah 0 tanpa morfologi. Sumber: `outputs/sentinel2/metrics/s2_vs_landsat_mndwi.csv`.

| | 2016 | 2026 |
|---|---|---|
| Piksel 30 m valid bersama | 102 228 | 106 798 |
| Korelasi Pearson MNDWI | 0,953 | 0,886 |
| Rata-rata (S2 − Landsat) | −0,067 | +0,122 |
| Fraksi air S2 / Landsat | 88,06 % / 88,22 % | 87,98 % / 87,61 % |
| **Kesesuaian kelas MNDWI > 0** | **97,46 %** | **98,95 %** |
| Air hanya di S2 / hanya di Landsat (px) | 1 219 / 1 382 | 762 / 363 |

Interpretasi:

- Klasifikasi air–darat kedua sensor sangat konsisten (> 97 %).
- Selisih nilai MNDWI absolut (bias −0,07 hingga +0,12) dan korelasi 2026 yang lebih rendah bersumber dari beberapa faktor: perbedaan respons spektral sensor, waktu akuisisi berbeda 3–4 hari dengan kondisi pasang surut dan kekeruhan berbeda, dan pada Landsat 2026 ada kabut tipis di laut barat (terlihat pada `s2_06_vs_landsat_mndwi.png`).
- Ketidaksesuaian kelas terkonsentrasi di tepi tambak, pematang, dan daerah permukiman pesisir. Wilayah ini memang bercampur pada resolusi 30 m, dan di sinilah resolusi Sentinel-2 yang lebih halus memberi nilai tambah.
- Karena bias absolut ini, **threshold dan nilai MNDWI tidak boleh dipertukarkan antar-sensor** tanpa kalibrasi.

## 13. Keterbatasan dan Risiko

1. **Resolusi efektif MNDWI 20 m.** Grid 10 m hanya wadah. Pengukuran posisi garis pantai berbasis MNDWI memiliki ketidakpastian sekitar ±1 piksel 20 m, bukan 10 m. NDWI 10 m bisa menjadi pembanding resolusi penuh.
2. **Processing baseline berbeda (02.12 vs 05.12).** Selain offset, algoritma Sen2Cor dan SCL berbeda antar-baseline. Perbedaan radiometrik residual belum dikoreksi; tidak ada harmonisasi radiometrik relatif (misalnya PIF). SCL 02.12 tampak mendeteksi cirrus secara berlebihan di laut.
3. **Mask cirrus 2016 mengurangi 8,7 % AOI.** Luas air atau perubahan antar-tahun harus dihitung **hanya pada piksel valid di kedua tahun**.
4. **Kelas SCL 2 (*dark area*) dipertahankan.** Pada 2016, 31 458 piksel berada di zona pantai dengan MNDWI campuran. Kelas ini berisiko bila ternyata bayangan, tetapi pemeriksaan RGB menunjukkan tambak dan mangrove.
5. **Pasang surut belum diketahui** untuk keempat waktu akuisisi (02:35–02:59 UTC), sama seperti pada Landsat. Ini sumber ketidakpastian posisi garis pantai yang belum terkuantifikasi.
6. **Threshold MNDWI > 0 belum dioptimalkan** untuk Sentinel-2. Otsu berbeda 0,24–0,30 dan memengaruhi 3–4,5 % piksel (§9.1).
7. **SCL** adalah klasifikasi otomatis. Awan tipis dan bayangan kecil yang tidak terdeteksi masih mungkin ada; pemeriksaan dilakukan secara visual dan tidak ditemukan pada zona pantai.
8. **Aturan seleksi citra direvisi** pada tahap ini (§3.2). Ambang `coast_clear ≥ 0,95`, jendela ±7 hari, dan toleransi 0,005 adalah pilihan metodologis yang terdokumentasi di `src/sentinel2_config.py`.
9. Zona pantai untuk seleksi memakai **garis pantai Landsat Tahap 4** sebagai acuan (buffer 300 m). Bila garis pantai Landsat direvisi, skor kandidat bisa sedikit berubah.

## 14. Keputusan

**Dataset Sentinel-2 2016 (2016-09-01) dan 2026 (2026-09-04) dinyatakan LAYAK digunakan pada tahap berikutnya**, dengan syarat:

- Perhitungan lintas tahun dibatasi pada piksel valid di kedua tahun.
- MNDWI diperlakukan sebagai produk beresolusi efektif 20 m.
- Threshold air–darat Sentinel-2 dievaluasi tersendiri dan tidak langsung disamakan dengan Landsat.
- Ketidakpastian pasang surut dan perbedaan baseline dicantumkan dalam pelaporan hasil.

Alasan kelayakan:

- Kualitas piksel zona pantai sangat baik (≥ 97,9 % valid).
- Tanggal sangat dekat dengan Landsat (3–4 hari) dan dengan musim yang sama.
- Metadata dan offset terverifikasi dari XML resmi.
- Harmonisasi CRS tanpa resampling.
- Seluruh 66 pemeriksaan validasi lulus.
- Klasifikasi konsisten > 97 % dengan Landsat yang telah tervalidasi.

---

## Lampiran A — Cara Mereproduksi

```bash
.venv/Scripts/python.exe -m src.sentinel2_acquisition          # verifikasi kandidat + unduh window AOI
.venv/Scripts/python.exe -m src.sentinel2_preprocessing        # reflektansi, masking, grid, NDWI/MNDWI, mask, vs Landsat
.venv/Scripts/python.exe -m src.sentinel2_figures              # 6 visualisasi
.venv/Scripts/python.exe -m src.sentinel2_validation           # 66 pemeriksaan
.venv/Scripts/python.exe tests/sentinel2_test.py
.venv/Scripts/python.exe tests/smoke_test.py
```

Catatan: `--candidates-only` hanya menjalankan verifikasi kandidat. Menjalankan ulang akuisisi akan menimpa `documentation/sentinel2_*.csv` dan file raw Sentinel-2 (tidak menyentuh Landsat). Ketersediaan katalog MPC dapat berubah seiring waktu.

## Lampiran B — File Baru dan Perubahan

**Diubah:**

- `src/sentinel2_config.py`: tambah parameter seleksi `MIN_COAST_CLEAR_FRACTION`, `DATE_WINDOW_DAYS`, `COAST_CLEAR_TOL`.
- `src/sentinel2_acquisition.py`: aturan seleksi direvisi (§3.2), dan `BOA_ADD_OFFSET` dicatat per band (tag band GeoTIFF dan CSV) beserta penanda ada/tidaknya di XML.

**Baru (kode dan test):**

- `src/sentinel2_preprocessing.py`
- `src/sentinel2_figures.py`
- `src/sentinel2_validation.py`
- `tests/sentinel2_test.py`

**Baru (dokumentasi):**

- `documentation/stage_6_sentinel2_dataset_validation_report.md` (laporan ini)
- `documentation/sentinel2_scene_candidates.csv`
- `documentation/sentinel2_metadata.csv`

**Baru (data, ±12 MB):** `dataset/sentinel2/raw/{2016,2026}/`, masing-masing berisi `s2_<tahun>_raw_10m.tif`, `s2_<tahun>_raw_20m.tif`, `s2_<tahun>_stac_item.json`, dan `s2_<tahun>_product_metadata.xml`.

**Baru (keluaran, ±35 MB):** `outputs/sentinel2/`

- `preprocessed/`: 10 file (SR 10 m, SR 20 m native, mask valid 10/20 m, SCL 10 m per tahun)
- `indices/`: NDWI, MNDWI, dan MNDWI_20m per tahun (6 file)
- `masks/`: `*_zero_water.tif` (6 file)
- `metrics/`: `s2_preprocessing_stats.csv`, `s2_index_stats.csv`, `s2_vs_landsat_mndwi.csv`, `s2_validation_checks.csv`
- `figures/`:
  - `s2_01_rgb_2016_2026.png`
  - `s2_02_ndwi_mndwi.png`
  - `s2_03_scl_valid_mask.png`
  - `s2_04_classification_2016_2026.png`
  - `s2_05_histogram_threshold.png`
  - `s2_06_vs_landsat_mndwi.png`

**Tidak disentuh:** seluruh dataset dan keluaran Landsat, `aoi/`, `outputs/shoreline/`, `documentation/metadata.csv`, dan label. `documentation/stage_5_sentinel2_and_pcd_completeness_audit.md` sudah berstatus *modified* sebelum Tahap 6 dimulai dan tidak diubah oleh tahap ini.
