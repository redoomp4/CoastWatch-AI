# Audit Verifikasi Manusia — CoastWatch AI

Status: **aplikasi siap dipakai manusia; belum ada label manusia yang dibuat oleh agent.**
Tanggal audit: 2026-12-03.

Dokumen ini menjelaskan desain, bukti audit, dan batas penggunaan alat verifikasi
`src/verification_app.py`. Panduan singkat untuk pengguna ada di
`documentation/verification_guide.md`.

## 1. Tujuan dan prinsip integritas

Aplikasi ini membantu tim memeriksa 400 baris `(point_id, year)` (200 titik × 2 tahun)
dan menyimpan keputusan **manusia** untuk label daratan/perairan. Aplikasi tidak
membuat label sendiri.

Prinsip yang diterapkan:

1. **Blind review.** Rekomendasi AI (kelas, confidence, alasan) tidak dikirim ke UI
   sebelum keputusan pertama manusia untuk baris tersebut disimpan. Setelah itu AI
   ditampilkan sebagai pembanding dan tetap dapat dikoreksi.
2. **Tidak ada auto-verifikasi.** `AI_PROVISIONAL` dan `UNCERTAIN` tidak pernah
   berubah menjadi `HUMAN_VERIFIED` karena aplikasi dibuka, diekspor, atau karena
   rekomendasi AI. Hanya baris yang benar-benar disimpan manusia yang masuk ke
   `human_verification.csv` sebagai keputusan.
3. **Sumber AI tidak diubah.** `dataset/labels/ai_label_recommendations.csv` bersifat
   read-only bagi aplikasi. Bukti byte-level diperiksa pada test.
4. **File referensi dilindungi.** `reference_points.csv` hanya diisi dari keputusan
   manusia yang tersimpan. Sebelum penulisan pertama per sesi, file dibuat backup di
   `dataset/labels/backups/`. Label manual yang sudah ada tidak ditimpa; konflik
   dilaporkan ke UI.
5. **Tidak melatih model final.** Aplikasi tidak menjalankan training atau membuat
   `outputs/model/random_forest.joblib` maupun `outputs/metrics/rf_evaluation.json`.
6. **Tidak menyentuh hasil A2.** AOI, baseline DRAFT, zona DRAFT, segmentasi, dan
   shoreline tidak diubah.

## 2. Rencana sampel dan alasan jumlahnya

Rencana deterministik: `dataset/labels/verification_plan.csv` (seed 42), ringkasan:
`dataset/labels/verification_plan_summary.json`.

| Komponen | Jumlah |
|---|---:|
| Seluruh baris point-year | 400 |
| Target minimum yang dihasilkan | **246** |
| Latih minimum | 140 |
| Uji independen | 106 |
| Blok uji 1 km | 25 |
| Komposisi uji (AI) | 21 Land, 83 Water, 2 Uncertain |
| Komposisi latih minimum (AI) | 49 Land, 88 Water, 3 Uncertain |
| Fase P1/P2/P3/P4 | 7 / 102 / 137 / 154 baris |

Rencana minimum **246**, bukan tepat 240: 25 blok uji yang dipilih berisi 106 baris
(53 titik × 2 tahun), ditambah 140 baris latih. Seluruh 70 baris AI-Land dan seluruh
5 baris AI-Uncertain masuk rencana karena kelas daratan dan kasus ragu adalah bagian
paling langka dan paling penting untuk diperiksa.

Alasan target yang disarankan tetap **400 baris**:

- Hanya ada 70 baris AI-Land dari 400; memotong sampel terlalu agresif membuat jumlah
  Land di data uji/latih menjadi sangat kecil dan metrik tidak stabil.
- Uji independen harus berada di blok 1 km yang tidak muncul di latih. Dengan 25 blok
  uji, komposisi uji tetap 21 Land / 83 Water / 2 Uncertain; ini lebih baik daripada
  antrean review lama.
- Antrean review lama hanya 78 baris dan tidak representatif: hampir semuanya
  Low/Uncertain (hanya 2 High, 0 Medium). Rencana baru menambahkan Medium/High dan
  sebaran kuadran.
- P1 (7 baris) memprioritaskan Uncertain/perubahan mencurigakan; P2 (102) adalah uji
  independen; P3 (137) melengkapi latih minimum; P4 (154) adalah tambahan opsional.
