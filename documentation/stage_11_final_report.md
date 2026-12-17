# Laporan Akhir Penelitian — CoastWatch AI (Tahap 1–12, Revisi Asistensi ke-2)

**Judul Akademik:**  
*Analisis Perubahan Garis Pantai Akibat Abrasi di Pesisir Demak Periode 2016–2026 Menggunakan Citra Satelit Landsat dan Metode Random Forest*

**Tim Pengembang (Kelompok 4, Informatika ITK — Gasal 2026/2027):**
- **Anggota 1 (Thopan):** Akuisisi Data & Preprocessing (`src/stac_acquisition.py`, `gee_acquisition.py`, `preprocessing.py`, `sentinel2_acquisition.py`, `sentinel2_preprocessing.py`, `src/asis2_diagnostics.py`, `notebooks/01_acquisition_preprocessing.ipynb`) · Jatah verifikasi label: `#1–#67` (134 baris)
- **Anggota 2 (Alisha):** Pengolahan Citra, Segmentasi, Ekstraksi Garis Pantai, Deteksi Tepi, Chain Code, Fourier Descriptor & Pengukuran (`src/indices.py`, `segmentation.py`, `sentinel2_segmentation.py`, `edge_detection.py`, `contour_representations.py`, `shoreline.py`, `measurement.py`, `stage2.py`, `stage7.py`, `stage8.py`, `notebooks/02_segmentation_shoreline.ipynb`) · Jatah verifikasi label: `#68–#134` (134 baris)
- **Anggota 3 (Ridho / Muhammad Ridho):** Audit Fitur, Paket Bukti & Pelabelan Berbantuan AI, Random Forest & Evaluasi (`src/member3_audit.py`, `ai_labeling.py`, `exploratory_rf.py`, `stage9_evidence.py`, `verification_app.py`, `classification.py`, `notebooks/02b_labeling_interaktif.ipynb`, `notebooks/03_random_forest_training.ipynb`) · Jatah verifikasi label: `#135–#200` (132 baris)

> **Catatan Kejujuran Ilmiah:** Seluruh angka geometris dan luas berasal dari eksekusi pipeline nyata atas AOI (`aoi/timbulsloko.geojson`), baseline lepas pantai (`aoi/baseline_offshore.geojson`), dan zona tanggul/tol (`aoi/zona_tanggul_tol.geojson`) yang telah disetujui dan difinalisasi tim. Pelatihan **Random Forest final** telah dijalankan pada **386 label terverifikasi manusia** (gabungan Thopan `#1–#67`, Alisha `#68–#134`, dan Ridho `#135–#200`, dengan 14 baris `UNCERTAIN` dikecualikan secara jujur) dan dievaluasi murni pada **99 sampel uji independen di 25 blok spasial 1 km**.

---

## 1. Latar Belakang, Lokasi, dan Rumusan Masalah (3 Poin Fokus)
Pesisir Desa Timbulsloko, Kecamatan Sayung, Kabupaten Demak mengalami dinamika pesisir sangat cepat dalam satu dekade terakhir: di satu sisi pematang tambak dan pesisir alami mengalami kemunduran (*retreat*/genangan/penurunan muka tanah/rob), sementara di sisi barat daya terbangun konstruksi **tanggul laut / jalan tol Semarang–Demak** yang membentuk struktur garis pantai baru. CoastWatch AI dibangun sebagai pipeline Pengolahan Citra Digital (PCD) terukur dan *reproducible* di VS Code lokal maupun Google Colab untuk memetakan perubahan tersebut pada periode **2016–2026**.

Sesuai arahan Asistensi ke-2, penelitian difokuskan pada **3 Rumusan Masalah** (tanpa klaim laju perubahan tahunan karena hanya memakai 2 titik waktu pengamatan):
1. **RM-1 (Perubahan Posisi Garis Pantai):** Bagaimana pergeseran posisi garis pantai bersih (*Net Shoreline Movement* / NSM, satuan meter) di pesisir Timbulsloko–Sayung, Demak antara tahun **2016** dan **2026** pada zona pesisir alami dibandingkan zona tanggul laut/tol?
2. **RM-2 (Estimasi Perubahan Luas & Konsistensi Lintas Sensor):** Berapa estimasi perubahan luas tutupan daratan dan perairan (satuan hektare) pada area valid-bersama antara tahun **2016** dan **2026**, serta bagaimana konsistensinya lintas sensor (**Landsat 8** vs **Sentinel-2** setelah penyamaan resolusi/grid)?
3. **RM-3 (Evaluasi Metode Tambahan Random Forest):** Bagaimana kinerja klasifikasi biner **Random Forest** (`0 = Daratan`, `1 = Perairan`) yang dilatih pada sampel gabungan 2016+2026 dengan pembagian per wilayah (blok spasial 1 km) dan penanganan ketidakseimbangan kelas dibandingkan segmentasi **`MNDWI > 0`** dan **`Otsu`** saat diuji per tahun (**2016** & **2026**)?

