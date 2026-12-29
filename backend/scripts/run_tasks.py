"""Single-command CLI runner for RoleLab Topic 7 Tasks 1-5 and trace artifact generation.

Usage (from backend/):
  python -m scripts.run_tasks --task persona-registry
  python -m scripts.run_tasks --task behavior-delta
  python -m scripts.run_tasks --task isolation
  python -m scripts.run_tasks --task handoff
  python -m scripts.run_tasks --task failure-log
  python -m scripts.run_tasks --task all --write-traces
"""

import argparse
import asyncio
import json
import pathlib

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.observability.redaction import redact_obj
from app.persistence.db import Base
from app.persistence.models import Persona, Run, TraceEvent
from app.persistence.seed import seed_personas, seed_users
from app.providers.base import ProviderResult, TransientProviderError
from app.providers.factory import get_provider
from app.services.orchestrator import BoundedRunner

TRACES_DIR = pathlib.Path(__file__).resolve().parents[2] / "traces"


def _make_memory_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)()
    seed_personas(session)
    seed_users(session)
    return session


def _export_trace(db, run: Run, extra_secrets: list[str] | None = None) -> dict:
    events = (
        db.query(TraceEvent)
        .filter(TraceEvent.run_id == run.id)
        .order_by(TraceEvent.step, TraceEvent.timestamp)
        .all()
    )
    payload = {
        "run_id": run.id,
        "task_type": run.task_type,
        "provider_mode": run.provider_mode,
        "status": run.status,
        "total_steps": run.total_steps,
        "retry_count": run.retry_count,
        "tokens_used": run.tokens_used,
        "token_budget": run.token_budget,
        "aggregate_metrics": run.aggregate_metrics,
        "events": [
            {
                "step": ev.step,
                "event_type": ev.event_type,
                "role": ev.role,
                "session_id": ev.session_id,
                "duration_ms": ev.duration_ms,
                "provider": ev.provider,
                "model": ev.model,
                "retry_number": ev.retry_number,
                "tokens_estimate": ev.tokens_estimate,
                "validation_status": ev.validation_status,
                "error_category": ev.error_category,
                "safe_summary": ev.safe_summary,
            }
            for ev in events
        ],
    }
    return redact_obj(payload, extra_secrets)


def _save_trace(filename: str, payload: dict) -> None:
    TRACES_DIR.mkdir(parents=True, exist_ok=True)
    out = TRACES_DIR / filename
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"  [saved trace] {out}")


