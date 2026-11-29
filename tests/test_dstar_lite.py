"""Pengujian src/pathfinding/dstar_lite.py dan tools/eksperimen_dstar_lite.py.

Prinsipnya: D* Lite harus benar-benar incremental (state g, rhs, U, dan km
dipertahankan antar perubahan — planner tidak diinisialisasi ulang), hasilnya
seoptimal Dijkstra pada kondisi yang sama, penutupan/penurunan biaya diterapkan
pada seluruh arc yang benar (dua arah untuk edge tidak berarah, satu arah
untuk edge terarah), ekstraksi rute tidak pernah loop, dataset tidak berubah,
dan metrik per-algoritma tersedia dengan definisi yang berbeda per aktivitas.

Urutan pengujian mengikuti brief: algoritma (1-15), graf (16-20), start
bergerak (21-25), integrasi (26-30), ditambah pengujian struktur tambahan.
"""
import hashlib
import math
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tools"))

import eksperimen_dinamis as konfig  # noqa: E402
import eksperimen_dstar_lite as tool  # noqa: E402

from pathfinding.astar import astar  # noqa: E402
from pathfinding.dijkstra import dijkstra  # noqa: E402
from pathfinding.dstar_lite import DStarLite  # noqa: E402
from pathfinding.graph import Graph  # noqa: E402
from pathfinding.io import load_scenario  # noqa: E402
from pathfinding.simulation import DEFAULT_SCENARIO  # noqa: E402


@pytest.fixture(scope="module")
def loaded():
    graph, scenario = load_scenario(DEFAULT_SCENARIO)
    return graph, scenario


@pytest.fixture(scope="module")
def coords(loaded):
    return loaded[1]["coordinates"]


def _dstar(graph, start, goal, coordinates=None):
    """Planner D* Lite yang sudah menjalankan initial ComputeShortestPath."""
    planner = DStarLite(graph, start, goal, coordinates)
    planner.compute_shortest_path()
    return planner


def _graf(nodes, edges):
    """Graf sintetis: edges = (u, v, bobot, id[, directed])."""
    graph = Graph()
    for node in nodes:
        graph.add_node(node)
    for edge in edges:
        source, target, weight, edge_id = edge[:4]
        directed = edge[4] if len(edge) > 4 else False
        graph.add_edge(source, target, weight, edge_id, directed=directed)
    return graph


def _snapshot(graph, kondisi_id):
    """Salinan graf untuk kondisi SKENARIO (pembanding full replanning)."""
    return konfig.bangun_graf_eksperimen(graph, konfig.SKENARIO[kondisi_id])


def _arc_e14(planner):
    """Biaya arc e14 (dari: simpang_kartini_barito -> simpang_barito_tirtoyoso)."""
    return planner.edge_costs[
        ("simpang_kartini_barito", "simpang_barito_tirtoyoso", "e14")
    ]


# --- 1. Initial planning sama dengan Dijkstra ------------------------------

def test_initial_planning_sama_dijkstra(loaded, coords):
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    acuan = dijkstra(graph, start, goal)
    hasil = _dstar(graph, start, goal, coords).get_path()
    assert acuan is not None and hasil is not None
    assert hasil.cost == pytest.approx(acuan.cost, abs=1e-9)
    assert hasil.nodes == acuan.nodes
    assert hasil.edges == acuan.edges


def test_initial_planning_sama_astar(loaded, coords):
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    acuan = astar(graph, start, goal, coordinates=coords)
    hasil = _dstar(graph, start, goal, coords).get_path()
    assert acuan is not None and hasil is not None
    assert hasil.cost == pytest.approx(acuan.cost, abs=1e-9)
    assert hasil.nodes == acuan.nodes


# --- 3. Penutupan e14 ------------------------------------------------------

def test_penutupan_e14(loaded, coords):
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    planner = _dstar(graph, start, goal, coords)
    planner.close_edge("e14")
    planner.compute_shortest_path()
    hasil = planner.get_path()
    acuan = dijkstra(graph, start, goal, blocked_edges={"e14"})
    assert acuan is not None and hasil is not None
    assert hasil.cost == pytest.approx(acuan.cost, abs=1e-9)
    assert hasil.cost == pytest.approx(11.93, abs=1e-9)
    # Penutupan = biaya internal +inf; graf dasar tidak dimutasi.
    assert "e14" in graph.edge_ids
    assert _arc_e14(planner) == math.inf


# --- 4. Penutupan beberapa edge sekaligus ----------------------------------

