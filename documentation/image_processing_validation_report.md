# Validasi Pengolahan Citra Tahap 4 — CoastWatch AI

> Dokumen ini merupakan audit Tahap 4 (preprocessing, NDWI/MNDWI, segmentasi, dan peta) untuk Landsat 8 OLI 2016 dan 2026 di AOI Timbulsloko, Demak. Audit dilakukan terhadap kode dan keluaran aktual, bukan terhadap klaim laporan sebelumnya. Tidak ada unduhan data, penggantian data utama, perubahan AOI/baseline/transek/zona, perubahan raster sumber, penghapusan file, pelatihan Random Forest, commit, atau push dalam Tahap 4.
>
> Basis bukti utama: `C:\Users\thopa\AppData\Local\Temp\opencode\tahap4_audit.json`, CSV di `outputs/metrics/`, raster di `outputs/preprocessed/`, `outputs/indices/`, `outputs/masks/`, serta 14 berkas visual di `outputs/visualization/image_processing/` dan `manifest.csv`. Angka desimal di tabel memakai koma; nilai ambang presisi di dalam kode/blok ditulis dengan titik agar sesuai keluaran mesin.

## 1. Ringkasan

Tahap 4 **selesai secara teknis**: seluruh perhitungan NDWI/MNDWI, ambang, morfologi, mask, statistik luas, dan peta telah diaudit ulang terhadap raster aktual. Tidak ditemukan kesalahan pada formula, pemetaan band, grid, penanganan NoData, atau aritmetika luas. Namun, hasil tidak boleh ditafsirkan sebagai akurasi kuantitatif karena tidak ada ground truth independen, dan terdapat dua masalah penggunaan yang harus diperbaiki sebelum Tahap 5: (1) Otsu tidak layak sebagai metode utama, terutama pada 2026; (2) baris `sea` pada `area_change_2016_2026.csv` tidak boleh dipakai sebagai neraca perubahan daratan/perairan karena merupakan artefak definisi komponen terhubung terbesar.

**Angka utama metode primer MNDWI > 0 (mask setelah pembersihan morfologi):**

| Uraian | 2016 | 2026 |
|---|---:|---:|
| Piksel valid di AOI | 109.901 (99,9482%) | 107.060 (97,3644%) |
| Luas valid | 9.891,09 ha | 9.635,40 ha |
| Perairan | 97.479 px = **8.773,11 ha** (88,6971% valid) | 93.044 px = **8.373,96 ha** (86,9083% valid) |
| Daratan | 12.422 px = **1.117,98 ha** (11,3029% valid) | 14.016 px = **1.261,44 ha** (13,0917% valid) |
| NoData di dalam AOI | 57 px | 2.898 px |
| NoData total (termasuk luar AOI) | 988 px | 3.829 px |

**Perubahan 2016 → 2026:**

- Selisih luas perairan semua piksel valid: **399,15 ha** (2016 lebih luas).
- Perubahan bersih pada piksel valid bersama (2016 ∩ 2026): kehilangan air **174,06 ha** = perairan→daratan 369,72 ha dikurangi daratan→perairan 195,66 ha.
- Rekonsiliasi: **399,15 = 174,06 + 225,09 ha**, yaitu 2.501 px perairan 2016 yang menjadi NoData pada 2026 (225,09 ha).
- Karena kelas sebenarnya dari 2.501 px tersebut tidak diketahui, perubahan air berada pada rentang ekstrem sekitar **138,5–399,2 ha**; angka 174,06 ha adalah hasil pada piksel valid bersama, bukan kebenaran mutlak. Lihat §6.3.

**Keputusan metode:**

- **NDWI benar secara formula** `(Green − NIR)/(Green + NIR)`, tetapi mengalami saturasi +1 pada 60,04% (2016) dan 53,05% (2026) piksel valid. NDWI hanya layak sebagai pembanding, bukan metode utama.
- **MNDWI benar secara formula** `(Green − SWIR1)/(Green + SWIR1)` dan jauh lebih stabil: saturasi +1 hanya 0,24% (2016) dan 0,016% (2026). **MNDWI > 0 layak menjadi metode utama**, dengan catatan morfologi dan NoData.
- **Otsu tidak layak menjadi metode utama.** Pada 2026, ambang MNDWI Otsu 0,3164 mengklasifikasikan sebagian laut terbuka di barat sebagai daratan; luas air turun menjadi 7.091,91 ha (1.282,05 ha lebih rendah dari MNDWI > 0). Otsu tetap didokumentasikan sebagai pembanding yang ditolak.
- **Mask laut bukan mask perairan total.** Pada 2026, laut hanya 7.507,89 ha dari total air 8.373,96 ha; 866,07 ha (10,34%) adalah air non-laut, terutama di belakang tanggul/tol. Baris `sea` pada `area_change_2016_2026.csv` menunjukkan +935,82 ha “daratan”, tetapi sebagian besar adalah efek definisi, bukan daratan baru.
- **Peta terverifikasi:** 14/14 berkas visual di `outputs/visualization/image_processing/` lulus pemeriksaan non-blank, dimensi, variasi warna, dan konsistensi legenda dengan raster; rincian hash ada di `manifest.csv`.

**Rekap status:** **20 PASS, 13 WARNING, 2 FAIL, 5 NOT VERIFIED**. Kedua FAIL adalah kegagalan kelayakan/penggunaan metode (Otsu dan baris `sea`), bukan kegagalan formula atau mask primer. Tahap 4 dinyatakan selesai dengan catatan; kelayakan Tahap 5 dibahas di §11.

## 2. Implementasi preprocessing

### 2.1 Sumber, grid, dan identitas citra

| Item | 2016 | 2026 |
|---|---|---|
| Scene ID | `LC08_L2SP_120065_20160904_20200906_02_T1` | `LC08_L2SP_120065_20260831_20260911_02_T1` |
| Sensor/produk | Landsat 8 OLI, Collection 2 Level-2 Surface Reflectance, Tier 1 | Landsat 8 OLI, Collection 2 Level-2 Surface Reflectance, Tier 1 |
| Tanggal akuisisi | 4 September 2016 | 31 Agustus 2026 |
| Path/Row | 120/065 | 120/065 |
| Grid | 333 × 333 piksel | 333 × 333 piksel |
| Ukuran piksel | 30 m | 30 m |
| CRS | EPSG:32649 (WGS 84 / UTM 49N) | EPSG:32649 |
| Transform | `(30, 0, 438105, 0, -30, -758295)` | identik |
| Piksel di dalam AOI | 109.958 | 109.958 |
| Piksel di luar AOI | 931 | 931 |

Grid kedua tahun **identik** (CRS, transform, lebar, tinggi). Tidak ada reproyeksi atau resampling dalam pipeline; kedua scene memang berada pada grid UTM 49N yang sama. Pemeriksaan ini adalah PASS (P01).

### 2.2 Scaling dan QA

Kode `src/preprocessing.py` melakukan:

1. `SR = DN × 0,0000275 + (−0,2)` untuk band `SR_B2`–`SR_B7`.
2. `DN == 0` pada band mana pun diubah menjadi `NaN` (bukan dianggap reflektansi nol).
3. Mask QA_PIXEL memakai bit 0–4: fill, dilated cloud, cirrus, cloud, cloud shadow.
4. AOI dipotong memakai poligon `aoi/timbulsloko.geojson`.
5. Piksel dengan reflektansi > 1 pada band mana pun dianggap nonfisik dan dikeluarkan.
6. Piksel yang tidak valid dibuat `NaN` pada **semua** band, lalu disimpan sebagai `landsat_<tahun>_valid_mask.tif`.

Tabel QA dan validitas di dalam AOI:

