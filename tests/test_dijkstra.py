import pytest
from pathfinding.dijkstra import dijkstra, reroute_after_closure
from pathfinding.graph import Graph
from pathfinding.io import load_scenario
from pathfinding.simulation import DEFAULT_SCENARIO, DEMO_SCENARIO


def make_graph() -> Graph:
    graph = Graph()
    for node in ["A", "B", "C", "D"]:
        graph.add_node(node)
    graph.add_edge("A", "B", 1, "ab")
    graph.add_edge("B", "D", 5, "bd")
    graph.add_edge("A", "C", 2, "ac")
    graph.add_edge("C", "D", 1, "cd")
    return graph


def test_finds_shortest_weight_path():
    result = dijkstra(make_graph(), "A", "D")
    assert result is not None
    assert result.nodes == ["A", "C", "D"]
    assert result.cost == 3


def test_closed_edge_is_not_used():
    result = reroute_after_closure(make_graph(), "A", "D", {"cd"})
    assert result is not None
    assert result.nodes == ["A", "B", "D"]
    assert result.cost == 6


def test_returns_none_when_no_route():
    graph = Graph()
    graph.add_node("A")
    graph.add_node("B")
    assert dijkstra(graph, "A", "B") is None


def test_start_equals_goal():
    result = dijkstra(make_graph(), "A", "A")
    assert result is not None
    assert result.nodes == ["A"]
    assert result.cost == 0


def test_unknown_node_raises_key_error():
    with pytest.raises(KeyError):
        dijkstra(make_graph(), "X", "D")


def test_negative_weight_is_rejected():
    graph = Graph()
    graph.add_node("A")
    graph.add_node("B")
    with pytest.raises(ValueError):
        graph.add_edge("A", "B", -1, "negative")


def test_pasar_johar_main_route_matches_map_time_estimate():
    graph, scenario = load_scenario(DEMO_SCENARIO)
    result = dijkstra(graph, scenario["start"], scenario["goal"])
    assert result is not None
    assert result.nodes == [
        "pos_damkar_barito",
        "koridor_keluar_barito",
        "simpang_rute_utama",
        "simpang_pendekat_pasar",
        "akses_utara_terhambat",
        "akses_selatan_pasar",
        "titik_kebakaran_blok_f",
    ]
    # Bobot dibagi secara simulatif agar jumlahnya sejalan dengan label 9 menit pada screenshot.
    assert result.cost == pytest.approx(9.0)


def test_pasar_johar_reroutes_around_annotated_blockage():
    graph, scenario = load_scenario(DEMO_SCENARIO)
    result = reroute_after_closure(
        graph, scenario["start"], scenario["goal"], {scenario["closure_edge"]}
    )
    assert result is not None
    assert result.nodes == [
        "pos_damkar_barito",
        "koridor_keluar_barito",
        "simpang_rute_utama",
        "simpang_pendekat_pasar",
        "jalan_lingkungan_barat_utara",
        "jalan_lingkungan_barat_tengah",
        "jalan_lingkungan_barat_selatan",
        "titik_kebakaran_blok_f",
    ]
    # Waktu alternatif 10 menit adalah estimasi dari anotasi peta, bukan hasil ukur per ruas.
    assert result.cost == pytest.approx(10.0)


def test_demo_yaml_has_ten_edges_and_ten_nodes():
    graph, _ = load_scenario(DEMO_SCENARIO)
    assert len(graph.nodes) == 10
    edge_ids = {edge.edge_id for node_id in graph.nodes for edge in graph.neighbors(node_id)}
    assert edge_ids == {f"e{i:02d}" for i in range(1, 11)}


def test_reference_style_execution_plan_yaml_is_supported(tmp_path):
    path = tmp_path / "reference_case.yaml"
    path.write_text(
        """case_id: ref_case
title: Contoh referensi
nodes:
  - {id: 0, label: Start}
  - {id: 1, label: Goal}
edges:
  - {from: 0, to: 1, weight: 2}
execution_plan:
  start_node: 0
  goal_node: 1
  events: []
""",
        encoding="utf-8",
    )
    graph, scenario = load_scenario(path)
    result = dijkstra(graph, scenario["start"], scenario["goal"])
    assert result is not None
    assert result.nodes == ["0", "1"]
    assert result.cost == 2
    assert len(list(graph.neighbors("1"))) == 0  # directed, seperti DiGraph referensi


# --- Skenario damkar berbasis jaringan jalan asli (OpenStreetMap) ---


