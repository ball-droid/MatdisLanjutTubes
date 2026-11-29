# Analisis Studi Kasus — Akses Damkar ke Kebakaran Pasar Johar Relokasi

Dokumen ini adalah analisis pengembangan tugas: sumber berita, batas fakta,
rancangan node/edge, dan keputusan jenis graf. Tulisan awalnya disusun pada
tahap pertama pengembangan (saat kode dan dataset belum diubah); kini
disinkronkan dengan kondisi repository terkini — angka terbaru, pengujian,
dan hasil eksperimen dinamis ada di [`README.md`](../README.md) bagian 13,
19, dan 23.

## 1. Peristiwa dan sumber berita

| Hal | Keterangan |
|---|---|
| Peristiwa | Kebakaran di tempat relokasi Pasar Johar, kawasan Masjid Agung Jawa Tengah (MAJT), Semarang |
| Tanggal | Rabu, 2 Februari 2022 (malam) |
| Sumber 1 | Bisnis.com — *Relokasi Pasar Johar Terbakar, Ganjar Minta Pedagang Diprioritaskan* — https://semarang.bisnis.com/read/20220202/535/1496092/relokasi-pasar-johar-terbakar-ganjar-minta-pedagang-diprioritaskan |
| Sumber 2 | ANTARA Jawa Tengah — *Kerumunan warga sulitkan pemadaman kebakaran Pasar Johar relokasi* — https://jateng.antaranews.com/berita/431073/kerumunan-warga-sulitkan-pemadaman-kebakaran-pasar-johar-relokasi |

Kedua artikel dibaca langsung saat penyusunan dokumen ini (bukan kutipan
ulang dari file lain).

## 2. Fakta yang dipakai dari berita

Dikutip atau diparafrase dari dua sumber di atas:

- Kebakaran melanda tempat relokasi Pasar Johar di kawasan MAJT pada Rabu
  (2/2/2022) malam; api membakar kios di **blok F** (Bisnis.com: "puluhan kios
  yang ada di blok F"; ANTARA: titik api pada bagian **F1 sampai F9** hingga
  pukul 21.30 WIB).
- **Kerumunan warga** yang menonton membuat jalanan macet, termasuk
  **akses jalan menuju Pasar Johar Relokasi**, sehingga pemadaman menyulitkan
  petugas dan akses kendaraan damkar terganggu (dua-duanya menyebut hal ini).
- Petugas **Dinas Pemadam Kebakaran Kota Semarang** bersama sukarelawan
  berteriak meminta warga tidak memadati jalan yang menjadi akses kendaraan
  damkar menuju titik kebakaran (ANTARA).
- Ganjar Pranowo menegur warga yang menutup akses jalan:
  *"Minggir mas, ini buat jalan pemadam kebakaran … ayo semua minggir"*
  (kedua sumber).
- Ganjar menyatakan pemadam kebakaran sudah dikerahkan bersama kepolisian
  (Bisnis.com). **Jumlah unit dan jumlah petugas tidak disebutkan.**

## 3. Batas fakta: apa yang TIDAK tersedia dalam sumber berita

Hal-hal berikut **tidak tersedia dalam sumber berita** dan karena itu tidak
boleh ditulis sebagai fakta maupun diam-diam dimasukkan ke dataset:

