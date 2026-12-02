# Metodologi CoastWatch AI

Analisis Perubahan Garis Pantai Akibat Abrasi di Pesisir Demak Periode 2016–2026 Menggunakan Citra Satelit Landsat dan Metode Random Forest.

Semua angka di dokumen ini berasal dari eksekusi pipeline pada 2026-12-03. Angka yang belum tersedia ditandai BLOCKED.

## 1. Area studi (Anggota 1)
- AOI: kotak 110,44–110,53 BT, 6,95–6,86 LS (sekitar 10 × 10 km, 109.958 piksel 30 m), mencakup pesisir Timbulsloko, Bedono, Surodadi (Sayung, Demak) dan perairan di depannya. **Status DRAFT.**
- CRS analisis: **EPSG:32649** (WGS 84 / UTM 49N; northing negatif di belahan selatan). **Keputusan Anggota 1 (2026-12-03): tetap 32649, tidak pindah ke EPSG:32749.** Alasannya:
  - **CRS bawaan sumber.** USGS memproduksi scene Landsat dalam UTM zona Utara, termasuk scene di belahan selatan. Seluruh 49 kandidat scene memiliki `native_epsg` = 32649 (`documentation/scene_candidates.csv`), dan raster dibaca pada grid aslinya tanpa reproyeksi atau resampling, sehingga nilai piksel tidak berubah.
  - **Jarak dan luas tidak terpengaruh.** EPSG:32649 dan EPSG:32749 memakai proyeksi Transverse Mercator yang identik (zona 49, meridian tengah 111° BT, faktor skala 0,9996, WGS84). Bedanya hanya false northing (0 vs 10.000.000 m). Contoh (pyproj): (438105, −758295) di 32649 = (438105, 9241705) di 32749. Konversinya hanya translasi y, sehingga jarak (m), sudut, dan luas (ha) identik.
  - Catatan: saat membandingkan dengan data dalam 32749 (misalnya ekspor GEE atau peta BIG), koordinat y akan berbeda tepat 10.000.000 m. Ini bukan pergeseran posisi.

## 2. Data (Anggota 1)
| Tahun | Sensor | Product ID | Tanggal / jam UTC | Cloud scene | AOI bersih (QA) |
|---|---|---|---|---|---|
| 2016 | Landsat 8 OLI | LC08_L2SP_120065_20160904_20200906_02_T1 | 2016-09-04 02:48:19 | 39,71 % | 99,98 % |
| 2026 | Landsat 8 OLI | LC08_L2SP_120065_20260831_20260911_02_T1 | 2026-08-31 02:47:56 | 9,33 % | 97,39 % |

- Produk: Landsat Collection 2 Level-2 Tier 1 (Surface Reflectance), diambil dari STAC Microsoft Planetary Computer `landsat-c2-l2`, yang merupakan salinan produk USGS dengan Product ID dari file MTL. Jalur GEE (`LANDSAT/LC08/C02/T1_L2`) sudah disiapkan tetapi belum dijalankan karena autentikasi belum ada.
- Pemilihan scene (`src/gee_acquisition.select_scenes`): kandidat dengan CLOUD_COVER < 70 % diperiksa fraksi piksel bersihnya **di dalam AOI** dari QA_PIXEL. Syaratnya ≥ 90 %, diutamakan musim kemarau (Mei–Okt). Tahun 2016 memakai scene paling bersih. Tahun 2026 memakai scene dengan day-of-year terdekat (selisih 5 hari) dari scene yang bersihnya dalam 5 % dari yang terbaik. Kedua scene berasal dari sensor yang sama (Landsat 8), sehingga tidak perlu harmonisasi sensor.
- Daftar seluruh kandidat ada di `documentation/scene_candidates.csv`.
- **Pasang surut belum diketahui.** Kedua citra direkam sekitar 09:48 WIB. Selisih muka air laut dapat menggeser garis pantai puluhan meter pada pantai landai.

## 3. Preprocessing (Anggota 1, `src/preprocessing.py`)
1. QA_PIXEL: piksel dengan bit 0 (fill), 1 (dilated cloud), 2 (cirrus), 3 (cloud), atau 4 (cloud shadow) diset NoData.
2. Scaling: SR = DN × 0,0000275 − 0,2. DN 0 = fill.
3. Reflektansi > 1 dianggap non-fisik dan diset NoData (39 piksel tahun 2016, 7 piksel tahun 2026). Nilai sedikit negatif di atas air tetap dipertahankan karena wajar pada koreksi atmosfer di air gelap, dan jumlahnya dicatat di `preprocessing_stats.csv`.
4. Clip ke poligon AOI, lalu ekspor GeoTIFF float32 6 band (NoData = NaN) beserta mask valid.
5. Verifikasi grid: CRS, transform, dan ukuran kedua tahun identik.

Hasil: piksel valid 99,95 % (2016) dan 97,36 % (2026). Piksel yang tidak valid di 2026 terutama berasal dari awan kecil dan bayangannya di timur.

