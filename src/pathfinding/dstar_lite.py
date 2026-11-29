"""D* Lite: incremental heuristic search pada graf berbobot non-negatif.

Implementasi mengikuti Koenig & Likhachev (2002), "D* Lite", Proceedings of
AAAI-02, hlm. 476-483. D* Lite BUKAN D* klasik (Stentz 1994): D* klasik
bekerja dari goal ke belakang dengan pembaruan arus-arus (arc consistency)
yang berbeda, sedangkan D* Lite adalah incremental *heuristic search* yang
memakai heuristik dua node dan memperbaiki informasi pencarian lama.
Keduanya hanya serupa pada strategi replanning-nya.

Perbedaan dengan algoritma yang sudah ada di paket ini:

- Dijkstra dan A* adalah full replanning: setiap kali graf berubah, pencarian
  dijalankan ulang dari nol pada graf baru.
- D* Lite mempertahankan informasi pencarian antar perubahan:
  * ``g(s)``  - estimasi biaya optimal s -> goal (nilai hasil pencarian).
  * ``rhs(s)`` - one-step lookahead: min over arc keluar s dari
    ``c(s, s') + g(s')`` (rhs = "one-step lookahead value", kertas §2).
  * ``km``    - penyesuaian key saat start bergerak:
    ``km = km + h(s_last, s_start)`` (kertas §3, Langkah 7).
  * ``U``     - priority queue berisi node *inconsistent* (``g != rhs``)
    dengan key dua komponen (kertas §2, CalculateKey):

        Key(s) = [ min(g(s), rhs(s)) + h(s_start, s) + km ,
                   min(g(s), rhs(s)) ]

    dibandingkan leksikografis (komponen pertama dulu, lalu kedua).

Prosedur inti (kertas §2-§3):

- ``update_vertex(s)`` (UpdateVertex): jika ``s != goal`` hitung ulang
  ``rhs(s)`` dari arc keluarnya; keluarkan ``s`` dari U; masukkan kembali
  hanya bila ``g(s) != rhs(s)``.
- ``compute_shortest_path`` (ComputeShortestPath): selama key teratas U
  lebih kecil dari key start ATAU ``rhs(start) != g(start)``: pop node u;
  bila key lama < key baru, masukkan kembali dengan key baru; bila
  ``g(u) > rhs(u)`` turunkan ``g(u) = rhs(u)`` dan perbarui predecessor;
  selainnya naikkan ``g(u) = inf`` lalu perbarui predecessor dan u sendiri.
  Ini bukan Dijkstra yang dipanggil di belakang layar: tidak ada pencarian
  ulang penuh, hanya perbaikan terarah dari perubahan biaya.

Perubahan biaya edge (kertas §3, ProcessEdgeCostChanges):

- ``update_edge_cost`` mencari SEMUA arc dengan ``edge_id`` tersebut. Pada
  edge tidak berarah ada dua arc (dua arah) dan keduanya diperbarui; pada
  edge terarah hanya arc yang memang ada. Setiap arc yang berubah memicu
  ``update_vertex`` pada node asalnya; propagasi lebih jauh diserahkan kepada
  ``compute_shortest_path``.
- ``close_edge`` = mengubah biaya internal arc menjadi ``+inf`` (ruas tetap
  ada di graf dasar; graf dasar dan YAML tidak pernah dimutasi).
- ``km`` TIDAK berubah saat biaya edge berubah (km hanya mengompensasi
  pergerakan start; lihat kertas §3).

Ekstraksi rute (``get_path``) berjalan maju dari start menyusul langkah
argmin ``c(s, s') + g(s')`` (aturan gerak robot pada kertas §3) dengan
DFS + himpunan ``visited`` sebagai penjaga siklus: setiap node paling banyak
sekali dimasukkan, sehingga ekstraksi selalu berakhir (tidak pernah loop
tak hingga) walau graf memuat siklus biaya-nol. Total biaya jalur hasil
ekstraksi diverifikasi terhadap ``g(start)``; ketidakcocokan dinaikkan sebagai
``RuntimeError`` (kegagalan internal yang harus terdengar, bukan rute salah).

Heuristik dua node ``h(u, v)`` (bukan heuristik A* yang terikat satu goal,
karena start D* Lite berubah-ubah):

- Default: haversine antar koordinat dibagi ``v*`` (kecepatan garis-lurus
  tersirat maksimum dari bobot GRAF DASAR; lihat ``heuristic.py`` untuk
  bukti admissibility + konsistensi). Konsistensi ``h`` terhadap biaya arc
  membutuhkan ``c(u, v) >= bobot dasar edge``; itulah sebabnya bila
  ``update_edge_cost`` menerima biaya finite LEBIH RENDAH dari bobot dasar,
  heuristic geometris diturunkan ke heuristic nol dan seluruh key di U
  dihitung ulang (re-key). Kebijakan ini membuat jaminan konsistensi tetap
  berlaku tanpa asumsi tersembunyi; heuristic kustom yang diberikan pemanggil
  tidak disentuh (keamanannya tanggung jawab pemanggil).
- Tanpa koordinat, koordinat tidak lengkap, atau ``v*`` tak terdefinisi
  (nol/inf): heuristic nol (selalu aman; D* Lite menyusut menjadi
  replanning murni berbasis ``g``).
- Heuristik dihitung dari graf dasar pada saat konstruksi dan dipertahankan
  selama rangkaian eksperimen; seluruh perubahan skenario (penutupan = +inf,
  kenaikan 5x) tidak pernah menurunkan biaya arc di bawah bobot dasar,
  sehingga konsistensinya tetap terbukti.

Kontrak penggunaan:

- Urutan wajib setelah perubahan: ``update_edge_cost`` / ``close_edge`` /
  ``move_start`` -> ``compute_shortest_path()`` -> ``get_path()``.
  ``get_path()`` mengeksekusi ``compute_shortest_path`` sendiri bila masih
  ``_dirty``, jadi hasilnya tidak pernah basi.
- Graf dasar TIDAK dimutasi; seluruh biaya hidup di ``edge_costs`` internal.
- ``counters`` mencatat ``vertex_updates``, ``queue_pushes``, ``queue_pops``
  (operasi heap U termasuk entri basi), dan ``node_diproses`` (langkah
  UpdateVertex-rekursif pada ComputeShortestPath). Metrik ini BERBEDA
  definisi dengan ``expanded`` Dijkstra/A* (lihat dokumen eksperimen).
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Callable, Iterator, Mapping

from .dijkstra import PathResult, validate_search_inputs
from .graph import Graph
from .heuristic import estimate_minutes, haversine_m, max_implied_speed_kmh

Coordinate = tuple[float, float]
Key = tuple[float, float]

# Toleransi kesetaraan float untuk langkah argmin dan verifikasi ekstraksi
# (biaya proyek berorde menit; akumulasi float jauh di bawah 1e-9).
_EPS = 1e-9
# Pengaman loop ComputeShortestPath: graf proyek punya puluhan node sehingga
# angka ini jauh di luar jangkauan pemakaian wajar; tujuannya mengubah
# potensi infinite loop menjadi error yang terdengar.
_MAX_COMPUTE_ITERATIONS = 1_000_000


def _validate_new_cost(edge_id: str, value: object) -> float:
    """Validasi biaya baru arc: finite non-negatif atau +inf (tertutup)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(
            f"Biaya baru edge {edge_id!r} harus angka, diterima: {value!r}."
        )
    cost = float(value)
    if math.isnan(cost):
        raise ValueError(f"Biaya baru edge {edge_id!r} tidak boleh NaN.")
    if cost == -math.inf:
        raise ValueError(
            f"Biaya baru edge {edge_id!r} tidak boleh -inf; "
            "gunakan +inf untuk menutup edge."
        )
    if cost < 0:
        raise ValueError(
            f"Biaya baru edge {edge_id!r} harus non-negatif, diterima: {value!r}."
        )
    return cost


