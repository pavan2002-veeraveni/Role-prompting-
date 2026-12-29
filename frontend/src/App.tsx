import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AuthScreen } from "./components/AuthScreen";
import { UsersModule } from "./components/UsersModule";
import type { AuthUser, Persona, RoleName, RunResult, TabId, TextMetrics, TraceEvent } from "./types";

const API_BASE =
  import.meta.env.VITE_API_BASE_URL ||
  (import.meta.env.PROD ? "/api/v1" : "http://localhost:8000/api/v1");
const TOKEN_KEY = "rolelab_auth_token";

const TABS: { id: TabId; label: string; desc: string }[] = [
  { id: "personas", label: "Personas", desc: "Versioned role definitions and hard constraints" },
  { id: "delta", label: "Behavior Delta", desc: "Compare readability, jargon, and tone across roles" },
  { id: "isolation", label: "Session Isolation", desc: "Prove secret markers never leak across agents" },
  { id: "handoff", label: "Structured Handoff", desc: "Validate schema v1.0 payloads or quarantine bad ones" },
  { id: "failure", label: "Failure Demo", desc: "Reproduce terse-auditor errors and verify mitigation" },
  { id: "traces", label: "Traces", desc: "Inspect redacted step-by-step execution events" },
  { id: "users", label: "Users & Roles", desc: "Manage RBAC accounts, roles, and access" },
];

const ROLE_COPY: Record<RoleName, { eyebrow: string; title: string; desc: string }> = {
  admin: {
    eyebrow: "Administrator Workspace · Full Access",
    title: "Govern Personas, Security Boundaries & Role Access",
    desc: "Full access to all RoleLab workflows, persona registry editing, trace forensics, and RBAC user management.",
  },
  teacher: {
    eyebrow: "Teacher Workspace · Behavior Delta Access",
    title: "Compare Persona Clarity, Readability & Jargon",
    desc: "Inspect versioned personas (read-only), run Behavior Delta comparisons on the same prompt, and review traces.",
  },
  auditor: {
    eyebrow: "Auditor Workspace · Risk & Isolation Access",
    title: "Verify Session Isolation & Catch Accuracy Failures",
    desc: "Inspect controls (read-only), test secret-marker boundaries, reproduce failure modes, and verify mitigations.",
  },
  planner: {
    eyebrow: "Planner Workspace · Orchestration & Handoff Access",
    title: "Compare Roles & Validate Structured Agent Handoffs",
    desc: "Run Behavior Delta comparisons and verify schema v1.0 Researcher → Reviewer handoffs with quarantine gating.",
  },
};

const PRESET_PROMPTS = [
  "Explain how bounded retries protect an API workflow.",
  "Summarize the production deployment readiness checklist.",
  "Evaluate session isolation controls for a multi-agent workflow.",
  "Is the release compliant without live traffic logs?",
];

function statusTone(status?: string | null): "success" | "warning" | "danger" | "info" | "neutral" {
  switch ((status || "").toLowerCase()) {
    case "completed":
    case "valid":
    case "mitigated_and_validated":
      return "success";
    case "quarantined":
    case "pending":
    case "not_run":
      return "warning";
    case "failed":
    case "invalid":
      return "danger";
    case "running":
      return "info";
    default:
      return "neutral";
  }
}

function formatDelta(val: number | null | undefined, unit = "") {
  if (val === null || val === undefined) return { text: "N/A", cls: "delta-val--zero" };
  if (val > 0) return { text: `+${val}${unit}`, cls: "delta-val--pos" };
  if (val < 0) return { text: `${val}${unit}`, cls: "delta-val--neg" };
  return { text: `0${unit}`, cls: "delta-val--zero" };
}

function TabIcon({ id }: { id: TabId }) {
  const props = { width: 15, height: 15, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
  switch (id) {
    case "personas":
      return <svg {...props}><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" /><circle cx="9" cy="7" r="4" /><path d="M22 21v-2a4 4 0 0 0-3-3.87" /><path d="M16 3.13a4 4 0 0 1 0 7.75" /></svg>;
    case "delta":
      return <svg {...props}><path d="M3 3v18h18" /><path d="m7 14 4-4 4 4 5-6" /></svg>;
    case "isolation":
      return <svg {...props}><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" /><path d="m9 12 2 2 4-4" /></svg>;
    case "handoff":
      return <svg {...props}><path d="m16 3 4 4-4 4" /><path d="M20 7H4" /><path d="m8 21-4-4 4-4" /><path d="M4 17h16" /></svg>;
    case "failure":
      return <svg {...props}><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z" /><path d="M12 9v4" /><path d="M12 17h.01" /></svg>;
    case "traces":
      return <svg {...props}><polyline points="22 12 18 12 15 21 9 3 6 12 2 12" /></svg>;
    case "users":
      return <svg {...props}><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" /><circle cx="12" cy="11" r="3" /></svg>;
  }
}

function RawJsonDrawer({ data, label = "View raw JSON payload" }: { data: unknown; label?: string }) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);

  function copyJson() {
    navigator.clipboard?.writeText(JSON.stringify(data, null, 2));
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <div className="raw-json-box">
      <button type="button" className="raw-json-toggle" onClick={() => setOpen((v) => !v)}>
        <span>{open ? "Hide" : "Show"} — {label}</span>
        <span className="mono">{open ? "▲" : "▼"}</span>
      </button>
      {open && (
        <div style={{ position: "relative" }}>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={copyJson}
            style={{ position: "absolute", top: 10, right: 12, padding: "4px 10px", fontSize: 11 }}
          >
            {copied ? "Copied!" : "Copy JSON"}
          </button>
          <pre className="code-block">{JSON.stringify(data, null, 2)}</pre>
        </div>
      )}
    </div>
  );
}

