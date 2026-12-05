# Laporan Akhir Penelitian — CoastWatch AI (Tahap 1–12)

**Judul Akademik:**  
*Analisis Perubahan Garis Pantai Akibat Abrasi di Pesisir Demak Periode 2016–2026 Menggunakan Citra Satelit Landsat dan Metode Random Forest*

**Tim Pengembang (Kelompok 4, Informatika ITK — Gasal 2026/2027):**
- **Anggota 1:** Akuisisi Data & Preprocessing (`src/stac_acquisition.py`, `gee_acquisition.py`, `preprocessing.py`, `sentinel2_acquisition.py`, `sentinel2_preprocessing.py`, `notebooks/01_acquisition_preprocessing.ipynb`)
- **Anggota 2:** Pengolahan Citra, Segmentasi, Ekstraksi Garis Pantai, Deteksi Tepi, Chain Code, Fourier Descriptor & Pengukuran (`src/indices.py`, `segmentation.py`, `sentinel2_segmentation.py`, `edge_detection.py`, `contour_representations.py`, `shoreline.py`, `measurement.py`, `stage2.py`, `stage7.py`, `stage8.py`, `notebooks/02_segmentation_shoreline.ipynb`)
- **Anggota 3 (Muhammad Ridho):** Audit Fitur, Paket Bukti & Pelabelan Berbantuan AI, Random Forest & Evaluasi (`src/member3_audit.py`, `ai_labeling.py`, `exploratory_rf.py`, `stage9_evidence.py`, `verification_app.py`, `classification.py`, `notebooks/02b_labeling_interaktif.ipynb`, `notebooks/03_random_forest_training.ipynb`)

> **Catatan Kejujuran Ilmiah:** Seluruh angka geometris dan luas berasal dari eksekusi pipeline nyata atas AOI, baseline, dan zona tanggul/tol yang berstatus `DRAFT`. Pelatihan **Random Forest final** belum mengklaim akurasi penelitian sebelum pelabelan manusia oleh tim mencapai syarat minimum (`>= 100` label di `dataset/labels/reference_points.csv`).

---

## 1. Latar Belakang, Lokasi, dan Tujuan
Pesisir Desa Timbulsloko, Kecamatan Sayung, Kabupaten Demak mengalami dinamika pesisir sangat cepat dalam satu dekade terakhir: di satu sisi pematang tambak dan pesisir alami terus mengalami kemunduran (*retreat*/genangan/penurunan muka tanah/rob), sementara di sisi barat daya terbangun konstruksi **tanggul laut / jalan tol Semarang–Demak** yang membentuk daratan dan struktur garis pantai baru. CoastWatch AI dibangun sebagai pipeline Pengolahan Citra Digital (PCD) terukur dan *reproducible* dari kode sumber yang sama di VS Code lokal maupun Google Colab untuk memetakan dan mengukur perubahan tersebut pada periode **2016–2026**.

---

## 2. Dataset Multi-Sensor dan Konteks Pasang Surut

| Parameter | Landsat 8 OLI/TIRS C2 L2 | Sentinel-2 L2A (MPC STAC) |
|---|---|---|
| **Tahun & Tanggal Akuisisi** | `2016-09-04` (DOY 248) & `2026-08-31` (DOY 243) | `2016-09-01` (DOY 245, S2A) & `2026-09-04` (DOY 247, S2B) |
| **Resolusi & Grid Analisis** | `30 m` asli (`333 × 333` px, `EPSG:32649`) | `10 m` B02/B03/B04/B08 (`998 × 998` px) & `20 m` B11/SCL (`499 × 499` px), `EPSG:32649` (translasi `-10.000.000 m` northing tanpa resampling) |
| **Kalibrasi Radiometri** | `SR = DN × 0,0000275 − 0,2`; `QA_PIXEL` bit `{0,1,2,3,4}` | Baseline `02.12` (offset `0`) & `05.12` (`BOA_ADD_OFFSET = -1000` diterapkan tepat 1 kali); SCL kelas `{0,1,3,8,9,10}` |
| **Fraksi Bersih AOI & Pantai** | `99,1%` (2016); `96,5%` (2026) | AOI `91,28%` (2016) / `99,59%` (2026); zona pantai 300 m **`97,94%` / `98,60%`** |
| **Pasang Surut (`IOC/BIG sema`)** | `2016-09-04 02:48 UTC`: `1,0677 m` (`84,3%` rentang harian); `2026-08-31 02:47 UTC`: `1,6820 m` (`92,4%` rentang harian); selisih relatif harian `+0,098 m`, kedua citra pada fase pasang tinggi | Selisih akuisisi hanya `3–4 hari` dari Landsat; datum vertikal antar-tahun belum terkalibrasi (re-instalasi stasiun `2022-04-25`) |

