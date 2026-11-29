"""Heuristik jarak udara (haversine) untuk algoritma A*.

A* hanya menjamin rute optimal bila heuristiknya *admissible* (h(n) tidak
pernah melebihi biaya nyata n -> goal) dan *konsisten* (h(u) <= w(u,v) + h(v)).
Keduanya dibuktikan di bawah untuk pembagi yang dihitung dari bobot AKTUAL
graf dan geometri edge-nya, bukan dari asumsi kecepatan nominal.

Pembagi (v*):

    v* = max over seluruh edge e dari [ haversine(from_e, to_e) * 60 / (w(e) * 1000) ]

yaitu kecepatan garis-lurus (haversine antar koordinat node) tersirat
terbesar dari bobot edge pada graf yang sedang dicari.

Mengapa ini terbukti (bukan empiris satu dataset):

1. Dari definisi v*: untuk SETIAP edge, w(e) >= haversine(from_e, to_e) * 60 / (v* * 1000).
2. h(n) = haversine(n, goal) * 60 / (v* * 1000).
3. Admissibility: untuk sembarang jalur n = v0, v1, ..., vk = goal,
   jumlah bobot jalur >= sum haversine(vi, vi+1) * 60 / (v* * 1000)
   (dari poin 1) >= haversine(n, goal) * 60 / (v* * 1000) = h(n),
   karena jarak lingkaran besar memenuhi sifat segitiga. Karena berlaku untuk
   SEMUA jalur, khususnya jalur terpendek: h(n) <= d*(n, goal).
4. Konsistensi: |h(u) - h(v)| <= haversine(u, v) * 60 / (v* * 1000) <= w(u, v)
   (sifat segitiga untuk suku pertama, poin 1 untuk suku kedua).

Mengapa pembagi TETAP 35 km/jam tidak cukup (temuan audit):

Bobot YAML dibulatkan ke 2 desimal, sehingga kecepatan tersirat beberapa ruas
melebihi 35 km/jam (e10, e11, e13, e19, e21, e23, e29; maksimal 36 pada e21).
Akibatnya h hasil bagi 35 MELANGGAR admissibility pada 10 pasang (goal, node)
dan konsistensi pada 24 edge ketika diuji untuk SEMUA kemungkinan goal pada
graf proyek (pelanggaran terbesar +0,002235 menit), meski untuk goal default
(pasar_johar_relokasi) pelanggarannya nol. Pelanggaran sekecil apa pun
menghapus dasar matematis klaim "biaya rute dijamin sama dengan Dijkstra",
karena A* berhenti begitu goal keluar dari antrian. Karena itu pembagi kini
v* (>= kecepatan tersirat seluruh edge, termasuk efek pembulatan), sehingga
jaminannya berlaku untuk semua goal dan semua kondisi gangguan pada eksperimen
dinamis: penutupan edge hanya memperkecil himpunan edge, dan pengali bobot 5x
hanya menurunkan kecepatan tersirat — keduanya tidak melanggar poin 1.

Sifat kasus:

- Tanpa ``graph``, pembagi v* tidak dapat dihitung dan keamanan heuristik
  tidak dapat dijamin, jadi heuristik identik-nol (selalu aman; A* menyusut
  menjadi Dijkstra).
- Bila ``goal`` tidak punya koordinat (skenario demo berbasis screenshot),
  heuristik identik-nol.
- Bila koordinat tidak mencakup seluruh node graf, bukti poin 3-4 tidak
  lengkap, jadi juga heuristik identik-nol.
- Edge berbobot 0 dengan panjang garis-lurus > 0 membuat v* = inf (ruas bisa
  ditempuh tanpa biaya sehingga h > 0 tidak aman) -> heuristik nol.
- v* dihitung per (graf, peta koordinat) dan di-cache lemah (weak ref) agar
  pengulangan benchmark tidak membayar biaya hitung ulang (sekali hitung
  ±25 mikrodetik pada 38 edge).

Koordinat tidak disimpan pada objek ``Graph`` (graph hanya menyimpan id dan
label); loader mengekstrak ``lat``/``lon`` dari YAML ke
``scenario["coordinates"]``. Heuristik node tanpa koordinat adalah 0.
"""
from __future__ import annotations

