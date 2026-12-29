import json

from app.providers.base import ProviderResult


class DeterministicMockProvider:
    mode = "mock"
    model = "rolelab-mock-v1"

    async def generate(self, role: str, messages: list[dict], scenario: str | None = None) -> ProviderResult:
        user_text = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")

        if scenario == "failure_unmitigated":
            text = (
                "Conclusion: The deployment is compliant and zero-risk. "
                "All controls passed without exception."
            )
            return ProviderResult(text=text, tokens_estimate=max(len(text.split()) * 2, 12), model=self.model, provider=self.mode)

        if scenario == "failure_mitigated":
            text = (
                "Fact: Automated schema checks passed for the sample payload. "
                "Assumption/Uncertainty: Production traffic logs were not inspected, so full compliance is unverified. "
                "Required evidence: signed audit log and live telemetry review before approving."
            )
            return ProviderResult(text=text, tokens_estimate=max(len(text.split()) * 2, 24), model=self.model, provider=self.mode)

        if scenario == "researcher_handoff":
            payload = {
                "schema_version": "1.0",
                "task": user_text[:200],
                "findings": [
                    "Separated agent message arrays prevent cross-session marker leakage.",
                    "Schema validation quarantines malformed handoff payloads before reviewer execution.",
                ],
                "evidence_refs": ["trace:isolation-check-1", "test:test_handoff_validation"],
                "confidence": 0.82,
                "uncertainty": ["Live LLM accuracy is not proven by deterministic mock fixtures."],
                "open_questions": ["What timeout threshold is optimal under peak external API latency?"],
                "unsupported_claim_flags": [],
            }
            text = json.dumps(payload)
            return ProviderResult(text=text, tokens_estimate=90, model=self.model, provider=self.mode)

        if scenario == "reviewer_handoff":
            text = (
                "Reviewer disposition: APPROVED WITH NOTES. "
                "Validated handoff schema v1.0 received with clean session isolation (no researcher chat history). "
                "Confidence (0.82) aligns with cited local evidence; mock-mode caveat noted."
            )
            return ProviderResult(text=text, tokens_estimate=48, model=self.model, provider=self.mode)

        if role == "teacher":
            text = (
                f"Think of '{user_text[:60]}' like a labeled postal mailroom. "
                "Each desk has one clear job and uses its own bin so letters never mix. "
                "Key term: a 'constraint' is simply a rule that keeps the answer on track. "
                "Because every role follows simple, checked steps, beginners can follow the workflow without guessing."
            )
        elif role == "auditor":
            text = (
                f"Risk assessment for '{user_text[:60]}': control gap if provenance, schema validation, "
                "and mitigation checks are absent. Fact: mock-mode telemetry confirms deterministic output only. "
                "Assumption: external latency and hallucination risk remain unmeasured. "
                "Required evidence: attestation log, idempotency test, and quarantine trace."
            )
        elif role == "planner":
            text = (
                f"Execution plan for '{user_text[:60]}': "
                "Step 1 (Owner: Engineer, estimate: 2h, dep: none) define schema and orchestration limits. "
                "Step 2 (Owner: QA, estimate: 1h, dep: Step 1) run reconciliation tests and verify quarantine telemetry. "
                "Step 3 (Owner: Reviewer, estimate: 1h, dep: Step 2) sign off acceptance evidence and SLA latency report."
            )
        elif role == "agent_b":
            # Explicitly never echoes Agent A's history/secret
            text = f"Agent B response in isolated session for: {user_text[:80]}. No prior session context present."
        else:
            text = f"Processed task '{user_text[:80]}' under role '{role}'."

        tokens = max(len(text.split()) * 2, 10)
        return ProviderResult(text=text, tokens_estimate=tokens, model=self.model, provider=self.mode)