def _street_sequence(graph, nodes):
    """Urutan nama jalan yang dilalui rute tersebut."""
    streets = []
    for source, target in zip(nodes, nodes[1:]):
        edge = next(e for e in graph.neighbors(source) if e.target == target)
        if edge.road_name and edge.road_name not in streets:
            streets.append(edge.road_name)
    return streets


def test_damkar_scenario_uses_default_and_has_thirty_six_nodes():
    graph, scenario = load_scenario(DEFAULT_SCENARIO)
    assert DEFAULT_SCENARIO.name == "pasar_johar_damkar.yaml"
    # 31 simpang jalan + 3 kantor damkar + rumah sakit + kantor polisi Polda.
    assert len(graph.nodes) == 36
    edge_ids = {edge.edge_id for node_id in graph.nodes for edge in graph.neighbors(node_id)}
    # 33 ruas jalan + 5 koneksi fasilitas ke jaringan.
    assert len(edge_ids) == 38
    assert scenario["start"] == "pos_damkar_madukoro"
    assert scenario["goal"] == "pasar_johar_relokasi"
    # Tiap unit damkar mendapat rute alternatifnya sendiri.
    assert [alt["id"] for alt in scenario["alternatives"]] == [
        "selatan_kawalan_polisi",
        "bantuan_ambulance",
        "kawalan_polda_akses_tirtoyoso",
    ]


def test_damkar_every_edge_has_street_name_and_positive_weight():
    graph, _ = load_scenario(DEFAULT_SCENARIO)
    seen = set()
    for node_id in graph.nodes:
        for edge in graph.neighbors(node_id):
            if edge.edge_id in seen:
                continue
            seen.add(edge.edge_id)
            assert edge.weight > 0
            if edge.edge_id.startswith("e_log"):
                # Edge koneksi kantor damkar: nama jalan belum terverifikasi di OSM.
                assert edge.road_name, edge.edge_id
            else:
                assert edge.road_name.startswith("Jl. "), edge.edge_id
    assert len(seen) == 38


def test_damkar_initial_route_follows_northern_corridor():
    graph, scenario = load_scenario(DEFAULT_SCENARIO)
    result = dijkstra(graph, scenario["start"], scenario["goal"])
    assert result is not None
    assert result.nodes[0] == "pos_damkar_madukoro"
    assert result.nodes[-1] == "pasar_johar_relokasi"
    assert result.cost == pytest.approx(10.74, abs=0.05)
    streets = _street_sequence(graph, result.nodes)
    # Damkar keluar lewat Jl. Madukoro, lalu arteri utara: Sudirman - Pandanaran -
    # Pekunden - Panjaitan - Kartini - Barito.
    assert "Jl. Pandanaran" in streets
    assert "Jl. Mayjend. D.I. Panjaitan" in streets
    assert streets[-1] == "Jl. Barito"


def test_damkar_reroutes_to_southern_corridor_when_barito_access_blocked():
    graph, scenario = load_scenario(DEFAULT_SCENARIO)
    result = reroute_after_closure(
        graph, scenario["start"], scenario["goal"], {scenario["closure_edge"]}
    )
    assert result is not None
    assert result.cost == pytest.approx(11.93, abs=0.05)
    assert result.cost > 10.74  # memutar lebih jauh
    streets = _street_sequence(graph, result.nodes)
    # Akses Jl. Barito terputus -> damkar memutar lewat koridor selatan.
    assert "Jl. Barito" not in streets
    for expected in ("Jl. Indraprasta", "Jl. Kapten Piere Tendean", "Jl. Petudungan",
                     "Jl. Bugangan", "Jl. Tirtoyoso V"):
        assert expected in streets, expected
    # Jumlah simpang yang dilewati lebih banyak dari rute awal.
    assert len(result.nodes) == 18


def test_damkar_simulation_runs_and_prints_damkar_route(capsys):
    from pathfinding.simulation import run_simulation

    assert run_simulation(DEFAULT_SCENARIO) == 0
    output = capsys.readouterr().out
    assert "JALUR DAMKAR" in output
    assert "Jl. Pandanaran" in output
    assert "Rute alternatif berhasil ditemukan" in output


# --- Validasi struktur graf dan data skenario ---


def _write_scenario(tmp_path, text):
    path = tmp_path / "case.yaml"
    path.write_text(text, encoding="utf-8")
    return path


VALID_SCENARIO = """
nodes:
  - id: A
    label: "A"
  - id: B
    label: "B"
edges:
  - id: ab
    from: A
    to: B
    weight: 1
simulation:
  title: "kasus uji"
  start: A
  goal: B
  blocked_edges: []
  closure_edge: ab
"""