function RunMetaStrip({ run, onViewTraces }: { run: RunResult; onViewTraces: () => void }) {
  const tone = statusTone(run.status);
  return (
    <div className="run-summary">
      <div className="run-meta-group">
        <span className={`pill pill--${tone}`}>
          <span className="pill-dot" />
          {run.status.toUpperCase()}
        </span>
        <span className="run-meta-item">
          Run <strong className="mono">{run.id.slice(0, 8)}</strong>
        </span>
        {run.created_by_role && (
          <span className={`role-tag role-tag--${run.created_by_role}`}>
            BY {run.created_by_role.toUpperCase()}
          </span>
        )}
        <span className="run-meta-item">
          Provider <strong>{run.provider_mode}</strong>
        </span>
        <span className="run-meta-item">
          Steps <strong>{run.total_steps}</strong>
        </span>
        <span className="run-meta-item">
          Tokens <strong className="mono">{run.tokens_used} / {run.token_budget}</strong>
        </span>
      </div>
      <button type="button" className="btn btn-ghost" onClick={onViewTraces}>
        Inspect Traces →
      </button>
    </div>
  );
}

function EmptyResult({ title, description }: { title: string; description: string }) {
  return (
    <div className="empty-state">
      <div className="empty-icon">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <circle cx="12" cy="12" r="9" />
          <path d="M12 8v4l3 2" />
        </svg>
      </div>
      <div className="empty-title">{title}</div>
      <p className="empty-desc">{description}</p>
    </div>
  );
}

