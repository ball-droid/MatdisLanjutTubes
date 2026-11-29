"""Entry point simulasi Dijkstra dengan output terminal yang terstruktur."""
from __future__ import annotations

import argparse
import textwrap
from pathlib import Path

from .astar import astar
from .dijkstra import PathResult, dijkstra
from .graph import Graph
from .io import load_scenario
from .rute_alternatif import plan_alternatives

DEMO_SCENARIO = Path(__file__).resolve().parents[2] / "data" / "pasar_johar_demo.yaml"
DEFAULT_SCENARIO = Path(__file__).resolve().parents[2] / "data" / "pasar_johar_damkar.yaml"
WIDTH = 78
ALGORITHMS = {
    "dijkstra": "Dijkstra (baseline / pencarian ulang penuh)",
    "astar": "A* (heuristik haversine admissible / pencarian ulang penuh)",
}


def _search(algorithm, graph, start, goal, blocked, coordinates, stats):
    """Jalankan algoritma pilihan dengan kontrak hasil yang sama."""
    if algorithm == "astar":
        return astar(graph, start, goal, blocked, coordinates=coordinates, stats=stats)
    if algorithm == "dijkstra":
        return dijkstra(graph, start, goal, blocked, stats=stats)
    raise ValueError(f"Algoritma tidak dikenal: {algorithm!r}. Pilihan: {sorted(ALGORITHMS)}.")


