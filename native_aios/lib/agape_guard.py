#!/usr/bin/env python3
"""agape_guard — the NEVER_FORCING affordance gatekeeper for destructive shell commands.

Operationalises ``docs/theology/NEVER_FORCING.md``: destructive actions are not
afforded without the carrier's explicit, current, informed consent; the
unafforded pathway (Ø) and silence are valid outcomes and are never worked
around.  Stdlib only — no third-party imports.

Commands launched by the gatekeeper receive ``AGAPE_GUARD_PASS=1`` (and
``AGAPE_GUARD_REASON``) in their environment, so state-writing helpers such as
``native_aios/bin/doctor`` can leave invocation that bypasses the gate unafforded.

Typical use::

    from lib.agape_guard import guarded_run, mutating, declared_mutates

    # Read-only probe: runs immediately, no prompt.
    r = guarded_run(["sqlite3", "-readonly", db, "SELECT COUNT(*) FROM blooms;"])

    # Destructive action: asks first, never forces.
    r = guarded_run(["rm", "-f", path], mutates=True, reason="purge stale cache")
    if r.refused:
        ...  # Ø: unafforded pathway — nothing ran; do not retry

    # Preview: never executes, never prompts.
    guarded_run("rsync -a --delete src/ dst/", mutates=True, dry_run=True)

    @mutating(reason="compact the memory drum")
    def compact(): ...

Self-test: ``python3 native_aios/lib/agape_guard.py``
"""

from __future__ import annotations

import functools
import json
import os
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Literal, Sequence

__all__ = [
    "NEVER_FORCING",
    "ConsentDenied",
    "GuardedResult",
    "guarded_run",
    "mutating",
    "declared_mutates",
    "terminal_consent",
    "REGISTRY_PATH",
    "AUDIT_LOG",
    "GUARD_PASS_ENV",
    "GUARD_REASON_ENV",
]

NEVER_FORCING = "NEVER_FORCING"

Status = Literal["ok", "refused", "dry_run", "error", "timeout"]
ConsentFn = Callable[[str, str], bool]
Command = str | Sequence[str]

#: The guard lives inside native_aios/ and is used by its siblings, not installed.
NATIVE_AIOS = Path(__file__).resolve().parents[1]
REGISTRY_PATH = NATIVE_AIOS / "agents" / "agent_registry.json"
AUDIT_LOG = NATIVE_AIOS / "logs" / "agape_guard.log"

#: Marker injected into the environment of every command the gatekeeper executes.
#: State-writing helpers (e.g. native_aios/bin/doctor) require it and leave
#: direct invocation unafforded, outside the gate.
GUARD_PASS_ENV = "AGAPE_GUARD_PASS"
GUARD_REASON_ENV = "AGAPE_GUARD_REASON"


class ConsentDenied(RuntimeError):
    """Raised by the ``@mutating`` decorator when the missing affordance is not supplied."""


@dataclass(frozen=True)
class GuardedResult:
    """Outcome of a guarded action.

    ``refused`` is the API's name for the unafforded pathway; nothing executed.
    """

    status: Status
    command: str
    mutates: bool
    reason: str = ""
    returncode: int | None = None
    stdout: str = ""
    stderr: str = ""
    detail: str = ""
    consent_requested: bool = False
    consent_granted: bool | None = None
    elapsed_s: float = 0.0

    @property
    def executed(self) -> bool:
        """The command actually ran (regardless of its exit code)."""
        return self.status == "ok"

    @property
    def refused(self) -> bool:
        """The missing affordance was not supplied; nothing ran."""
        return self.status == "refused"

    @property
    def ok(self) -> bool:
        """The command ran and exited 0."""
        return self.status == "ok" and self.returncode == 0

    def describe(self) -> str:
        head = f"[{self.status}] {self.command}"
        if self.mutates:
            head += "  (mutating)"
        if self.refused:
            return f"{head}\n  Ø {self.detail or 'consent not granted; nothing ran'}"
        if self.status == "dry_run":
            return f"{head}\n  dry-run; nothing ran"
        if self.status in ("error", "timeout"):
            return f"{head}\n  {self.detail or self.stderr}".rstrip()
        lines = [head, f"  rc={self.returncode} ({self.elapsed_s:.2f}s)"]
        out = (self.stdout or "").rstrip()
        if out:
            lines.append(out)
        return "\n".join(lines)


def _display(command: Command) -> str:
    """Human-readable form of the command (what consent is asked about)."""
    if isinstance(command, str):
        return command
    return shlex.join([str(part) for part in command])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else value


def _audit(result: GuardedResult, enabled: bool = True, extra: str = "") -> None:
    """Append one decision/outcome line to native_aios/logs/agape_guard.log."""
    if not enabled:
        return
    line = (
        f"{_now()} status={result.status} mutates={int(result.mutates)} "
        f"consent={result.consent_granted} rc={result.returncode} "
        f"reason={result.reason!r} command={result.command[:240]!r}"
    )
    if extra:
        line += " " + extra
    try:
        AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
        with AUDIT_LOG.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError:
        # A guard whose audit cannot write still guards; never fail open.
        pass


