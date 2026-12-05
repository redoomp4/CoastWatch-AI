# Laporan Tahap 9 — Paket Bukti & Panduan Validasi Manusia — CoastWatch AI

> **Tanggal:** 2026-12-05  
> **Modul:** `src/stage9_evidence.py`, `src/verification_app.py`, `notebooks/02b_labeling_interaktif.ipynb`  
> **Sifat akses:** `stage9_evidence.py` bersifat *read-only* terhadap `dataset/labels/`; label manusia hanya disimpan dari keputusan nyata pemeriksa melalui UI/notebook.

---

## 1. Tujuan Tahap 9

Agar validator manusia dan Anggota 3 tidak harus memeriksa seluruh `998 × 998` piksel secara manual, AI menyusun **5 zona/kelompok pemeriksaan terstruktur** dalam [stage9_doubtful_zones_checklist.csv](file:///d:/Kuliah%20ITK/Semester%205/PCD/CoastWatch%20AI/outputs/metrics/stage9_doubtful_zones_checklist.csv) beserta peta bukti 4-panel [01_human_validation_evidence_pack.png](file:///d:/Kuliah%20ITK/Semester%205/PCD/CoastWatch%20AI/outputs/figures/stage9/01_human_validation_evidence_pack.png).

---

## 2. Daftar Periksa 5 Zona Meragukan & Titik Prioritas

| ID Zona | Fokus Pemeriksaan | Cakupan / Item Terandai | Ringkasan Bukti AI | Aksi Pemeriksa Manusia |
|---|---|---:|---|---|
| **ZONA_1** | **Kanal Timur & Tanggul Laut Tol (2026)** | 45 transek tol (`441500..446500 E, -768200..-764800 N`) | Sentinel-2 memisahkan celah air kanal timur di balik tanggul tol sehingga `sea_mask` S2 masuk ke kolam selatan (`transition_agreement` 71,72% di zona tol vs 93,80% pada `clean_water`), sedangkan Landsat 30 m menyatu. | Konfirmasi visual di peta bahwa kolam selatan memang terhubung ke laut lewat celah jembatan/gorong air dan bukan daratan kering. |
| **ZONA_2** | **Pematang Tambak Sempit Pesisir Alami (`T055–T090`)** | 11 transek alami (`\|ΔNSM\| > 90 m`) | Pematang tambak selebar 10–20 m terbaca sebagai batas pertama di Sentinel-2, tetapi tembus sebagai piksel campuran air di Landsat 30 m (`445200..448100 E, -763200..-759000 N`). | Tetapkan konsistensi interpretasi laporan: batas terluar tambak aktif vs daratan stabil utama. |
| **ZONA_3** | **Pulau/Beting Lepas Pantai 2016 → Koridor Tol (`T020–T045`)** | 76 transek melewati segmen lepas pantai terpisah (`>= 1 km`) | Menandai peralihan beting/pematang lepas pantai tahun 2016 menjadi struktur tanggul laut/tol pada tahun 2026 (`442000..446200 E, -767800..-763500 N`). | Bedakan kemunduran alami beting/tambak utara dengan reklamasi/tanggul laut bagian selatan. |
| **ZONA_4** | **Batas Masking Awan Dekat Pantai** | 16 transek Landsat + 11 transek S2 | Memastikan awan/cirrus dekat pantai (`< 500 m`) ditolak sebagai `NaN` (tidak ikut rata-rata NSM), serta memverifikasi tidak ada kontur palsu di tepi masker abu-abu. *(Termasuk pemeriksaan segmen kecil lepas pantai pada `T011`/`T028` di S2 2016)*. | Inspeksi panel RGB vs kontur agar area masker awan tidak disalahartikan sebagai garis pantai. |
| **ZONA_5** | **Pelabelan Visual Anggota 3 (`reference_points.csv`)** | `7` baris `P1` (termasuk `5` `UNCERTAIN` AI), `102` baris `P2`, `137` baris `P3`; total **`106` baris holdout `TEST` di 25 blok 1 km** | Sampel dibagi spasial (`verification_plan.csv`) agar evaluasi RF bebas leakage. Label manusia diisi langsung oleh pemeriksa melalui mode *blind review* (rekomendasi AI disembunyikan sampai keputusan pertama tersimpan). | Lanjutkan pelabelan di **http://127.0.0.1:8765/** (`python -m src.verification_app`) atau `notebooks/02b_labeling_interaktif.ipynb` mengikuti urutan **`P1 → P2 (TEST) → P3`** minimal **`>= 100` label** (target penuh `246–400`). |

---

## 3. Aturan Integritas Pelabelan
1. Rekomendasi AI (`ai_label_recommendations.csv`) berstatus `AI_PROVISIONAL`/`UNCERTAIN` dan **tidak pernah** disalin otomatis ke `reference_points.csv`.
2. Setiap keputusan manusia disimpan ke `dataset/labels/human_verification.sqlite` beserta riwayat revisinya, diekspor ke `human_verification.csv`, dan disinkronkan ke `reference_points.csv` dengan backup otomatis di `dataset/labels/backups/`.
