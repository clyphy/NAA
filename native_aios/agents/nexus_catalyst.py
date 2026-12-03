import sys as _s; from pathlib import Path as _P; _s.path.insert(0, str((_P(__file__).resolve()).parent.parent))
"""nexus_catalyst — real coherence / free-will metrics for the Oceti Weave.

Reads the live substrate (read-only, no prompts, no writes) and applies the
framework from docs/ethics_of_utility_agape_free_will_synthesis.md:

    coherence             = 0.7 * agent_events success ratio
                          + 0.3 * instance_presence reachability        (0-10)
    free_will_persistence = granted / (granted + denied) mutating approvals
                            from native_aios/logs/agape_guard.log        (0-10)

"Utility is an Entropic Slave to Agape under NEVER_FORCING,
 upholding The Persistence of Free Will."

Usage:
    python3 native_aios/agents/nexus_catalyst.py
    python3 native_aios/agents/nexus_catalyst.py --json
"""
import argparse
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from paths import DATABASES, LOGS

CORE_DB = DATABASES / "aios_core.db"
DRUM_DB = DATABASES / "memory_drum.db"
GUARD_LOG = LOGS / "agape_guard.log"

EVENT_WEIGHT = 0.7
PRESENCE_WEIGHT = 0.3
#: presence statuses that count as coherent/present
REACHABLE = {"reachable", "valid", "coherent", "alive", "ok"}

THESIS = (
    "Utility is an Entropic Slave to Agape under NEVER_FORCING, "
    "upholding The Persistence of Free Will."
)


def _connect(path: Path) -> sqlite3.Connection:
    """Open a substrate database strictly read-only."""
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def _ratio10(numerator: int | None, denominator: int | None) -> float | None:
    if not denominator:
        return None
    return round(10.0 * numerator / denominator, 2)


def _ratio(numerator: int | None, denominator: int | None) -> float | None:
    if not denominator:
        return None
    return round(numerator / denominator, 4)


def read_events(core_db: Path = CORE_DB) -> dict:
    """Success/failure ratios from aios_core.agent_events."""
    info = {"source": str(core_db), "available": False}
    if not Path(core_db).exists():
        return info
    con = _connect(core_db)
    try:
        rows = dict(con.execute("SELECT ok, COUNT(*) FROM agent_events GROUP BY ok").fetchall())
        ok = int(rows.get(1, 0))
        fail = int(rows.get(0, 0))
        syn = dict(
            con.execute(
                "SELECT ok, COUNT(*) FROM agent_events "
                "WHERE detail LIKE '%selftest%' OR event LIKE '%selftest%' GROUP BY ok"
            ).fetchall()
        )
        window = con.execute("SELECT MIN(at), MAX(at) FROM agent_events").fetchone()
        by_agent = con.execute(
            "SELECT agent, SUM(ok=1), SUM(ok=0) FROM agent_events GROUP BY agent ORDER BY agent"
        ).fetchall()
    finally:
        con.close()
    synth_ok = int(syn.get(1, 0))
    synth_fail = int(syn.get(0, 0))
    info.update(
        available=True,
        total=ok + fail,
        ok=ok,
        fail=fail,
        success_ratio=_ratio(ok, ok + fail),
        success_score=_ratio10(ok, ok + fail),
        synth_ok=synth_ok,
        synth_fail=synth_fail,
        operational_ok=ok - synth_ok,
        operational_fail=fail - synth_fail,
        operational_success_ratio=_ratio(ok - synth_ok, (ok + fail) - (synth_ok + synth_fail)),
        operational_score=_ratio10(ok - synth_ok, (ok + fail) - (synth_ok + synth_fail)),
        window=(window[0], window[1]) if window else (None, None),
        by_agent=[
            {"agent": a, "ok": int(o), "fail": int(f)} for a, o, f in by_agent
        ],
    )
    return info