def test_graph_rejects_duplicate_node_id():
    graph = Graph()
    graph.add_node("A")
    with pytest.raises(ValueError, match="duplikat"):
        graph.add_node("A")


def test_graph_rejects_non_finite_weight():
    graph = Graph()
    graph.add_node("A")
    graph.add_node("B")
    with pytest.raises(ValueError, match="finite"):
        graph.add_edge("A", "B", float("nan"), "nan_edge")
    with pytest.raises(ValueError, match="finite"):
        graph.add_edge("A", "B", float("inf"), "inf_edge")


def test_graph_rejects_unknown_node_and_empty_edge_id():
    graph = Graph()
    graph.add_node("A")
    with pytest.raises(ValueError, match="tidak dikenal"):
        graph.add_edge("A", "Z", 1, "az")
    graph.add_node("B")
    with pytest.raises(ValueError, match="ID edge"):
        graph.add_edge("A", "B", 1, "")


def test_graph_rejects_non_boolean_directed_flag():
    graph = Graph()
    graph.add_node("A")
    graph.add_node("B")
    with pytest.raises(ValueError, match="boolean"):
        graph.add_edge("A", "B", 1, "ab", directed="ya")  # type: ignore[arg-type]


def test_loader_reports_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError, match="tidak ditemukan"):
        load_scenario(tmp_path / "tidak_ada.yaml")


def test_loader_rejects_duplicate_node_id(tmp_path):
    text = VALID_SCENARIO.replace("  - id: B\n    label: \"B\"\n", "  - id: A\n    label: \"duplikat\"\n")
    with pytest.raises(ValueError, match="duplikat"):
        load_scenario(_write_scenario(tmp_path, text))


def test_loader_rejects_negative_and_non_numeric_weight(tmp_path):
    negative = VALID_SCENARIO.replace("weight: 1", "weight: -1")
    with pytest.raises(ValueError, match="non-negatif"):
        load_scenario(_write_scenario(tmp_path, negative))
    teks = VALID_SCENARIO.replace("weight: 1", "weight: \"satu\"")
    with pytest.raises(ValueError, match="angka"):
        load_scenario(_write_scenario(tmp_path, teks))


def test_loader_rejects_unknown_start_goal_and_closure(tmp_path):
    salah_goal = VALID_SCENARIO.replace("goal: B", "goal: Z")
    with pytest.raises(ValueError, match="Node goal"):
        load_scenario(_write_scenario(tmp_path, salah_goal))
    salah_closure = VALID_SCENARIO.replace("closure_edge: ab", "closure_edge: xy")
    with pytest.raises(ValueError, match="closure_edge"):
        load_scenario(_write_scenario(tmp_path, salah_closure))
    salah_block = VALID_SCENARIO.replace("blocked_edges: []", "blocked_edges: [xy]")
    with pytest.raises(ValueError, match="blocked_edges"):
        load_scenario(_write_scenario(tmp_path, salah_block))


def test_loader_rejects_scenario_without_simulation_block(tmp_path):
    text = VALID_SCENARIO.split("simulation:")[0]
    with pytest.raises(ValueError, match="simulation"):
        load_scenario(_write_scenario(tmp_path, text))


def test_loader_rejects_incomplete_map_fields(tmp_path):
    text = VALID_SCENARIO.replace(
        "  - id: A\n    label: \"A\"\n",
        "  - id: A\n    label: \"A\"\n    lat: -6.9\n    lon: 110.4\n",
    )
    with pytest.raises(ValueError, match="Field peta"):
        load_scenario(_write_scenario(tmp_path, text))


def test_loader_rejects_partial_map_fields_on_some_nodes(tmp_path):
    """Field peta parsial (hanya sebagian node) harus ditolak, bukan lolos diam-diam.

    Regresi: pemeriksaan lama hanya menyatukan field antar node, sehingga
    skenario dengan satu node berkoordinat dan node lain kosong tetap lolos;
    koordinat lalu dibuang senyap oleh _collect_coordinates (heuristik A* mati)
    dan tools/buat_peta.py gagal KeyError.
    """
    parsial = VALID_SCENARIO.replace(
        "  - id: A\n    label: \"A\"\n",
        "  - id: A\n    label: \"A\"\n"
        "    lat: -6.9\n    lon: 110.4\n    osm_node: 123\n",
    )
    with pytest.raises(ValueError, match="Field peta"):
        load_scenario(_write_scenario(tmp_path, parsial))


