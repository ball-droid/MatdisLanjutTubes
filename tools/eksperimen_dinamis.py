"""Eksperimen dinamis: respons Dijkstra dan A* terhadap gangguan jaringan.

Empat skenario diuji pada SALINAN graf yang terisolasi — file data/
pasar_johar_damkar.yaml tidak pernah diubah oleh skrip ini:

1. Normal            : graf default (baseline pembanding).
2. Penutupan e14     : ruas e14 dikeluarkan dari himpunan edge.
3. Gangguan berat    : e12, e13, e14 ditutup bersamaan (koridor utara).
4. Lonjakan bobot 5x : bobot e12, e13, e14 dikalikan 5 (edge sama dengan #3).

Tiap skenario dijalankan dengan Dijkstra (baseline eksak) dan A* pada graf
yang PERSIS sama. Status optimal = biaya A* sama dengan biaya Dijkstra pada
graf dan kondisi yang sama; bila keduanya tidak menemukan rute, dilaporkan
"tujuan tidak terjangkau", bukan rute optimal yang berhasil.

Bagian kedua: benchmark multi-pasangan (6 pasangan node representatif x 4
kondisi x 2 algoritma) dengan jumlah pengulangan diatur lewat CLI.

Catatan pengukuran: waktu pemuatan skenario dan pembangunan salinan graf
dihitung terpisah dari waktu pencarian; tiap pencarian di-warm-up dulu lalu
diulang `--repeats` kali dengan time.perf_counter_ns(). Node dieksplorasi
lebih sedikit TIDAK otomatis berarti waktu lebih cepat — lihat ringkasan
benchmark di akhir keluaran.

Pemakaian:
    python tools/eksperimen_dinamis.py
    python tools/eksperimen_dinamis.py --repeats 2000 --warmup 100
    python tools/eksperimen_dinamis.py --hanya skenario
    python tools/eksperimen_dinamis.py --hanya pasangan
"""
from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from statistics import fmean, median

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pathfinding.astar import astar  # noqa: E402  (path disetel di atas)
from pathfinding.dijkstra import dijkstra  # noqa: E402
from pathfinding.graph import Graph  # noqa: E402
from pathfinding.io import load_scenario  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
DEFAULT_SCENARIO = REPO / "data" / "pasar_johar_damkar.yaml"


@dataclass
class Kondisi:
    """Satu kondisi jaringan: ruas tertutup dan/atau pengali bobot."""

    id: str
    label: str
    closed: frozenset[str] = frozenset()
    faktor: dict[str, float] = field(default_factory=dict)


SKENARIO: dict[str, Kondisi] = {
    "normal": Kondisi("normal", "1 Normal (baseline)", frozenset(), {}),
    "e14_tertutup": Kondisi(
        "e14_tertutup", "2 Penutupan e14 (hambatan kerumunan)", frozenset({"e14"}), {}
    ),
    "koridor_utara": Kondisi(
        "koridor_utara",
        "3 Gangguan berat koridor utara (e12+e13+e14 tertutup)",
        frozenset({"e12", "e13", "e14"}),
        {},
    ),
    "bobot_5x": Kondisi(
        "bobot_5x",
        "4 Lonjakan bobot koridor utara 5x (e12, e13, e14)",
        frozenset(),
        {"e12": 5.0, "e13": 5.0, "e14": 5.0},
    ),
}

# Pasangan node representatif; seluruh ID divalidasi terhadap dataset sebelum
# benchmark dijalankan (validasi_pasangan). "Simpang koridor tengah" dipilih
# sebagai node tengah rute awal (simpang_pandanaran_kyaisaleh, posisi ke-8
# dari 15 pada rute normal) karena dataset tidak memuat node berlabel itu.
PASANGAN: list[tuple[str, str, str]] = [
    ("Pos damkar utama", "pos_damkar_madukoro", "pasar_johar_relokasi"),
    ("Pos damkar tambahan barat", "pos_damkar_tambahan_barat", "pasar_johar_relokasi"),
    ("Pos damkar tambahan utara", "pos_damkar_tambahan_utara", "pasar_johar_relokasi"),
    ("Pos damkar tambahan Walisongo", "pos_damkar_tambahan_walisongo", "pasar_johar_relokasi"),
    ("Simpang koridor tengah", "simpang_pandanaran_kyaisaleh", "pasar_johar_relokasi"),
    ("Simpang Panjaitan-Haryono", "simpang_panjaitan_haryono", "pasar_johar_relokasi"),
]

