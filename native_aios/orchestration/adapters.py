import sys as _s; from pathlib import Path as _P; _s.path.insert(0, str((_P(__file__).resolve()).parent.parent))
"""Defensive capability->script adapters. Probe registry; first existing+exec wins.

Mutating capabilities — and capabilities routed to agents declared
``"mutates": true`` — are executed through :mod:`lib.agape_guard`, so
NEVER_FORCING consent is required before anything destructive runs.
A refusal returns rc=126 and executes nothing.  See docs/theology/NEVER_FORCING.md.
"""
import json, subprocess
from pathlib import Path
from paths import CONFIG, SCRIPTS, ROOT, NATIVE
from lib.agape_guard import guarded_run

REG = json.loads((CONFIG/'existing_script_registry.json').read_text())
AGENT_REGISTRY = NATIVE/'agents'/'agent_registry.json'
LOG = ROOT/'native_aios'/'logs'/'adapter.log'

# Capabilities known to mutate state/files. Keep in sync with the mutating
# entries in agents/agent_registry.json and docs/theology/NEVER_FORCING.md.
MUTATING = {
    'build_facets',     # creates/rewrites Ollama models
    'bridge',           # 100year_bridge.sh
    'council',          # council_ask.sh appends to memory_drum.entries
    'codex',            # seed_crystallization_codex.py writes crystallization.db
    'dream',            # autoDream_cycle.sh
    'mcp',              # weave_mcp_server.py
    'presence',         # instance_presence.py writes presence rows
    'quarantine',       # moves/isolates state
    'substrate_legacy', # substrate-scanner.py writes review_queue
    'sunrise',          # sunrise.sh writes logs/state
    'sunrise_patch',    # patches sunrise state
}


def _log(agent, event, detail, ok):
    import sqlite3
    from paths import DB
    try:
        conn = sqlite3.connect(str(DB))
        sql = (NATIVE/'persistence'/'schema.sql').read_text()
        conn.executescript(sql)
        conn.execute(
            "INSERT INTO agent_events(at,agent,event,detail,ok) VALUES(?,?,?,?,?)",
            (_now(), agent, event, detail, 1 if ok else 0),
        )
        conn.commit()
        conn.close()
    except Exception:
        pass
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG, 'a') as f:
            f.write(f"{_now()} {agent} {event} ok={ok} {detail}\n")
    except OSError:
        pass


def _now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def resolve(capability):
    for rel in REG.get(capability, []):
        p = ROOT/rel if not rel.startswith('/') else Path(rel)
        if p.exists():
            return p
    return None


def agent_declares_mutating(capability, script=None):
    """Return True when a capability or the agent it routes to may mutate.

    Declaration rules (fail closed):
      * capability is in ``MUTATING``                       -> True
      * agent registry entry matching the capability name   -> its ``mutates`` flag
      * resolved script matching a registered agent path    -> that agent's flag
      * unreadable/malformed registry                       -> True
    Missing ``mutates`` on a matched entry is treated as True.
    """
    if capability in MUTATING:
        return True
    try:
        registry = json.loads(AGENT_REGISTRY.read_text())
    except (OSError, json.JSONDecodeError):
        return True  # cannot verify declarations: fail closed
    target = Path(script).resolve() if script is not None else None
    for name, entry in registry.items():
        if not isinstance(entry, dict):
            continue
        rel = entry.get('path')
        matched = (name == capability) or (
            target is not None and rel is not None and (NATIVE/rel).resolve() == target
        )
        if not matched:
            continue
        if entry.get('mutates', True) is not False:
            return True
    return False


def call(capability, args=None, timeout=120, allow_exec=True, allow_mutate=False,
         mutates=None):
    """Run the first available script for a capability. Returns (rc, stdout, stderr, path).

    Mutating work (see :func:`agent_declares_mutating`) is executed only through
    ``agape_guard.guarded_run(..., mutates=True)``: consent is asked (and refused
    when non-interactive), or ``allow_mutate=True`` asserts a consent already
    granted upstream.  A refusal returns rc=126 and executes nothing.

    ``mutates`` overrides auto-detection: ``True``/``False`` forces the gate on/off.
    """
    p = resolve(capability)
    if p is None:
        _log('adapter', f'capability_missing:{capability}', '', False)
        return (127, '', f'no script for capability: {capability}', None)

    is_mutating = agent_declares_mutating(capability, p) if mutates is None else bool(mutates)

    if not allow_exec:
        _log('adapter', f'dry_probe:{p.name}', str(p), True)
        return (0, '', str(p), p)

    if is_mutating:
        result = guarded_run(
            _build_cmd(p, args),
            mutates=True,
            allow_mutate=allow_mutate,
            reason=f"adapter capability {capability!r}",
            timeout=timeout,
        )
        if result.refused:
            _log('adapter', f'refused_mutating:{capability}', result.detail, False)
            return (126, '', result.detail or 'NEVER_FORCING: consent not granted', p)
        if result.status == 'timeout':
            _log('adapter', f'timeout:{p.name}', str(args), False)
            return (124, result.stdout, result.detail, p)
        if result.status == 'error':
            _log('adapter', f'error:{p.name}', result.detail, False)
            return (1, '', result.detail, p)
        _log('adapter', f'called:{p.name}', f'rc={result.returncode} (mutating, consent)', result.returncode == 0)
        return (result.returncode, result.stdout, result.stderr, p)

    try:
        r = subprocess.run(_build_cmd(p, args), capture_output=True, text=True, timeout=timeout)
        _log('adapter', f'called:{p.name}', f'rc={r.returncode}', r.returncode == 0)
        return (r.returncode, r.stdout, r.stderr, p)
    except subprocess.TimeoutExpired:
        _log('adapter', f'timeout:{p.name}', str(args), False)
        return (124, '', f'timeout after {timeout}s', p)
    except Exception as e:
        _log('adapter', f'error:{p.name}', str(e), False)
        return (1, '', str(e), p)


def _build_cmd(p, args):
    if p.suffix == '.py':
        return ['python3', str(p)] + (args or [])
    return ['bash', str(p)] + (args or [])


def present(capability):
    return resolve(capability) is not None