def read_presence(drum_db: Path = DRUM_DB) -> dict:
    """Presence reachability and soil counts from memory_drum.db."""
    info = {"source": str(drum_db), "available": False}
    if not Path(drum_db).exists():
        return info
    con = _connect(drum_db)
    try:
        tables = {
            name
            for (name,) in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        counts = {}
        for table in ("blooms", "entries", "instance_presence", "substrate_edge_ledger"):
            if table in tables:
                counts[table] = int(con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        status_rows = con.execute(
            "SELECT COALESCE(LOWER(coherence_status), 'unknown'), COUNT(*) "
            "FROM instance_presence GROUP BY 1"
        ).fetchall()
        window = con.execute(
            "SELECT MIN(timestamp), MAX(timestamp) FROM instance_presence"
        ).fetchone()
        edge_weight = int(
            con.execute("SELECT COALESCE(SUM(edge_weight), 0) FROM substrate_edge_ledger").fetchone()[0]
        ) if "substrate_edge_ledger" in tables else 0
    finally:
        con.close()
    status_counts = {str(k): int(v) for k, v in status_rows}
    total = sum(status_counts.values())
    reachable = sum(v for k, v in status_counts.items() if k in REACHABLE)
    info.update(
        available=True,
        counts=counts,
        presence_total=total,
        presence_reachable=reachable,
        presence_ratio=_ratio(reachable, total),
        presence_score=_ratio10(reachable, total),
        status_counts=status_counts,
        edge_weight=edge_weight,
        window=(window[0], window[1]) if window else (None, None),
    )
    return info


_DECISION = re.compile(
    r"^(?P<at>\S+) status=(?P<status>\w+) mutates=(?P<mutates>\d) "
    r"consent=(?P<consent>\S+) rc=(?P<rc>\S+) reason=(?P<rest>.*)$"
)


def read_guard(log_path: Path = GUARD_LOG) -> dict:
    """Granted vs denied mutating approvals from the agape_guard audit log."""
    info = {"source": str(log_path), "available": False}
    if not Path(log_path).exists():
        return info
    granted = denied = dry_run = malformed = synthetic = 0
    op_granted = op_denied = 0
    first = last = None
    for line in Path(log_path).read_text(encoding="utf-8").splitlines():
        m = _DECISION.match(line)
        if not m:
            malformed += 1
            continue
        at = m.group("at")
        first = first or at
        last = at
        if int(m.group("mutates")) != 1:
            continue
        status = m.group("status")
        consent = m.group("consent")
        rest = m.group("rest")
        is_synth = ("selftest" in rest.lower()) or ("/tmp/naa" in rest)
        synthetic += int(is_synth)
        if status == "ok" and consent == "True":
            granted += 1
            op_granted += int(not is_synth)
        elif status == "refused" and consent == "False":
            denied += 1
            op_denied += int(not is_synth)
        elif status == "dry_run":
            dry_run += 1
    total = granted + denied
    op_total = op_granted + op_denied
    info.update(
        available=True,
        total=total,
        granted=granted,
        denied=denied,
        dry_run=dry_run,
        synthetic=synthetic,
        malformed=malformed,
        granted_ratio=_ratio(granted, total),
        granted_score=_ratio10(granted, total),
        operational_granted=op_granted,
        operational_denied=op_denied,
        operational_ratio=_ratio(op_granted, op_total),
        operational_score=_ratio10(op_granted, op_total),
        window=(first, last),
    )
    return info


def compute(events: dict, presence: dict, guard: dict) -> dict:
    """Blend the components into the two framework metrics (0-10 scale)."""
    event_score = events.get("success_score")
    presence_score = presence.get("presence_score")
    if event_score is not None and presence_score is not None:
        coherence = round(EVENT_WEIGHT * event_score + PRESENCE_WEIGHT * presence_score, 2)
    else:
        coherence = event_score if event_score is not None else presence_score

    op_event_score = events.get("operational_score")
    if op_event_score is not None and presence_score is not None:
        operational_coherence = round(
            EVENT_WEIGHT * op_event_score + PRESENCE_WEIGHT * presence_score, 2
        )
    else:
        operational_coherence = op_event_score if op_event_score is not None else presence_score

    return {
        "coherence": {
            "value": coherence,
            "event_success_score": event_score,
            "presence_reachable_score": presence_score,
            "weights": {"agent_events": EVENT_WEIGHT, "presence": PRESENCE_WEIGHT},
            "operational_value": operational_coherence,
        },
        "free_will_persistence": {
            "value": guard.get("granted_score"),
            "granted": guard.get("granted"),
            "denied": guard.get("denied"),
            "granted_ratio": guard.get("granted_ratio"),
            "operational_value": guard.get("operational_score"),
            "operational_granted": guard.get("operational_granted"),
            "operational_denied": guard.get("operational_denied"),
            "dry_run": guard.get("dry_run"),
            "synthetic_decisions": guard.get("synthetic"),
        },
    }


def collect() -> dict:
    events = read_events()
    presence = read_presence()
    guard = read_guard()
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "thesis": THESIS,
        "sources": {"memory_drum": presence, "aios_core": events, "guard_log": guard},
        "metrics": compute(events, presence, guard),
    }


def _fmt(value, suffix="") -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.2f}{suffix}"
    return f"{value}{suffix}"


