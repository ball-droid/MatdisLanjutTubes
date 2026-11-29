# Rute Mobil Damkar ke Kebakaran Pasar Johar Relokasi — Model Graf, Dijkstra & A\*

Kode Python untuk tanggung jawab C: mesin pencari rute baseline Dijkstra,
algoritma pembanding **A\***, pembacaan
skenario YAML, `run_simulation()`, pengujian Pytest, dan benchmark. Struktur
modularnya mengambil inspirasi dari
[trisgelar/matdis-tubes-2026](https://github.com/trisgelar/matdis-tubes-2026),
terutama pemisahan algoritma, model graf, konfigurasi kasus, test, dan runner.

Analisis lengkap sumber berita, batas fakta, rancangan node/edge, dan keputusan
jenis graf ada di [`docs/analisis_studi_kasus.md`](docs/analisis_studi_kasus.md).

## 1. Latar belakang studi kasus

Pada Rabu, 2 Februari 2022 malam, kebakaran melanda tempat relokasi Pasar
Johar di kawasan Masjid Agung Jawa Tengah (MAJT), Semarang. Bisnis.com
melaporkan api membakar kios di blok F; ANTARA Jawa Tengah mencatat titik api
masih terlihat pada bagian F1–F9 hingga pukul 21.30 WIB.

Fakta inti yang dipakai proyek ini (dari kedua sumber, bukan dari karangan):

- **Kerumunan warga** yang menonton membuat jalanan macet, termasuk
  **akses jalan menuju Pasar Johar Relokasi**, sehingga pemadaman menyulitkan
  petugas dan kendaraan damkar sulit menembus.
- Petugas Dinas Pemadam Kebakaran Kota Semarang bersama sukarelawan berteriak
  meminta warga tidak memadati jalan yang menjadi akses kendaraan damkar.
- Ganjar Pranowo menegur warga yang menutup akses jalan:
  *"Minggir mas, ini buat jalan pemadam kebakaran … ayo semua minggir."*

## 2. Mengapa studi kasus ini relevan dengan akses mobil Damkar

Kebakaran tidak berhenti pada fakta kebakaran; masalah operasionalnya adalah
**akses**. Berita menyebut hambatannya adalah kerumunan yang memadati jalan
akses, bukan kerusakan kendaraan atau kehabisan air. Karena itu permasalahan
yang tepat dimodelkan adalah **masalah rute pada graf jaringan jalan**: bila
satu ruas akses terputus, apakah masih ada jalur lain yang dapat dilalui
damkar, dan berapa selisih beban rutenya? Persis itu yang dihitung program ini.

## 3. Tujuan pemodelan graf

1. Memodelkan jaringan jalan yang dilalui mobil damkar dari **pos pemadam**
   menuju **titik kebakaran** sebagai graf berbobot `G = (V, E)`.
2. Menghitung rute terpendek dengan **Dijkstra** (baseline).
3. Mensimulasikan **hambatan akses akibat kerumunan** dengan menutup sebuah
   ruas, lalu menghitung ulang rute alternatif dan membandingkannya.
4. Menyajikan hasil yang dapat dipresentasikan, dengan status validitas data
   yang terbuka: mana fakta berita, mana model simulasi.

## 4. Konsep matematis yang dipakai

- **Graf berbobot `G = (V, E)`** — `V` himpunan vertex/node lokasi, `E`
  himpunan edge/ruas jalan.
- **Fungsi bobot `w(e) ≥ 0`** — estimasi waktu (menit) untuk menempuh ruas `e`.
- **Jalur `p = (v₀, v₁, …, v_k)`** — urutan vertex yang saling terhubung oleh
  edge; bobot jalur `W(p) = Σ w(vᵢ, vᵢ₊₁)`.
- **Shortest path** — jalur dengan `W(p)` minimum dari `start` ke `goal`.
- **Dijkstra** — dipakai karena seluruh bobot non-negatif; program menolak bobot
  negatif maupun `NaN`/`inf` sejak data dimuat.
- **A\*** (pembanding) — kunci prioritas `f(n) = g(n) + h(n)` dengan heuristik
  haversine `h(n) = jarak lurus / v*`, di mana `v*` adalah kecepatan
  garis-lurus tersirat terbesar yang dihitung dari bobot aktual dan geometri
  edge graf (35,543286 km/jam pada dataset ini). Heuristik ini terbukti
  admissible **dan** konsisten untuk semua goal, sehingga biaya rute dijamin
  sama dengan Dijkstra; buktinya di `src/pathfinding/heuristic.py` dan
  pengujian untuk semua goal di `tests/test_astar.py`. Rincian dan hasil
  perbandingannya ada di bagian 19.
- **Penutupan edge** — ruas dikeluarkan dari `E` untuk pencarian tertentu
  (`blocked_edges`), **bukan** bobotnya diganti angka besar. Ini mewakili
  akses yang tidak dapat dilalui.

Contoh konkret pada data yang dipakai (bukan definisi umum): dengan
`w(e12) = 2,65` menit (Jl. Mayjend. D.I. Panjaitan, 1545 m) dan
`w(e13) = 1,56` menit (Jl. Kartini, 911 m), rute awal
`pos_damkar_madukoro → … → simpang_batan_panjaitan → simpang_panjaitan_haryono
→ simpang_kartini_barito → simpang_barito_tirtoyoso → pasar_johar_relokasi`
memiliki `W(p) = 10,74` menit dari total 14 ruas.

## 5. Definisi node dan edge yang dipakai

**Node (vertex)** = titik jaringan yang dapat dilalui, menjadi titik keputusan,
atau titik tujuan perjalanan damkar: pos pemadam, koridor keluar pos,
persimpangan penghubung, persimpangan pendekat pasar, dan titik akses pasar.
Node tetap **bukan** tempat menyimpan hal operasional murni (kapasitas air,
tekanan pompa, jumlah selang, durasi pemadaman, spesifikasi kendaraan); yang
kini boleh menempel pada node adalah **fasilitas lokasi**: hydrant sebagai
sumber air isi ulang, identitas kantor polisi, dan kantor damkar beserta
armada/personelnya untuk logistik. Rinciannya di bagian 20.

Field node: `id`, `label`, dan pada skenario damkar juga `lat`, `lon`,
`osm_node`/`osm_way` (ID elemen OpenStreetMap) sebagai jejak peta, serta
opsional `hydrant` dan `facility` (bagian 20).

**Edge (sisi)** = ruas jalan yang menghubungkan dua node dan dapat dilalui
damkar. Field edge: `id` unik, `from`, `to`, `weight`, `road` (nama ruas),
opsional `directed`, `distance_m`, dan `access_status` (status akses/hambatan
untuk ruas yang menjadi objek penutupan).

## 6. Daftar node dan alasan pemilihannya

Skenario default `data/pasar_johar_damkar.yaml` — 36 node (31 simpang jalan
asli + 3 kantor pemadam tambahan sebagai node logistik + 1 rumah sakit +
1 kantor polisi kedua; fasilitas node ada di bagian 20, rute alternatifnya di
bagian 22). "Peran" di bawah
dihitung dari hasil Dijkstra pada skenario ini (rute awal dan rute alternatif).

| # | id | label | peran | osm_node |
|---|---|---|---|---|
| 1 | pos_damkar_madukoro | Dinas Pemadam Kebakaran Kota Semarang (Jl. Madukoro III) | **titik awal**, kedua rute | 1919923494 |
| 2 | simpang_madukoro_v | Simpang Jl. Madukoro V × Jl. Madukoro III | koridor keluar pos, kedua rute | 1919937330 |
| 3 | simpang_madukoro_cokrokembang | Simpang Jl. Madukoro III × Jl. Cokrokembang | cabang barat, rute awal | 5428067515 |
| 4 | simpang_madukoro_east | Simpang Jl. Madukoro III × Jl. Madukoro | cabang timur, rute alternatif | 4933637574 |
| 5 | simpang_cokrokembang_sudirman | Simpang Jl. Cokrokembang × Jl. Jenderal Sudirman | persimpangan koridor utara, rute awal | 1919937382 |
| 6 | simpang_sudirman_soegiyopranoto | Simpang Jl. Jenderal Sudirman × Jl. MGR Soegiyopranoto | rute awal | 79761962 |
| 7 | simpang_soegiyopranoto_sutomo | Simpang Jl. MGR Soegiyopranoto × Jl. Dokter Sutomo | rute awal | 79761957 |
| 8 | simpang_sutomo_pandanaran | Simpang Jl. Dokter Sutomo × Jl. Pandanaran | rute awal | 2436108658 |
| 9 | simpang_pandanaran_kyaisaleh | Simpang Jl. Pandanaran × Jl. Kyai Saleh | rute awal | 7119000260 |
| 10 | simpang_kyaisaleh_pekunden | Simpang Jl. Kyai Saleh × Jl. Pekunden | rute awal | 7119000261 |
| 11 | simpang_pekunden_batan | Simpang Jl. Pekunden × Jl. Batan Selatan | rute awal | 259668137 |
| 12 | simpang_batan_panjaitan | Simpang Jl. Batan Selatan × Jl. Mayjend D.I. Panjaitan | rute awal | 257094446 |
| 13 | simpang_panjaitan_haryono | Simpang Jl. Mayjend D.I. Panjaitan × Jl. Kartini × Jl. M.T. Haryono | percabangan ke koridor selatan, rute awal | 79428875 |
| 14 | simpang_kartini_barito | Simpang Jl. Kartini × Jl. Barito | pendekat pasar; **titik hambatan** (ruas `e14`) | 1280109874 |
| 15 | simpang_barito_tirtoyoso | Simpang Jl. Barito × Jl. Tirtoyoso XI | akses utara pasar, rute awal | 2087600727 |
| 16 | simpang_tirtoyoso_xi | Simpang Jl. Tirtoyoso XI × Jl. Tirtoyoso Batas | akses timur pasar (cadangan; tidak dilalui kedua rute pada skenario ini) | 3230310749 |
| 17 | simpang_tirtoyoso_batas | Simpang Jl. Tirtoyoso Batas × Jl. Tirtoyoso V | akses selatan pasar, rute alternatif | 3230310693 |
| 18 | simpang_madukoro_sudirman | Simpang Jl. Madukoro × Jl. Jenderal Sudirman | rute alternatif | 2436172328 |
| 19 | simpang_sudirman_soegiyopranoto2 | Simpang Jl. Jenderal Sudirman × Jl. MGR Soegiyopranoto (sisi timur) | rute alternatif | 257678727 |
| 20 | simpang_soegiyopranoto_indraprasta | Simpang Jl. MGR Soegiyopranoto × Jl. Indraprasta | mulai koridor selatan, rute alternatif | 257678730 |
| 21 | simpang_indraprasta_tendean | Simpang Jl. Indraprasta × Jl. Kapten Piere Tendean | rute alternatif | 257678742 |
| 22 | simpang_tendean_pemuda | Simpang Jl. Kapten Piere Tendean × Jl. Pemuda | rute alternatif | 257678747 |
| 23 | simpang_depok_wahidhasyim | Simpang Jl. Depok × Jl. KH. Wahid Hasyim | rute alternatif | 257677223 |
| 24 | simpang_wahidhasyim_warung | Simpang Jl. KH. Wahid Hasyim × Jl. Gang Warung | rute alternatif | 257677315 |
| 25 | simpang_pekojan_petudungan | Simpang Jl. Pekojan × Jl. Petudungan | rute alternatif | 266525253 |
| 26 | simpang_petudungan_haryono | Simpang Jl. Petudungan × Jl. M.T. Haryono | rute alternatif | 79428883 |
| 27 | simpang_haryono_dargo | Simpang Jl. M.T. Haryono × Jl. Dargo | percabangan, rute alternatif | 2354309967 |
| 28 | simpang_cipto_bugangan | Simpang Jl. Dokter Cipto × Jl. Bugangan | rute alternatif | 1315839987 |
| 29 | simpang_bugangan_kanalsari | Simpang Jl. Bugangan × Jl. Kanalsari Barat I | rute alternatif | 7284165786 |
| 30 | simpang_kanalsari_tirtoyoso | Simpang Jl. Kanalsari Raya × Jl. Tirtoyoso Batas | rute alternatif | 5430893265 |
| 31 | pasar_johar_relokasi | Akses Relokasi Pasar Johar (Jl. Barito × Jl. Tirtoyoso V) | **tujuan**, kedua rute | 2087600687 |
| 32 | pos_damkar_tambahan_barat | Pos Pemadam Kebakaran (OSM tanpa nama, way 1338307869) | node logistik; 2 mobil, 8 personel (asumsi model) | way 1338307869 |
| 33 | pos_damkar_tambahan_utara | Pos Pemadam Kebakaran (OSM tanpa nama, way 740895779) | node logistik; 2 mobil, 8 personel (asumsi model) | way 740895779 |
| 34 | pos_damkar_tambahan_walisongo | Kantor Pemadam Kebakaran (Jl. Walisongo) | node logistik; 3 mobil, 10 personel (asumsi model) | way 564500892 |
| 35 | rumah_sakit_kariadi | Rumah Sakit Umum Pusat Dr. Kariadi (IGD 24 jam) | **titik layanan** rute alternatif2 (bantuan ambulance); 3 ambulance (asumsi model) | way 155565070 |
| 36 | polisi_polda_jateng | BIDHUMAS Polda Jawa Tengah | **titik layanan** rute alternatif3 (kawalan polisi); tanpa hydrant | way 339001900 |

Alasan pemilihan: 31 simpang pertama adalah persimpangan nyata pada jalur yang
menghubungkan pos pemadam ke pasar (diverifikasi ada di OpenStreetMap dengan
koordinat cocok), sehingga seluruhnya berperan sebagai titik keputusan atau
titik lalulintas pada pencarian rute. Tiga node terakhir **bukan**
persimpangan: itu kantor pemadam sungguhan di OSM dalam radius 5 km dari
jaringan, dipakai sebagai simpul logistik (ambil mobil/personel) dan
dipasang sebagai cabang mati sehingga rute awal maupun alternatif tidak
berubah. Graf tetap **satu komponen**; setiap node terjangkau dari titik
awal dan dapat mencapai tujuan.

## 7. Daftar edge/ruas yang dimodelkan

38 ruas (33 ruas jalan + 5 koneksi fasilitas, bagian 20). `w` = bobot (menit estimasi), `m` = panjang ruas menurut peta (meter).

| id | dari → ke | w | m | nama ruas |
|---|---|---|---|---|
| e01 | pos_damkar_madukoro → simpang_madukoro_v | 0,13 | 44 | Jl. Madukoro V |
| e02 | simpang_madukoro_v → simpang_madukoro_cokrokembang | 0,09 | 21 | Jl. Madukoro III |
| e03 | simpang_madukoro_v → simpang_madukoro_east | 0,40 | 99 | Jl. Madukoro III |
| e04 | simpang_madukoro_cokrokembang → simpang_cokrokembang_sudirman | 0,73 | 183 | Jl. Cokrokembang |
| e05 | simpang_cokrokembang_sudirman → simpang_sudirman_soegiyopranoto | 0,42 | 244 | Jl. Jendral Sudirman |
| e06 | simpang_sudirman_soegiyopranoto → simpang_soegiyopranoto_sutomo | 1,60 | 933 | Jl. MGR Soegiyopranoto – Jl. MGR. Sugiopranoto |
| e07 | simpang_soegiyopranoto_sutomo → simpang_sutomo_pandanaran | 0,07 | 40 | Jl. Dokter Sutomo |
| e08 | simpang_sutomo_pandanaran → simpang_pandanaran_kyaisaleh | 0,91 | 528 | Jl. Pandanaran |
| e09 | simpang_pandanaran_kyaisaleh → simpang_kyaisaleh_pekunden | 0,02 | 11 | Jl. Kyai Saleh |
| e10 | simpang_kyaisaleh_pekunden → simpang_pekunden_batan | 0,32 | 188 | Jl. Pekunden |
| e11 | simpang_pekunden_batan → simpang_batan_panjaitan | 0,66 | 388 | Jl. Batan Selatan |
| e12 | simpang_batan_panjaitan → simpang_panjaitan_haryono | 2,65 | 1545 | Jl. Mayjend. D.I. Panjaitan |
| e13 | simpang_panjaitan_haryono → simpang_kartini_barito | 1,56 | 911 | Jl. Kartini |
| e14 | simpang_kartini_barito → simpang_barito_tirtoyoso | 1,06 | 532 | Jl. Barito — **ruas hambatan kerumunan** |
| e15 | simpang_barito_tirtoyoso → simpang_tirtoyoso_xi | 0,29 | 96 | Jl. Tirtoyoso XI |
| e16 | simpang_tirtoyoso_xi → simpang_tirtoyoso_batas | 0,80 | 268 | Jl. Tirtoyoso Batas |
| e17 | simpang_tirtoyoso_batas → pasar_johar_relokasi | 0,62 | 208 | Jl. Tirtoyoso V |
| e18 | simpang_barito_tirtoyoso → pasar_johar_relokasi | 0,52 | 260 | Jl. Barito |
| e19 | simpang_panjaitan_haryono → simpang_haryono_dargo | 1,75 | 1021 | Jl. M.T. Haryono |
| e20 | simpang_madukoro_east → simpang_madukoro_sudirman | 0,48 | 234 | Jl. Madukoro – Jl. Madukoro I |
| e21 | simpang_madukoro_sudirman → simpang_sudirman_soegiyopranoto2 | 0,02 | 12 | Jl. Jendral Sudirman |
| e22 | simpang_sudirman_soegiyopranoto2 → simpang_soegiyopranoto_indraprasta | 0,23 | 132 | Jl. MGR Soegiyopranoto |
| e23 | simpang_soegiyopranoto_indraprasta → simpang_indraprasta_tendean | 1,83 | 1070 | Jl. Indraprasta |
| e24 | simpang_indraprasta_tendean → simpang_tendean_pemuda | 0,80 | 465 | Jl. Kapten Piere Tendean |
| e25 | simpang_tendean_pemuda → simpang_depok_wahidhasyim | 1,10 | 566 | Jl. Pemuda – Jl. MH. Thamrin – Jl. Depok |
| e26 | simpang_depok_wahidhasyim → simpang_wahidhasyim_warung | 1,07 | 535 | Jl. KH. Wahid Hasyim |
| e27 | simpang_wahidhasyim_warung → simpang_pekojan_petudungan | 0,85 | 416 | Jl. Gang Warung – Jl. Gang Pinggir – Jl. Pekojan |
| e28 | simpang_pekojan_petudungan → simpang_petudungan_haryono | 0,96 | 322 | Jl. Petudungan |
| e29 | simpang_petudungan_haryono → simpang_haryono_dargo | 0,33 | 193 | Jl. M.T. Haryono |
| e30 | simpang_haryono_dargo → simpang_cipto_bugangan | 0,99 | 466 | Jl. Dargo – Jl. Dokter Cipto |
| e31 | simpang_cipto_bugangan → simpang_bugangan_kanalsari | 0,60 | 298 | Jl. Bugangan |
| e32 | simpang_bugangan_kanalsari → simpang_kanalsari_tirtoyoso | 0,87 | 290 | Jl. Kanalsari Barat I – Jl. Kanalsari Raya |
| e33 | simpang_kanalsari_tirtoyoso → simpang_tirtoyoso_batas | 0,65 | 217 | Jl. Tirtoyoso Batas |
| e_log01 | pos_damkar_tambahan_barat → simpang_madukoro_cokrokembang | 11,57 | 3856 | koneksi model (nama jalan belum terverifikasi) |
| e_log02 | pos_damkar_tambahan_utara → pos_damkar_madukoro | 18,25 | 6084 | koneksi model (nama jalan belum terverifikasi) |
| e_log03 | pos_damkar_tambahan_walisongo → simpang_cokrokembang_sudirman | 14,32 | 4775 | Jl. Walisongo (koneksi model) |
| e_log04 | rumah_sakit_kariadi → simpang_sutomo_pandanaran | 3,69 | 1230 | Jl. Dr. Sutomo (koneksi model) |
| e_log05 | polisi_polda_jateng → simpang_panjaitan_haryono | 2,11 | 705 | koneksi model (nama jalan belum terverifikasi) |

Lima edge `e_log*` adalah **koneksi model** fasilitas (kantor damkar, rumah
sakit, kantor polisi) ke node jaringan terdekat: `m` diambil dari jarak rute
mengemudi (OSRM, bukan jarak lurus),
bobotnya `m × 60 / (20 × 1000)` memakai kecepatan model permukiman, dan
keduanya dicatat apa adanya karena nama ruas penghubung belum terverifikasi.
Edge ini bertanda `connection: model` di YAML, tidak ikut pencocokan nama
ruas maupun audit arah, dan karena bercabang mati tidak memengaruhi rute.

Skenario demo lama (`data/pasar_johar_demo.yaml`, 10 node / 10 ruas) tetap
tersedia dan memakai penamaan deskriptif karena lokasinya belum terverifikasi.

## 8. Sumber dan satuan bobot

- **Satuan: menit estimasi** untuk seluruh skenario. Jarak (`distance_m`) dan
  waktu **tidak dicampur** dalam satu perhitungan; `distance_m` hanya referensi.
- **Rumus**: `menit = distance_m × 60 / (kecepatan_km_per_jam × 1000)`,
  dengan kecepatan model nominal **utama 35, sekunder 30, permukiman 20 km/jam**.
- Enam ruas (`e02`, `e03`, `e04`, `e25`, `e27`, `e30`) bobotnya menyimpang
  sedikit dari kecepatan nominal (kecepatan tersirat 14–31 km/jam, selisih
  maksimal 0,06 menit). Penyimpangan dicatat di metadata YAML agar dapat
  ditinjau — bukan dikoreksi diam-diam, karena tidak ada pengukuran waktu
  tempuh yang menjadi rujukan.
- **Pembulatan ke 2 desimal** membuat kecepatan tersirat tujuh ruas lain
  (`e10`, `e11`, `e13`, `e19`, `e21`, `e23`, `e29`) sedikit melampaui
  35 km/jam (maksimal 36). Audit matematis menemukan bahwa pembagi tetap
  35 km/jam karena itu **melanggar** admissibility pada 10 pasang
  (goal, node) dan konsistensi pada 24 edge ketika diuji untuk semua
  kemungkinan goal (pelanggaran terbesar +0,002235 menit) — meski untuk
  goal default pelanggarannya nol. Karena itu pembagi heuristik kini `v*`
  (kecepatan tersirat maksimum dari bobot aktual + geometri edge), yang
  terbukti admissible dan konsisten untuk semua goal; rinciannya di
  `src/pathfinding/heuristic.py` dan diuji `tests/test_astar.py`.
- Skenario demo memakai total rute 9 menit dan 10 menit sesuai angka pada
  screenshot; distribusi per ruas adalah pembagian simulatif.

## 9. Jenis graf: keputusan arah

Model memakai **graf tidak berarah (dua arah)** sebagai penyederhanaan yang
dokumentatif, bukan klaim bahwa seluruh jalan dua arah. Pemeriksaan nyata
terhadap OpenStreetMap (`tools/validasi_peta.py`, ekstraksi 2026-11-10)
menghasilkan:

| Pemeriksaan | Hasil |
|---|---|
| Node ada di OSM + koordinat cocok | 31/31 |
| Nama ruas cocok dengan nama jalan OSM | 28/28 |
| Edge di ruas yang benar-benar dua arah | 14/33 |
| Edge di ruas satu arah | 19/33 |

Penerapan aturan satu arah apa adanya diuji dengan `tools/eksperimen_arah.py`:
rute awal maupun alternatif **putus total** (kedua koridor terhambat pada
`e08` Jl. Pandanaran dan `e27` Jl. Gang Warung–Pekojan), karena graf 31-node
ini belum memuat seluruh simpang pemutar yang diperlukan. Karena itu arah
dipertahankan dua arah, keputusannya dicatat di metadata YAML dan di
[`docs/analisis_studi_kasus.md`](docs/analisis_studi_kasus.md), dan
`directed: true` per edge tetap didukung loader bila verifikasi arah selesai.

Catatan teknis dataset: **tidak ada satu pun edge pada
`data/pasar_johar_damkar.yaml` yang memuat deklarasi `directed:`**, sehingga
seluruh 38 edge memakai default loader — yaitu tidak berarah (dua arah).
Tidak ada edge di dataset ini yang berstatus terarah. Yang dipertegas di
sini: model komputasi memperlakukan setiap edge sebagai bisa dilalui dua
arah; kondisi lalu lintas dan aturan arah jalan aktual di lapangan **belum
sepenuhnya direpresentasikan** oleh model. Model ini simulasi matematis
untuk keperluan analisis rute, bukan sistem navigasi operasional kendaraan.

## 10. Batasan antara fakta berita dan asumsi simulasi

| Sumber | Isi |
|---|---|
| **Fakta berita** | kebakaran di Pasar Johar Relokasi blok F pada 2 Februari 2022; kerumunan warga membuat akses jalan menuju pasar macet dan menyulitkan damkar |
| **Model peta/simulasi** | titik awal, titik tujuan, topologi jaringan, nama ruas, koordinat, pembagian bobot, event penutupan `e14`, serta fasilitas node (hydrant, kantor polisi, kantor damkar tambahan beserta armada/personelnya) |
| **Tidak tersedia dalam sumber berita** | jumlah unit damkar, jumlah petugas, waktu kedatangan, kapasitas air, jumlah hidran, lebar jalan, koordinat presisi, waktu tempuh per ruas, jumlah hydrant nyata di tiap simpang, jumlah mobil/personel tiap kantor |

Konsekuensinya: angka `10,74` dan `11,93` menit adalah **hasil model**, bukan
waktu kedatangan aktual damkar pada 2 Februari 2022. Titik awal/tujuan berasal
dari peta (OSM/screenshot), bukan dari berita — berita tidak menyebut pos
pemadam maupun rute.

## 11. Cara kerja Dijkstra dan simulasi penutupan akses

Skenario default (`data/pasar_johar_damkar.yaml`):

1. Loader membaca YAML, memvalidasi ID, bobot, referensi node, `start`/`goal`,
   dan `closure_edge`, lalu membangun adjacency list berbobot.
2. Dijkstra menghitung **rute awal** dari Dinas Pemadam Kebakaran Kota Semarang
   (Jl. Madukoro III) ke akses Relokasi Pasar Johar — koridor utara
   (Jl. Pandanaran → Panjaitan → Kartini → Barito), **10,74 menit, 14 ruas**.
3. Simulasi **menutup** `e14` (Jl. Barito, ruas simpang Kartini → pasar) sebagai
   model akses utara yang terputus oleh kerumunan, sesuai berita. Penutupan
   berarti ruas dikeluarkan dari himpunan edge yang boleh dilalui.
4. Dijkstra dijalankan ulang dengan ruas tersebut dikecualikan; diperoleh rute
   alternatif lewat koridor selatan (Jl. Indraprasta → Pemuda → Petudungan →
   Dargo → Bugangan → Kanalsari → Tirtoyoso): **11,93 menit, 17 ruas**,
   selisih **+1,19 menit** dan **+3 ruas**.
5. Bila setelah penutupan tujuan menjadi tidak terjangkau, program melaporkan
   `Tidak ada rute alternatif …` dan keluar dengan kode 1 (bukan dianggap
   berhasil).

Hasil setiap rute kini menyimpan urutan **ID ruas** (`PathResult.edges`) sehingga
bobot total dapat diverifikasi terhadap jumlah bobot tiap ruas (ada pengujinya).
Penghitungan ulang adalah Dijkstra baseline, **bukan D\* Lite**; hal itu
memungkinkan anggota D membandingkan algoritma dinamis dengan baseline C.

## 12. Instalasi dan menjalankan program

### Linux / WSL

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pip install -e .
python -m pathfinding.simulation                                  # skenario default: 36 node (31 simpang + 5 node fasilitas)
python -m pathfinding.simulation --algorithm astar                # rute sama, diprose A* (bandingkan node dieksplorasi)
python -m pathfinding.simulation --scenario data/pasar_johar_demo.yaml   # skenario demo lama (10 node)
python -m pytest -v
python -m pathfinding.benchmark --repeats 1000
python -m pathfinding.benchmark --compare --repeats 10000        # tabel perbandingan Dijkstra vs A*
python tools/eksperimen_dinamis.py                                # 4 skenario gangguan + benchmark multi-pasangan
python tools/eksperimen_dinamis.py --repeats 2000 --warmup 100    # pengukuran waktu yang lebih stabil
python tools/eksperimen_dinamis.py --hanya skenario               # hanya tabel 4 skenario utama
python tools/eksperimen_dstar_lite.py                             # D* Lite: rangkaian4 tahap + benchmark3 algoritma + pergerakan start
python tools/eksperimen_dstar_lite.py --repeats 500 --warmup 50   # pengukuran waktu lebih stabil
python tools/eksperimen_dstar_lite.py --hanya rangkaian           # hanya bagian rangkaian perubahan
```

### Windows

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pip install -e .
python -m pathfinding.simulation
python -m pathfinding.simulation --algorithm astar
python -m pathfinding.simulation --scenario data/pasar_johar_demo.yaml
python -m pytest -v
python -m pathfinding.benchmark --repeats 1000
python -m pathfinding.benchmark --compare --repeats 10000
python tools\eksperimen_dinamis.py
python tools\eksperimen_dinamis.py --repeats 2000 --warmup 100
python tools\eksperimen_dstar_lite.py
python tools\eksperimen_dstar_lite.py --repeats 500 --warmup 50
```

Jika PowerShell memblokir aktivasi, jalankan perintah memakai
`.venv\Scripts\python.exe`.

### Alat bantu verifikasi peta (butuh internet)

```bash
python tools/validasi_peta.py data/pasar_johar_damkar.yaml   # cek node, nama ruas, aturan arah di OSM
python tools/validasi_fasilitas.py data/pasar_johar_damkar.yaml   # cocokkan hydrant, kantor polisi, kantor damkar ke OSM
python tools/eksperimen_arah.py                              # uji penerapan aturan satu arah
```

## 13. Menjalankan pengujian

```bash
python -m pytest -v
```

Cakupan 151 pengujian: perhitungan Dijkstra pada graf kecil, penutupan ruas,
skenario tanpa rute, pembacaan YAML (termasuk skema referensi `execution_plan`),
validasi struktur (ID duplikat, bobot negatif/non-angka, node/ruas tak
dikenal, field peta separuh, tipe `directed`/`access_status`), konsistensi
jumlah bobot rute terhadap total, keluaran simulasi (daftar node, daftar ruas,
sumber berita, batas fakta), skenario tanpa rute alternatif, benchmark, serta
pengujian A* (`tests/test_astar.py`, 16 pengujian): kesetaraan biaya/urutan
rute dengan Dijkstra pada kedua skenario, admissibility **dan konsistensi**
heuristik untuk seluruh 36 node sebagai goal (36 x 36 pasang, bukan satu
goal saja), perilaku heuristik nol tanpa graf, kontrak input yang sama, dan
tabel perbandingan benchmark. Ditambah `tests/test_facilities.py` (17
pengujian): aturan hydrant/kantor polisi, validasi field fasilitas,
inventaris skenario damkar, dan keluaran bagian sumber air;
`tests/test_alternatif.py` (14 pengujian): penggabungan kaki rute, rute
gagal, kesetaraan Dijkstra vs A*, ketiga alternatif unik dengan waypoint
terpenuhi, cakupan 36/36 node, validasi blok `alternatives`, dan pemilihan
rute alternatif tercepat; `tests/test_peta.py` (6 pengujian): biaya rute &
rute kantor damkar pada peta = skenario, arah edge payload = YAML,
`blocked_edges` dihormati, penolakan skenario tanpa koordinat, dan peran
node rute kantor damkar. Baru: `tests/test_eksperimen_dinamis.py` (17
pengujian): pembangunan keempat skenario pada salinan terisolasi, penerapan
penutupan edge, kebenaran pengali bobot 5x, hash dataset asli yang tidak
berubah setelah eksperimen, kesetaraan biaya Dijkstra vs A* pada tiap
skenario, konsistensi hasil 6 pasangan node x 4 kondisi, penanganan tujuan
tidak terjangkau, ketersediaan metrik eksplorasi/waktu, dan independensi
hasil terhadap urutan eksekusi algoritma. Baru: `tests/test_dstar_lite.py`
(40 pengujian): kesetaraan biaya D* Lite dengan Dijkstra dan A* pada
initial planning serta empat kondisi (termasuk6 pasangan node), penerapan
penutupan/penurunan bobot pada seluruh arc yang benar untuk graf berarah dan
tidak berarah, buka-kembali edge pada 5x bobot dasar, pengalian state g/rhs/U
dan rumus km saat `move_start`, ekstraksi rute pada graf bersiklus biaya-nol,
validasi edge ID dan bobot tidak valid, heuristic nol tanpa koordinat,
metrik queue ops tiga algoritma, hash dataset yang tidak berubah, isolasi
state antar pasangan, dan determinisme hasil. Seluruh pengujian yang sudah
ada sebelum pengembangan tetap lulus.

## 14. Contoh output program

Output `python -m pathfinding.simulation` (≈704 baris) berurutan: header kasus,
`01 KONFIGURASI SIMULASI`, `02 SUMBER BERITA DAN BATAS DATA`,
`03 DAFTAR NODE (36 node)`, `04 DAFTAR RUAS JALAN (38 ruas)`,
`04B SUMBER AIR DAN FASILITAS`,
`05 RUTE AWAL`, `06 EVENT: AKSES JALAN TERHAMBAT`,
`07 RUTE ALTERNATIF (3 unit)` dengan sub-bagian `07.1`–`07.3`,
`08 RINGKASAN HASIL`, `09 CATATAN VALIDITAS DATA`. Ringkasannya:

```text
╔════════════════════════════════════════════════════════════════════════════╗
║ PATHFINDING C  |  DIJKSTRA ENGINE BASE                                     ║
╠════════════════════════════════════════════════════════════════════════════╣
║ Rute Damkar ke Kebakaran Relokasi Pasar Johar (jaringan jalan asli)        ║
╟────────────────────────────────────────────────────────────────────────────╢
║ Lokasi  : Relokasi Pasar Johar, kawasan Masjid Agung Jawa Tengah (MAJT),   ║
║ Semarang                                                                   ║
║ Tanggal : 2 Februari 2022                                                  ║
║ Graf    : 36 node | 38 ruas                                                ║
╚════════════════════════════════════════════════════════════════════════════╝

01  KONFIGURASI SIMULASI
  Titik awal              : Dinas Pemadam Kebakaran Kota Semarang (Jl.
                            Madukoro III)
  Titik tujuan            : Akses Relokasi Pasar Johar (Jl. Barito × Jl.
                            Tirtoyoso V)
  Algoritma               : Dijkstra (baseline / pencarian ulang penuh)
  Model graf              : tidak berarah (dua arah) - semua edge boleh
                            dilalui dua arah pada model ini
  Satuan bobot            : menit estimasi
  Ruas tertutup sejak awal: Tidak ada

03  DAFTAR NODE (36 node)
  01. pos_damkar_madukoro · titik awal, dilalui rute awal, dilalui rute
       Dinas Pemadam Kebakaran Kota Semarang (Jl. Madukoro III)
  ...

04B  SUMBER AIR DAN FASILITAS
  Aturan model            : hydrant di setiap node kecuali node kantor polisi
  Hydrant terverifikasi OSM: 1 node - Hydrant BCA (251 m dari
                             simpang_depok_wahidhasyim)
  Hydrant asumsi model    : 33 node (29 simpang memuat jejak nearest_osm_m;
                            4 node fasilitas memakai asumsi sumber air di
                            lokasi)
  Kantor polisi (tanpa hydrant): simpang_cipto_bugangan
    Polsek Semarang Timur (32 m dari node) - tidak memiliki hydrant sesuai
    aturan model
  Kantor polisi (tanpa hydrant): polisi_polda_jateng
    BIDHUMAS Polda Jawa Tengah (0 m dari node) - tidak memiliki hydrant
    sesuai aturan model
  Kantor damkar logistik (armada/personel = asumsi model):
    pos_damkar_tambahan_barat - 2 mobil, 8 personel
    pos_damkar_tambahan_utara - 2 mobil, 8 personel
    pos_damkar_tambahan_walisongo - 3 mobil, 10 personel

05  RUTE AWAL
  01. Dinas Pemadam Kebakaran Kota Semarang (Jl. Madukoro III)
       [TITIK AWAL]
       │
       ▼
  02. Simpang Jl. Madukoro V × Jl. Madukoro III
       Lewat e01 · Jl. Madukoro V · 0.13 menit estimasi
  ...
  Total bobot : 10.74 menit estimasi
  Jumlah ruas : 14
  Node dieksplorasi : 32 (pembanding Dijkstra vs A*)
  Sumber air di rute:
    15/15 node rute ber-hydrant (isi air di node tersebut)
    tanpa hydrant terverifikasi OSM di rute ini

  JALUR DAMKAR (urutan jalan yang dilalui)
    Jl. Madukoro V  ->  Jl. Madukoro III  ->  Jl. Cokrokembang  ->  ...

06  EVENT: AKSES JALAN TERHAMBAT
  ID ruas                 : e14
  Status akses            : rawan terhambat kerumunan (event simulasi sesuai
                            berita 2 Februari 2022)
  Tindakan   : Ruas dikecualikan dari pencarian rute berikutnya.

07  RUTE ALTERNATIF (3 dari 3 unit damkar)
  Tiap unit damkar memakai rute BERBEDA; daftar sesuai urutan
  rencana pada skenario. Rute bertanda titik layanan melewati
  rumah sakit/kantor polisi.

07.1  Koridor selatan - kawalan polisi
  Rute tercepat setelah e14 ditutup; melewati Polsek Semarang Timur
  (simpang_cipto_bugangan) sehingga menjadi perumpaan kawalan polisi menuju
  pasar.
  Biaya total: 11.93 menit estimasi |17 ruas |18 node
  ... daftar node ...

07.2  Via IGD rumah sakit - bantuan ambulance
  Titik layanan (dilewati rute ini): rumah_sakit_kariadi
  Biaya total:20.46 menit estimasi |19 ruas |20 node
  ...

07.3  Kawalan Polda + akses Tirtoyoso XI
  Titik layanan (dilewati rute ini): polisi_polda_jateng, simpang_tirtoyoso_xi
  Biaya total:18.29 menit estimasi |21 ruas |22 node
  ...

08  RINGKASAN HASIL
  Rute awal               :10.74 menit estimasi |14 ruas
  Alternatif selatan_kawalan_polisi:11.93 menit estimasi |17 ruas
  Alternatif bantuan_ambulance:20.46 menit estimasi |19 ruas | lewat
                                rumah_sakit_kariadi
  Alternatif kawalan_polda_akses_tirtoyoso:18.29 menit estimasi |21 ruas |
                                            lewat polisi_polda_jateng,
                                            simpang_tirtoyoso_xi
  Perubahan bobot (rute alternatif tercepat):+1.19 menit estimasi
  Selisih ruas            :+3 ruas
  Node unik dikunjungi    :36/36 node (rute awal +3 alternatif +3 rute
                            kantor damkar)
  Status                  : Rute alternatif berhasil ditemukan

09  CATATAN VALIDITAS DATA
  ... Terverifikasi: 36/36 elemen OSM (31 simpang + 5 way fasilitas),
  28/28 nama ruas, graf satu komponen ...
  Belum diverifikasi: aturan satu arah 2022, posisi persimpangan pada peta
  resmi, waktu tempuh aktual, simpang pemutar ...
```

## 15. Keterbatasan data dan saran validasi lapangan

- **Waktu per ruas adalah model**, bukan pengukuran lalu lintas pada
  2 Februari 2022; tidak ada data waktu tempuh aktual dalam sumber berita.
- **Aturan satu arah belum diterapkan** ke model (lihat bagian 9); perlu
  verifikasi peta/observasi lapangan, termasuk aturan yang berlaku pada 2022.
- **Posisi persimpangan** sudah punya koordinat OSM, tetapi belum diperiksa
  satu per satu pada peta resmi; graf ini bukan representasi GIS presisi.
- **Skenario demo (10 node)** masih berbasis screenshot beresolusi terbatas;
  nama "Jl. Pelabuhan Ratu" pada anotasi perlu dikonfirmasi.
- **Enam ruas dengan bobot menyimpang** (bagian 8) perlu ditinjau ulang.
- Saran validasi: periksa tiap edge pada Google Maps/peta resmi, cocokkan
  simpang yang hilang (terutama simpang pemutar), lalu perbarui YAML; jalankan
  ulang `tools/validasi_peta.py` untuk memastikan node/nama ruas masih cocok.

## 16. Sumber berita

- Bisnis.com, *Relokasi Pasar Johar Terbakar, Ganjar Minta Pedagang
  Diprioritaskan*:
  https://semarang.bisnis.com/read/20220202/535/1496092/relokasi-pasar-johar-terbakar-ganjar-minta-pedagang-diprioritaskan
- ANTARA Jawa Tengah, *Kerumunan warga sulitkan pemadaman kebakaran Pasar
  Johar relokasi*:
  https://jateng.antaranews.com/berita/431073/kerumunan-warga-sulitkan-pemadaman-kebakaran-pasar-johar-relokasi

Peta jalan: OpenStreetMap contributors (ODbL).

## 17. Struktur proyek

```text
MatdisLanjutTubes/
├── data/
│   ├── pasar_johar_damkar.yaml    # SKENARIO DEFAULT: 36 node (31 simpang OSM + 5 node fasilitas)
│   └── pasar_johar_demo.yaml      # skenario lama berbasis screenshot (10 node)
├── docs/
│   ├── analisis_studi_kasus.md    # analisis berita, batas fakta, rancangan node/edge, keputusan arah
│   └── peta_rute_damkar.html      # peta interaktif (hasil tools/buat_peta.py)
├── src/pathfinding/
│   ├── graph.py                   # adjacency list berbobot + validasi ID/bobot/arah
│   ├── dijkstra.py                # Dijkstra baseline, rute ber-jejak ruas, reroute setelah penutupan
│   ├── rute_alternatif.py         # rute per unit damkar (waypoint: rumah sakit/kantor polisi)
│   ├── astar.py                   # A* pembanding: f = g + h, kontrak identik dengan Dijkstra
│   ├── heuristic.py               # heuristik haversine admissible+konsisten (pembagi v* dari bobot aktual)
│   ├── io.py                      # YAML loader + validasi struktur & referensi skenario
│   ├── simulation.py              # run_simulation dan CLI (--algorithm dijkstra|astar)
│   ├── benchmark.py               # pengukuran waktu + perbandingan Dijkstra vs A*
│   └── dstar_lite.py              # D* Lite: replanning inkremental (g, rhs, km, U)
├── tests/test_dijkstra.py         # 41 pengujian baseline
├── tests/test_astar.py            # 16 pengujian A* & heuristik (admissibility semua goal)
├── tests/test_facilities.py       # 17 pengujian fasilitas node
├── tests/test_alternatif.py       # 14 pengujian rute alternatif
├── tests/test_peta.py             # 6 pengujian payload peta HTML
├── tests/test_eksperimen_dinamis.py  # 17 pengujian eksperimen dinamis
├── tests/test_dstar_lite.py          # 40 pengujian D* Lite (total 151)
├── tools/
│   ├── validasi_peta.py           # validasi node/nama ruas/aturan arah terhadap OSM
│   ├── validasi_fasilitas.py      # cocokkan hydrant, kantor polisi, kantor damkar ke OSM
│   ├── buat_peta.py               # generate peta HTML interaktif (Leaflet + tile OSM)
│   ├── eksperimen_arah.py         # uji penerapan aturan satu arah pada graf
│   ├── eksperimen_dinamis.py      # 4 skenario gangguan + benchmark multi-pasangan node
│   └── eksperimen_dstar_lite.py   # D* Lite: rangkaian4 tahap + benchmark3 algoritma + pergerakan start
├── pyproject.toml
├── requirements.txt
└── requirements-dev.txt
```

## 18. Kontrak data untuk anggota B dan D

- Node memuat `id` dan `label` (skenario damkar menambah `lat`, `lon`,
  `osm_node` sebagai referensi peta; field tambahan diabaikan loader).
- Edge memuat `id`, `from`, `to`, `weight`, dan opsional `road`, `directed`,
  `access_status` (skenario damkar menambah `distance_m`).
- `weight` wajib angka, finite, dan non-negatif. Satuan pada kasus ini menit
  estimasi, tetapi distribusi per ruas masih simulatif.
- ID node dan edge wajib unik; `start`, `goal`, `closure_edge`, dan
  `blocked_edges` wajib merujuk data yang ada — semuanya divalidasi saat muat.
- Anggota B dapat mengganti node, ruas, arah, dan bobot tanpa mengubah fungsi
  Dijkstra; perbarui pengujian yang memang mengekspektasikan angka tersebut.
- Anggota D dapat memakai model graf yang sama untuk implementasi D\* Lite.
  D\* Lite kini tersedia di repositori ini (`src/pathfinding/dstar_lite.py`),
  lengkap dengan pembanding A\* (bagian 19) dan eksperimen tiga algoritma
  (bagian 24).

## 19. Perbandingan A\* dengan Dijkstra (hasil pengukuran)

A\* ditambahkan sebagai pembanding baseline dengan kontrak hasil yang sama:
biaya rute, urutan node, dan urutan ruas **identik** pada kedua skenario (diuji
`tests/test_astar.py`), jadi perbandingannya adil — yang berbeda hanya waktu
eksekusi dan jumlah node dieksplorasi.

Cara menjalankan:

```bash
python -m pathfinding.simulation --algorithm astar     # lihat "Node dieksplorasi" tiap rute
python -m pathfinding.benchmark --compare --repeats 10000
```

Hasil `--compare --repeats 20000` pada skenario default (36 node / 38 ruas,
Windows 11, Python 3.14):

| algoritma | rata-rata | minimum | biaya rute | node rute | node dieksplorasi |
|---|---|---|---|---|---|
| Dijkstra | 0,0227 ms | 0,0195 ms | 10,74 menit | 15 | 32 |
| A\* | 0,0476 ms | 0,0424 ms | 10,74 menit | 15 | 27 |

Rasio kecepatan Dijkstra/A\* ≈ **0,477×** — pada mesin ini A\* **lebih
lambat** sekitar dua kali lipat walaupun memuat lebih sedikit node (hemat
eksplorasi 5/32 ≈ 16%). Setelah ruas `e14` ditutup, Dijkstra mengeksplorasi
32 node dan A\* 30 node. Angka waktu sangat bergantung mesin dan versi
Python; pengukuran pada mesin Linux sebelumnya (0,018 ms vs 0,037–0,039 ms)
menunjukkan arah yang sama.

Interpretasi (jujur, sesuai data):

- **Yang dimenangkan A\*: efisiensi penelusuran.** Heuristik haversine
  admissible memangkas 10% eksplorasi pada rute awal — pada graf besar
  (ribuan node) penghematan semacam ini biasanya yang membuat A\* menang.
- **Yang dimenangkan Dijkstra: waktu pada graf kecil.** Biaya heuristik
  (haversine + cache dictionary + kunci antrian 3 elemen) lebih besar daripada
  penghematan 5 pop pada graf 36 node. Karena itu pada proyek ini Dijkstra
  tetap baseline yang wajar.
- Angka waktu sangat bergantung mesin/versi Python dan hanya berlaku untuk
  skenario ini; angka rute (10,74 / 11,93 menit) tidak bergantung algoritma.
- Heuristik memakai pembagi `v*` (kecepatan tersirat maksimum dari bobot
  aktual + geometri edge, 35,543286 km/jam) yang **terbukti** admissible dan
  konsisten untuk semua goal — buktinya di `src/pathfinding/heuristic.py`;
  heuristik lebih kuat tetap harus memenuhi syarat yang sama sebelum dipakai
  untuk mengklaim keunggulan apa pun.
- Perbandingan multi-pasangan (6 pasangan node x 4 kondisi gangguan) ada di
  bagian 23.

## 20. Fasilitas node: hydrant, kantor polisi, kantor damkar (logistik)

Pengembangan ini menjawab kebutuhan operasional yang tidak ada dalam model
rute murni: dari mana mobil damkar mengambil **air**, di mana **logistik**
(armada/personel tambahan) diambil, dan node mana yang justru harus dilewati
tanpa mengambil air. Semua diperiksa dulu terhadap peta di sekitar Pasar
Johar memakai `tools/validasi_fasilitas.py` (Overpass + Nominatim + OSRM,
ekstraksi **2026-11-12**).

### 20.1 Hasil pemeriksaan peta (fakta OSM)

| Pemeriksaan | Hasil |
|---|---|
| Hydrant (`emergency=fire_hydrant`) di bbox skenario | **15** titik |
| Kantor polisi (`amenity=police`) di bbox skenario | **15** bangunan |
| Kantor damkar (`amenity=fire_station`) radius 5 km dari jaringan | **3** selain kantor di titik awal |
| Node yang berada di hydrant sungguhan (≤300 m) | **1** node: `simpang_depok_wahidhasyim` → Hydrant BCA, 251 m (node OSM 5466104936, operator PAM) |
| Node yang berada di kantor polisi (≤100 m) | **1** node: `simpang_cipto_bugangan` → Polsek Semarang Timur, Jl. Dr. Cipto no 66, 32 m (way 564915121) |
| Kantor polisi kedua (node menempel di gedung kantor) | `polisi_polda_jateng` → BIDHUMAS Polda Jawa Tengah, Jl. Dr. Cipto No 107 (way 339001900), **tanpa hydrant** |
| Rumah sakit IGD (titik layanan ambulance) | `rumah_sakit_kariadi` → RSUP Dr. Kariadi, Jl. Dr. Sutomo No 16 (way 155565070, `emergency=yes`, IGD 24 jam), sambungan 1230 m ke jaringan |
| Node lain (29 simpang + 3 kantor damkar + 1 rumah sakit) | hydrant **asumsi model**; 29 simpang memuat jejak `nearest_osm_m` (jarak ke hydrant OSM tercatat, 335–2076 m), 4 node fasilitas (3 kantor damkar + rumah sakit) tidak memuat jejak itu karena sumber air dianggap tersedia di lokasinya sendiri |

Dua field pada hydrant asumsi perlu dibaca benar:

- **`distance_m: 0`** berarti hydrant **ditempatkan tepat pada node graf**
  yang bersinggungan dengan jalur kendaraan — bukan jarak pengukuran nol ke
  hydrant fisik. Jarak ke lokasi sebenarnya tidak tersedia, karena itu
  angkanya memang nol pada seluruh 33 hydrant asumsi.
- **`nearest_osm_m`** adalah jarak menuju **hydrant nyata terdekat yang
  tercatat di OSM** (335–2076 m) — jejak audit supaya asumsi dapat ditinjau,
  bukan klaim bahwa hydrant itu ada di node. Hydrant nyata sendiri memakai
  `verified: true` dengan `osm_node` dan `distance_m` jarak pengukuran (251 m
  untuk Hydrant BCA); hydrant asumsi memakai `verified: false` dengan
  `source` yang menyatakan asal asumsinya. Perbedaan ini yang membedakan
  **fasilitas aktual** (terverifikasi OSM) dari **fasilitas asumsi model**
  (keputusan pemodelan karena data lapangan tidak tersedia lengkap).

### 20.2 Aturan model

1. **Hydrant di setiap node kecuali node kantor polisi.** Pada skenario ini
   `simpang_cipto_bugangan` adalah satu-satunya node kantor polisi sehingga
   menjadi satu-satunya node tanpa hydrant. Aturan ini *keputusan model*
   (berita tidak menyebut hidran), bukan klaim bahwa tiap simpang Semarang
   benar-benar punya hidran.
2. **Node kantor polisi dilarang memiliki hydrant** — loader menolaknya, jadi
   pelanggaran aturan tidak bisa lolos diam-diam.
3. **Kantor damkar tambahan = node logistik.** Tiga kantor pemadam sungguhan
   di OSM dijadikan node: `pos_damkar_tambahan_barat`,
   `pos_damkar_tambahan_utara`, `pos_damkar_tambahan_walisongo`. Fungsi modelnya
   tempat mengambil **mobil** dan **personel** tambahan; jumlahnya (2/2/3 mobil,
   8/8/10 personel) adalah **asumsi model** karena tidak ada di berita maupun OSM.
   Ketiganya **bukan cabang menggantung**: tiap kantor dilewati oleh rute
   damkar-nya sendiri menuju pasar (22,09 / 24,11 / 28,99 menit, layer ungu di
   peta bagian 21), sehingga seluruh node yang ditambahkan benar-benar dilalui
   kendaraan. Rute awal dan alternatif tetap tidak berubah karena ketiganya
   berada di luar koridor tersebut.
4. Koneksi kantor damkar ke jaringan memakai jarak rute OSRM (3856/6084/4775 m)
   dan kecepatan model permukiman; nama ruas penghubung belum terverifikasi,
   karena itu edge ditandai `connection: model`.
5. **Rumah sakit = titik layanan ambulance.** `rumah_sakit_kariadi` menempel
   pada IGD RSUP Dr. Kariadi (`emergency=yes`, IGD 24 jam terverifikasi di
   OSM); jumlah **3 ambulance adalah asumsi model**. Node ini menjadi waypoint
   rute alternatif "bantuan ambulance" sehingga benar-benar dilewati damkar.
6. **Kantor polisi kedua.** `polisi_polda_jateng` (BIDHUMAS Polda Jateng)
   juga tanpa hydrant dan menjadi waypoint rute "kawalan polisi" kedua.
7. **Tiap unit damkar memakai rute berbeda** — rinciannya di bagian22.

Contoh penulisan pada `data/pasar_johar_damkar.yaml`:

```yaml
  - id: simpang_depok_wahidhasyim
    hydrant:
      verified: true          # ada di OSM
      osm_node: 5466104936
      name: "Hydrant BCA"
      distance_m: 251
  - id: simpang_cipto_bugangan
    facility:
      type: police_station    # node ini TANPA hydrant
      name: "Polsek Semarang Timur"
      distance_m: 32
```

### 20.3 Dampak ke rute dan keluaran

- Rute awal dan alternatif **tidak berubah** (10,74 dan 11,93 menit) karena
  ketiga node logistik berada di luar koridor rute tersebut. Sebagai gantinya
  tersedia **rute dari tiap kantor damkar ke pasar** (22,09 / 24,11 / 28,99
  menit) yang melewati ketiga node tambahan — lihat bagian 21.
- Simulasi kini mencetak bagian **`04B SUMBER AIR DAN FASILITAS`** (aturan
  model, hydrant terverifikasi, jumlah hydrant model, node kantor polisi,
  armada/personel tiap kantor) serta laporan **`Sumber air di rute`** pada
  tiap rute, seolah-olah mobil damkar berhenti isi air di node yang dilalui:
  - rute awal: **15/15 node ber-hydrant** (tanpa hydrant terverifikasi OSM);
  - rute alternatif: **17/18 node ber-hydrant**, melewati **Hydrant BCA**
    (terverifikasi) dan **`simpang_cipto_bugangan`** yang justru tanpa hydrant
    karena berada di Polsek Semarang Timur.
- `python -m pytest` mencakup 17 pengujian fasilitas (aturan, validasi field,
  inventaris, keluaran); total 151 pengujian.

### 20.4 Batas fakta dan sisa verifikasi

| Sumber | Isi |
|---|---|
| **Fakta peta (OSM, 2026-11-12)** | keberadaan 15 hydrant, 15 kantor polisi, 3 kantor damkar tambahan, 1 rumah sakit IGD (emergency=yes), koordinat dan nama masing-masing |
| **Asumsi model** | hydrant di 29 simpang lain, ambang jarak layanan ≤300 m/≤100 m, jumlah mobil/personel/ambulance, jarak rute koneksi OSRM |
| **Belum diverifikasi** | keberadaan hidran fisik di simpang (perlu cek Google Maps/observasi lapangan), aturan hidran yang berlaku pada 2 Februari 2022, jumlah armada/personel/ambulance sesungguhnya |

Periksa ulang kapan saja dengan
`python tools/validasi_fasilitas.py data/pasar_johar_damkar.yaml --emit`
(butuh internet) — laporannya identik dengan yang mendasari bagian ini.

## 21. Peta visual: jaringan, rute, dan fasilitas (Leaflet + OSM)

`tools/buat_peta.py` mengubah skenario YAML menjadi peta HTML interaktif
`docs/peta_rute_damkar.html` — cukup dobel-klik file itu di peramban
(internet diperlukan untuk tile peta dan pustaka Leaflet dari CDN):

```bash
python tools/buat_peta.py                      # ambil juga data fasilitas OSM
python tools/buat_peta.py --tanpa-osm          # hanya isi YAML, tanpa internet
```

Catatan tile: basemap jalan memakai **Esri World Street Map** dan alternatifnya
citra satelit Esri, karena tile resmi `tile.openstreetmap.org` menolak
permintaan dari halaman lokal/aplikasi (usage policy OSM) dan basemap CARTO
kini mewajibkan API key — keduanya membuat peta muncul "access blocked" atau
watermark saat file HTML dibuka langsung. **Data** peta (node, ruas, hydrant,
kantor polisi/damkar) tetap OpenStreetMap dan atribusinya tetap dicantumkan.

Isi peta (semua dihitung ulang dari YAML, jadi tidak pernah beda dengan
keluaran simulasi):

Semua garis — jaringan abu-abu maupun rute — **mengikuti jalan sungguhan**:
geometri tiap ruas diambil dari rute mengemudi OSRM saat generate (38/38 ruas
pada generate terakhir), bukan garis lurus antar node; mode `--tanpa-osm`
kembali memakai garis lurus.

| Lapisan | Isi |
|---|---|
| Jaringan (bisa dilalui damkar) | 38 ruas + 36 node graf model, klik untuk bobot/nama jalan |
| Rute awal | pola biru tebal, 10,74 menit / 14 ruas |
| Rute alternatif (3 unit damkar) | tiga rute **berbeda**: oranye 11,93 menit (kawalan polisi), teal 20,46 menit (via IGD rumah sakit), merah muda 18,29 menit (kawalan Polda + akses Tirtoyoso XI) — detail di bagian 22 |
| Rute dari kantor damkar | ungu, satu rute per kantor tambahan → pasar: **22,09 / 24,11 / 28,99 menit** — ketiga node logistik yang ditambahkan **dilewati** rute ini |
| Ruas tertutup | merah putus-putus pada `e14` (Jl. Barito) — hambatan kerumunan |
| Node & waktu tempuh | warna node = lama dari pos damkar (≤3 hijau, 3–6 kuning, 6–9 oranye, >9 merah) — jawaban "ke mana saja damkar bisa pergi dan berapa lamanya" |
| Fasilitas OSM | 27 hydrant, 20 kantor polisi, 5 kantor damkar, 23 rumah sakit asli dari OpenStreetMap |

Klik sebuah node untuk melihat perannya (rute awal/alternatif/tujuan), waktu
tempuh dari pos, status hydrant (terverifikasi OSM atau asumsi model), dan
armada/personel kantor damkar. Basis peta bisa diganti ke **citra satelit**
(Esri) lewat kontrol lapisan di kanan atas.

Peta digenerate ulang setiap kali data berubah; file HTML ikut di-commit agar
bisa langsung dibuka tanpa menjalankan ulang tool.

## 22. Rute alternatif multi-unit: tiap damkar rute berbeda

Masalahnya: kalau hanya ada satu rute alternatif, semua unit damkar
berbondong-bondong di jalur yang sama padahal kebutuhan mereka berbeda — ada
yang perlu **kawalan polisi**, ada yang perlu **bantuan ambulance** dari
rumah sakit. Karena itu skenario memuat blok `alternatives` (id, label,
`purpose`, `waypoints`) dan tiap rencana dihitung menjadi rute konkret oleh
`src/pathfinding/rute_alternatif.py`:

- `route_via(points, leg_search)` — gabungkan kaki-kaki Dijkstra (atau A*)
  antar titik layanan menjadi satu rute ber-jejak; bila satu kaki gagal,
  seluruh rute dilaporkan tidak terjangkau (tidak pernah setengah jadi).
- `plan_alternatives(plans, start, goal, leg_search)` — ubah daftar rencana
  menjadi daftar rute siap pakai, mempertahankan rencana gagal agar laporan
  jujur.

Hasil pada skenario default (kondisi `e14` tertutup), ketiganya dihitung
dengan Dijkstra — A\* menghasilkan biaya dan urutan node yang sama (diuji):

| # | id rute | tujuan | titik layanan (dilewati) | biaya | ruas | node |
|---|---|---|---|---|---|---|
| 1 | `selatan_kawalan_polisi` | koridor selatan tercepat; lewat Polsek Semarang Timur sebagai **kawalan polisi** | `simpang_cipto_bugangan` (otomatis di rute) | **11,93** menit | 17 | 18 |
| 2 | `bantuan_ambulance` | mampir ke **IGD RSUP Dr. Kariadi** (emergency=yes, 24 jam) untuk koordinasi ambulance, lanjut lewat Jl. Mayjend D.I. Panjaitan – M.T. Haryono | `rumah_sakit_kariadi` | **20,46** menit | 19 | 20 |
| 3 | `kawalan_polda_akses_tirtoyoso` | mampir ke **BIDHUMAS Polda Jateng** untuk kawalan, masuk pasar lewat Jl. Tirtoyoso XI (e16–e15–e18) | `polisi_polda_jateng`, `simpang_tirtoyoso_xi` | **18,29** menit | 21 | 22 |

Yang dijamin dan diuji (`tests/test_alternatif.py`, 14 pengujian):

- **Urutan node ketiga rute berbeda** — tidak ada dua unit memakai rute sama.
- Semua alternatif **menghindari `e14`**, berangkat dari pos dan berakhir di
  pasar; waypoint-nya benar-benar terlewati.
- **Cakupan 36/36 node**: gabungan rute awal + 3 alternatif + 3 rute dari
  kantor damkar menyentuh seluruh node jaringan — angka ini dicetak simulasi
  sebagai `Node unik dikunjungi`. Ini **gabungan beberapa rute dari beberapa
  titik berangkat**, bukan satu kendaraan yang melewati seluruh 36 node.
- Biaya alternatif lebih besar dari rute awal karena titik layanan
  mengharuskan mampir; itu konsekuensi jujur dari kebutuhan kawalan/ambulance,
  bukan galat perhitungan.

**Batas metode**: tiap rute alternatif disusun dengan pola **waypoint**
(mampir ke titik layanan tertentu dalam satu perjalanan), bukan hasil
**optimasi alokasi armada multi-kendaraan** — belum ada algoritma yang
membagi armada, menyeimbangkan beban antar unit, atau meminimalkan waktu
tiba bersamaan seluruh unit. Distribusi rute ke unit masih mengikuti urutan
rencana pada skenario.

Cara menjalankan: `python -m pathfinding.simulation` (atau `--algorithm astar`)
— bagian `07 RUTE ALTERNATIF (3 unit)` menampilkan tiap rute lengkap dengan
`purpose` dan biayanya; di peta, ketiganya jadi lapisan terpisah (bagian 21).

## 23. Eksperimen dinamis: respons jaringan terhadap gangguan

### 23.1 Tujuan dan cara menjalankan

Eksperimen ini menguji bagaimana Dijkstra dan A* merespons beberapa kondisi
jaringan yang berbeda — bukan hanya satu penutupan ruas — sehingga dampak
gangguan terhadap **biaya rute**, **node yang dieksplorasi**, dan **waktu
eksekusi** dapat dibandingkan langsung pada kondisi yang sama. Alatnya
`tools/eksperimen_dinamis.py`:

```bash
python tools/eksperimen_dinamis.py                     # 4 skenario + benchmark 6 pasangan
python tools/eksperimen_dinamis.py --repeats 2000 --warmup 100
python tools/eksperimen_dinamis.py --hanya skenario     # hanya tabel utama
python tools/eksperimen_dinamis.py --hanya pasangan     # hanya benchmark multi-pasangan
```

Prinsip pengukuran yang dipegang:

- Seluruh kondisi diterapkan pada **salinan graf yang terisolasi**; file
  `data/pasar_johar_damkar.yaml` tidak pernah diubah (diuji lewat hash SHA-256
  sebelum dan sesudah eksperimen).
- Dijkstra dan A* dijalankan pada **graf yang persis sama** dalam tiap
  skenario; hasil dihitung ulang setiap kali dijalankan, bukan disalin dari
  simulasi lama.
- Waktu pemuatan skenario dan pembangunan salinan graf **dihitung terpisah**
  dari waktu pencarian; pencarian di-warm-up dulu, lalu diulang `--repeats`
  kali dengan `time.perf_counter_ns()`, dilaporkan rata-rata + minimum +
  maksimum.
- `--repeats` dan `--warmup` dapat diatur lewat CLI.

### 23.2 Definisi skenario dan parameter gangguan

| # | Skenario | Parameter gangguan | Jumlah edge salinan |
|---|---|---|---|
| 1 | Normal (baseline) | tanpa gangguan | 38 |
| 2 | Penutupan `e14` | `e14` (Jl. Barito) dikeluarkan dari himpunan edge | 37 |
| 3 | Gangguan berat koridor utara | `e12`, `e13`, `e14` ditutup bersamaan | 35 |
| 4 | Lonjakan bobot koridor utara | bobot `e12`, `e13`, `e14` dikalikan 5x | 38 |

Penutupan berarti ruas **dikeluarkan dari `E`** (bukan bobotnya diganti angka
besar), konsisten dengan model bagian 4. Skenario 3 memakai `e12`/`e13`/`e14`
sebagai kandidat awal sesuai koridor utara rute awal; skenario 4 memakai edge
yang sama dengan pengali 5x. Keduanya dibangun dari definisi `SKENARIO` pada
skrip, dan kedua algoritma selalu menerima salinan graf yang sama.

### 23.3 Tabel hasil aktual (pos damkar utama → Pasar Johar, 2000 pengulangan)

| Skenario | Algoritma | Biaya Rute | Node Dieksplorasi | Waktu Eksekusi (rata-rata) | Status Optimal |
|---|---|---|---|---|---|
| 1 Normal | Dijkstra | 10,74 menit | 32 | 25,0 µs | ya (baseline) |
| 1 Normal | A* | 10,74 menit | 27 | 47,7 µs | ya (A* = Dijkstra) |
| 2 Penutupan e14 | Dijkstra | 11,93 menit | 32 | 20,8 µs | ya (baseline) |
| 2 Penutupan e14 | A* | 11,93 menit | 30 | 49,7 µs | ya (A* = Dijkstra) |
| 3 Gangguan berat utara | Dijkstra | 11,93 menit | 30 | 19,8 µs | ya (baseline) |
| 3 Gangguan berat utara | A* | 11,93 menit | 27 | 46,5 µs | ya (A* = Dijkstra) |
| 4 Lonjakan bobot 5x | Dijkstra | 11,93 menit | 30 | 20,1 µs | ya (baseline) |
| 4 Lonjakan bobot 5x | A* | 11,93 menit | 27 | 47,2 µs | ya (A* = Dijkstra) |

Semua kondisi terjangkau; status optimal ditentukan dengan membandingkan
biaya A* terhadap Dijkstra (baseline eksak) pada graf dan kondisi yang sama —
delapan baris di atas semuanya `ya (A* = Dijkstra)`. Waktu berlaku untuk mesin,
versi Python, dan pengulangan saat dijalankan (Windows 11, Python 3.14);
angka rute tidak bergantung algoritma maupun mesin.

### 23.4 Analisis perubahan biaya

Rute node dan edge tiap skenario dicetak lengkap oleh skrip. Ringkasannya:

| Skenario | Rute yang dipilih | Biaya | Δ vs normal | Kenaikan |
|---|---|---|---|---|
| 1 Normal | koridor utara (e01, e02, e04–e14, e18) | 10,74 | — | — |
| 2 Penutupan e14 | koridor selatan (e01, e03, e20–e33, e17) | 11,93 | +1,19 menit | +11,08% |
| 3 Gangguan berat utara | koridor selatan (sama dengan skenario 2) | 11,93 | +1,19 menit | +11,08% |
| 4 Lonjakan bobot 5x | koridor selatan (sama dengan skenario 2) | 11,93 | +1,19 menit | +11,08% |

Temuan:

- Penutupan `e14` menaikkan biaya **+1,19 menit (+11,08%)** — identik dengan
  angka rute alternatif tercepat bagian 11, karena keduanya hitungan yang sama.
- Skenario 3 (tiga ruas tertutup) **tetap punya rute** melalui koridor
  selatan; karena rute terbaik sudah menghindari `e12`/`e13`/`e14` sejak
  skenario 2, biayanya tidak naik lagi dibanding skenario 2. Penutupan ketiga
  ruas hanya memperkecil himpunan edge (35 vs 37), bukan memutus keterjangkauan.
- Skenario 4 (bobot 5x) juga menghasilkan 11,93 menit: biaya rute utara
  menjadi 5,27 x 5 = 26,35 menit untuk tiga ruasnya saja, jadi algoritma
  **memilih koridor lain** — jalur selatan yang sama, tanpa `e12`/`e13`/`e14`
  pada rutenya (diuji `test_lonjakan_bobot_memindahkan_ke_koridor_lain`).
- Ketiga gangguan berat pada pasangan utama berakhir pada rute dan biaya yang
  sama; perbedaan antar skenario tampak pada **jumlah node dieksplorasi** dan
  pada pasangan node lain (bagian 23.6).

### 23.5 Analisis node dieksplorasi dan waktu

- Dijkstra: 32 (normal) → 32 (e14) → 30 (gangguan berat) — eksplorasi
  **menurun** saat edge ditutup karena himpunan node yang terjangkau berkurang,
  bukan karena pencariannya lebih efisien.
- A\*: 27 (normal) → 30 (e14) → 27 (gangguan berat) — A\* mengeksplorasi
  lebih sedikit dari Dijkstra pada **semua** skenario (selisih 2–5 node), tetapi
  **waktunya tetap sekitar 2x lebih lambat** (≈46–50 µs vs ≈20–25 µs).
- Node dieksplorasi lebih sedikit **tidak otomatis** berarti waktu lebih
  cepat: pada graf 36 node, biaya heuristik (haversine + cache + kunci antrian)
  lebih besar dari penghematan pop-nya. Fakta ini konsisten dengan bagian 19.

### 23.6 Benchmark multi-pasangan node

Enam pasangan representatif — pos damkar utama, tiga pos damkar tambahan,
simpang koridor tengah (`simpang_pandanaran_kyaisaleh`, node tengah rute
awal), dan simpang Panjaitan-Haryono, semuanya menuju Pasar Johar — diukur
pada keempat kondisi di atas (24 kombinasi x 2 algoritma). Seluruh ID node
divalidasi terhadap dataset sebelum diukur. Hasil aktual (2000 pengulangan):

- **Biaya A\* = Dijkstra pada 24/24 kombinasi** — termasuk seluruh kondisi
  gangguan; tidak ada satu pun pasangan yang tidak terjangkau.
- **Node dieksplorasi A\* lebih sedikit pada 24/24 kombinasi** (contoh pada
  kondisi normal: simpang Panjaitan-Haryono 11 vs 4, simpang koridor tengah
  27 vs 8, pos damkar utama 32 vs 27).
- **Rata-rata waktu A* lebih cepat pada 0/24 kombinasi** — A* lebih lambat
  pada semua pasangan, konsisten dengan temuan bagian 19.
- Biaya naik pada **6/6 pasangan** untuk ketiga kondisi gangguan; kenaikan
  rata-rata 23,35% (penutupan `e14`) dan 39,62% (gangguan berat maupun bobot
  5x), dengan rentang 4,10%–130,04% tergantung seberapa bergantung pasangan
  tersebut pada koridor utara.

Tabel lengkap per kombinasi (biaya, eksplorasi, rata-rata/min/maks waktu)
dicetak oleh `python tools/eksperimen_dinamis.py --hanya pasangan`.

### 23.7 Kesimpulan matematis

1. **Optimalitas terjaga pada semua kondisi**: pada 4 skenario utama dan
   24 kombinasi pasangan, biaya A* selalu sama dengan Dijkstra pada graf dan
   kondisi yang sama — sesuai jaminan admissibility + konsistensi heuristik
   (bagian 4 dan 19). Kasus tujuan tidak terjangkau (diuji dengan menutup
   seluruh edge menuju tujuan) dilaporkan sebagai `tujuan tidak terjangkau`,
   bukan sebagai rute optimal.
2. **Gangguan berat tidak memutus jaringan pada skenario ini**: penutupan
   `e12`+`e13`+`e14` masih menyisakan koridor selatan; tujuan tetap
   terjangkau dengan biaya yang sama dengan penutupan `e14` saja.
3. **Kenaikan bobot mengubah pilihan koridor, bukan hanya biaya**: dengan
   pengali 5x, tiga ruas utara menjadi terlalu mahal dan rute terbaik berpindah
   ke jalur selatan — perpilihan yang sama dengan kasus penutupan.
4. **Efisiensi eksplorasi ≠ kecepatan waktu**: A* selalu mengeksplorasi lebih
   sedikit node tetapi selalu lebih lambat pada graf kecil ini; kesimpulannya
   terbatas pada ukuran graf proyek (36 node) dan tidak boleh digeneralisasi
   menjadi "A* selalu lebih cepat" atau "A* selalu lebih lambat".
5. **Reproduksibilitas**: seluruh angka di bagian ini dihitung ulang dari
   dataset oleh `tools/eksperimen_dinamis.py`, dengan pengulangan dan
   pemanasan yang dapat dikonfigurasi, dan dataset asli diverifikasi tidak
   berubah lewat pengujian hash.

## 24. D* Lite: replanning inkremental (algoritma ketiga)

Bagian ini melaporkan implementasi D* Lite sebagai algoritma ketiga setelah
Dijkstra dan A*, beserta hasil pengukurannya pada kondisi jaringan yang sama
dengan bagian 23. Seluruh angka berasal dari
`python tools/eksperimen_dstar_lite.py --repeats 500 --warmup 50` pada mesin
bagian 19 (Windows 11, Python 3.14); waktu pemuatan YAML (27,6 ms) dihitung
terpisah dari waktu pencarian. Pengujian ada di `tests/test_dstar_lite.py`
(40 pengujian).

### 24.1 Konsep matematis

D* Lite (Koenig dan Likhachev, 2002) adalah incremental heuristic search:
hasil pencarian dipertahankan antar perubahan jaringan dan diperbaiki secara
terarah, bukan dihitung ulang dari nol. D* Lite bukan D* klasik (Stentz,
1994); D* klasik memperbarui informasi dari goal ke belakang dengan
arc-consistency yang berbeda, sedangkan D* Lite memakai heuristic dua node
dan memperbaiki nilai `g`/`rhs` yang lama. Keduanya hanya serupa pada
strategi replanning. Perbedaan tiga algoritma di proyek ini:

| Algoritma | Sifat | Akibat setiap perubahan jaringan |
|---|---|---|
| Dijkstra | full replanning | pencarian baru dari nol pada graf yang sudah berubah |
| A* | full replanning + heuristic | sama, dengan kunci `f = g + h` |
| D* Lite | incremental heuristic search | perbaikan terarah pada state pencarian lama |

State internal D* Lite (`src/pathfinding/dstar_lite.py`):

- `g(s)`: estimasi biaya optimal `s` menuju goal, yaitu hasil pencarian.
- `rhs(s)`: one-step lookahead, minimum `c(s, s') + g(s')` pada arc keluar
  `s`. Node disebut inconsistent bila `g(s) != rhs(s)`.
- `U`: priority queue berisi node inconsistent dengan key dua komponen
  `[min(g, rhs) + h(start, s) + km, min(g, rhs)]`, dibandingkan
  leksikografis (komponen pertama dulu); entri basi dibuang saat pop, dan
  tie-break memakai id node sehingga deterministik.
- `km`: penyesuaian key saat kendaraan berpindah,
  `km = km + h(last_start, start)`. Dengan sifat segitiga heuristic, key lama
  menjadi batas bawah yang aman sehingga `U` tidak perlu dihitung ulang saat
  start bergerak.
- `UpdateVertex`: jika node bukan goal, hitung ulang `rhs` dari arc keluar;
  keluarkan node dari `U`; masukkan kembali hanya bila `g != rhs`.
- `ComputeShortestPath`: selama key teratas `U` lebih kecil dari key start
  ATAU `rhs(start) != g(start)`: pop node, bandingkan key lama dengan key
  baru (bila key lama lebih kecil, masukkan kembali dengan key baru), lalu
  turunkan `g = rhs` bila overconsistent atau buang `g = inf` bila
  underconsistent, dan propagasi ke predecessor. Prosedur ini bukan pemanggilan
  Dijkstra di belakang layar.
- Perubahan biaya edge: semua arc dengan `edge_id` yang bersangkutan diperbarui
  (dua arc untuk edge tidak berarah, satu arc untuk edge terarah), lalu
  `UpdateVertex` dipanggil pada setiap node asal arc yang berubah; propagasi
  lebih jauh diserahkan kepada `ComputeShortestPath`. Penutupan edge
  direpresentasikan sebagai biaya internal `+inf`; edge tidak dihapus dari
  graf dasar dan file YAML tidak dimutasi. `km` tidak berubah saat biaya edge
  berubah (km hanya untuk pergerakan start).

### 24.2 Heuristik dan dasar optimalitas

D* Lite memakai heuristic dua node `h(u, v)` (bukan heuristic A* yang terik
satu goal, karena start berubah-ubah): jarak Haversine antar koordinat dibagi
`v*`, yaitu kecepatan garis-lurus tersirat maksimum dari bobot dan geometri
edge graf dasar (35,543286 km/jam; bukti admissibility dan konsistensi di
`src/pathfinding/heuristic.py`). `v*` dihitung dari graf dasar dan
dipertahankan selama seluruh rangkaian eksperimen.

Konsistensi `h` terhadap biaya arc membutuhkan `c(u, v) >= h(u, v)`, yang
terpenuhi selama biaya arc tidak turun di bawah bobot dasar edge:

- penutupan (`+inf`) aman;
- buka kembali pada 5x bobot dasar aman karena biayanya naik;
- API tetap menerima biaya yang lebih murah dari bobot dasar, dan dalam kasus
  itu heuristic geometris otomatis diturunkan ke heuristic nol disertai
  re-key seluruh `U` (diteguhkan `test_bobot_lebih_murah`); tanpa koordinat
  lengkap atau tanpa `v*` yang terdefinisi, heuristic juga nol.

Status optimal tidak diasumsikan dari kebetulan satu pengujian: setiap hasil
D* Lite dibandingkan terhadap Dijkstra sebagai baseline eksak pada graf dan
kondisi yang sama, mencakup empat kondisi pada rute utama, enam pasangan
node, dan seluruh pasangan node berurutan pada kondisi normal.

### 24.3 Rangkaian perubahan: satu instance per pasangan

Empat tahap berurutan dijalankan pada satu instance D* Lite per pasangan
(state dipertahankan antar tahap); Dijkstra dan A* dihitung ulang dari nol
pada salinan graf per tahap sebagai pembanding full replanning:

1. Normal (graf dasar, baseline).
2. Tutup `e14`.
3. Tambah tutup `e12` dan `e13` (gangguan berat koridor utara).
4. Buka kembali `e12`, `e13`, `e14` pada 5x bobot dasar; edge lain tetap
   bobot dasar.

Tabel rangkaian rute utama (pos damkar utama ke Pasar Johar, 500 pengulangan;
waktu = rata-rata `time.perf_counter_ns()` per trial, fase transisi diukur
dengan tahap sebelumnya di luar timer):

| Tahap | Algoritma | Biaya rute | Node rute | Penelusuran | Queue push/pop | Pembaruan vertex | Waktu rata2 (µs) | Status optimal |
|---|---|---|---|---|---|---|---|---|
| 1 Normal | Dijkstra | 10,74 menit | 15 | 32 dieksplorasi | 37/33 | - | 22,3 | baseline |
| 1 Normal | A* | 10,74 menit | 15 | 27 dieksplorasi | 34/27 | - | 48,3 | ya (= Dijkstra) |
| 1 Normal | D* Lite | 10,74 menit | 15 | 24 diproses | 33/26 | 58 | 164,8 | ya (= Dijkstra) |
| 2 Tutup e14 | Dijkstra | 11,93 menit | 18 | 32 dieksplorasi | 35/33 | - | 21,8 | baseline |
| 2 Tutup e14 | A* | 11,93 menit | 18 | 30 dieksplorasi | 35/31 | - | 49,5 | ya (= Dijkstra) |
| 2 Tutup e14 | D* Lite | 11,93 menit | 18 | 25 diproses | 41/37 | 74 | 163,1 | ya (= Dijkstra) |
| 3 Gangguan berat | Dijkstra | 11,93 menit | 18 | 30 dieksplorasi | 33/30 | - | 19,7 | baseline |
| 3 Gangguan berat | A* | 11,93 menit | 18 | 27 dieksplorasi | 32/27 | - | 48,3 | ya (= Dijkstra) |
| 3 Gangguan berat | D* Lite | 11,93 menit | 18 | 2 diproses | 3/2 | 10 | 45,0 | ya (= Dijkstra) |
| 4 Bobot 5x | Dijkstra | 11,93 menit | 18 | 30 dieksplorasi | 35/30 | - | 21,1 | baseline |
| 4 Bobot 5x | A* | 11,93 menit | 18 | 27 dieksplorasi | 33/27 | - | 45,2 | ya (= Dijkstra) |
| 4 Bobot 5x | D* Lite | 11,93 menit | 18 | 0 diproses | 3/0 | 6 | 39,2 | ya (= Dijkstra) |

Rincian fase D* Lite (rata-rata, µs; kolom inisialisasi hanya tahap 1,
kolom pemberitahuan hanya tahap 2-4):

| Tahap | Inisialisasi planner | Pemberitahuan perubahan (termasuk UpdateVertex) | ComputeShortestPath | Ekstraksi rute |
|---|---|---|---|---|
| 1 Normal | 31,7 | - | 108,9 | 24,3 |
| 2 Tutup e14 | - | 3,4 | 130,2 | 29,5 |
| 3 Gangguan berat | - | 5,2 | 10,3 | 29,5 |
| 4 Bobot 5x | - | 8,4 | 1,1 | 29,7 |

Perubahan biaya dibanding normal pada tabel di atas: tahap 2-4 sama-sama
11,93 menit (+1,19 menit, +11,08% terhadap 10,74), konsisten dengan bagian 23.
Pada tahap 4, `e12`, `e13`, `e14` yang tertutup sejak tahap 2/3 dibuka
kembali dengan5x bobot dasar, sehingga rute tetap memilih koridor selatan.

### 24.4 Benchmark enam pasangan node

Biaya ketiga algoritma identik pada seluruh 24 kombinasi (6 pasangan x 4
kondisi); seluruh baris berstatus "ya (= Dijkstra)" dan tidak ada tujuan yang
tidak terjangkau. Sel biaya (menit):

| Pasangan (menuju Pasar Johar) | Normal | Tutup e14 | Gangguan berat | Bobot 5x |
|---|---|---|---|---|
| Pos damkar utama | 10,74 | 11,93 | 11,93 | 11,93 |
| Pos damkar tambahan barat | 22,09 | 23,46 | 23,46 | 23,46 |
| Pos damkar tambahan utara | 28,99 | 30,18 | 30,18 | 30,18 |
| Pos damkar tambahan Walisongo | 24,11 | 26,45 | 26,94 | 26,94 |
| Simpang koridor tengah | 6,79 | 9,13 | 15,62 | 15,62 |
| Simpang Panjaitan-Haryono | 3,14 | 5,48 | 5,48 | 5,48 |

Jumlah node yang diproses D* Lite pada sel yang sama (metrik "diproses",
bukan "dieksplorasi", lihat catatan metrik di bawah):

| Pasangan | Normal | Tutup e14 | Gangguan berat | Bobot 5x |
|---|---|---|---|---|
| Pos damkar utama | 24 | 25 | 2 | 0 |
| Pos damkar tambahan barat | 34 | 34 | 17 | 1 |
| Pos damkar tambahan utara | 36 | 37 | 19 | 1 |
| Pos damkar tambahan Walisongo | 34 | 34 | 19 | 1 |
| Simpang koridor tengah | 11 | 17 | 20 | 1 |
| Simpang Panjaitan-Haryono | 6 | 7 | 0 | 0 |

Rata-rata waktu seluruh 24 kombinasi: Dijkstra 20,2 µs, A* 41,0 µs,
D* Lite 117,6 µs. Tabel per sel lengkap (termasuk min/maks/median) dicetak
oleh `python tools/eksperimen_dstar_lite.py --hanya pasangan`.

Catatan metrik (jangan disamakan definisinya): Dijkstra dan A*
"dieksplorasi" berarti node yang di-pop dan direlaksasi; D* Lite "diproses"
berarti langkah perbaikan `g`/`rhs` di dalam `ComputeShortestPath`, yang
dapat memproses ulang node yang sudah pernah diperbaiki; "pembaruan vertex"
adalah jumlah panggilan `UpdateVertex`; queue push/pop adalah operasi heap
priority queue masing-masing algoritma.

### 24.5 Pergerakan start (mekanisme km)

Eksperimen khusus (`--hanya gerak`): rute normal dihitung dari pos damkar
utama (10,74 menit), kendaraan disimulasikan berpindah ke node berikutnya
pada rute (`simpang_madukoro_v`), lalu `e14` yang masih berada di sisa
perjalanan ditutup dan replanning dijalankan dari posisi baru. Hasil:

- `km` berubah dari 0,000000 menjadi 0,074866 menit, persis
  `h(last_start, start)` sesuai rumus;
- `g`, `rhs`, dan `U` tidak berubah oleh `move_start` (dibandingkan tepat
  setelah perpindahan); planner tidak diinisialisasi ulang;
- replanning D* Lite menghasilkan 11,80 menit, sama dengan Dijkstra yang
  dihitung dari node posisi baru dengan penutupan `e14` yang sama;
- counters kumulatif planner: vertex_updates=130, queue_pushes=74,
  queue_pops=63, node_diproses=48.

### 24.6 Analisis

1. **D* Lite tidak lebih cepat pada graf proyek ini.** Rata-rata D* Lite
   lebih besar dari Dijkstra pada 24/24 kombinasi (117,6 µs vs 20,2 µs) dan
   pada seluruh tahap rute utama. Penyebabnya overhead incremental pada graf
   36 node: dictionary `g`/`rhs` per node, heap key dua komponen, dan
   ekstraksi DFS lebih mahal daripada penghematan pencarian ulang. Fakta ini
   konsisten dengan temuan bagian 19 bahwa A* pun lebih lambat dari Dijkstra
   pada ukuran graf ini. Karena itu klaim "D* Lite selalu lebih cepat" tidak
   dibuat.
2. **Optimalitas terjaga dan diuji, bukan diasumsikan.** Biaya D* Lite sama
   dengan Dijkstra pada 24/24 kombinasi benchmark, empat kondisi rute utama,
   initial planning, dan seluruh pasangan node berurutan pada kondisi normal
   (diteguhkan `tests/test_dstar_lite.py`); dasar matematisnya konsistensi
   heuristik dua node seperti 24.2.
3. **Pekerjaan yang dapat dipakai ulang memang nyata.** Pada tahap normal,
   `ComputeShortestPath` memproses 24 node untuk menyiapkan `g` seluruh
   graf. Setelah gangguan berat (tahap 3) hanya 2 node yang diproses, dan
   pada kenaikan bobot 5x (tahap 4) nol node diproses karena pilihan rute
   tidak berubah (notifikasi hanya menyentuh key di `U`, loop berhenti tanpa
   memproses node). Total tiga transisi:235 node diproses oleh D* Lite vs
   507 node dieksplorasi Dijkstra, dengan catatan kedua angka berbeda
   definisi sehingga tidak sebanding satu-ke-satu.
4. **Bentuk perubahan menentukan biaya replanning.** Bila penutupan menyentuh
   rute yang sedang dipakai (tahap 2, `e14` ada di rute), perbaikan mendekati
   biaya initial planning (130,2 µs vs 108,9 µs). Bila perubahan berada di
   luar rute terpilih (tahap 3 dan 4), perbaikan jatuh ke 10,3 µs dan 1,1 µs.
   Pemberitahuan perubahan edge sendiri selalu murah (3,4 sampai 8,4 µs).
5. **Kapan D* Lite lebih relevan dari Dijkstra/A*.** Pada perubahan jaringan
   yang sering dan lokal terhadap graf yang besar, atau pada sistem kendaraan
   bergerak yang menuntut latensi rendah antar perbaikan rute; di situ
   penghematan bekerja ulang tumbuh seiring ukuran graf. Pada proyek ini
   (36 node, perubahan kondisi jarang, hasil per rute dihitung sekali),
   Dijkstra tetap baseline yang wajar dan D* Lite dipakai sebagai pembanding
   konseptual serta bukti replanning inkremental.
6. **Reproduksibilitas.** Seluruh angka di bagian ini dihitung ulang oleh
   `tools/eksperimen_dstar_lite.py` dengan pengulangan dan pemanasan yang
   dapat dikonfigurasi; pengujian memverifikasi hash dataset tidak berubah
   setelah eksperimen.

### 24.7 Referensi

Koenig, S., & Likhachev, M. (2002). D* Lite. Proceedings of the Eighteenth
National Conference on Artificial Intelligence (AAAI-02), 476-483.

https://ocs.aaai.org/Library/AAAI/2002/aaai02-072.php