def test_penutupan_banyak_edge_sekaligus(loaded, coords):
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    planner = _dstar(graph, start, goal, coords)
    for edge_id in ("e12", "e13", "e14"):
        planner.close_edge(edge_id)
    planner.compute_shortest_path()
    hasil = planner.get_path()
    acuan = dijkstra(graph, start, goal, blocked_edges={"e12", "e13", "e14"})
    assert hasil is not None and acuan is not None
    assert hasil.cost == pytest.approx(acuan.cost, abs=1e-9)
    # Ketiga arc tertutup benar-benar +inf pada kedua arah (edge tidak berarah).
    for edge_id in ("e12", "e13", "e14"):
        arcs = [
            cost for (u, v, eid), cost in planner.edge_costs.items() if eid == edge_id
        ]
        assert arcs and all(cost == math.inf for cost in arcs), edge_id


# --- 5. Perubahan bobot edge 5x --------------------------------------------

def test_bobot_5x(loaded, coords):
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    planner = _dstar(graph, start, goal, coords)
    for edge_id in ("e12", "e13", "e14"):
        planner.update_edge_cost(edge_id, graph.edge_defs[edge_id][2] * 5)
    planner.compute_shortest_path()
    hasil = planner.get_path()
    salinan = _snapshot(graph, "bobot_5x")
    acuan = dijkstra(salinan, start, goal)
    assert hasil is not None and acuan is not None
    assert hasil.cost == pytest.approx(acuan.cost, abs=1e-9)
    # Heuristik tetap geometris:5x bobot dasar TIDAK menurunkan biaya di
    # bawah bobot dasar, jadi konsistensi h tidak dicabut.
    assert planner.heuristic_mode == "geometris"


# --- 6. Membuka kembali edge yang sebelumnya tertutup ----------------------

def test_buka_kembali_edge(loaded, coords):
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    planner = _dstar(graph, start, goal, coords)
    planner.close_edge("e14")
    planner.compute_shortest_path()
    assert planner.get_path().cost == pytest.approx(11.93, abs=1e-9)
    # Buka kembali pada bobot dasar (bukan biaya lebih murah).
    planner.update_edge_cost("e14", graph.edge_defs["e14"][2])
    planner.compute_shortest_path()
    hasil = planner.get_path()
    acuan = dijkstra(graph, start, goal)
    assert hasil.cost == pytest.approx(acuan.cost, abs=1e-9)
    assert hasil.cost == pytest.approx(10.74, abs=1e-9)


# --- 7. Perubahan edge yang tidak memengaruhi shortest path ----------------

def test_perubahan_edge_tidak_memengaruhi_rute(loaded, coords):
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    planner = _dstar(graph, start, goal, coords)
    rute_sebelum = planner.get_path()
    # Pilih edge yang TIDAK dilewati rute optimal, lalu naikkan bobotnya;
    # menaikkan bobot di luar rute tidak dapat membuat rute lain lebih murah.
    kandidat = sorted(set(graph.edge_ids) - set(rute_sebelum.edges))
    assert kandidat, "harus ada edge di luar rute"
    edge_id = kandidat[0]
    planner.update_edge_cost(edge_id, graph.edge_defs[edge_id][2] * 2)
    planner.compute_shortest_path()
    rute_sesudah = planner.get_path()
    assert rute_sesudah.cost == pytest.approx(rute_sebelum.cost, abs=1e-9)
    assert rute_sesudah.nodes == rute_sebelum.nodes


# --- 8. Beberapa perubahan berurutan tanpa reset planner -------------------

def test_beberapa_perubahan_tanpa_reset(loaded, coords):
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    planner = _dstar(graph, start, goal, coords)
    # Terapkan inkremental: tutup e12 setelah e14, lalu e13 — satu planner.
    planner.close_edge("e12")
    planner.compute_shortest_path()
    acuan2 = dijkstra(graph, start, goal, blocked_edges={"e14", "e12"})
    assert planner.get_path().cost == pytest.approx(acuan2.cost, abs=1e-9)
    planner.close_edge("e13")
    planner.compute_shortest_path()
    acuan3 = dijkstra(graph, start, goal, blocked_edges={"e14", "e12", "e13"})
    hasil = planner.get_path()
    assert hasil.cost == pytest.approx(acuan3.cost, abs=1e-9)
    # Salinan graf kondisi koridor_utara memberi hasil identik.
    salinan = _snapshot(graph, "koridor_utara")
    assert hasil.cost == pytest.approx(dijkstra(salinan, start, goal).cost, abs=1e-9)