import math
import weakref
from typing import Callable, Mapping

from .graph import Graph

EARTH_RADIUS_M = 6_371_000.0
MODEL_MAX_SPEED_KMH = 35.0

Coordinate = tuple[float, float]
Coordinates = Mapping[str, Coordinate]

# graph -> (peta koordinat identik, jumlah edge, v*). Key lemah supaya graf
# yang dibuang ikut terhapus; identitas koordinat + jumlah edge membatalkan
# cache bila graf ditambah edge-nya atau koordinatnya diganti.
_VSTAR_CACHE: "weakref.WeakKeyDictionary[Graph, tuple[object, int, float]]" = (
    weakref.WeakKeyDictionary()
)


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Jarak lingkaran besar antara dua koordinat, dalam meter."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def estimate_minutes(distance_m: float, speed_kmh: float = MODEL_MAX_SPEED_KMH) -> float:
    """Ubah jarak meter menjadi menit estimasi dengan kecepatan tertentu."""
    return distance_m * 60.0 / (speed_kmh * 1000.0)


def max_implied_speed_kmh(graph: Graph, coordinates: Coordinates) -> float:
    """v*: kecepatan garis-lurus tersirat terbesar pada `graph` (km/jam).

    Menghitung haversine antar koordinat kedua ujung tiap edge lalu
    membaginya dengan bobot edge tersebut. Hasilnya adalah pembagi terkecil
    yang memenuhi bukti admissibility/consistency di docstring modul. Di-
    cache per (graf, peta koordinat); berlaku selama jumlah edge dan identitas
    peta koordinat tidak berubah.
    """
    cached = _VSTAR_CACHE.get(graph)
    if cached is not None:
        cached_coordinates, cached_edge_count, value = cached
        if cached_coordinates is coordinates and cached_edge_count == len(graph.edge_ids):
            return value

    cap = 0.0
    for source, target, weight, _road in graph.edge_defs.values():
        if source not in coordinates or target not in coordinates:
            continue
        distance = haversine_m(*coordinates[source], *coordinates[target])
        if weight <= 0:
            if distance > 0:
                # Ruas bisa ditempuh tanpa biaya namun tidak sejajar: hanya
                # h = 0 yang aman untuk seluruh node.
                cap = math.inf
                break
            continue  # bobot 0 dan jarak 0: tidak membatasi pembagi
        implied = distance * 60.0 / (weight * 1000.0)
        if implied > cap:
            cap = implied

    _VSTAR_CACHE[graph] = (coordinates, len(graph.edge_ids), cap)
    return cap


def build_heuristic(
    coordinates: Coordinates, goal: str, graph: Graph | None = None
) -> Callable[[str], float]:
    """Bangun fungsi ``h(node) -> perkiraan sisa biaya (menit)`` menuju goal.

    Dengan ``graph``, pembagi dihitung sebagai v* (``max_implied_speed_kmh``)
    sehingga heuristik terbukti admissible dan konsisten untuk graf tersebut.
    Tanpa ``graph`` keamanan heuristik tidak dapat dijamin, jadi hasilnya
    identik-nol (pemakaian tetap selalu aman tanpa pemeriksaan khusus; A*
    menyusut menjadi Dijkstra). Sama halnya bila goal tanpa koordinat,
    koordinat tidak mencakup seluruh node graf, atau v* tidak terdefinisi
    (nol/inf).
    """
    goal_coord = coordinates.get(goal)
    if graph is None or goal_coord is None:
        return lambda _node_id: 0.0
    if not coordinates or not set(graph.nodes).issubset(coordinates):
        return lambda _node_id: 0.0

    max_speed = max_implied_speed_kmh(graph, coordinates)
    if not math.isfinite(max_speed) or max_speed <= 0:
        return lambda _node_id: 0.0

    goal_lat, goal_lon = goal_coord
    cache: dict[str, float] = {}

    def heuristic(node_id: str) -> float:
        cached = cache.get(node_id)
        if cached is not None:
            return cached
        coordinate = coordinates.get(node_id)
        value = (
            0.0
            if coordinate is None
            else estimate_minutes(
                haversine_m(coordinate[0], coordinate[1], goal_lat, goal_lon), max_speed
            )
        )
        cache[node_id] = value
        return value

    return heuristic