| Komponen | 2016 | 2026 |
|---|---:|---:|
| Fill | 0 | 0 |
| Dilated cloud | 0 | 1.486 |
| Cirrus | 0 | 0 |
| Cloud | 15 | 581 |
| Cloud shadow | 0 | 1.566 |
| **Union bit QA bermasalah** | **15** | **2.890** |
| DN = 0 pada minimal satu band | 3 | 1 |
| Reflektansi nonfisik > 1 | 39 | 7 |
| **Total tidak valid di dalam AOI** | **57** | **2.898** |
| Piksel valid | 109.901 | 107.060 |
| Fraksi valid terhadap AOI | 99,9482% | 97,3644% |

Catatan penting:

- Kolom cloud, dilated cloud, dan cloud shadow **saling tumpang tindih**. Pada 2026, 1.486 + 581 + 1.566 = 3.633, tetapi union-nya hanya 2.890. Jangan menjumlahkan kolom individual.
- Total tidak valid 57 (2016) dan 2.898 (2026) adalah union QA + DN nol + nonfisik; pada kedua tahun penjumlahan komponen tersebut tepat sama dengan total, sehingga tidak ada tumpang tindih tambahan yang terlewat.
- Dari 57 px 2016: 15 cloud, 3 DN nol, 39 nonfisik. Dari 2.898 px 2026: 2.890 union QA, 1 DN nol, 7 nonfisik.
- NoData di luar AOI sebanyak 931 px pada kedua tahun; total NoData menjadi 988 (2016) dan 3.829 (2026).
- `negative_sr_pixels_kept` = 66.119 (2016) dan 58.659 (2026): piksel dengan **minimal satu band** bernilai negatif tetap dipertahankan. Ini keputusan sadar karena reflektansi negatif kecil sering muncul di air gelap setelah koreksi atmosfer, tetapi konsekuensinya perlu dicatat (lihat §3.3 dan W04).

### 2.3 Valid mask dan NoData

Audit membandingkan valid mask tersimpan dengan logika independen:

- `preprocessed_nan_all_bands_equals_invalid = true`
- `preprocessed_any_nan_equals_invalid = true`
- `valid_mask_exact = true`

Artinya, setiap piksel yang tidak valid menjadi `NaN` pada seluruh band, dan tidak ada piksel valid yang memiliki `NaN` pada salah satu band. Mask segmentasi memakai nilai `255` untuk NoData; nilai ini **tidak** termasuk kelas daratan (0) atau perairan (1). Semua statistik luas hanya menghitung piksel 0/1 dan membagi dengan jumlah piksel valid, bukan dengan seluruh AOI. Ini adalah PASS (P05, P06).

Satu detail implementasi yang perlu dipahami: `to_class_raster()` menulis `255` untuk semua piksel yang tidak valid, termasuk 931 px di luar AOI. Karena itu, legenda peta menyebut “NoData total” dan kotak statistik menyebut “NoData dalam AOI”; keduanya bukan angka yang sama. Peta tidak mewarnai NoData sebagai daratan atau perairan.

## 3. Validasi NDWI dan MNDWI

### 3.1 Formula dan pemetaan band

Urutan band pada raster preprocessed adalah:

```text
[SR_B2, SR_B3, SR_B4, SR_B5, SR_B6, SR_B7]
  Blue   Green  Red    NIR    SWIR1  SWIR2
```

Kode `src/indices.py` menetapkan:

```python
GREEN, NIR, SWIR1 = 1, 3, 4
```

Sehingga:

```text
NDWI  = (SR_B3 − SR_B5) / (SR_B3 + SR_B5)
MNDWI = (SR_B3 − SR_B6) / (SR_B3 + SR_B6)
```

| Indeks | Formula | Band | Indeks 0-based | Band raster |
|---|---|---|---|---|
| NDWI | `(Green − NIR)/(Green + NIR)` | B3, B5 | 1, 3 | `SR_B3`, `SR_B5` |
| MNDWI | `(Green − SWIR1)/(Green + SWIR1)` | B3, B6 | 1, 4 | `SR_B3`, `SR_B6` |

Pemetaan ini **benar**. Tidak ada tertukar dengan B4 (Red) atau B7 (SWIR2). PASS (P02).

### 3.2 Hasil numerik dan reproduksibilitas

Audit menghitung ulang indeks dari raster preprocessed dan membandingkannya dengan raster indeks tersimpan:

- Raster NDWI/MNDWI tersimpan **identik** dengan hasil formula float32 (`indices_exact = true`, `max_abs_diff = 0`).
- Perbedaan maksimum pada uji independen float64 adalah ≤ **4,7 × 10⁻⁷** setelah clipping; perbedaan ini hanya presisi float32 dan tidak material.
- Tidak ada denominator nol. Nilai |denominator| minimum:

| Indeks | 2016 | 2026 |
|---|---:|---:|
| NDWI | 0,008787 | 0,010658 |
| MNDWI | 0,007330 | 0,021657 |

- Tidak ada piksel dengan `|den| < 10⁻⁶`, tidak ada denominator negatif, dan tidak ada pembagi yang mendekati nol. Penanganan `abs(den) < 1e-6 → NaN` di kode benar dan tidak terpicu pada data ini. PASS (P09).
- Rentang rasio mentah sebelum clipping:
  - NDWI 2016: −3,5331 sampai +2,4720; 2026: −1,7947 sampai +2,1546.
  - MNDWI 2016: −4,0368 sampai +1,1598; 2026: −1,4568 sampai +1,0780.
  - Semua nilai di luar [−1, +1] dipotong ke batas. Raster akhir tidak memiliki nilai di luar [−1, +1]. PASS (P10).

Statistik indeks setelah clipping:

| Indeks | Tahun | Min | Max | Mean | Median | Nilai +1 | Nilai −1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| NDWI | 2016 | −1,0000 | +1,0000 | 0,6917 | 1,0000 | 65.981 (60,0368%) | 15 (0,0136%) |
| NDWI | 2026 | −1,0000 | +1,0000 | 0,6978 | 1,0000 | 56.800 (53,0544%) | 2 (0,0019%) |
| MNDWI | 2016 | −1,0000 | +1,0000 | 0,5630 | 0,6584 | 264 (0,2402%) | 15 (0,0136%) |
| MNDWI | 2026 | −1,0000 | +1,0000 | 0,4698 | 0,5666 | 17 (0,0159%) | 2 (0,0019%) |

### 3.3 Saturasi NDWI dan reflektansi negatif

NDWI mengalami saturasi +1 yang sangat besar:

- 2016: **65.981 dari 109.901** piksel valid (60,0368%).
- 2026: **56.800 dari 107.060** piksel valid (53,0544%).

Penyebabnya bukan kesalahan formula. Pada air gelap, reflektansi NIR dari produk Surface Reflectance dapat bernilai negatif setelah koreksi atmosfer. Jika NIR negatif, maka `(Green − NIR) > (Green + NIR)`, sehingga rasio > 1 dan dipotong menjadi +1. Saturasi ini menghilangkan kontras di dalam kelas air: NDWI tidak dapat membedakan air jernih, air keruh, dan permukaan basah yang semuanya memiliki NIR rendah/negatif. Untuk threshold > 0, NDWI masih dapat memisahkan air dari daratan secara kasar, tetapi tidak layak untuk analisis kuantitatif atau sub-kelas air.

MNDWI jauh lebih stabil karena SWIR1 lebih jarang negatif dan lebih kecil pengaruhnya: saturasi +1 hanya 264 px (2016) dan 17 px (2026). Ini adalah alasan empiris utama memilih MNDWI sebagai indeks primer.