- jumlah unit mobil pemadam yang dikerahkan;
- jumlah petugas / personel;
- waktu kedatangan mobil pertama ke lokasi;
- waktu pemadaman selesai (selain fakta api masih menyala pukul 21.30 WIB);
- kapasitas air, jumlah hidran, kondisi pompa, isi hydrant box, selang, nozzle;
- lebar jalan, kapasitas lalu lintas, sinyal lampu lalu lintas;
- koordinat GPS titik pos pemadam, titik kebakaran, dan persimpangan;
- nama ruas jalan yang macet (berita hanya mengatakan "akses jalan menuju
  pasar"), waktu tempuh per ruas, dan aturan satu arah yang berlaku saat itu;
- penyebab kebakaran.

**Yang berasal dari peta/screenshot, bukan berita:** titik awal (Pos Pemadam
Barito / Dinas Pemadam Kebakaran Kota Semarang di Jl. Madukoro III), titik
tujuan (akses Pasar Johar), urutan ruas jalan, serta angka durasi rute. Berita
hanya mendukung fakta bahwa **kerumunan menghambat akses** — itu dasar event
penutupan ruas dalam simulasi.

## 4. Rancangan node dan edge

### 4.1 Node (vertex)

Node = titik jaringan yang dilalui, menjadi titik keputusan, atau titik tujuan
perjalanan damkar. Node **bukan** atribut fasilitas (kapasitas air, pompa,
selang, durasi pemadaman, spesifikasi kendaraan) dan bukan daftar fasilitas
pemadam.

Skenario default `data/pasar_johar_damkar.yaml` (31 simpang asli; kini 36
node — 3 kantor damkar tambahan, 1 rumah sakit, 1 kantor polisi kedua,
lihat bagian 8) memakai pola peran:

| Peran | Contoh node |
|---|---|
| Titik keberangkatan | `pos_damkar_madukoro` — Dinas Pemadam Kebakaran Kota Semarang, Jl. Madukoro III |
| Koridor keluar | `simpang_madukoro_v`, `simpang_madukoro_cokrokembang` |
| Persimpangan penghubung koridor | `simpang_cokrokembang_sudirman`, `simpang_sudirman_soegiyopranoto`, `simpang_panjaitan_haryono` |
| Persimpangan pendekat pasar | `simpang_kartini_barito`, `simpang_barito_tirtoyoso`, `simpang_kanalsari_tirtoyoso` |
| Titik akses yang terhambat | `simpang_kartini_barito` → ruas `e14` (Jl. Barito) ditutup kerumunan |
| Jalur alternatif sisi selatan | `simpang_indraprasta_tendean` … `simpang_bugangan_kanalsari` |
| Titik tujuan | `pasar_johar_relokasi` — akses Relokasi Pasar Johar |

Node disimpan dengan `id`, `label`, plus `lat`, `lon`, `osm_node` sebagai jejak
peta. Node skenario lama `data/pasar_johar_demo.yaml` (10 node, berbasis
screenshot) memakai nama deskriptif karena lokasinya belum terverifikasi.

### 4.2 Edge (sisi)

Edge = ruas jalan yang menghubungkan dua node dan dapat dilalui damkar, dengan
field: `id` unik, `from`, `to`, `weight`, `road` (nama ruas), dan opsional
`distance_m`. Skema kontrak untuk anggota tim lain (node `id`+`label`, edge
`id`+`from`+`to`+`weight`+opsional `road`/`directed`) **tidak diubah**.

### 4.3 Bobot

- Satuan tunggal: **menit estimasi** untuk seluruh skenario.
- Skenario damkar: `weight = distance_m / (kecepatan model) × 60`, kecepatan
  model 35 km/jam (jalan utama), 30 (sekunder), 20 (permukiman).
- Skenario demo: bobot dibagi agar total rute sejalan dengan label 9 menit dan
  10 menit pada screenshot.
- Angka ini **bukan** pengukuran lalu lintas aktual, bukan waktu tempuh pada
  2 Februari 2022, dan tidak boleh dilaporkan sebagai hasil pengukuran.
- Jarak (`distance_m`) dan waktu (menit) **tidak dicampur** dalam satu
  perhitungan shortest path; `distance_m` hanya disimpan sebagai referensi.

## 5. Keputusan jenis graf: TIDAK BERARAH (dua arah), dengan keterbatasan terdokumentasi

Prompt bagian C.4 menuntut keputusan yang mempertimbangkan aturan lalu lintas
dan melarang asumsi "semua jalan dua arah" tanpa verifikasi. Karena itu aturan
satu arah **diverifikasi sungguhan** terhadap OpenStreetMap memakai
`tools/validasi_peta.py` (Overpass API, ekstraksi 2026-11-10):

| Pemeriksaan | Hasil |
|---|---|
| Node ada di OSM + koordinat cocok | **31/31 node** |
| Nama ruas edge cocok dengan nama jalan OSM | **28/28 nama ruas** |
| Edge yang berada di ruas benar-benar dua arah | **14/33** |
| Edge di ruas satu arah, searah dengan orientasi penyimpanan `from`→`to` | **11/33** (e11, e12, e13, e19, e21, e22, e23, e24, e26, e28, e30) |
| Edge di ruas satu arah, **berlawanan** dengan orientasi penyimpanan | **6/33** (e05, e06, e07, e08, e27, e29) |
| Campuran antar segmen (perlu cek manual) | **2/33** (e20, e25) |

Jadi asumsi "semua jalan dua arah" memang **tidak benar**. Namun penerapan
lurus aturan satu arah ke graf tersederhanakan ini diuji lebih dulu lewat
`tools/eksperimen_arah.py` dan hasilnya:

> Dengan 19 edge diarahkan mengikuti OSM, **tidak ada rute sama sekali** dari
> `pos_damkar_madukoro` ke `pasar_johar_relokasi` — baik rute awal maupun
> rute alternatif. Penyebabnya: kedua koridor putus pada choke point
`e08` (Jl. Pandanaran) dan `e27` (Jl. Gang Warung–Pekojan) yang di OSM
berlaku satu arah, sementara graf 31-node ini tidak memuat simpang-simpang
pemutar yang diperlukan untuk memutar balik secara legal.

**Keputusan:** graf tetap dimodelkan **tidak berarah (dua arah)** sebagai
penyederhanaan yang **ditandai eksplisit**, bukan sebagai klaim bahwa jalan
tersebut dua arah. Alasan:

1. Menerapkan aturan satu arah apa adanya membuat jaringan **putus**, sehingga
   skenario rute damkar tidak dapat dijalankan sama sekali.
2. Data OSM yang dipakai adalah kondisi **2026-11-10**, bukan aturan lalu lintas
   pada 2 Februari 2022; berita tidak menyebut arah lalu lintas apa pun.
3. Perbaikan yang benar memerlukan jaringan tingkat persimpangan yang jauh
   lebih lengkap (semua simpang pemutar) plus verifikasi peta/observasi —
   yang tercatat sebagai pekerjaan verifikasi, bukan sesuatu yang boleh
   dikarang.

Loader (`src/pathfinding/io.py`) **sudah mendukung** `directed: true` per edge,
sehingga koreksi arah dapat diterapkan per ruas tanpa mengubah kontrak kode
setelah verifikasi selesai. Pilihan ini didokumentasikan di sini sesuai
tuntutan bagian C.4: keputusannya dijelaskan, bukan dianggap remeh.

## 6. Lokasi, validasi, dan apa yang masih perlu diverifikasi

Terverifikasi (dapat diulang dengan `python tools/validasi_peta.py`):

- Seluruh `osm_node` dan koordinat pada skenario damkar cocok dengan OSM.
- Seluruh nama ruas pada edge cocok dengan nama jalan di OSM.

Belum terverifikasi / perlu pemeriksaan manual (Google Maps, peta resmi, atau
observasi lapangan):

- aturan satu arah per segmen yang berlaku pada 2 Februari 2022;
- apakah 31 simpang sudah mewakili seluruh simpang yang diperlukan damkar
  (termasuk simpang pemutar untuk jalan satu arah);
- posisi persimpangan persis untuk laporan final (koordinat sudah ada, tapi
  belum dicek satu per satu pada peta resmi);
- nama "Jl. Pelabuhan Ratu" pada skenario demo (anotasi screenshot, resolusi
  terbatas);
- topologi dan pembagian bobot skenario demo (10 node) yang masih model
  demonstrasi berbasis screenshot.

Graf ini **bukan** representasi GIS presisi dan tidak boleh dipresentasikan
sebagai hasil survei lapangan.

## 7. Tahapan pengembangan (rencana awal, kini seluruhnya terjalankan)

Pengembangan rencananya dilakukan bertahap, tiap tahap di-commit terpisah
sesuai prompt. Seluruh tahapan di bawah sudah berjalan pada repository ini
(lihat `git log`); daftar ini dipertahankan sebagai catatan rancangan awal:

1. `docs:` analisis studi kasus — dokumen ini, plus alat validasi.
2. `data:` penyesuaian node/edge dataset (catatan sumber, kelas jalan, status akses).
3. `feat:` validasi struktur graf (duplikasi ID, bobot, referensi node, start/goal).
4. `feat:` algoritma dan skenario rute (rincian edge per rute, skenario tanpa alternatif).
5. `feat:` penyempurnaan tampilan simulasi (daftar node/edge, sumber berita).
6. `test:` + `docs:` pengujian dan dokumentasi akhir.

## 8. Pengembangan fasilitas node (tambahan, 2026-11-12)

Bagian 4.1 menyebut node bukan wadah fasilitas. Pengembangan terbaru
membuka pengecualian yang **sama-sama terdokumentasi**: node kini boleh
memuat *fasilitas lokasi* — hydrant (sumber air isi ulang), identitas kantor
polisi, dan kantor damkar (armada/personel untuk logistik) — tanpa mengubah
sifat node sebagai titik jaringan. Rincian lengkap ada di README bagian 20;
ringkasannya:

- Pemeriksaan peta dengan `tools/validasi_fasilitas.py` (Overpass/Nominatim/
  OSRM, ekstraksi 2026-11-12) di area sekitar Pasar Johar menemukan 15 hydrant,
  15 kantor polisi, dan 3 kantor damkar tambahan dalam radius 5 km.
- Aturan model: hydrant di setiap node kecuali node kantor polisi. Dua node
  memenuhi syarat kantor polisi: `simpang_cipto_bugangan` (32 m dari Polsek
  Semarang Timur, Jl. Dr. Cipto no 66) dan `polisi_polda_jateng` (BIDHUMAS
  Polda Jateng, ditambahkan pada pengembangan lanjutan di bawah) — kedua
  node inilah satu-satunya node tanpa hydrant.
- Satu hydrant benar-benar ada di dekat node: Hydrant BCA (251 m dari
  `simpang_depok_wahidhasyim`). Sisanya hydrant asumsi model dengan jejak
  jarak ke hydrant OSM terdekat, supaya mudah ditinjau, bukan dikoreksi
  diam-diam — sama seperti keputusan bobot pada bagian 4.3.
- Tiga kantor pemadam tambahan (OSM way 1338307869, 740895779, 564500892)
  menjadi node logistik; jumlah mobil/personel adalah asumsi model karena
  tidak tersedia di berita maupun OSM. Ketiganya tidak menggantung: tiap
  kantor dilewati oleh rutenya sendiri ke pasar (22,09 / 24,11 / 28,99 menit,
  layer ungu pada peta README bagian 21), jadi seluruh node tambahan benar-
  benar dilalui damkar.
- Jumlah node/edge skenario menjadi 36/38; rute awal tetap 10,74 menit dan
  rute alternatif tercepat tetap 11,93 menit (lihat pengembangan lanjutan
  di bawah).
- Pengembangan lanjutan: skenario bertambah node rumah sakit (RSUP Dr. Kariadi,
  emergency=yes) dan kantor polisi kedua (BIDHUMAS Polda Jateng), lalu blok
  `alternatives` menghasilkan **tiga rute berbeda untuk tiga unit damkar**:
  koridor selatan kawalan polisi (11,93), via IGD rumah sakit untuk bantuan
  ambulance (20,46), dan kawalan Polda dengan akses Tirtoyoso XI (18,29).
  Gabungan seluruh rute menjangkau 36/36 node (README bagian 22); graf kini
  36 node / 38 edge.

## 9. Eksperimen dinamis (pengembangan terbaru)

Pengembangan terbaru menguji respons jaringan terhadap empat kondisi:
normal (baseline), penutupan `e14`, gangguan berat koridor utara
(`e12`+`e13`+`e14` tertutup), dan lonjakan bobot 5x pada ketiga ruas yang
sama. Seluruh kondisi diterapkan pada salinan graf terisolasi sehingga file
dataset tidak berubah; Dijkstra dan A* selalu dijalankan pada graf yang
persis sama, dan status optimal ditentukan dengan membandingkan biaya A*
terhadap Dijkstra sebagai baseline eksak.

Ringkasan hasil pada rute pos damkar utama → Pasar Johar: biaya normal
10,74 menit; ketiga kondisi gangguan menghasilkan 11,93 menit (+1,19 menit,
+11,08%) melalui koridor selatan — termasuk skenario bobot 5x, di mana
algoritma memilih koridor lain karena rute utara menjadi terlalu mahal.
A* menghasilkan biaya yang sama dengan Dijkstra pada seluruh skenario dan
pada 24 kombinasi benchmark 6 pasangan node x 4 kondisi, mengeksplorasi
lebih sedikit node pada semua kombinasi, tetapi tetap lebih lambat secara
rata-rata pada graf kecil ini. Kasus tujuan tidak terjangkau (dihitung dengan
menutup seluruh edge menuju tujuan) dilaporkan sebagai tidak terjangkau,
bukan rute optimal.

Rincian definisi skenario, tabel hasil aktual, analisis biaya dan eksplorasi,
benchmark multi-pasangan, serta kesimpulan matematis ada di README bagian 23;
alatnya `tools/eksperimen_dinamis.py` dan pengujian untuknya di
`tests/test_eksperimen_dinamis.py`.

## 10. D* Lite: algoritma ketiga dan replanning inkremental

Pengembangan terbaru menambahkan D* Lite (Koenig dan Likhachev, AAAI-02,
hlm. 476-483) sebagai algoritma ketiga setelah Dijkstra dan A*. D* Lite
bukan D* klasik (Stentz, 1994); ia adalah incremental heuristic search yang
mempertahankan state pencarian (`g`, `rhs`, priority queue `U` dengan key dua
komponen, dan `km` untuk pergerakan start) lalu memperbaikinya setelah biaya
edge berubah, alih-alih menghitung ulang dari nol seperti Dijkstra dan A*.
Implementasi ada di `src/pathfinding/dstar_lite.py`; penutupan edge
direpresentasikan sebagai biaya `+inf` pada semua arc yang bersangkutan, tanpa
menghapus edge dari graf dasar atau mengubah file dataset.

Heuristic memakai jarak Haversine dua node yang dibagi `v*` (kecepatan
tersirat maksimum dari bobot dan geometri edge graf dasar, 35,543286 km/jam).
`v*` dihitung dari graf dasar dan dipertahankan selama rangkaian eksperimen.
Konsistensinya terhadap biaya arc bergantung pada biaya arc tidak turun di
bawah bobot dasar; penutupan (`+inf`) dan buka kembali pada 5x bobot dasar
aman, sedangkan penurunan di bawah bobot dasar membuat heuristic otomatis
diturunkan ke heuristic nol disertai re-key antrean (diteguhkan pengujian).

Hasil pengukuran (`tools/eksperimen_dstar_lite.py`, 500 pengulangan):

- Biaya D* Lite = Dijkstra pada 24/24 kombinasi benchmark 6 pasangan x
  4 kondisi, pada empat kondisi rute utama, dan pada initial planning.
- Satu instance per pasangan menapaki empat tahap berurutan (normal, tutup
  `e14`, tambah tutup `e12`+`e13`, buka kembali ketiganya pada 5x). Rute
  utama tetap 10,74 menit normal dan 11,93 menit pada ketiga tahap gangguan,
  identik dengan hasil Dijkstra/A*.
- Pekerjaan yang dipakai ulang terlihat pada jumlah node yang diproses:
  tahap normal memproses 24 node, tahap gangguan berat hanya 2, dan tahap
  kenaikan bobot 5x nol node (pilihan rute tidak berubah). Total tiga
  transisi: 235 node diproses D* Lite versus 507 node dieksplorasi Dijkstra,
  dengan catatan kedua metrik berbeda definisi.
- Waktu rata-rata seluruh kombinasi: Dijkstra 20,2 µs, A* 41,0 µs, D* Lite
  117,6 µs. D* Lite tidak lebih cepat pada graf 36 node ini; keunggulannya
  adalah sifat replanning-nya, bukan waktu pada ukuran graf proyek.
- Eksperimen pergerakan start: setelah kendaraan berpindah satu node pada
  rute, `km` bertambah tepat sebesar `h(last_start, start)`, state `g`,
  `rhs`, dan `U` dipertahankan, dan replanning dari posisi baru (dengan `e14`
  ditutup) menghasilkan 11,80 menit, sama dengan Dijkstra dari posisi
  tersebut.

Rincian konsep matematis, tabel rangkaian per tahap, rincian fase
(inisialisasi, pemberitahuan perubahan, `ComputeShortestPath`, ekstraksi),
tabel enam pasangan, analisis, dan referensi paper ada di README bagian 24;
pengujian ada di `tests/test_dstar_lite.py` (40 pengujian, seluruh suite
berjumlah 151 pengujian).
