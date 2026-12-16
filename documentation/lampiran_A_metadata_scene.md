# Lampiran A. Metadata Lengkap 4 Scene Citra Satelit (Landsat 8 C2 L2 & Sentinel-2 L2A)

Seluruh 4 scene mencakup AOI pesisir Desa Timbulsloko–Sayung (`98,93 km²`; `110,44°–110,53° BT`, `6,86°–6,95° LS`) pada proyeksi **`EPSG:32649`** (WGS 84 / UTM Zone 49N), diunduh dari arsip terbuka resmi melalui **Microsoft Planetary Computer STAC**. Dua scene utama **Landsat 8 OLI C2 L2** berada pada path/row **`120/065`** dengan kanal `SR_B2–SR_B7` & `QA_PIXEL` (`30 m`, `SR = 0,0000275 × DN − 0,2`), sedangkan dua scene pembanding **Sentinel-2 L2A** berada pada tile **`T49MDN`** dengan kanal `B02–B04` & `B08` (`10 m`) serta `B11` & `SCL` (`20 m`; baseline `02.12` offset `0`, `05.12` `BOA_ADD_OFFSET = -1000`).

| Kode | Periode | Misi | Tanggal & UTC | Awan AOI | Valid AOI | Pasang Surut (`IOC/BIG sema`) | Product ID |
|---|---|---|---|---|---|---|---|
| **L16** | September 2016 (Awal) | LANDSAT-8 OLI C2 L2 | 2016-09-04 02:48:19 *(09:48:19 WIB)* | 0,02% *(scene: 39,71%)* | 99,95% | Pasang tinggi (`1,0677 m`; `84,3%` rentang harian) | `LC08_L2SP_120065_20160904_20200906_02_T1` |
| **L26** | Agustus 2026 (Akhir) | LANDSAT-8 OLI C2 L2 | 2026-08-31 02:47:56 *(09:47:56 WIB)* | 2,61% *(scene: 9,33%)* | 97,36% | Pasang tinggi (`1,6820 m`; `92,4%` rentang harian) | `LC08_L2SP_120065_20260831_20260911_02_T1` |
| **S16** | September 2016 (Pembanding) | SENTINEL-2A L2A | 2016-09-01 02:59:42 *(09:59:42 WIB)* | 8,72% *(pantai 300 m: 2,04%)* | 91,28% *(pantai: 97,96%)* | Pembanding selisih 3 hari dari `L16` | `S2A_MSIL2A_20160901T025942_N0212_R089_T49MDN_20210212T201306.SAFE` |
| **S26** | September 2026 (Pembanding) | SENTINEL-2B L2A | 2026-09-04 02:35:49 *(09:35:49 WIB)* | 0,41% *(pantai 300 m: 1,40%)* | 99,59% *(pantai: 98,60%)* | Pembanding selisih 4 hari dari `L26` | `S2B_MSIL2A_20260904T023549_N0512_R089_T49MDN_20260904T061659.SAFE` |

*Atribusi Data Resmi: Landsat imagery courtesy of the U.S. Geological Survey. Contains modified Copernicus Sentinel data 2016, 2026 (via Microsoft Planetary Computer). Data pasang surut: UNESCO/IOC & Badan Informasi Geospasial (BIG) Stasiun Semarang (`sema`).*