def test_loader_rejects_bad_access_status_and_directed_type(tmp_path):
    bad_status = VALID_SCENARIO.replace(
        "    weight: 1\n", "    weight: 1\n    access_status: \"  \"\n"
    )
    with pytest.raises(ValueError, match="access_status"):
        load_scenario(_write_scenario(tmp_path, bad_status))
    bad_directed = VALID_SCENARIO.replace(
        "    weight: 1\n", "    weight: 1\n    directed: \"ya\"\n"
    )
    with pytest.raises(ValueError, match="directed"):
        load_scenario(_write_scenario(tmp_path, bad_directed))


def test_both_project_scenarios_pass_validation():
    """Skenario resmi proyek harus lolos seluruh pemeriksaan struktur."""
    for path in (DEFAULT_SCENARIO, DEMO_SCENARIO):
        graph, scenario = load_scenario(path)
        assert graph.has_node(scenario["start"])
        assert graph.has_node(scenario["goal"])
        assert scenario["closure_edge"] in graph.edge_ids
        assert len(graph.edge_ids) > 0


# --- Penelusuran rute dan skenario penutupan (tahap algoritma) ---


def test_route_edges_trace_nodes_and_sum_to_cost():
    """Tiap rute mencatat ruas yang dilalui; jumlah bobotnya = total rute."""
    for path in (DEFAULT_SCENARIO, DEMO_SCENARIO):
        graph, scenario = load_scenario(path)
        result = dijkstra(graph, scenario["start"], scenario["goal"])
        assert result is not None
        assert len(result.edges) == len(result.nodes) - 1
        total = 0.0
        for source, target, edge_id in zip(
            result.nodes, result.nodes[1:], result.edges
        ):
            edge = next(
                e for e in graph.neighbors(source)
                if e.target == target and e.edge_id == edge_id
            )
            total += edge.weight
        assert total == pytest.approx(result.cost)


def test_closing_unknown_edge_is_rejected():
    with pytest.raises(ValueError, match="tidak dikenal"):
        dijkstra(make_graph(), "A", "D", {"bukan_edge"})
    with pytest.raises(ValueError, match="tidak dikenal"):
        reroute_after_closure(make_graph(), "A", "D", {"bukan_edge"})


def test_closure_that_disconnects_goal_returns_none():
    """Bila penutupan memutus akses, program harus melaporkan tanpa rute."""
    graph = Graph()
    for node in ("A", "B", "C"):
        graph.add_node(node)
    graph.add_edge("A", "B", 1, "ab")
    graph.add_edge("B", "C", 1, "bc")
    assert dijkstra(graph, "A", "C") is not None
    assert reroute_after_closure(graph, "A", "C", {"bc"}) is None


def test_zero_length_route_has_no_edges():
    result = dijkstra(make_graph(), "A", "A")
    assert result is not None
    assert result.edges == []
    assert result.cost == 0


# --- Pengujian akhir: keluaran simulasi, skenario tanpa alternatif, benchmark ---


def test_simulation_lists_every_node_and_edge(capsys):
    from pathfinding.simulation import run_simulation

    assert run_simulation(DEFAULT_SCENARIO) == 0
    output = capsys.readouterr().out
    graph, _ = load_scenario(DEFAULT_SCENARIO)
    assert "DAFTAR NODE (36 node)" in output
    assert "DAFTAR RUAS JALAN (38 ruas)" in output
    for node_id in graph.nodes:
        assert node_id in output, node_id
    for edge_id in graph.edge_ids:
        assert edge_id in output, edge_id


def test_edge_catalog_direction_matches_yaml():
    """from -> to pada katalog harus persis arah YAML, bukan arah iterasi adjacency.

    Regresi: katalog lama dibangun dari iterasi adjacency sehingga 6 edge dua
    arah (e33, e_log01..e_log05) tampil terbalik di daftar ruas dan popup peta.
    """
    import yaml as _yaml
    from pathfinding.simulation import _edge_catalog

    data = _yaml.safe_load(
        (DEFAULT_SCENARIO.parent / "pasar_johar_damkar.yaml").read_text(encoding="utf-8")
    )
    graph, _ = load_scenario(DEFAULT_SCENARIO)
    catalog = _edge_catalog(graph)
    for edge in data["edges"]:
        source, target = catalog[edge["id"]][:2]
        assert (source, target) == (edge["from"], edge["to"]), edge["id"]