---

## 2. Akuisisi Data, Eksplorasi, Persentase Awan, Jam Akuisisi, & Pasang Surut

| Parameter | Landsat 8 OLI/TIRS C2 L2 (Utama) | Sentinel-2 L2A (Pembanding Multi-Sensor) |
|---|---|---|
| **Tanggal & Jam Akuisisi Pasti (UTC / WIB)** | `2016-09-04 02:48:19 UTC` (**`09:48:19 WIB`**, DOY 248) & `2026-08-31 02:47:56 UTC` (**`09:47:56 WIB`**, DOY 243) — selisih jam hanya **23 detik**, musim kemarau sama (selisih 5 hari kalender) | `2016-09-01 02:59:42 UTC` (**`09:59:42 WIB`**, S2A) & `2026-09-04 02:35:49 UTC` (**`09:35:49 WIB`**, S2B) — selisih hanya `3–4 hari` dari Landsat |
| **Persentase & Rincian Awan (Scene vs AOI)** | Scene penuh: `39,71%` (2016), `9,33%` (2026) · **AOI (`109.958 px`):** 2016 **`99,95%` valid** (awan hanya **`15 px` / `0,01%`**, bayangan `0`, cirrus `0`, non-fisik `39 px`); 2026 **`97,36%` valid** (awan `581 px`, *dilated* `1.486 px`, bayangan `1.566 px` = `~2,64%` di-mask) | Scene penuh: `11,63%` (2016), `3,53%` (2026) · AOI bersih SCL: `91,28%` (2016) / `99,59%` (2026); zona pantai 300 m **`97,96%` / `98,60%`** |
| **Kalibrasi DN → Reflektansi & Masking** | `SR = DN × 0,0000275 − 0,2`; `QA_PIXEL` bit `{0,1,2,3,4}` | Baseline `02.12` (offset `0`) & `05.12` (`BOA_ADD_OFFSET = -1000` diterapkan 1 kali); SCL `{0,1,3,8,9,10}` |
| **Resolusi & Penyamaan Grid** | `30 m` asli (`333 × 333` px, `EPSG:32649`), grid identik 2016 & 2026 | `10 m` B02/B03/B04/B08 & `20 m` B11/SCL (`EPSG:32649`). **Sensor tidak dicampur mentah:** perbandingan lintas sensor menyamakan resolusi & grid terlebih dahulu (`10 m` *nearest-neighbor* untuk mask biner) |
| **Kondisi Pasang Surut (`IOC/BIG sema`)** | `2016`: `1,0677 m` (`84,3%` rentang harian); `2026`: `1,6820 m` (`92,4%` rentang harian); keduanya pada **fase pasang tinggi** dengan selisih relatif harian `+0,098 m` | Penanganan pasang surut: menyamakan musim/bulan & jam akuisisi (`~09:48 WIB`), memeriksa kurva pasut IOC/BIG, dan mencatat selisih datum pasca re-instalasi stasiun `2022-04-25` sebagai batas ketidakpastian |

- **Eksplorasi True Color vs False Color & Skala Reflektansi:** Visualisasi perbandingan `True Color (SR_B4-B3-B2)` vs `False Color (SWIR1-NIR-Red)` tersimpan di `outputs/figures/asis2_02_true_vs_false_color.png` dan histogram skala reflektansi `SR_B2–SR_B7` per tahun di `outputs/figures/asis2_01_sr_reflectance_histograms.png`.
- Atribusi resmi dataset: *Landsat imagery courtesy of the U.S. Geological Survey. Contains modified Copernicus Sentinel data 2016/2026 (via Microsoft Planetary Computer).*

---

## 3. Metodologi Pengolahan Citra Digital & Diagnosis Histogram (Revisi Asistensi ke-2)