# --- 9. Graf tanpa rute ----------------------------------------------------

def test_graf_tanpa_rute():
    graph = _graf(
        ["A", "B", "C", "D"],
        [("A", "B", 1.0, "ab"), ("C", "D", 1.0, "cd")],
    )
    planner = _dstar(graph, "A", "C")
    assert planner.get_path() is None
    assert planner.g["A"] == math.inf
    # Dijkstra juga melaporkan tidak terjangkau — bukan rute optimal.
    assert dijkstra(graph, "A", "C") is None


# --- 10. Start sama dengan goal --------------------------------------------

def test_start_sama_dengan_goal(loaded, coords):
    graph, scenario = loaded
    start = scenario["start"]
    planner = _dstar(graph, start, start, coords)
    hasil = planner.get_path()
    assert hasil is not None
    assert hasil.nodes == [start]
    assert hasil.cost == 0.0
    assert hasil.edges == []


# --- 11. Zero-weight edge ---------------------------------------------------

def test_zero_weight_edge():
    graph = _graf(
        ["A", "B", "C"],
        [("A", "B", 0.0, "ab"), ("B", "C", 2.0, "bc"), ("A", "C", 5.0, "ac")],
    )
    planner = _dstar(graph, "A", "C")
    hasil = planner.get_path()
    acuan = dijkstra(graph, "A", "C")
    assert hasil is not None and acuan is not None
    assert hasil.cost == pytest.approx(2.0, abs=1e-9)
    assert hasil.cost == pytest.approx(acuan.cost, abs=1e-9)
    assert hasil.edges == ["ab", "bc"]


# --- 12. Deteksi siklus saat ekstraksi rute ---------------------------------

def test_deteksi_siklus_ekstraksi_rute():
    """Siklus biaya-nol tidak membuat ekstraksi loop tanpa hingga.

    Graf A-B (bobot 0) + A-G (bobot 1), start A, goal G: langkah argmin dari A
    dapat memilih B (nilai seri dengan G), lalu dari B hanya ada arc balik ke A
    yang sudah dikunjungi. Ekstraksi harus melewati kasus itu (visited set +
    backtracking) dan tetap menghasilkan rute optimal.
    """
    graph = _graf(
        ["A", "B", "G"],
        [("A", "B", 0.0, "ab"), ("A", "G", 1.0, "ag")],
    )
    planner = _dstar(graph, "A", "G")
    hasil = planner.get_path()  # tidak boleh menggantung
    assert hasil is not None
    assert hasil.cost == pytest.approx(1.0, abs=1e-9)
    assert hasil.nodes[0] == "A" and hasil.nodes[-1] == "G"


def test_ekstraksi_gagal_loud_bila_state_rusak():
    """Ekstraksi yang tidak menemukan jalur ketat membangkitkan RuntimeError.

    State sengaja dirusak (g(start) dipaksa finite pada graf tanpa rute) untuk
    menguji penjaga kegagalan internal — bukan hasil rute yang menyesatkan.
    """
    graph = _graf(["A", "B"], [("A", "B", 1.0, "ab")])
    planner = _dstar(graph, "A", "B")
    planner.compute_shortest_path()
    # Rusakkan: tujuan asalnya terjangkau, lalu paksa kondisi tanpa rute.
    isolated = _graf(["X", "Y"], [("X", "Y", 1.0, "xy")])
    rusak = _dstar(isolated, "X", "Y")
    rusak.compute_shortest_path()
    rusak.g["X"] = 0.0  # g(start) finite padahal tidak ada arc keluar
    rusak.rhs["X"] = 0.0
    rusak.U.pop("X", None)
    with pytest.raises(RuntimeError):
        rusak.get_path()
    # Planner normal tetap berfungsi (tidak ikut rusak).
    assert planner.get_path() is not None


# --- 13. Perubahan bobot yang menghasilkan rute lebih murah -----------------