ALGORITMA = ("Dijkstra", "A*")


def bangun_graf_eksperimen(base: Graph, kondisi: Kondisi) -> Graph:
    """Salinan terisolasi dari `base` dengan penutupan/pengali bobot diterapkan.

    Penutupan berarti ruas dikeluarkan dari himpunan edge (bukan bobotnya
    diganti angka besar), sesuai model README bagian 4. Graf dasar tidak
    disentuh sama sekali.
    """
    unknown = sorted((set(kondisi.closed) | set(kondisi.faktor)) - set(base.edge_ids))
    if unknown:
        raise ValueError(
            "Ruas tidak dikenal dalam graf dasar: " + ", ".join(unknown) + "."
        )
    for edge_id, factor in kondisi.faktor.items():
        if factor <= 0:
            raise ValueError(
                f"Faktor pengali {edge_id} harus > 0, diterima: {factor}."
            )

    graph = Graph()
    for node_id, label in base.nodes.items():
        graph.add_node(node_id, label)
    for edge_id, (source, target, weight, road) in base.edge_defs.items():
        if edge_id in kondisi.closed:
            continue
        # Arah pendaftaran disalin persis dari graf dasar: edge tanpa jalur
        # balik ber-satu-arah, edge dengan jalur balik tetap dua arah.
        directed = not any(
            e.edge_id == edge_id and e.target == source
            for e in base.adjacency.get(target, [])
        )
        graph.add_edge(
            source,
            target,
            weight * kondisi.faktor.get(edge_id, 1.0),
            edge_id,
            road,
            directed=directed,
        )
    return graph


def jalankan_algoritma(
    graph: Graph,
    nama: str,
    start: str,
    goal: str,
    coordinates: dict,
    repeats: int,
    warmup: int,
) -> dict:
    """Jalankan satu algoritma: rute + statistik (sekali) lalu timing.

    Statistik (biaya, node dieksplorasi) diambil dari satu pencarian yang
    tidak diukur; timing dari `--repeats` pencarian setelah `--warmup`
    pemanasan, memakai time.perf_counter_ns(). Waktu pemuatan/pembangunan
    graf TIDAK ikut diukur di sini.
    """
    if repeats < 1:
        raise ValueError("Jumlah pengulangan harus minimal 1.")
    if warmup < 0:
        raise ValueError("Jumlah warm-up tidak boleh negatif.")

    if nama == "Dijkstra":
        def pencarian(stats):
            return dijkstra(graph, start, goal, stats=stats)
    elif nama == "A*":
        def pencarian(stats):
            return astar(graph, start, goal, coordinates=coordinates, stats=stats)
    else:
        raise ValueError(f"Algoritma tidak dikenal: {nama!r}.")

    stats: dict = {}
    rute = pencarian(stats)  # sekali, tidak diukur: untuk rute & expanded
    for _ in range(warmup):
        pencarian(None)
    durations: list[int] = []
    for _ in range(repeats):
        begin = time.perf_counter_ns()
        pencarian(None)
        durations.append(time.perf_counter_ns() - begin)

    return {
        "cost": None if rute is None else rute.cost,
        "nodes": None if rute is None else list(rute.nodes),
        "edges": None if rute is None else list(rute.edges),
        "expanded": int(stats.get("expanded", 0)),
        "queue_pushes": int(stats.get("queue_pushes", 0)),
        "queue_pops": int(stats.get("queue_pops", 0)),
        "mean_ns": int(fmean(durations)),
        "min_ns": min(durations),
        "max_ns": max(durations),
        "median_ns": int(median(durations)),
        "repeats": repeats,
        "warmup": warmup,
    }


