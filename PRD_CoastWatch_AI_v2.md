# PRODUCT REQUIREMENTS DOCUMENT (PRD)
# CoastWatch AI
## Coastal Erosion Monitoring & Shoreline Change Detection System

**Versi:** 1.0  
**Mata kuliah:** Pengolahan Citra Digital (PCD) – Gasal 2026/2027  
**Tema:** Abrasi dan rob pesisir Demak  
**Lokasi studi awal:** Desa Timbulsloko dan area pesisir sekitarnya, Kabupaten Demak, Jawa Tengah  
**Periode analisis:** 2016–2026  
**Platform pengerjaan:** Google Earth Engine, Google Colab, Python, Antigravity
**Repository utama:** https://github.com/redoomp4/CoastWatch-AI  
**Tim:** 3 mahasiswa

---

### 0. Repository dan Cara Kerja Agent

Repository resmi proyek:
- GitHub: https://github.com/redoomp4/CoastWatch-AI
- Branch kerja default: `main`, kecuali tim menentukan branch lain.
- File instruksi agent: `AGENTS.md`.
- Dokumen kebutuhan proyek: `PRD_CoastWatch_AI.md` (atau `PRD.md` jika nama file telah diseragamkan di repository).

Antigravity harus bekerja langsung pada folder repository yang sedang dibuka. Jika repository belum tersedia secara lokal, clone repository resmi tersebut terlebih dahulu. Sebelum mengubah apa pun, periksa branch, status Git, seluruh file, notebook, konfigurasi, dan hasil kerja yang sudah ada. Jangan menimpa atau menghapus pekerjaan yang valid.

**Target eksekusi agent adalah pipeline end-to-end**, mulai dari pemeriksaan repository dan pencarian/verifikasi dataset, akuisisi data, preprocessing, pengolahan citra, ekstraksi garis pantai, pengukuran perubahan, training Random Forest, sampai evaluasi dan visualisasi model. Pembagian tugas anggota adalah pembagian tanggung jawab akademik tim, bukan batas teknis yang membuat agent berhenti setelah satu notebook.

Agent harus:
1. Menemukan dan memverifikasi dataset yang benar-benar tersedia untuk AOI dan periode penelitian.
2. Mengambil/mengunduh atau menyiapkan proses ekspor dataset melalui sumber resmi.
3. Menjalankan seluruh tahapan yang dapat dijalankan dengan data dan akses yang tersedia.
4. Membuat catatan tahap yang sudah selesai, belum selesai, dan alasan penghambatnya.
5. Melanjutkan tahap berikutnya secara otomatis selama input dan dependensinya tersedia.
6. Berhenti hanya pada hambatan nyata yang memerlukan tindakan pengguna, misalnya autentikasi Google Earth Engine, persetujuan AOI final, atau label referensi yang memerlukan interpretasi manusia.
7. Tidak mengarang scene, label, hasil, metrik, atau menyatakan proses berhasil jika belum benar-benar dijalankan.

**Catatan akses data:** Google Earth Engine mungkin memerlukan akun yang sudah terdaftar dan autentikasi pengguna. Agent harus memeriksa apakah akses tersedia. Jika tidak, siapkan script ekspor GEE dan instruksi autentikasi yang singkat; jangan meminta password/token pengguna dan jangan menaruh credential di repository. Jika GEE tidak dapat digunakan, cari alternatif unduh resmi USGS EarthExplorer dan dokumentasikan keterbatasannya.

**Label referensi:** Random Forest memerlukan label daratan/perairan yang dapat dipertanggungjawabkan. Agent boleh menyiapkan alat/template digitasi, menampilkan sampel kandidat, dan menguji pipeline dengan data contoh sintetis yang diberi label jelas sebagai TEST ONLY. Namun, agent tidak boleh menganggap label sintetis sebagai label penelitian atau melaporkan metriknya sebagai hasil penelitian. Jika label valid belum tersedia, selesaikan seluruh tahap lain, siapkan template label, lalu minta pengguna/tim melakukan validasi visual.

---

# 1. Ringkasan Produk