def run_simulation(scenario_path: str | Path = DEFAULT_SCENARIO,
                   algorithm: str = "dijkstra") -> int:
    if algorithm not in ALGORITHMS:
        raise ValueError(f"Algoritma tidak dikenal: {algorithm!r}. Pilihan: {sorted(ALGORITHMS)}.")
    graph, scenario = load_scenario(scenario_path)
    start, goal = str(scenario.get("start", "")), str(scenario.get("goal", ""))
    blocked = set(str(item) for item in scenario.get("blocked_edges", []))
    if not start or not goal:
        raise ValueError("Skenario harus menetapkan start dan goal.")

    metadata = scenario.get("metadata", {}) or {}
    unit_label = metadata.get("display_weight_unit", "unit simulasi")
    access_status = scenario.get("access_status", {}) or {}
    coordinates = scenario.get("coordinates", {}) or {}
    facilities = _facility_summary(scenario)
    catalog = _edge_catalog(graph)

    initial_stats: dict = {}
    initial = _search(algorithm, graph, start, goal, blocked, coordinates, initial_stats)
    closure_edge = str(scenario.get("closure_edge") or "")
    # Rute alternatif dihitung dalam kondisi ruas hambatan sudah ditutup.
    search_blocked = set(blocked) | ({closure_edge} if closure_edge else set())

    plans = scenario.get("alternatives") or []
    if not plans and closure_edge:
        # Skenario lama tanpa blok `alternatives`: satu rute alternatif tercepat.
        plans = [{"id": "tercepat", "label": "Rute alternatif", "purpose": "", "waypoints": []}]

    def _leg_search(source: str, target: str) -> PathResult | None:
        return _search(algorithm, graph, source, target, search_blocked, coordinates, {})

    alternatives = plan_alternatives(plans, start, goal, _leg_search) if plans else []
    found = [alt for alt in alternatives if alt["result"] is not None]

    # Rute dari tiap kantor damkar ke pasar (kondisi normal). Dihitung sekali
    # di sini karena dipakai dua kali: peran node pada bagian 03 dan ringkasan
    # pada bagian 08. Tanpa ini, node kantor damkar salah dilabeli "belum
    # dilalui rute" padahal bagian 08 menyatakan rute melewatinya.
    station_pairs: list[tuple[str, PathResult]] = []
    for node_id, _facility in (facilities or {}).get("stations", []):
        route = _search(algorithm, graph, node_id, goal, blocked, coordinates, {})
        if route is not None:
            station_pairs.append((node_id, route))

    _print_header(
        title=str(metadata.get("title", scenario.get("title", "Simulasi Pathfinding"))),
        location=str(metadata.get("location", "Tidak dicantumkan")),
        event_date=_format_date(str(metadata.get("event_date", "Tidak dicantumkan"))),
        node_count=len(graph.nodes),
        edge_count=len(catalog),
    )
    _print_section("01  KONFIGURASI SIMULASI")
    _print_field("Titik awal", graph.nodes.get(start, start))
    _print_field("Titik tujuan", graph.nodes.get(goal, goal))
    _print_field("Algoritma", ALGORITHMS[algorithm])
    _print_field("Model graf", str(metadata.get("graph_type", "tidak berarah (dua arah)")))
    _print_field("Satuan bobot", str(unit_label))
    _print_field("Ruas tertutup sejak awal", ", ".join(sorted(blocked)) if blocked else "Tidak ada")

    _print_sources(metadata)
    alt_routes = [alt["result"] for alt in found if alt["result"] is not None]
    station_only = [route for _node_id, route in station_pairs]
    _print_node_index(graph, start, goal, initial, alt_routes, station_only)
    _print_edge_index(catalog, access_status, unit_label)
    if facilities is not None:
        _print_facilities(facilities)

    if initial is None:
        _print_section("05  RUTE AWAL")
        print("  Rute tidak ditemukan dari titik awal ke tujuan.")
        return 1

    _print_route("05  RUTE AWAL", graph, initial, unit_label, catalog, initial_stats, facilities)

    if closure_edge:
        description = str(
            scenario.get("closure_description", "Ruas ditutup untuk keperluan simulasi.")
        )
        _print_section("06  EVENT: AKSES JALAN TERHAMBAT")
        _print_field("ID ruas", closure_edge)
        if closure_edge in catalog:
            source, target, weight, road = catalog[closure_edge]
            _print_field("Ruas", f"{graph.nodes.get(source, source)} -> {graph.nodes.get(target, target)}")
            _print_field("Keterangan ruas", road if road else "Tidak dicantumkan")
            _print_field("Bobot ruas", f"{weight:g} {unit_label}")
        status = access_status.get(closure_edge)
        if status:
            _print_field("Status akses", status)
        print("  Keterangan :")
        _print_wrapped(description, indent="    ", width=WIDTH - 4)
        print("  Tindakan   : Ruas dikecualikan dari pencarian rute berikutnya.")

        if not found:
            _print_section("07  HASIL SETELAH PENUTUPAN")
            print(f"  Tidak ada rute alternatif setelah ruas {closure_edge} ditutup.")
            return 1
        _print_section(
            f"07  RUTE ALTERNATIF ({len(found)} dari {len(alternatives)} unit damkar)"
        )
        print("  Tiap unit damkar memakai rute BERBEDA; daftar sesuai urutan")
        print("  rencana pada skenario. Rute bertanda titik layanan melewati")
        print("  rumah sakit/kantor polisi.")
        for index, alt in enumerate(alternatives, start=1):
            result = alt["result"]
            title = f"07.{index}  {alt['label']}"
            intro: list[str] = []
            if alt["purpose"]:
                intro.append(alt["purpose"])
            if alt["waypoints"]:
                intro.append("Titik layanan (dilewati rute ini): " + ", ".join(alt["waypoints"]))
            if result is None:
                _print_section(title)
                for line in intro:
                    _print_wrapped(line, indent="  ", width=WIDTH - 2)
                print("  Tidak terjangkau setelah penutupan; unit ini memakai rute lain.")
                continue
            intro.append(
                f"Biaya total: {result.cost:g} {unit_label} | {len(result.edges)} ruas | "
                f"{len(result.nodes)} node"
            )
            _print_route(title, graph, result, unit_label, catalog, None, facilities, intro)

        # Alternatif tercepat = biaya minimum, bukan found[0]: urutan daftar
        # mengikuti urutan rencana pada skenario, tidak dijamin terurut biaya.
        fastest = min(found, key=lambda alt: alt["result"].cost)["result"]
        difference = fastest.cost - initial.cost
        sign = "+" if difference >= 0 else ""
        _print_section("08  RINGKASAN HASIL")
        _print_field("Rute awal", f"{initial.cost:g} {unit_label} | {len(initial.nodes) - 1} ruas")
        for alt in found:
            result = alt["result"]
            detail = f"{result.cost:g} {unit_label} | {len(result.nodes) - 1} ruas"
            if alt["waypoints"]:
                detail += f" | lewat {', '.join(alt['waypoints'])}"
            _print_field(f"Alternatif {alt['id']}", detail)
        _print_field(
            "Perubahan bobot (rute alternatif tercepat)",
            f"{sign}{difference:g} {unit_label}",
        )
        _print_field(
            "Selisih ruas",
            f"{len(fastest.nodes) - len(initial.nodes):+d} ruas",
        )

        # Cakupan: seberapa banyak node yang benar-benar dikunjungi seluruh
        # armada (rute awal + seluruh alternatif + rute dari tiap kantor damkar).
        # Rute stasiun sudah dihitung di awal (station_pairs) dan dipakai juga
        # untuk peran node pada bagian 03, jadi tidak dihitung ulang di sini.
        visited = set(initial.nodes)
        station_routes: list[str] = [
            f"{node_id} -> pasar: {route.cost:g} {unit_label} "
            f"({len(route.nodes) - 1} ruas)"
            for node_id, route in station_pairs
        ]
        visited |= {node for _node_id, route in station_pairs for node in route.nodes}
        for alt in found:
            visited |= set(alt["result"].nodes)
        _print_field(
            "Node unik dikunjungi",
            f"{len(visited)}/{len(graph.nodes)} node (rute awal + {len(found)} alternatif"
            f" + {len(station_routes)} rute kantor damkar)",
        )
        if station_routes:
            print("  Rute dari kantor damkar (kondisi normal):")
            for line in station_routes:
                _print_wrapped(line, indent="    ", width=WIDTH - 4)
        _print_field("Status", "Rute alternatif berhasil ditemukan")

    _print_data_notes(metadata)
    print("\nSimulasi selesai.\n")
    return 0


