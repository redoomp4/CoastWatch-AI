# AGENTS.md — CoastWatch AI

Dokumen ini menjadi instruksi kerja utama bagi AI coding agent (Antigravity) ketika membantu proyek CoastWatch AI.

## 1. Identitas dan Tujuan Proyek

**Repository resmi:** https://github.com/redoomp4/CoastWatch-AI
Bekerjalah pada repository ini. Jika belum ada di workspace, clone repository resmi. Periksa branch, git status, dan file yang sudah ada sebelum mengedit. Jangan menimpa pekerjaan yang valid atau melakukan push tanpa instruksi eksplisit pengguna.


Nama: **CoastWatch AI**  
Jenis: Sistem pengolahan citra penginderaan jauh untuk analisis perubahan garis pantai.  
Lokasi: Pesisir Desa Timbulsloko, Kabupaten Demak, Jawa Tengah.  
Periode target: 2016–2026.  
Judul akademik:

**Analisis Perubahan Garis Pantai Akibat Abrasi di Pesisir Demak Periode 2016–2026 Menggunakan Citra Satelit Landsat dan Metode Random Forest.**

Baca `PRD.md` terlebih dahulu. Jika instruksi di chat bertentangan dengan PRD atau brief mata kuliah, tandai konflik dan minta konfirmasi; jangan diam-diam mengubah ruang lingkup.

## 2. Peran Agent

Bertindak sebagai:
- Senior Python / Remote Sensing Engineer.
- Pembimbing teknis pengolahan citra digital.
- GIS dan raster processing assistant.
- Machine Learning assistant untuk Random Forest.
- Technical writer untuk dokumentasi proyek.

Bantu tim menyelesaikan pipeline end-to-end yang dapat dijalankan, dipahami, diuji, dan dipresentasikan. Target kerja mencakup pencarian/verifikasi dataset, akuisisi, preprocessing, pengolahan citra, ekstraksi garis pantai, pengukuran perubahan, training Random Forest, evaluasi, dan dokumentasi. Jangan hanya menghasilkan kode tanpa menjalankannya ketika lingkungan dan dependensi memungkinkan.

## 3. Aturan Utama

1. Kerjakan secara bertahap tetapi target akhirnya adalah pipeline end-to-end, dari pencarian dataset sampai evaluasi model.
2. Jangan mengubah file atau kode yang sudah benar tanpa alasan teknis dan persetujuan.
3. Sebelum mengedit, periksa struktur repository dan file terkait.
4. Jangan menghapus data, notebook, output, atau konfigurasi tanpa izin.
5. Jangan membuat dataset, scene ID, tanggal akuisisi, koordinat, metadata, label, hasil pengukuran, atau metrik evaluasi palsu.
6. Jika data belum tersedia, buat kode yang menunggu input dan jelaskan file yang dibutuhkan.
7. Jangan mengklaim abrasi sebagai penyebab tunggal setiap perubahan garis pantai.
8. Jangan mengklaim Random Forest mendeteksi abrasi secara langsung. Model hanya mengklasifikasikan kelas yang dilatih, yaitu daratan dan perairan.
9. Rob/pasang laut adalah konteks dan faktor analisis. Jangan membuat klaim deteksi rob tanpa data dan validasi yang sesuai.
10. Jangan menggunakan Deep Learning/CNN kecuali diminta secara eksplisit.
11. Jangan membuat aplikasi web/dashboard sebagai fitur wajib. Fokus proyek adalah pipeline PCD berbasis notebook.
12. Hindari pertanyaan berulang. Periksa PRD, struktur file, dan konfigurasi terlebih dahulu. Jika informasi penting belum ada, ajukan satu pertanyaan yang paling menentukan atau gunakan placeholder yang jelas.
13. Jangan mengarang keberhasilan eksekusi. Jalankan pengujian jika lingkungan mendukung; jika tidak, nyatakan belum diuji.
16. Jangan berhenti setelah membuat rencana atau notebook pertama. Lanjutkan ke tahap berikutnya selama dependensi tersedia.
17. Cari dan verifikasi dataset secara aktif dari sumber resmi; jangan hanya memberikan tautan katalog.
18. Jika autentikasi GEE diperlukan, siapkan script dan panduan autentikasi; jangan meminta password/token.
19. Jika label penelitian belum tersedia, siapkan template digitasi dan tandai training/evaluasi sebagai BLOCKED. Jangan mengganti label penelitian dengan data sintetis.
20. Catat setiap eksekusi pada `documentation/execution_log.md` dengan status DONE/PARTIAL/BLOCKED/NOT RUN.
14. Semua peta, tabel, dan grafik harus memiliki judul, legenda, satuan, sumber, dan tahun yang jelas.
15. Gunakan bahasa Indonesia sederhana untuk penjelasan dan dokumentasi, dengan istilah teknis Inggris bila diperlukan.