CoastWatch AI adalah sistem analisis perubahan garis pantai berbasis citra satelit yang membantu mengidentifikasi perubahan batas daratan dan perairan di pesisir Demak pada periode 2016–2026. Sistem menggunakan citra Landsat Collection 2 Level-2, teknik pengolahan citra digital seperti cloud masking, perhitungan NDWI/MNDWI, thresholding, segmentasi, ekstraksi garis pantai, serta pengukuran perubahan garis pantai dan luas area.

Random Forest digunakan sebagai komponen Machine Learning tambahan untuk mengklasifikasikan piksel menjadi daratan dan perairan serta membandingkan hasilnya dengan metode indeks air dan thresholding. Model tidak boleh dianggap sebagai bukti tunggal bahwa perubahan daratan disebabkan abrasi.

Rob/pasang laut menjadi konteks permasalahan dan faktor yang perlu dipertimbangkan. Deteksi atau pemetaan rob bukan fitur wajib pada versi awal karena memerlukan data waktu kejadian/pasang surut dan citra yang sesuai. Jangan menyimpulkan genangan rob hanya dari satu citra tanpa validasi.

## 2. Latar Belakang

Pesisir Demak mengalami permasalahan perubahan garis pantai, abrasi, dan genangan pesisir. Citra satelit dapat digunakan untuk membandingkan kondisi pesisir pada waktu berbeda. Proyek ini menerapkan pipeline PCD untuk menghasilkan informasi kuantitatif, bukan hanya menampilkan gambar satelit.

Proyek mengikuti brief Tubes PCD Gasal 2026/2027:
- Kelompok terdiri dari 3–4 mahasiswa.
- Fokus penilaian meliputi akuisisi citra, eksplorasi dataset, preprocessing, pemrosesan, ekstraksi fitur, representasi, analisis, dan diskusi.
- Model ML/Deep Learning bersifat opsional dan menjadi poin tambahan.
- AOI maksimal sekitar 20 × 20 km.
- Minimal dua waktu akuisisi atau dua tahun berbeda.
- Metadata scene wajib dicatat.
- Data utama harus berasal dari sumber terbuka resmi seperti Copernicus, Google Earth Engine, atau USGS.
- Siapkan baseline sekitar 100–200 titik/poligon berlabel hasil interpretasi visual/digitasi manual.
- Simpan batas AOI sebagai GeoJSON.
- Analisis harus memakai nilai raster asli, bukan hanya gambar preview.

## 3. Judul Akademik

**Analisis Perubahan Garis Pantai Akibat Abrasi di Pesisir Demak Periode 2016–2026 Menggunakan Citra Satelit Landsat dan Metode Random Forest.**

Nama sistem: **CoastWatch AI**  
Tagline: **Coastal Erosion Monitoring & Shoreline Change Detection System**

Catatan: Random Forest merupakan metode klasifikasi tambahan. Pengukuran perubahan garis pantai tetap harus dijelaskan berdasarkan hasil ekstraksi garis pantai antarwaktu.

## 4. Tujuan

1. Memperoleh citra satelit pesisir Demak pada beberapa tahun pengamatan.
2. Melakukan preprocessing citra agar layak dianalisis.
3. Memisahkan area daratan dan perairan menggunakan NDWI/MNDWI dan thresholding.
4. Mengekstrak garis pantai dari hasil segmentasi.
5. Mengukur perubahan posisi garis pantai dan estimasi perubahan luas daratan.
6. Menguji klasifikasi daratan/perairan menggunakan Random Forest sebagai metode tambahan.
7. Menyajikan hasil dalam bentuk peta, tabel, grafik, dan pembahasan keterbatasan.

## 5. Ruang Lingkup

### 5.1 Fitur wajib

- Penetapan AOI pesisir Timbulsloko, Demak.
- Akuisisi citra Landsat Collection 2 Level-2.
- Pemeriksaan tanggal, cloud cover, kualitas piksel, dan metadata.
- Cloud/shadow masking.
- Clipping citra berdasarkan AOI.
- Perhitungan NDWI dan/atau MNDWI.
- Thresholding, termasuk Otsu jika sesuai.
- Segmentasi daratan dan perairan.
- Ekstraksi kontur/garis pantai.
- Perbandingan garis pantai minimal dua tahun.
- Perhitungan jarak perubahan garis pantai dan estimasi luas perubahan.
- Visualisasi hasil dan pembahasan keterbatasan.