def test_bobot_lebih_murah(loaded, coords):
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    normal = dijkstra(graph, start, goal).cost
    faktor = 0.5
    bobot_baru = graph.edge_defs["e14"][2] * faktor
    assert bobot_baru < graph.edge_defs["e14"][2]

    planner = _dstar(graph, start, goal, coords)
    planner.update_edge_cost("e14", bobot_baru)
    planner.compute_shortest_path()
    hasil = planner.get_path()
    # Pembanding: salinan graf dengan faktor sama (bobot = dasar x faktor).
    salinan = konfig.bangun_graf_eksperimen(
        graph, konfig.Kondisi("uji", "uji", frozenset(), {"e14": faktor})
    )
    acuan = dijkstra(salinan, start, goal)
    assert hasil.cost == pytest.approx(acuan.cost, abs=1e-9)
    assert hasil.cost < normal
    # Penurunan di bawah bobot dasar mencabut bukti konsistensi heuristic
    # geometris -> planner menurunkannya ke heuristic nol (kebijakan aman).
    assert planner.heuristic_mode == "nol"
    assert planner.h(start, goal) == 0.0


# --- 14. Validasi edge ID ---------------------------------------------------

def test_validasi_edge_id(loaded, coords):
    graph, scenario = loaded
    planner = _dstar(graph, scenario["start"], scenario["goal"], coords)
    with pytest.raises(ValueError, match="tidak dikenal"):
        planner.update_edge_cost("e99", 1.0)
    with pytest.raises(ValueError, match="tidak dikenal"):
        planner.close_edge("e14_typo")
    with pytest.raises(KeyError):
        DStarLite(graph, "node_hilang", scenario["goal"], coords)


# --- 15. Validasi bobot tidak valid -----------------------------------------

def test_validasi_bobot_tidak_valid(loaded, coords):
    graph, scenario = loaded
    planner = _dstar(graph, scenario["start"], scenario["goal"], coords)
    with pytest.raises(ValueError, match="non-negatif"):
        planner.update_edge_cost("e14", -1.0)
    with pytest.raises(ValueError, match="NaN"):
        planner.update_edge_cost("e14", math.nan)
    with pytest.raises(ValueError, match="-inf"):
        planner.update_edge_cost("e14", -math.inf)
    with pytest.raises(ValueError, match="angka"):
        planner.update_edge_cost("e14", "1.0")
    # +inf (tertutup) dan nol (zero-weight) diperbolehkan.
    planner.update_edge_cost("e14", math.inf)
    assert _arc_e14(planner) == math.inf
    planner.update_edge_cost("e14", 0.0)
    assert _arc_e14(planner) == 0.0
    # Setelah biaya valid berubah, perhitungan tetap benar.
    planner.compute_shortest_path()
    assert planner.get_path() is not None


# --- 16. Graf tidak berarah -------------------------------------------------

def test_graf_tidak_berarah():
    graph = _graf(["A", "B", "C"], [("A", "B", 1.0, "ab"), ("B", "C", 1.0, "bc")])
    planner = DStarLite(graph, "A", "C")
    # Edge tidak berarah menyumbang dua arc pada indeks successor.
    assert ("B", "ab") in planner.successors["A"]
    assert ("A", "ab") in planner.successors["B"]
    planner.close_edge("ab")
    assert planner.edge_costs[("A", "B", "ab")] == math.inf
    assert planner.edge_costs[("B", "A", "ab")] == math.inf
    planner.compute_shortest_path()
    assert planner.get_path() is None  # A terputus dari C


# --- 17. Graf terarah -------------------------------------------------------

def test_graf_terarah():
    # Siklus terarah A -> B -> C -> A: tiap node masih terjangkau.
    graph = _graf(
        ["A", "B", "C"],
        [
            ("A", "B", 1.0, "ab", True),
            ("B", "C", 1.0, "bc", True),
            ("C", "A", 1.0, "ca", True),
        ],
    )
    planner = DStarLite(graph, "A", "C")
    assert ("B", "ab") in planner.successors["A"]
    assert ("A", "ab") not in planner.successors["B"]
    rute = planner.get_path()
    assert rute is not None and rute.edges == ["ab", "bc"]
    planner.close_edge("ab")
    # Hanya arc yang memang ada yang diperbarui; arc balik tidak ada.
    assert planner.edge_costs[("A", "B", "ab")] == math.inf
    assert ("B", "A", "ab") not in planner.edge_costs
    # Arc edge lain tidak tersentuh.
    assert planner.edge_costs[("C", "A", "ca")] == 1.0
    planner.compute_shortest_path()
    assert planner.get_path() is None  # jalur maju A -> B terputus


# --- 18. Predecessor dan successor yang benar -------------------------------

