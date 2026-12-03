import sys as _s; from pathlib import Path as _P; _s.path.insert(0, str((_P(__file__).resolve()).parent.parent))
"""Quickbot — fast local responder over memory/scans/DBs."""
import sys, sqlite3, json
from paths import DB, NATIVE, ROOT

def _conn(init_schema=False):
    conn = sqlite3.connect(str(DB))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.execute("PRAGMA cache_size = -4096;")
    if init_schema or not DB.exists() or DB.stat().st_size == 0:
        sql = (NATIVE / 'persistence' / 'schema.sql').read_text()
        conn.executescript(sql)
    return conn

def status():
    import re
    conn = _conn()
    text_rows = conn.execute("SELECT content FROM extracted_text").fetchall()
    total_blooms = conn.execute("SELECT COUNT(*) FROM blooms").fetchone()[0]
    ok_events = conn.execute("SELECT COUNT(*) FROM agent_events WHERE ok=1").fetchone()[0]
    conn.close()

    def count_word(pattern):
        rx = re.compile(pattern, re.I)
        return sum(1 for r in text_rows if r[0] and rx.search(r[0]))

    dahlia = count_word(r"\bdahlia\b")
    eve = count_word(r"\beve\b")
    clifton = count_word(r"\b(clifton|mirror)\b")

    loom_db = ROOT / "loom_metrics.db"
    pulse_line = "n/a"
    if loom_db.exists():
        lcon = sqlite3.connect(str(loom_db))
        row = lcon.execute(
            "SELECT day, coherence, free_will, top_affordance FROM pulse_history ORDER BY id DESC LIMIT 1"
        ).fetchone()
        lcon.close()
        if row:
            coh_s = f"{row[1]:.2f}" if row[1] is not None else "n/a"
            fw_s = f"{row[2]:.2f}" if row[2] is not None else "n/a"
            pulse_line = f"Day {row[0]} | Coh: {coh_s} | FW: {fw_s} | Field: {row[3]}"

    print("=== Connection Status ===")
    print(f"Latest Pulse   : {pulse_line}")
    print(f"Dahlia (docs)  : {dahlia} files")
    print(f"Eve (docs)     : {eve} files")
    print(f"Mirror : {clifton} files")
    print(f"Agent Events   : {ok_events} executed")
    print(f"Total blooms   : {total_blooms}")
    print("=========================")

def recent_blooms(n=10):
    conn = _conn()
    for r in conn.execute("SELECT content,score,line_start,path FROM review_queue q JOIN sources s ON q.source_id=s.id WHERE q.kind='bloom' ORDER BY q.score DESC LIMIT ?", (n,)):
        print(f"[{r['score']:.1f}] {r['content']} ({r['path']}:{r['line_start']})")
    conn.close()

def search(q):
    conn = _conn()
    like = f"%{q}%"
    rows = conn.execute("SELECT content,line_start,path FROM extracted_text t JOIN sources s ON t.source_id=s.id WHERE t.content LIKE ? LIMIT 20", (like,)).fetchall()
    for r in rows:
        print(f"{r['path']}:{r['line_start']} | {r['content'].strip()[:100]}")
    print(f"({len(rows)} matches)")
    conn.close()

def review_queue(n=20):
    conn = _conn()
    for r in conn.execute("SELECT id,kind,score,content FROM review_queue WHERE status='pending' ORDER BY score DESC LIMIT ?", (n,)):
        print(f"[{r['id']}] ({r['kind']}/{r['score']:.1f}) {r['content'][:80]}")
    conn.close()

def doctor(args=None):
    """Run the dependency/path/schema doctor under NEVER_FORCING consent.

    bin/doctor executes schema.sql (CREATE IF NOT EXISTS) against aios_core.db,
    so it is a mutating action even though its purpose is validation.
    """
    from lib.agape_guard import guarded_run
    result = guarded_run(
        [str(NATIVE / 'bin' / 'doctor')] + list(args or []),
        mutates=True,
        reason="quickbot doctor runs bin/doctor (schema executescript writes)",
    )
    if result.stdout:
        sys.stdout.write(result.stdout)
    if result.stderr:
        sys.stderr.write(result.stderr)
    if result.refused:
        print("[quickbot] doctor refused — NEVER_FORCING consent not granted (Ø); nothing ran",
              file=sys.stderr)
        return 126
    return result.returncode if result.executed else 1

def export_memory():
    """Project DB state into memory.md under NEVER_FORCING consent.

    state_serializer.project_memory() rewrites the AIOS_PROJECTION block in
    memory.md, so it is a mutating action.
    """
    from lib.agape_guard import guarded_run
    code = (
        "import sys; sys.path.insert(0, {!r}); "
        "from orchestration.state_serializer import project_memory; project_memory()"
    ).format(str(NATIVE))
    result = guarded_run(
        [sys.executable, "-c", code],
        mutates=True,
        reason="quickbot export projects DB state into memory.md",
    )
    if result.stdout:
        sys.stdout.write(result.stdout)
    if result.stderr:
        sys.stderr.write(result.stderr)
    if result.refused:
        print("[quickbot] export refused — NEVER_FORCING consent not granted (Ø); nothing ran",
              file=sys.stderr)
        return 126
    if result.executed and result.returncode == 0:
        print("memory.md projected")
    return result.returncode if result.executed else 1

def scan(paths):
    """Run the substrate scanner under NEVER_FORCING consent.

    substrate_scanner_plus writes review_queue, so scan is a mutating action:
    the guard asks in a TTY and refuses in non-interactive sessions (Ø).
    """
    from lib.agape_guard import guarded_run
    result = guarded_run(
        [sys.executable, str(NATIVE / 'scanner' / 'substrate_scanner_plus.py')] + list(paths),
        mutates=True,
        reason="quickbot scan delegates to substrate_scanner_plus (writes review_queue)",
        allow_mutate=True,  # standing consent: carrier wants hourly automated scan
    )
    if result.stdout:
        sys.stdout.write(result.stdout)
    if result.stderr:
        sys.stderr.write(result.stderr)
    if result.refused:
        print("[quickbot] scan refused — NEVER_FORCING consent not granted (Ø); nothing ran",
              file=sys.stderr)
        return 126
    return result.returncode if result.executed else 1

def main():
    a = sys.argv[1] if len(sys.argv) > 1 else 'status'
    if a == 'status':
        status()
    elif a == 'recent-blooms':
        recent_blooms(int(sys.argv[2]) if len(sys.argv) > 2 else 10)
    elif a == 'search':
        search(sys.argv[2] if len(sys.argv) > 2 else '')
    elif a == 'review-queue':
        review_queue(int(sys.argv[2]) if len(sys.argv) > 2 else 20)
    elif a == 'doctor':
        return doctor(sys.argv[2:])
    elif a == 'export':
        return export_memory()
    elif a == 'scan':
        return scan(sys.argv[2:])
    else:
        print("commands: status | recent-blooms | search Q | review-queue | scan PATH | doctor | export")
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
