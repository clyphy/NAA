# Council Routing Audit — Loom / Eternal Weave (NAA)

**Date:** 2026-11-05
**Scope:** `native_aios/agents/council_*`, `native_aios/orchestration/`, `scripts/council_*`, `scripts/agent_claw.py`, `scripts/council_mesh_trailer.py`, `scripts/dahlia_council_vote.py`
**Method:** static read + targeted runtime checks (`aios council`, `council_wake.sh`, `daily_drum_check.py`, `ollama list`, read-only SQLite schema queries). No source files were modified during the audit.
**Link convention:** paths are relative to the repository root; links below are written relative to `docs/` (`../<path>`) so they resolve from this file.

---

## TL;DR

There are **two independent "council" implementations** that share almost nothing:

- a **Python router** (`native_aios/agents/council_router.py`) reached only via `aios council …`
- a **shell router** (`scripts/council_ask.sh` + four sibling scripts) reached only via `agent_claw.py` or directly

The Python side works (verified by running it), but its model-preference logic is silently broken. The shell side has the better routing idea but points at an old home directory, missing DB tables, and non-existent model names — most of it degrades silently instead of failing loudly. Below: how it actually routes, then every broken reference that was verified.

---

## 1. The four "councils"

| File | Role | Entry point | Live state |
|---|---|---|---|
| [council_router.py](../native_aios/agents/council_router.py) | serial single-model Ollama router | `aios council Q` ([bin/aios:12](../native_aios/bin/aios:12)) | ✅ runs, ⚠️ priority broken |
| [council_ask.sh](../scripts/council_ask.sh) | keyword→facet router + drum log | `agent_claw.py:92`; capability `council` in [existing_script_registry.json:6](../native_aios/config/existing_script_registry.json:6) | ⚠️ routes but falls back every time |
| [council_session.sh](../scripts/council_session.sh) | fixed M.O.T.H.E.R. 6-model pulse | registry candidate #2 | ✅ works (models exist) |
| [council_wake.sh](../scripts/council_wake.sh) | banner + drum count | `council_core.sh:17` | ⚠️ count query fails, prints fallback |
| [council_core.sh](../scripts/council_core.sh) | tmux 3-pane session | registry candidate #3 | ✅ launches, pane query degraded |
| [council_reads_db.sh](../scripts/council_reads_db.sh) | interactive 9-option DB-reading menu | registry candidate #4 | ❌ most options dead |
| [council_mesh_trailer.py](../scripts/council_mesh_trailer.py) | writes `substrate_edge_ledger` graph table | manual/CLI | ✅ works (own schema) |
| [dahlia_council_vote.py](../scripts/dahlia_council_vote.py) | 12 Dahlia seats + confluence + elders vote | manual/CLI | ✅ works (one elder model missing) |
| [council/council_ask.sh](../council/council_ask.sh) | **stale duplicate**, not in registry | nothing | ❌ dead copy |
| [council_loader.py](../native_aios/agents/council_loader.py) | creates facet models via `ollama create` | nothing | ❌ orphaned, paths broken |
| [e8_projection_router.py](../native_aios/agents/e8_projection_router.py) | 8-D vector "routing" | nothing | ❌ orphaned, numpy missing |

---

## 2. How routing actually works

### A. Python route: `aios council "question"`

`bin/aios council` → `python3 native_aios/agents/council_router.py QUESTION` → `ask()` in [council_router.py:8](../native_aios/agents/council_router.py:8):

1. **Context injection.** `with_context(q)` ([sunrise_context.py:20](../native_aios/orchestration/sunrise_context.py:20)) prepends a carrier frame built from `identity.json` + `config/terminology_canon.json`.
2. **Availability probe.** `ollama_adapter.available()` checks `shutil.which('ollama')`. If absent, it prints a **prompt packet** and returns (the designed degraded mode from `agents.md`).
3. **Model selection.** `ollama_adapter.first_available(PREFERRED)` walks `['dahlia','eve','clifton-mirror','qwen2.5:3b','llama3.2:3b','llama3.2:latest']` and runs the **first exact match** against `ollama list`.
4. **One call, not a fan-out.** `ollama run <model> <prompt>` once, print stdout.
5. **Telemetry.** `event_bus.emit(...)` appends an `agent_events` row in `native_aios/persistence/aios_core.db`.

So "council routing" in Python is **first-available-model selection**, not the "dahlia → eve → clifton-mirror → facets, integrate responses" fan-out that [agents.md:19-22](../agents.md:19) claims. There is no aggregation step, no second model, no drum write.