def _print_header(title: str, location: str, event_date: str, node_count: int, edge_count: int) -> None:
    print("╔" + "═" * (WIDTH - 2) + "╗")
    _print_box_lines("PATHFINDING C  |  DIJKSTRA ENGINE BASE")
    print("╠" + "═" * (WIDTH - 2) + "╣")
    _print_box_lines(title)
    print("╟" + "─" * (WIDTH - 2) + "╢")
    _print_box_lines(f"Lokasi  : {location}")
    _print_box_lines(f"Tanggal : {event_date}")
    _print_box_lines(f"Graf    : {node_count} node | {edge_count} ruas")
    print("╚" + "═" * (WIDTH - 2) + "╝")
    print()


def _print_box_lines(content: str) -> None:
    for line in textwrap.wrap(content, width=WIDTH - 4) or [""]:
        print("║ " + line.ljust(WIDTH - 4) + " ║")


def _format_date(value: str) -> str:
    """Ubah tanggal YYYY-MM-DD menjadi tanggal berbahasa Indonesia."""
    month_names = {
        1: "Januari", 2: "Februari", 3: "Maret", 4: "April",
        5: "Mei", 6: "Juni", 7: "Juli", 8: "Agustus",
        9: "September", 10: "Oktober", 11: "November", 12: "Desember",
    }
    try:
        year, month, day = (int(part) for part in value.split("-"))
        return f"{day} {month_names[month]} {year}"
    except (ValueError, KeyError):
        return value


def _print_section(title: str) -> None:
    print("\n" + "─" * WIDTH)
    print(title)
    print("─" * WIDTH)


def _print_field(label: str, value: str) -> None:
    prefix = f"  {label:<24}: "
    continuation_indent = " " * len(prefix)
    lines = textwrap.wrap(str(value), width=WIDTH - len(prefix)) or [""]
    print(prefix + lines[0])
    for line in lines[1:]:
        print(continuation_indent + line)