### 5.2 Fitur tambahan

- Random Forest untuk klasifikasi daratan dan perairan.
- Confusion matrix, accuracy, precision, recall, dan F1-score.
- Perbandingan hasil Random Forest dengan segmentasi NDWI/MNDWI.

### 5.3 Di luar ruang lingkup versi awal

- Deep Learning/CNN/U-Net.
- Aplikasi web produksi atau dashboard online.
- Prediksi abrasi masa depan.
- Klaim kausal bahwa seluruh perubahan garis pantai disebabkan abrasi.
- Pemetaan rob definitif tanpa data pasang surut/kejadian yang tervalidasi.

## 6. Pertanyaan Penelitian

1. Bagaimana perubahan posisi garis pantai pada AOI pesisir Demak antara tahun 2016 dan 2026?
2. Berapa estimasi jarak perubahan garis pantai dalam meter pada transek pengamatan?
3. Berapa estimasi luas area daratan yang berubah menjadi perairan dalam hektare?
4. Bagaimana kinerja Random Forest dalam membedakan kelas daratan dan perairan berdasarkan data referensi?

Gunakan kata **estimasi** dan jelaskan ketidakpastian. Perubahan garis pantai tidak otomatis sama dengan abrasi murni karena dapat dipengaruhi pasang surut, sedimentasi, musim, gelombang, resolusi citra, dan kesalahan georeferensi.

## 7. Sumber dan Strategi Dataset

### 7.1 Dataset utama

**Landsat 8 Collection 2 Tier 1 Level-2 Surface Reflectance**
- Google Earth Engine ID: `LANDSAT/LC08/C02/T1_L2`
- Katalog: https://developers.google.com/earth-engine/datasets/catalog/LANDSAT_LC08_C02_T1_L2

**Landsat 9 Collection 2 Tier 1 Level-2 Surface Reflectance**
- Google Earth Engine ID: `LANDSAT/LC09/C02/T1_L2`
- Katalog: https://developers.google.com/earth-engine/datasets/catalog/LANDSAT_LC09_C02_T1_L2

### 7.2 Dataset pembanding opsional

**Sentinel-2 Surface Reflectance Harmonized**
- Google Earth Engine ID: `COPERNICUS/S2_SR_HARMONIZED`
- Katalog: https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_SR_HARMONIZED

Sentinel-2 memiliki resolusi 10 m pada beberapa band dan dapat digunakan sebagai pembanding jika tanggal dan kualitas citranya sesuai. Jangan mencampur resolusi atau sensor tanpa menjelaskan proses harmonisasi.

### 7.3 Portal

- Google Earth Engine Code Editor: https://code.earthengine.google.com/
- USGS EarthExplorer: https://earthexplorer.usgs.gov/
- Google Colab: https://colab.research.google.com/

### 7.4 Aturan pemilihan scene

1. Cari scene untuk AOI yang telah disepakati.
2. Targetkan tahun 2016 dan 2026; tahun 2021 dapat digunakan sebagai titik antara jika waktu memungkinkan.
3. Prioritaskan musim/bulan yang sama atau berdekatan.
4. Periksa tutupan awan pada AOI, bukan hanya cloud percentage seluruh scene.
5. Periksa tanggal dan jam akuisisi UTC.
6. Bandingkan kondisi pasang surut jika data yang dapat dipercaya tersedia.
7. Jika scene 2026 yang layak tidak tersedia, laporkan kondisi sebenarnya dan ajukan tanggal alternatif. Jangan mengarang ID scene, tanggal, cloud cover, atau hasil.
8. Catat setiap scene pada `documentation/metadata.csv`.

Metadata minimal: sensor/misi, product ID, tanggal dan jam akuisisi UTC, processing level, cloud cover scene dan/atau AOI jika tersedia, band yang digunakan, resolusi piksel, CRS, dan sumber katalog.

### 7.5 Band Landsat yang relevan

| Band | Keterangan | Resolusi |
|---|---|---|
| SR_B2 | Blue | 30 m |
| SR_B3 | Green | 30 m |
| SR_B4 | Red | 30 m |
| SR_B5 | Near Infrared | 30 m |
| SR_B6 | SWIR 1 | 30 m |
| SR_B7 | SWIR 2 | 30 m |