Verified end-to-end: `aios council "ping"` returned `"The field is the axis."` — but it routed to **`qwen2.5:3b`**, skipping `dahlia`, `eve`, and `clifton-mirror`. See the bug in §3.1.

### B. Shell route: `scripts/council_ask.sh`

[scripts/council_ask.sh](../scripts/council_ask.sh) is a keyword router:

1. **Regex → preferred facet** ([lines 14-26](../scripts/council_ask.sh:14)): witness/somatic words → `witness-dahlia`; archive/recall/drum → `archivist-dahlia`; status/health → `monitor-dahlia`; model/clyph → `dahlia`; else `dahlia`.
2. **Fallback chain** ([line 45](../scripts/council_ask.sh:45)): `"$PREFERRED"` → `dahlia` → `witness-dahlia` → `tinydolphin`, each run as `timeout 90 ollama run`, first non-empty stdout wins.
3. **Drum log** ([lines 59-68](../scripts/council_ask.sh:59)): `INSERT INTO entries (timestamp, content, source)` into `~/memory_drum.db`.
4. Prints the winning response.

Because the facet names are inverted (`witness-dahlia` vs the installed `dahlia-witness`) and `monitor-dahlia` doesn't exist, step 1 always misses and the chain resolves on `dahlia` (`dahlia:latest` exists). Step 3 always fails: `~/memory_drum.db` doesn't exist **and** the canonical drum has no `entries` table.

**Caller seam:** [agent_claw.py:92](../scripts/agent_claw.py:92) does `bash {SCRIPTS}/council_ask.sh '{enriched_task}'` — the only live Python→shell council invocation. Note the f-string single-quoting: a task containing `'` breaks the command. `agent_claw.py` itself appears unreferenced by any script (orphan).

### C. The rest

- **`council_core.sh`** — the closest thing to an orchestrator: opens a tmux session `oceti-weave` with three panes (wake banner, a 30s DB row-count watch, `tail -f logs/witness.log`), then attaches. It does not call the Python router.
- **`council_session.sh`** — hard-coded six sequential `ollama run dahlia-*` calls spelling M.O.T.H.E.R. (archivist/architect/guardian/weaver/witness/relational). All six models exist; no DB access.
- **`council_reads_db.sh`** — an interactive menu that maps council seats to drums (`dahlia-archivist` reads `blooms`, `dahlia-witness` reads `guardian_log`, etc.) and pipes query output into `ollama run`. Paths/schema are from an older tree (see §3).
- **`dahlia_council_vote.py`** — a proper sequential consensus run: readiness round (witness first), vote on formula A vs B across 12 `dahlia-<seat>` models, then confluence and elder seats; JSON log; models are run one at a time for the 6.98 GiB RAM budget. This is the most robust script of the set.
- **`council_mesh_trailer.py`** — creates `substrate_edge_ledger` in the canonical drum and queries node neighborhoods; self-contained, schema-creating.

**Key structural finding:** the Python router and the shell scripts are **not wired to each other**. `autobot_mediator` only calls `adapters.present('council')` as a health check ([autobot_mediator.py:27-29](../native_aios/agents/autobot_mediator.py:27)) and routes "council" tasks to the *Python* router ([line 67-68](../native_aios/agents/autobot_mediator.py:67)). `orchestration/adapters.py` has `call()`, but **nothing ever calls `call('council')`**. So the registry entry is declarative only. They also write different stores: Python → `aios_core.db.agent_events`, shell → `memory_drum.entries`.

---

## 3. Broken references (verified, not inferred)

### 3.1 Python side