def status_optimal(cost_dijkstra, cost_astar) -> tuple[str, bool]:
    """Status optimalitas A* terhadap baseline Dijkstra pada kondisi sama.

    Mengembalikan (teks, terjangkau). Keduanya tanpa rute = tujuan tidak
    terjangkau — bukan rute optimal yang berhasil ditemukan.
    """
    if cost_dijkstra is None and cost_astar is None:
        return "tujuan tidak terjangkau", False
    if cost_dijkstra is None or cost_astar is None:
        return "GAGAL: salah satu algoritma tidak menemukan rute", cost_dijkstra is not None
    if abs(cost_dijkstra - cost_astar) <= 1e-9:
        return "ya (A* = Dijkstra)", True
    return f"tidak (selisih {cost_astar - cost_dijkstra:+.2f} menit)", True


def jalankan_skenario(
    base: Graph,
    start: str,
    goal: str,
    coordinates: dict,
    repeats: int,
    warmup: int,
    skema: dict[str, Kondisi] | None = None,
) -> dict:
    """Jalankan seluruh skenario; kembalikan hasil terstruktur per kondisi.

    `skema` default = SKENARIO (empat skenario di atas). Baseline pembanding
    perubahan biaya adalah kondisi "normal" bila ada dalam skema.
    """
    skema = SKENARIO if skema is None else skema
    hasil: dict[str, dict] = {}
    for key, kondisi in skema.items():
        begin = time.perf_counter_ns()
        graph = bangun_graf_eksperimen(base, kondisi)
        build_ns = time.perf_counter_ns() - begin
        entry: dict = {
            "kondisi": kondisi,
            "build_ns": build_ns,
            "edge_count": len(graph.edge_ids),
            "algoritma": {},
        }
        for nama in ALGORITMA:
            entry["algoritma"][nama] = jalankan_algoritma(
                graph, nama, start, goal, coordinates, repeats, warmup
            )
        hasil[key] = entry

    baseline = hasil.get("normal", {}).get("algoritma")
    for entry in hasil.values():
        entry["status_optimal"], entry["terjangkau"] = status_optimal(
            entry["algoritma"]["Dijkstra"]["cost"],
            entry["algoritma"]["A*"]["cost"],
        )
        for nama, row in entry["algoritma"].items():
            if baseline is None or row["cost"] is None or baseline[nama]["cost"] is None:
                row["delta_cost"] = None
                row["delta_pct"] = None
            else:
                row["delta_cost"] = row["cost"] - baseline[nama]["cost"]
                base_cost = baseline[nama]["cost"]
                row["delta_pct"] = (
                    100.0 * row["delta_cost"] / base_cost if base_cost else None
                )
            if baseline is None:
                row["delta_expanded"] = None
            else:
                row["delta_expanded"] = row["expanded"] - baseline[nama]["expanded"]
    return hasil


def validasi_pasangan(graph: Graph, pasangan: list[tuple[str, str, str]] = PASANGAN) -> None:
    """Pastikan seluruh ID node pasangan ada; gagal nyaring bila tidak."""
    missing = [
        f"{node_id} ({label})"
        for label, start, goal in pasangan
        for node_id in (start, goal)
        if not graph.has_node(node_id)
    ]
    if missing:
        raise KeyError(
            "ID node pasangan tidak ditemukan dalam dataset: " + ", ".join(missing) + "."
        )


def jalankan_benchmark_pasangan(
    base: Graph,
    coordinates: dict,
    repeats: int,
    warmup: int,
    skema: dict[str, Kondisi] | None = None,
    pasangan: list[tuple[str, str, str]] = PASANGAN,
) -> list[dict]:
    """Ukur Dijkstra dan A* pada tiap pasangan x kondisi, urutan tetap.

    Urutan algoritma selalu Dijkstra lalu A* pada tiap pasangan; karena
    kedua algoritma fungsi murni atas graf yang sama, hasil (biaya/expanded)
    tidak bergantung urutan eksekusi — diuji di tests/.
    """
    skema = SKENARIO if skema is None else skema
    validasi_pasangan(base, pasangan)
    rows: list[dict] = []
    for key, kondisi in skema.items():
        begin = time.perf_counter_ns()
        graph = bangun_graf_eksperimen(base, kondisi)
        build_ns = time.perf_counter_ns() - begin
        for label, start, goal in pasangan:
            for nama in ALGORITMA:
                row = jalankan_algoritma(
                    graph, nama, start, goal, coordinates, repeats, warmup
                )
                row.update(
                    {
                        "pasangan": label,
                        "start": start,
                        "goal": goal,
                        "kondisi": key,
                        "kondisi_label": kondisi.label,
                        "algoritma": nama,
                        "build_ns": build_ns,
                    }
                )
                rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Format keluaran (angka memakai koma desimal, gaya dokumen proyek)