def test_predecessor_successor_benar():
    graph = _graf(
        ["A", "B", "C"],
        [
            ("A", "B", 1.0, "ab"),        # tidak berarah: dua arah
            ("B", "C", 1.0, "bc", True),  # terarah: B -> C saja
        ],
    )
    planner = DStarLite(graph, "A", "C")
    assert sorted(planner.successors["A"]) == [("B", "ab")]
    assert sorted(planner.successors["B"]) == [("A", "ab"), ("C", "bc")]
    assert planner.successors["C"] == []
    assert sorted(planner.predecessors["A"]) == [("B", "ab")]  # arc balik ab
    assert sorted(planner.predecessors["B"]) == [("A", "ab")]
    assert sorted(planner.predecessors["C"]) == [("B", "bc")]  # hanya bc terarah
    # Indeks dibangun dari adjacency aktual, bukan asumsi semua edge dua arah.
    assert len(planner.successors["B"]) == len(graph.adjacency["B"])


# --- 19. Penutupan edge tidak berarah pada kedua arc ------------------------

def test_penutupan_tidak_berarah_dua_arc(loaded, coords):
    graph, scenario = loaded
    planner = _dstar(graph, scenario["start"], scenario["goal"], coords)
    arcs = [key for key in planner.edge_costs if key[2] == "e14"]
    assert len(arcs) == 2  # dataset default: seluruh edge tidak berarah
    planner.close_edge("e14")
    for key in arcs:
        assert planner.edge_costs[key] == math.inf
    # Graf dasar tidak berubah sama sekali.
    assert graph.edge_defs["e14"][2] == 1.06
    adjacency_sebelum = {n: list(a) for n, a in graph.adjacency.items()}
    planner.close_edge("e14")
    assert {n: list(a) for n, a in graph.adjacency.items()} == adjacency_sebelum


# --- 20. Penutupan edge terarah hanya pada arc yang sesuai ------------------

def test_penutupan_terarah_satu_arc():
    graph = _graf(["A", "B"], [("A", "B", 2.0, "ab", True)])
    planner = DStarLite(graph, "A", "B")
    planner.close_edge("ab")
    assert planner.edge_costs[("A", "B", "ab")] == math.inf
    assert len([k for k in planner.edge_costs if k[2] == "ab"]) == 1
    # Graf dasar tidak dimutasi: edge masih ada dengan bobot aslinya.
    assert "ab" in graph.edge_ids
    assert graph.edge_defs["ab"][2] == 2.0
    assert len(graph.adjacency["A"]) == 1
    assert graph.adjacency["B"] == []


# --- 21. move_start() memperbarui start -------------------------------------

def test_move_start_memperbarui_start(loaded, coords):
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    planner = _dstar(graph, start, goal, coords)
    rute = planner.get_path()
    tujuan_pindah = rute.nodes[1]
    planner.move_start(tujuan_pindah)
    assert planner.start == tujuan_pindah
    assert planner.last_start == tujuan_pindah
    # Posisi lama tetap terekam sebagai dasar km berikutnya (last_start).
    assert tujuan_pindah in planner.g
    with pytest.raises(KeyError):
        planner.move_start("node_hilang")


# --- 22. km berubah sesuai rumus --------------------------------------------

def test_km_berubah_sesuai_rumus(loaded, coords):
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    planner = _dstar(graph, start, goal, coords)
    rute = planner.get_path()
    pertama, kedua = rute.nodes[1], rute.nodes[2]
    assert planner.km == 0.0
    planner.move_start(pertama)
    assert planner.km == pytest.approx(planner.h(start, pertama), abs=1e-12)
    km_pertama = planner.km
    planner.move_start(kedua)
    # km diakumulasikan antar posisi berturut-turut (kertas §3, Langkah 7).
    assert planner.km == pytest.approx(
        km_pertama + planner.h(pertama, kedua), abs=1e-12
    )
    assert planner.km > 0.0


# --- 23. State sebelumnya dipertahankan --------------------------------------

def test_state_dipertahankan_saat_move_start(loaded, coords):
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    planner = _dstar(graph, start, goal, coords)
    rute = planner.get_path()
    g_sebelum, rhs_sebelum = dict(planner.g), dict(planner.rhs)
    u_sebelum = dict(planner.U)
    counters_sebelum = dict(planner.counters)
    planner.move_start(rute.nodes[1])
    # move_start hanya menyentuh start/last_start/km — bukan state pencarian.
    assert planner.g == g_sebelum
    assert planner.rhs == rhs_sebelum
    assert planner.U == u_sebelum
    assert planner.counters == counters_sebelum
    # Setelah compute, rute dari posisi baru tetap optimal.
    planner.compute_shortest_path()
    acuan = dijkstra(graph, rute.nodes[1], goal)
    assert planner.get_path().cost == pytest.approx(acuan.cost, abs=1e-9)