def test_simulation_node_roles_cover_every_route(capsys):
    """Peran node pada bagian 03 harus memakai SEMUA rute, bukan hanya alternatif pertama.

    Regresi: node yang hanya dilewati alternatif kedua/ketiga (rumah sakit,
    Polda, Tirtoyoso XI) atau rute kantor damkar sebelumnya dilabeli
    "jaringan pendukung (belum dilalui rute)" — bertentangan dengan bagian
    07/08 pada keluaran yang sama dan dengan peta visual.
    """
    from pathfinding.simulation import run_simulation

    assert run_simulation(DEFAULT_SCENARIO) == 0
    output = capsys.readouterr().out
    node_section = output.split("03  DAFTAR NODE")[1].split("04  DAFTAR RUAS")[0]
    assert "belum dilalui rute" not in node_section
    assert "rumah_sakit_kariadi · dilalui rute alternatif" in node_section
    assert "polisi_polda_jateng · dilalui rute alternatif" in node_section
    assert "simpang_tirtoyoso_xi · dilalui rute alternatif" in node_section
    assert "pos_damkar_tambahan_barat · dilalui rute kantor damkar" in node_section
    assert "pos_damkar_tambahan_utara · dilalui rute kantor damkar" in node_section
    assert "pos_damkar_tambahan_walisongo · dilalui rute kantor damkar" in node_section


def test_simulation_prints_sources_and_fact_boundary(capsys):
    from pathfinding.simulation import run_simulation

    assert run_simulation(DEFAULT_SCENARIO) == 0
    output = capsys.readouterr().out
    assert "SUMBER BERITA DAN BATAS DATA" in output
    assert "semarang.bisnis.com" in output
    assert "jateng.antaranews.com" in output
    assert "Tidak tersedia dalam berita" in output
    assert "CATATAN VALIDITAS DATA" in output
    assert "Belum diverifikasi" in output


def test_simulation_reports_missing_alternative_route(tmp_path, capsys):
    """Skenario tanpa jalur alternatif harus dilaporkan, bukan dianggap berhasil."""
    from pathfinding.simulation import run_simulation

    path = tmp_path / "putus.yaml"
    path.write_text(
        """
nodes:
  - {id: A, label: "A"}
  - {id: B, label: "B"}
  - {id: C, label: "C"}
edges:
  - {id: ab, from: A, to: B, weight: 1, road: "Jl. AB"}
  - {id: bc, from: B, to: C, weight: 1, road: "Jl. BC"}
simulation:
  title: "kasus putus"
  start: A
  goal: C
  blocked_edges: []
  closure_edge: bc
  closure_description: "ruas satu-satunya menuju tujuan"
""",
        encoding="utf-8",
    )
    assert run_simulation(path) == 1
    output = capsys.readouterr().out
    assert "Tidak ada rute alternatif setelah ruas bc ditutup" in output


def test_simulation_reports_missing_initial_route(tmp_path, capsys):
    from pathfinding.simulation import run_simulation

    path = tmp_path / "terpisah.yaml"
    path.write_text(
        """
nodes:
  - {id: A, label: "A"}
  - {id: B, label: "B"}
  - {id: C, label: "C"}
edges:
  - {id: ab, from: A, to: B, weight: 1}
simulation:
  title: "dua komponen"
  start: A
  goal: C
  blocked_edges: []
""",
        encoding="utf-8",
    )
    assert run_simulation(path) == 1
    output = capsys.readouterr().out
    assert "Rute tidak ditemukan dari titik awal ke tujuan" in output
    # Nomor bagian harus konsisten dengan skema (05 = RUTE AWAL; 03 = DAFTAR
    # NODE yang sudah dicetak sebelumnya), bukan "03 RUTE AWAL".
    assert "05  RUTE AWAL" in output
    assert "03  RUTE AWAL" not in output


def test_simulation_runs_for_demo_scenario(capsys):
    from pathfinding.simulation import run_simulation

    assert run_simulation(DEMO_SCENARIO) == 0
    output = capsys.readouterr().out
    assert "pos_damkar_barito" in output
    assert "e05" in output


def test_benchmark_measures_dijkstra_on_default_scenario():
    from pathfinding.benchmark import benchmark

    result = benchmark(DEFAULT_SCENARIO, repeats=20)
    assert result["repeats"] == 20
    assert result["mean_ms"] >= 0
    assert result["min_ms"] <= result["max_ms"]


def test_benchmark_rejects_non_positive_repeats():
    from pathfinding.benchmark import benchmark

    with pytest.raises(ValueError, match="pengulangan"):
        benchmark(DEFAULT_SCENARIO, repeats=0)
