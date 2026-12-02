# Autentikasi Google Earth Engine (opsional, untuk verifikasi silang)

Pipeline saat ini sudah berjalan memakai salinan resmi produk USGS di Microsoft Planetary Computer. GEE dipakai jika tim ingin memverifikasi atau mengulang akuisisi sesuai PRD.

1. Pastikan akun Google sudah terdaftar di Earth Engine (https://code.earthengine.google.com/) dan memiliki Google Cloud Project yang diaktifkan untuk Earth Engine (pilihan noncommercial/akademik).
2. Di terminal, dari root repo:
   ```
   .venv\Scripts\earthengine authenticate
   ```
   Browser akan terbuka. Login dengan akunmu sendiri. Credential disimpan di folder profil pengguna (`%USERPROFILE%\.config\earthengine`), **bukan** di repo. Jangan menyalin token ke chat atau ke file repo.
3. Uji koneksi:
   ```
   .venv\Scripts\python -c "import ee; ee.Initialize(project='ID_PROJECT_KAMU'); print('ok')"
   ```
4. Jalankan query tanpa mengunduh ulang (data yang sudah ada tidak ditimpa):
   ```
   .venv\Scripts\python -m src.gee_acquisition --project ID_PROJECT_KAMU --no-download
   ```
   Perintah ini akan **menulis ulang** `documentation/metadata.csv` dan `scene_candidates.csv` dengan sumber GEE. Backup kedua file itu dulu jika ingin membandingkan. Product ID yang terpilih seharusnya sama: `LC08_L2SP_120065_20160904_20200906_02_T1` dan `LC08_L2SP_120065_20260831_20260911_02_T1`.

Di Colab: `import ee; ee.Authenticate(); ee.Initialize(project='...')`.