Untuk Landsat Collection 2 Level-2, terapkan scale factor dan offset sesuai dokumentasi katalog sebelum menghitung indeks reflektansi. Terapkan QA_PIXEL masking sesuai bit flags yang didokumentasikan. Jangan menganggap nilai DN mentah sebagai reflektansi siap pakai.

## 8. Metode Pengolahan

### 8.1 Akuisisi dan eksplorasi
- Tetapkan AOI dan simpan sebagai `aoi/timbulsloko.geojson`.
- Cari scene yang memenuhi kriteria.
- Tampilkan RGB dan statistik band.
- Simpan metadata dan catat alasan pemilihan scene.

### 8.2 Preprocessing
- Masking awan, cirrus, dan bayangan menggunakan QA_PIXEL.
- Terapkan scaling Surface Reflectance.
- Clip ke AOI.
- Pastikan semua raster yang dibandingkan memiliki CRS, transform, ukuran piksel, extent, dan grid yang konsisten.
- Simpan GeoTIFF beserta georeferensinya.

### 8.3 Indeks air
NDWI:
`(Green - NIR) / (Green + NIR)`

MNDWI:
`(Green - SWIR1) / (Green + SWIR1)`

Tangani nilai NoData dan pembagi nol. Pilih indeks berdasarkan hasil eksplorasi dan dokumentasikan alasannya.

### 8.4 Segmentasi
- Terapkan threshold yang dapat dipertanggungjawabkan.
- Uji Otsu bila distribusi nilai memungkinkan.
- Bentuk mask air/daratan.
- Gunakan operasi morfologi hanya jika diperlukan dan catat parameter.
- Periksa hasil secara visual terhadap citra komposit.

### 8.5 Ekstraksi garis pantai
- Ekstrak batas antara kelas air dan daratan.
- Konversi kontur menjadi geometri garis dengan CRS yang sesuai.
- Bersihkan artefak kecil dengan aturan yang dijelaskan.
- Simpan hasil sebagai GeoPackage/GeoJSON.
- Gunakan sistem koordinat proyeksi berbasis meter untuk pengukuran jarak dan luas.

### 8.6 Pengukuran perubahan
- Bandingkan garis pantai antarwaktu.
- Buat transek yang konsisten dan tegak lurus terhadap garis pantai acuan jika metode transek digunakan.
- Hitung jarak perubahan dalam meter dengan konvensi tanda yang jelas.
- Hitung luas poligon perubahan dalam hektare.
- Jelaskan bahwa hasil adalah estimasi yang dipengaruhi resolusi 30 m dan kondisi akuisisi.
- Jangan menyatakan laju abrasi tahunan tanpa metode dan asumsi perhitungan yang jelas.

### 8.7 Random Forest (tambahan)
- Kelas minimum: `0 = daratan`, `1 = perairan`.
- Fitur dapat meliputi SR_B2–SR_B7 dan NDWI/MNDWI.
- Label berasal dari interpretasi visual/digitasi manual yang terdokumentasi.
- Siapkan baseline sekitar 100–200 titik/poligon berlabel sesuai brief; jumlah dan sebaran sampel harus dijelaskan.
- Pisahkan train/test secara spasial bila memungkinkan untuk mengurangi kebocoran informasi akibat piksel berdekatan.
- Evaluasi dengan confusion matrix, accuracy, precision, recall, dan F1-score.
- Laporkan jumlah sampel tiap kelas dan potensi class imbalance.
- Jangan membuat atau mengklaim nilai metrik sebelum model benar-benar dijalankan.
- Jangan menggunakan hasil test untuk tuning model.

## 9. Pembagian Tugas Tim

**Penting:** Pembagian di bawah menunjukkan pemilik tanggung jawab dan kontribusi akademik masing-masing anggota. Agent tetap harus membangun dan menguji pipeline end-to-end, bukan berhenti setelah mengerjakan bagian anggota yang disebutkan dalam prompt. Setiap anggota dapat menjalankan atau memeriksa pipeline penuh, tetapi kontribusi utama dan hasil kerja masing-masing harus terdokumentasi.