1. **Diagnosis Histogram NDWI Menumpuk di `1,0` vs Keunggulan MNDWI (`outputs/figures/asis2_03_histogram_diagnosis_ndwi_mndwi.png`):**
   - Audit skala reflektansi (`outputs/metrics/asis2_reflectance_and_histogram_audit.csv`) menemukan bahwa algoritma koreksi atmosfer LaSRC pada Landsat C2 L2 menghasilkan **`SR_B5 (NIR) < 0`** pada **60,04% piksel valid (65.981 px) di 2016** dan **53,05% (56.800 px) di 2026** di atas perairan gelap Laut Jawa.
   - Karena `Green > 0` dan `NIR < 0`, nilai `(Green - NIR) / (Green + NIR)` melebihi `+1,0` lalu terpotong oleh `clip(-1, 1)` sehingga **menumpuk tepat di `NDWI = 1,000`** (`60,04%` pada 2016; `53,05%` pada 2026).
   - Sebaliknya, `SR_B6 (SWIR1) < 0` hanya terjadi pada **0,24% (264 px) di 2016** dan **0,02% (17 px) di 2026**, sehingga histogram **MNDWI bersih (tidak menumpuk di `1,0`)** dan dipilih sebagai indeks air utama.
2. **Alasan Pemilihan Ambang `0,0` vs `Otsu` & Uji Filter Median `3×3`:**
   - Pada MNDWI, karena ~80% piksel AOI adalah perairan, metode **Otsu** tertarik ke puncak perairan (`0,2695` di 2016; `0,3164` di 2026) sehingga memotong perairan pantai keruh/dangkal menjadi daratan. **Ambang tetap `0,0`** berada dekat lembah histogram dan bermakna fisika langsung (`Green > SWIR1`), diikuti morfologi *opening/closing* `3×3`, penghapusan noise `< 0,90 ha` (`10 px` @ 30 m), dan `sea_mask` untuk memisahkan tambak terisolasi dari laut terbuka.
   - Uji sensitivitas opsional **filter median `3×3` sebelum thresholding** (`outputs/metrics/asis2_median_filter_sensitivity.csv`, `outputs/figures/asis2_04_median_filter_comparison.png`) menunjukkan kesesuaian `99,20%` (2016) dan `99,21%` (2026) untuk `MNDWI > 0` (perubahan `+63,18 ha` / `+60,75 ha` karena pematang tambak 1 piksel ikut terhaluskan), sedangkan pada Otsu justru menggeser ambang makin tinggi (`0,2773` & `0,3324`). Karena itu, pipeline utama mempertahankan `MNDWI > 0` + morfologi terkontrol pasca-thresholding.
3. **Deteksi Tepi, Ekstraksi Kontur, Chain Code, & Fourier Descriptor:**
   - Evaluasi **Sobel**, **Canny**, dan **batas morfologi 4-ketetanggaan** (`0` tepi palsu pada lubang `NoData`), ekstraksi kontur iso-`0,5` (*marching squares*, panjang minimum `300 m`), **Freeman Chain Code 8-arah** (*lossless*, galat `0` piksel), dan **Complex Fourier Descriptor** (`N=512`).
4. **Pengukuran Perubahan Bersih (Tanpa Klaim Laju Tahunan):**
   - Pengukuran 103 transek tegak lurus baseline lepas pantai (`spacing 100 m`) melaporkan **Net Shoreline Movement (NSM, meter)** dan perubahan luas **area valid-bersama (hektare)** dengan pemisahan **pesisir alami** vs **zona tanggul laut/tol**. Karena hanya menggunakan **2 titik waktu (2016 & 2026)**, penelitian ini **tidak mengklaim laju perubahan tahunan (EPR m/tahun)** sebab tidak diketahui dinamika kecepatan perubahan di tahun-tahun antara.