- Bila waktu terbatas, selesaikan **246 baris minimum** lebih dahulu; bila memungkinkan,
  selesaikan seluruh 400 baris agar kelas Langka dan evaluasi lebih stabil.

Rencana uji memakai 25 blok 1 km dengan sebaran kuadran 6/6/6/7 blok. Tidak ada blok
yang dipakai bersama oleh TRAIN dan TEST. Blok uji dipilih sebelum label manusia
dibuat, sehingga tidak memakai hasil klasifikasi untuk menentukan holdout.

## 3. Alur penyimpanan dan audit

Database: `dataset/labels/human_verification.sqlite` (SQLite, WAL).

- Tabel `decisions`: satu baris per `(point_id, year)`, berisi keputusan, label 0/1
  atau kosong untuk Uncertain, confidence, reviewer, catatan, status, waktu pertama,
  waktu update, snapshot AI saat review pertama, dan jumlah revisi.
- Tabel `revisions`: riwayat setiap CREATE/UPDATE, termasuk nilai sebelumnya.
- Tabel `applied_labels`: label yang ditulis aplikasi ke `reference_points.csv`;
  dipakai untuk membedakan label aplikasi dari label manual dan mencegah penghapusan
  label manual.
- Ekspor: `dataset/labels/human_verification.csv` (400 baris; kolom AI tetap ada,
  kolom manusia hanya terisi untuk baris yang disimpan).
- Backup: `dataset/labels/backups/reference_points_before_verification_<timestamp>.csv`
  dan `reference_points_latest_backup.csv`.

Sinkronisasi ke `reference_points.csv` hanya menulis label 0/1 dari keputusan
manusia. Keputusan `UNCERTAIN` tidak menulis label; bila label itu sebelumnya ditulis
aplikasi, label tersebut dikosongkan. Label manual yang berbeda tidak ditimpa dan
dicatat sebagai konflik pada respons API.

## 4. Tampilan dan penggunaan

UI lokal menyediakan:

- nomor titik, tahun, koordinat UTM dan lintang/bujur, blok 1 km, tanggal scene;
- crop citra Landsat asli 1,8 km, marker merah di pusat, konteks 4 km;
- mode **Citra asli** dan **False color**; zoom 1–4×;
- nilai reflectance 6 saluran (median 5×5 dan piksel pusat) dari raster asli;
- tombol LAND/WATER/UNCERTAIN, confidence, catatan, simpan, simpan & lanjut;
- daftar 400 sampel dengan filter status/tahun/fase/peran dan pencarian nomor;
- progres minimum, uji, latih minimum, dan seluruh 400 baris;
- rekomendasi AI hanya muncul setelah keputusan pertama disimpan.

Citra berasal dari `outputs/preprocessed/landsat_{2016,2026}_SR_masked_clipped.tif`
dan `outputs/indices/`; tidak ada gambar internet atau gambar pengganti. Titik yang
berada di tepi raster tetap ditampilkan di tengah dengan pembacaan *boundless*.

## 5. Bukti pengujian

Perintah yang dijalankan dari root repository:

```bash
python tests/verification_test.py
python tests/member3_test.py
python tests/smoke_test.py
python -m src.verification_app --check
python -m src.classification validate
python -m src.classification train --holdout-plan dataset/labels/verification_plan.csv --no-rasters
```

Hasil aktual (2026-12-03):

| Pemeriksaan | Hasil |
|---|---|
| `tests/verification_test.py` | **LULUS** — health/blind review, crop 2016 vs 2026, titik tepi #157 tetap di pusat, simpan + revisi + restart, konflik manual, holdout 25 blok, HTTP UI/API, validasi input |
| `tests/member3_test.py` | **LULUS** — 5 kelompok test A3; QA 47/47; 0 HUMAN_VERIFIED di sumber AI |
| `tests/smoke_test.py` | **LULUS** — pipeline lama tetap berjalan; RF sintetis hanya TEST ONLY |
| `python -m src.verification_app --check` | **PASS 9/9** — AI 400 baris, integritas AI, reference 200 baris/0 label, rencana 400, database, raster 2016/2026, 200/200 titik valid, tulis DB |
| `python -m src.classification validate` | **BLOCKED** — 0 label; minimal 100; labeler kosong (kondisi yang benar) |
| `python -m src.classification train --holdout-plan ... --no-rasters` | **BLOCKED** — tidak ada output model; holdout terbaca tetapi belum dilatih |