Namun, perlu dicatat bahwa 66.119 px (2016) dan 58.659 px (2026) memiliki **minimal satu band negatif** dan tetap dipertahankan. Ini bukan bug, tetapi merupakan keterbatasan produk SR dan pilihan QC yang konservatif. Jika suatu saat dilakukan analisis sensitif, perlu diuji apakah masking reflektansi negatif mengubah luas air secara material; untuk Tahap 4, hasil yang ada dipertahankan agar konsisten dengan data dan metode yang telah ditetapkan.

**Kesimpulan §3:** formula NDWI dan MNDWI benar, pemetaan band benar, penanganan denominator dan clipping benar, dan raster tersimpan reproducible. NDWI benar secara matematis tetapi mengalami saturasi berat; MNDWI lebih layak sebagai indeks utama. PASS (P02, P03, P07, P08, P09, P10); WARNING (W03, W04).

## 4. Validasi metode segmentasi

### 4.1 Implementasi ambang dan morfologi

`src/segmentation.py` menghitung:

```python
w = valid & (index > threshold)
# opening 3×3, lalu closing 3×3, dengan padding edge
# remove_small_objects(max_size=9)  -> objek < 10 px hilang
# remove_small_holes(max_size=9)    -> lubang < 10 px hilang
w = w & valid
```

Kelas raster: `0 = daratan`, `1 = perairan`, `255 = NoData`. Mask yang disimpan adalah mask **setelah** pembersihan morfologi (`clean=True`), bukan mask ambang mentah. Ini penting karena beberapa angka di CSV tidak akan sama dengan mask mentah.

Audit membandingkan setiap mask tersimpan dengan `water_mask(index, threshold, clean=True)`:

- `saved_equals_clean = true` untuk seluruh 8 kombinasi (NDWI/MNDWI × Otsu/zero × 2016/2026).
- `saved_equals_raw = false` untuk seluruh kombinasi, sesuai desain.
- Tidak ada mask yang menyimpan hasil ambang mentah secara tidak sengaja.

PASS (P12).

### 4.2 Hasil mask utama MNDWI > 0

| Tahun | Valid (px/ha) | Perairan (px/ha) | Perairan % valid | Daratan (px/ha) | Daratan % valid | NoData total |
|---|---:|---:|---:|---:|---:|---:|
| 2016 | 109.901 / 9.891,09 | 97.479 / **8.773,11** | **88,6971%** | 12.422 / **1.117,98** | 11,3029% | 988 px |
| 2026 | 107.060 / 9.635,40 | 93.044 / **8.373,96** | **86,9083%** | 14.016 / **1.261,44** | 13,0917% | 3.829 px |

Angka ini dihitung dari piksel 0/1 pada mask; 255 tidak dihitung. Jika memakai seluruh AOI (109.958 px), fraksi air 2016 adalah 88,6511% dan 2026 84,6178%; angka ini lebih rendah karena 2.898 px 2026 adalah NoData, bukan karena seluruh NoData dianggap daratan. Dalam laporan, gunakan “% valid” untuk perbandingan metode dan “% AOI” hanya dengan catatan NoData.

Komponen air:

| Tahun | Komponen mentah | Komponen bersih | Komponen terbesar bersih | Objek < 10 px (mentah) |
|---|---:|---:|---:|---:|
| 2016 | 63 | 9 | 96.313 px / 8.668,17 ha | 49 |
| 2026 | 80 | 15 | 83.421 px / 7.507,89 ha | 52 |

### 4.3 Efek morfologi terhadap mask

| Indeks/ambang | Tahun | Air mentah (px/ha) | Air bersih (px/ha) | Dihapus (px/ha) | Ditambah (px/ha) | Netto (ha) |
|---|---:|---:|---:|---:|---:|---:|
| MNDWI > 0 | 2016 | 97.500 / 8.775,00 | 97.479 / 8.773,11 | 1.124 / 101,16 | 1.103 / 99,27 | **−1,89** |
| MNDWI > 0 | 2026 | 93.733 / 8.435,97 | 93.044 / 8.373,96 | 1.373 / 123,57 | 684 / 61,56 | **−62,01** |
| NDWI > 0 | 2016 | 92.617 / 8.335,53 | 92.199 / 8.297,91 | 1.765 / 158,85 | 1.347 / 121,23 | −37,62 |
| NDWI > 0 | 2026 | 90.224 / 8.120,16 | 89.299 / 8.036,91 | 1.561 / 140,49 | 636 / 57,24 | −83,25 |
| NDWI Otsu | 2016 | 83.567 / 7.521,03 | 82.206 / 7.398,54 | 2.106 / 189,54 | 745 / 67,05 | −122,49 |
| NDWI Otsu | 2026 | 82.515 / 7.426,35 | 81.521 / 7.336,89 | 1.443 / 129,87 | 449 / 40,41 | −89,46 |
| MNDWI Otsu | 2016 | 92.949 / 8.365,41 | 92.640 / 8.337,60 | 1.478 / 133,02 | 1.169 / 105,21 | −27,81 |
| MNDWI Otsu | 2026 | 79.855 / 7.186,95 | 78.799 / 7.091,91 | 2.035 / 183,15 | 979 / 88,11 | −95,04 |

Efek morfologi 2026 pada MNDWI > 0 adalah **−62,01 ha**, jauh lebih besar daripada 2016 (−1,89 ha). Angka ini bukan kesalahan, tetapi konsekuensi opening/closing 3×3 dan pembuangan objek/lubang < 10 px (≤0,81 ha) pada perairan yang terfragmentasi oleh tambak, jalan, dan bayangan. Karena itu:

- Semua statistik dan peta harus menyebut “mask setelah pembersihan morfologi”.
- Jangan membandingkan angka CSV dengan mask ambang mentah.
- Efek morfologi 2026 perlu dimasukkan ke ketidakpastian; tanpa ground truth, tidak dapat ditentukan apakah pembersihan membuang air nyata atau noise.

WARNING (W06).

### 4.4 Mask laut (largest connected component)

`sea_mask()` mengambil komponen air terhubung terbesar dengan konektivitas 8. Mask ini **bukan** mask perairan total.

| Tahun | Laut (px/ha) | Air non-laut (px/ha) | Laut % air total | Komponen air |
|---|---:|---:|---:|---:|
| 2016 | 96.313 / 8.668,17 | 1.166 / 104,94 | 98,80% | 9 |
| 2026 | 83.421 / 7.507,89 | 9.623 / 866,07 | 89,66% | 15 |

Pada 2016, air non-laut hanya 104,94 ha (1,20% air). Pada 2026, air non-laut mencapai **866,07 ha (10,34% air)**, terutama di sisi selatan/belakang tanggul/tol. Ini bukan kehilangan air; ini perubahan konektivitas pada resolusi 30 m.

Diagnostik 2026:

- Komponen air terbesar mentah: 91.767 px = 8.259,03 ha.
- Komponen air terbesar bersih: 83.421 px = 7.507,89 ha.
- Selisih: **−8.346 px = −751,14 ha**.
- Blok terputus terbesar: 8.539 px = 768,51 ha.
  - 8.004 px = 720,36 ha (**93,74%**) masih berupa air bersih, tetapi menjadi komponen non-laut.
  - 535 px = 48,15 ha menjadi daratan bersih.
  - 0 px menjadi NoData.
  - 7.582 px (**88,79%**) berada di dalam zona tanggul/tol DRAFT.

Artinya, sebagian besar penurunan “laut” 2026 adalah efek definisi komponen terbesar, bukan air yang hilang. Untuk neraca daratan/perairan, gunakan mask perairan total (MNDWI > 0), bukan mask laut. Untuk garis pantai terluar, mask laut masih dapat dipakai, tetapi tidak boleh dibandingkan langsung dengan 2016 tanpa memperhitungkan air non-laut dan NoData.

