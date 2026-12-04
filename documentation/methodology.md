# Metodologi CoastWatch AI

Analisis Perubahan Garis Pantai Akibat Abrasi di Pesisir Demak Periode 2016–2026 Menggunakan Citra Satelit Landsat dan Metode Random Forest.

Semua angka di dokumen ini berasal dari eksekusi pipeline pada 2026-12-03 s.d. 2026-12-04. Angka yang belum tersedia ditandai BLOCKED.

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
- **Pasang surut (`documentation/tidal_data_report.md`):** Data observasi stasiun IOC Semarang (`sema`, operator BIG) tersedia untuk kedua citra Landsat (`2016-09-04`: `1,0677 m` atau `84,3%` rentang harian; `2026-08-31`: `1,6820 m` atau `92,4%` rentang harian — keduanya pada fase pasang tinggi). Namun datum absolut lintas tahun tidak terkalibrasi akibat re-instalasi stasiun pada 2022 dan penurunan muka tanah, sehingga koreksi elevasi garis pantai tidak diterapkan. Untuk Sentinel-2 (`2016-09-01` & `2026-09-04`), kondisi pasang surut juga dicatat sebagai ketidakpastian.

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
  - NDWI jenuh di +1 (60,0 % piksel valid pada 2016 dan 53,1 % pada 2026) karena reflektansi NIR air bernilai sedikit negatif, sehingga NDWI kurang informatif. Kesepakatan piksel NDWI vs MNDWI adalah **94,91 % (2016)** dan **96,13 % (2026)** pada ambang 0, serta **90,46 % (2016)** dan **83,45 % (2026)** pada ambang Otsu (perbedaan pada ambang 0 terutama pada piksel air keruh/pantai dangkal di mana SWIR1 lebih sensitif terhadap air dibanding NIR).
- "Laut" = komponen air terhubung terbesar (`sea`). Kolam atau tambak yang tersambung ke laut pada resolusi 30 m ikut terhitung sebagai laut; sebaliknya pada 2026, laguna/tambak yang terkurung di belakang tanggul laut/tol (~866 ha) terputus dari komponen laut terbuka sehingga tidak masuk mask `sea` (tetapi tetap terhitung air pada mask `water`). Karena itu, ekstraksi **garis pantai terluar** memakai mask `sea`, sedangkan **perhitungan luas perubahan daratan–perairan** memakai mask `water`.

## 5. Garis pantai dan perubahan (Anggota 2, `src/shoreline.py`, `src/measurement.py`)
- Garis pantai = kontur iso-0,5 (marching squares) dari mask laut, dikonversi ke koordinat peta. Segmen yang menempel tepi AOI atau NoData dibuang menggunakan pemeriksaan dua piksel pengapit (`_edge_is_valid`), begitu juga garis `< 60 m` (`MIN_LINE_LENGTH_M = 60`). Total segmen garis pantai Landsat yang terekstrak: **35 segmen (73.720,3 m)** pada 2016 dan **61 segmen (41.260,8 m)** pada 2026 (fragmentasi 2026 disebabkan celah awan dan garis tanggul laut yang menutup lekukan tambak).
- Transek ala DSAS: baseline lepas pantai yang lurus (DRAFT, azimut ~49,3°), 103 transek tiap 100 m sepanjang 7 km ke arah darat (`83` terukur pada kedua tahun, `20` `NaN` karena NoData/tanpa daratan). Posisi garis pantai pada suatu tahun = perpotongan pertama transek dengan vektor garis pantai terluar (`galat < 0,05 m`). NSM = jarak 2016 − jarak 2026: positif berarti maju ke laut, negatif berarti mundur ke darat. EPR = NSM / 10 tahun, dengan asumsi perubahannya linier.
- Transek dikelompokkan berdasarkan zona hasil interpretasi visual (DRAFT): `58` transek `pesisir_alami` dan `45` transek `tanggul_laut_tol`. Transek zona tanggul/tol dipisahkan karena perubahannya antropogenik.

**Hasil (MNDWI > 0, lihat `outputs/metrics/stage2_summary.json`):**

| Kelompok | Transek terukur | Median NSM | Rata-rata NSM | Mundur / maju |
|---|---:|---:|---:|---:|
| Pesisir alami | 40 dari 58 | −14,0 m | −334,1 m | 21 / 17 (2 nol) |
| Zona tanggul/tol | 43 dari 45 | +1.648,3 m | +1.281,2 m | 3 / 40 |