export default function App() {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem(TOKEN_KEY));
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);
  const [authChecking, setAuthChecking] = useState<boolean>(Boolean(localStorage.getItem(TOKEN_KEY)));
  const verifiedTokenRef = useRef<string | null>(null);

  const [personas, setPersonas] = useState<Persona[]>([]);
  const [health, setHealth] = useState<{ status: string; provider_mode: string } | null>(null);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);

  const [activeTab, setActiveTab] = useState<TabId>("personas");
  const [inputText, setInputText] = useState(PRESET_PROMPTS[0]);
  const [tokenBudget, setTokenBudget] = useState(2500);
  const [secretMarker, setSecretMarker] = useState("SECRET-MARKER-ALPHA-77");
  const [applyMitigation, setApplyMitigation] = useState(true);

  const [runsByTab, setRunsByTab] = useState<Partial<Record<TabId, RunResult>>>({});
  const [lastRun, setLastRun] = useState<RunResult | null>(null);
  const [traces, setTraces] = useState<TraceEvent[]>([]);
  const [traceFilter, setTraceFilter] = useState<string>("all");
  const [copiedTraces, setCopiedTraces] = useState(false);

  // Admin Persona creation form state
  const [showNewPersona, setShowNewPersona] = useState(false);
  const [pKey, setPKey] = useState("");
  const [pName, setPName] = useState("");
  const [pObjective, setPObjective] = useState("");
  const [pTone, setPTone] = useState("");
  const [pConstraint, setPConstraint] = useState("");

  const [loading, setLoading] = useState(false);
  const [personasLoading, setPersonasLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const clearSession = useCallback(() => {
    localStorage.removeItem(TOKEN_KEY);
    setToken(null);
    setCurrentUser(null);
    setPersonas([]);
    setRunsByTab({});
    setLastRun(null);
    setTraces([]);
    setActiveTab("personas");
    setError(null);
  }, []);

  const authFetch = useCallback(
    async (path: string, init: RequestInit = {}) => {
      const headers = new Headers(init.headers);
      if (init.body && !headers.has("Content-Type")) {
        headers.set("Content-Type", "application/json");
      }
      if (token) {
        headers.set("Authorization", `Bearer ${token}`);
      }
      const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
      if (res.status === 401) {
        clearSession();
      }
      return res;
    },
    [token, clearSession]
  );

  // Public health check on load
  useEffect(() => {
    fetch(`${API_BASE}/health`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error("Offline"))))
      .then((h) => {
        setHealth(h);
        setApiOnline(true);
      })
      .catch(() => setApiOnline(false));
  }, []);

  // Rehydrate user session if token exists (skip redundant fetch right after login)
  useEffect(() => {
    if (!token) {
      verifiedTokenRef.current = null;
      setAuthChecking(false);
      return;
    }
    if (verifiedTokenRef.current === token && currentUser) {
      setAuthChecking(false);
      return;
    }
    let active = true;
    setAuthChecking(true);
    fetch(`${API_BASE}/auth/me`, { headers: { Authorization: `Bearer ${token}` } })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error("Invalid session"))))
      .then((user: AuthUser) => {
        if (!active) return;
        verifiedTokenRef.current = token;
        setCurrentUser(user);
        setActiveTab((prev) => (user.allowed_modules.includes(prev) ? prev : user.allowed_modules[0] || "personas"));
      })
      .catch(() => {
        if (!active) return;
        clearSession();
      })
      .finally(() => {
        if (active) setAuthChecking(false);
      });
    return () => {
      active = false;
    };
  }, [token, currentUser, clearSession]);

  // Load personas whenever authenticated
  const loadPersonas = useCallback(async () => {
    if (!token || !currentUser) return;
    setPersonasLoading(true);
    try {
      const res = await authFetch("/personas");
      if (!res.ok) return;
      const data = await res.json();
      setPersonas(data);
    } catch {
      setError("Failed to load personas.");
    } finally {
      setPersonasLoading(false);
    }
  }, [token, currentUser, authFetch]);

  useEffect(() => {
    if (currentUser) loadPersonas();
  }, [currentUser, loadPersonas]);

  function handleAuthenticated(newToken: string, user: AuthUser) {
    verifiedTokenRef.current = newToken;
    localStorage.setItem(TOKEN_KEY, newToken);
    setToken(newToken);
    setCurrentUser(user);
    setRunsByTab({});
    setLastRun(null);
    setTraces([]);
    setError(null);
    setActiveTab(user.allowed_modules[0] || "personas");
  }

  async function handleLogout() {
    try {
      await authFetch("/auth/logout", { method: "POST" });
    } catch {
      // Ignore network errors on stateless sign out
    }
    clearSession();
  }

  async function runTask(tab: TabId, endpoint: string, body: Record<string, any>) {
    setLoading(true);
    setError(null);
    try {
      const res = await authFetch(endpoint, { method: "POST", body: JSON.stringify(body) });
      const data = await res.json();
      if (!res.ok) {
        setError(typeof data?.detail === "string" ? data.detail : `Request failed (HTTP ${res.status}).`);
        return;
      }
      setRunsByTab((prev) => ({ ...prev, [tab]: data }));
      setLastRun(data);
      if (data.id) {
        const trRes = await authFetch(`/runs/${data.id}/traces`);
        if (trRes.ok) {
          setTraces(await trRes.json());
          setTraceFilter("all");
        }
      }
    } catch {
      setError("Network request failed. Check API status and reverse proxy.");
    } finally {
      setLoading(false);
    }
  }

  async function handleCreatePersona(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const res = await authFetch("/personas", {
      method: "POST",
      body: JSON.stringify({
        key: pKey.trim().toLowerCase(),
        display_name: pName.trim(),
        objective: pObjective.trim(),
        tone: pTone.trim(),
        hard_constraints: pConstraint.split("\n").map((s) => s.trim()).filter(Boolean),
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      setError(typeof data?.detail === "string" ? data.detail : "Could not create persona.");
      return;
    }
    setPKey("");
    setPName("");
    setPObjective("");
    setPTone("");
    setPConstraint("");
    setShowNewPersona(false);
    await loadPersonas();
  }

  async function togglePersona(p: Persona) {
    setError(null);
    const res = await authFetch(`/personas/${p.id}`, {
      method: "PATCH",
      body: JSON.stringify({ enabled: !p.enabled }),
    });
    const data = await res.json();
    if (!res.ok) {
      setError(typeof data?.detail === "string" ? data.detail : "Could not update persona.");
      return;
    }
    setPersonas((prev) => prev.map((x) => (x.id === p.id ? data : x)));
  }

  const visibleTabs = useMemo(() => {
    if (!currentUser) return [];
    return TABS.filter((t) => currentUser.allowed_modules.includes(t.id));
  }, [currentUser]);

  const canWritePersonas = currentUser?.permissions.includes("personas:write") ?? false;

  const eventTypes = useMemo(() => ["all", ...Array.from(new Set(traces.map((t) => t.event_type)))], [traces]);
  const filteredTraces = useMemo(
    () => (traceFilter === "all" ? traces : traces.filter((t) => t.event_type === traceFilter)),
    [traces, traceFilter]
  );

  // Loading gate while verifying saved token
  if (authChecking) {
    return (
      <div className="auth-page">
        <div className="empty-state" style={{ maxWidth: 360 }}>
          <div className="empty-title">Verifying session…</div>
          <p className="empty-desc">Loading your role permissions from RoleLab API.</p>
        </div>
      </div>
    );
  }

  // Unauthenticated view -> Role-Based Login Screen
  if (!currentUser) {
    return <AuthScreen apiBase={API_BASE} apiOnline={apiOnline} onAuthenticated={handleAuthenticated} />;
  }

  const activeRun = runsByTab[activeTab];
  const currentTabInfo = visibleTabs.find((t) => t.id === activeTab) || TABS[0];
  const roleCopy = ROLE_COPY[currentUser.role] || ROLE_COPY.teacher;

  return (
    <div className="app-shell">
      {/* Top Bar */}
      <header className="topbar">
        <div className="container topbar-inner">
          <div className="brand">
            <div className="brand-mark" aria-hidden="true">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M12 2L2 7l10 5 10-5-10-5z" />
                <path d="M2 17l10 5 10-5" />
                <path d="M2 12l10 5 10-5" />
              </svg>
            </div>
            <div>
              <div className="brand-title">RoleLab</div>
              <div className="brand-subtitle">Topic 7 · RBAC Role-Prompting Workbench</div>
            </div>
          </div>

          <div className="topbar-status">
            <span className={`pill ${apiOnline === true ? "pill--success" : "pill--danger"}`}>
              <span className={`pill-dot ${apiOnline ? "pulse" : ""}`} />
              {apiOnline === true ? "API Healthy" : "API Offline"}
            </span>
            <span className="pill pill--accent">
              {health?.provider_mode ? health.provider_mode.toUpperCase() : "MOCK"} · Deterministic
            </span>

            <div className="user-menu">
              <span className={`role-tag role-tag--${currentUser.role}`}>{currentUser.role.toUpperCase()}</span>
              <span className="user-name">{currentUser.display_name}</span>
              <button type="button" className="btn btn-secondary" style={{ padding: "5px 11px", fontSize: 12 }} onClick={handleLogout}>
                Sign Out
              </button>
            </div>
          </div>
        </div>
      </header>

      <main className="main-content">
        <div className="container">
          {/* Role-Aware Hero Banner */}
          <section className={`hero-banner hero-banner--${currentUser.role}`} aria-label="Workspace overview">
            <div className="hero-copy">
              <div className="hero-eyebrow">{roleCopy.eyebrow}</div>
              <h1 className="hero-title">{roleCopy.title}</h1>
              <p className="hero-desc">{roleCopy.desc}</p>
            </div>

            <div className="kpi-strip">
              <div className="kpi-card">
                <div className="kpi-label">Modules</div>
                <div className="kpi-value">{visibleTabs.length} / {TABS.length}</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Personas</div>
                <div className="kpi-value">{personas.length || "—"}</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Last Status</div>
                <div className={`kpi-value ${lastRun ? `kpi-value--${statusTone(lastRun.status)}` : ""}`} style={{ fontSize: 15 }}>
                  {lastRun ? lastRun.status : "Idle"}
                </div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Traces</div>
                <div className="kpi-value">{traces.length}</div>
              </div>
            </div>
          </section>

          {/* Dynamic Role-Filtered Tab Bar */}
          <nav className="tabs-wrapper" role="tablist" aria-label="Authorized modules">
            {visibleTabs.map((tab) => {
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={isActive}
                  className={`tab-btn ${isActive ? "active" : ""}`}
                  onClick={() => { setActiveTab(tab.id); setError(null); }}
                >
                  <TabIcon id={tab.id} />
                  <span>{tab.label}</span>
                  {tab.id === "personas" && personas.length > 0 && <span className="tab-count">{personas.length}</span>}
                  {tab.id === "traces" && traces.length > 0 && <span className="tab-count">{traces.length}</span>}
                </button>
              );
            })}
          </nav>

          {/* Error Banner */}
          {error && (
            <div className="alert alert--danger" role="alert">
              <svg className="alert-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <circle cx="12" cy="12" r="10" />
                <line x1="12" y1="8" x2="12" y2="12" />
                <line x1="12" y1="16" x2="12.01" y2="16" />
              </svg>
              <div>
                <div className="alert-title">Action could not be completed</div>
                <div>{error}</div>
              </div>
            </div>
          )}

          {/* Prompt Composer (runnable modules only) */}
          {activeTab !== "personas" && activeTab !== "traces" && activeTab !== "users" && (
            <section className="card composer-card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">{currentTabInfo.label}</h2>
                  <p className="card-subtitle">{currentTabInfo.desc}</p>
                </div>
                <span className="pill pill--neutral mono">{tokenBudget} max tokens</span>
              </div>

              <div className="card-body">
                <div className="composer-label-row">
                  <label htmlFor="prompt-input" className="field-label">Task Prompt Input</label>
                  <span className="char-counter">{inputText.length} / 4000</span>
                </div>

                <textarea
                  id="prompt-input"
                  className="textarea"
                  value={inputText}
                  onChange={(e) => setInputText(e.target.value)}
                  maxLength={4000}
                />

                <div className="presets-row">
                  <span className="presets-label">Try preset:</span>
                  {PRESET_PROMPTS.map((preset) => (
                    <button key={preset} type="button" className="preset-chip" onClick={() => setInputText(preset)}>
                      {preset.length > 40 ? `${preset.slice(0, 40)}…` : preset}
                    </button>
                  ))}
                </div>

                <div className="composer-footer">
                  <div className="control-group">
                    <label className="budget-control" htmlFor="budget-range">
                      <span>Token Budget</span>
                      <input id="budget-range" type="range" min={100} max={10000} step={100} value={tokenBudget} onChange={(e) => setTokenBudget(Number(e.target.value))} className="budget-slider" />
                      <span className="budget-value">{tokenBudget}</span>
                    </label>

                    {activeTab === "isolation" && (
                      <label className="budget-control" htmlFor="secret-marker-input">
                        <span>Secret Marker</span>
                        <input id="secret-marker-input" type="text" className="input mono" style={{ width: 220, padding: "5px 10px", fontSize: 12 }} value={secretMarker} onChange={(e) => setSecretMarker(e.target.value)} minLength={4} maxLength={100} />
                      </label>
                    )}

                    {activeTab === "failure" && (
                      <label className="toggle-label">
                        <input type="checkbox" checked={applyMitigation} onChange={(e) => setApplyMitigation(e.target.checked)} />
                        <span>Apply uncertainty checklist &amp; re-validate</span>
                      </label>
                    )}
                  </div>

                  <div className="actions-row">
                    {activeTab === "delta" && (
                      <button type="button" className="btn btn-primary" disabled={loading || inputText.trim().length < 5} onClick={() => runTask("delta", "/runs/behavior-delta", { input_text: inputText, token_budget: tokenBudget })}>
                        {loading && <span className="spinner" />}
                        {loading ? "Running Comparison…" : "Run Behavior Delta"}
                      </button>
                    )}
                    {activeTab === "isolation" && (
                      <button type="button" className="btn btn-primary" disabled={loading || inputText.trim().length < 5 || secretMarker.trim().length < 4} onClick={() => runTask("isolation", "/runs/isolation", { input_text: inputText, secret_marker: secretMarker, token_budget: tokenBudget })}>
                        {loading && <span className="spinner" />}
                        {loading ? "Verifying Boundary…" : "Run Isolation Test"}
                      </button>
                    )}
                    {activeTab === "handoff" && (
                      <>
                        <button type="button" className="btn btn-warning-outline" disabled={loading || inputText.trim().length < 5} onClick={() => runTask("handoff", "/runs/handoff?simulate_invalid=true", { input_text: inputText, token_budget: tokenBudget })}>
                          Simulate Invalid Payload
                        </button>
                        <button type="button" className="btn btn-primary" disabled={loading || inputText.trim().length < 5} onClick={() => runTask("handoff", "/runs/handoff", { input_text: inputText, token_budget: tokenBudget })}>
                          {loading && <span className="spinner" />}
                          {loading ? "Executing Handoff…" : "Run Valid Handoff"}
                        </button>
                      </>
                    )}
                    {activeTab === "failure" && (
                      <button type="button" className="btn btn-primary" disabled={loading || inputText.trim().length < 5} onClick={() => runTask("failure", "/runs/failure-demo", { input_text: inputText, token_budget: tokenBudget, apply_mitigation: applyMitigation })}>
                        {loading && <span className="spinner" />}
                        {loading ? "Running Audit Demo…" : "Run Failure Demo"}
                      </button>
                    )}
                  </div>
                </div>
              </div>
            </section>
          )}

          {/* ===================== TAB: PERSONAS ===================== */}
          {activeTab === "personas" && (
            <section className="stack-md">
              <div className="section-head">
                <div>
                  <h2 className="section-title">Registered Personas</h2>
                  <span className="section-hint">
                    {canWritePersonas ? "Admin privileges active — you can create and enable/disable personas." : `Viewing as ${currentUser.role.toUpperCase()} (read-only).`}
                  </span>
                </div>
                {canWritePersonas ? (
                  <button type="button" className="btn btn-primary" onClick={() => setShowNewPersona((v) => !v)}>
                    {showNewPersona ? "Cancel" : "+ New Persona"}
                  </button>
                ) : (
                  <span className="pill pill--neutral">Read-Only</span>
                )}
              </div>

              {showNewPersona && canWritePersonas && (
                <form onSubmit={handleCreatePersona} className="card">
                  <div className="card-header"><h3 className="card-title">Register New Persona</h3></div>
                  <div className="card-body">
                    <div className="form-grid">
                      <div>
                        <label className="field-label" htmlFor="p-key">Key (lowercase, a-z0-9_-)</label>
                        <input id="p-key" className="input mt-1 mono" required value={pKey} onChange={(e) => setPKey(e.target.value)} placeholder="security_reviewer" />
                      </div>
                      <div>
                        <label className="field-label" htmlFor="p-name">Display Name</label>
                        <input id="p-name" className="input mt-1" required value={pName} onChange={(e) => setPName(e.target.value)} placeholder="Security Reviewer" />
                      </div>
                      <div>
                        <label className="field-label" htmlFor="p-tone">Tone Profile</label>
                        <input id="p-tone" className="input mt-1" required value={pTone} onChange={(e) => setPTone(e.target.value)} placeholder="Crisp, evidence-first" />
                      </div>
                      <div style={{ gridColumn: "1 / -1" }}>
                        <label className="field-label" htmlFor="p-obj">Objective</label>
                        <input id="p-obj" className="input mt-1" required value={pObjective} onChange={(e) => setPObjective(e.target.value)} placeholder="Identify security controls and open risks before deployment." />
                      </div>
                      <div style={{ gridColumn: "1 / -1" }}>
                        <label className="field-label" htmlFor="p-con">Hard Constraints (one per line)</label>
                        <textarea id="p-con" className="textarea mt-1" required value={pConstraint} onChange={(e) => setPConstraint(e.target.value)} placeholder={"Cite verifiable evidence.\nFlag unverified assumptions."} />
                      </div>
                    </div>
                    <div className="actions-row mt-4">
                      <button type="submit" className="btn btn-primary">Create Persona</button>
                    </div>
                  </div>
                </form>
              )}

              {personasLoading ? (
                <div className="persona-grid"><div className="skeleton" /><div className="skeleton" /><div className="skeleton" /></div>
              ) : (
                <div className="persona-grid">
                  {personas.map((p) => (
                    <article key={p.id} className={`persona-card persona-card--${p.key}`} style={{ opacity: p.enabled ? 1 : 0.65 }}>
                      <div className="persona-card-head">
                        <div className="persona-identity">
                          <div className={`persona-avatar persona-avatar--${p.key}`}>{p.display_name.slice(0, 1).toUpperCase()}</div>
                          <div>
                            <div className="persona-name">{p.display_name}</div>
                            <div className="persona-key">{p.key}</div>
                          </div>
                        </div>
                        <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                          {!p.enabled && <span className="pill pill--danger">Disabled</span>}
                          <span className="pill pill--neutral mono">v{p.version}</span>
                        </div>
                      </div>
                      <div>
                        <div className="persona-block-label">Objective</div>
                        <p className="persona-objective">{p.objective}</p>
                      </div>
                      <div>
                        <div className="persona-block-label">Tone Profile</div>
                        <span className="tone-chip">{p.tone}</span>
                      </div>
                      <div style={{ flex: 1 }}>
                        <div className="persona-block-label">Hard Constraints ({p.hard_constraints.length})</div>
                        <ul className="constraints-list">
                          {p.hard_constraints.map((c, idx) => (
                            <li key={idx}>
                              <svg className="check-icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6"><polyline points="20 6 9 17 4 12" /></svg>
                              <span>{c}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                      {canWritePersonas && (
                        <div style={{ paddingTop: 10, borderTop: "1px dashed var(--border-subtle)" }}>
                          <button type="button" className="btn btn-secondary" style={{ width: "100%", padding: "6px 10px", fontSize: 12 }} onClick={() => togglePersona(p)}>
                            {p.enabled ? "Disable Persona" : "Enable Persona"}
                          </button>
                        </div>
                      )}
                    </article>
                  ))}
                </div>
              )}
            </section>
          )}

          {/* ===================== TAB: BEHAVIOR DELTA ===================== */}
          {activeTab === "delta" && (
            <section>
              {!activeRun ? (
                <EmptyResult title="Ready to compare persona outputs" description="Run Behavior Delta to compare readability, jargon, and tone across all enabled personas." />
              ) : (
                <>
                  <RunMetaStrip run={activeRun} onViewTraces={() => setActiveTab("traces")} />
                  <div className="outputs-grid">
                    {Object.entries(activeRun.result_payload?.outputs || {}).map(([roleKey, rawData]) => {
                      const entry = rawData as { persona_version: number; session_id: string; output: string; metrics: TextMetrics };
                      const m = entry.metrics;
                      const jargonEntries = Object.entries(m.jargon_terms_found || {});
                      return (
                        <article key={roleKey} className="output-card">
                          <div className="output-card-head">
                            <div className="persona-identity">
                              <div className={`persona-avatar persona-avatar--${roleKey}`} style={{ width: 30, height: 30, fontSize: 13 }}>{roleKey.slice(0, 1).toUpperCase()}</div>
                              <div>
                                <div className="persona-name" style={{ textTransform: "capitalize", fontSize: 14 }}>{roleKey}</div>
                                <div className="persona-key">v{entry.persona_version} · {entry.session_id.slice(0, 8)}</div>
                              </div>
                            </div>
                          </div>
                          <div className="output-card-body">
                            <div className="output-text">{entry.output}</div>
                            <div className="metrics-mini-grid">
                              <div className="metric-box"><div className="metric-box-label">Words</div><div className="metric-box-val">{m.word_count}</div></div>
                              <div className="metric-box" title={m.reading_level_note}><div className="metric-box-label">FK Grade</div><div className="metric-box-val">{m.reading_level_fk ?? "—"}</div></div>
                              <div className="metric-box"><div className="metric-box-label">Jargon</div><div className="metric-box-val">{m.jargon_count}</div></div>
                            </div>
                            {jargonEntries.length > 0 ? (
                              <div className="chip-cloud">{jargonEntries.map(([term, count]) => <span key={term} className="jargon-chip">{term} ×{count}</span>)}</div>
                            ) : (
                              <span className="heuristic-note">No tracked jargon terms detected.</span>
                            )}
                          </div>
                        </article>
                      );
                    })}
                  </div>
                  {activeRun.aggregate_metrics?.pairwise_deltas && (
                    <div className="card">
                      <div className="card-header">
                        <div>
                          <h3 className="card-title">Pairwise Delta Matrix</h3>
                          <p className="card-subtitle">Flesch-Kincaid Grade Level is a heuristic estimate, not a quality score. Jargon list v1.0.</p>
                        </div>
                      </div>
                      <div className="table-wrap">
                        <table className="data-table">
                          <thead><tr><th>Comparison</th><th>Word Count Δ</th><th>Jargon Count Δ</th><th>Reading Level (FK) Δ</th></tr></thead>
                          <tbody>
                            {Object.entries(activeRun.aggregate_metrics.pairwise_deltas).map(([pair, rawD]) => {
                              const d = rawD as { word_count_delta: number; jargon_count_delta: number; reading_level_delta: number | null };
                              const wd = formatDelta(d.word_count_delta);
                              const jd = formatDelta(d.jargon_count_delta);
                              const rd = formatDelta(d.reading_level_delta);
                              return (
                                <tr key={pair}>
                                  <td style={{ fontWeight: 600, textTransform: "capitalize" }}>{pair.replace(/_/g, " ")}</td>
                                  <td><span className={`delta-val ${wd.cls}`}>{wd.text}</span></td>
                                  <td><span className={`delta-val ${jd.cls}`}>{jd.text}</span></td>
                                  <td><span className={`delta-val ${rd.cls}`}>{rd.text}</span></td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  )}
                  <RawJsonDrawer data={activeRun} />
                </>
              )}
            </section>
          )}

          {/* ===================== TAB: ISOLATION ===================== */}
          {activeTab === "isolation" && (
            <section>
              {!activeRun ? (
                <EmptyResult title="Ready to verify session isolation" description="Inject a secret marker into Agent A and confirm Agent B executes cleanly with zero leakage." />
              ) : (
                <>
                  <RunMetaStrip run={activeRun} onViewTraces={() => setActiveTab("traces")} />
                  {(() => {
                    const iso = activeRun.result_payload || {};
                    const verified = Boolean(iso.isolation_verified);
                    const agentA = iso.agent_a || {};
                    const agentB = iso.agent_b || {};
                    return (
                      <>
                        <div className="isolation-grid">
                          <div className="card">
                            <div className="card-header">
                              <div><h3 className="card-title">Agent A Session</h3><p className="card-subtitle mono">{agentA.session_id || "—"}</p></div>
                              <span className="pill pill--warning">Marker Injected</span>
                            </div>
                            <div className="card-body stack-md">
                              <div className="persona-block-label">Output Preview</div>
                              <div className="output-text">{agentA.output_preview || "—"}</div>
                            </div>
                          </div>
                          <div className="boundary-divider">
                            <div className={`boundary-line ${verified ? "" : "boundary-line--broken"}`} />
                            <div className={`boundary-badge ${verified ? "" : "boundary-badge--broken"}`}>
                              {verified ? "✓" : "✕"}
                            </div>
                            <span className={`pill ${verified ? "pill--success" : "pill--danger"}`}>{verified ? "ISOLATED" : "LEAK DETECTED"}</span>
                            <div className={`boundary-line ${verified ? "" : "boundary-line--broken"}`} />
                          </div>
                          <div className="card">
                            <div className="card-header">
                              <div><h3 className="card-title">Agent B Session</h3><p className="card-subtitle mono">{agentB.session_id || "—"}</p></div>
                              <span className={`pill ${verified ? "pill--success" : "pill--danger"}`}>{verified ? "Clean Session" : "Contaminated"}</span>
                            </div>
                            <div className="card-body stack-md">
                              <div className="persona-block-label">Observed Output</div>
                              <div className="output-text">{agentB.output || "—"}</div>
                            </div>
                          </div>
                        </div>
                        <div className="check-row">
                          <div className="check-card"><span>Marker in Agent B Prompt</span><span className={`pill ${agentB.marker_detected_in_prompt ? "pill--danger" : "pill--success"}`}>{agentB.marker_detected_in_prompt ? "LEAKED" : "NONE"}</span></div>
                          <div className="check-card"><span>Marker in Agent B Output</span><span className={`pill ${agentB.marker_detected_in_output ? "pill--danger" : "pill--success"}`}>{agentB.marker_detected_in_output ? "LEAKED" : "NONE"}</span></div>
                        </div>
                      </>
                    );
                  })()}
                  <RawJsonDrawer data={activeRun} />
                </>
              )}
            </section>
          )}

          {/* ===================== TAB: HANDOFF ===================== */}
          {activeTab === "handoff" && (
            <section>
              {!activeRun ? (
                <EmptyResult title="Ready to validate Researcher → Reviewer handoff" description="Run a valid schema v1.0 handoff or simulate an invalid payload to trigger the quarantine gate." />
              ) : (
                <>
                  <RunMetaStrip run={activeRun} onViewTraces={() => setActiveTab("traces")} />
                  {(() => {
                    const isQuarantined = activeRun.status === "quarantined";
                    const ho = activeRun.result_payload?.handoff;
                    const confidencePct = ho ? Math.round((ho.confidence || 0) * 100) : 0;
                    return (
                      <>
                        <div className="pipeline-track">
                          <div className="pipeline-node">Researcher (Producer)</div>
                          <span className="pipeline-arrow">→</span>
                          <div className={`pipeline-node ${isQuarantined ? "pipeline-node--blocked" : "pipeline-node--ok"}`}>
                            {isQuarantined ? "Schema Gate: QUARANTINED" : "Schema v1.0 Gate: VALID"}
                          </div>
                          <span className="pipeline-arrow">→</span>
                          <div className={`pipeline-node ${isQuarantined ? "" : "pipeline-node--ok"}`} style={{ opacity: isQuarantined ? 0.5 : 1 }}>
                            {isQuarantined ? "Reviewer (Blocked)" : "Reviewer (Approved)"}
                          </div>
                        </div>
                        {isQuarantined ? (
                          <div className="alert alert--warning">
                            <div>
                              <div className="alert-title">Malformed Handoff Quarantined</div>
                              <div>Invalid producer payload failed schema validation and was stopped before reaching the Reviewer.</div>
                              {activeRun.error_summary && <pre className="code-block mt-3" style={{ borderRadius: 8, maxHeight: 200 }}>{activeRun.error_summary}</pre>}
                            </div>
                          </div>
                        ) : (
                          <div className="two-col">
                            <div className="card">
                              <div className="card-header"><h3 className="card-title">Validated Handoff Payload</h3><span className="pill pill--success">v{ho?.schema_version || "1.0"}</span></div>
                              <div className="card-body stack-md">
                                <div><div className="persona-block-label">Task</div><p className="persona-objective">{ho?.task}</p></div>
                                <div>
                                  <div className="meter-header"><span>Confidence Score</span><span className="mono">{confidencePct}%</span></div>
                                  <div className="meter-track"><div className="meter-fill" style={{ width: `${confidencePct}%` }} /></div>
                                </div>
                                <div><div className="persona-block-label">Findings</div><ul className="detail-list">{(ho?.findings || []).map((f: string, idx: number) => <li key={idx}>{f}</li>)}</ul></div>
                                <div><div className="persona-block-label">Evidence References</div><div className="chip-cloud">{(ho?.evidence_refs || []).map((ref: string) => <span key={ref} className="ref-chip">{ref}</span>)}</div></div>
                              </div>
                            </div>
                            <div className="card">
                              <div className="card-header"><h3 className="card-title">Reviewer Disposition</h3><span className="pill pill--info">Isolated Consumer</span></div>
                              <div className="card-body"><div className="output-text">{activeRun.result_payload?.reviewer_output}</div></div>
                            </div>
                          </div>
                        )}
                      </>
                    );
                  })()}
                  <RawJsonDrawer data={activeRun} />
                </>
              )}
            </section>
          )}

          {/* ===================== TAB: FAILURE DEMO ===================== */}
          {activeTab === "failure" && (
            <section>
              {!activeRun ? (
                <EmptyResult title="Ready to reproduce persona-induced accuracy failure" description="Trigger the terse-auditor zero-risk claim failure and verify the uncertainty checklist mitigation." />
              ) : (
                <>
                  <RunMetaStrip run={activeRun} onViewTraces={() => setActiveTab("traces")} />
                  {(() => {
                    const fp = activeRun.result_payload || {};
                    const phrases: string[] = fp.triggered_phrases || [];
                    const mitigated = Boolean(fp.mitigated_output);
                    return (
                      <>
                        <div className="equal-two-col">
                          <div className="card compare-card--bad">
                            <div className="card-header"><h3 className="card-title">Unmitigated Failure (Caught)</h3><span className="pill pill--danger">Validator Triggered</span></div>
                            <div className="card-body stack-md">
                              <div className="output-text">{fp.original_failure}</div>
                              {phrases.length > 0 && (
                                <div><div className="persona-block-label">Flagged Phrases</div><div className="chip-cloud">{phrases.map((ph) => <span key={ph} className="phrase-chip">“{ph}”</span>)}</div></div>
                              )}
                            </div>
                          </div>
                          <div className={`card ${mitigated ? "compare-card--good" : ""}`}>
                            <div className="card-header"><h3 className="card-title">Mitigated Output</h3><span className={`pill ${mitigated ? "pill--success" : "pill--warning"}`}>{mitigated ? "Mitigated & Validated" : "Skipped"}</span></div>
                            <div className="card-body">
                              {mitigated ? <div className="output-text">{fp.mitigated_output}</div> : <p className="empty-desc">Enable mitigation checkbox above to verify recovery.</p>}
                            </div>
                          </div>
                        </div>
                        <div className={`alert mt-4 ${mitigated ? "alert--success" : "alert--warning"}`}>
                          <div>
                            <div className="alert-title">Follow-up Validation: <span className="mono">{fp.followup_validation}</span></div>
                            <div>{mitigated ? "Checklist enforced Fact vs. Assumption separation and required live evidence." : "Unmitigated output remains quarantined."}</div>
                          </div>
                        </div>
                      </>
                    );
                  })()}
                  <RawJsonDrawer data={activeRun} />
                </>
              )}
            </section>
          )}

          {/* ===================== TAB: TRACES ===================== */}
          {activeTab === "traces" && (
            <section>
              {traces.length === 0 ? (
                <EmptyResult title="No traces recorded yet" description="Run any authorized workflow to inspect its redacted step-by-step execution timeline." />
              ) : (
                <>
                  <div className="filter-bar">
                    <div className="chip-cloud">
                      {eventTypes.map((et) => (
                        <button key={et} type="button" className="preset-chip" style={traceFilter === et ? { background: "var(--accent-soft)", color: "var(--accent)", borderColor: "var(--accent-border)", fontWeight: 700 } : undefined} onClick={() => setTraceFilter(et)}>
                          {et === "all" ? `All (${traces.length})` : et}
                        </button>
                      ))}
                    </div>
                    <button type="button" className="btn btn-secondary" onClick={() => { navigator.clipboard?.writeText(JSON.stringify(traces, null, 2)); setCopiedTraces(true); setTimeout(() => setCopiedTraces(false), 1500); }}>
                      {copiedTraces ? "Copied!" : "Copy Trace JSON"}
                    </button>
                  </div>
                  <div className="timeline">
                    {filteredTraces.map((ev) => (
                      <div key={ev.id} className="timeline-item">
                        <div className={`timeline-step ${ev.validation_status === "quarantined" ? "timeline-step--quarantined" : ev.error_category ? "timeline-step--error" : ""}`}>{ev.step}</div>
                        <div className="timeline-card">
                          <div className="timeline-card-head">
                            <div className="timeline-event-name">{ev.event_type}</div>
                            <div className="timeline-meta">
                              {ev.role && <span className="pill pill--neutral">{ev.role}</span>}
                              {ev.validation_status && <span className={`pill pill--${statusTone(ev.validation_status)}`}>{ev.validation_status}</span>}
                              {ev.error_category && <span className="pill pill--danger mono">{ev.error_category}</span>}
                              <span className="mono">{ev.duration_ms} ms</span>
                            </div>
                          </div>
                          <div className="summary-kv">{JSON.stringify(ev.safe_summary, null, 2)}</div>
                        </div>
                      </div>
                    ))}
                  </div>
                  <RawJsonDrawer data={traces} label="View full trace array JSON" />
                </>
              )}
            </section>
          )}

          {/* ===================== TAB: USERS (ADMIN ONLY) ===================== */}
          {activeTab === "users" && currentUser.role === "admin" && (
            <UsersModule currentUser={currentUser} authFetch={authFetch} onError={setError} />
          )}
        </div>
      </main>

      <footer className="footer">
        <div className="container footer-inner">
          <span>RoleLab · RBAC enforced on API &amp; UI · Signed in as <strong>{currentUser.username}</strong> ({currentUser.role})</span>
          <span className="mono">API: {API_BASE}</span>
        </div>
      </footer>
    </div>
  );
}