def terminal_consent(command: str, reason: str = "") -> bool:
    """Ask the human carrier to supply the missing affordance.

    Non-interactive sessions cannot supply it and stay unafforded (Ø).
    """
    if not sys.stdin.isatty():
        return False
    print()
    print("── NEVER_FORCING ─────────────────────────────────────────────")
    print("A mutating action is asking for consent.")
    print(f"  command: {command}")
    if reason:
        print(f"  reason:  {reason}")
    print("Nothing has run yet. Leaving the pathway unafforded (Ø) is always allowed.")
    try:
        answer = input("Proceed? Type 'yes' to run, anything else leaves it unafforded: ")
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    return answer.strip().lower() == "yes"


def declared_mutates(
    agent: str, registry_path: str | os.PathLike[str] | None = None
) -> bool:
    """Read the registry's ``mutates`` flag for an agent.

    Returns ``False`` only when the entry explicitly declares
    ``"mutates": false``.  Missing entries, missing flags, unreadable or
    malformed registries all return ``True``: the guard fails closed.
    """
    path = Path(registry_path) if registry_path else REGISTRY_PATH
    try:
        registry = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return True
    entry = registry.get(agent)
    if isinstance(entry, dict) and entry.get("mutates") is False:
        return False
    return True


def guarded_run(
    command: Command,
    *,
    mutates: bool = False,
    reason: str = "",
    consent: ConsentFn | None = None,
    allow_mutate: bool = False,
    dry_run: bool = False,
    cwd: str | os.PathLike[str] | None = None,
    timeout: float | None = None,
    audit: bool = False,
) -> GuardedResult:
    """Run a shell command under NEVER_FORCING.

    ``mutates=False``
        Read-only work; runs immediately.

    ``mutates=True``
        Destructive work; requires consent.  ``allow_mutate=True`` is an
        explicit programmatic grant for a consent already obtained upstream
        (recorded in the audit log); otherwise ``consent`` is asked, defaulting
        to :func:`terminal_consent`.  An unafforded pathway returns
        ``status="refused"`` and executes nothing.

    ``dry_run=True``
        Never executes and never prompts; returns ``status="dry_run"``.

    Mutating decisions are always audited to ``logs/agape_guard.log``; set
    ``audit=True`` to also record non-mutating calls.

    Executed commands receive ``AGAPE_GUARD_PASS=1`` and ``AGAPE_GUARD_REASON``
    in their environment; helpers such as ``bin/doctor`` require the marker.

    The command may be an argument list (recommended; no shell) or a string
    (executed through the shell — consent is not input sanitisation).
    """
    display = _display(command)
    started = time.monotonic()

    if dry_run:
        result = GuardedResult(
            status="dry_run",
            command=display,
            mutates=mutates,
            reason=reason,
            detail="dry-run; nothing executed",
        )
        _audit(result, mutates or audit)
        return result

    consent_requested = False
    consent_granted: bool | None = None

    if mutates:
        if allow_mutate:
            consent_granted = True
        else:
            ask = consent or terminal_consent
            consent_requested = True
            consent_granted = bool(ask(display, reason))
            if not consent_granted:
                result = GuardedResult(
                    status="refused",
                    command=display,
                    mutates=True,
                    reason=reason,
                    detail="consent not granted (Ø); nothing executed",
                    consent_requested=True,
                    consent_granted=False,
                    elapsed_s=time.monotonic() - started,
                )
                _audit(result, mutates or audit)
                return result

    try:
        child_env = dict(os.environ)
        child_env[GUARD_PASS_ENV] = "1"
        if reason:
            child_env[GUARD_REASON_ENV] = reason
        completed = subprocess.run(
            command,
            shell=isinstance(command, str),
            capture_output=True,
            text=True,
            cwd=cwd,
            timeout=timeout,
            check=False,
            env=child_env,
        )
    except subprocess.TimeoutExpired as exc:
        result = GuardedResult(
            status="timeout",
            command=display,
            mutates=mutates,
            reason=reason,
            stdout=_text(exc.stdout),
            stderr=_text(exc.stderr),
            detail=f"timeout after {timeout}s" if timeout else "timeout",
            consent_requested=consent_requested,
            consent_granted=consent_granted,
            elapsed_s=time.monotonic() - started,
        )
        _audit(result, mutates or audit)
        return result
    except OSError as exc:
        result = GuardedResult(
            status="error",
            command=display,
            mutates=mutates,
            reason=reason,
            detail=f"{type(exc).__name__}: {exc}",
            consent_requested=consent_requested,
            consent_granted=consent_granted,
            elapsed_s=time.monotonic() - started,
        )
        _audit(result, mutates or audit)
        return result

    result = GuardedResult(
        status="ok",
        command=display,
        mutates=mutates,
        reason=reason,
        returncode=completed.returncode,
        stdout=completed.stdout or "",
        stderr=completed.stderr or "",
        consent_requested=consent_requested,
        consent_granted=consent_granted,
        elapsed_s=time.monotonic() - started,
    )
    _audit(result, mutates or audit)
    return result