Atribusi resmi dataset: *Landsat imagery courtesy of the U.S. Geological Survey. Contains modified Copernicus Sentinel data 2016/2026 (via Microsoft Planetary Computer).*

---

## 3. Metodologi Pengolahan Citra Digital

1. **Indeks Spektral Air:** Menghitung `NDWI = (Green - NIR) / (Green + NIR)` (McFeeters, 1996) dan **`MNDWI = (Green - SWIR1) / (Green + SWIR1)`** (Xu, 2006) dengan proteksi pembagi nol dan propagasi `NaN`/`NoData=255`.
2. **Thresholding, Morfologi & `sea_mask`:** Metode utama ditetapkan **`MNDWI > 0` (`zero`)** diikuti *morphological opening/closing* `3×3`, penghapusan objek/lubang kecil setara luas `0,90 ha` (`10 px` @ 30 m / `90 px` @ 10 m / `23 px` @ 20 m), serta pemilihan komponen perairan terhubung terbesar (`sea_mask`) untuk memisahkan kolam tambak terisolasi dari laut terbuka. Metode Otsu ditolak sebagai metode utama karena histogram yang tidak seimbang (~80% perairan) menggeser ambang Otsu ke dalam air keruh (`0,24–0,32`).
3. **Deteksi Tepi & Ekstraksi Kontur:** Evaluasi operator **Sobel**, **Canny** (`σ=1,0` Landsat; `σ=1,5` Sentinel-2), dan **batas morfologi 4-ketetanggaan** dengan jaminan **0 tepi palsu pada lubang `NoData`**. Garis pantai vektor diekstraksi dengan kontur iso-`0,5` (*marching squares*) dan difilter panjang minimum `300 m`.
4. **Representasi Bentuk (Chain Code & Fourier Descriptor):** Kontur diubah menjadi **Freeman Chain Code 8-arah** (*Moore-Neighbor tracing*) yang bersifat *lossless* (`max_reconstruction_pixel_error = 0` di semua sensor-tahun), serta **Complex Fourier Descriptor** (`N=512`) yang invarian terhadap translasi, skala, rotasi, dan titik awal.
5. **Pengukuran Perubahan & Evaluasi Multi-Sensor:** Pengukuran 103 transek tegak lurus baseline lepas pantai (`spacing 100 m`, NSM & EPR) disertai pemisahan **zona pesisir alami** vs **zona tanggul laut/tol**, pemeriksaan area valid-bersama 4-citra pada grid `10 m`, dan penanganan eksplisit *cirrus* jauh di laut lepas (`> 500 m`).
6. **Validasi Manusia & Klasifikasi Random Forest (Anggota 3):** Audit `8` fitur (`SR_B2..SR_B7, NDWI, MNDWI`) pada `200` titik kandidat di `85` blok spasial `1 km`, rancangan split anti-*leakage* (`294 TRAIN` / `106 TEST` di `25` blok uji independen pada `verification_plan.csv`), aplikasi *blind review* lokal/Colab (`src.verification_app`), serta pelatihan `RandomForestClassifier` dengan perbandingan metrik (`confusion matrix`, `accuracy`, `precision`, `recall`, `F1-score`) terhadap `MNDWI > 0` dan `Otsu`.

---

## 4. Ringkasan Hasil Utama & Pembahasan