5. **Validasi Manusia & Desain Random Forest (Anggota 3):**
   - **Mengapa Random Forest:** Ringan, non-parametrik, cocok untuk 8 fitur spektral/indeks (`SR_B2..SR_B7, NDWI, MNDWI`) dengan jumlah sampel terbatas (100–400 titik), tahan multikolinearitas, serta menghasilkan *feature importance* yang transparan (tidak butuh Deep Learning).
   - **Strategi Training & Split Wilayah:** Sampel berlabel dari **2016 dan 2026 digabung** untuk melatih satu model agar generalisasi lintas kondisi atmosfer/musim lebih kuat, lalu **diuji per tahun (2016 & 2026 secara terpisah)** serta keseluruhan (`rf_per_year_test_comparison.csv`). Pembagian Train/Test dilakukan **per wilayah (blok spasial `1 km × 1 km`)**, bukan acak per piksel, untuk mencegah *spatial data leakage* (`294 TRAIN` / `106 TEST` di `25` blok uji independen pada `verification_plan.csv`).
   - **Penanganan Ketidakseimbangan Kelas (~80% air vs ~20% darat):** Menerapkan `class_weight="balanced"` pada `RandomForestClassifier` dan memprioritaskan evaluasi **`F1-macro`**, **`Precision/Recall/F1` per kelas (khususnya kelas minoritas Daratan)**, serta *Confusion Matrix* — bukan hanya `accuracy` global yang dapat terlihat tinggi semu akibat kelas mayoritas.

---

## 4. Ringkasan Hasil Utama & Pembahasan

### 4.1 Tahap 7 — Tepi, Kontur, Chain Code, dan Fourier
- Kesesuaian klasifikasi `clean_water` `MNDWI > 0` antara Sentinel-2 dan Landsat mencapai **`97,48%` (2016)** dan **`98,35%` (2026)** dengan median jarak kontur antar-sensor **~`15,0 m`**.
- **Sobel & Canny** menangkap `94,3%–99,9%` batas pantai terluar (dalam toleransi `2,5 px`), namun presisinya rendah (`19,2%–46,8%`) karena gradien juga mendeteksi tepi pematang tambak di daratan.
- **Freeman Chain Code:** `2.086` & `1.105` langkah (Landsat 2016/2026) dan `9.340` & `10.242` langkah (Sentinel-2 2016/2026), seluruhnya dengan **galat rekonstruksi `0` piksel**.
- **Complex Fourier Descriptor (`N=512`):** `> 98,9%` energi bentuk poligon daratan utama tertangkap pada **`K ≤ 10`** harmonik dan mencapai **`RMSE = 0,000 m`** pada **`K = 256`**. Sentinel-2 memiliki proporsi energi frekuensi tinggi (`k > 10`) lebih besar (`0,67%–1,08%`) daripada Landsat (`0,07%–0,27%`) karena detail pematang `10–20 m`.

### 4.2 Tahap 8 — Perubahan Bersih Pesisir Alami vs Tanggul Laut Tol (2016 → 2026)
- **Kontras dua rezim spasial (perubahan bersih kumulatif 2016 → 2026, bukan laju tahunan):**
  - **Pesisir Alami (sayap utara–tengah):** mengalami kemunduran garis pantai rata-rata **`-315,6 m`** pada Landsat (`n=41`) dan **`-689,8 m`** pada Sentinel-2 (`n=43`), dengan kehilangan daratan bersih pada area valid-bersama sebesar **`-38,70 ha`** (Landsat) hingga **`-83,87 ha`** (Sentinel-2, `agreement = 96,25%`).
  - **Zona Tanggul Laut / Tol (barat daya):** garis pantai terluar maju rata-rata **`+1315,0 m`** pada Landsat (`n=42`) dan **`+1134,9 m`** pada Sentinel-2 (`n=39`), dengan penambahan daratan bersih **`+191,07 ha`** (Landsat) / **`+171,12 ha`** (Sentinel-2, `agreement = 93,80%`).
- **Konsistensi Lintas Sensor (`71` transek berpasangan):** korelasi Pearson **`r = 0,9638`**, kesesuaian arah maju/mundur **`88,73%`**, median selisih `ΔNSM (S2−LS)` hanya **`+0,5 m`**.

