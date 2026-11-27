"""Pengujian payload peta HTML (tools/buat_peta.py) terhadap keluaran simulasi.

Peta adalah artefak perbandingan visual, jadi isinya wajib sama dengan yang
dihitung `run_simulation`: biaya rute awal/alternatif, rute kantor damkar, dan
pemakaian `blocked_edges`. Semua pengujian di sini memakai `with_osm=False`
(tanpa jaringan).
"""
import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tools"))

from pathfinding.io import load_scenario  # noqa: E402
from pathfinding.simulation import DEFAULT_SCENARIO  # noqa: E402


def _load_buat_peta():
    """Impor tools/buat_peta.py sebagai modul (bukan bagian paket)."""
    spec = importlib.util.spec_from_file_location(
        "buat_peta_tools", REPO / "tools" / "buat_peta.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def buat_peta():
    return _load_buat_peta()


@pytest.fixture(scope="module")
def payload(buat_peta):
    return buat_peta.build_payload(DEFAULT_SCENARIO, with_osm=False)


def test_payload_route_costs_match_scenario(payload):
    """Biaya rute awal/alternatif peta = hasil Dijkstra pada skenario yang sama."""
    graph, scenario = load_scenario(DEFAULT_SCENARIO)
    from pathfinding.dijkstra import dijkstra

    initial = dijkstra(graph, scenario["start"], scenario["goal"])
    assert initial is not None
    assert payload["routes"]["initial"]["cost"] == round(initial.cost, 2)
    # Statistik panel memakai alternatif termurah, bukan urutan rencana.
    assert payload["routes"]["alternate"]["cost"] == 11.93


def test_payload_deploy_routes_match_simulation(payload):
    """Rute kantor damkar pada peta (22.09 / 24.11 / 28.99) = keluaran simulasi."""
    costs = {d["from"]: d["cost"] for d in payload["deploy"]}
    assert costs == {
        "pos_damkar_tambahan_barat": 22.09,
        "pos_damkar_tambahan_utara": 28.99,
        "pos_damkar_tambahan_walisongo": 24.11,
    }


def test_payload_respects_blocked_edges(buat_peta, tmp_path):
    """blocked_edges harus dikuatkan di peta seperti pada run_simulation.

    Regresi: build_payload lalu mengabaikan blocked_edges sepenuhnya (rute
    awal dihitung dengan graf penuh), sehingga peta dan simulasi bisa
    menampilkan rute berbeda untuk skenario yang sama.
    """
    scenario = tmp_path / "blocked.yaml"
    scenario.write_text(
        """
metadata: {title: probe blokir}
nodes:
  - {id: A, label: "A", lat: -6.9, lon: 110.4, osm_node: 1}
  - {id: B, label: "B", lat: -6.901, lon: 110.401, osm_node: 2}
  - {id: C, label: "C", lat: -6.902, lon: 110.402, osm_node: 3}
edges:
  - {id: ab, from: A, to: B, weight: 1, road: "Jl. AB"}
  - {id: bc, from: B, to: C, weight: 1, road: "Jl. BC"}
  - {id: ac, from: A, to: C, weight: 5, road: "Jl. AC"}
simulation:
  title: "probe blokir"
  start: A
  goal: C
  blocked_edges: [ab]
  closure_edge: bc
  alternatives: []
""",
        encoding="utf-8",
    )
    payload = buat_peta.build_payload(scenario, with_osm=False)
    # Tanpa blocked_edges rute awal = A->B->C (2); dengan [ab] harus A->C (5).
    assert payload["routes"]["initial"]["cost"] == 5.0


def test_payload_edge_direction_follows_yaml(payload):
    """from -> to pada payload peta harus persis arah YAML skenario."""
    import yaml

    data = yaml.safe_load(
        (DEFAULT_SCENARIO.parent / "pasar_johar_damkar.yaml").read_text(encoding="utf-8")
    )
    yaml_dir = {e["id"]: (e["from"], e["to"]) for e in data["edges"]}
    payload_dir = {e["id"]: (e["from"], e["to"]) for e in payload["edges"]}
    assert payload_dir == yaml_dir


def test_payload_rejects_scenario_without_coordinates(buat_peta):
    """Skenario tanpa jejak peta harus gagal dengan pesan jelas, bukan KeyError.

    Regresi: build_payload lalu mengakses coordinates[node_id] langsung sehingga
    skenario demo (berbasis screenshot, tanpa lat/lon) menampilkan traceback
    KeyError 'pos_damkar_barito'.
    """
    with pytest.raises(SystemExit, match="tidak memiliki koordinat"):
        buat_peta.build_payload(REPO / "data" / "pasar_johar_demo.yaml", with_osm=False)


def test_payload_marks_nodes_traversed_by_station_routes(payload):
    """Node kantor damkar harus berperan pada popup peta karena rute ungu melewatinya.

    Regresi: peran node dihitung sebelum rute kantor damkar, sehingga ketiga
    node logistik tampil tanpa peran (roles kosong) di popup peta padahal
    legenda peta dan bagian 08 simulasi menyatakan rute ungu melewatinya.
    """
    roles = {n["id"]: n["roles"] for n in payload["nodes"]}
    for station in (
        "pos_damkar_tambahan_barat",
        "pos_damkar_tambahan_utara",
        "pos_damkar_tambahan_walisongo",
    ):
        assert "rute kantor damkar" in roles[station], station
    # Tidak ada node tanpa peran pada skenario default (cakupan 36/36).
    assert [node_id for node_id, r in roles.items() if not r] == []