PASS untuk implementasi (P15); WARNING untuk interpretasi (W07); FAIL untuk penggunaan baris `sea` sebagai neraca daratan/perairan (F02).

## 5. Perbandingan NDWI, MNDWI, dan Otsu

### 5.1 Luas perairan menurut indeks dan ambang

Semua angka memakai mask setelah pembersihan morfologi:

| Indeks | Ambang | Air 2016 (ha) | Air 2026 (ha) | % valid 2016 | % valid 2026 | Catatan |
|---|---:|---:|---:|---:|---:|---|
| NDWI | 0 | 8.297,91 | 8.036,91 | 83,8928 | 83,4102 | pembanding; saturasi berat |
| **MNDWI** | **0** | **8.773,11** | **8.373,96** | **88,6971** | **86,9083** | **metode utama** |
| NDWI | Otsu 0,4102 / 0,4180 | 7.398,54 | 7.336,89 | 74,80 | 76,1452 | pembahasan |
| MNDWI | Otsu 0,2695 / 0,3164 | 8.337,60 | 7.091,91 | 84,2940 | 73,6027 | pembahasan; ditolak |

### 5.2 Mengapa Otsu ditolak sebagai metode utama

Ambang Otsu presisi yang dihitung ulang secara independen:

| Tahun | Indeks | Ambang Otsu | Persentil piksel di bawah ambang | Ambang CSV (4 desimal) |
|---:|---|---:|---:|---:|
| 2016 | NDWI | 0,41015625 | 23,9616% | 0,4102 |
| 2016 | MNDWI | 0,26953125 | 15,4248% | 0,2695 |
| 2026 | NDWI | 0,41796875 | 22,9264% | 0,4180 |
| 2026 | MNDWI | 0,31640625 | 25,4110% | 0,3164 |

Otsu menghasilkan ambang yang **rendah** (persentil 15–25%), bukan ambang di lembah histogram. Histogram MNDWI memiliki mode darat sekitar −0,25 dan mode air sekitar +0,75, tetapi kelas air sangat dominan (sekitar 87–89% piksel valid). Otsu meminimalkan varians intra-kelas, sehingga ambang tertarik ke bagian bawah distribusi air dan memotong sebagian kelas air; pada 2026 efeknya terlihat sebagai laut terbuka di barat yang diklasifikasikan darat.

Dampak kuantitatif:

- 2016 NDWI Otsu mengklasifikasikan 9.050 px (9,77% dari 92.617 px NDWI > 0 mentah) sebagai daratan; MNDWI Otsu 4.551 px (4,67% dari 97.500 px).
- 2026 NDWI Otsu mengklasifikasikan 7.709 px (8,54% dari 90.224 px); MNDWI Otsu **13.878 px (14,81% dari 93.733 px)**.
- Luas air MNDWI Otsu 2026 = 7.091,91 ha, yaitu **1.282,05 ha lebih rendah** daripada MNDWI > 0 (8.373,96 ha).
- Secara visual (Gambar 14), Otsu 2026 mewarnai sebagian laut terbuka di barat sebagai daratan. Ini tidak masuk akal secara fisik untuk laut terbuka dan merupakan bukti kuat bahwa Otsu tidak boleh dipakai sebagai metode utama.

Otsu tetap berguna sebagai pembanding dan untuk menunjukkan mengapa ambang 0 lebih stabil. Namun, Otsu **tidak layak** menjadi dasar segmentasi final. WARNING (W05); FAIL kelayakan metode (F01).

### 5.3 NDWI versus MNDWI

Pada ambang 0 dan mask bersih:

| Tahun | Kesepakatan piksel | NDWI air / MNDWI darat | NDWI darat / MNDWI air | Piksel valid |
|---|---:|---:|---:|---:|
| 2016 | **94,9081%** | 158 px | 5.438 px | 109.901 |
| 2026 | **96,1283%** | 200 px | 3.945 px | 107.060 |

- Perbedaan utama adalah **5.438 px (2016)** dan **3.945 px (2026)** yang oleh MNDWI dianggap air tetapi oleh NDWI dianggap darat. Pola ini konsisten dengan air keruh: NIR lebih tinggi daripada Green (NDWI ≤ 0), tetapi SWIR1 lebih rendah daripada Green (MNDWI > 0). MNDWI lebih sensitif terhadap air keruh, yang menjadi objek utama di Tembok Laut/Timbulsloko.
- Perbedaan sebaliknya kecil: 158 px (2016) dan 200 px (2026). Ini kemungkinan piksel campuran/tepi atau noise; tanpa ground truth tidak dapat dipastikan.
- NDWI saturasi +1 pada 60,04%/53,05% piksel, sedangkan MNDWI +1 hanya 0,24%/0,016%. NDWI kehilangan dinamika di dalam air; perbedaan MNDWI−NDWI di laut negatif bukan karena NDWI “lebih basah”, tetapi karena NDWI mentok di +1. Peta selisih di Gambar 05/06 harus dibaca dengan pengertian ini.

**Kesimpulan §5:** MNDWI > 0 paling layak sebagai metode utama; NDWI > 0 adalah pembanding yang lebih konservatif dan mengalami saturasi; Otsu tidak layak menjadi metode utama. PASS (P11, P13, P17); WARNING (W03, W05, W13); FAIL (F01).

## 6. Statistik luas daratan dan perairan

### 6.1 Luas per tahun (MNDWI > 0, mask bersih)

| Tahun | Valid (ha) | Perairan (ha) | Daratan (ha) | Air % valid | Air % AOI | NoData dalam AOI (px) |
|---|---:|---:|---:|---:|---:|---:|
| 2016 | 9.891,09 | 8.773,11 | 1.117,98 | 88,6971% | 88,6511% | 57 |
| 2026 | 9.635,40 | 8.373,96 | 1.261,44 | 86,9083% | 84,6178% | 2.898 |

Catatan: “Air % AOI” memakai denominator 109.958 px; angka ini lebih rendah dari “% valid” karena NoData tidak dihitung sebagai daratan maupun perairan.

### 6.2 Tabel transisi 2016 → 2026

| Transisi | Piksel | Hektar |
|---|---:|---:|
| Perairan → perairan | 90.870 | 8.178,30 |
| Perairan → daratan | 4.108 | 369,72 |
| Perairan → NoData | 2.501 | 225,09 |
| Daratan → perairan | 2.174 | 195,66 |
| Daratan → daratan | 9.853 | 886,77 |
| Daratan → NoData | 395 | 35,55 |
| NoData → perairan | 0 | 0,00 |
| NoData → daratan | 55 | 4,95 |
| NoData → NoData | 933 | 83,97 |
| **Piksel valid bersama** | **107.005** | **9.630,45** |

Konsistensi:

- Perairan 2016: 90.870 + 4.108 + 2.501 = 97.479 px.
- Daratan 2016: 2.174 + 9.853 + 395 = 12.422 px.
- NoData 2016: 0 + 55 + 933 = 988 px.
- Perairan 2026: 90.870 + 2.174 + 0 = 93.044 px.
- Daratan 2026: 4.108 + 9.853 + 55 = 14.016 px.
- NoData 2026: 2.501 + 395 + 933 = 3.829 px.

Tabel transisi mencakup seluruh grid 333 × 333 = 110.889 px, termasuk 931 px di luar AOI yang selalu NoData pada kedua tahun. Karena itu total baris adalah 110.889, bukan 109.958; angka 107.005 px adalah piksel valid bersama (tanpa NoData). Tidak ada piksel yang hilang atau ganda. PASS (P16).

### 6.3 Neraca perubahan dan pengaruh NoData

