# AGENTS.md - Loom / Eternal Weave Workspace Context

## 🛑 Guardrails & Exclusions
* **Ignore Dot-Directories:** Never scan or read from dot-directories (`.adal`, `.agents`, `.claude`, `.continue`, `.windsurf`, etc.). They are configs for other tools and will pollute your context.
* **Ignore Build/Data Junk:** Do not traverse `venv/`, `node_modules/`, `__pycache__/`, or `databases/` unless explicitly instructed. 
* **Root:** Treat this directory (`NAA/`) as the root.
* **External Symlink:** `claw` points outside this workspace. Treat it as out-of-bounds unless explicitly asked.

## 🗺️ Directory Map (Source vs. Artifacts)
* **Core Engine:** `native_aios/` (agents, scanners, orchestration, daemons).
* **Main Code Surface:** `scripts/` (74 `.sh`, 49 `.py` — but ignore `scripts/node_modules/` and nested sub-projects like `ewos-aie-os/`).
* **Math & Coherence:** `lattice/` (E8 math), `consciousness/`, `weave_core/`.
* **Data / Memory Soil:** `databases/` (SQLite drums), `corpus/` (RAG text), `pergola/` (affordance manager soil).
* **Archives:** `archives/`, `_merged_from/`, `PXN_*`, and numbered root files (e.g., `ARCHITECTURE (1-4).md`). Treat as historical.

## 🧠 Core Purpose
"Loom" is a self-organizing system of systems with no central controller. 
- Memory is soil (SQLite drums), not a task ledger.
- A transductive bridge (heterogeneous substrates inducing structure in each other).
- "Pergola" manages affordances across personal/public/private/professional domains.
- Follow acentric invariants (bearing 122° NE, E8 coherence math, asymptotic convergence).