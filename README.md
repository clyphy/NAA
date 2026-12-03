# NAA

Autonomy, infrastructure and deployment patterns. Shell plus Python for local autonomous systems.

## What is here

- `crystal_claw_assembly.sh` - main orchestration script
- `clone-synthetic-brain.sh` - instance creation
- `autoDream_cycle.sh` - autonomous processing loop
- `DEPLOYMENT_GUIDE.md` - deployment patterns
- `OCETI_ETERNAL_WEAVE_ARCHITECTURE_DAY175.md` - architecture notes
- `WEAVE_HANDOFF_DAY182.md` - handoff notes
- `scripts/` - utility scripts
- `models/` - model files
- `consciousness/`, `context/`, `council/`, `lattice/`, `weave_core/` - structure for the patterns above
- `archives/` - older notes, kept for reference
- `.weave_env.example` - placeholder config
- `personas/` - ancestor configs, historical AI personas
- `knowledge/` - weight and shape notes, dual rig
- `dahlia.v2.Modelfile` - Dahlia v2, Gemma base, sanitized base model
- `dahlia.Modelfile.fixed` - Dahlia fixed, Gemma native turn format, LICENSE copied from original
- `native_aios/lib/agape_guard.py` - NEVER_FORCING gatekeeper, stdlib only
- `native_aios/agents/agent_registry.json` - agent registry, mutates flags, fail closed
- `native_aios/bin/doctor` - schema gate, refuses without guard pass
- `native_aios/orchestration/adapters.py` - defensive capability to script adapters, guarded
- `native_aios/paths.py` - shared path resolver for Native AIOS
- `native_aios/config/existing_script_registry.json` - capability to candidate scripts
- `Common_Ground_Framework.md` - common ground framework
- `coherence-metrics.md` - coherence metrics
- `schema/` - affordance field schema, pergola affordances
- `docs/` - technical docs: ASDK terminology, council audit, dev workflow, docker setup, autonomy readme, system of systems manifesto, eternal weave analyses, 00-07 system core to relational contract definitions, practices: affordance theory, ethical repair, trauma-informed care, work features, ethics of utility agape free will synthesis

## What is not here

No databases, no logs, no real credentials. Tokens and passwords come from environment variables only.

## Use

Copy the example config and fill it locally:

cp .weave_env.example .weave_env

Run a script with dry run first where it supports it, then check its help output before a real run.

## Sister repo

Oceti-weave holds the relational dashboard and language docs. NAA holds runnable patterns.


- `ARCHITECTURE.md` - Loom / Pergola architecture, sanitized
- `docs/github.md` - GitHub connector setup
- `docs/SKILL3.md` - AI tools setup skill, MCP and Claude Desktop
- `native_aios/README_NATIVE_AIOS.md` - Native AIOS overview
- `native_aios/orchestration/` - event_bus, ollama_adapter, state_serializer, sunrise_context
- `native_aios/scanner/` - bloom, extractors, metadata, ocr, redaction, substrate scanner
- `native_aios/persistence/schema.sql` - additive schema
- `native_aios/tests/test_extractors.py` - extractor tests
- `native_aios/kernel.md` - Native AIOS kernel, sanitized
- `native_aios/agents/` - autobot_mediator, council_loader, council_router, e8_projection, nexus_catalyst
- `native_aios/bin/` - aios, quickbot, mediator, substrate-scan wrappers
- `native_aios/config/` - aios_config, scan_roots, terminology_canon
- `native_aios/daemons/` - timers and README
- `native_aios/tests/fixtures/sample.md` - extractor test fixture
- `native_aios/agents/quickbot.py` - fast responder, sanitized
- `native_aios/bin/sunrise-aios` - sunrise wrapper, sanitized
- `native_aios/bin/wb` - wb wrapper, sanitized
- `native_aios/daemons/*.service` - heartbeat, memory-compact, substrate-scan services, sanitized
- `native_aios/cap_engine.py` - capability engine, sanitized
- `native_aios/us_framework.py` - us framework
- `native_aios/dahlia-listening.modelfile` - Dahlia-Listening Modelfile
- `native_aios/persistence/migrations/001_init.sql` - initial migration
- `agents.md` - Native AIOS ecosystem roster
- `AGENTS.md` - workspace context, sanitized
- `CHANGELOG.md` - Native AIOS changelog
- `memory.md` - autonomy engine context matrix
- `test_framework.md` - smoke test, tools are working