### Anggota 1 – Data Acquisition & Preprocessing
Tanggung jawab:
1. Menentukan AOI dan membuat GeoJSON.
2. Mengakuisisi Landsat 2016, 2026, serta 2021 jika digunakan.
3. Memverifikasi scene dan metadata.
4. Melakukan cloud/shadow masking, scaling, dan clipping.
5. Mengekspor GeoTIFF yang konsisten.
6. Menyerahkan dataset, metadata, dan notebook kepada anggota 2 dan 3.

Output:
- `aoi/timbulsloko.geojson`
- GeoTIFF hasil preprocessing
- `documentation/metadata.csv`
- `notebooks/01_acquisition_preprocessing.ipynb`

### Anggota 2 – Image Processing & Feature Extraction
Tanggung jawab:
1. Membaca raster hasil preprocessing.
2. Menghitung NDWI/MNDWI.
3. Melakukan thresholding/Otsu dan segmentasi.
4. Mengekstrak garis pantai.
5. Menghitung perubahan posisi dan luas perubahan.
6. Membuat peta dan visualisasi perbandingan.

Output:
- Raster NDWI/MNDWI.
- Mask segmentasi.
- Garis pantai per tahun.
- Tabel jarak dan luas perubahan.
- `notebooks/02_segmentation_shoreline.ipynb`

### Anggota 3 – Machine Learning, Training & Evaluation (Muhammad Ridho)
Tanggung jawab:
1. Memahami struktur GeoTIFF dan output preprocessing.
2. Menyiapkan fitur spektral dan indeks yang tersedia.
3. Menyiapkan/menggunakan label referensi daratan dan perairan yang dibuat serta didokumentasikan bersama tim.
4. Membagi data train/test secara tepat, mengutamakan pemisahan spasial.
5. Melatih Random Forest dengan scikit-learn.
6. Menghasilkan peta prediksi kelas daratan/perairan.
7. Mengevaluasi model menggunakan confusion matrix, accuracy, precision, recall, dan F1-score.
8. Membandingkan hasil model dengan segmentasi NDWI/MNDWI.
9. Menjelaskan keterbatasan model dan menyerahkan hasil ke integrasi laporan.

Output:
- `notebooks/03_random_forest_training.ipynb`
- Model terlatih, misalnya `outputs/model/random_forest.joblib`
- Raster prediksi klasifikasi.
- Confusion matrix dan tabel metrik.
- Visualisasi prediksi.
- Catatan metodologi dan keterbatasan.

**Batas tanggung jawab:** Random Forest mengklasifikasikan daratan/perairan. Model bukan alat yang secara langsung membuktikan abrasi. Kesimpulan perubahan garis pantai mengacu pada ekstraksi dan perbandingan garis pantai antarwaktu.

## 10. Kebutuhan Fungsional

| ID | Kebutuhan |
|---|---|
| FR-01 | Sistem dapat membaca AOI GeoJSON. |
| FR-02 | Sistem dapat mengakses/membaca citra Landsat Level-2. |
| FR-03 | Sistem dapat melakukan masking dan clipping. |
| FR-04 | Sistem dapat menghitung NDWI/MNDWI. |
| FR-05 | Sistem dapat menghasilkan mask daratan dan perairan. |
| FR-06 | Sistem dapat mengekstrak garis pantai. |
| FR-07 | Sistem dapat membandingkan garis pantai antarwaktu. |
| FR-08 | Sistem dapat menghitung estimasi jarak dan luas perubahan. |
| FR-09 | Sistem tambahan dapat menjalankan Random Forest dan evaluasinya. |
| FR-10 | Sistem dapat menyimpan hasil, metadata, tabel, dan visualisasi. |

## 11. Kebutuhan Non-Fungsional

- Notebook harus dapat dijalankan ulang dengan urutan yang jelas.
- Gunakan Python dan library open-source.
- Beri nama file, variabel, dan fungsi secara konsisten.
- Hindari hard-code path lokal; sediakan konfigurasi path.
- Catat versi library dan parameter penting.
- Tangani NoData, CRS, dan resolusi secara eksplisit.
- Jangan mengunggah credential/token ke repository.
- Dataset besar disimpan di Google Drive; repository berisi kode, dokumentasi, dan contoh kecil jika diperlukan.
- Berikan atribusi pada gambar:
  - Sentinel: `Contains modified Copernicus Sentinel data 2026`
  - Landsat: `Landsat imagery courtesy of the U.S. Geological Survey`