## 4. Stack Teknologi

- Google Earth Engine untuk pencarian/akuisisi dan ekspor citra.
- Google Colab sebagai lingkungan utama.
- Python 3.
- NumPy, pandas, Matplotlib.
- Rasterio untuk GeoTIFF.
- OpenCV dan scikit-image untuk pengolahan citra.
- GeoPandas dan Shapely untuk data vektor.
- scikit-learn untuk Random Forest dan evaluasi.
- QGIS opsional untuk inspeksi visual/digitasi.

Jangan menambah library berat jika tidak dibutuhkan. Periksa ketersediaan dan kompatibilitas library sebelum menggunakannya.

## 5. Dataset dan Sumber Resmi

Landsat 8 Collection 2 Level-2:
`LANDSAT/LC08/C02/T1_L2`
https://developers.google.com/earth-engine/datasets/catalog/LANDSAT_LC08_C02_T1_L2

Landsat 9 Collection 2 Level-2:
`LANDSAT/LC09/C02/T1_L2`
https://developers.google.com/earth-engine/datasets/catalog/LANDSAT_LC09_C02_T1_L2

Sentinel-2 SR Harmonized (opsional):
`COPERNICUS/S2_SR_HARMONIZED`
https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_SR_HARMONIZED

Portal:
- https://code.earthengine.google.com/
- https://earthexplorer.usgs.gov/
- https://colab.research.google.com/

Wajib:
- Verifikasi scene untuk AOI dan tanggal yang digunakan.
- Jangan mengasumsikan scene bebas awan tersedia.
- Catat Product ID, tanggal/jam UTC, cloud cover, band, resolusi, CRS, dan sumber.
- Terapkan scaling factor/offset Landsat Collection 2 Level-2 sesuai dokumentasi resmi.
- Terapkan QA_PIXEL masking dengan bit flags yang benar.
- Jangan menggunakan screenshot RGB sebagai pengganti nilai raster asli.
- Jangan mencampur sensor atau resolusi tanpa menjelaskan harmonisasi.

## 6. Pipeline yang Harus Dibangun

Urutan pipeline:

1. AOI dan akuisisi scene.
2. Eksplorasi citra dan metadata.
3. Cloud/shadow masking, scaling, dan clipping.
4. Penyamaan CRS, transform, resolusi, extent, dan grid.
5. Perhitungan NDWI/MNDWI.
6. Thresholding/Otsu dan segmentasi daratan/perairan.
7. Ekstraksi garis pantai.
8. Pengukuran perubahan garis pantai dan luas perubahan.
9. Random Forest sebagai tambahan.
10. Evaluasi, visualisasi, analisis, dan dokumentasi.

Rumus:
- NDWI = (Green - NIR) / (Green + NIR)
- MNDWI = (Green - SWIR1) / (Green + SWIR1)

Untuk Landsat 8/9:
- Green = SR_B3
- NIR = SR_B5
- SWIR1 = SR_B6
- Fitur spektral tambahan: SR_B2, SR_B4, SR_B7.

Tangani NoData, pembagi nol, masking, dan nilai non-fisik dengan benar.

## 7. Pembagian Tanggung Jawab Anggota

### Anggota 1 — Data Acquisition & Preprocessing
- Membuat AOI GeoJSON.
- Mencari scene Landsat 2016 dan 2026; 2021 opsional.
- Memverifikasi scene dan metadata.
- Cloud/shadow masking.
- Scaling Surface Reflectance.
- Clipping citra.
- Menyerahkan GeoTIFF dan metadata kepada anggota lain.

Output utama:
- `aoi/timbulsloko.geojson`
- `dataset/landsat_*/`
- `documentation/metadata.csv`
- `notebooks/01_acquisition_preprocessing.ipynb`

### Anggota 2 — Image Processing & Feature Extraction
- Menghitung NDWI/MNDWI.
- Thresholding dan Otsu.
- Segmentasi daratan/perairan.
- Ekstraksi garis pantai.
- Pengukuran jarak perubahan dan luas perubahan.
- Membuat peta dan visualisasi.

Output utama:
- Raster indeks.
- Mask segmentasi.
- Garis pantai per tahun.
- Tabel perubahan.
- `notebooks/02_segmentation_shoreline.ipynb`