def _print_wrapped(content: str, indent: str, width: int) -> None:
    for line in textwrap.wrap(content, width=max(20, width - len(indent))) or [""]:
        print(indent + line)


def _edge_catalog(graph: Graph) -> dict[str, tuple[str, str, float, str]]:
    """Pemetaan ID ruas -> (asal, tujuan, bobot, nama jalan) sesuai urutan YAML.

    Memakai ``graph.edge_defs`` (arah pendaftaran dari YAML), bukan arah
    iterasi adjacency: untuk edge dua arah, iterasi adjacency bergantung pada
    urutan node sehingga from -> to bisa terbalik dari data skenario.
    """
    return {
        edge_id: (source, target, weight, road)
        for edge_id, (source, target, weight, road) in graph.edge_defs.items()
    }


def _print_sources(metadata: dict) -> None:
    _print_section("02  SUMBER BERITA DAN BATAS DATA")
    articles = metadata.get("source_articles") or []
    if isinstance(articles, list) and articles:
        for index, url in enumerate(articles, start=1):
            _print_field(f"Sumber berita {index}", str(url))
    else:
        _print_field("Sumber berita", "Tidak dicantumkan")

    boundary = metadata.get("fact_boundary") or {}
    if isinstance(boundary, dict) and boundary:
        _print_field("Fakta dari berita", str(boundary.get("from_news", "Tidak dicantumkan")))
        _print_field("Model peta / simulasi", str(boundary.get("from_map_model", "Tidak dicantumkan")))
        _print_field(
            "Tidak tersedia dalam berita",
            str(boundary.get("not_available_in_news", "Tidak dicantumkan")),
        )
    else:
        _print_field("Fakta dari berita", str(metadata.get("reported_fact", "Tidak dicantumkan")))


def _node_role(node_id: str, start: str, goal: str,
               initial: PathResult | None, others: list[PathResult],
               stations: list[PathResult]) -> str:
    """Peran node dalam konteks rute damkar pada skenario yang sedang dijalankan.

    `others` memuat seluruh rute alternatif yang berhasil (bukan hanya
    alternatif pertama) dan `stations` memuat rute dari tiap kantor damkar;
    tanpa keduanya node yang hanya dilewati alternatif kedua/ketiga atau rute
    kantor damkar salah dilabeli "belum dilalui rute", bertentangan dengan
    bagian 07/08 dan dengan peta visual.
    """
    roles: list[str] = []
    if node_id == start:
        roles.append("titik awal")
    if node_id == goal:
        roles.append("tujuan")
    if initial and node_id in initial.nodes:
        roles.append("dilalui rute awal")
    if any(node_id in route.nodes for route in others):
        roles.append("dilalui rute alternatif")
    if any(node_id in route.nodes for route in stations):
        roles.append("dilalui rute kantor damkar")
    return ", ".join(roles) if roles else "jaringan pendukung (belum dilalui rute)"


def _facility_summary(scenario: dict) -> dict | None:
    """Ringkas fasilitas node; None bila skenario tidak memuat fasilitas."""
    entries = scenario.get("node_facilities") or {}
    if not entries:
        return None
    summary: dict = {"verified": [], "model": [], "police": [], "stations": [], "by_node": {}}
    for node_id, fields in entries.items():
        facility = fields.get("facility") or {}
        hydrant = fields.get("hydrant")
        kind = facility.get("type")
        summary["by_node"][node_id] = {"hydrant": hydrant, "facility": facility}
        if kind == "police_station":
            summary["police"].append((node_id, facility))
        elif kind == "fire_station":
            summary["stations"].append((node_id, facility))
        if hydrant is not None:
            bucket = "verified" if hydrant.get("verified") else "model"
            summary[bucket].append((node_id, hydrant))
    return summary