# --- 24. Replanning sama dengan Dijkstra dari posisi baru -------------------

def test_replanning_sama_dijkstra_posisi_baru(loaded, coords):
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    planner = _dstar(graph, start, goal, coords)
    posisi = planner.get_path().nodes[1]
    planner.move_start(posisi)
    planner.compute_shortest_path()
    hasil = planner.get_path()
    acuan = dijkstra(graph, posisi, goal)
    assert hasil is not None and acuan is not None
    assert hasil.cost == pytest.approx(acuan.cost, abs=1e-9)


# --- 25. Perubahan edge setelah kendaraan berpindah posisi ------------------

def test_perubahan_edge_setelah_pindah_posisi(loaded, coords):
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    planner = _dstar(graph, start, goal, coords)
    rute = planner.get_path()
    posisi = rute.nodes[1]
    sisa = rute.edges[1:]
    edge_id = "e14" if "e14" in sisa else sisa[0]
    planner.move_start(posisi)
    planner.close_edge(edge_id)
    planner.compute_shortest_path()
    hasil = planner.get_path()
    acuan = dijkstra(graph, posisi, goal, blocked_edges={edge_id})
    assert hasil is not None and acuan is not None
    assert hasil.cost == pytest.approx(acuan.cost, abs=1e-9)


# --- 26. D* Lite vs Dijkstra pada empat kondisi -----------------------------

def test_dstar_vs_dijkstra_empat_kondisi(loaded, coords):
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    tahap = tool.rangkaian_targets(graph)
    assert [t["key"] for t in tahap] == list(konfig.SKENARIO)
    planner = DStarLite(graph, start, goal, coords)
    for idx, t in enumerate(tahap):
        if idx > 0:
            for edge_id, target in t["targets"].items():
                planner.update_edge_cost(edge_id, target)
        planner.compute_shortest_path()
        hasil = planner.get_path()
        acuan = dijkstra(_snapshot(graph, t["key"]), start, goal)
        assert (hasil is None) == (acuan is None), t["key"]
        if acuan is not None:
            assert hasil.cost == pytest.approx(acuan.cost, abs=1e-9), t["key"]


# --- 27. D* Lite vs A* pada empat kondisi -----------------------------------

def test_dstar_vs_astar_empat_kondisi(loaded, coords):
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    tahap = tool.rangkaian_targets(graph)
    planner = DStarLite(graph, start, goal, coords)
    for idx, t in enumerate(tahap):
        if idx > 0:
            for edge_id, target in t["targets"].items():
                planner.update_edge_cost(edge_id, target)
        planner.compute_shortest_path()
        hasil = planner.get_path()
        acuan = astar(_snapshot(graph, t["key"]), start, goal, coordinates=coords)
        assert (hasil is None) == (acuan is None), t["key"]
        if acuan is not None:
            assert hasil.cost == pytest.approx(acuan.cost, abs=1e-9), t["key"]


# --- 28. Seluruh enam pasangan node -----------------------------------------

def test_enam_pasangan_empat_kondisi(loaded, coords):
    graph, _scenario = loaded
    rows = tool.jalankan_rangkaian(graph, coords, repeats=1, warmup=0)
    #6 pasangan x 4 tahap x 3 algoritma.
    assert len(rows) == 6 * 4 * 3
    for row in rows:
        assert row["status"] in ("baseline", "ya (= Dijkstra)"), (
            row["pasangan"], row["tahap"], row["algoritma"], row["status"],
        )
        if row["algoritma"] == "D* Lite":
            assert row["vertex_updates"] > 0
            assert row["mean_ns"] > 0 and row["queue_pops"] >= 0
    # Semua pasangan valid terhadap dataset (validasi_pasangan dipanggil di
    # dalam jalankan_rangkaian; gagal nyaring bila ID tidak ada).
    konfig.validasi_pasangan(graph, konfig.PASANGAN)


# --- 29. Dataset YAML asli tidak berubah ------------------------------------

def test_dataset_yaml_tidak_berubah(loaded, coords):
    graph, _scenario = loaded
    path = DEFAULT_SCENARIO
    sebelum = hashlib.sha256(path.read_bytes()).hexdigest()
    edge_defs_sebelum = dict(graph.edge_defs)
    # Jalankan rangkaian penuh + eksperimen pergerakan pada data yang sama.
    tool.jalankan_rangkaian(graph, coords, repeats=1, warmup=0)
    tool.eksperimen_pergerakan_start(
        graph, coords, konfig.PASANGAN[0][1], konfig.PASANGAN[0][2]
    )
    sesudah = hashlib.sha256(path.read_bytes()).hexdigest()
    assert sesudah == sebelum
    assert graph.edge_defs == edge_defs_sebelum