| Ref | Problem | Evidence | Fix |
|---|---|---|---|
| [council_router.py:7](../native_aios/agents/council_router.py:7) `PREFERRED=['dahlia','eve','clifton-mirror',...]` | installed names are `dahlia:latest`, `eve:latest`, `clifton-mirror:latest`; [ollama_adapter.first_available](../native_aios/orchestration/ollama_adapter.py:26) uses exact `m in models` | `aios council ping` routed to **qwen2.5:3b** despite dahlia existing | match on name or `name:tag` prefix |
| `agents.md` "serial fan-out … integrates responses" | code selects one model; no fan-out/integration | `ask()` calls `run()` once | implement loop + synthesis, or fix doc |
| [council_loader.py:14](../native_aios/agents/council_loader.py:14) `../modelfiles/facets/{name}.modelfile` | CWD-relative path is wrong from every plausible cwd; `dahlia.modelfile` doesn't exist (only `dahlia-core.modelfile`); no `nox/dot/axiom.modelfile`; base model `mistral` not installed | `ls modelfiles/facets`; `ollama list` has no `mistral` | absolute `ROOT/'modelfiles'/'facets'`, correct filenames, real base model |
| `council_loader.py` bare `except:` | every `ollama create` failure silently prints "✗ name – check modelfile" | lines 12-18 | log the actual error |
| [e8_projection_router.py:1](../native_aios/agents/e8_projection_router.py:1) `import numpy` | numpy not installed for system `python3` (3.15.2) | `python3 -c "import numpy"` → ModuleNotFoundError | install numpy or drop module |
| [native_aios/aios_core.db](../native_aios/aios_core.db) | dangling symlink → `<local-path>/aios_core.db` (dir gone) | `readlink -f` / `test -e` fails | remove symlink; real DB is `persistence/aios_core.db` |
| [daemons/*.service:3](../native_aios/daemons/aios-heartbeat.service:3) ExecStart | doubled old path `~/projects/Human-AI/projects/Human-AI/core/Autonomy/native_aios/bin/aios` — missing | path check | regenerate units against `NAA/native_aios/bin/aios` |
| [agent_claw.py:19](../scripts/agent_claw.py:19) `CODEX_DB = ~/ETERNAL_WEAVE_MASTER/crystallization.db` | directory missing → codex context always `None` | `ls ~/ETERNAL_WEAVE_MASTER` fails | point to `databases/crystallization.db` |
| [agent_claw.py:53-54](../scripts/agent_claw.py:53) `SELECT L_value …` / `COUNT(*) FROM entries` | canonical `blooms` has no `L_value`; no `entries` table → `drum_state()` always returns `None` | PRAGMA + sqlite error | align with real schema |

Working Python wiring (verified, so you don't chase it): `paths.py` resolves correctly; `orchestration/` imports as a namespace package; `ollama_adapter` reads `config/aios_config.json`; `event_bus` reads `persistence/schema.sql`; `sunrise_context` reads `identity.json` + `config/terminology_canon.json`; `aios doctor` reports 17 tables OK.

### 3.2 Shell side / shared contract

| Ref | Problem | Evidence |
|---|---|---|
| [council_ask.sh:10](../scripts/council_ask.sh:10) `DRUM=~/memory_drum.db` | file **missing**; canonical is `databases/memory_drum.db` → `pergola/personal/soil/memory_drum.db`. `sqlite3.connect` would create an empty DB, then `INSERT INTO entries` fails — swallowed by `2>/dev/null` | `ls ~/memory_drum.db` → missing; `sqlite3 … "SELECT COUNT(*) FROM entries"` → **no such table: entries** |
| [council_ask.sh:14-26](../scripts/council_ask.sh:14) | `witness-dahlia`, `archivist-dahlia`, `monitor-dahlia` don't exist (installed: `dahlia-witness`, `dahlia-archivist`; no monitor model at all). Also duplicated `affordances\|affordances` typo in two branches | `ollama list` check |
| [council_ask.sh:46](../scripts/council_ask.sh:46) | fixed shared `/tmp/council_response.txt` (race/clobber); unquoted task in caller | code read |
| [council_wake.sh:12](../scripts/council_wake.sh:12) | `entries` table missing → falls back to literal `"memory_drum reachable"`; running it produced exactly that | execution |
| [council_core.sh:20](../scripts/council_core.sh:20) | watch pane runs the same `entries` query → prints `no-db` every 30 s | code + same table check |
| [council_reads_db.sh:8-11](../scripts/council_reads_db.sh:8) `WEAVE_DIR=~/oceti-weave`, `MASTER_DIR=~/ETERNAL_WEAVE_MASTER` | `~/oceti-weave` exists but has **no** `memory_drum.db`; `~/ETERNAL_WEAVE_MASTER` doesn't exist. All DB paths dead | path checks |
| [council_reads_db.sh:157](../scripts/council_reads_db.sh:157) `SELECT timestamp, pattern FROM blooms` etc. | canonical `memory_drum.blooms` has `content/score/created_at/tags/affordances/size` — **no `timestamp`, no `pattern`** (only `surface_blooms.blooms` has those). `init_memory_drum.sql` defines the full schema but was never applied to the live drum | PRAGMA queries |
| [council_reads_db.sh:163](../scripts/council_reads_db.sh:163) `guardian_log`, [175](../scripts/council_reads_db.sh:175) `affordances_freq` | no `guardian_log` table anywhere live (only in `archives/oceti_autobuild_zorin.sh`); live table is `affordance_freq` **singular** | sqlite_master checks over all `pergola/personal/soil/*.db` |
| [council_reads_db.sh:199](../scripts/council_reads_db.sh:199) `clifton_blooms` table | `databases/clifton_blooms.db` exists but its table is `blooms`, not `clifton_blooms` | `.tables` |
| [council_reads_db.sh:170](../scripts/council_reads_db.sh:170) crystallization query | `SELECT * FROM sqlite_master …` returns schema metadata, not phase-transition rows; also wrong path (`~/ETERNAL_WEAVE_MASTER` vs `databases/crystallization.db`, which has `crystals`, `promoted_crystals`) | code + `.tables` |
| [council_reads_db.sh:183](../scripts/council_reads_db.sh:183) `watcher-dahlia monitor-dahlia police-dahlia` | none installed | `ollama list` |
| [council/council_ask.sh](../council/council_ask.sh) | stale duplicate: `DB=~/memory_drum.db` missing, `LOG=~/NAA/logs/council.log` (old tree), `pause-light`/`flame-dahlia`/`sentinel-dahlia`/`gardener-dahlia`/`daahlia-relational` (typo) all missing, `dual_blooms` table exists nowhere live | full check |
| [dahlia_council_vote.py:87](../scripts/dahlia_council_vote.py:87) `mistral-nemo:latest` | only missing model in the vote roster (all 13 `dahlia-*` seats **do** exist — its own comment "only dahlia-relational is known to exist" is stale, as is "clyphbert not installed yet"; both are installed) | `ollama list` |
| [dahlia_council_vote.py:38](../scripts/dahlia_council_vote.py:38) | `OUT` defaults to CWD, so runs from different dirs scatter `council_vote_log.json` (root already has 3 vote logs) | code + root files |
| generators | [autonomy_assemble_aios.sh:1184](../native_aios/autonomy_assemble_aios.sh:1184) regenerates `council_router.py`; [crystal_claw_assembly.sh:30](../crystal_claw_assembly.sh:30) regenerates `council_ask.sh`. Two separate assemblers own the two halves of "council"; today they emit copies identical to the checked-in files, but nothing keeps them in sync | diff: embedded router == current file |

**One subtle thing that is *not* broken:** `agent_claw.py`'s `DRUM = HOME / CANONICAL_DRUM` looks wrong, but `pathlib` discards the left operand when the right is absolute, so it resolves correctly.

---

## 4. Minimal fix order

1. **One canonical drum path** — a single `CANONICAL_DRUM` env/`paths.py` constant; replace `~/memory_drum.db`, `~/oceti-weave`, `~/ETERNAL_WEAVE_MASTER` across shell scripts. `scripts/daily_drum_check.py` already models the right pattern (`CANONICAL_DRUM` overridable, read-only URI).
2. **Reconcile the drum schema** — either apply `databases/init_memory_drum.sql` (adds `timestamp`, `pattern`, …) or rewrite queries against the live `blooms` columns. Add the missing `entries` table (used by at least 8 scripts) or migrate those writers to `blooms`.
3. **Fix the Python model matcher** — prefix/tag-insensitive `first_available`, so `dahlia:latest`/`eve:latest`/`clifton-mirror:latest` actually win.
4. **Fix shell model names** — `dahlia-witness`/`dahlia-archivist` (not the reverse), drop `monitor/watcher/police-dahlia` or create them, fix `daahlia-relational`.
5. **Delete or repair the orphans** — `council/council_ask.sh`, `council_loader.py`, `e8_projection_router.py` (install numpy first).
6. **Wire or document the seam** — either have `adapters.call('council')` actually used (and add `allow_mutate` semantics for drum writes), or state that the Python and shell councils are separate organs.

---

## Verification notes

No files were modified during the audit. Runtime checks performed:

- `aios council "ping"` — loaded `qwen2.5:3b` briefly; appended one `agent_events` row to `native_aios/persistence/aios_core.db`.
- `scripts/council_wake.sh` — printed `"memory_drum reachable"` (degraded fallback).
- `python3 scripts/daily_drum_check.py` — exit 1: `no such table: entries`.
- `ollama list` — 56 models; cross-checked every model name referenced by the council scripts.
- Read-only SQLite schema queries limited to targeted files (`pergola/personal/soil/*.db`, `databases/clifton_blooms.db`, `databases/crystallization.db`, named backups) — not a `databases/` traversal.
