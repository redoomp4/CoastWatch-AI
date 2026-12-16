# Ringkasan Revisi Asistensi ke-2 PCD B4 & Bank Q&A Sidang Individu

Dokumen ini memetakan **setiap catatan dari `documentation/Notulensi_asis_ke_2_PCD_B4.docx`** ke bukti implementasi aktual di repository, sekaligus menyediakan **bank jawaban singkat** untuk penilaian individu seluruh anggota:
- **Anggota 1 — Thopan Rahman Hakim (`11241084`)** (Akuisisi & Preprocessing · jatah label `#1–#67`)
- **Anggota 2 — Alisha Zalfa Safitri (`11241010`)** (PCD, Segmentasi, Kontur, Transek & Lintas Sensor · jatah label `#68–#134`)
- **Anggota 3 — Muhammad Ridho Alfarod (`11241060`)** (Verifikasi Manusia, Random Forest & Evaluasi · jatah label `#135–#200`)

---

## A. Matriks Tindak Lanjut Notulensi Asistensi ke-2

| No | Poin Catatan Asistensi ke-2 | Tindak Lanjut & Bukti Aktual di Proyek |
|---|---|---|
| 1 | **Histogram janggal numpuk di sekitar `1`, cari tahu apa yang salah & cek skala reflektansi tiap tahun** | **TERPECAHKAN & DOKUMENTASI LENGKAP:** `src/asis2_diagnostics.py` → `outputs/metrics/asis2_reflectance_and_histogram_audit.csv`, `outputs/figures/asis2_01_sr_reflectance_histograms.png`, & `asis2_03_histogram_diagnosis_ndwi_mndwi.png`. Penyebab: pada Landsat 8 C2 L2, koreksi atmosfer LaSRC menghasilkan **`SR_B5 (NIR) < 0`** pada **60,04% piksel (2016)** dan **53,05% (2026)** di laut gelap, sehingga `(Green-NIR)/(Green+NIR) > 1` lalu terjepit oleh `clip(-1,1)` tepat ke **`NDWI = 1,000`**. Sebaliknya `SR_B6 (SWIR1) < 0` hanya **0,24% (2016)** dan **0,02% (2026)**, sehingga **histogram MNDWI bersih**. |
| 2 | **Pilih ambang `0` dibanding `Otsu` & siapkan argumen keduanya** | Pipeline utama memakai **`MNDWI > 0`**. Argumen & angka lengkap di `stage_11_final_report.md` Bab 3 dan Bagian B No. 2 di bawah (`Otsu` bergeser ke `0,2695–0,3164` karena ~80% AOI air; ambang `0,0` dekat lembah histogram dan bermakna fisika `Green = SWIR1`). |
| 3 | **Rumusan masalah cukup 3 saja (jangan 5) & hapus klaim laju perubahan jika hanya 2 waktu** | `stage_11_final_report.md` & `stage_11_presentation_outline.md` sudah direvisi menjadi **3 Rumusan Masalah fokus** dan **menghapus klaim laju tahunan (`m/tahun` / EPR)**; hanya melaporkan **perubahan bersih kumulatif (NSM meter & luas hektare)** antara 2016 dan 2026. |
| 4 | **Catat jam akuisisi, persentase awan, & pengaruh/penanganan pasang surut** | Ditonjolkan di Bab 2 laporan & Slide 2–3: jam pasti Landsat **`09:48:19 WIB` (`02:48:19 UTC`, 2016) vs `09:47:56 WIB` (`02:47:56 UTC`, 2026)** (selisih **23 detik**; Sentinel-2 `09:59:42` & `09:35:49 WIB`), AOI valid **`99,95%` (awan hanya `15 px` / `0,01%`, 2016)** & **`97,36%` (`2,64%` awan/bayangan, 2026)**, serta data pasut `IOC/BIG sema` (keduanya **fase pasang tinggi** `84,3%` vs `92,4%` rentang harian, selisih relatif `+0,098 m`). |
| 5 | **Eksplorasi True Color vs False Color** | Figur eksplorasi khusus 2×2 dibuat di `outputs/figures/asis2_02_true_vs_false_color.png` (`True Color B4-B3-B2` vs `False Color SWIR1-NIR-Red` disertai tanggal, jam UTC/WIB, dan % awan AOI). |
| 6 | **Konversi DN → reflektansi, masking awan, samakan grid & samakan resolusi jika campur Landsat–Sentinel** | Sudah berjalan di `src/preprocessing.py` (`DN×0,0000275 − 0,2`, `QA_PIXEL` bit 0–4, `check_alignment()` identik `333×333` `EPSG:32649`) & `src/stage8.py` (Landsat & Sentinel-2 **tidak dicampur mentah**; perbandingan lintas sensor menyamakan resolusi & grid `10 m` terlebih dahulu). |
| 7 | **Opsional: filter median sebelum thresholding + morfologi buang noise** | Uji sensitivitas filter median `3×3` sebelum thresholding diimplementasikan di `src/asis2_diagnostics.py` → `outputs/metrics/asis2_median_filter_sensitivity.csv` & `asis2_04_median_filter_comparison.png` (kesesuaian `99,20%` & `99,21%` dengan `MNDWI > 0` standar; median `3×3` cenderung menghaluskan pematang tambak 1 piksel sehingga pipeline utama tetap memakai morfologi `3×3` + hapus objek `< 10 px` pasca-thresholding). |
| 8 | **RF: pembagian per wilayah, latih gabungan 2016+2026 → uji per tahun, atasi class imbalance, & siapkan alasan pakai RF** | Sudah aktif & diperkuat di `src/classification.py`: (a) split **per wilayah (blok spasial `1 km × 1 km`)** anti *leakage*; (b) **latih gabungan 2016+2026**, lalu **uji per tahun (2016 & 2026)** dengan output baru `rf_per_year_test_comparison.csv`; (c) tangani ketidakseimbangan (~80% air) lewat **`class_weight="balanced"`** & laporkan **`F1-macro` + `F1-Daratan`** (bukan hanya `accuracy`). |