Transek yang tidak terukur (`20` transek) menyentuh NoData/awan (`16`) atau tidak menemui daratan (`4`), dan ditandai eksplisit sebagai `NaN`.

**Luas perubahan (overlay mask perairan MNDWI > 0, area valid 9.630 ha):**
- Daratan 2016 → perairan 2026: **195,66 ha**
- Perairan 2016 → daratan 2026: **369,72 ha** (sebagian besar berupa tanggul laut/jalan tol di barat daya)
- Bersih: +174,06 ha daratan (`+210,51 ha` di zona tanggul/tol vs `−36,45 ha` di pesisir alami)

## 6. Interpretasi dan keterbatasan
- **Perubahan daratan → perairan tidak otomatis berarti abrasi.** Di Sayung, penyebab lain yang mungkin adalah penurunan muka tanah (land subsidence), genangan rob, perubahan tambak, dan beda pasang surut saat perekaman. Contohnya, hilangnya "pulau" sisa daratan di sekitar (443,5 k; −764 k) membuat transek 48–55 mundur 2,7–3,8 km. Ini kehilangan daratan yang nyata, tetapi angkanya tidak bisa dibaca sebagai laju abrasi pantai yang merata.
- Penambahan daratan di barat daya didominasi konstruksi tanggul laut/jalan tol, bukan sedimentasi alami.
- Resolusi 30 m: ketidakpastian posisi garis pantai minimal sekitar ±1 piksel (30 m) per tahun.
- Hanya dua titik waktu, sehingga EPR menganggap perubahan linier.
- Baseline dan zona tol dibuat secara visual oleh agent (DRAFT) dan harus diverifikasi tim.

## 7. Pelabelan dan Random Forest (Anggota 3) — FINAL BLOCKED, EKSPLORATIF DONE

### 7.1 Label referensi
- Kelas 0 = daratan, 1 = perairan. Fitur: SR_B2–SR_B7, NDWI, MNDWI (urutan tetap).
- 200 titik kandidat (140 acak seragam + 60 dalam radius 300 m dari garis pantai), dipilih **tanpa** memakai hasil klasifikasi, lalu dilabeli manual per tahun.
- `dataset/labels/reference_points.csv` baru berisi **1 label manusia dari 400** observasi titik-tahun (`point_id=152`, tahun `2016`, kelas `0/LAND` oleh `Thopan`). Karena belum mencapai batas minimal `100` label (`MIN_LABELS`), training/evaluasi Random Forest final tetap **BLOCKED** dan output final belum dibuat.

### 7.2 Pelabelan berbantuan AI (provisional)
- `src/ai_labeling.py` menghasilkan rekomendasi untuk 400 observasi (200 titik × 2 tahun) dari agregasi bukti: MNDWI/NDWI pusat & median 5×5, reflektansi NIR/SWIR1 relatif terhadap kuantil scene, NDVI, brightness, konsensus spasial 5×5, klaster spektral KMeans, dan cek kualitas piksel. Jarak ke garis pantai hanya dipakai untuk prioritas review.
- Hasil: 2016 = 32 Land/165 Water/3 Uncertain; 2026 = 38/160/2. Status **395 `AI_PROVISIONAL` + 5 `UNCERTAIN`; 0 `HUMAN_VERIFIED`**. Confidence adalah prioritas review, bukan probabilitas terkalibrasi.
- 78 baris masuk `dataset/labels/ai_label_review_queue.csv`. Rekomendasi AI **tidak pernah** otomatis menjadi ground truth; status `HUMAN_VERIFIED` hanya dapat diisi melalui `template-human` → verifikasi manusia → `apply-human`.
- Validasi skema/integritas: PASS. Ini bukan validasi kebenaran label.

### 7.3 RF eksploratif
- `src/exploratory_rf.py` melatih RF pada 395 label provisional (tanpa 5 `UNCERTAIN`), dengan 8 fitur dan `class_weight="balanced"`, random_state 42.
- Split: GroupShuffleSplit blok spasial 1 km, 30% uji; titik yang sama di dua tahun selalu di sisi split yang sama. Hasil: 254 train/141 test (59/26 blok); data uji hanya 16 titik daratan.
- Tuning: StratifiedGroupKFold 3 lipatan, F1 macro, 24 kandidat; terpilih 200 trees, `max_depth=None`, `min_samples_leaf=1`, `max_features=log2` (CV F1 macro 0,9883).
- Semua output berada di folder `EXPLORATORY_PROVISIONAL` dan tidak menimpa output final/A2.