# --- 30. State tiap pasangan benchmark terisolasi ---------------------------

def test_state_pasangan_terisolasi(loaded, coords):
    graph, _scenario = loaded
    pasangan = konfig.PASANGAN[:2]
    baris1 = tool.jalankan_rangkaian(graph, coords, repeats=1, warmup=0, pasangan=pasangan)
    # Ulangi dengan urutan pasangan terbalik: hasil per pasangan identik.
    baris2 = tool.jalankan_rangkaian(
        graph, coords, repeats=1, warmup=0, pasangan=list(reversed(pasangan))
    )
    def kunci(row):
        return (row["pasangan"], row["tahap"], row["algoritma"])

    assert {kunci(r): r["cost"] for r in baris1} == {
        kunci(r): r["cost"] for r in baris2
    }

    # Instance terpisah: menutup edge pada planner pasangan A tidak
    # menyentuh state planner pasangan B.
    label_a, start_a, goal_a = pasangan[0]
    label_b, start_b, goal_b = pasangan[1]
    planner_a = _dstar(graph, start_a, goal_a, coords)
    planner_b = _dstar(graph, start_b, goal_b, coords)
    biaya_b_sebelum = planner_b.get_path().cost
    planner_a.close_edge("e14")
    planner_a.compute_shortest_path()
    assert planner_a.get_path().cost != dijkstra(graph, start_a, goal_a).cost
    assert planner_b.get_path().cost == pytest.approx(biaya_b_sebelum, abs=1e-9)
    assert planner_a.g is not planner_b.g


# --- Pengujian struktur tambahan --------------------------------------------

def test_key_dua_komponen_leksikografis(loaded, coords):
    graph, scenario = loaded
    planner = _dstar(graph, scenario["start"], scenario["goal"], coords)
    key = planner.calculate_key(scenario["goal"])
    assert isinstance(key, tuple) and len(key) == 2
    assert all(isinstance(part, float) for part in key)
    # Komponen = [min(g, rhs) + h + km, min(g, rhs)] (kertas §2).
    best = min(planner.g[scenario["goal"]], planner.rhs[scenario["goal"]])
    assert key[0] == pytest.approx(best + planner.h(scenario["start"], scenario["goal"]) + planner.km)
    assert key[1] == best
    # Perbandingan leksikografis: komponen pertama menentukan lebih dulu.
    assert (1.0, 9.0) < (2.0, 0.0)
    assert (1.0, 1.0) < (1.0, 2.0)


def test_update_vertex_hanya_masukkan_inconsistent(loaded, coords):
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    planner = DStarLite(graph, start, goal, coords)
    # Inisialisasi: rhs(goal) = 0 != g(goal) = inf -> goal masuk U.
    assert goal in planner.U
    assert planner.km == 0.0
    assert planner.g[goal] == math.inf and planner.rhs[goal] == 0.0
    planner.compute_shortest_path()
    # Setelah ComputeShortestPath: start konsisten -> tidak ada di U.
    assert start not in planner.U
    assert planner.g[start] == planner.rhs[start]
    # Hanya node inconsistent yang berada di U.
    for node, key in planner.U.items():
        assert planner.g[node] != planner.rhs[node]
        assert key == planner.calculate_key(node)


def test_get_path_otomatis_compute_setelah_perubahan(loaded, coords):
    """Kontrak: get_path tidak pernah mengembalikan rute basi."""
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    planner = _dstar(graph, start, goal, coords)
    normal = planner.get_path().cost
    planner.close_edge("e14")  # sengaja TIDAK memanggil compute_shortest_path
    hasil = planner.get_path()
    assert hasil.cost == pytest.approx(11.93, abs=1e-9)
    assert hasil.cost != normal


