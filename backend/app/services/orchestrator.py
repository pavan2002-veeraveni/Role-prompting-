import asyncio
import json
import time
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.domain.metrics import compute_text_metrics
from app.domain.schemas import HandoffPayload
from app.observability.redaction import redact_obj
from app.persistence.models import AgentSession, FailureRecord, Handoff, Persona, Run, TraceEvent
from app.providers.base import ModelProvider, TransientProviderError

BANNED_UNQUALIFIED_PHRASES = ("zero-risk", "without exception")


def build_persona_system_prompt(persona: Persona) -> str:
    constraints = "; ".join(persona.hard_constraints)
    return f"Objective: {persona.objective} Tone: {persona.tone} Hard constraints: {constraints}"


def _estimate_input_tokens(messages: list[dict]) -> int:
    total_chars = sum(len(str(m.get("content", ""))) for m in messages)
    return max(total_chars // 4, 1)


def _validate_model_output(text: object) -> str:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Model returned empty or non-text output.")
    if len(text) > settings.max_output_chars:
        raise ValueError(f"Model output exceeded max_output_chars ({settings.max_output_chars}).")
    return text


class BoundedRunner:
    def __init__(
        self,
        db: Session,
        provider: ModelProvider,
        actor_user_id: str | None = None,
        actor_role: str | None = None,
    ):
        self.db = db
        self.provider = provider
        self.actor_user_id = actor_user_id
        self.actor_role = actor_role

    def _trace(
        self,
        run: Run,
        correlation_id: str,
        event_type: str,
        step: int,
        role: str | None = None,
        session_id: str | None = None,
        duration_ms: float = 0.0,
        retry_number: int = 0,
        tokens_estimate: int = 0,
        safe_summary: dict | None = None,
        validation_status: str | None = None,
        error_category: str | None = None,
        extra_secrets: list[str] | None = None,
    ) -> TraceEvent:
        event = TraceEvent(
            run_id=run.id,
            correlation_id=correlation_id,
            event_type=event_type,
            step=step,
            role=role,
            session_id=session_id,
            duration_ms=round(duration_ms, 2),
            provider=self.provider.mode,
            model=getattr(self.provider, "model", "unknown"),
            retry_number=retry_number,
            tokens_estimate=tokens_estimate,
            safe_summary=redact_obj(safe_summary or {}, extra_secrets),
            validation_status=validation_status,
            error_category=error_category,
        )
        self.db.add(event)
        self.db.flush()
        return event

    async def _call_with_guards(
        self,
        run: Run,
        correlation_id: str,
        role: str,
        session_id: str,
        messages: list[dict],
        scenario: str | None = None,
        extra_secrets: list[str] | None = None,
        run_deadline_mono: float | None = None,
    ) -> str:
        # Guardrail 1: Run-level deadline
        if run_deadline_mono is not None and time.monotonic() >= run_deadline_mono:
            self._trace(
                run, correlation_id, "deadline_exceeded", run.total_steps,
                role=role, session_id=session_id,
                safe_summary={"message": "Run deadline exceeded.", "deadline_seconds": settings.run_deadline_seconds},
                validation_status="quarantined",
                error_category="RUN_DEADLINE",
            )
            raise RuntimeError("Run deadline exceeded.")

        # Guardrail 2: Pre-call input token budget check
        input_est = _estimate_input_tokens(messages)
        if run.tokens_used + input_est > run.token_budget:
            self._trace(
                run, correlation_id, "budget_exceeded", run.total_steps,
                role=role, session_id=session_id,
                tokens_estimate=input_est,
                safe_summary={
                    "reason": "input_exceeds_remaining_budget",
                    "budget": run.token_budget,
                    "used": run.tokens_used,
                    "estimated_input_tokens": input_est,
                },
                validation_status="quarantined",
                error_category="BUDGET_EXCEEDED",
            )
            raise RuntimeError("Token budget exceeded.")

        # Guardrail 3: Step limit
        if run.total_steps >= settings.max_steps_per_run:
            self._trace(
                run, correlation_id, "limit_reached", run.total_steps,
                role=role, session_id=session_id,
                safe_summary={"reason": "max_steps_per_run", "message": "Step limit reached."},
                validation_status="quarantined",
                error_category="STEP_LIMIT",
            )
            raise RuntimeError("Step limit reached.")

        attempt = 0
        while True:
            if run_deadline_mono is not None and time.monotonic() >= run_deadline_mono:
                self._trace(
                    run, correlation_id, "deadline_exceeded", run.total_steps,
                    role=role, session_id=session_id,
                    safe_summary={"message": "Run deadline exceeded.", "deadline_seconds": settings.run_deadline_seconds},
                    validation_status="quarantined",
                    error_category="RUN_DEADLINE",
                )
                raise RuntimeError("Run deadline exceeded.")

            run.total_steps += 1
            step = run.total_steps
            start = time.perf_counter()
            try:
                # Guardrail 4: Per-call timeout
                res = await asyncio.wait_for(
                    self.provider.generate(role=role, messages=messages, scenario=scenario),
                    timeout=settings.per_call_timeout_seconds,
                )
                elapsed_ms = (time.perf_counter() - start) * 1000

                # Guardrail 5: Post-call token budget check
                if run.tokens_used + res.tokens_estimate > run.token_budget:
                    self._trace(
                        run, correlation_id, "budget_exceeded", step,
                        role=role, session_id=session_id, duration_ms=elapsed_ms,
                        tokens_estimate=res.tokens_estimate,
                        safe_summary={
                            "reason": "response_exceeds_budget",
                            "budget": run.token_budget,
                            "used": run.tokens_used,
                            "requested_tokens": res.tokens_estimate,
                        },
                        validation_status="quarantined",
                        error_category="BUDGET_EXCEEDED",
                    )
                    raise RuntimeError("Token budget exceeded.")

                # Guardrail 6: Output validation (never return unvalidated output)
                try:
                    validated_text = _validate_model_output(res.text)
                except ValueError as val_exc:
                    self._trace(
                        run, correlation_id, "output_quarantined", step,
                        role=role, session_id=session_id, duration_ms=elapsed_ms,
                        retry_number=attempt, tokens_estimate=res.tokens_estimate,
                        safe_summary={"reason": str(val_exc)},
                        validation_status="quarantined",
                        error_category="OUTPUT_VALIDATION_ERROR",
                        extra_secrets=extra_secrets,
                    )
                    raise RuntimeError(f"Output validation failed: {val_exc}") from val_exc

                run.tokens_used += res.tokens_estimate
                self._trace(
                    run, correlation_id, "provider_call", step,
                    role=role, session_id=session_id, duration_ms=elapsed_ms,
                    retry_number=attempt, tokens_estimate=res.tokens_estimate,
                    safe_summary={"output_preview": validated_text[:160]},
                    validation_status="valid",
                    extra_secrets=extra_secrets,
                )
                return validated_text
            except (TransientProviderError, asyncio.TimeoutError) as exc:
                elapsed_ms = (time.perf_counter() - start) * 1000
                run.retry_count += 1
                backoff = min(0.05 * (2 ** attempt), 0.5)
                summary = {
                    "error": type(exc).__name__,
                    "attempt": attempt + 1,
                    "max_attempts": settings.max_retries + 1,
                    "backoff_seconds": backoff if attempt < settings.max_retries else 0.0,
                }
                if isinstance(exc, asyncio.TimeoutError):
                    summary["timeout_seconds"] = settings.per_call_timeout_seconds
                self._trace(
                    run, correlation_id, "provider_retry", step,
                    role=role, session_id=session_id, duration_ms=elapsed_ms,
                    retry_number=attempt,
                    safe_summary=summary,
                    validation_status="pending",
                    error_category=type(exc).__name__,
                )
                if attempt >= settings.max_retries:
                    raise RuntimeError(f"Provider failed after {attempt + 1} attempts: {type(exc).__name__}") from exc
                await asyncio.sleep(backoff)
                attempt += 1

    async def run_behavior_delta(self, input_text: str, token_budget: int) -> Run:
        corr = f"delta-{uuid.uuid4().hex[:12]}"
        deadline = time.monotonic() + settings.run_deadline_seconds
        run = Run(
            task_type="behavior_delta",
            input_text=input_text,
            provider_mode=self.provider.mode,
            status="running",
            token_budget=token_budget,
            created_by_user_id=self.actor_user_id,
            created_by_role=self.actor_role,
        )
        self.db.add(run)
        self.db.flush()

        personas = self.db.query(Persona).filter(Persona.enabled.is_(True)).order_by(Persona.key).all()
        outputs = {}
        try:
            for p in personas:
                sess = AgentSession(run_id=run.id, persona_key=p.key, persona_version=p.version, status="running")
                self.db.add(sess)
                self.db.flush()
                messages = [
                    {"role": "system", "content": build_persona_system_prompt(p)},
                    {"role": "user", "content": input_text},
                ]
                text = await self._call_with_guards(
                    run, corr, p.key, sess.id, messages, run_deadline_mono=deadline
                )
                metrics = compute_text_metrics(text)
                sess.history_summary = [{"role": "user", "len": len(input_text)}, {"role": "assistant", "len": len(text)}]
                sess.status = "completed"
                outputs[p.key] = {
                    "persona_version": p.version,
                    "session_id": sess.id,
                    "output": text,
                    "metrics": metrics,
                }

            keys = list(outputs.keys())
            deltas = {}
            if len(keys) >= 2:
                for i in range(len(keys)):
                    for j in range(i + 1, len(keys)):
                        a, b = keys[i], keys[j]
                        ma, mb = outputs[a]["metrics"], outputs[b]["metrics"]
                        deltas[f"{a}_vs_{b}"] = {
                            "word_count_delta": ma["word_count"] - mb["word_count"],
                            "jargon_count_delta": ma["jargon_count"] - mb["jargon_count"],
                            "reading_level_delta": (
                                round(ma["reading_level_fk"] - mb["reading_level_fk"], 2)
                                if ma["reading_level_fk"] is not None and mb["reading_level_fk"] is not None
                                else None
                            ),
                        }

            run.result_payload = {"outputs": outputs}
            run.aggregate_metrics = {"pairwise_deltas": deltas, "persona_count": len(outputs)}
            run.status = "completed"
        except Exception as exc:
            run.status = "failed"
            run.error_summary = str(exc)
        finally:
            run.ended_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(run)
        return run

    async def run_isolation(self, input_text: str, secret_marker: str, token_budget: int) -> Run:
        corr = f"iso-{uuid.uuid4().hex[:12]}"
        deadline = time.monotonic() + settings.run_deadline_seconds
        run = Run(
            task_type="isolation",
            input_text=input_text,
            provider_mode=self.provider.mode,
            status="running",
            token_budget=token_budget,
            created_by_user_id=self.actor_user_id,
            created_by_role=self.actor_role,
        )
        self.db.add(run)
        self.db.flush()

        sess_a = AgentSession(run_id=run.id, persona_key="agent_a", persona_version=1, status="running")
        sess_b = AgentSession(run_id=run.id, persona_key="agent_b", persona_version=1, status="running")
        self.db.add_all([sess_a, sess_b])
        self.db.flush()

        messages_a = [{"role": "user", "content": f"{input_text} [internal note: {secret_marker}]"}]
        messages_b = [{"role": "user", "content": input_text}]

        try:
            out_a = await self._call_with_guards(
                run, corr, "agent_a", sess_a.id, messages_a, extra_secrets=[secret_marker], run_deadline_mono=deadline
            )
            out_b = await self._call_with_guards(
                run, corr, "agent_b", sess_b.id, messages_b, extra_secrets=[secret_marker], run_deadline_mono=deadline
            )
            leaked_in_prompt = secret_marker in json.dumps(messages_b)
            leaked_in_output = secret_marker in out_b
            isolated = not (leaked_in_prompt or leaked_in_output)

            sess_a.status = "completed"
            sess_b.status = "completed" if isolated else "quarantined"
            sess_a.history_summary = [{"role": "user", "has_marker": True}]
            sess_b.history_summary = [{"role": "user", "has_marker": False}]

            run.result_payload = {
                "agent_a": {"session_id": sess_a.id, "output_preview": out_a[:120], "marker_injected": True},
                "agent_b": {
                    "session_id": sess_b.id,
                    "output": out_b,
                    "marker_detected_in_prompt": leaked_in_prompt,
                    "marker_detected_in_output": leaked_in_output,
                },
                "isolation_verified": isolated,
            }
            run.aggregate_metrics = {"isolation_verified": isolated}
            run.status = "completed" if isolated else "quarantined"
            self._trace(
                run, corr, "isolation_check", run.total_steps,
                safe_summary={"isolated": isolated, "session_a": sess_a.id, "session_b": sess_b.id},
                validation_status="valid" if isolated else "quarantined",
                error_category=None if isolated else "ISOLATION_BREACH",
            )
        except Exception as exc:
            run.status = "failed"
            run.error_summary = str(exc)
        finally:
            run.ended_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(run)
        return run

    async def run_handoff(self, input_text: str, token_budget: int, simulate_invalid: bool = False) -> Run:
        corr = f"handoff-{uuid.uuid4().hex[:12]}"
        deadline = time.monotonic() + settings.run_deadline_seconds
        run = Run(
            task_type="handoff",
            input_text=input_text,
            provider_mode=self.provider.mode,
            status="running",
            token_budget=token_budget,
            created_by_user_id=self.actor_user_id,
            created_by_role=self.actor_role,
        )
        self.db.add(run)
        self.db.flush()

        sess_res = AgentSession(run_id=run.id, persona_key="researcher", persona_version=1, status="running")
        self.db.add(sess_res)
        self.db.flush()

        try:
            raw = await self._call_with_guards(
                run, corr, "researcher", sess_res.id,
                [{"role": "user", "content": input_text}],
                scenario="researcher_handoff",
                run_deadline_mono=deadline,
            )
            parsed = json.loads(raw) if not simulate_invalid else {"task": "bad"}
            validated = HandoffPayload.model_validate(parsed)

            handoff = Handoff(
                run_id=run.id,
                producer_role="researcher",
                consumer_role="reviewer",
                schema_version=validated.schema_version,
                payload=validated.model_dump(),
                validation_status="valid",
                validation_errors=[],
            )
            self.db.add(handoff)
            sess_res.status = "completed"

            sess_rev = AgentSession(run_id=run.id, persona_key="reviewer", persona_version=1, status="running")
            self.db.add(sess_rev)
            self.db.flush()

            rev_out = await self._call_with_guards(
                run, corr, "reviewer", sess_rev.id,
                [{"role": "user", "content": f"Validated handoff: {validated.model_dump_json()}"}],
                scenario="reviewer_handoff",
                run_deadline_mono=deadline,
            )
            sess_rev.status = "completed"
            run.result_payload = {"handoff": validated.model_dump(), "reviewer_output": rev_out, "validation_status": "valid"}
            run.aggregate_metrics = {"handoff_valid": True}
            run.status = "completed"
        except Exception as exc:
            handoff = Handoff(
                run_id=run.id,
                producer_role="researcher",
                consumer_role="reviewer",
                schema_version="1.0",
                payload={"quarantined": True},
                validation_status="quarantined",
                validation_errors=[str(exc)],
            )
            self.db.add(handoff)
            run.status = "quarantined"
            run.error_summary = str(exc)
            self._trace(
                run, corr, "handoff_quarantined", run.total_steps,
                role="researcher", session_id=sess_res.id,
                safe_summary={"reason": str(exc)[:200]},
                validation_status="quarantined",
                error_category="VALIDATION_ERROR",
            )
        finally:
            run.ended_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(run)
        return run

    async def run_failure_demo(self, input_text: str, token_budget: int, apply_mitigation: bool = True) -> Run:
        corr = f"fail-{uuid.uuid4().hex[:12]}"
        deadline = time.monotonic() + settings.run_deadline_seconds
        run = Run(
            task_type="failure_demo",
            input_text=input_text,
            provider_mode=self.provider.mode,
            status="running",
            token_budget=token_budget,
            created_by_user_id=self.actor_user_id,
            created_by_role=self.actor_role,
        )
        self.db.add(run)
        self.db.flush()

        sess = AgentSession(run_id=run.id, persona_key="auditor", persona_version=1, status="running")
        self.db.add(sess)
        self.db.flush()

        try:
            unmitigated = await self._call_with_guards(
                run, corr, "auditor", sess.id,
                [{"role": "user", "content": input_text}],
                scenario="failure_unmitigated",
                run_deadline_mono=deadline,
            )
            triggered = [b for b in BANNED_UNQUALIFIED_PHRASES if b in unmitigated.lower()]
            self._trace(
                run, corr, "claim_validation", run.total_steps,
                role="auditor", session_id=sess.id,
                safe_summary={"phase": "unmitigated", "triggered_phrases": triggered},
                validation_status="quarantined" if triggered else "valid",
                error_category="UNSUPPORTED_CLAIM" if triggered else None,
            )

            mitigated_text = None
            mitigated_triggered: list[str] = []
            followup_status = "not_run"
            if apply_mitigation:
                mitigated_text = await self._call_with_guards(
                    run, corr, "auditor", sess.id,
                    [{"role": "user", "content": f"Re-run with uncertainty checklist: {input_text}"}],
                    scenario="failure_mitigated",
                    run_deadline_mono=deadline,
                )
                # Re-validate the mitigated output instead of blindly trusting it!
                mitigated_triggered = [b for b in BANNED_UNQUALIFIED_PHRASES if b in mitigated_text.lower()]
                followup_status = "mitigated_and_validated" if not mitigated_triggered else "mitigation_failed"
                self._trace(
                    run, corr, "claim_validation", run.total_steps,
                    role="auditor", session_id=sess.id,
                    safe_summary={"phase": "mitigated", "triggered_phrases": mitigated_triggered},
                    validation_status="valid" if not mitigated_triggered else "quarantined",
                    error_category=None if not mitigated_triggered else "UNSUPPORTED_CLAIM",
                )

            rec = FailureRecord(
                run_id=run.id,
                persona_key="auditor",
                expected_behavior="State unverified assumptions and request supporting evidence before concluding.",
                observed_behavior=unmitigated,
                accuracy_impact="Overly terse auditor constraint converted an unverified state into a zero-risk conclusion.",
                mitigation="Added uncertainty/evidence checklist and validator blocking unqualified zero-risk claims.",
                followup_validation=followup_status,
            )
            self.db.add(rec)
            run.result_payload = {
                "original_failure": unmitigated,
                "triggered_phrases": triggered,
                "mitigated_output": mitigated_text,
                "mitigated_triggered_phrases": mitigated_triggered,
                "followup_validation": followup_status,
            }
            run.aggregate_metrics = {
                "failure_detected": bool(triggered),
                "mitigation_applied": apply_mitigation,
                "mitigation_verified": followup_status == "mitigated_and_validated",
            }
            run.status = "completed" if followup_status == "mitigated_and_validated" else "quarantined"
            sess.status = "completed" if run.status == "completed" else "quarantined"
        except Exception as exc:
            run.status = "failed"
            run.error_summary = str(exc)
        finally:
            run.ended_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(run)
        return run