- Selisih air semua piksel valid: 8.773,11 − 8.373,96 = **399,15 ha**.
- Perubahan bersih pada piksel valid bersama: 369,72 − 195,66 = **174,06 ha kehilangan air** (atau +174,06 ha daratan).
- Rekonsiliasi: **399,15 = 174,06 + 225,09**. Angka 225,09 ha adalah perairan 2016 yang menjadi NoData 2026.
- Jika seluruh 2.896 px 2016-valid yang menjadi NoData 2026 (2.501 bekas air + 395 bekas daratan) dianggap air pada 2026, kehilangan air turun menjadi sekitar **174,06 − 35,55 = 138,51 ha**.
- Jika seluruh piksel 2016-valid yang menjadi NoData 2026 dianggap daratan pada 2026, kehilangan air menjadi **399,15 ha**.
- Jadi rentang ekstrem yang jujur adalah sekitar **138,5–399,2 ha**. Angka 174,06 ha adalah hasil pada piksel valid bersama, bukan angka “benar” yang bebas asumsi. Dua piksel NoData→NoData di dalam AOI (0,18 ha) diabaikan dalam rentang ini.

Angka 399,15 ha **tidak boleh** dibandingkan langsung dengan 174,06 ha seolah-olah keduanya basis yang sama. Keduanya benar untuk pertanyaan berbeda:

- 399,15 ha = selisih total per tahun, termasuk piksel yang menjadi NoData.
- 174,06 ha = perubahan pada piksel yang valid di kedua tahun (common valid).

### 6.4 Peringatan penggunaan statistik

- **Jangan gunakan baris `sea` pada `outputs/metrics/area_change_2016_2026.csv`** untuk menyimpulkan perubahan daratan/perairan. Baris itu menunjukkan +935,82 ha “daratan”, tetapi 2026 mask laut hanya 7.507,89 ha dari total air 8.373,96 ha; 866,07 ha adalah air non-laut. Angka +935,82 ha sebagian besar adalah efek definisi komponen terbesar, bukan daratan baru. FAIL (F02).
- Baris `water` (+174,06 ha) adalah baris yang tepat untuk neraca total air/daratan pada piksel valid bersama, tetapi tetap memiliki ketidakpastian NoData dan morfologi.
- Baris `water_tanggul_laut_tol` (+210,51 ha) dan `water_pesisir_alami` (−36,45 ha) memakai zona DRAFT; jangan dijadikan klaim final sampai zona disetujui.
- `valid_area_ha` = 9.630,45 ha adalah luas **valid bersama**, bukan luas valid 2016 (9.891,09 ha) atau 2026 (9.635,40 ha). Nama kolom ini ambigu dan perlu diperbaiki di masa depan.

PASS (P14, P16); WARNING (W01, W07, W08); FAIL (F02).

## 7. Evaluasi visual dan spasial

### 7.1 Daftar visual dan verifikasi

Semua visual disimpan di `outputs/visualization/image_processing/`:

| No. | Berkas | Isi | Elemen kartografis |
|---:|---|---|---|
| 01 | `01_mndwi_2016.png` | MNDWI 2016 | judul, colorbar, AOI, zona DRAFT, skala, utara, koordinat, NoData |
| 02 | `02_mndwi_2026.png` | MNDWI 2026 | idem |
| 03 | `03_segmentation_2016.png` | Segmentasi MNDWI > 0 2016 | kelas, legenda, skala, utara, koordinat, NoData |
| 04 | `04_segmentation_2026.png` | Segmentasi MNDWI > 0 2026 | idem |
| 05 | `05_ndwi_vs_mndwi_2016.png` | NDWI, MNDWI, selisih, mask, kesepakatan 2016 | 6 panel, legenda, skala, utara, koordinat |
| 06 | `06_ndwi_vs_mndwi_2026.png` | idem untuk 2026 | idem |
| 07 | `07_segmentation_comparison_2016_2026.png` | Perbandingan segmentasi 2016/2026 | 2 panel, legenda, skala, utara |
| 08 | `08_change_map_2016_2026.png` | Peta perubahan 2016→2026 | 4 kelas perubahan, legenda, skala, utara |
| 09 | `09_index_histograms.png` | Histogram NDWI/MNDWI dan ambang | grafik, legenda, sumbu |
| 10 | `10_sea_vs_water.png` | Laut vs air non-laut 2016/2026 | kelas, legenda, skala, utara |
| 11 | `11_morphology_effect.png` | Efek morfologi 2016/2026 | kelas removed/added, legenda, skala, utara |
| 12 | `12_method_area_comparison.png` | Luas air menurut indeks/ambang | grafik batang, satuan ha |
| 13 | `13_rgb_context.png` | Komposit RGB 2016/2026 | RGB, AOI, zona, baseline, legenda |
| 14 | `14_mndwi_zero_vs_otsu.png` | MNDWI > 0 vs Otsu 2016/2026 | 6 panel, kelas, legenda, skala, utara |

Verifikasi berkas:

- 14/14 berkas berhasil dibuka dan tidak blank.
- Dimensi 2.884–4.950 × 1.465–3.089 px; semuanya > 1.000 × 800 px.
- `std_luma` 45,94–93,76; unique color subsample 271–133.035; tidak ada gambar satu warna.
- Hash SHA-256, ukuran, dimensi, dan status PASS tercatat di `outputs/visualization/image_processing/manifest.csv`.
- Legenda dan kotak statistik dicocokkan dengan raster/CSV: luas, piksel, persentase, dan NoData konsisten.
- Peta 01–08, 10–11, 13–14 memakai extent dan grid yang sama (333 × 333, EPSG:32649); skala bar 2 km; panah utara; koordinat Easting/Northing km; NoData abu-abu.
- Peta 09 dan 12 adalah grafik, bukan peta; keduanya diberi satuan dan legenda yang jelas.

### 7.2 Interpretasi spasial

- **2016:** perairan mendominasi bagian barat/tengah; daratan terkonsentrasi di timur dan utara, dengan pola tambak dan saluran. MNDWI tinggi di laut dan tambak. Selisih MNDWI−NDWI besar dan negatif di laut terbuka karena NDWI saturasi +1, serta besar dan positif di perairan keruh karena NIR dan SWIR1 merespons material tersuspensi secara berbeda; selisih ini bukan ukuran “kebasahan”.
- **2026:** pola umum sama, tetapi terdapat tutupan NoData besar di timur dan selatan (awan/bayangan). Perairan di belakang tanggul/tol terlihat sebagai air non-laut (Gambar 10), bukan laut terbuka. Ini konsisten dengan pemisahan komponen terbesar.
- **Perubahan 2016→2026:** peta 08 menunjukkan daratan tetap 886,77 ha, perairan tetap 8.178,30 ha, daratan→perairan 195,66 ha, dan perairan→daratan 369,72 ha. Perubahan hijau (perairan→daratan) terkonsentrasi di selatan/timur dan di sekitar tanggul/tol; perubahan merah (daratan→perairan) muncul di tepi tambak/saluran dan beberapa patch di lepas pantai. Tanpa ground truth, tidak dapat dipastikan berapa bagian yang merupakan perubahan nyata, efek morfologi, atau efek NoData.
- **NoData 2026:** bercak abu-abu besar di timur dan selatan tidak boleh dibaca sebagai daratan. Karena 2.501 px di antaranya adalah perairan 2016, NoData 2026 lebih banyak menutupi bekas air daripada bekas daratan; ini cenderung **menurunkan** luas air 2026 yang teramati.
- **Otsu 2026:** panel Otsu di Gambar 14 menunjukkan laut terbuka di barat sebagai daratan. Ini bukan pola spasial yang masuk akal dan menjadi alasan visual utama menolak Otsu.
- **Morfologi 2026:** perubahan merah/hijau di Gambar 11 terkonsentrasi di tepi perairan dan di sekitar garis pantai/tambak; efek netto −62,01 ha. Perubahan ini cukup besar untuk memengaruhi angka luas, sehingga harus dilaporkan sebagai bagian dari ketidakpastian.
- **RGB 2026:** komposit warna sebenarnya menunjukkan awan/bayangan di timur dan selatan, serta tanggul/tol yang memisahkan laguna dari laut. Pola ini mendukung interpretasi air non-laut.