## 12. Struktur Repository

```text
CoastWatch-AI/
├── README.md
├── PRD.md
├── AGENTS.md
├── aoi/
│   └── timbulsloko.geojson
├── dataset/
│   ├── landsat_2016/
│   ├── landsat_2021/
│   ├── landsat_2026/
│   └── labels/
├── notebooks/
│   ├── 01_acquisition_preprocessing.ipynb
│   ├── 02_segmentation_shoreline.ipynb
│   └── 03_random_forest_training.ipynb
├── src/
│   ├── preprocessing.py
│   ├── indices.py
│   ├── segmentation.py
│   ├── shoreline.py
│   ├── measurement.py
│   └── classification.py
├── outputs/
│   ├── indices/
│   ├── masks/
│   ├── shoreline/
│   ├── classification/
│   ├── metrics/
│   └── figures/
└── documentation/
    ├── metadata.csv
    └── methodology.md
```

Jika tim memilih hanya menggunakan Google Colab, folder dapat berada di Google Drive dan notebook menjadi artefak utama. Jangan memaksakan pemisahan menjadi modul Python jika justru memperlambat pengerjaan.

## 13. Rencana Pengerjaan

### Minggu 13
- Tetapkan AOI.
- Pastikan scene 2016 dan 2026 tersedia.
- Akuisisi dan preprocessing.
- Eksplorasi citra dan metadata.

### Minggu 14
- NDWI/MNDWI.
- Segmentasi dan ekstraksi garis pantai.
- Siapkan label dan training Random Forest.
- Presentasi progres.

### Minggu 15
- Pengukuran perubahan garis pantai.
- Evaluasi dan visualisasi model.
- Analisis, diskusi, validasi, dan laporan.
- Presentasi progres.

### Minggu 16
- Presentasi akhir dan demonstrasi pipeline.

Deadline yang tercantum dalam brief PDF adalah 7 Desember 2026. Tim harus mengonfirmasi jadwal resmi dosen/asisten dan memprioritaskan pipeline inti terlebih dahulu.

## 14. Kriteria Keberhasilan

Proyek dianggap memenuhi target jika:
1. AOI dan sumber dataset terdokumentasi.
2. Minimal dua waktu citra valid berhasil diproses.
3. Hasil preprocessing dapat ditampilkan dan diperiksa.
4. NDWI/MNDWI dan hasil segmentasi dihasilkan.
5. Garis pantai antarwaktu berhasil diekstrak.
6. Estimasi perubahan jarak dan luas disajikan dengan satuan dan metode yang jelas.
7. Keterbatasan resolusi, pasang surut, awan, sedimentasi, dan ketidakpastian dibahas.
8. Jika Random Forest diterapkan, label, pembagian data, dan metrik evaluasi terdokumentasi.
9. Seluruh anggota memahami alur pipeline dan kontribusi masing-masing.

## 15. Risiko dan Mitigasi

| Risiko | Mitigasi |
|---|---|
| Scene 2026 tertutup awan | Cari tanggal alternatif pada musim yang sama dan dokumentasikan pilihan. |
| Pasang surut berbeda | Cari tanggal dengan kondisi pasang serupa atau nyatakan sebagai sumber ketidakpastian. |
| Garis pantai sulit dibedakan | Uji NDWI dan MNDWI serta inspeksi visual. |
| Raster berbeda grid/CRS | Samakan CRS, transform, resolusi, dan extent sebelum perbandingan. |
| Label training tidak konsisten | Buat panduan label bersama dan inspeksi sampel. |
| Akurasi terlalu tinggi akibat data leakage | Gunakan pemisahan spasial train/test. |
| Waktu pengerjaan terbatas | Selesaikan pipeline PCD wajib sebelum fitur ML tambahan. |

## 16. Keputusan Teknis yang Belum Boleh Diasumsikan

Agent/developer wajib meminta atau memverifikasi hal berikut sebelum menetapkan hasil:
- Batas AOI final dan koordinatnya.
- Scene Landsat yang benar-benar tersedia dan layak.
- Tanggal akuisisi yang dipilih.
- Ketersediaan informasi pasang surut untuk tanggal citra.
- Metode transek dan baseline garis pantai.
- Sumber serta jumlah label referensi.
- Apakah tahun 2021 akan digunakan sebagai tahun antara.