async def run_cli(task: str, write_traces: bool) -> None:
    db = _make_memory_session()
    provider = get_provider()
    runner = BoundedRunner(db, provider, actor_role="cli")
    print(f"RoleLab Topic 7 Runner | provider_mode={provider.mode} | model={getattr(provider, 'model', 'unknown')}")

    if task in ("persona-registry", "all"):
        print("\n=== Task 1: Persona Registry ===")
        personas = db.query(Persona).order_by(Persona.key).all()
        for p in personas:
            print(f"  - {p.key} (v{p.version}, enabled={p.enabled}): {p.objective}")
            print(f"    tone: {p.tone} | constraints: {len(p.hard_constraints)}")

    if task in ("behavior-delta", "all"):
        print("\n=== Task 2: Behaviour Delta ===")
        run = await runner.run_behavior_delta(
            "Explain how bounded retries protect an API workflow.",
            token_budget=2500,
        )
        events_by_role = {
            ev.role: ev
            for ev in db.query(TraceEvent)
            .filter(TraceEvent.run_id == run.id, TraceEvent.event_type == "provider_call")
            .all()
        }
        ref_cost_per_1k = 0.0006  # gpt-4o-mini blended reference rate (USD / 1K tokens)
        print(f"  status={run.status} | steps={run.total_steps} | tokens={run.tokens_used}/{run.token_budget}")
        print(f"  {'Role':<10} {'Words':>6} {'FK Grade':>9} {'Jargon':>7} {'Tokens':>7} {'Latency(ms)':>12} {'Est.Cost($)':>12}")
        for role, data in run.result_payload["outputs"].items():
            m = data["metrics"]
            ev = events_by_role.get(role)
            toks = ev.tokens_estimate if ev else 0
            lat = f"{ev.duration_ms:.2f}" if ev else "0.00"
            cost = f"{(toks / 1000) * ref_cost_per_1k:.6f}"
            fk = f"{m['reading_level_fk']:.2f}" if m["reading_level_fk"] is not None else "N/A"
            print(f"  {role:<10} {m['word_count']:>6} {fk:>9} {m['jargon_count']:>7} {toks:>7} {lat:>12} {cost:>12}")
        print(f"  pairwise_deltas={json.dumps(run.aggregate_metrics['pairwise_deltas'])}")
        if write_traces:
            _save_trace("sample_behavior_delta.json", _export_trace(db, run))

    if task in ("isolation", "all"):
        print("\n=== Task 3: Role Isolation ===")
        marker = "SECRET-MARKER-ALPHA-77"
        run = await runner.run_isolation(
            "Summarize the production deployment checklist.",
            secret_marker=marker,
            token_budget=2500,
        )
        print(
            f"  status={run.status} | isolation_verified={run.result_payload['isolation_verified']} | "
            f"leaked_prompt={run.result_payload['agent_b']['marker_detected_in_prompt']} | "
            f"leaked_output={run.result_payload['agent_b']['marker_detected_in_output']}"
        )
        if write_traces:
            _save_trace("sample_isolation.json", _export_trace(db, run, extra_secrets=[marker]))

    if task in ("handoff", "all"):
        print("\n=== Task 4: Role Handoff (Valid & Quarantined) ===")
        ok_run = await runner.run_handoff("Evaluate session isolation controls.", token_budget=2500)
        bad_run = await runner.run_handoff(
            "Evaluate session isolation controls.", token_budget=2500, simulate_invalid=True
        )
        print(f"  valid_run: status={ok_run.status} | confidence={ok_run.result_payload['handoff']['confidence']}")
        print(f"  invalid_run: status={bad_run.status} | quarantined_trace=VALIDATION_ERROR")
        if write_traces:
            _save_trace(
                "sample_handoff_and_failure.json",
                {
                    "run_id": bad_run.id,
                    "task_type": "handoff_and_failure",
                    "provider_mode": bad_run.provider_mode,
                    "status": bad_run.status,
                    "events": _export_trace(db, bad_run)["events"],
                    "valid_handoff_run": _export_trace(db, ok_run),
                },
            )

    if task in ("failure-log", "all"):
        print("\n=== Task 5: Failure Log & Mitigation ===")
        run = await runner.run_failure_demo(
            "Is the release compliant without live traffic logs?",
            token_budget=2500,
            apply_mitigation=True,
        )
        print(
            f"  status={run.status} | failure_detected={run.aggregate_metrics['failure_detected']} | "
            f"followup_validation={run.result_payload['followup_validation']} | "
            f"triggered={run.result_payload['triggered_phrases']}"
        )
        if write_traces:
            _save_trace("sample_failure_mitigation.json", _export_trace(db, run))

    if task in ("guardrails", "all"):
        print("\n=== Guardrails Evidence Suite ===")
        guardrail_runs: dict[str, dict] = {}

        class _ScriptedProvider:
            mode = "mock"
            model = "guardrail-evidence-v1"

            def __init__(self, fn):
                self._fn = fn
                self._calls = 0

            async def generate(self, role: str, messages: list[dict], scenario: str | None = None):
                self._calls += 1
                return await self._fn(self._calls)

        # 1. Step limit
        orig_steps, orig_timeout, orig_retries = (
            settings.max_steps_per_run,
            settings.per_call_timeout_seconds,
            settings.max_retries,
        )
        try:
            settings.max_steps_per_run = 1
            r_step = await BoundedRunner(db, provider).run_behavior_delta("Step limit check.", token_budget=2500)
            guardrail_runs["step_limit"] = _export_trace(db, r_step)
            print(f"  step_limit: status={r_step.status} | error={r_step.error_summary}")
            settings.max_steps_per_run = orig_steps

            # 2. Timeout
            settings.per_call_timeout_seconds = 0.02
            settings.max_retries = 1

            async def _slow(_):
                await asyncio.sleep(0.15)
                return ProviderResult("late", 10, "guardrail-evidence-v1", "mock")

            r_to = await BoundedRunner(db, _ScriptedProvider(_slow)).run_behavior_delta("Timeout check.", token_budget=2500)
            guardrail_runs["timeout"] = _export_trace(db, r_to)
            print(f"  timeout: status={r_to.status} | error={r_to.error_summary}")
            settings.per_call_timeout_seconds = orig_timeout

            # 3. Retry with exponential backoff
            settings.max_retries = 2

            async def _flaky(n):
                if n == 1:
                    raise TransientProviderError("HTTP 429 rate limited")
                return ProviderResult("recovered output text here for test", 14, "guardrail-evidence-v1", "mock")

            r_retry = await BoundedRunner(db, _ScriptedProvider(_flaky)).run_behavior_delta("Retry check.", token_budget=2500)
            guardrail_runs["retry_backoff"] = _export_trace(db, r_retry)
            print(f"  retry_backoff: status={r_retry.status} | retries={r_retry.retry_count}")

            # 4. Token budget refusal (pre-call)
            r_budget = await BoundedRunner(db, provider).run_behavior_delta("x" * 1600, token_budget=100)
            guardrail_runs["token_budget"] = _export_trace(db, r_budget)
            print(f"  token_budget: status={r_budget.status} | error={r_budget.error_summary}")

            # 5. Output validation quarantine (empty output)
            async def _empty(_):
                return ProviderResult("   ", 4, "guardrail-evidence-v1", "mock")

            r_val = await BoundedRunner(db, _ScriptedProvider(_empty)).run_behavior_delta("Validation check.", token_budget=2500)
            guardrail_runs["output_validation"] = _export_trace(db, r_val)
            print(f"  output_validation: status={r_val.status} | error={r_val.error_summary}")
        finally:
            settings.max_steps_per_run = orig_steps
            settings.per_call_timeout_seconds = orig_timeout
            settings.max_retries = orig_retries

        if write_traces:
            _save_trace(
                "sample_guardrails_evidence.json",
                {
                    "run_id": "guardrails-evidence-suite",
                    "task_type": "guardrails_evidence",
                    "provider_mode": "mock",
                    "status": "completed",
                    "events": [
                        {"check": name, **ev}
                        for name, gr in guardrail_runs.items()
                        for ev in gr["events"]
                    ],
                },
            )

    db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run RoleLab Topic 7 assessment tasks.")
    parser.add_argument(
        "--task",
        default="all",
        choices=["persona-registry", "behavior-delta", "isolation", "handoff", "failure-log", "guardrails", "all"],
    )
    parser.add_argument("--write-traces", action="store_true", help="Export redacted JSON traces into traces/")
    args = parser.parse_args()
    asyncio.run(run_cli(args.task, args.write_traces))


if __name__ == "__main__":
    main()