### 7.3 Temuan visual utama

1. Mask MNDWI > 0 2026 masih mengenali perairan di belakang tanggul/tol sebagai air (benar untuk mask perairan total), tetapi mask laut tidak lagi menghitungnya sebagai laut (benar untuk definisi komponen terbesar). Keduanya harus dibedakan.
2. Peta perubahan 08 dan peta laut 10 menunjukkan bahwa “daratan baru” 2026 sebagian adalah efek definisi, bukan daratan fisik.
3. Peta Otsu 14 menunjukkan kegagalan fisik yang jelas pada 2026; Otsu tidak boleh dipakai untuk peta final.
4. Tidak ada peta yang menampilkan NoData sebagai daratan/perairan; legenda dan kotak statistik konsisten.

PASS (P18); WARNING (W01, W06, W07, W10, W11, W13); FAIL (F01, F02).

## 8. Keterbatasan dan potensi kesalahan

### 8.1 Keterbatasan data

- **Tidak ada ground truth independen.** `dataset/labels/reference_points.csv` berisi 200 titik, tetapi hanya 1 label 2016 dan 0 label 2026. `dataset/labels/human_verification.csv` berisi 400 baris, tetapi hanya 3 keputusan (1 `HUMAN_VERIFIED`, 2 `UNCERTAIN`). Akurasi, presisi, recall, F1, dan IoU **tidak dapat dihitung**.
- **Tidak ada Sentinel-2 lokal** untuk cross-check resolusi lebih tinggi. Perbandingan Sentinel-2 belum dapat dilakukan.
- **Tidak ada datum pasang surut terkalibrasi.** Metadata `tide_condition` masih “BELUM DIKETAHUI” (F01 Tahap 3). Stasiun dipasang ulang setelah 2022 dan ada subsidensi; tidak ada koreksi pasang surut yang dapat dipertanggungjawabkan.
- **Hanya dua epoch** (2016 dan 2026) dengan jarak 10 tahun. Keduanya akhir Agustus/awal September, jadi musim relatif sama, tetapi tidak dapat memisahkan variabilitas antar-tahun, perubahan iklim, dan tren jangka panjang.
- **Resolusi 30 m** mencampur piksel tambak sempit, jalan, tanggul, dan air. Objek < 10 px (≤0,81 ha) dibuang oleh morfologi; fitur linier dapat hilang.
- **2026 NoData 2.898 px (2,64% AOI)** terkonsentrasi di timur/selatan; 2.501 px adalah bekas air 2016. Missingness tidak acak dan cenderung menutupi air.
- **Atmosfer/BRDF/sun glint** tidak divalidasi dengan data in-situ; produk C2 L2 SR dapat memiliki reflektansi negatif di air gelap. Tidak ada koreksi tambahan.

### 8.2 Keterbatasan metode

- **Threshold 0** adalah pilihan standar (Xu, 2006) yang interpretable, tetapi tetap arbitrer. Sensitivitas ±0,10 pada MNDWI bersih:
  - 2016: 8.619,48–8.920,62 ha (basis 8.773,11 ha).
  - 2026: 8.259,21–8.508,69 ha (basis 8.373,96 ha).
  - Perubahan luas sekitar 1,37–1,75% dari luas air, tetapi pola spasial dapat berubah lebih besar. Tanpa ground truth, tidak ada threshold “optimal”.
- **Morfologi 3×3 + min object < 10 px (≤0,81 ha)** mengubah 2026 MNDWI sebesar −62,01 ha; efek ini tidak divalidasi terhadap air nyata.
- **Otsu** sangat dipengaruhi ketidakseimbangan kelas dan saturasi; 2026 terbukti mengklasifikasikan laut terbuka sebagai darat. Otsu hanya boleh dipakai sebagai pembanding.
- **Mask laut largest component** adalah definisi, bukan kebenaran fisik. Pada 2026, 866,07 ha air non-laut tidak termasuk laut; angka ini dapat berubah jika konektivitas 30 m berubah.
- **NDWI saturasi** menghilangkan kontras di air; NDWI hanya pembanding.
- **Tidak ada koreksi pasang surut**; posisi garis pantai 2016 dan 2026 dapat berbeda karena fase pasang yang berbeda, bukan hanya perubahan fisik.
- **Tidak ada validasi posisi absolut** (titik kontrol GNSS/orthophoto); grid konsisten, tetapi akurasi georeferensi absolut tidak diketahui.

### 8.3 Potensi kesalahan dan cara membacanya

| Potensi kesalahan | Dampak | Cara membaca yang benar |
|---|---|---|
| NoData 2026 di bekas air | Luas air 2026 underestimasi; selisih 399,15 ha vs 174,06 ha | Laporkan rentang 138,5–399,2 ha; jangan anggap NoData daratan |
| Morfologi 2026 | −62,01 ha; fitur kecil hilang | Sebut “mask bersih”; bandingkan dengan mask mentah bila perlu |
| Otsu 2026 | Laut terbuka menjadi darat; −1.282,05 ha | Tolak Otsu sebagai metode utama; hanya pembanding |
| Mask laut largest component | +935,82 ha “daratan” semu | Gunakan mask air total untuk neraca; mask laut hanya garis pantai terluar |
| NDWI saturasi | NDWI tidak dapat membedakan jenis air | Gunakan MNDWI; NDWI hanya pembanding |
| Ambang 0 | Perubahan luas ±1,37–1,75% pada ±0,10 | Laporkan sensitivitas; jangan klaim threshold optimal |
| Piksel campuran 30 m | Objek sempit hilang/bercampur | Hindari klaim per-piksel; gunakan agregat dan validasi lapangan |
| Pasang surut tidak diketahui | Garis pantai bergeser semu | Jangan atribusikan perubahan garis pantai ke erosi/akresi tanpa datum |
| Hanya 2 epoch | Tidak ada tren | Sebut “perubahan antar dua epoch”, bukan laju tahunan |
| Tidak ada ground truth | Tidak ada akurasi kuantitatif | Gunakan bahasa “terdeteksi/terklasifikasi”, bukan “akurat” |

## 9. Keputusan metodologi final

### 9.1 Yang dipertahankan

1. **CRS/grid:** EPSG:32649, 30 m, 333 × 333, tanpa resampling. Grid 2016/2026 identik.
2. **Produk:** Landsat 8 OLI Collection 2 Level-2 Surface Reflectance; scaling `DN × 0,0000275 − 0,2`; DN 0 → NaN.
3. **QA:** bit 0–4 (fill, dilated cloud, cirrus, cloud, cloud shadow); union, bukan penjumlahan individual.
4. **Valid mask:** AOI ∩ bukan QA buruk ∩ semua band finite ∩ bukan DN 0 ∩ bukan reflektansi > 1; semua band di-NaN-kan jika tidak valid.
5. **Indeks:** NDWI dan MNDWI dengan formula yang benar; clipping [−1, +1]; denominator near-zero → NaN.
6. **Metode utama:** **MNDWI > 0**, mask setelah opening/closing 3×3 dan pembuangan objek/lubang < 10 px.
7. **Pembanding:** NDWI > 0; Otsu hanya untuk pembahasan, bukan peta final.
8. **NoData:** 255 pada mask; tidak dihitung sebagai daratan/perairan; semua statistik memakai denominator valid.
9. **Mask laut:** largest 8-connected component, hanya untuk garis pantai terluar; bukan untuk luas air total.
10. **Tanpa koreksi pasang surut** sampai ada datum terkalibrasi; tanpa klaim akurasi kuantitatif.