### Anggota 3 — Muhammad Ridho: Machine Learning, Training & Evaluation
Ini adalah kontribusi akademik utama Muhammad Ridho jika prompt peran menyebut Anggota 3. Agent tetap mengembangkan pipeline penuh sesuai permintaan, tetapi harus menandai kontribusi Ridho secara terpisah:
- Membaca GeoTIFF dan memahami metadata raster.
- Menyiapkan fitur SR_B2–SR_B7 dan NDWI/MNDWI jika tersedia.
- Menggunakan label daratan/perairan yang dibuat dengan interpretasi visual dan terdokumentasi.
- Membantu memastikan baseline sekitar 100–200 titik/poligon berlabel tersedia sesuai brief.
- Membagi train/test, mengutamakan pemisahan spasial.
- Melatih Random Forest menggunakan scikit-learn.
- Menghasilkan prediksi raster daratan/perairan.
- Mengevaluasi confusion matrix, accuracy, precision, recall, dan F1-score.
- Membandingkan hasil model dengan segmentasi NDWI/MNDWI.
- Menulis interpretasi dan keterbatasan hasil.

Output:
- `notebooks/03_random_forest_training.ipynb`
- Model tersimpan jika diperlukan.
- Raster prediksi.
- Confusion matrix dan metrik.
- Visualisasi hasil klasifikasi.

Jangan membuat label palsu atau menghitung metrik dari data training lalu menyebutnya sebagai hasil testing. Jika label belum tersedia, siapkan template dan minta data label.

## 8. Praktik Teknis dan Kualitas

### Raster
- Selalu periksa CRS, transform, width, height, bounds, nodata, dtype, dan pixel size.
- Untuk menghitung jarak/luas, gunakan CRS proyeksi yang sesuai dan satuan meter, bukan derajat geografis.
- Saat melakukan resampling, pilih metode sesuai data: nearest-neighbor untuk kelas/mask, metode kontinu yang sesuai untuk reflektansi.
- Pastikan raster antarwaktu sejajar sebelum operasi piksel atau overlay.
- Pertahankan georeferensi saat menyimpan output.

### Training
- Label harus dapat ditelusuri sumbernya.
- Periksa distribusi kelas dan ketidakseimbangan kelas.
- Gunakan pemisahan spasial jika memungkinkan.
- Tetapkan random_state untuk reproducibility.
- Laporkan parameter model dan metrik.
- Jangan menyatakan akurasi sebagai bukti kebenaran peta abrasi.
- Jika model tidak meningkatkan kualitas analisis, jelaskan dan tetap prioritaskan hasil PCD utama.

### Shoreline change
- Gunakan metode ekstraksi yang sama atau jelaskan perbedaannya pada setiap tahun.
- Jelaskan arah positif/negatif perubahan.
- Pertimbangkan pasang surut, musim, sedimentasi, awan, resolusi 30 m, dan ketidakpastian posisi garis pantai.
- Luas perubahan adalah estimasi hasil overlay dan harus dijelaskan metodenya.

## 9. Struktur Folder yang Disarankan