### 4.3 Tahap 9–10 — Validasi Manusia & Hasil Random Forest Final (Anggota 3)
- **Kelengkapan Verifikasi Manusia:** Seluruh **400 baris** (200 titik × 2 tahun) telah diperiksa oleh tim (**Thopan `#1–#67`**, **Alisha `#68–#134`**, **Ridho `#135–#200`**), menghasilkan **386 label valid `Daratan (0)` / `Perairan (1)`** (`191` di 2016; `195` di 2026; `85` Daratan & `301` Perairan pada `85/85` blok spasial 1 km) serta `14` baris `UNCERTAIN` yang tidak dipaksakan masuk training.
- **Evaluasi Random Forest Final (Holdout Spasial 25 Blok Independen: `287 TRAIN` / `99 TEST`, `0` tumpang tindih):**
  - **Gabungan (`n=99`):** Accuracy **`91,92%`** (`91/99`; CM: `16 TN, 3 FP, 5 FN, 75 TP`), **`F1-Daratan = 0,8000`** (`Precision 0,7619`, `Recall 0,8421`), **`F1-Perairan = 0,9494`** (`Precision 0,9615`, `Recall 0,9375`), **`F1-macro = 0,8747`**, **`IoU-macro = 0,7851`** (`IoU Daratan = 0,6667`, `IoU Perairan = 0,9036`).
  - **Uji Per Tahun:** **2016 (`n=48`)** → Accuracy **`93,75%`**, `F1-macro = 0,9016`, `IoU-macro = 0,8261`; **2026 (`n=51`)** → Accuracy **`90,20%`**, `F1-macro = 0,8501`, `IoU-macro = 0,7496`.
  - **Perbandingan vs Metode Indeks pada Titik Uji Sama (`n=99`):** Random Forest (`F1-macro 0,8747`, `F1-Daratan 0,8000`, `IoU-macro 0,7851`) mengungguli **`MNDWI > 0`** (`F1-macro 0,8429`, `F1-Daratan 0,7333`, `IoU-macro 0,7440`, `Recall Daratan 57,89%`) maupun **`MNDWI Otsu`** (`F1-macro 0,8616`, `F1-Daratan 0,7805`, `IoU-macro 0,7658`), membuktikan bahwa penggunaan 8 fitur + `class_weight="balanced"` memperbaiki deteksi kelas minoritas Daratan secara signifikan (terutama di area tambak/lahan basah 2026).
  - **Diagnostik Anti-Overfitting:** Status **`SEHAT (Generalisasi Baik)`** — `train_f1_macro = 0,9532` vs `test_f1_macro = 0,8747` (`gap = 0,0785`), `train_accuracy = 96,52%` vs `test_accuracy = 91,92%` (`gap = 4,60%`), `oob_accuracy = 82,93%`, dan `3-Fold Spatial CV F1-macro = 0,7659 ± 0,0270`. Fitur paling berpengaruh: `SR_B5/NIR (0,1964)`, `NDWI (0,1793)`, `SR_B4/Red (0,1687)`, dan `SR_B7/SWIR2 (0,1216)`.
  - **Kesesuaian Peta Raster Penuh:** Kesepakatan piksel RF vs `MNDWI > 0` sebesar **`86,27%` (2016)** dan **`90,94%` (2026)** (`outputs/classification/rf_classification_2016.tif` & `2026.tif`).

---

## 5. Keterbatasan Ilmiah & Kesimpulan
1. Perubahan daratan → perairan di Timbulsloko bersifat **multifaktorial** (abrasi/gelombang, penurunan muka tanah, genangan rob, dan alih fungsi tambak), bukan abrasi semata.
2. Dengan 2 waktu pengamatan (2016 & 2026), sistem hanya mengukur **perubahan bersih kumulatif (NSM meter & luas hektare)**, bukan kecepatan/laju abrasi tahunan.
3. Random Forest **hanya** mengklasifikasikan kelas piksel `daratan` vs `perairan`, bukan mendeteksi abrasi secara langsung.
4. Belum ada koreksi elevasi pasang surut terikat datum MSL/LWS dan validasi GNSS/orthophoto lapangan; batas AOI (`aoi/timbulsloko.geojson`), baseline (`aoi/baseline_offshore.geojson`), dan zona tanggul/tol (`aoi/zona_tanggul_tol.geojson`) ditetapkan final berdasarkan interpretasi visual tim.
5. **Kesimpulan:** Seluruh pipeline inti PCD, diagnostik Asistensi ke-2 (penyebab tumpukan histogram `NDWI = 1,0`, validasi `MNDWI > 0` vs `Otsu`, uji filter median `3×3`, jam akuisisi/awan/pasang surut, penyamaan resolusi lintas sensor, serta desain RF gabungan 2016+2026 dengan split wilayah 1 km dan `class_weight="balanced"`), serta integrasi end-to-end Google Colab telah terimplementasi dan terdokumentasi pada branch `main`.