### 7.4 Hasil eksploratif (bukan metrik penelitian)
| Metrik uji (n=141) | Nilai |
|---|---:|
| Accuracy | 0,9858 |
| Balanced accuracy | 0,9648 |
| F1 macro | 0,9648 |
| MCC | 0,9295 |
| ROC AUC (water) | 0,9648 |
| Bootstrap 95% CI accuracy | 0,9645–1,0000 |

- Per tahun: 2016 (n=70; 5 daratan) accuracy 1,0000; 2026 (n=71; 11 daratan) accuracy 0,9718, F1 macro 0,9462.
- Feature importance didominasi NDWI (0,392), SR_B5/NIR (0,257), SR_B6/SWIR1 (0,178), MNDWI (0,094).
- Sensitivitas tanpa label `Low`: 324 sampel (220/104), hanya 7 titik daratan uji, accuracy/F1 1,0 — tidak stabil.
- Perbandingan titik uji: RF 0,9858 vs MNDWI>0 0,9858 vs NDWI>0 0,9929 vs MNDWI Otsu 0,9504 vs NDWI Otsu 0,9433. **Tidak bebas sirkularitas** karena label AI memakai indeks yang sama; bukan bukti RF lebih unggul.
- Kesepakatan piksel RF–MNDWI 94,12% (2016) & 95,58% (2026). Perubahan bersih: RF clean +43,20 ha, MNDWI +174,06 ha, NDWI Otsu −96,75 ha — arah kesimpulan belum stabil.
- Shoreline RF: 35 segmen/112.280,4 m (2016) dan 49/42.344,0 m (2026); median jarak ke MNDWI 46,63 m & 21,21 m, tetapi ekor hingga >1 km. Belum stabil untuk menggantikan MNDWI A2.

### 7.5 Mengapa final masih BLOCKED
Metrik tinggi di atas mengukur konsistensi RF terhadap rekomendasi AI, bukan akurasi terhadap kebenaran lapangan. Sampel daratan uji sangat kecil (16; 5 pada 2016), tidak ada holdout temporal, dan blok berdekatan masih dapat berkorelasi. Training final baru boleh dijalankan setelah label manusia terverifikasi tersedia. Detail lengkap: `documentation/member_3_random_forest_report.md`.

- RF tidak mendeteksi abrasi. Kesimpulan perubahan garis pantai mengacu pada bagian 5.

## 8. Sentinel-2 L2A, Deteksi Tepi, Chain Code, dan Fourier Descriptor (Tahap 6–7)

- **Sentinel-2 L2A (`src/sentinel2_acquisition.py`, `src/sentinel2_preprocessing.py`, `src/sentinel2_segmentation.py`):** 2016-09-01 (S2A, baseline `02.12`, offset `0`) & 2026-09-04 (S2B, baseline `05.12`, offset `−1000`), translasi CRS `32749→32649` tanpa resampling, grid `10 m` (`998×998`, MNDWI efektif `20 m`). Validasi `66/66 PASS`. `MNDWI > 0` + morfologi (`3×3`, `90 px`) + `sea_mask` ditetapkan sebagai metode utama S2 (kesesuaian air vs Landsat `97,48%` & `98,35%`).
- **Deteksi Tepi (`src/edge_detection.py`):** Sobel, Canny (`σ=1,0` Landsat; `σ=1,5` S2), dan batas morfologi 4-tetangga bebas bocoran NoData (`0` tepi palsu di batas awan). Kontur `s2_shoreline_{2016,2026}.geojson` memiliki median jarak simetris `~15,0 m` terhadap kontur Landsat.
- **Chain Code & Fourier Descriptor (`src/contour_representations.py`):** Freeman Chain Code 8-arah Moore-Neighbor (`galat rekonstruksi = 0 piksel` di semua sensor-tahun) serta Fourier Descriptor kompleks (`N=512`, invarian translasi/skala/rotasi/titik awal, `RMSE = 0,000 m` pada `K=256`). Detail lengkap: `documentation/stage_6_sentinel2_dataset_validation_report.md` dan `documentation/stage_7_edge_contour_chain_fourier_report.md`.

## Referensi metode
- McFeeters (1996), NDWI. Xu (2006), MNDWI. Otsu (1979).
- USGS Landsat Collection 2 Level-2 Science Product Guide (scale/offset SR, QA_PIXEL bit).
- Himmelstoss et al., Digital Shoreline Analysis System (DSAS): baseline, transek, NSM, EPR.