def test_metrik_tersedia_tiga_algoritma(loaded, coords):
    """Metrik queue ops Dijkstra/A* dan counters D* Lite tersedia dan berbeda."""
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    stats_d, stats_a = {}, {}
    dijkstra(graph, start, goal, stats=stats_d)
    astar(graph, start, goal, coordinates=coords, stats=stats_a)
    for stats in (stats_d, stats_a):
        assert {"expanded", "queue_pushes", "queue_pops"} <= set(stats)
        assert stats["queue_pushes"] > 0 and stats["queue_pops"] > 0
    planner = _dstar(graph, start, goal, coords)
    assert {"vertex_updates", "queue_pushes", "queue_pops", "node_diproses"} <= set(
        planner.counters
    )
    assert planner.counters["vertex_updates"] > 0
    # Nama metrik berbeda per aktivitas (dari baris eksperimen nyata).
    baris = tool.jalankan_rangkaian(
        graph, coords, repeats=1, warmup=0, pasangan=konfig.PASANGAN[:1]
    )
    nama = {
        row["algoritma"]: row["penelusuran_nama"]
        for row in baris
        if row["tahap"] == "normal"
    }
    assert nama == {
        "Dijkstra": "dieksplorasi",
        "A*": "dieksplorasi",
        "D* Lite": "diproses",
    }


def test_tanpa_koordinat_heuristik_nol(loaded):
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    planner = _dstar(graph, start, goal, coordinates=None)
    assert planner.heuristic_mode == "nol"
    assert planner.h(start, goal) == 0.0
    hasil = planner.get_path()
    acuan = dijkstra(graph, start, goal)
    assert hasil.cost == pytest.approx(acuan.cost, abs=1e-9)


def test_skenario_tutup_buka_5x_bukan_lebih_murah(loaded, coords):
    """Tahap 4 membuka kembali edge pada 5x — bukan biaya lebih murah."""
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    tahap = tool.rangkaian_targets(graph)
    # Transisi tahap 4: e12/e13/e14 yang tertutup kembali dengan 5x bobot dasar.
    target4 = tahap[3]["targets"]
    assert set(target4) == {"e12", "e13", "e14"}
    for edge_id, target in target4.items():
        assert target == pytest.approx(graph.edge_defs[edge_id][2] * 5)
        assert target > graph.edge_defs[edge_id][2]
    planner = DStarLite(graph, start, goal, coords)
    for idx in (1, 2, 3):
        for edge_id, target in tahap[idx]["targets"].items():
            planner.update_edge_cost(edge_id, target)
        planner.compute_shortest_path()
    hasil = planner.get_path()
    assert hasil.cost == pytest.approx(11.93, abs=1e-9)
    assert hasil.cost > dijkstra(graph, start, goal).cost


def test_eksperimen_tool_cli_berjalan(capsys):
    kode = tool.main(["--repeats", "1", "--warmup", "0", "--hanya", "gerak"])
    keluaran = capsys.readouterr().out
    assert kode == 0
    assert "EKSPERIMEN PERGERAKAN START" in keluaran
    assert "Kesesuaian         : sama (optimal)" in keluaran


def test_pergerakan_start_lengkap(loaded, coords):
    graph, scenario = loaded
    hasil = tool.eksperimen_pergerakan_start(
        graph, coords, scenario["start"], scenario["goal"]
    )
    assert hasil["rute_awal"].cost == pytest.approx(10.74, abs=1e-9)
    assert hasil["posisi"] == hasil["rute_awal"].nodes[1]
    assert hasil["edge_ditutup"] in hasil["sisa_edges"]
    planner = _dstar(graph, scenario["start"], scenario["goal"], coords)
    assert hasil["km_sesudah"] == pytest.approx(
        hasil["km_sebelum"]
        + planner.h(hasil["rute_awal"].nodes[0], hasil["posisi"]),
        abs=1e-12,
    )
    assert hasil["g_dipertahankan"] and hasil["rhs_dipertahankan"]
    assert hasil["u_dipertahankan"]
    assert hasil["setara"]
    assert hasil["rute_baru"] is not None and hasil["rute_acuan"] is not None
    assert hasil["rute_baru"].cost == pytest.approx(hasil["rute_acuan"].cost, abs=1e-9)


def test_determinisme_hasil(loaded, coords):
    """Hasil identik pada pengulangan; urutan eksekusi tidak memengaruhi."""
    graph, scenario = loaded
    start, goal = scenario["start"], scenario["goal"]
    pertama = _dstar(graph, start, goal, coords).get_path()
    # Dijkstra dijalankan di antaranya: hasil D* Lite tetap sama.
    dijkstra(graph, start, goal)
    kedua = _dstar(graph, start, goal, coords).get_path()
    assert pertama.nodes == kedua.nodes
    assert pertama.cost == pytest.approx(kedua.cost, abs=1e-12)
    assert pertama.edges == kedua.edges