### 4.1 Tahap 7 — Tepi, Kontur, Chain Code, dan Fourier
- Kesesuaian klasifikasi `clean_water` `MNDWI > 0` antara Sentinel-2 dan Landsat mencapai **`97,48%` (2016)** dan **`98,35%` (2026)** dengan median jarak kontur antar-sensor **~`15,0 m`**.
- **Sobel & Canny** menangkap `94,3%–99,9%` batas pantai terluar (dalam toleransi `2,5 px`), namun presisinya rendah (`19,2%–46,8%`) karena gradien juga mendeteksi tepi pematang tambak di daratan.
- **Freeman Chain Code:** `2.086` & `1.105` langkah (Landsat 2016/2026) dan `9.340` & `10.242` langkah (Sentinel-2 2016/2026), seluruhnya dengan **galat rekonstruksi `0` piksel**.
- **Complex Fourier Descriptor (`N=512`):** `> 98,9%` energi bentuk poligon daratan utama tertangkap pada **`K ≤ 10`** harmonik dan mencapai **`RMSE = 0,000 m`** pada **`K = 256`**. Sentinel-2 memiliki proporsi energi frekuensi tinggi (`k > 10`) lebih besar (`0,67%–1,08%`) daripada Landsat (`0,07%–0,27%`) karena detail pematang `10–20 m`.

### 4.2 Tahap 8 — Dinamika Pesisir Alami vs Tanggul Laut Tol (2016–2026)
- **Kontras dua rezim spasial:**
  - **Pesisir Alami (sayap utara–tengah):** mengalami kemunduran garis pantai rata-rata **`-315,6 m`** pada Landsat (`-31,56 m/thn`, `n=41`) dan **`-689,8 m`** pada Sentinel-2 (`-68,98 m/thn`, `n=43`), dengan kehilangan daratan bersih pada area valid-bersama sebesar **`-38,70 ha`** (Landsat) hingga **`-83,87 ha`** (Sentinel-2, `agreement = 96,25%`).
  - **Zona Tanggul Laut / Tol (barat daya):** garis pantai terluar maju rata-rata **`+1315,0 m`** pada Landsat (`+131,50 m/thn`, `n=42`) dan **`+1134,9 m`** pada Sentinel-2 (`+113,49 m/thn`, `n=39`), dengan penambahan daratan bersih **`+191,07 ha`** (Landsat) / **`+171,12 ha`** (Sentinel-2, `agreement = 93,80%`).
- **Konsistensi Lintas Sensor (`71` transek berpasangan):** korelasi Pearson **`r = 0,9638`**, kesesuaian arah maju/mundur **`88,73%`**, median selisih `ΔNSM (S2−LS)` hanya **`+0,5 m`**.

### 4.3 Tahap 9–10 — Validasi Manusia & Status Random Forest (Anggota 3)
- Seluruh infrastruktur audit (`member3_audit` PASS), paket bukti 5 zona (`stage9_evidence`), UI *blind review* (`verification_app --check` `9/9 PASS`), dan pipeline evaluasi `classification.py` telah diuji penuh.
- Hingga dokumen ini disusun, pelabelan manusia aktif sedang berlangsung di `reference_points.csv`, sehingga model **Random Forest final masih berstatus `BLOCKED` sesuai aturan keamanan ilmiah** hingga `>= 100` label manusia terpenuhi. Hasil eksploratif (`EXPLORATORY_PROVISIONAL`) tersedia terpisah di `outputs/metrics/EXPLORATORY_PROVISIONAL/` dan tidak diklaim sebagai hasil penelitian final.

---

## 5. Keterbatasan Ilmiah & Kesimpulan
1. Perubahan daratan → perairan di Timbulsloko bersifat **multifaktorial** (abrasi/gelombang, penurunan muka tanah, genangan rob, dan alih fungsi tambak), bukan abrasi semata.
2. Random Forest **hanya** mengklasifikasikan kelas piksel `daratan` vs `perairan`, bukan mendeteksi abrasi secara langsung.
3. Belum ada koreksi elevasi pasang surut terikat datum MSL/LWS dan validasi GNSS/orthophoto lapangan; AOI, baseline, dan poligon zona masih berstatus `DRAFT`.
4. **Kesimpulan:** Seluruh 8 ketentuan teknis PCD dan ke-12 tahapan pipeline CoastWatch AI (pengadaan multi-sensor Landsat 8 + Sentinel-2, preprocessing, NDWI/MNDWI, segmentasi, deteksi tepi, kontur, Chain Code, Fourier Descriptor, transek & luas multi-sensor, paket bukti validasi manusia, serta integrasi end-to-end Google Colab) telah terimplementasi, tervalidasi (`66/66`, `46/46`, `46/46`), dan terintegrasi pada branch `main`.
