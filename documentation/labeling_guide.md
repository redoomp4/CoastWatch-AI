# Panduan Labeling Daratan/Perairan (untuk Anggota 3 dan tim)

File yang diisi: `dataset/labels/reference_points.csv` (200 titik kandidat, belum berlabel: 140 acak + 60 pesisir).

> **Status:** 0/200 label manusia terisi. Rekomendasi AI sudah tersedia, tetapi **bukan ground truth**
> dan tidak boleh disalin otomatis. Training Random Forest final tetap **BLOCKED** sampai label manusia
> terverifikasi tersedia.

## Cara memeriksa dan mengisi
1. **Opsi aplikasi browser (Direkomendasikan):** jalankan `python -m src.verification_app` dari root repository. Panduan lengkap: `documentation/verification_guide.md`. Aplikasi menyimpan keputusan manusia secara persisten, menyembunyikan rekomendasi AI sampai keputusan pertama disimpan, dan menulis `reference_points.csv` hanya dari keputusan yang benar-benar disimpan.
2. **Opsi Notebook Interaktif:** Buka `notebooks/02b_labeling_interaktif.ipynb` untuk melihat potongan zoom 1,5 × 1,5 km citra **2016** dan **2026** (True Color R-G-B dan False Color SWIR1-NIR-Red) per kelompok `point_id` secara berdampingan.
3. **Opsi Lembar PNG / QGIS:** Buka `dataset/labels/labeling_sheet_2016.png` dan `labeling_sheet_2026.png`, atau muat `dataset/labels/reference_points_TEMPLATE.geojson` di QGIS di atas `outputs/preprocessed/landsat_<tahun>_SR_masked_clipped.tif`.
4. Untuk setiap titik, isi di `dataset/labels/reference_points.csv`:
   - `label_2016` dan `label_2026`: `0` = daratan (pematang, jalan, permukiman, mangrove rapat, tanggul), `1` = perairan (laut, sungai, tambak tergenang). **Kosongkan** jika ragu atau piksel campuran.
   - `labeler`: nama anggota yang melabeli (wajib diisi pada **setiap baris** yang diberi label).
   - `confidence`: `tinggi` / `sedang` / `rendah`.
   - `notes`: sumber interpretasi & konteks (mis. `"RGB+FalseColor: tambak tergenang"`, `"mangrove"`, `"awan tepi"`).
5. Label tiap tahun diisi **terpisah**. Titik yang sama boleh berbeda kelas antara 2016 dan 2026.
6. **DILARANG** melihat mask MNDWI/NDWI saat melabeli, dan **DILARANG** mengisi label otomatis dari indeks air.
7. Target minimum rencana verifikasi adalah 246 baris point-year (106 uji independen + 140 latih minimum); idealnya seluruh 400 baris, dengan keterwakilan kelas `0` dan `1` yang memadai serta pemeriksaan silang ~20% titik oleh anggota kedua.

## Validasi & Training (setelah terisi)
```bash
python -m src.classification validate   # periksa 8 kriteria validasi label (jumlah, kelas, koordinat, duplikasi, kosong, konsistensi, keseimbangan, blok spasial)
python -m src.classification train      # jalankan training & evaluasi RF (diblokir otomatis jika validasi gagal)
```
Atau jalankan `notebooks/03_random_forest_training.ipynb`.

## Rekomendasi AI (provisional) — alat bantu, bukan jawaban
`python -m src.ai_labeling build` sudah menghasilkan rekomendasi untuk 400 observasi (200 titik × 2 tahun):
- `dataset/labels/ai_label_recommendations.csv` — satu baris per titik per tahun, berisi kelas rekomendasi,
  confidence, bukti, dan alasan.
- `dataset/labels/ai_label_review_queue.csv` — 78 baris prioritas review (P1/P2).
- `dataset/labels/ai_labeling_metadata.json` — metode, versi, dan ringkasan.

Aturan penggunaan:
1. **Jangan menyalin `recommended_label` ke `reference_points.csv` tanpa interpretasi visual manusia.**
   Rekomendasi AI berstatus `AI_PROVISIONAL`/`UNCERTAIN`, bukan `HUMAN_VERIFIED`.
2. Gunakan antrean review sebagai penentu urutan pemeriksaan, bukan sebagai label.
3. Saat memeriksa, tetap utamakan citra RGB/false-color. Nilai indeks pada rekomendasi AI boleh dilihat
   sebagai konteks, tetapi keputusan akhir harus berasal dari interpretasi manusia.
4. Isi `labeler`, `confidence`, dan `notes` pada setiap baris yang dilabeli. Label tiap tahun terpisah.
5. Setelah selesai, jalankan `python -m src.classification validate` lalu `train`. Jangan memakai output
   eksploratif (`outputs/*/EXPLORATORY_PROVISIONAL/`) sebagai hasil final.

## Verifikasi rekomendasi AI oleh manusia
```bash
python -m src.ai_labeling template-human
# isi dataset/labels/human_verification_template.csv:
#   decision = ACCEPT / CORRECT / REJECT
#   human_label = 0 / 1 (untuk ACCEPT/CORRECT)
#   human_labeler = nama verifikator
python -m src.ai_labeling apply-human dataset/labels/human_verification_template.csv
# hasil: dataset/labels/ai_label_recommendations_verified.csv
python -m src.ai_labeling validate dataset/labels/ai_label_recommendations_verified.csv
```
Hanya proses ini yang boleh mengubah status menjadi `HUMAN_VERIFIED` atau `REJECTED`. Detail metode dan
keterbatasan ada di `documentation/member_3_random_forest_report.md`.