Test aplikasi memakai salinan sementara `dataset/labels` dan database sementara.
Test **tidak** menulis label ke `reference_points.csv` produksi dan tidak membuat
model final. Pemeriksaan byte menunjukkan file AI tetap identik setelah simpan,
dan `reference_points.csv` produksi tetap 0/200.

Pemeriksaan tambahan:

- 400 baris AI, 200 titik, tanpa duplikat `(point_id, year)`;
- 395 `AI_PROVISIONAL` + 5 `UNCERTAIN`, 0 `HUMAN_VERIFIED`;
- crop 2016 bertanggal 2016-09-04 dan 2026 bertanggal 2026-08-31;
- raster 333×333, EPSG:32649, 30 m, 6 band SR + NDWI/MNDWI;
- titik uji tepi (kolom 332) tetap berada di pusat crop;
- `human_verification.csv` berisi 400 baris, tetapi status `HUMAN_VERIFIED` hanya
  untuk baris yang benar-benar disimpan manusia;
- `apply_human_verification` pada ekspor aplikasi tidak mengubah file AI sumber.

## 6. Batas dan risiko yang masih ada

1. **Belum ada label manusia.** `reference_points.csv` masih 0/200; aplikasi hanya
   menyediakan alat. Angka RF final belum ada dan tidak boleh dikarang.
2. **Verifikasi tetap tugas manusia.** Agent tidak boleh mengisi atau menebak label.
   Kualitas label bergantung pada interpretasi reviewer; disarankan pemeriksaan
   silang sekitar 20% titik oleh anggota lain.
3. **Tidak ada validasi lapangan/pasang surut.** Label dari citra tetap memiliki
   ketidakpastian, terutama tambak, mangrove campuran, dan batas air keruh.
4. **Aplikasi lokal single-user.** Tidak ada autentikasi; default hanya 127.0.0.1.
   Jangan membuka host ke jaringan publik. Database SQLite cocok untuk satu tim
   kecil, bukan layanan publik.
5. **Konflik label manual.** Aplikasi sengaja tidak menimpa label manual. Bila ada
   label manual yang berbeda, selesaikan konflik secara sadar sebelum training.
6. **Holdout belum dijalankan pada label nyata.** `--holdout-plan` sudah diuji
   mekanikanya dan menolak kebocoran blok, tetapi belum ada training final.
7. **Hasil eksploratif bukan hasil final.** Folder `EXPLORATORY_PROVISIONAL` tidak
   boleh dikutip sebagai metrik penelitian.
8. **Tidak ada commit/push/merge/reset.** Semua perubahan ada di working tree.

## 7. Lokasi hasil

| Hasil | Lokasi |
|---|---|
| Database keputusan | `dataset/labels/human_verification.sqlite` |
| Ekspor keputusan manusia | `dataset/labels/human_verification.csv` (dibuat setelah simpan pertama) |
| Label referensi kanonis | `dataset/labels/reference_points.csv` |
| Backup referensi | `dataset/labels/backups/` |
| Rencana sampel | `dataset/labels/verification_plan.csv` |
| Ringkasan rencana | `dataset/labels/verification_plan_summary.json` |
| Sumber AI (read-only) | `dataset/labels/ai_label_recommendations.csv` |
| Panduan pengguna | `documentation/verification_guide.md` |
| Kode aplikasi | `src/verification_app.py`, `src/verification_ui/` |
| Test aplikasi | `tests/verification_test.py` |

## 8. Langkah berikutnya

1. Jalankan `python -m src.verification_app`, isi nama pemeriksa, lalu periksa
   minimal 246 baris (disarankan 400). Selesaikan P1 dan P2 terlebih dahulu.
2. Setelah target minimum selesai dan kedua kelas ada di TRAIN/TEST, jalankan:

   ```bash
   python -m src.classification validate
   python -m src.classification train --holdout-plan dataset/labels/verification_plan.csv
   ```

3. Periksa `outputs/metrics/rf_evaluation.json`, confusion matrix, dan metrik per
   tahun. Jangan mengganti shoreline A2 dengan hasil RF tanpa persetujuan tim.
4. Bila ingin membuat file AI terverifikasi terpisah (opsional):

   ```bash
   python -m src.ai_labeling apply-human dataset/labels/human_verification.csv
   ```

   File sumber AI tetap tidak diubah; hasilnya `ai_label_recommendations_verified.csv`.

Semua hasil final tetap menunggu keputusan dan persetujuan manusia.