### 9.2 Yang ditolak

1. **Otsu sebagai metode utama** — 2026 mengklasifikasikan laut terbuka sebagai daratan; luas air turun 1.282,05 ha; ambang berada di flank distribusi air, bukan lembah.
2. **Baris `sea` sebagai neraca daratan/perairan** — +935,82 ha “daratan” adalah efek definisi komponen terbesar; 866,07 ha adalah air non-laut.
3. **NoData sebagai daratan atau perairan** — tidak boleh; semua statistik sudah mengecualikan 255.
4. **Membandingkan 399,15 ha dengan 174,06 ha tanpa basis** — keduanya berbeda basis; gunakan rekonsiliasi dan rentang.
5. **Klaim akurasi kuantitatif** — tidak ada ground truth; semua angka adalah hasil klasifikasi, bukan akurasi.
6. **Koreksi pasang surut tanpa datum** — tidak dilakukan dan tidak boleh dilakukan pada Tahap 4.

### 9.3 Perbaikan yang diusulkan (belum diterapkan)

1. **`area_change_2016_2026.csv`:** tambahkan kolom `basis` (`common_valid` vs `all_valid`), ganti `valid_area_ha` menjadi `common_valid_area_ha`, tambahkan kolom transisi NoData, dan tandai baris `sea` sebagai `sea_component_only`. Jangan ubah file sekarang tanpa persetujuan.
2. **`segmentation_thresholds.csv`:** simpan threshold presisi penuh (atau kolom `threshold_exact`) dan flag `mask_cleaned=true`; CSV saat ini membulatkan 4 desimal dan 5 px NDWI 2016 + 1 px NDWI 2026 berpotensi berbeda jika threshold CSV dipakai ulang. MNDWI tidak terpengaruh.
3. **`preprocessing_stats.csv`:** ganti/lengkapi `negative_sr_pixels_kept` dengan label “any band” dan tambahkan jumlah per band; dokumentasikan bahwa negatif dipertahankan.
4. **NoData sensitivity:** tambahkan tabel rentang 138,5–399,2 ha dan skenario all-NoData-water/all-NoData-land ke metrics.
5. **Shoreline/Tahap 5:** pisahkan laut dan air non-laut; jangan bandingkan panjang garis pantai 2016/2026 tanpa koreksi konektivitas dan NoData.
6. **NDWI:** tambahkan flag saturasi +1 pada raster/metadata; untuk eksplorasi, hitung rasio tanpa clipping sebagai diagnostik, bukan sebagai mask final.
7. **Validasi independen:** rencanakan label stratifikasi (air/darat, termasuk air keruh) dan confusion matrix sebelum klaim akurasi.

## 10. Daftar PASS/WARNING/FAIL/NOT VERIFIED

### 10.1 PASS (20)

| ID | Temuan | Bukti |
|---|---|---|
| P01 | Grid/CRS/transform 2016 dan 2026 identik; tidak ada resampling | 333×333, 30 m, EPSG:32649, transform sama; `check_alignment` |
| P02 | Pemetaan band benar: Green=B3, NIR=B5, SWIR1=B6 | `src/indices.py:9`; urutan `SR_B2..SR_B7` |
| P03 | Scaling SR dan DN=0 benar | `SR = DN×2,75e-5 − 0,2`; audit `scaling_exact=true` |
| P04 | QA bit 0–4 dan union benar | `src/preprocessing.py:19-21,47-50`; union 15/2.890 |
| P05 | Valid mask exact | audit `valid_mask_exact=true`; semua band NaN jika invalid |
| P06 | NoData tidak diklasifikasi sebagai daratan/perairan | mask 255; statistik denominator valid; peta abu-abu |
| P07 | NDWI formula exact dan raster tersimpan cocok | `indices_exact=true`; max diff 0 (float32); uji float64 ≤4,7e-7 |
| P08 | MNDWI formula exact dan raster tersimpan cocok | idem |
| P09 | Denominator nol/near-zero aman | tidak ada `den=0` atau `|den|<1e-6`; min |den| 0,00733 |
| P10 | Clipping [−1,+1] benar | tidak ada nilai di luar rentang; 65.981/56.800 saturasi NDWI tercatat |
| P11 | Threshold Otsu independen exact | 0,41015625; 0,26953125; 0,41796875; 0,31640625 |
| P12 | Mask tersimpan = `water_mask(clean=True)` | 8/8 kombinasi `saved_equals_clean=true` |
| P13 | MNDWI>0 primer; NDWI>0 pembanding; Otsu pembahasan | `stage2.py`; laporan ini |
| P14 | Aritmetika luas dan CSV cocok dengan mask | 0,09 ha/px; 8.773,11/8.373,96 ha; CSV konsisten |
| P15 | Mask laut = largest 8-connected component; tersimpan exact | audit `exact=true`; 96.313/83.421 px |
| P16 | Neraca transisi konsisten | 107.005 px common valid; 399,15 = 174,06 + 225,09 |
| P17 | Agreement NDWI/MNDWI dan disagreement counts benar | 94,9081%/96,1283%; 158/5.438; 200/3.945 |
| P18 | 14 visual dibuat dari raster/geometri aktual dan terverifikasi | `manifest.csv` 14/14 PASS; legenda cocok |
| P19 | Tidak ada perubahan baru pada data/AOI/baseline/transek/zona selama Tahap 4; tidak commit/push | git status; hanya visual/report Tahap 4 yang ditambahkan |
| P20 | Ruang lingkup Tahap 4 dipatuhi; tidak ada pelatihan Random Forest/Tahap 5 pada Tahap 4 | tidak ada pelatihan/commit baru |

### 10.2 WARNING (13)

| ID | Temuan | Dampak/tindakan |
|---|---|---|
| W01 | NoData 2026 2.898 px (2,64% AOI): 2.501 bekas air + 395 bekas daratan + 2 sudah NoData | Luas air 2026 underestimasi; laporkan rentang 138,5–399,2 ha |
| W02 | NoData 2016 57 px (0,05%) | Kecil tetapi tidak nol; jangan klaim 100% valid |
| W03 | NDWI saturasi +1 60,04%/53,05% | NDWI hanya pembanding; jangan analisis sub-kelas air |
| W04 | Reflektansi negatif dipertahankan pada 66.119/58.659 px | Penyebab saturasi NDWI; uji sensitivitas bila perlu |
| W05 | Otsu berada di flank distribusi air, bukan lembah; sensitif kelas | Otsu hanya pembahasan; jangan peta final |
| W06 | Morfologi mengubah MNDWI 2026 −62,01 ha (1.373 removed/684 added) | Sebut mask bersih; masukkan ke ketidakpastian |
| W07 | Mask laut ≠ air total; 2026 non-laut 866,07 ha (10,34%) | Gunakan air total untuk neraca; laut hanya garis pantai |
| W08 | `area_change` memakai common valid 107.005 px/9.630,45 ha | Jangan samakan dengan luas valid per tahun; perbaiki nama kolom |
| W09 | Threshold CSV dibulatkan 4 desimal | 5 px NDWI 2016 + 1 px NDWI 2026 berpotensi berbeda; MNDWI aman |
| W10 | Shoreline 2026 41.260,6 m/61 segmen vs 2016 73.720,3 m/35 | Belum tervalidasi; jangan bandingkan panjang tanpa koreksi |
| W11 | Piksel campuran 30 m; objek <10 px (≤0,81 ha) dibuang | Fitur sempit dapat hilang; hindari klaim per-piksel |
| W12 | Hanya 2 epoch; jarak 10 tahun; pasang tidak diketahui | Sebut perubahan antar dua epoch, bukan laju tahunan |
| W13 | Selisih MNDWI−NDWI negatif di laut karena NDWI saturasi | Jangan artikan NDWI lebih basah/lebih baik |