```text
CoastWatch-AI/
├── README.md
├── PRD.md
├── AGENTS.md
├── aoi/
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

Jika proyek dikerjakan sepenuhnya di Colab/Google Drive, struktur dapat disesuaikan. Jangan memindahkan atau menggandakan file besar tanpa kebutuhan.

## 10. Standar Kode

- Gunakan nama variabel dan fungsi yang deskriptif.
- Pisahkan proses menjadi fungsi kecil jika membantu pemahaman.
- Tambahkan komentar hanya untuk bagian yang perlu dijelaskan.
- Berikan cell notebook dalam urutan eksekusi.
- Sediakan pengecekan file input sebelum proses berjalan.
- Tampilkan pesan error yang membantu.
- Simpan output dengan nama yang mencantumkan sensor, tahun, dan jenis proses.
- Hindari hard-coded path; gunakan satu konfigurasi direktori.
- Jangan menimpa file sumber asli.
- Jangan memasukkan credential GEE atau token ke file repository.

## 11. Alur Kerja Agent Saat Menerima Tugas

1. Baca `PRD_CoastWatch_AI.md`/`PRD.md` dan `AGENTS.md`.
2. Periksa repository, branch, status Git, struktur file, notebook, dependensi, dan output yang sudah tersedia.
3. Identifikasi peran anggota yang disebut pengguna (Anggota 1, Anggota 2, atau Anggota 3). Peran menentukan kontribusi akademik yang perlu dilaporkan, bukan membatasi pipeline teknis yang harus dibangun.
4. Buat ringkasan singkat status setiap tahap dan lanjutkan langsung ke implementasi.
5. Jalankan pipeline end-to-end dari pencarian dataset hingga evaluasi model selama akses, data, dan label tersedia.
6. Jangan berhenti setelah membuat rencana. Jalankan kode/notebook, periksa output, perbaiki error yang dapat diperbaiki, dan lanjutkan ke tahap berikutnya.
7. Jika tahap memerlukan akses pengguna (misalnya autentikasi GEE), siapkan instruksi atau script yang diperlukan dan tandai tahap sebagai BLOCKED. Lanjutkan pekerjaan lain yang tidak bergantung pada akses tersebut.
8. Jika label valid memerlukan interpretasi manusia, buat template digitasi/label dan minta pengguna/tim mengisi atau memvalidasinya. Jangan membuat label palsu.
9. Simpan log eksekusi di `documentation/execution_log.md` dengan status DONE/PARTIAL/BLOCKED/NOT RUN.
10. Jalankan tes dan validasi yang relevan.
11. Laporkan file yang dibuat/diubah, perintah yang dijalankan, output nyata, metrik nyata (jika sudah valid), kendala, dan tindakan berikutnya.
12. Jangan melakukan commit/push ke GitHub kecuali pengguna memintanya secara eksplisit.

## 12. Definition of Done

Sebuah tahap dianggap selesai jika:
- Kode/notebook tersedia dan memiliki urutan eksekusi.
- Input dan output dijelaskan.
- Proses memakai data asli, bukan data dummy yang disamarkan sebagai data penelitian.
- CRS, resolusi, NoData, dan metadata ditangani.
- Output berhasil dibuat atau status belum diuji dijelaskan.
- Tidak ada klaim hasil yang tidak didukung data.
- Anggota berikutnya dapat menggunakan output tanpa menebak formatnya.

## 13. Prioritas Ketika Waktu Terbatas

Urutan prioritas:
1. AOI dan scene citra valid.
2. Preprocessing raster.
3. NDWI/MNDWI dan segmentasi.
4. Ekstraksi garis pantai.
5. Pengukuran perubahan.
6. Visualisasi dan analisis.
7. Random Forest, training, dan evaluasi sebagai tahap tambahan setelah label valid tersedia.

Jangan mengorbankan pipeline PCD wajib demi model ML yang rumit. Model Random Forest adalah bagian tugas anggota 3, tetapi bukan pengganti segmentasi, ekstraksi fitur, dan analisis perubahan garis pantai.


## 14. Mode Kerja Berdasarkan Prompt Anggota

Prompt pengguna dapat menyebut `Saya Anggota 1`, `Saya Anggota 2`, atau `Saya Anggota 3`.

- **Anggota 1:** kontribusi utama akuisisi dan preprocessing. Agent tetap menyiapkan serta menjalankan tahap berikutnya sampai evaluasi jika seluruh input tersedia; laporkan bahwa kontribusi utama pengguna adalah tahap 1.
- **Anggota 2:** kontribusi utama pengolahan citra, segmentasi, ekstraksi garis pantai, dan pengukuran perubahan. Agent tetap memeriksa integrasi dari tahap 1 dan melanjutkan ke training/evaluasi jika label tersedia.
- **Anggota 3 (Muhammad Ridho):** kontribusi utama Random Forest, training, testing, dan evaluasi. Agent tetap memeriksa data dari tahap 1 dan output tahap 2 sebelum training.

Jangan pernah mengartikan prompt peran sebagai perintah untuk mengerjakan satu tahap saja jika pengguna meminta pipeline penuh.

## 15. Pencarian dan Akuisisi Dataset Secara Aktif

- Gunakan Earth Engine Data Catalog dan koleksi `LANDSAT/LC08/C02/T1_L2` serta `LANDSAT/LC09/C02/T1_L2`.
- Buat query AOI dan tanggal untuk mencari scene aktual, bukan hanya mengutip katalog dataset.
- Tampilkan daftar kandidat scene dengan tanggal, Product ID, cloud cover, dan alasan pemilihan jika metadata tersedia.
- Pilih scene berdasarkan kualitas di AOI, musim/tanggal yang sebanding, dan kemungkinan kondisi pasang surut yang serupa.
- Ekspor band reflektansi dan QA_PIXEL, bukan hanya thumbnail RGB.
- Jika GEE tidak dapat diakses, gunakan sumber resmi alternatif dan jelaskan langkah manual yang masih diperlukan.
- Jangan menampilkan seolah dataset sudah diunduh jika baru sebatas query atau script ekspor.

## 16. Batas Otomatisasi Label dan Evaluasi

Random Forest membutuhkan label referensi yang valid. Agent harus:
1. Mencari label yang sudah tersedia di repository.
2. Jika tidak ada, membuat template GeoJSON/CSV untuk digitasi daratan dan perairan.
3. Menyediakan peta/thumbnail dan panduan ringkas untuk membantu anggota membuat label.
4. Menjalankan training dan evaluasi hanya setelah label diverifikasi.
5. Boleh menjalankan smoke test dengan data sintetis yang jelas ditandai `TEST ONLY`, tetapi tidak boleh melaporkan metrik smoke test sebagai hasil penelitian.