def _print_facilities(summary: dict) -> None:
    """Bagian 04B: sumber air (hydrant) dan fasilitas perbekalan di jaringan."""
    _print_section("04B  SUMBER AIR DAN FASILITAS")
    _print_field("Aturan model", "hydrant di setiap node kecuali node kantor polisi")
    verified_text = "; ".join(
        f"{hydrant.get('name', 'tanpa nama')} ({hydrant.get('distance_m')} m dari {node_id})"
        for node_id, hydrant in summary["verified"]
    ) or "tidak ada"
    _print_field(
        "Hydrant terverifikasi OSM",
        f"{len(summary['verified'])} node - {verified_text}",
    )
    _print_field(
        "Hydrant asumsi model",
        f"{len(summary['model'])} node (29 simpang memuat jejak nearest_osm_m; "
        "4 node fasilitas memakai asumsi sumber air di lokasi)",
    )
    for node_id, facility in summary["police"]:
        _print_field("Kantor polisi (tanpa hydrant)", node_id)
        _print_wrapped(
            f"{facility.get('name')} ({facility.get('distance_m')} m dari node) - "
            "tidak memiliki hydrant sesuai aturan model",
            indent="    ",
            width=WIDTH - 4,
        )
    if summary["stations"]:
        print("  Kantor damkar logistik (armada/personel = asumsi model):")
        for node_id, facility in summary["stations"]:
            detail = (
                f"{node_id} - {facility.get('trucks')} mobil, "
                f"{facility.get('personnel')} personel"
            )
            _print_wrapped(detail, indent="    ", width=WIDTH - 4)


def _route_water_report(nodes: list[str], facilities: dict) -> list[str]:
    """Baris 'isi air di rute': berapa node rute punya hydrant, mana yang nyata."""
    on_route = [node_id for node_id in nodes if node_id in facilities["by_node"]]
    with_hydrant = [
        node_id for node_id in on_route
        if facilities["by_node"][node_id].get("hydrant") is not None
    ]
    verified = [
        node_id for node_id in with_hydrant
        if facilities["by_node"][node_id]["hydrant"].get("verified")
    ]
    police = [
        node_id for node_id in on_route
        if facilities["by_node"][node_id].get("facility", {}).get("type") == "police_station"
    ]
    lines = [
        f"{len(with_hydrant)}/{len(nodes)} node rute ber-hydrant (isi air di node tersebut)"
    ]
    if verified:
        detail = "; ".join(
            f"{facilities['by_node'][node_id]['hydrant'].get('name', 'tanpa nama')} "
            f"@ {node_id} ({facilities['by_node'][node_id]['hydrant'].get('distance_m')} m)"
            for node_id in verified
        )
        lines.append(f"terverifikasi OSM: {detail}")
    else:
        lines.append("tanpa hydrant terverifikasi OSM di rute ini")
    if police:
        lines.append("melewati kantor polisi tanpa hydrant: " + ", ".join(police))
    return lines


def _print_node_index(graph: Graph, start: str, goal: str,
                      initial: PathResult | None, alt_routes: list[PathResult],
                      station_routes: list[PathResult]) -> None:
    _print_section(f"03  DAFTAR NODE ({len(graph.nodes)} node)")
    for index, (node_id, label) in enumerate(graph.nodes.items(), start=1):
        role = _node_role(node_id, start, goal, initial, alt_routes, station_routes)
        print(f"  {index:02d}. {node_id} · {role}")
        if label != node_id:
            _print_wrapped(label, indent="       ", width=WIDTH - 2)


def _print_edge_index(catalog: dict[str, tuple[str, str, float, str]],
                      access_status: dict[str, str], unit_label: str) -> None:
    _print_section(f"04  DAFTAR RUAS JALAN ({len(catalog)} ruas)")
    for edge_id in sorted(catalog):
        source, target, weight, road = catalog[edge_id]
        print(f"  {edge_id} · {source} -> {target}")
        detail = f"{weight:g} {unit_label}" + (f" · {road}" if road else "")
        _print_wrapped(detail, indent="       ", width=WIDTH - 2)
        status = access_status.get(edge_id)
        if status:
            _print_wrapped(f"status akses: {status}", indent="       ", width=WIDTH - 2)