---

## B. Bank Pertanyaan & Jawaban Singkat untuk Sidang Individu (Wajib Dipelajari Semua Anggota)

### 1. Kenapa histogram NDWI menumpuk di sekitar nilai `1,0`? Apa yang salah?
- **Jawaban:** Itu bukan bug rumus NDWI, melainkan efek **koreksi atmosfer LaSRC** pada produk resmi USGS Landsat 8 Collection 2 Level-2 di atas laut gelap. Nilai reflektansi `SR_B5 (NIR)` menjadi sedikit negatif (`-0,001` s/d `-0,017`) pada **60,0% piksel (2016)** dan **53,1% piksel (2026)**. Saat dimasukkan ke `(Green - NIR)/(Green + NIR)` dengan `Green > 0`, hasilnya melebihi `+1,0` dan saat di-`clip(-1, 1)` menumpuk tepat di **`1,0`**. Sebaliknya pada `SR_B6 (SWIR1)`, piksel negatif hanya **0,24% (2016)** dan **0,02% (2026)**, sehingga histogram **MNDWI bersih** dan tidak menumpuk di `1,0`.

### 2. Kenapa memilih ambang `0,0` (MNDWI > 0), bukan Otsu? Bagaimana bedanya?
- **Jawaban:**
  - **Jika pakai Otsu:** Otsu mencari ambang yang memaksimalkan varians antarkelas, sehingga sangat sensitif terhadap ketidakseimbangan jumlah piksel. Karena ~80% wilayah AOI berupa laut terbuka, ambang Otsu tertarik naik ke sisi bukit perairan (**`0,270` di 2016** dan **`0,316` di 2026**). Akibatnya, air pantai yang keruh/dangkal (`MNDWI` antara `0,0` dan `0,3`) salah diklasifikasikan sebagai daratan.
  - **Jika pakai ambang `0,0`:** Secara visual lebih dekat ke lembah bawah pemisah dua kelas, dan secara fisika langsung berarti `Green > SWIR1` (air menyerap SWIR sangat kuat). Validasi silang dengan Sentinel-2 juga menunjukkan kesesuaian sangat tinggi (**`97,48%` di 2016** dan **`98,35%` di 2026**).

### 3. Bagaimana pengaruh pasang surut pada hasil, dan bagaimana kalian menanganinya?
- **Jawaban:** Pesisir Demak sangat landai; jika satu citra diambil saat surut dan citra lain saat pasang tinggi, area daratan yang hanya tergenang sesaat bisa keliru terbaca sebagai abrasi.
- **Cara penanganan kami:**
  1. Memilih dua citra pada **musim kemarau & tanggal berdekatan** (`4 Sep 2016` vs `31 Agu 2026`, selisih hanya 5 hari kalender).
  2. Memastikan **jam akuisisi hampir sama persis** (`02:48:19 UTC` = **`09:48:19 WIB`** vs `02:47:56 UTC` = **`09:47:56 WIB`**, selisih hanya **23 detik**).
  3. Memverifikasi data tinggi muka laut stasiun **IOC/BIG Semarang (`sema`)**: keduanya sama-sama berada pada **fase pasang tinggi** (`84,3%` vs `92,4%` rentang harian, selisih relatif harian hanya `+0,098 m`), serta mencatat secara jujur batas datum vertikal pasca re-instalasi sensor `2022`.
  4. **Untuk pengaruh awan:** meskipun awan 1 scene Landsat 2016 adalah `39,71%`, di dalam AOI Timbulsloko hanya ada **`15` piksel awan (`0,01%`)**; pada 2026 sekitar **`2,64%`** piksel awan/bayangan di-mask menjadi `NoData` (`0` tepi palsu pada kontur, dan luas perubahan hanya dihitung pada area valid-bersama kedua tahun).