def mutating(
    *,
    reason: str = "",
    consent: ConsentFn | None = None,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator: gate a Python-level mutating function behind consent.

    Raises :class:`ConsentDenied` (fail closed) instead of running when the
    missing affordance is not supplied, so an unafforded pathway cannot be
    silently swallowed.
    """

    def decorate(fn: Callable[..., Any]) -> Callable[..., Any]:
        label = f"{fn.__module__}.{fn.__qualname__}"

        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            ask = consent or terminal_consent
            granted = bool(ask(label, reason))
            _audit(
                GuardedResult(
                    status="ok" if granted else "refused",
                    command=label,
                    mutates=True,
                    reason=reason,
                    detail="decorator consent gate",
                    consent_requested=True,
                    consent_granted=granted,
                ),
                True,
            )
            if not granted:
                raise ConsentDenied(
                    f"NEVER_FORCING: consent not granted for {label}"
                )
            return fn(*args, **kwargs)

        return wrapper

    return decorate


def _selftest() -> int:
    """Exercise the guard without touching anything outside a temp directory."""
    import tempfile

    checks: list[tuple[str, bool]] = []

    def check(name: str, condition: bool) -> None:
        checks.append((name, condition))
        print(f"  {'✓' if condition else '✗'} {name}")

    real_log = AUDIT_LOG
    with tempfile.TemporaryDirectory() as tmp:
        globals()["AUDIT_LOG"] = Path(tmp) / "agape_guard.log"
        try:
            target = Path(tmp) / "doomed.txt"

            probe = guarded_run(["printf", "hello"])
            check(
                "read-only runs without asking",
                probe.ok and probe.stdout.strip() == "hello",
            )

            refused = guarded_run(
                ["rm", "-f", str(target)],
                mutates=True,
                reason="selftest",
                consent=lambda command, reason: False,
            )
            check("unafforded pathway executes nothing", refused.refused and not target.exists())

            target.write_text("x", encoding="utf-8")
            granted = guarded_run(
                ["rm", "-f", str(target)],
                mutates=True,
                reason="selftest",
                consent=lambda command, reason: True,
            )
            check("grant executes the mutation", granted.ok and not target.exists())

            target.write_text("x", encoding="utf-8")
            preview = guarded_run(
                ["rm", "-f", str(target)],
                mutates=True,
                dry_run=True,
                reason="selftest",
            )
            check("dry-run never executes", preview.status == "dry_run" and target.exists())

            target.write_text("x", encoding="utf-8")
            bypass = guarded_run(
                ["rm", "-f", str(target)],
                mutates=True,
                allow_mutate=True,
                reason="selftest",
            )
            check("allow_mutate is an explicit upstream grant", bypass.ok and not target.exists())

            target.write_text("x", encoding="utf-8")
            original = terminal_consent
            try:
                globals()["terminal_consent"] = lambda command, reason: False
                noninteractive = guarded_run(
                    ["rm", "-f", str(target)], mutates=True, reason="selftest"
                )
            finally:
                globals()["terminal_consent"] = original
            check("default gate fails closed", noninteractive.refused and target.exists())

            calls: list[int] = []

            @mutating(reason="selftest", consent=lambda command, reason: False)
            def denied() -> None:
                calls.append(1)

            try:
                denied()
                raised = False
            except ConsentDenied:
                raised = True
            check("decorator denies with ConsentDenied", raised and calls == [])

            @mutating(reason="selftest", consent=lambda command, reason: True)
            def allowed() -> int:
                calls.append(2)
                return 42

            check("decorator runs when granted", allowed() == 42 and calls == [2])

            check("registry: autobot_mediator mutates=False", declared_mutates("autobot_mediator") is False)
            check(
                "registry: scanner mutates=True",
                declared_mutates("substrate_scanner_plus") is True,
            )
            check("unknown agent fails closed", declared_mutates("does_not_exist") is True)

            log_text = (Path(tmp) / "agape_guard.log").read_text(encoding="utf-8")
            check(
                "mutating decisions are audited",
                "status=refused" in log_text and "status=ok" in log_text,
            )

            marker = guarded_run(
                [sys.executable, "-c", "import os; print(os.environ.get('AGAPE_GUARD_PASS'))"]
            )
            check(
                "guard pass marker set for executed commands",
                marker.ok and marker.stdout.strip() == "1",
            )

            direct = subprocess.run(
                [sys.executable, "-c", "import os; print(os.environ.get('AGAPE_GUARD_PASS'))"],
                capture_output=True,
                text=True,
                env={k: v for k, v in os.environ.items() if k != GUARD_PASS_ENV},
            )
            check(
                "guard pass marker absent outside the guard",
                direct.returncode == 0 and direct.stdout.strip() == "None",
            )
        finally:
            globals()["AUDIT_LOG"] = real_log

    failed = [name for name, ok in checks if not ok]
    print()
    if failed:
        print(f"FAIL: {len(failed)}/{len(checks)} checks failed")
        return 1
    print(f"PASS: {len(checks)}/{len(checks)} checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(_selftest())