def _print_route(title: str, graph: Graph, result: PathResult,
                 unit_label: str, catalog: dict[str, tuple[str, str, float, str]],
                 stats: dict | None = None, facilities: dict | None = None,
                 intro: list[str] | None = None) -> None:
    _print_section(title)
    for line in intro or []:
        _print_wrapped(line, indent="  ", width=WIDTH - 2)
    streets: list[str] = []
    nodes = result.nodes
    for index, node_id in enumerate(nodes):
        label = graph.nodes.get(node_id, node_id)
        print(f"  {index + 1:02d}. {label}")
        if index > 0:
            edge_id = result.edges[index - 1]
            _, _, weight, road_name = catalog[edge_id]
            if road_name:
                detail = f"Lewat {edge_id} · {road_name} · {weight:g} {unit_label}"
                if road_name not in streets:
                    streets.append(road_name)
            else:
                detail = f"Lewat {edge_id} · {weight:g} {unit_label}"
            for detail_line in textwrap.wrap(detail, width=WIDTH - 9):
                print("       " + detail_line)
        if index == 0:
            print("       [TITIK AWAL]")
        elif index == len(nodes) - 1:
            print("       [TUJUAN]")
        if index < len(nodes) - 1:
            print("       │")
            print("       ▼")
    print("\n  Total bobot : " + f"{result.cost:g} {unit_label}")
    print(f"  Jumlah ruas : {max(0, len(nodes) - 1)}")
    if stats is not None and "expanded" in stats:
        print(f"  Node dieksplorasi : {stats['expanded']} (pembanding Dijkstra vs A*)")
    if facilities is not None:
        print("  Sumber air di rute:")
        for line in _route_water_report(nodes, facilities):
            _print_wrapped(line, indent="    ", width=WIDTH - 4)
    if streets:
        print("\n  JALUR DAMKAR (urutan jalan yang dilalui)")
        sequence = "  ->  ".join(streets)
        _print_wrapped(sequence, indent="    ", width=WIDTH - 2)


def _print_data_notes(metadata: dict) -> None:
    _print_section("09  CATATAN VALIDITAS DATA")
    note = str(
        metadata.get(
            "data_note",
            "Graf dan pembagian bobot tiap ruas merupakan model demonstrasi berdasarkan "
            "screenshot peta. Total durasi diselaraskan dengan angka yang tampak pada peta; "
            "bukan hasil pengukuran GIS atau waktu aktual masing-masing ruas. Validasi "
            "topologi dan ruas penutupan tetap diperlukan.",
        )
    )
    _print_wrapped(note, indent="  ", width=WIDTH - 2)

    verification = metadata.get("verification") or {}
    if isinstance(verification, dict) and verification:
        checked_on = verification.get("checked_on")
        _print_field("Terverifikasi", f"pemeriksaan {checked_on}" if checked_on else "ada")
        for key, value in verification.items():
            if key == "checked_on":
                continue
            _print_wrapped(f"- {value}", indent="      ", width=WIDTH - 6)

    not_verified = metadata.get("not_verified") or []
    if isinstance(not_verified, list) and not_verified:
        print("  Belum diverifikasi:")
        for item in not_verified:
            _print_wrapped(f"- {item}", indent="      ", width=WIDTH - 6)


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulasi pencarian rute Dijkstra/A*.")
    parser.add_argument("--scenario", default=str(DEFAULT_SCENARIO), help="Path file YAML skenario.")
    parser.add_argument(
        "--algorithm", default="dijkstra", choices=sorted(ALGORITHMS),
        help="Algoritma pencarian rute (default: dijkstra).",
    )
    args = parser.parse_args()
    raise SystemExit(run_simulation(args.scenario, algorithm=args.algorithm))


if __name__ == "__main__":
    main()