### 4. Kenapa tidak membahas "laju abrasi per tahun (m/tahun)"?
- **Jawaban:** Karena penelitian ini hanya memakai **2 titik waktu pengamatan (2016 dan 2026)**. Dengan hanya awal dan akhir, kita tidak mengetahui pola kecepatan perubahan di tahun-tahun antara (apakah linier, mendadak karena pembangunan tol, atau akibat badai/rob tertentu). Maka kami hanya melaporkan **perubahan bersih kumulatif (NSM dalam meter dan perubahan luas dalam hektare)** sesuai 3 rumusan masalah.

### 5. Apakah kalian memakai filter median sebelum thresholding? Apa dampaknya?
- **Jawaban:** Kami sudah menguji **filter median `3×3`** sebelum thresholding MNDWI sebagai analisis sensitivitas (`asis2_median_filter_sensitivity.csv`). Hasilnya `99,20%` (2016) dan `99,21%` (2026) piksel tetap sama dengan `MNDWI > 0` tanpa median, tetapi filter median `3×3` sedikit menghapus pematang tambak tipis selebar 1 piksel (`30 m`) sehingga luas air bertambah ~`61–63 ha`. Karena itu, pipeline utama memakai `MNDWI > 0` diikuti operasi morfologi `3×3` dan penghapusan objek kecil (`< 10 px`) agar batas pematang lebih terjaga.

### 6. Kalau pakai Landsat 8 (30 m) dan Sentinel-2 (10 m/20 m), apakah dicampur langsung?
- **Jawaban:** **Tidak pernah dicampur mentah.** Masing-masing sensor diproses dulu pada resolusi aslinya, baru saat perbandingan lintas sensor (Tahap 8) dilakukan **penyamaan grid & resolusi** (proyeksi `EPSG:32649`, grid `10 m` *nearest-neighbor* untuk mask kelas biner) dan dihitung hanya pada **area valid-bersama** agar bebas bias awan.

### 7. Kenapa memakai Random Forest sebagai model tambahan? Kenapa bukan Deep Learning?
- **Jawaban:** Random Forest merupakan metode klasifikasi tabular/piksel yang ringan, cocok untuk 8 fitur spektral & indeks (`SR_B2–SR_B7, NDWI, MNDWI`), tidak membutuhkan ribuan citra berlabel seperti CNN/U-Net (sampel manual kita 100–400 titik), tahan terhadap multikolinearitas antarband, dan menghasilkan *feature importance* yang mudah diinterpretasikan secara ilmiah. Model tambahan ini baru dijalankan setelah seluruh pipeline PCD utama selesai.

### 8. Bagaimana pembagian data Train/Test Random Forest? Per piksel atau per wilayah?
- **Jawaban:** **Per wilayah (Spatial Block Split `1 km × 1 km`)**, bukan acak per piksel. Jika dibagi acak per piksel, piksel bertetangga yang nilai spektralnya hampir sama akan masuk ke train dan test sekaligus (*spatial data leakage*) sehingga akurasi terlihat tinggi palsu. Dengan `verification_plan.csv`, `25` blok uji `1 km` terpisah sepenuhnya dari blok latih (`0` tumpang tindih).

### 9. Random Forest dilatih per tahun atau gabungan? Bagaimana pengujiannya?
- **Jawaban:** **Dilatih dengan sampel gabungan 2016 + 2026** agar satu model mengenali variasi spektral/atmosfer kedua tahun, kemudian **diuji secara terpisah per tahun (2016 dan 2026)** maupun gabungan (`rf_per_year_test_comparison.csv`) sehingga terlihat apakah kinerja model konsisten di kedua citra.

### 10. Apakah kelasnya seimbang? Bagaimana penanganannya agar akurasi tidak menipu?
- **Jawaban:** **Tidak seimbang** — sekitar ~80% AOI adalah perairan dan hanya ~20% daratan. Jika tidak ditangani, model bisa condong menebak "Perairan" terus dan tetap mendapat `accuracy ~80%` padahal gagal mengenali daratan.
- **Penanganan kami:** (1) Mengaktifkan **`class_weight="balanced"`** pada `RandomForestClassifier` agar kesalahan pada kelas minoritas (`Daratan`) diberi penalti lebih besar saat training; (2) Menilai kinerja memakai **`IoU` (`iou_daratan`, `iou_perairan`, `iou_macro`), `F1-Daratan`, `F1-Perairan`, `F1-macro`**, *Precision*, *Recall*, dan *Confusion Matrix*, bukan hanya `accuracy`.