Jangan mengisi bagian ini dengan data fiktif. Jika belum tersedia, buat daftar kebutuhan dan lanjutkan bagian yang tidak bergantung padanya.


## 17. Runbook Eksekusi End-to-End oleh Antigravity

Agent wajib menjalankan urutan berikut, bukan hanya membuat kerangka atau rencana:

1. **Repository audit:** periksa isi repository, branch, status Git, dependensi, notebook, dan output yang sudah ada.
2. **AOI finalisasi:** periksa AOI Timbulsloko yang tersedia. Jika belum ada, buat rancangan AOI yang jelas sebagai DRAFT dan minta konfirmasi sebelum menjadikannya AOI penelitian final.
3. **Dataset discovery:** query katalog Landsat 8/9 Collection 2 Level-2 untuk AOI dan periode 2016–2026. Cari scene terbaik berdasarkan awan pada AOI, tanggal akuisisi, ketersediaan band, dan kesesuaian musim. Catat kandidat dan alasan pemilihan.
4. **Dataset acquisition:** gunakan Earth Engine untuk ekspor jika autentikasi tersedia. Buat script GEE yang dapat dijalankan ulang. Alternatifnya gunakan unduhan resmi USGS. Simpan raster asli dan metadata.
5. **Preprocessing:** QA_PIXEL cloud/shadow masking, scaling/offset Surface Reflectance, clipping, NoData handling, dan penyamaan grid/CRS bila perlu.
6. **Image processing:** hitung NDWI/MNDWI, threshold/Otsu, mask darat-air, inspeksi visual, dan ekstraksi garis pantai.
7. **Shoreline analysis:** bandingkan garis pantai dua tahun atau lebih, buat transek bila sesuai, hitung jarak dan luas perubahan dalam CRS meter, dan simpan tabel serta peta.
8. **Reference labels:** periksa ketersediaan label valid. Jika belum ada, buat template/alat digitasi dan dokumentasikan bahwa training/evaluasi penelitian menunggu label manusia yang tervalidasi.
9. **Random Forest:** siapkan fitur SR_B2–SR_B7 dan NDWI/MNDWI, pembagian train/test yang mengutamakan pemisahan spasial, training RandomForestClassifier, prediksi raster, dan simpan model.
10. **Evaluation:** confusion matrix, accuracy, precision, recall, F1-score per kelas dan macro/weighted jika sesuai, classification report, serta visualisasi. Laporkan jumlah sampel, class balance, parameter model, random seed, dan strategi split.
11. **Comparison:** bandingkan hasil Random Forest dengan segmentasi NDWI/MNDWI. Jelaskan perbedaan dan keterbatasan; jangan menyamakan akurasi klasifikasi dengan akurasi pengukuran abrasi.
12. **Final integration:** perbarui README, methodology, metadata, daftar output, dan ringkasan hasil yang hanya berisi angka hasil eksekusi nyata.

### Standar status setiap tahap

Setiap tahap harus diberi salah satu status:
- `DONE`: dijalankan dan output berhasil diperiksa.
- `PARTIAL`: sebagian berjalan, ada kendala yang dijelaskan.
- `BLOCKED`: membutuhkan input/akses pengguna.
- `NOT RUN`: belum dijalankan.

Agent harus menyimpan `documentation/execution_log.md` berisi tanggal eksekusi, tahap, status, perintah/notebook yang dijalankan, output, error/kendala, dan langkah berikutnya.

### Kriteria keberhasilan tambahan

- Pipeline dapat dijalankan ulang dari dokumentasi.
- Dataset berasal dari sumber resmi dan metadata tercatat.
- Semua output spasial mempertahankan georeferensi.
- Evaluasi model menggunakan data uji yang tidak dipakai untuk training.
- Tidak ada angka hasil atau metrik yang dibuat-buat.
- Jika label valid belum tersedia, agent menyatakan evaluasi model penelitian `BLOCKED` dan menjelaskan tindakan yang diperlukan; jangan membuat klaim model sudah dievaluasi.