### 10.3 FAIL (2)

| ID | Temuan | Bukti | Tindakan |
|---|---|---|---|
| F01 | **Otsu tidak layak sebagai metode utama**, terutama 2026: sebagian laut terbuka diklasifikasikan daratan; luas air Otsu 7.091,91 ha vs 8.373,96 ha (−1.282,05 ha); 13.878 px (14,81%) air mentah reklasifikasi ke darat | Gambar 14; threshold 0,3164; persentil 25,41%; histogram flank | Tolak Otsu sebagai metode utama; gunakan MNDWI>0; Otsu hanya pembanding |
| F02 | **Baris `sea` pada `area_change_2016_2026.csv` tidak layak untuk neraca daratan/perairan**: +935,82 ha “daratan” adalah efek definisi komponen terbesar; 2026 laut 7.507,89 ha vs air total 8.373,96 ha; 8.004 px dari 8.539 px blok terputus masih air; 88,79% di zona DRAFT | `area_change` baris sea; audit sea; Gambar 10 | Gunakan baris `water`; tandai sea sebagai komponen saja; perbaiki CSV di masa depan |

Kedua FAIL adalah **kegagalan kelayakan/penggunaan**, bukan kegagalan formula atau mask primer. Formula NDWI/MNDWI, valid mask, dan mask MNDWI>0 tetap PASS.

### 10.4 NOT VERIFIED (5)

| ID | Temuan | Alasan | Yang dibutuhkan |
|---|---|---|---|
| N01 | Akurasi kuantitatif (OA, presisi, recall, F1, IoU) | Tidak ada ground truth; 200 titik hanya 1 label 2016, 0 label 2026; 3 keputusan human verification | Label independen stratifikasi + confusion matrix |
| N02 | Cross-check Sentinel-2 | Tidak ada data/metadata Sentinel-2 lokal | Scene Sentinel-2 dan validasi resolusi lebih tinggi |
| N03 | Koreksi/status pasang surut | Tidak ada datum terkalibrasi; F01 Tahap 3 metadata “BELUM DIKETAHUI” | Datum pasut, waktu akuisisi, koreksi atau pernyataan resmi tanpa koreksi |
| N04 | Akurasi posisi garis pantai | Tidak ada GNSS/orthophoto/garis pantai independen; Tahap 4 tidak memvalidasi shoreline | Survei GNSS atau digitasi independen |
| N05 | Kelas sebenarnya dari 2.501 px air 2016 yang menjadi NoData 2026 | Tidak ada citra bebas awan/ground truth | Citra pengganti, label, atau analisis sensitivitas tambahan |

### 10.5 Rekap

| Status | Jumlah |
|---|---:|
| PASS | 20 |
| WARNING | 13 |
| FAIL | 2 |
| NOT VERIFIED | 5 |
| **Total** | **40** |

## 11. Keputusan kelayakan untuk Tahap 5

### 11.1 Keputusan

**Tahap 4 selesai dan hasilnya LAYAK DILANJUTKAN KE TAHAP 5 DENGAN CATATAN (siap bersyarat), bukan siap tanpa syarat.**

Alasannya:

- Formula, band, grid, QA, valid mask, indeks, mask MNDWI>0, dan aritmetika luas sudah diaudit dan reproducible.
- Peta sudah dibuat dari raster/geometri aktual dan terverifikasi.
- Namun, tidak ada ground truth, 2026 NoData bersifat bias, Otsu tidak layak, dan mask laut 2026 tidak setara dengan air total. Tahap 5 harus memakai hasil dengan pemahaman ini.

### 11.2 Syarat yang harus dipenuhi di Tahap 5

1. **Gunakan MNDWI > 0 (mask bersih) sebagai metode utama.** Jangan mengganti ke Otsu atau NDWI tanpa validasi baru.
2. **Gunakan mask perairan total untuk luas daratan/perairan.** Mask laut hanya untuk garis pantai terluar; jangan memakai baris `sea` untuk neraca daratan/perairan.
3. **Laporkan perubahan air sebagai rentang 138,5–399,2 ha** atau sebagai 174,06 ha pada piksel valid bersama, dengan penjelasan NoData. Jangan memakai 399,15 ha sebagai “kehilangan air sebenarnya”.
4. **Jangan klaim akurasi kuantitatif.** Semua angka adalah hasil klasifikasi. Accuracy/precision/recall/F1/IoU harus menunggu label independen.
5. **Jangan koreksi pasang surut tanpa datum.** Pertahankan status “tanpa koreksi pasut” dan F01 Tahap 3 metadata.
6. **Perlakukan shoreline 2026 sebagai provisional.** Panjang 41.260,6 m dan 61 segmen tidak boleh dibandingkan langsung dengan 2016 (73.720,3 m/35 segmen) tanpa menangani air non-laut, NoData, dan konektivitas.
7. **Pertahankan label DRAFT** untuk AOI, baseline, dan zona tanggul/tol; jangan jadikan dasar klaim kebijakan.
8. **Dokumentasikan morfologi dan sensitivitas threshold** sebagai bagian dari ketidakpastian, bukan sebagai angka tunggal.
9. **Jangan menghapus/merombak output Tahap 2/3.** Perbaikan CSV (misalnya `area_change`) harus melalui persetujuan dan versi baru, bukan menimpa hasil lama tanpa jejak.
10. **Jangan memakai NDWI untuk sub-kelas air.** NDWI hanya pembanding; saturasi +1 membuatnya tidak informatif di dalam air.

### 11.3 Yang belum boleh dilakukan

- Menyatakan “akurasi 9x%” atau “perubahan garis pantai X m/tahun” tanpa ground truth dan datum pasut.
- Menyatakan seluruh 2026 NoData sebagai daratan atau air.
- Menyatakan +935,82 ha daratan dari baris `sea` sebagai perubahan fisik.
- Menyatakan Otsu 2026 sebagai hasil yang setara atau lebih baik dari MNDWI > 0.
- Menjalankan Random Forest atau Tahap 5 di dalam laporan ini; Tahap 4 berhenti di sini.

### 11.4 Checklist kesiapan Tahap 5

| Item | Status | Catatan |
|---|---|---|
| Grid/CRS/transform | Siap | 333×333, 30 m, EPSG:32649 |
| Formula NDWI/MNDWI | Siap | Terverifikasi |
| MNDWI > 0 primer | Siap dengan catatan | Morfologi −62,01 ha (2026), NoData 2,64% |
| NDWI pembanding | Siap sebagai pembanding | Saturasi 60,04%/53,05% |
| Otsu | Tidak siap sebagai metode utama | Ditolak; hanya pembahasan |
| Luas daratan/perairan | Siap dengan catatan | Rentang NoData 138,5–399,2 ha |
| Mask laut | Siap untuk garis pantai terluar | Bukan air total; 866,07 ha non-laut |
| Peta | Siap | 14/14 PASS; manifest.csv |
| Ground truth/akurasi | Belum | N01 |
| Sentinel-2 | Belum | N02 |
| Pasang surut | Belum | N03; F01 Tahap 3 |
| Shoreline accuracy | Belum | N04 |
| NoData true class | Belum | N05 |

**Pernyataan penutup:** Tahap 4 selesai secara teknis. MNDWI > 0 layak menjadi metode utama untuk Tahap 5 dengan syarat di atas; NDWI benar secara formula tetapi hanya pembanding; Otsu dan baris `sea` gagal sebagai dasar keputusan. Tidak ada dasar untuk klaim akurasi kuantitatif atau perubahan garis pantai final pada tahap ini.
