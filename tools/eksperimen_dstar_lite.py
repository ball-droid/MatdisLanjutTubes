"""Eksperimen D* Lite: incremental replanning vs full replanning (Dijkstra/A*).

Skrip ini menambahkan algoritma KETIGA (D* Lite, Koenig & Likhachev 2002)
pada kondisi jaringan yang sama dengan eksperimen Dijkstra vs A* yang sudah
ada (tools/eksperimen_dinamis.py) — konfigurasi empat skenario dan enam
pasangan node DIKUTI SIP, tidak didefinisikan ulang.

Tiga bagian pengukuran (lihat README bagian 24):

A. Rangkaian perubahan berurutan dengan SATU instance D* Lite per pasangan:
   tahap 1 normal -> tahap 2 tutup e14 -> tahap 3 tutup e12+e13 -> tahap 4
   buka kembali e12, e13, e14 pada 5x bobot dasar. Tujuannya membuktikan
   penggunaan kembali informasi pencarian (g, rhs, U, km) antar tahap.
   Dijkstra dan A* dijalankan ulang dari nol pada SALINAN graf per tahap
   sebagai pembanding full replanning.

B. Benchmark enam pasangan x empat kondisi x tiga algoritma (24 kombinasi
   per algoritma). Tiap pasangan memiliki instance D* Lite sendiri agar
   state satu pasangan tidak memengaruhi pasangan lain.

C. Eksperimen pergerakan start (km): kendaraan berpindah ke node berikutnya
   pada rute awal, satu edge pada sisa perjalanan ditutup, lalu replanning
   dibandingkan dengan Dijkstra dari posisi baru.

Metode waktu (README bagian 24 / brief): time.perf_counter_ns(), warm-up,
repeats via CLI, rata-rata/min/maks/median. Waktu pemuatan YAML dan
pembangunan salinan graf dicatat terpisah dari waktu pencarian. Untuk
transisi tahap > 1, tiap trial membuat planner BARU, menjalankan tahap-tahap
sebelumnya DI LUAR timer, lalu mengukur hanya transisi yang diuji — D* Lite
tidak pernah diinisialisasi ulang di dalam pengukuran transisi.

Definisi metrik (berbeda per aktivitas algoritma; jangan disamakan):

- Dijkstra/A*: "dieksplorasi" = node yang di-pop dan direlaksasi; queue
  push/pop = operasi heap priority queue masing-masing.
- D* Lite: "diproses" = langkah perbaikan g/rhs dalam ComputeShortestPath
  (termasuk pemrosesan ulang node yang sudah pernah diperbaiki); "pembaruan
  vertex" = panggilan UpdateVertex; queue push/pop = operasi heap U.
  Node yang diperbarui D BUKAN definisi yang sama dengan node dieksplorasi.

Catatan jujur: graf proyek hanya 36 node, sehingga overhead incremental
search dapat lebih besar daripada penghematannya. Angka keluaran ini hasil
pengukuran sesi berjalan — jangan diklaim sebagai hasil universal.

Pemakaian:
    python tools/eksperimen_dstar_lite.py
    python tools/eksperimen_dstar_lite.py --repeats 500 --warmup 50
    python tools/eksperimen_dstar_lite.py --hanya rangkaian
    python tools/eksperimen_dstar_lite.py --hanya pasangan
    python tools/eksperimen_dstar_lite.py --hanya gerak
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path
from statistics import fmean, median

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

# Konfigurasi bersama: empat skenario, enam pasangan, pembangunan salinan
# graf, pengukuran Dijkstra/A*, format angka — dipakai ulang, tidak duplikasi.
from eksperimen_dinamis import (  # noqa: E402
    PASANGAN,
    SKENARIO,
    _menit,
    _num,
    bangun_graf_eksperimen,
    jalankan_algoritma,
    validasi_pasangan,
)

from pathfinding.dijkstra import dijkstra  # noqa: E402
from pathfinding.dstar_lite import DStarLite  # noqa: E402  (path disetel di atas)
from pathfinding.graph import Graph  # noqa: E402
from pathfinding.io import load_scenario  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
DEFAULT_SCENARIO = REPO / "data" / "pasar_johar_damkar.yaml"

# Urutan tahap rangkaian = urutan empat skenario yang sudah ada. Kunci diambil
# dari SKENARIO; label juga dari SKENARIO agar konsisten dengan eksperimen lama.
URUTAN_TAHAP: tuple[str, ...] = ("normal", "e14_tertutup", "koridor_utara", "bobot_5x")

ALGORITMA = ("Dijkstra", "A*", "D* Lite")


# ---------------------------------------------------------------------------
# Transisi tahap (diturunkan dari SKENARIO, bukan didefinisikan ulang)
# ---------------------------------------------------------------------------


def target_costs_tahap(base: Graph, prev_id: str, cur_id: str) -> dict[str, float]:
    """Biaya target tiap edge yang berubah dari tahap `prev_id` ke `cur_id`.

    Diturunkan dari dua Kondisi berturutan dalam SKENARIO:

    - edge yang tertutup pada tahap sekarang -> target +inf;
    - edge yang tertutup sebelumnya lalu terbuka kembali -> bobot dasar x
      faktor tahap sekarang (tahap bobot_5x membuka e12/e13/e14 dengan 5x,
      bukan biaya yang lebih murah dari bobot awal);
    - edge terbuka di kedua tahap dengan faktor berubah -> bobot dasar x
      faktor baru; faktor yang kembali ke 1 juga dikembalikan ke bobot dasar.
    """
    prev, cur = SKENARIO[prev_id], SKENARIO[cur_id]
    targets: dict[str, float] = {}
    for edge_id in sorted(cur.closed):
        targets[edge_id] = math.inf
    for edge_id in sorted(set(prev.closed) - set(cur.closed)):
        targets[edge_id] = base.edge_defs[edge_id][2] * cur.faktor.get(edge_id, 1.0)
    for edge_id, faktor in sorted(cur.faktor.items()):
        if edge_id in cur.closed or edge_id in targets:
            continue
        if faktor != prev.faktor.get(edge_id, 1.0):
            targets[edge_id] = base.edge_defs[edge_id][2] * faktor
    for edge_id in sorted(set(prev.faktor) - set(cur.faktor) - set(cur.closed)):
        if edge_id not in targets:
            targets[edge_id] = base.edge_defs[edge_id][2]
    return targets


def rangkaian_targets(base: Graph) -> list[dict]:
    """Daftar tahap: key, Kondisi, dan target biaya dari tahap sebelumnya."""
    tahap: list[dict] = []
    prev_id = "normal"  # tahap 1 = kondisi normal (tanpa perubahan)
    for index, key in enumerate(URUTAN_TAHAP):
        tahap.append(
            {
                "key": key,
                "kondisi": SKENARIO[key],
                "targets": {} if index == 0 else target_costs_tahap(base, prev_id, key),
            }
        )
        prev_id = key
    return tahap


def _terapkan_target(planner: DStarLite, targets: dict[str, float]) -> list[str]:
    """Terapkan target biaya; kembalikan edge yang benar-benar berubah.

    Edge yang sudah pada biaya target (mis. e14 yang sudah tertutup sejak
    tahap 2 lalu targetnya tetap +inf) dilewati agar waktu pemberitahuan
    hanya mencatat perubahan nyata.
    """
    berubah: list[str] = []
    for edge_id in sorted(targets):
        arcs = planner._arcs_by_edge.get(edge_id, [])
        if arcs:
            sekarang = planner.edge_costs[(arcs[0][0], arcs[0][1], edge_id)]
            if sekarang == targets[edge_id]:
                continue
        planner.update_edge_cost(edge_id, targets[edge_id])
        berubah.append(edge_id)
    return berubah


# ---------------------------------------------------------------------------
# Pengukuran D* Lite per tahap
# ---------------------------------------------------------------------------


def _statistik_dstar(
    base: Graph,
    start: str,
    goal: str,
    coordinates: dict,
    tahap: list[dict],
    idx: int,
) -> dict:
    """Satu jalur (tidak diukur) untuk rute + counters tahap `idx`.

    Satu instance D* Lite menapaki seluruh tahap sebelumnya lebih dulu;
    counter direset setelah tahap sebelumnya (kecuali tahap 1, agar kerja
    inisialisasi planner ikut terhitung sebagai initial planning).
    """
    planner = DStarLite(base, start, goal, coordinates)
    for t in tahap[:idx]:
        _terapkan_target(planner, t["targets"])
        planner.compute_shortest_path()
    if idx > 0:
        planner.reset_counters()
    _terapkan_target(planner, tahap[idx]["targets"])
    planner.compute_shortest_path()
    path = planner.get_path()
    return {
        "cost": None if path is None else path.cost,
        "nodes": None if path is None else list(path.nodes),
        "edges": None if path is None else list(path.edges),
        "vertex_updates": planner.counters["vertex_updates"],
        "node_diproses": planner.counters["node_diproses"],
        "queue_pushes": planner.counters["queue_pushes"],
        "queue_pops": planner.counters["queue_pops"],
        "heuristic_mode": planner.heuristic_mode,
    }


def _jalankan_trial_dstar(
    base: Graph,
    start: str,
    goal: str,
    coordinates: dict,
    tahap: list[dict],
    idx: int,
    ukur: bool,
) -> tuple[DStarLite, object, dict[str, int | None]]:
    """Satu trial D* Lite.

    Tahap sebelumnya (termasuk konstruksi planner) dijalankan di luar timer;
    yang diukur: (tahap 1) inisialisasi + ComputeShortestPath + ekstraksi,
    atau (tahap > 1) pemberitahuan perubahan + ComputeShortestPath +
    ekstraksi. `ukur=False` untuk warm-up / jalur statistik.
    """
    t0 = time.perf_counter_ns()
    planner = DStarLite(base, start, goal, coordinates)
    # Inisialisasi hanya diukur pada tahap 1 (initial planning); pada tahap
    # transisi konstruksi termasuk persiapan di luar timer.
    init_ns = time.perf_counter_ns() - t0 if (ukur and idx == 0) else None
    for t in tahap[:idx]:
        _terapkan_target(planner, t["targets"])
        planner.compute_shortest_path()
    t1 = time.perf_counter_ns()
    _terapkan_target(planner, tahap[idx]["targets"])
    t2 = time.perf_counter_ns()
    planner.compute_shortest_path()
    t3 = time.perf_counter_ns()
    path = planner.get_path()
    t4 = time.perf_counter_ns()
    fase = {
        "init_ns": init_ns,
        # Tahap 1 tanpa perubahan: tidak ada pemberitahuan untuk diukur.
        "notify_ns": (t2 - t1) if (ukur and idx > 0) else None,
        "compute_ns": (t3 - t2) if ukur else None,
        "extract_ns": (t4 - t3) if ukur else None,
    }
    return planner, path, fase


def _waktu_dstar(
    base: Graph,
    start: str,
    goal: str,
    coordinates: dict,
    tahap: list[dict],
    idx: int,
    repeats: int,
    warmup: int,
) -> dict:
    """Timing D* Lite satu tahap: warm-up lalu `repeats` trial berdurasi."""
    for _ in range(warmup):
        _jalankan_trial_dstar(base, start, goal, coordinates, tahap, idx, ukur=False)
    samples: dict[str, list[int]] = {
        "init": [],
        "notify": [],
        "compute": [],
        "extract": [],
        "total": [],
    }
    for _ in range(repeats):
        _planner, _path, fase = _jalankan_trial_dstar(
            base, start, goal, coordinates, tahap, idx, ukur=True
        )
        total = 0
        for name, key in (
            ("init", "init_ns"),
            ("notify", "notify_ns"),
            ("compute", "compute_ns"),
            ("extract", "extract_ns"),
        ):
            value = fase[key]
            if value is not None:
                samples[name].append(value)
                total += value
        samples["total"].append(total)
    hasil: dict[str, dict[str, int]] = {}
    for name, values in samples.items():
        if not values:
            continue
        hasil[name] = {
            "mean_ns": int(fmean(values)),
            "min_ns": min(values),
            "max_ns": max(values),
            "median_ns": int(median(values)),
        }
    return hasil


# ---------------------------------------------------------------------------
# Rangkaian perubahan (bagian A) + benchmark pasangan (bagian B)
# ---------------------------------------------------------------------------


def _status_vs_dijkstra(cost_d, cost_x) -> str:
    if cost_d is None and cost_x is None:
        return "tujuan tidak terjangkau"
    if cost_d is None or cost_x is None:
        return "GAGAL: salah satu tidak menemukan rute"
    if abs(cost_d - cost_x) <= 1e-9:
        return "ya (= Dijkstra)"
    return f"tidak (selisih {cost_x - cost_d:+.4f} menit)"


def jalankan_rangkaian(
    base: Graph,
    coordinates: dict,
    repeats: int,
    warmup: int,
    pasangan: list[tuple[str, str, str]] = PASANGAN,
) -> list[dict]:
    """Semua pasangan x empat tahap x tiga algoritma; satu D* Lite per tahap.

    D* Lite: satu instance menapaki tahap 1->2->3->4 (state dipertahankan).
    Dijkstra/A*: full replanning pada salinan graf per tahap.
    """
    validasi_pasangan(base, pasangan)
    tahap = rangkaian_targets(base)
    rows: list[dict] = []
    for label, start, goal in pasangan:
        for idx, t in enumerate(tahap):
            begin = time.perf_counter_ns()
            salinan = bangun_graf_eksperimen(base, t["kondisi"])
            build_ns = time.perf_counter_ns() - begin
            for nama in ("Dijkstra", "A*"):
                row = jalankan_algoritma(
                    salinan, nama, start, goal, coordinates, repeats, warmup
                )
                row.update(
                    {
                        "pasangan": label,
                        "start": start,
                        "goal": goal,
                        "tahap": t["key"],
                        "tahap_label": t["kondisi"].label,
                        "algoritma": nama,
                        "build_ns": build_ns,
                        "penelusuran": row["expanded"],
                        "penelusuran_nama": "dieksplorasi",
                        "vertex_updates": None,
                        "fase": None,
                    }
                )
                rows.append(row)
            dstar = _statistik_dstar(base, start, goal, coordinates, tahap, idx)
            waktu = _waktu_dstar(
                base, start, goal, coordinates, tahap, idx, repeats, warmup
            )
            total = waktu.get("total", {})
            row = {
                "pasangan": label,
                "start": start,
                "goal": goal,
                "tahap": t["key"],
                "tahap_label": t["kondisi"].label,
                "algoritma": "D* Lite",
                "build_ns": build_ns,
                "cost": dstar["cost"],
                "nodes": dstar["nodes"],
                "edges": dstar["edges"],
                "expanded": 0,
                "queue_pushes": dstar["queue_pushes"],
                "queue_pops": dstar["queue_pops"],
                "mean_ns": total.get("mean_ns", 0),
                "min_ns": total.get("min_ns", 0),
                "max_ns": total.get("max_ns", 0),
                "median_ns": total.get("median_ns", 0),
                "repeats": repeats,
                "warmup": warmup,
                "penelusuran": dstar["node_diproses"],
                "penelusuran_nama": "diproses",
                "vertex_updates": dstar["vertex_updates"],
                "fase": waktu,
                "heuristic_mode": dstar["heuristic_mode"],
            }
            rows.append(row)

    # Status optimal terhadap Dijkstra pada pasangan+tahap yang sama.
    baseline: dict[tuple[str, str], float | None] = {
        (r["pasangan"], r["tahap"]): r["cost"]
        for r in rows
        if r["algoritma"] == "Dijkstra"
    }
    for row in rows:
        acuan = baseline[(row["pasangan"], row["tahap"])]
        row["status"] = (
            "baseline"
            if row["algoritma"] == "Dijkstra"
            else _status_vs_dijkstra(acuan, row["cost"])
        )
    return rows


# ---------------------------------------------------------------------------
# Eksperimen pergerakan start (bagian C, brief bagian 6)
# ---------------------------------------------------------------------------


def eksperimen_pergerakan_start(
    base: Graph, coordinates: dict, start: str, goal: str
) -> dict:
    """Kendaraan berpindah satu node pada rute lalu satu edge ditutup.

    Langkah: rute normal -> pindah ke node berikutnya (move_start) -> tutup
    edge pada sisa perjalanan -> replanning -> bandingkan dengan Dijkstra
    dari posisi baru pada kondisi penutupan yang sama.
    """
    planner = DStarLite(base, start, goal, coordinates)
    planner.compute_shortest_path()
    rute_awal = planner.get_path()
    if rute_awal is None or len(rute_awal.nodes) < 2:
        raise ValueError("Rute awal tidak cukup untuk eksperimen pergerakan start.")
    posisi = rute_awal.nodes[1]
    sisa = rute_awal.edges[1:]
    target = "e14" if "e14" in sisa else sisa[0]
    if target not in sisa:
        raise ValueError(f"Edge {target} tidak berada pada sisa perjalanan.")

    g_sebelum = dict(planner.g)
    rhs_sebelum = dict(planner.rhs)
    u_sebelum = dict(planner.U)
    km_sebelum = planner.km
    planner.move_start(posisi)
    # Klaim yang diuji: move_start sendiri TIDAK menyentuh g/rhs/U — bandingkan
    # tepat setelah perpindahan, sebelum penutupan edge dan replanning.
    g_dipertahankan = g_sebelum == planner.g
    rhs_dipertahankan = rhs_sebelum == planner.rhs
    u_dipertahankan = u_sebelum == planner.U
    km_sesudah = planner.km
    planner.close_edge(target)
    planner.compute_shortest_path()
    rute_baru = planner.get_path()

    rute_acuan = dijkstra(base, posisi, goal, blocked_edges={target})

    return {
        "rute_awal": rute_awal,
        "posisi": posisi,
        "edge_ditutup": target,
        "sisa_edges": list(sisa),
        "km_sebelum": km_sebelum,
        "km_sesudah": km_sesudah,
        "g_dipertahankan": g_dipertahankan,
        "rhs_dipertahankan": rhs_dipertahankan,
        "u_dipertahankan": u_dipertahankan,
        "rute_baru": rute_baru,
        "rute_acuan": rute_acuan,
        "setara": (
            rute_baru is not None
            and rute_acuan is not None
            and abs(rute_baru.cost - rute_acuan.cost) <= 1e-9
        ),
        "counters": dict(planner.counters),
        "heuristic_mode": planner.heuristic_mode,
    }


# ---------------------------------------------------------------------------
# Format keluaran
# ---------------------------------------------------------------------------


def _waktu_kolom(row: dict) -> str:
    return (
        f"{_num(row['mean_ns'] / 1000, 1)} "
        f"(min {_num(row['min_ns'] / 1000, 1)} / maks {_num(row['max_ns'] / 1000, 1)} "
        f"/ median {_num(row['median_ns'] / 1000, 1)})"
    )


def _penelusuran_kolom(row: dict) -> str:
    return f"{row['penelusuran']} {row['penelusuran_nama']}"


def tabel_rangkaian(rows: list[dict], pasangan_label: str) -> str:
    """Tabel tahap x algoritma untuk SATU pasangan (rangkaian utama)."""
    lines = [
        "| Tahap | Algoritma | Biaya Rute | Node Rute | Penelusuran | "
        "Queue push/pop | Pembaruan vertex | Waktu eksekusi µs (rata2; min/maks/median) | Status optimal |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        if row["pasangan"] != pasangan_label:
            continue
        vertex = "-" if row["vertex_updates"] is None else str(row["vertex_updates"])
        node_rute = "-" if row["nodes"] is None else str(len(row["nodes"]))
        lines.append(
            f"| {row['tahap_label']} | {row['algoritma']} | {_menit(row['cost'])} "
            f"| {node_rute} | {_penelusuran_kolom(row)} "
            f"| {row['queue_pushes']}/{row['queue_pops']} | {vertex} "
            f"| {_waktu_kolom(row)} | {row['status']} |"
        )
    return "\n".join(lines)


def tabel_fase_dstar(rows: list[dict], pasangan_label: str) -> str:
    """Rincian fase D* Lite (init/notify/compute/extract) per tahap."""
    lines = [
        "| Tahap | Fase D* Lite | Rata2 µs | Min µs | Maks µs | Median µs |",
        "|---|---|---|---|---|---|",
    ]
    for row in rows:
        if row["pasangan"] != pasangan_label or row["algoritma"] != "D* Lite":
            continue
        fase = row["fase"] or {}
        for nama, kunci in (
            ("Inisialisasi planner", "init"),
            ("Pemberitahuan perubahan (termasuk UpdateVertex)", "notify"),
            ("ComputeShortestPath", "compute"),
            ("Ekstraksi rute", "extract"),
        ):
            if kunci not in fase:
                continue
            d = fase[kunci]
            lines.append(
                f"| {row['tahap_label']} | {nama} | {_num(d['mean_ns'] / 1000, 1)} "
                f"| {_num(d['min_ns'] / 1000, 1)} | {_num(d['max_ns'] / 1000, 1)} "
                f"| {_num(d['median_ns'] / 1000, 1)} |"
            )
    return "\n".join(lines)


def tabel_benchmark_tiga(rows: list[dict]) -> str:
    """Benchmark enam pasangan per kondisi, tiga algoritma berdampingan."""
    lines: list[str] = []
    for key in URUTAN_TAHAP:
        blok = [r for r in rows if r["tahap"] == key]
        if not blok:
            continue
        lines.append("")
        lines.append(f"Kondisi: {blok[0]['tahap_label']}")
        lines.append(
            "| Pasangan | D biaya | D exp | D µs | A* biaya | A* exp | A* µs "
            "| D* Lite biaya | D* diproses | D* µs | Status D* Lite |"
        )
        lines.append("|---|---|---|---|---|---|---|---|---|---|---|")
        per_pasangan: dict[str, dict[str, dict]] = {}
        for row in blok:
            per_pasangan.setdefault(row["pasangan"], {})[row["algoritma"]] = row
        for label in dict.fromkeys(r["pasangan"] for r in blok):
            p = per_pasangan[label]
            d, a, ds = p["Dijkstra"], p["A*"], p["D* Lite"]
            lines.append(
                f"| {label} | {_menit(d['cost'])} | {d['expanded']} "
                f"| {_num(d['mean_ns'] / 1000, 1)} "
                f"| {_menit(a['cost'])} | {a['expanded']} "
                f"| {_num(a['mean_ns'] / 1000, 1)} "
                f"| {_menit(ds['cost'])} | {ds['penelusuran']} "
                f"| {_num(ds['mean_ns'] / 1000, 1)} | {ds['status']} |"
            )
    return "\n".join(lines)


def ringkasan(rows: list[dict]) -> str:
    """Ringkasan analitis: kesetaraan biaya, waktu, kerja yang dipakai ulang."""
    total = sum(1 for r in rows if r["algoritma"] == "D* Lite")
    setara_d = sum(
        1
        for r in rows
        if r["algoritma"] == "D* Lite" and r["status"] in ("ya (= Dijkstra)",)
    )
    setara_a = sum(
        1
        for r in rows
        if r["algoritma"] == "A*" and r["status"] in ("ya (= Dijkstra)",)
    )
    per_kombinasi: dict[tuple[str, str], dict[str, dict]] = {}
    for row in rows:
        per_kombinasi.setdefault((row["pasangan"], row["tahap"]), {})[
            row["algoritma"]
        ] = row
    dstar_cepat = sum(
        1
        for trio in per_kombinasi.values()
        if trio["D* Lite"]["mean_ns"] < trio["Dijkstra"]["mean_ns"]
    )
    # Kerja tahap transisi (2-4): node diproses D* Lite vs node dieksplorasi
    # Dijkstra pada kondisi yang sama.
    transisi_d = [
        r for r in rows if r["algoritma"] == "Dijkstra" and r["tahap"] != "normal"
    ]
    transisi_ds = [
        r for r in rows if r["algoritma"] == "D* Lite" and r["tahap"] != "normal"
    ]
    proses_total = sum(r["penelusuran"] for r in transisi_ds)
    eksplor_total = sum(r["penelusuran"] for r in transisi_d)
    dstar_mean = fmean(r["mean_ns"] for r in rows if r["algoritma"] == "D* Lite")
    d_mean = fmean(r["mean_ns"] for r in rows if r["algoritma"] == "Dijkstra")
    a_mean = fmean(r["mean_ns"] for r in rows if r["algoritma"] == "A*")
    return "\n".join(
        [
            f"Kombinasi pasangan x tahap        : {total} per algoritma "
            f"(6 pasangan x 4 tahap, {rows[0]['repeats']} pengulangan + "
            f"{rows[0]['warmup']} warm-up per pengukuran)",
            f"Biaya D* Lite = Dijkstra          : {setara_d}/{total} kombinasi",
            f"Biaya A* = Dijkstra               : {setara_a}/{total} kombinasi",
            f"Rata-rata waktu D* Lite < Dijkstra: {dstar_cepat}/{total} kombinasi",
            (
                "Rata-rata waktu (semua tahap)     : "
                f"Dijkstra {_num(d_mean / 1000, 1)} µs | "
                f"A* {_num(a_mean / 1000, 1)} µs | "
                f"D* Lite {_num(dstar_mean / 1000, 1)} µs"
            ),
            (
                "Kerja tahap transisi (2-4)        : D* Lite "
                f"{proses_total} node diproses vs Dijkstra {eksplor_total} node "
                "dieksplorasi — metrik berbeda definisi, angka tidak sebanding "
                "1:1; lihat catatan metrik."
            ),
            "Catatan: node diproses lebih sedikit / replanking lebih ringan tidak "
            "menjamin waktu lebih cepat pada graf 36 node — lihat baris waktu.",
        ]
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Eksperimen D* Lite (incremental) vs Dijkstra/A* (full replanning)."
    )
    parser.add_argument(
        "--scenario", default=str(DEFAULT_SCENARIO), help="Path file YAML skenario."
    )
    parser.add_argument(
        "--repeats",
        type=int,
        default=300,
        help="Pengulangan per pengukuran waktu (default: 300).",
    )
    parser.add_argument(
        "--warmup",
        type=int,
        default=30,
        help="Pemanasan sebelum pengukuran waktu (default: 30).",
    )
    parser.add_argument(
        "--hanya",
        choices=("semua", "rangkaian", "pasangan", "gerak"),
        default="semua",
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

    print("Eksperimen D* Lite: incremental replanning vs full replanning")
    print(f"  Skenario           : {args.scenario}")
    print(
        f"  Pemuatan skenario  : {_num(load_ns / 1e6, 1)} ms "
        "(dihitung terpisah dari waktu pencarian)"
    )
    print(
        f"  Pengulangan/warm-up: {args.repeats} / {args.warmup} per pengukuran; "
        "waktu = time.perf_counter_ns()"
    )
    print(
        "  Metode transisi    : tiap trial membuat planner D* Lite baru, "
        "tahap sebelumnya di luar timer, transisi yang diukur di dalam timer."
    )
    print(
        "  Catatan            : salinan graf per kondisi; file data tidak diubah; "
        "D* Lite memakai satu instance per rangkaian pasangan."
    )

    rows: list[dict] = []
    try:
        if args.hanya in ("semua", "rangkaian", "pasangan"):
            rows = jalankan_rangkaian(graph, coordinates, args.repeats, args.warmup)
        if args.hanya in ("semua", "rangkaian"):
            print(
                "\n=== A. RANGKAIAN PERUBAHAN (satu instance D* Lite per pasangan) ==="
            )
            print(f"Rute utama: {start} -> {goal}")
            utama = next(
                (label for label, s, g in PASANGAN if s == start and g == goal),
                PASANGAN[0][0],
            )
            print(tabel_rangkaian(rows, utama))
            print(
                "\nRincian fase D* Lite (tahap 1 = inisialisasi; tahap 2-4 = transisi):"
            )
            print(tabel_fase_dstar(rows, utama))
            print(
                "\nCatatan: tahap 4 membuka kembali e12, e13, e14 yang tertutup "
                "sejak tahap 2/3 dengan bobot 5x bobot dasar; edge lain tetap "
                "bobot dasar."
            )

        if args.hanya in ("semua", "pasangan"):
            print(
                "\n=== B. BENCHMARK ENAM PASANGAN x EMPAT KONDISI x TIGA ALGORITMA ==="
            )
            print("Validasi ID node: lolos (seluruh pasangan ada dalam dataset).")
            print(tabel_benchmark_tiga(rows))
            print("\n=== RINGKASAN ===")
            print(ringkasan(rows))
            print(
                "\nDefinisi metrik: Dijkstra/A* 'dieksplorasi' = node pop+relaksasi; "
                "D* Lite 'diproses' = langkah perbaikan g/rhs di ComputeShortestPath "
                "(dapat memproses ulang node yang sama); 'pembaruan vertex' = "
                "panggilan UpdateVertex; queue push/pop = operasi heap priority "
                "queue masing-masing algoritma."
            )

        if args.hanya in ("semua", "gerak"):
            print("\n=== C. EKSPERIMEN PERGERAKAN START (km) ===")
            hasil = eksperimen_pergerakan_start(graph, coordinates, start, goal)
            rute_awal = hasil["rute_awal"]
            rute_baru = hasil["rute_baru"]
            rute_acuan = hasil["rute_acuan"]
            print(f"  Rute awal          : {' -> '.join(rute_awal.nodes)}")
            print(f"  Biaya rute awal    : {_menit(rute_awal.cost)}")
            print(f"  Kendaraan pindah   : {rute_awal.nodes[0]} -> {hasil['posisi']}")
            print(
                f"  km                 : {hasil['km_sebelum']:.6f} -> "
                f"{hasil['km_sesudah']:.6f} "
                f"(delta = h(last_start, start) = {hasil['km_sesudah'] - hasil['km_sebelum']:.6f} menit)"
            )
            print(
                "  Setelah move_start : "
                f"g {'sama' if hasil['g_dipertahankan'] else 'BERUBAH'}, "
                f"rhs {'sama' if hasil['rhs_dipertahankan'] else 'BERUBAH'}, "
                f"U {'sama' if hasil['u_dipertahankan'] else 'BERUBAH'} "
                "(state lama dipertahankan, planner tidak diinisialisasi ulang)"
            )
            print(
                f"  Edge ditutup       : {hasil['edge_ditutup']} "
                f"(pada sisa perjalanan: {', '.join(hasil['sisa_edges'])})"
            )
            if rute_baru is None:
                print("  Replanning D* Lite : tujuan tidak terjangkau")
            else:
                print(f"  Replanning D* Lite : {' -> '.join(rute_baru.nodes)}")
                print(f"  Biaya replanning   : {_menit(rute_baru.cost)}")
            if rute_acuan is None:
                print("  Dijkstra (posisi baru, edge sama): tujuan tidak terjangkau")
            else:
                print(
                    f"  Dijkstra (posisi baru, edge sama): {_menit(rute_acuan.cost)} "
                    f"({', '.join(rute_acuan.nodes)})"
                )
            print(
                "  Kesesuaian         : "
                + ("sama (optimal)" if hasil["setara"] else "TIDAK SAMA — periksa")
            )
            print(
                "  Counters planner  : "
                + ", ".join(f"{k}={v}" for k, v in hasil["counters"].items())
                + " (kumulatif sejak konstruksi termasuk replanning)"
            )
    except (ValueError, KeyError) as exc:
        pesan = exc.args[0] if exc.args else str(exc)
        print(f"\nEksperimen tidak dapat dijalankan pada skenario ini: {pesan}")
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