class DStarLite:
    """Planner D* Lite untuk satu pasangan (start, goal) pada sebuah graf.

    Parameters
    ----------
    graph:
        Graf dasar (``Graph``). Tidak dimutasi oleh planner; biaya hidup
        disimpan terpisah di ``edge_costs``.
    start, goal:
        Posisi kendaraan saat ini dan tujuan tetap.
    coordinates:
        ``node -> (lat, lon)`` untuk heuristic geometris; opsional.
    heuristic:
        Override heuristic dua node ``h(u, v) -> float``. Bila diberikan,
        planner menganggap konsistensi heuristic menjadi tanggung jawab
        pemanggil dan tidak menurunkannya secara otomatis pada penurunan
        biaya di bawah bobot dasar.

    Atribut publik utama: ``g``, ``rhs``, ``km``, ``U`` (node -> key,
    keadaan resmi priority queue), ``start``, ``goal``, ``last_start``,
    ``successors``, ``predecessors``, ``edge_costs``, ``heuristic_mode``,
    ``counters``.
    """

    def __init__(
        self,
        graph: Graph,
        start: str,
        goal: str,
        coordinates: Mapping[str, Coordinate] | None = None,
        heuristic: Callable[[str, str], float] | None = None,
    ) -> None:
        validate_search_inputs(graph, start, goal)
        self.graph = graph
        self.start = start
        self.goal = goal
        self.last_start = start
        self.km = 0.0

        # Indeks arc dibangun dari adjacency AKTUAL graf: edge tidak berarah
        # menyumbang dua arc (dua arah), edge terarah hanya satu arc, sehingga
        # tidak ada asumsi bahwa semua edge selalu dua arah.
        self.successors: dict[str, list[tuple[str, str]]] = {
            node: [] for node in graph.nodes
        }
        self.predecessors: dict[str, list[tuple[str, str]]] = {
            node: [] for node in graph.nodes
        }
        self.edge_costs: dict[tuple[str, str, str], float] = {}
        self._arcs_by_edge: dict[str, list[tuple[str, str]]] = {}
        for source in graph.nodes:
            for edge in graph.adjacency[source]:
                self.successors[source].append((edge.target, edge.edge_id))
                self.predecessors[edge.target].append((source, edge.edge_id))
                self.edge_costs[(source, edge.target, edge.edge_id)] = float(
                    edge.weight
                )
                self._arcs_by_edge.setdefault(edge.edge_id, []).append(
                    (source, edge.target)
                )
        # Bobot dasar per edge_id (dari definisi edge graf) untuk validasi
        # penurunan biaya di bawah bobot dasar.
        self.base_weights: dict[str, float] = {
            edge_id: definition[2] for edge_id, definition in graph.edge_defs.items()
        }

        # Inisialisasi sesuai kertas §2: g = rhs = inf, rhs(goal) = 0,
        # goal masuk U, km = 0.
        self.g: dict[str, float] = {node: math.inf for node in graph.nodes}
        self.rhs: dict[str, float] = {node: math.inf for node in graph.nodes}
        self.rhs[goal] = 0.0
        self.U: dict[str, Key] = {}
        self._heap: list[tuple[Key, str]] = []

        if heuristic is not None:
            self.h = heuristic
            self.heuristic_mode = "kustom"
        else:
            self.h, self.heuristic_mode = _build_pair_heuristic(
                graph, coordinates or {}
            )

        self.counters: dict[str, int] = {
            "vertex_updates": 0,
            "queue_pushes": 0,
            "queue_pops": 0,
            "node_diproses": 0,
        }
        self._dirty = True
        # Menyisipkan goal (rhs = 0 != g = inf) ke U.
        self.update_vertex(goal)

    # ------------------------------------------------------------------ key

    def calculate_key(self, node: str) -> Key:
        """Key D* Lite dua komponen, dibandingkan leksikografis.

        ``[min(g, rhs) + h(start, node) + km, min(g, rhs)]`` (kertas §2).
        """
        best = min(self.g[node], self.rhs[node])
        return (best + self.h(self.start, node) + self.km, best)

    def update_vertex(self, node: str) -> None:
        """UpdateVertex (kertas §2): jaga RHS dan keanggotaan U.

        Jika node bukan goal, ``rhs`` dihitung ulang sebagai minimum
        ``c(node, s') + g(s')`` pada arc keluar. Node dikeluarkan dari U
        lalu dimasukkan kembali HANYA bila ``g(node) != rhs(node)``.
        """
        self.counters["vertex_updates"] += 1
        if node != self.goal:
            best = math.inf
            for target, edge_id in self.successors[node]:
                candidate = self.edge_costs[(node, target, edge_id)] + self.g[target]
                if candidate < best:
                    best = candidate
            self.rhs[node] = best
        if node in self.U:
            del self.U[node]  # entri lama di heap jadi basi (lazy deletion)
        if self.g[node] != self.rhs[node]:
            key = self.calculate_key(node)
            self.U[node] = key
            heapq.heappush(self._heap, (key, node))
            self.counters["queue_pushes"] += 1

    # -------------------------------------------------------- queue helpers

    def _peek_key(self) -> Key:
        """Key terkecil di U; ``(inf, inf)`` bila kosong. Membersihkan basi."""
        while self._heap:
            key, node = self._heap[0]
            if self.U.get(node) == key:
                return key
            heapq.heappop(self._heap)
            self.counters["queue_pops"] += 1
        return (math.inf, math.inf)

    def _pop_consistent_entry(self) -> tuple[str, Key] | None:
        """Pop entri U yang masih hidup; None bila U kosong.

        Entri basi (node sudah dikeluarkan/di-key-ulang) dibuang tanpa
        diproses, sehingga satu node tidak pernah diproses dua kali dari
        salinan queue yang basi.
        """
        while self._heap:
            key, node = heapq.heappop(self._heap)
            self.counters["queue_pops"] += 1
            if self.U.get(node) == key:
                del self.U[node]
                return node, key
        return None

    # ------------------------------------------------------- core procedures

    def compute_shortest_path(self) -> None:
        """ComputeShortestPath (kertas §3): perbaiki g dari perubahan biaya.

        Berhenti bila key teratas U tidak lagi lebih kecil dari key start
        DAN ``rhs(start) == g(start)``. Bukan pemanggilan Dijkstra: hanya
        memperbaiki node inconsistent yang sudah diketahui lewat U.
        """
        iterations = 0
        while True:
            top_key = self._peek_key()
            key_start = self.calculate_key(self.start)
            if not (top_key < key_start or self.rhs[self.start] != self.g[self.start]):
                break
            popped = self._pop_consistent_entry()
            if popped is None:
                # Defensif: kondisi loop menyatakan ada kerja, tetapi U kosong
                # (tidak mungkin mempertahankan invarian U <-> g != rhs).
                break
            node, key_old = popped
            iterations += 1
            if iterations > _MAX_COMPUTE_ITERATIONS:
                raise RuntimeError(
                    "ComputeShortestPath melebihi batas iterasi "
                    f"({_MAX_COMPUTE_ITERATIONS}); kemungkinan key tidak pernah "
                    "konvergen (periksa heuristic/biaya arc)."
                )
            key_new = self.calculate_key(node)
            if key_old < key_new:
                # Langkah 3 kertas: key sudah usang (km/start berubah),
                # masukkan kembali dengan key baru, nilai g tidak disentuh.
                self.U[node] = key_new
                heapq.heappush(self._heap, (key_new, node))
                self.counters["queue_pushes"] += 1
            elif self.g[node] > self.rhs[node]:
                # Overconsistent: turunkan g ke rhs, propagasi ke predecessor.
                self.g[node] = self.rhs[node]
                self.counters["node_diproses"] += 1
                for pred, _edge_id in self.predecessors[node]:
                    self.update_vertex(pred)
            else:
                # Underconsistent: buang informasi lama (g = inf), perbarui
                # predecessor DAN node itu sendiri.
                self.g[node] = math.inf
                self.counters["node_diproses"] += 1
                for pred, _edge_id in self.predecessors[node]:
                    self.update_vertex(pred)
                self.update_vertex(node)
        self._dirty = False

    # ------------------------------------------------------- dynamic changes

    def update_edge_cost(self, edge_id: str, new_cost: float) -> None:
        """Ubah biaya satu edge (semua arc-nya) lalu perbarui vertex asal.

        - ``edge_id`` tidak dikenal -> ``ValueError``.
        - Biaya: non-negatif finite atau ``+inf`` (mewakili edge tertutup);
          ``NaN``, negatif, dan ``-inf`` ditolak; nol diperbolehkan.
        - Arc terarah hanya arc yang tersedia; arc tidak berarah dua-duanya.
        - ``km`` tidak diubah (km hanya untuk pergerakan start).
        - Biaya finite di bawah bobot dasar menurunkan heuristic geometris ke
          heuristic nol (re-key U) karena konsistensinya tidak lagi terbukti.
        """
        if edge_id not in self.base_weights:
            raise ValueError(f"ID edge tidak dikenal: {edge_id!r}.")
        cost = _validate_new_cost(edge_id, new_cost)
        if math.isfinite(cost) and cost < self.base_weights[edge_id]:
            self._downgrade_heuristic()
        for source, target in self._arcs_by_edge[edge_id]:
            self.edge_costs[(source, target, edge_id)] = cost
            self.update_vertex(source)
        self._dirty = True

    def close_edge(self, edge_id: str) -> None:
        """Tutup edge dengan mengubah biaya internal arc menjadi ``+inf``.

        Graf dasar tidak dihapus/dimutasi; membuka kembali cukup memanggil
        ``update_edge_cost`` dengan biaya finite yang valid.
        """
        self.update_edge_cost(edge_id, math.inf)

    def move_start(self, new_start: str) -> None:
        """Pindahkan posisi kendaraan: ``km += h(last_start, new_start)``.

        ``g``, ``rhs``, dan U dipertahankan apa adanya (kertas §3, Langkah
        7); planner TIDAK diinisialisasi ulang. Panggil
        ``compute_shortest_path()`` sesudahnya untuk replanning.
        """
        if new_start not in self.g:
            raise KeyError(f"Node tidak ditemukan: {new_start!r}.")
        self.km += self.h(self.last_start, new_start)
        self.start = new_start
        self.last_start = new_start
        self._dirty = True

    def _downgrade_heuristic(self) -> None:
        """Turunkan heuristic geometris ke nol + re-key U (lihat docstring).

        Hanya heuristic bawaan "geometris" yang diturunkan; heuristic kustom
        tidak disentuh. Re-key wajib karena key di U memuat ``h(start, s)`` -
        setelah h berubah, key lama bukan lagi key yang benar.
        """
        if self.heuristic_mode != "geometris":
            return
        self.h = lambda _u, _v: 0.0
        self.heuristic_mode = "nol"
        self._rekey_u()

    def _rekey_u(self) -> None:
        """Hitung ulang seluruh key di U dengan heuristic dan km sekarang."""
        nodes = list(self.U)
        self.U.clear()
        self._heap.clear()
        for node in nodes:
            if self.g[node] != self.rhs[node]:
                key = self.calculate_key(node)
                self.U[node] = key
                heapq.heappush(self._heap, (key, node))
                self.counters["queue_pushes"] += 1

    # ------------------------------------------------------------ extraction

    def _argmin_successors(self, node: str) -> list[tuple[str, str]]:
        """Arc argmin ``c(node, s') + g(s')`` (aturan gerak kertas §3).

        Kandidat yang nilainya dalam ``_EPS`` dari minimum ikut dipilih
        (untuk determinisme diurutkan berdasar id node), sehingga ekstraksi
        tidak bergantung pada urutan iterasi adjacency.
        """
        totals: list[tuple[float, str, str]] = []
        for target, edge_id in self.successors[node]:
            cost = self.edge_costs[(node, target, edge_id)]
            if not math.isfinite(cost):
                continue  # arc tertutup (+inf) bukan kandidat langkah
            total = cost + self.g[target]
            if math.isfinite(total):
                totals.append((total, target, edge_id))
        if not totals:
            return []
        best = min(item[0] for item in totals)
        return sorted(
            (target, edge_id)
            for total, target, edge_id in totals
            if total <= best + _EPS
        )

    def get_path(self) -> PathResult | None:
        """Ekstrak rute start -> goal, atau None bila tujuan tidak terjangkau.

        Menjalankan ``compute_shortest_path()`` lebih dulu bila ada perubahan
        yang belum diproses. Penjaga siklus: DFS dengan himpunan ``visited``
        (setiap node paling banyak sekali disinggahi) sehingga ekstraksi pada
        graf bersiklus (termasuk siklus biaya-nol) selalu berakhir. Total
        biaya jalur diverifikasi terhadap ``g(start)``.
        """
        if self._dirty:
            self.compute_shortest_path()
        if not math.isfinite(self.g[self.start]):
            return None  # tujuan tidak terjangkau dari posisi sekarang
        if self.start == self.goal:
            return PathResult(nodes=[self.start], cost=0.0, edges=[])

        path: list[str] = [self.start]
        path_edges: list[str] = []
        visited: set[str] = {self.start}
        # Stack iterator: DFS dengan backtracking tanpa rekursi.
        iterators: list[Iterator[tuple[str, str]]] = [
            iter(self._argmin_successors(self.start))
        ]
        while path:
            current = path[-1]
            if current == self.goal:
                total = sum(
                    self.edge_costs[(source, target, edge_id)]
                    for source, target, edge_id in zip(path, path[1:], path_edges)
                )
                if not math.isclose(
                    total, self.g[self.start], rel_tol=1e-9, abs_tol=1e-9
                ):
                    raise RuntimeError(
                        "Ekstraksi rute D* Lite tidak konsisten: total "
                        f"{total!r} != g(start) {self.g[self.start]!r}."
                    )
                return PathResult(nodes=path, cost=total, edges=path_edges)
            step = None
            for target, edge_id in iterators[-1]:
                if target not in visited:
                    step = (target, edge_id)
                    break
            if step is None:
                path.pop()
                if path_edges:
                    path_edges.pop()
                iterators.pop()
                continue
            target, edge_id = step
            visited.add(target)
            path.append(target)
            path_edges.append(edge_id)
            iterators.append(iter(self._argmin_successors(target)))
        raise RuntimeError(
            "Ekstraksi rute D* Lite berakhir tanpa mencapai tujuan walau "
            "g(start) finite; terjadi ketidakkonsistenan internal g/rhs."
        )

    # ------------------------------------------------------------------ util

    def reset_counters(self) -> None:
        """Kosongkan ``counters`` (dipakai eksperimen per tahap pengukuran)."""
        for name in self.counters:
            self.counters[name] = 0


def _build_pair_heuristic(
    graph: Graph, coordinates: Mapping[str, Coordinate]
) -> tuple[Callable[[str, str], float], str]:
    """Bangun heuristic dua node haversine/v* + mode-nya.

    Mengembalikan ``(h, mode)`` dengan mode "geometris" atau "nol". Kebijakan
    pengaman identik dengan ``heuristic.build_heuristic``: tanpa koordinat
    lengkap atau tanpa ``v*`` yang terdefinisi, heuristic nol (aman tanpa
    pembuktian tambahan).
    """
    if not coordinates or not set(graph.nodes).issubset(coordinates):
        return (lambda _u, _v: 0.0), "nol"
    max_speed = max_implied_speed_kmh(graph, coordinates)
    if not math.isfinite(max_speed) or max_speed <= 0:
        return (lambda _u, _v: 0.0), "nol"

    def heuristic(source: str, target: str) -> float:
        from_source = coordinates.get(source)
        to_target = coordinates.get(target)
        if from_source is None or to_target is None:
            return 0.0
        return estimate_minutes(
            haversine_m(from_source[0], from_source[1], to_target[0], to_target[1]),
            max_speed,
        )

    return heuristic, "geometris"
