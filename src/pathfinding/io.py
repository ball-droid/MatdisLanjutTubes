"""Pembaca YAML untuk skenario graf jalan.

Seluruh pemeriksaan struktur dilakukan di sini supaya data yang tidak valid
(ID duplikat, bobot negatif/tidak finite, node atau ruas yang tidak dikenal,
referensi skenario yang menggantung) ditolak saat pemuatan dengan pesan yang
menunjuk sumber masalahnya, bukan muncul sebagai hasil rute yang menyesatkan.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any
import yaml
from .graph import Graph

_MAP_FIELDS = {"lat", "lon", "osm_node"}
_PETA_TRACE_FIELDS = {"osm_node", "osm_way"}
_FACILITY_TYPES = {"fire_station", "police_station", "hospital"}


def _validate_facilities(items: list[Any], metadata: dict[str, Any]) -> None:
    """Validasi fasilitas node: hydrant, kantor polisi, dan kantor damkar.

    Aturan model proyek: bila metadata menandai ``facilities: true``, SETIAP
    node wajib memiliki hydrant kecuali node kantor polisi - dan node kantor
    polisi justru dilarang memiliki hydrant. Data terverifikasi peta wajib
    menyebut ``osm_node``/``osm_way``; data asumsi model wajib menyebut
    ``source`` supaya tidak terbaca sebagai fakta peta.
    """
    if "facilities" in metadata and not isinstance(metadata["facilities"], bool):
        raise ValueError("Field metadata 'facilities' harus boolean.")
    enforce = bool(metadata.get("facilities", False))

    for item in items:
        if not isinstance(item, dict) or "id" not in item:
            continue  # struktur dasar sudah divalidasi _load_nodes
        node_id = str(item["id"]).strip()
        facility = item.get("facility")
        hydrant = item.get("hydrant")
        if facility is not None:
            _validate_facility(facility, node_id)
        if hydrant is not None:
            _validate_hydrant(hydrant, node_id)
        if not enforce:
            continue
        is_police = isinstance(facility, dict) and facility.get("type") == "police_station"
        if is_police and hydrant is not None:
            raise ValueError(
                f"Node {node_id!r} bertipe kantor polisi dan tidak boleh memiliki hydrant."
            )
        if not is_police and hydrant is None:
            raise ValueError(
                f"Node {node_id!r} wajib memiliki hydrant (aturan model: hydrant di "
                "setiap node kecuali node kantor polisi)."
            )


def _validate_hydrant(value: Any, node_id: str) -> None:
    if not isinstance(value, dict):
        raise ValueError(f"Field 'hydrant' node {node_id!r} harus object/dictionary.")
    if not isinstance(value.get("verified"), bool):
        raise ValueError(f"Field 'hydrant.verified' node {node_id!r} harus boolean.")
    distance = value.get("distance_m")
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or float(distance) < 0:
        raise ValueError(
            f"Field 'hydrant.distance_m' node {node_id!r} harus angka >= 0, diterima: {distance!r}."
        )
    nearest = value.get("nearest_osm_m")
    if nearest is not None and (
        isinstance(nearest, bool) or not isinstance(nearest, (int, float)) or nearest < 0
    ):
        raise ValueError(
            f"Field 'hydrant.nearest_osm_m' node {node_id!r} harus angka >= 0, diterima: {nearest!r}."
        )
    if value["verified"]:
        if "osm_node" not in value:
            raise ValueError(
                f"Hydrant terverifikasi pada node {node_id!r} wajib menyebut 'osm_node'."
            )
    else:
        source = value.get("source")
        if not isinstance(source, str) or not source.strip():
            raise ValueError(
                f"Hydrant asumsi model pada node {node_id!r} wajib menyebut 'source' "
                "agar tidak terbaca sebagai fakta peta."
            )


def _validate_facility(value: Any, node_id: str) -> None:
    if not isinstance(value, dict):
        raise ValueError(f"Field 'facility' node {node_id!r} harus object/dictionary.")
    kind = value.get("type")
    if kind not in _FACILITY_TYPES:
        raise ValueError(
            f"Field 'facility.type' node {node_id!r} harus salah satu "
            f"{sorted(_FACILITY_TYPES)}, diterima: {kind!r}."
        )
    if not isinstance(value.get("verified"), bool):
        raise ValueError(f"Field 'facility.verified' node {node_id!r} harus boolean.")
    if kind == "fire_station":
        for field_name in ("trucks", "personnel"):
            count = value.get(field_name)
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                raise ValueError(
                    f"Kantor damkar pada node {node_id!r} wajib memuat '{field_name}' "
                    f"berupa bilangan bulat >= 0, diterima: {count!r}."
                )
    elif kind == "hospital":
        ambulances = value.get("ambulances")
        if isinstance(ambulances, bool) or not isinstance(ambulances, int) or ambulances < 0:
            raise ValueError(
                f"Rumah sakit pada node {node_id!r} wajib memuat 'ambulances' "
                f"berupa bilangan bulat >= 0, diterima: {ambulances!r}."
            )
        if not isinstance(value.get("emergency"), bool):
            raise ValueError(
                f"Rumah sakit pada node {node_id!r} wajib memuat 'emergency' boolean "
                "(true bila IGD/darurat ada di OSM)."
            )
    else:
        name = value.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"Kantor polisi pada node {node_id!r} wajib memuat 'name'.")


def load_scenario(path: str | Path) -> tuple[Graph, dict[str, Any]]:
    """Muat file YAML dengan skema nodes, edges, simulation.

    Mendukung juga skema referensi Matdis: metadata, nodes, edges, dan
    execution_plan. Keduanya dinormalisasi ke kontrak yang sama untuk C.
    """
    file_path = Path(path)
    try:
        with file_path.open("r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"File skenario tidak ditemukan: {file_path}") from exc
    except yaml.YAMLError as exc:
        raise ValueError(f"YAML tidak valid pada {file_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Isi YAML harus berupa object/dictionary.")
    if not isinstance(data.get("nodes"), list) or not isinstance(data.get("edges"), list):
        raise ValueError("YAML harus memiliki daftar 'nodes' dan 'edges'.")

    graph = Graph()
    _load_nodes(data["nodes"], graph)
    _validate_facilities(data["nodes"], data.get("metadata") or {})
    access_status = _load_edges(data["edges"], graph, reference_schema="execution_plan" in data)
    scenario = _load_scenario_block(data, graph)
    scenario["access_status"] = access_status
    scenario["coordinates"] = _collect_coordinates(data["nodes"])
    scenario["node_facilities"] = _collect_facilities(data["nodes"])
    return graph, scenario


def _collect_facilities(items: list[Any]) -> dict[str, dict[str, Any]]:
    """Kumpulkan field hydrant/facility per node untuk keluaran simulasi."""
    collected: dict[str, dict[str, Any]] = {}
    for item in items:
        if not isinstance(item, dict) or "id" not in item:
            continue
        fields = {key: item[key] for key in ("hydrant", "facility") if key in item}
        if fields:
            collected[str(item["id"]).strip()] = fields
    return collected


def _collect_coordinates(items: list[Any]) -> dict[str, tuple[float, float]]:
    """Koordinat node untuk heuristik A*; kosong bila skenario tanpa jejak peta.

    Graph sendiri hanya menyimpan id dan label, jadi lat/lon diekstrak di sini
    (validasi kelengkapan field peta sudah dilakukan ``_load_nodes``).
    """
    coordinates: dict[str, tuple[float, float]] = {}
    for item in items:
        if not isinstance(item, dict) or "id" not in item:
            continue
        if "lat" not in item or "lon" not in item:
            return {}
        try:
            coordinates[str(item["id"]).strip()] = (float(item["lat"]), float(item["lon"]))
        except (TypeError, ValueError):
            return {}
    return coordinates


def _load_nodes(items: list[Any], graph: Graph) -> None:
    """Muat node; field peta harus lengkap pada SETIAP node bila dipakai.

    Pemeriksaan sebelumnya hanya memastikan tiap jenis field muncul pada
    satu node mana pun (union antar node), sehingga skenario parsial lolos
    diam-diam: ``_collect_coordinates`` lalu membuang seluruh koordinat
    (heuristik A* mati tanpa pesan) dan ``tools/buat_peta.py`` gagal KeyError.
    Kini bila ada satu node yang memakai field peta, setiap node wajib
    ``lat``, ``lon``, dan jejak OSM (``osm_node`` ATAU ``osm_way``); skenario
    tanpa jejak peta sama sekali (mis. skenario demo) tetap lolos.
    """
    trace_fields = _MAP_FIELDS | _PETA_TRACE_FIELDS
    any_map_field = any(
        isinstance(item, dict) and bool(trace_fields.intersection(item))
        for item in items
    )
    incomplete: list[str] = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict) or "id" not in item:
            raise ValueError(f"Setiap node harus memiliki field 'id' (node ke-{index}).")
        node_id = str(item["id"]).strip()
        if not node_id:
            raise ValueError(f"ID node tidak boleh kosong (node ke-{index}).")
        label = item.get("label", item["id"])
        if not isinstance(label, (str, int, float)):
            raise ValueError(f"Label node {node_id!r} harus teks.")
        # add_node menolak ID duplikat dengan pesannya sendiri.
        graph.add_node(node_id, str(label))
        if any_map_field:
            missing = [field for field in ("lat", "lon") if field not in item]
            if not _PETA_TRACE_FIELDS.intersection(item):
                missing.append("osm_node/osm_way")
            if missing:
                incomplete.append(f"{node_id!r} (kurang: {', '.join(missing)})")

    if incomplete:
        raise ValueError(
            "Field peta tidak lengkap: bila salah satu node memakai field peta, "
            "semua node wajib memuat lat, lon, dan osm_node/osm_way. "
            "Node bermasalah: " + "; ".join(incomplete) + "."
        )


def _load_edges(
    items: list[Any], graph: Graph, reference_schema: bool
) -> dict[str, str]:
    """Muat seluruh edge; kembalikan pemetaan ID ruas ke status aksesnya."""
    access_status: dict[str, str] = {}
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Setiap edge harus berupa object/dictionary (edge ke-{index}).")
        missing = {"from", "to", "weight"}.difference(item)
        if missing:
            raise ValueError(
                f"Field edge belum lengkap: {', '.join(sorted(missing))} (edge ke-{index})."
            )
        edge_id = str(item.get("id", f"e{index:02d}"))
        _validate_edge_fields(item, edge_id, index)
        if "access_status" in item:
            access_status[edge_id] = str(item["access_status"]).strip()

        # Skema referensi memiliki edge searah secara default (NetworkX DiGraph).
        # Skema proyek C memakai dua arah secara default kecuali directed: true.
        directed = item.get("directed", reference_schema)
        graph.add_edge(
            source=str(item["from"]), target=str(item["to"]),
            weight=float(item["weight"]), edge_id=edge_id,
            road_name=str(item.get("road", "")), directed=directed,
        )
    return access_status


def _validate_edge_fields(item: dict[str, Any], edge_id: str, index: int) -> None:
    weight = item["weight"]
    if isinstance(weight, bool) or not isinstance(weight, (int, float)):
        raise ValueError(f"Bobot edge {edge_id!r} harus angka, diterima: {weight!r}.")
    if not math.isfinite(float(weight)) or float(weight) < 0:
        raise ValueError(
            f"Bobot edge {edge_id!r} harus finite dan non-negatif, diterima: {weight!r}."
        )
    if "directed" in item and not isinstance(item["directed"], bool):
        raise ValueError(
            f"Field 'directed' edge {edge_id!r} harus boolean, diterima: {item['directed']!r}."
        )
    if "access_status" in item:
        status = item["access_status"]
        if not isinstance(status, str) or not status.strip():
            raise ValueError(
                f"Field 'access_status' edge {edge_id!r} harus teks tidak kosong."
            )
    if not isinstance(item["from"], (str, int)) or not isinstance(item["to"], (str, int)):
        raise ValueError(f"Node asal/tujuan edge {edge_id!r} harus berupa ID node.")


def _load_scenario_block(data: dict[str, Any], graph: Graph) -> dict[str, Any]:
    raw = data.get("simulation")
    if raw is not None and not isinstance(raw, dict):
        raise ValueError("Field 'simulation' harus berupa object/dictionary.")

    if isinstance(raw, dict):
        scenario = dict(raw)
        scenario.setdefault("events", [])
        scenario.setdefault("metadata", data.get("metadata") or {})
        scenario.setdefault("blocked_edges", [])
        scenario.setdefault("alternatives", [])
    else:
        plan = data.get("execution_plan")
        if plan is None:
            raise ValueError("YAML harus memiliki blok 'simulation' atau 'execution_plan'.")
        if not isinstance(plan, dict):
            raise ValueError("Field 'execution_plan' harus berupa object/dictionary.")
        # Dijkstra baseline hanya memerlukan kondisi awal. Event akan diuji
        # terpisah lewat fungsi reroute_after_closure, bukan D* Lite.
        scenario = {
            "title": data.get(
                "title", data.get("metadata", {}).get("title", "Tanpa judul")
            ),
            "start": str(plan.get("start_node", "")),
            "goal": str(plan.get("goal_node", "")),
            "blocked_edges": [],
            "events": plan.get("events", []),
            "metadata": data.get("metadata", {}),
        }

    _validate_scenario_references(scenario, graph)
    return scenario


def _validate_scenario_references(scenario: dict[str, Any], graph: Graph) -> None:
    """Pastikan titik awal/tujuan dan ruas acuan skenario benar-benar ada."""
    for key in ("start", "goal"):
        value = str(scenario.get(key, "") or "")
        if not value:
            raise ValueError(f"Skenario harus menetapkan {key}.")
        if not graph.has_node(value):
            raise ValueError(f"Node {key} tidak dikenal dalam graf: {value!r}.")

    closure = scenario.get("closure_edge")
    if closure:
        closure = str(closure)
        if closure not in graph.edge_ids:
            raise ValueError(f"closure_edge tidak dikenal dalam graf: {closure!r}.")

    blocked = scenario.get("blocked_edges") or []
    if not isinstance(blocked, list):
        raise ValueError("Field 'blocked_edges' harus berupa daftar.")
    for item in blocked:
        edge_id = str(item)
        if edge_id not in graph.edge_ids:
            raise ValueError(f"blocked_edges berisi ruas yang tidak dikenal: {edge_id!r}.")

    _validate_alternatives(scenario, graph)


def _validate_alternatives(scenario: dict[str, Any], graph: Graph) -> None:
    """Validasi blok `alternatives`: rute berbeda untuk tiap unit damkar."""
    alternatives = scenario.get("alternatives") or []
    if not isinstance(alternatives, list):
        raise ValueError("Field 'alternatives' harus berupa daftar.")
    seen_ids: set[str] = set()
    for index, item in enumerate(alternatives, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Setiap alternatif harus berupa object (alternatif ke-{index}).")
        alt_id = str(item.get("id", "")).strip()
        if not alt_id:
            raise ValueError(f"Alternatif ke-{index} wajib memiliki 'id'.")
        if alt_id in seen_ids:
            raise ValueError(f"ID alternatif duplikat: {alt_id!r}.")
        seen_ids.add(alt_id)
        label = item.get("label")
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f"Alternatif {alt_id!r} wajib memiliki 'label'.")
        purpose = item.get("purpose")
        if purpose is not None and not isinstance(purpose, str):
            raise ValueError(f"Field 'purpose' alternatif {alt_id!r} harus teks.")
        waypoints = item.get("waypoints") or []
        if not isinstance(waypoints, list):
            raise ValueError(f"Field 'waypoints' alternatif {alt_id!r} harus daftar.")
        for waypoint in waypoints:
            node_id = str(waypoint)
            if not graph.has_node(node_id):
                raise ValueError(
                    f"Waypoint alternatif {alt_id!r} tidak dikenal dalam graf: {node_id!r}."
                )
