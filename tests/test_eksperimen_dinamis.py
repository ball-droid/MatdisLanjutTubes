"""Pengujian tools/eksperimen_dinamis.py.

Prinsipnya: seluruh skenario harus dapat dibangun pada salinan graf yang
terisolasi (file data tidak tersentuh), penutupan/pengali bobot benar-benar
diterapkan, Dijkstra dan A* menghasilkan biaya optimal yang sama pada
kondisi yang sama, kasus tujuan tidak terjangkau dilaporkan apa adanya, dan
metrik eksplorasi/waktu tersedia tanpa memengaruhi hasil pencarian.
"""
import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tools"))

from pathfinding.io import load_scenario  # noqa: E402
from pathfinding.simulation import DEFAULT_SCENARIO  # noqa: E402


def _load_tool():
    """Impor tools/eksperimen_dinamis.py sebagai modul (bukan bagian paket).

    Modul didaftarkan ke sys.modules sebelum exec agar resolusi anotasi
    string pada @dataclass (from __future__ import annotations) menemukan
    modulnya.
    """
    spec = importlib.util.spec_from_file_location(
        "eksperimen_dinamis_tools", REPO / "tools" / "eksperimen_dinamis.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def tool():
    return _load_tool()


@pytest.fixture(scope="module")
def loaded():
    graph, scenario = load_scenario(DEFAULT_SCENARIO)
    return graph, scenario


def _run_skenario(tool, loaded, repeats=3, warmup=1, skema=None):
    graph, scenario = loaded
    return tool.jalankan_skenario(
        graph,
        scenario["start"],
        scenario["goal"],
        scenario["coordinates"],
        repeats,
        warmup,
        skema=skema,
    )


# --- 1. Seluruh skenario dapat dibangun -----------------------------------

def test_seluruh_skenario_dapat_dibangun(tool, loaded):
    """Empat skenario default terbangun dengan jumlah edge yang benar."""
    graph, _scenario = loaded
    assert list(tool.SKENARIO) == ["normal", "e14_tertutup", "koridor_utara", "bobot_5x"]
    expected_edges = {"normal": 38, "e14_tertutup": 37, "koridor_utara": 35, "bobot_5x": 38}
    for key, kondisi in tool.SKENARIO.items():
        copy = tool.bangun_graf_eksperimen(graph, kondisi)
        assert len(copy.nodes) == 36
        assert len(copy.edge_ids) == expected_edges[key], key
        # Semua node tetap terdaftar (termasuk yang mungkin terisolasi).
        assert set(copy.nodes) == set(graph.nodes)


def test_skenario_menolak_ruas_tidak_dikenal(tool, loaded):
    graph, _scenario = loaded
    kondisi = tool.Kondisi("uji", "uji", frozenset({"e99"}), {})
    with pytest.raises(ValueError, match="tidak dikenal"):
        tool.bangun_graf_eksperimen(graph, kondisi)
    kondisi_faktor = tool.Kondisi("uji", "uji", frozenset(), {"e99": 2.0})
    with pytest.raises(ValueError, match="tidak dikenal"):
        tool.bangun_graf_eksperimen(graph, kondisi_faktor)
    kondisi_negatif = tool.Kondisi("uji", "uji", frozenset(), {"e12": -1.0})
    with pytest.raises(ValueError, match="harus > 0"):
        tool.bangun_graf_eksperimen(graph, kondisi_negatif)


# --- 2. Penutupan edge benar-benar diterapkan -----------------------------

def test_penutupan_edge_diterapkan(tool, loaded):
    graph, _scenario = loaded
    copy_e14 = tool.bangun_graf_eksperimen(graph, tool.SKENARIO["e14_tertutup"])
    assert "e14" not in copy_e14.edge_ids
    assert all(
        edge.edge_id != "e14"
        for node_id in copy_e14.nodes
        for edge in copy_e14.neighbors(node_id)
    )
    # Graf dasar tidak berubah.
    assert "e14" in graph.edge_ids

    copy_utara = tool.bangun_graf_eksperimen(graph, tool.SKENARIO["koridor_utara"])
    for edge_id in ("e12", "e13", "e14"):
        assert edge_id not in copy_utara.edge_ids
    assert len(copy_utara.edge_ids) == 35


# --- 3. Pengali bobot 5x menghasilkan perubahan bobot yang benar ----------

def test_pengali_bobot_5x_benar(tool, loaded):
    graph, _scenario = loaded
    copy = tool.bangun_graf_eksperimen(graph, tool.SKENARIO["bobot_5x"])
    # 5x bobot asli (bandingkan dengan approksimasi float).
    assert copy.edge_defs["e12"][2] == pytest.approx(2.65 * 5)
    assert copy.edge_defs["e13"][2] == pytest.approx(1.56 * 5)
    assert copy.edge_defs["e14"][2] == pytest.approx(1.06 * 5)
    # Edge lain tidak berubah sama sekali.
    for edge_id, (source, target, weight, road) in graph.edge_defs.items():
        if edge_id in ("e12", "e13", "e14"):
            continue
        assert copy.edge_defs[edge_id] == (source, target, weight, road), edge_id
    # Graf dasar tidak berubah.
    assert graph.edge_defs["e12"][2] == pytest.approx(2.65)
    assert graph.edge_defs["e13"][2] == pytest.approx(1.56)
    assert graph.edge_defs["e14"][2] == pytest.approx(1.06)


# --- 4. Dataset asli tidak berubah setelah eksperimen ---------------------

def test_dataset_asli_tidak_berubah(tool, loaded):
    """Hash file YAML sama sebelum dan sesudah seluruh eksperimen dijalankan."""
    data_path = REPO / "data" / "pasar_johar_damkar.yaml"
    before = hashlib.sha256(data_path.read_bytes()).hexdigest()
    _run_skenario(tool, loaded)
    rows = tool.jalankan_benchmark_pasangan(
        loaded[0], loaded[1]["coordinates"], repeats=2, warmup=0
    )
    assert rows  # eksperimen benar-benar dijalankan
    after = hashlib.sha256(data_path.read_bytes()).hexdigest()
    assert before == after


# --- 5. Dijkstra dan A* menghasilkan biaya optimal yang sama --------------

def test_dijkstra_dan_astar_sama_di_semua_skenario(tool, loaded):
    hasil = _run_skenario(tool, loaded)
    assert list(hasil) == ["normal", "e14_tertutup", "koridor_utara", "bobot_5x"]
    for key, entry in hasil.items():
        d = entry["algoritma"]["Dijkstra"]
        a = entry["algoritma"]["A*"]
        assert d["cost"] is not None and a["cost"] is not None, key
        assert a["cost"] == pytest.approx(d["cost"]), key
        assert a["nodes"] == d["nodes"], key
        assert a["edges"] == d["edges"], key
        assert entry["terjangkau"] is True
        assert entry["status_optimal"] == "ya (A* = Dijkstra)"


def test_hasil_skenario_default_terdokumentasi(tool, loaded):
    """Angka dasar yang dijanjikan tetap: 10,74 normal; 11,93 pasca-gangguan."""
    hasil = _run_skenario(tool, loaded)
    assert hasil["normal"]["algoritma"]["Dijkstra"]["cost"] == pytest.approx(10.74)
    for key in ("e14_tertutup", "koridor_utara", "bobot_5x"):
        cost = hasil[key]["algoritma"]["Dijkstra"]["cost"]
        assert cost == pytest.approx(11.93), key
        delta = hasil[key]["algoritma"]["Dijkstra"]["delta_cost"]
        assert delta == pytest.approx(1.19), key
        pct = hasil[key]["algoritma"]["Dijkstra"]["delta_pct"]
        assert pct == pytest.approx(11.08, abs=0.01), key


def test_koridor_selatan_ditemukan_pada_gangguan_berat(tool, loaded):
    """Skenario 3 tetap punya rute dan menghindari seluruh ruas tertutup."""
    hasil = _run_skenario(tool, loaded)
    entry = hasil["koridor_utara"]
    closed = set(tool.SKENARIO["koridor_utara"].closed)
    for nama in ("Dijkstra", "A*"):
        row = entry["algoritma"][nama]
        assert row["cost"] is not None
        assert closed.isdisjoint(row["edges"]), nama
    # Rute selatan dipakai: melewati node koridor selatan.
    nodes = set(entry["algoritma"]["Dijkstra"]["nodes"])
    assert "simpang_indraprasta_tendean" in nodes
    assert "simpang_kanalsari_tirtoyoso" in nodes


def test_lonjakan_bobot_memindahkan_ke_koridor_lain(tool, loaded):
    """Skenario 4: rute normal (koridor utara) berganti ke jalur lain."""
    hasil = _run_skenario(tool, loaded)
    normal_edges = set(hasil["normal"]["algoritma"]["Dijkstra"]["edges"])
    naik_edges = set(hasil["bobot_5x"]["algoritma"]["Dijkstra"]["edges"])
    # Ruas utara yang dikalikan 5 tidak lagi dipakai rute terbaik.
    assert {"e12", "e13", "e14"} & naik_edges == set()
    assert {"e12", "e13", "e14"} & normal_edges == {"e12", "e13", "e14"}
    # Biaya rute naik dibanding normal.
    assert hasil["bobot_5x"]["algoritma"]["Dijkstra"]["cost"] > hasil["normal"]["algoritma"]["Dijkstra"]["cost"]


# --- 6. Hasil eksperimen beberapa pasangan node konsisten -----------------

def test_benchmark_multipasangan_konsisten(tool, loaded):
    graph, scenario = loaded
    rows = tool.jalankan_benchmark_pasangan(
        graph, scenario["coordinates"], repeats=2, warmup=0
    )
    # 6 pasangan x 4 kondisi x 2 algoritma.
    assert len(rows) == 6 * 4 * 2
    # Seluruh ID pasangan tervalidasi (tidak ada exception saat di atas).
    per_kondisi_pasangan: dict[tuple[str, str], dict[str, dict]] = {}
    for row in rows:
        per_kondisi_pasangan.setdefault(
            (row["kondisi"], row["pasangan"]), {}
        )[row["algoritma"]] = row
    assert len(per_kondisi_pasangan) == 24
    for key, pair in per_kondisi_pasangan.items():
        d, a = pair["Dijkstra"], pair["A*"]
        if d["cost"] is None:
            assert a["cost"] is None, key
            continue
        assert a["cost"] is not None, key
        assert a["cost"] == pytest.approx(d["cost"]), key
        assert a["nodes"] == d["nodes"], key


def test_validasi_id_pasangan_menolak_id_asal(tool, loaded):
    graph, _scenario = loaded
    with pytest.raises(KeyError, match="tidak ditemukan"):
        tool.validasi_pasangan(graph, [("Uji", "node_tidak_ada", "pasar_johar_relokasi")])


# --- 7. Kasus tujuan tidak terjangkau ditangani dengan benar --------------

def test_tujuan_tidak_terjangkau(tool, loaded):
    """Menutup semua ruas menuju tujuan -> dilaporkan tidak terjangkau."""
    graph, scenario = loaded
    goal = scenario["goal"]
    # Cari semua edge yang bersinggungan dengan tujuan.
    goal_edges = {
        edge_id
        for edge_id, (source, target, _weight, _road) in graph.edge_defs.items()
        if goal in (source, target)
    }
    assert goal_edges, "tujuan harus punya edge agar kasus ini valid"
    skema = {
        "normal": tool.SKENARIO["normal"],
        "putus_total": tool.Kondisi(
            "putus_total", "Uji tujuan terputus", frozenset(goal_edges), {}
        ),
    }
    hasil = _run_skenario(tool, loaded, skema=skema)
    entry = hasil["putus_total"]
    assert entry["algoritma"]["Dijkstra"]["cost"] is None
    assert entry["algoritma"]["A*"]["cost"] is None
    assert entry["terjangkau"] is False
    assert entry["status_optimal"] == "tujuan tidak terjangkau"
    # Status optimal tidak pernah mengklaim keberhasilan untuk kasus ini.
    assert "ya" not in entry["status_optimal"]


def test_status_optimal_pada_kondisi_normal(tool):
    assert tool.status_optimal(10.0, 10.0) == ("ya (A* = Dijkstra)", True)
    assert tool.status_optimal(None, None) == ("tujuan tidak terjangkau", False)
    teks, terjangkau = tool.status_optimal(10.0, None)
    # Dijkstra menemukan rute -> tujuan terjangkau, tapi A* gagal = pelanggaran kontrak.
    assert "GAGAL" in teks and terjangkau is True
    teks, terjangkau = tool.status_optimal(None, 10.0)
    assert "GAGAL" in teks and terjangkau is False
    teks, terjangkau = tool.status_optimal(10.0, 11.0)
    assert "tidak" in teks and terjangkau is True


# --- 8. Jumlah node eksplorasi dan metrik waktu tersedia ------------------

def test_metrik_eksplorasi_dan_waktu_tersedia(tool, loaded):
    hasil = _run_skenario(tool, loaded, repeats=3, warmup=1)
    for key, entry in hasil.items():
        assert entry["edge_count"] >= 35, key
        assert entry["build_ns"] > 0, key
        for nama, row in entry["algoritma"].items():
            assert isinstance(row["expanded"], int) and row["expanded"] > 0, (key, nama)
            assert row["mean_ns"] > 0, (key, nama)
            assert 0 < row["min_ns"] <= row["mean_ns"] <= row["max_ns"], (key, nama)
            assert row["repeats"] == 3 and row["warmup"] == 1, (key, nama)
            assert len(row["edges"]) == len(row["nodes"]) - 1, (key, nama)


def test_output_tabel_memuat_kolom_wajib(tool, loaded):
    """Tabel utama memuat kolom yang diminta brief + rute pada detail."""
    hasil = _run_skenario(tool, loaded)
    tabel = tool.tabel_skenario(hasil)
    for kolom in (
        "Skenario",
        "Algoritma",
        "Biaya Rute",
        "Node Dieksplorasi",
        "Waktu Eksekusi",
        "Status Optimal",
    ):
        assert kolom in tabel, kolom
    detail = tool.detail_skenario(hasil)
    assert "rute :" in detail
    assert "ruas :" in detail
    assert "vs normal" in detail


# --- 9. Hasil benchmark tidak bergantung pada urutan eksekusi algoritma ---

def test_hasil_independen_urutan_algoritma(tool, loaded):
    """Jalankan Dijkstra-lalu-A* vs A*-lalu-Dijkstra: hasil identik."""
    graph, scenario = loaded
    coordinates = scenario["coordinates"]
    start, goal = scenario["start"], scenario["goal"]

    def urutan(baris):
        """Jalankan daftar nama algoritma; kembalikan dict hasil per nama."""
        salinan = tool.bangun_graf_eksperimen(graph, tool.SKENARIO["koridor_utara"])
        return {
            nama: tool.jalankan_algoritma(salinan, nama, start, goal, coordinates, 2, 0)
            for nama in baris
        }

    urutan_1 = urutan(("Dijkstra", "A*"))
    urutan_2 = urutan(("A*", "Dijkstra"))
    for nama in ("Dijkstra", "A*"):
        pertama, kedua = urutan_1[nama], urutan_2[nama]
        # Biaya, rute, dan eksplorasi identik tanpa memandang urutan eksekusi.
        assert pertama["cost"] == kedua["cost"], nama
        assert pertama["nodes"] == kedua["nodes"], nama
        assert pertama["expanded"] == kedua["expanded"], nama


def test_algoritma_tidak_dikenal_ditolak(tool, loaded):
    graph, scenario = loaded
    with pytest.raises(ValueError, match="tidak dikenal"):
        tool.jalankan_algoritma(
            graph, "Bellman-Ford", scenario["start"], scenario["goal"],
            scenario["coordinates"], 1, 0,
        )