## 4. Indeks air dan segmentasi (Anggota 2, `src/indices.py`, `src/segmentation.py`)
- NDWI = (G − NIR)/(G + NIR) dan MNDWI = (G − SWIR1)/(G + SWIR1). Pembagi hampir nol atau NaN menghasilkan NaN.
- Mask diuji dengan dua ambang: Otsu dan 0. Setelah itu diterapkan opening + closing 3 × 3, lalu objek dan lubang < 10 piksel (0,9 ha) dibuang.
- **Metode utama: MNDWI > 0.** Alasannya:
  - Histogram MNDWI bimodal (puncak darat sekitar −0,25, puncak air sekitar 0,75), tetapi sangat tidak seimbang karena air menempati sekitar 80 % AOI. Otsu menghasilkan ambang 0,270 (2016) dan 0,316 (2026), yang jatuh *di dalam* mode air, sehingga plume air keruh terklasifikasi sebagai daratan (lihat `figures/04_mask_MNDWI_otsu.png`).
  - Ambang 0 (Xu, 2006) berada di lembah antara kedua puncak. Pemeriksaan lembah histogram secara otomatis memberi 0,165 (2016) dan 0,025 (2026); lembahnya lebar dan datar.
  - NDWI jenuh di +1 karena reflektansi NIR air bernilai negatif, sehingga NDWI kurang informatif. Kesepakatan piksel NDWI-Otsu vs MNDWI-Otsu adalah 90,5 % (2016) dan 83,5 % (2026).
- "Laut" = komponen air terhubung terbesar. Kolam atau tambak yang tersambung ke laut pada resolusi 30 m ikut terhitung sebagai laut.

## 5. Garis pantai dan perubahan (Anggota 2, `src/shoreline.py`, `src/measurement.py`)
- Garis pantai = kontur iso-0,5 (marching squares) dari mask laut, dikonversi ke koordinat peta. Segmen yang menempel tepi AOI atau NoData dibuang, begitu juga garis < 300 m.
- Transek ala DSAS: baseline lepas pantai yang lurus (DRAFT, azimut sekitar 49°), transek tiap 100 m sepanjang 7 km ke arah darat. Posisi garis pantai pada suatu tahun = **piksel daratan pertama** yang ditemui dari laut, yaitu garis pantai terluar. NSM = jarak 2016 − jarak 2026: positif berarti maju ke laut, negatif berarti mundur ke darat. EPR = NSM / 10 tahun, dengan asumsi perubahannya linier.
- Transek dikelompokkan berdasarkan zona hasil interpretasi visual (DRAFT). Transek yang garis pantai 2026-nya jatuh di zona tanggul laut/jalan tol dipisahkan karena perubahannya antropogenik.

**Hasil (MNDWI > 0):**

| Kelompok | Transek terukur | Median NSM | Rata-rata NSM | Mundur / maju |
|---|---|---|---|---|
| Pesisir alami | 42 dari 60 | −15 m | −276 m | 21 / 19 |
| Zona tanggul/tol | 43 dari 43 | +1.570 m | +1.244 m | 3 / 40 |

Transek yang tidak terukur menyentuh NoData (awan 2026) atau tidak menemui daratan.

**Luas perubahan (overlay mask perairan MNDWI > 0, area valid 9.630 ha):**
- Daratan 2016 → perairan 2026: **195,66 ha**
- Perairan 2016 → daratan 2026: **369,72 ha** (sebagian besar berupa tanggul laut/jalan tol di barat daya)
- Bersih: +174,06 ha daratan

## 6. Interpretasi dan keterbatasan
- **Perubahan daratan → perairan tidak otomatis berarti abrasi.** Di Sayung, penyebab lain yang mungkin adalah penurunan muka tanah (land subsidence), genangan rob, perubahan tambak, dan beda pasang surut saat perekaman. Contohnya, hilangnya "pulau" sisa daratan di sekitar (443,5 k; −764 k) membuat transek 48–55 mundur 2,7–3,8 km. Ini kehilangan daratan yang nyata, tetapi angkanya tidak bisa dibaca sebagai laju abrasi pantai yang merata.
- Penambahan daratan di barat daya didominasi konstruksi tanggul laut/jalan tol, bukan sedimentasi alami.
- Resolusi 30 m: ketidakpastian posisi garis pantai minimal sekitar ±1 piksel (30 m) per tahun.
- Hanya dua titik waktu, sehingga EPR menganggap perubahan linier.
- Baseline dan zona tol dibuat secara visual oleh agent (DRAFT) dan harus diverifikasi tim.

## 7. Random Forest (Anggota 3, `src/classification.py`) — BLOCKED
- Kelas 0 = daratan, 1 = perairan. Fitur: SR_B2–SR_B7, NDWI, MNDWI.
- Label: 200 titik kandidat (140 acak seragam + 60 dalam radius 300 m dari garis pantai), dipilih **tanpa** memakai hasil klasifikasi, lalu dilabeli manual per tahun.
- Split: GroupShuffleSplit dengan blok spasial 1 km, 30 % untuk uji, sehingga titik yang sama di dua tahun selalu berada di sisi split yang sama. Parameter: RandomForestClassifier, n_estimators 300, class_weight balanced, random_state 42.
- Evaluasi pada data uji: confusion matrix, accuracy, precision, recall, F1 per kelas dan macro/weighted. Baseline MNDWI > 0 dan NDWI > 0 dihitung pada titik uji yang sama. Kesepakatan piksel RF vs MNDWI dihitung per tahun.
- **Belum ada metrik** karena label referensi belum diisi. Smoke test dengan label sintetis (TEST ONLY) hanya membuktikan kodenya berjalan.
- RF tidak mendeteksi abrasi. Kesimpulan perubahan garis pantai mengacu pada bagian 5.

## Referensi metode
- McFeeters (1996), NDWI. Xu (2006), MNDWI. Otsu (1979).
- USGS Landsat Collection 2 Level-2 Science Product Guide (scale/offset SR, QA_PIXEL bit).
- Himmelstoss et al., Digital Shoreline Analysis System (DSAS): baseline, transek, NSM, EPR.