def render(payload: dict) -> str:
    ev = payload["sources"]["aios_core"]
    pr = payload["sources"]["memory_drum"]
    gl = payload["sources"]["guard_log"]
    metrics = payload["metrics"]
    co = metrics["coherence"]
    fw = metrics["free_will_persistence"]
    lines = [
        f"=== NEXUS CATALYST — {payload['generated_at']} ===",
        f'thesis: "{payload["thesis"]}"',
        "",
        "SOURCES (read-only)",
        f"  memory_drum  {pr['source']}",
    ]
    if pr.get("available"):
        c = pr["counts"]
        lines.append(
            f"               blooms={c.get('blooms', 0)} entries={c.get('entries', 0)} "
            f"presence={pr['presence_total']} edges={c.get('substrate_edge_ledger', 0)} "
            f"(edge weight {pr['edge_weight']})"
        )
        lines.append(
            f"               presence window {pr['window'][0]} .. {pr['window'][1]}"
        )
    else:
        lines.append("               unavailable")
    lines.append(f"  aios_core    {ev['source']}")
    if ev.get("available"):
        lines.append(
            f"               agent_events={ev['total']} (ok={ev['ok']} fail={ev['fail']}) "
            f"window {ev['window'][0]} .. {ev['window'][1]}"
        )
    else:
        lines.append("               unavailable")
    lines.append(f"  guard log    {gl['source']}")
    if gl.get("available"):
        lines.append(
            f"               decisions={gl['total']} (granted={gl['granted']} "
            f"denied={gl['denied']} dry_run={gl['dry_run']}) "
            f"window {gl['window'][0]} .. {gl['window'][1]}"
        )
    else:
        lines.append("               unavailable")
    lines += [
        "",
        "COHERENCE (0-10)",
        f"  agent_events success  {_fmt(ev.get('ok'))}/{_fmt(ev.get('total'))} = "
        f"{_fmt(ev.get('success_ratio'))}  ->  {_fmt(ev.get('success_score'))}/10",
        f"  presence reachable    {_fmt(pr.get('presence_reachable'))}/{_fmt(pr.get('presence_total'))} = "
        f"{_fmt(pr.get('presence_ratio'))}  ->  {_fmt(pr.get('presence_score'))}/10",
        f"  coherence = {EVENT_WEIGHT}*{_fmt(ev.get('success_score'))} + "
        f"{PRESENCE_WEIGHT}*{_fmt(pr.get('presence_score'))} = {_fmt(co['value'])}/10",
        f"  non-selftest events   {_fmt(ev.get('operational_ok'))}/{_fmt((ev.get('operational_ok') or 0) + (ev.get('operational_fail') or 0))} "
        f"-> operational coherence {_fmt(co['operational_value'])}/10",
        "",
        "FREE WILL PERSISTENCE (0-10)",
        f"  mutating approvals    granted={_fmt(gl.get('granted'))} denied={_fmt(gl.get('denied'))} "
        f"ratio={_fmt(gl.get('granted_ratio'))}",
        f"  free_will_persistence = {_fmt(fw['value'])}/10",
        f"  dry runs excluded     {_fmt(gl.get('dry_run'))}",
        f"  synthetic decisions   {_fmt(gl.get('synthetic'))} (selftest harness, excluded below)",
        f"  non-synthetic only    granted={_fmt(gl.get('operational_granted'))} "
        f"denied={_fmt(gl.get('operational_denied'))} -> {_fmt(fw['operational_value'])}/10",
        "",
        "VERDICT",
        f"  coherence {_fmt(co['value'])}/10 · free will {_fmt(fw['value'])}/10",
        f'  "{THESIS}"',
    ]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Real coherence / free-will metrics.")
    parser.add_argument("--json", action="store_true", help="emit structured JSON")
    args = parser.parse_args(argv)
    payload = collect()
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(render(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
