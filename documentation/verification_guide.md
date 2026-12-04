# Panduan Pengguna — Verifikasi Label Daratan/Perairan

Aplikasi ini adalah alat lokal untuk memeriksa 400 baris titik–tahun (200 titik ×
2016 dan 2026) dan menyimpan keputusan **manusia** sebagai label referensi. Aplikasi
tidak membuat label otomatis dan tidak melatih model final.

## 1. Jalankan aplikasi

Dari root repository (`CoastWatch-AI`), jalankan **satu perintah**:

```bash
python -m src.verification_app
```

Browser akan terbuka otomatis di `http://127.0.0.1:8765`. Bila tidak terbuka, buka
alamat tersebut secara manual. Untuk menghentikan aplikasi, tekan `Ctrl+C` di terminal.

Jika port 8765 dipakai proses lain:

```bash
python -m src.verification_app --port 8766
```

Jika ingin menjalankan tanpa membuka browser otomatis:

```bash
python -m src.verification_app --no-browser
```

Aplikasi hanya mendengarkan di komputer lokal (`127.0.0.1`). Jangan mengganti host
menjadi alamat publik; tidak ada autentikasi.

## 2. Mulai memeriksa

1. Isi **Nama pemeriksa** pada kotak yang muncul. Nama ini dicatat pada setiap label.
2. Klik **Lanjutkan** atau pilih sampel di daftar kiri.
3. Periksa citra:
   - **Citra asli** (true color) untuk warna mendekati tampilan mata.
   - **False color** (SWIR1–NIR–Red) membantu membedakan air, daratan, vegetasi,
     dan pola tambak.
   - **Zoom** 1–4× dan **Konteks area sekitar** membantu melihat bentuk tambak,
     laut, dan daratan di sekitarnya.
   - Marker merah selalu berada di tengah crop dan menandai piksel titik.
   - **Nilai spektral** menampilkan reflectance 6 saluran (Blue, Green, Red, NIR,
     SWIR1, SWIR2) dari raster asli, baik piksel pusat maupun median 5×5.
4. Tentukan **LAND** (daratan), **WATER** (perairan), atau **UNCERTAIN** (ragu).
   Pilihan `UNCERTAIN` tidak dipaksa menjadi label 0/1.
5. Isi **Keyakinan** (opsional) dan **Catatan** bila perlu.
6. Klik **Simpan keputusan** atau **Simpan & lanjut**.

Pintasan keyboard: `1` LAND, `2` WATER, `3` UNCERTAIN, `S` simpan, `N` simpan &
lanjut.

### Blind review dan koreksi

Rekomendasi AI **disembunyikan** sampai keputusan pertama Anda untuk sampel itu
disimpan. Setelah tersimpan, kartu **Rekomendasi AI** muncul sebagai pembanding.
Anda tetap dapat mengubah pilihan lalu menyimpan lagi; setiap perubahan masuk riwayat
revisi. Rekomendasi AI tidak pernah otomatis menjadi jawaban Anda.

### Urutan yang disarankan

Gunakan filter dan urutan prioritas:

- **A — Periksa lebih dulu**: kasus yang perlu perhatian awal.
- **B — Uji independen**: 106 baris di 25 blok uji; jangan dilewati karena bagian
  ini menjadi holdout evaluasi.
- **C — Latih minimum**: melengkapi 140 baris latih minimum.
- **D — Tambahan**: 154 baris opsional untuk menuju 400 baris.

Target minimum adalah **246 baris** (106 uji + 140 latih). Target yang disarankan
adalah **seluruh 400 baris**, karena kelas daratan langka. Selesaikan A dan B lebih
dahulu, lalu C; D dapat dilanjutkan bila waktu memungkinkan.

## 3. Membaca progres

Panel kiri menunjukkan:

- **Target minimum**: jumlah baris minimum yang sudah diperiksa dari 246.
- **Uji independen**: 106 baris holdout di 25 blok 1 km.
- **Latih minimum**: 140 baris latih minimum.
- **Seluruh data**: 400 baris (disarankan).

Angka keputusan LAND/WATER/UNCERTAIN dihitung dari keputusan yang benar-benar
disimpan. `UNCERTAIN` dihitung sebagai sudah diperiksa, tetapi bukan label 0/1.
Progres, nama pemeriksa, dan catatan tersimpan di komputer ini; menutup browser atau
menghentikan server tidak menghapusnya. Saat dibuka lagi, gunakan **Lanjutkan** untuk
melanjutkan dari posisi berikutnya.

Validasi dan training final baru disarankan setelah:

1. target minimum 246 baris selesai, dan
2. data latih serta data uji masing-masing memuat LAND dan WATER.

Bila dua syarat itu belum terpenuhi, aplikasi akan menampilkan pesan pada panel
progres.

## 4. Hasil dan lokasi file

| File | Isi |
|---|---|
| `dataset/labels/human_verification.sqlite` | Database keputusan, revisi, dan status. |
| `dataset/labels/human_verification.csv` | Ekspor 400 baris; kolom manusia hanya terisi untuk keputusan yang disimpan. |
| `dataset/labels/reference_points.csv` | Label referensi kanonis; hanya diisi dari keputusan manusia. |
| `dataset/labels/backups/` | Backup `reference_points.csv` sebelum penulisan pertama per sesi dan backup terbaru. |
| `dataset/labels/verification_plan.csv` | Rencana sampel dan pembagian TRAIN/TEST. |

File rekomendasi AI `dataset/labels/ai_label_recommendations.csv` **tidak diubah**.
Label manual yang sudah ada di `reference_points.csv` tidak ditimpa; jika berbeda
dengan keputusan baru, aplikasi menampilkan konflik.

## 5. Setelah verifikasi selesai

Jalankan validasi:

```bash
python -m src.classification validate
```

Jika statusnya siap dan target minimum sudah selesai, jalankan training final dengan
holdout yang sudah ditentukan:

```bash
python -m src.classification train --holdout-plan dataset/labels/verification_plan.csv
```

Hasil training akan ditulis ke `outputs/metrics/` dan model final ke
`outputs/model/random_forest.joblib`. Jangan menjalankan training final sebelum
label manusia cukup; jangan memakai hasil eksploratif
(`EXPLORATORY_PROVISIONAL`) sebagai hasil penelitian.

Opsional, bila ingin membuat file AI terverifikasi terpisah:

```bash
python -m src.ai_labeling apply-human dataset/labels/human_verification.csv
```

File sumber AI tetap tidak diubah.

## 6. Jika ada masalah

- **Port dipakai**: jalankan dengan `--port 8766` (atau port lain).
- **Citra tidak muncul**: pastikan raster ada di
  `outputs/preprocessed/landsat_2016_SR_masked_clipped.tif`,
  `outputs/preprocessed/landsat_2026_SR_masked_clipped.tif`, dan
  `outputs/indices/`. Aplikasi tidak menampilkan gambar pengganti.
- **Data belum siap**: ikuti banner merah; periksa `python -m src.verification_app --check`.
- **Nama pemeriksa kosong**: isi nama sebelum menyimpan; keputusan harus dapat
  ditelusuri.
- **Konflik label**: baca pesan; aplikasi tidak menimpa label manual. Selesaikan
  secara sadar, jangan menghapus label manual tanpa persetujuan.

Panduan teknis dan bukti audit ada di `documentation/verification_audit.md`.