# ---------------------------------------------------------------------------

def _num(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def _menit(value: float | None) -> str:
    return "tidak terjangkau" if value is None else f"{_num(value)} menit"


def _pusat(row: dict) -> str:
    return (
        f"{_num(row['mean_ns'] / 1000, 1)} µs "
        f"(min {_num(row['min_ns'] / 1000, 1)} / maks {_num(row['max_ns'] / 1000, 1)})"
    )


def _delta_teks(value: float | None, suffix: str = "") -> str:
    if value is None:
        return "n/a"
    return f"{value:+.2f}".replace(".", ",") + suffix


def tabel_skenario(hasil: dict) -> str:
    """Tabel perbandingan utama: skenario x algoritma."""
    lines = [
        "| Skenario | Algoritma | Biaya Rute | Node Dieksplorasi | Waktu Eksekusi | Status Optimal | Terjangkau |",
        "|---|---|---|---|---|---|---|",
    ]
    for entry in hasil.values():
        label = entry["kondisi"].label
        for nama in ALGORITMA:
            row = entry["algoritma"][nama]
            lines.append(
                f"| {label} | {nama} | {_menit(row['cost'])} | {row['expanded']} "
                f"| {_pusat(row)} | {entry['status_optimal']} "
                f"| {'ya' if entry['terjangkau'] else 'tidak'} |"
            )
    return "\n".join(lines)


def detail_skenario(hasil: dict) -> str:
    """Rute node, edge dilewati, dan perubahan biaya/eksplorasi per skenario."""
    lines: list[str] = []
    for entry in hasil.values():
        kondisi = entry["kondisi"]
        lines.append("")
        lines.append(f"Skenario {kondisi.label}")
        lines.append(
            f"  Salinan graf: {entry['edge_count']} edge "
            f"(pembangunan {_num(entry['build_ns'] / 1000, 1)} µs, terpisah dari pencarian)"
        )
        if kondisi.closed:
            lines.append(f"  Ruas tertutup : {', '.join(sorted(kondisi.closed))}")
        if kondisi.faktor:
            faktor = ", ".join(
                f"{edge_id} x{factor:g}" for edge_id, factor in sorted(kondisi.faktor.items())
            )
            lines.append(f"  Pengali bobot : {faktor}")
        for nama in ALGORITMA:
            row = entry["algoritma"][nama]
            if row["cost"] is None:
                lines.append(f"  {nama:<9}: tujuan tidak terjangkau (rute tidak ditemukan)")
                lines.append(
                    f"             node dieksplorasi {row['expanded']} | {_pusat(row)}"
                )
                continue
            lines.append(
                f"  {nama:<9}: {_menit(row['cost'])} | {len(row['edges'])} ruas "
                f"| {len(row['nodes'])} node rute | {row['expanded']} dieksplorasi "
                f"| {_pusat(row)}"
            )
            lines.append(f"             rute : {' -> '.join(row['nodes'])}")
            lines.append(f"             ruas : {', '.join(row['edges'])}")
            lines.append(
                f"             vs normal: biaya {_delta_teks(row['delta_cost'], ' menit')} "
                f"({(_delta_teks(row['delta_pct']) + '%') if row['delta_pct'] is not None else 'n/a'}) "
                f"| dieksplorasi {_delta_teks(row['delta_expanded'])}"
            )
        lines.append(f"  Status optimal: {entry['status_optimal']}")
    return "\n".join(lines)


def tabel_benchmark(rows: list[dict]) -> str:
    """Tabel benchmark multi-pasangan, satu blok per kondisi."""
    lines: list[str] = []
    urutan_kondisi = list(SKENARIO)
    for key in urutan_kondisi:
        block = [r for r in rows if r["kondisi"] == key]
        if not block:
            continue
        label = block[0]["kondisi_label"]
        lines.append("")
        lines.append(f"Kondisi: {label}")
        lines.append(
            "| Pasangan | D biaya | D exp | D waktu µs (rata2 / min / maks) "
            "| A* biaya | A* exp | A* waktu µs (rata2 / min / maks) | Status optimal |"
        )
        lines.append("|---|---|---|---|---|---|---|---|")
        per_pasangan: dict[str, dict[str, dict]] = {}
        for row in block:
            per_pasangan.setdefault(row["pasangan"], {})[row["algoritma"]] = row
        for pasangan_label in dict.fromkeys(r["pasangan"] for r in block):
            pair = per_pasangan[pasangan_label]
            d, a = pair["Dijkstra"], pair["A*"]
            status, _terjangkau = status_optimal(d["cost"], a["cost"])
            lines.append(
                f"| {pasangan_label} | {_menit(d['cost'])} | {d['expanded']} "
                f"| {_num(d['mean_ns'] / 1000, 1)} / {_num(d['min_ns'] / 1000, 1)} / {_num(d['max_ns'] / 1000, 1)} "
                f"| {_menit(a['cost'])} | {a['expanded']} "
                f"| {_num(a['mean_ns'] / 1000, 1)} / {_num(a['min_ns'] / 1000, 1)} / {_num(a['max_ns'] / 1000, 1)} "
                f"| {status} |"
            )
    return "\n".join(lines)


def ringkasan_benchmark(rows: list[dict]) -> str:
    """Ringkasan analitis benchmark: kesetaraan, eksplorasi, waktu, biaya."""
    per_kondisi: dict[str, dict[str, dict[str, dict]]] = {}
    for row in rows:
        per_kondisi.setdefault(row["kondisi"], {}).setdefault(row["pasangan"], {})[
            row["algoritma"]
        ] = row

    total = sum(len(pairs) for pairs in per_kondisi.values())
    setara = 0
    exp_kurang = exp_sama = exp_lebih = 0
    waktu_lebih_cepat = 0
    for pairs in per_kondisi.values():
        for pair in pairs.values():
            d, a = pair["Dijkstra"], pair["A*"]
            if d["cost"] is None and a["cost"] is None:
                setara += 1
            elif d["cost"] is not None and a["cost"] is not None and abs(d["cost"] - a["cost"]) <= 1e-9:
                setara += 1
            if a["expanded"] < d["expanded"]:
                exp_kurang += 1
            elif a["expanded"] == d["expanded"]:
                exp_sama += 1
            else:
                exp_lebih += 1
            if a["mean_ns"] < d["mean_ns"]:
                waktu_lebih_cepat += 1

    lines = [
        f"Kombinasi pasangan x kondisi : {total} (masing-masing 2 algoritma, "
        f"{rows[0]['repeats']} pengulangan + {rows[0]['warmup']} warm-up bila ada baris)",
        f"Biaya A* = Dijkstra         : {setara}/{total} kombinasi",
        f"Node dieksplorasi A*        : lebih sedikit pada {exp_kurang}, "
        f"sama pada {exp_sama}, lebih banyak pada {exp_lebih}",
        f"Rata-rata waktu A* < Dijkstra: {waktu_lebih_cepat}/{total} kombinasi",
    ]

    # Perubahan biaya tiap kondisi terhadap normal (baseline Dijkstra).
    normal_costs = {
        label: pair["Dijkstra"]["cost"]
        for label, pair in per_kondisi.get("normal", {}).items()
    }
    for key in SKENARIO:
        if key == "normal" or key not in per_kondisi:
            continue
        naik = []
        for label, pair in per_kondisi[key].items():
            base = normal_costs.get(label)
            cost = pair["Dijkstra"]["cost"]
            if base and cost is not None:
                naik.append((cost - base) / base * 100.0)
        if naik:
            lines.append(
                f"Biaya naik pada kondisi '{key}': {len(naik)}/{len(per_kondisi[key])} "
                f"pasangan, kenaikan rata-rata {_num(fmean(naik))}% "
                f"(min {_num(min(naik))}%, maks {_num(max(naik))}%)"
            )
        else:
            lines.append(f"Biaya naik pada kondisi '{key}': 0/{len(per_kondisi[key])} pasangan")

    if exp_kurang and waktu_lebih_cepat < total:
        lines.append(
            "Catatan: node dieksplorasi lebih sedikit tidak menjamin waktu lebih "
            f"cepat — A* mengeksplorasi lebih sedikit node pada {exp_kurang} "
            f"kombinasi namun rata-rata waktunya lebih cepat hanya pada "
            f"{waktu_lebih_cepat} kombinasi (biaya heuristik pada graf kecil)."
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Eksperimen dinamis Dijkstra vs A* pada kondisi jaringan berbeda."
    )
    parser.add_argument("--scenario", default=str(DEFAULT_SCENARIO), help="Path file YAML skenario.")
    parser.add_argument(
        "--repeats", type=int, default=300,
        help="Pengulangan pencarian per pengukuran waktu (default: 300).",
    )
    parser.add_argument(
        "--warmup", type=int, default=30,
        help="Pemanasan sebelum pengukuran waktu (default: 30).",
    )
    parser.add_argument(
        "--hanya", choices=("semua", "skenario", "pasangan"), default="semua",
        help="Bagian keluaran yang dijalankan (default: semua).",
    )
    args = parser.parse_args(argv)
    if args.repeats < 1:
        parser.error("--repeats harus minimal 1.")
    if args.warmup < 0:
        parser.error("--warmup tidak boleh negatif.")

    begin = time.perf_counter_ns()
    graph, scenario = load_scenario(args.scenario)
    load_ns = time.perf_counter_ns() - begin
    start, goal = str(scenario["start"]), str(scenario["goal"])
    coordinates = scenario.get("coordinates") or {}

    print("Eksperimen dinamis Dijkstra vs A*")
    print(f"  Skenario          : {args.scenario}")
    print(f"  Titik awal -> tujuan: {start} -> {goal}")
    print(
        f"  Pemuatan skenario : {_num(load_ns / 1e6, 1)} ms "
        "(dihitung terpisah dari waktu pencarian)"
    )
    print(f"  Pengulangan/warm-up: {args.repeats} / {args.warmup} per pencarian")
    print(
        "  Catatan: seluruh kondisi diterapkan pada salinan graf terisolasi; "
        "file data tidak diubah."
    )

    try:
        if args.hanya in ("semua", "skenario"):
            hasil = jalankan_skenario(
                graph, start, goal, coordinates, args.repeats, args.warmup
            )
            print("\n=== TABEL PERBANDINGAN UTAMA ===")
            print(tabel_skenario(hasil))
            print("\n=== DETAIL PER SKENARIO ===")
            print(detail_skenario(hasil))

        if args.hanya in ("semua", "pasangan"):
            rows = jalankan_benchmark_pasangan(
                graph, coordinates, args.repeats, args.warmup
            )
            print("\n=== BENCHMARK MULTI-PASANGAN ===")
            print(
                "Validasi ID node: lolos (seluruh pasangan ada dalam dataset)."
            )
            print(tabel_benchmark(rows))
            print("\n=== RINGKASAN BENCHMARK ===")
            print(ringkasan_benchmark(rows))
    except (ValueError, KeyError) as exc:
        # Definisi skenario merujuk edge/ID dataset damkar (e12-e14,
        # pasangan pos damkar); skenario lain (mis. demo) dilaporkan
        # dengan pesan jelas, bukan traceback.
        pesan = exc.args[0] if exc.args else str(exc)
        print(f"\nEksperimen tidak dapat dijalankan pada skenario ini: {pesan}")
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
