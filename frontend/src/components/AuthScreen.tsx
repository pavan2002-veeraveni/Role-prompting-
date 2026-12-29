import { FormEvent, useState } from "react";
import type { AuthUser, RoleName } from "../types";

interface AuthScreenProps {
  apiBase: string;
  apiOnline: boolean | null;
  onAuthenticated: (token: string, user: AuthUser) => void;
}

const DEMO_ACCOUNTS: {
  role: RoleName;
  username: string;
  password: string;
  label: string;
  modules: string;
}[] = [
  {
    role: "admin",
    username: "admin",
    password: "Admin@12345",
    label: "Platform Admin",
    modules: "All modules · Persona & User management",
  },
  {
    role: "teacher",
    username: "teacher",
    password: "Teacher@12345",
    label: "Teacher",
    modules: "Personas · Behavior Delta · Traces",
  },
  {
    role: "auditor",
    username: "auditor",
    password: "Auditor@12345",
    label: "Auditor",
    modules: "Personas · Isolation · Failure Demo · Traces",
  },
  {
    role: "planner",
    username: "planner",
    password: "Planner@12345",
    label: "Planner",
    modules: "Personas · Behavior Delta · Handoff · Traces",
  },
];

export function AuthScreen({ apiBase, apiOnline, onAuthenticated }: AuthScreenProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("Admin@12345");
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [registerRole, setRegisterRole] = useState<Exclude<RoleName, "admin">>("teacher");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submitLogin(loginUser: string, loginPass: string) {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${apiBase}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: loginUser, password: loginPass }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(typeof data?.detail === "string" ? data.detail : "Sign-in failed.");
        return;
      }
      onAuthenticated(data.access_token, data.user);
    } catch {
      setError("Could not reach the RoleLab API. Verify the backend is running.");
    } finally {
      setLoading(false);
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (mode === "login") {
      await submitLogin(username, password);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${apiBase}/auth/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username,
          email,
          display_name: displayName,
          password,
          role: registerRole,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(typeof data?.detail === "string" ? data.detail : "Registration failed.");
        return;
      }
      onAuthenticated(data.access_token, data.user);
    } catch {
      setError("Could not reach the RoleLab API. Verify the backend is running.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-shell">
        {/* Left Brand & RBAC Matrix Panel */}
        <aside className="auth-brand-panel">
          <div className="brand" style={{ marginBottom: 24 }}>
            <div className="brand-mark">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M12 2L2 7l10 5 10-5-10-5z" />
                <path d="M2 17l10 5 10-5" />
                <path d="M2 12l10 5 10-5" />
              </svg>
            </div>
            <div>
              <div className="brand-title" style={{ color: "#ffffff", fontSize: 18 }}>RoleLab</div>
              <div className="brand-subtitle" style={{ color: "rgba(226,232,240,0.8)" }}>
                Role-Based Access Control Workbench
              </div>
            </div>
          </div>

          <h1 className="auth-hero-title">Sign in with your role to unlock your workspace</h1>
          <p className="auth-hero-desc">
            Every module, API endpoint, and trace lookup is strictly enforced on both the FastAPI server and the
            React interface using signed bearer tokens and server-verified roles.
          </p>

          <div className="auth-matrix">
            <div className="auth-matrix-title">Role → Module Access Matrix</div>
            {DEMO_ACCOUNTS.map((acct) => (
              <div key={acct.role} className="auth-matrix-row">
                <span className={`role-tag role-tag--${acct.role}`}>{acct.role.toUpperCase()}</span>
                <span className="auth-matrix-modules">{acct.modules}</span>
              </div>
            ))}
          </div>

          <div className="auth-status-foot">
            <span className={`pill ${apiOnline === true ? "pill--success" : apiOnline === false ? "pill--danger" : "pill--neutral"}`}>
              <span className={`pill-dot ${apiOnline ? "pulse" : ""}`} />
              {apiOnline === true ? "API Healthy" : apiOnline === false ? "API Offline" : "Checking API…"}
            </span>
          </div>
        </aside>

        {/* Right Sign-In / Sign-Up Panel */}
        <section className="auth-form-panel">
          <div className="auth-mode-switch" role="tablist" aria-label="Authentication mode">
            <button
              type="button"
              role="tab"
              aria-selected={mode === "login"}
              className={`auth-mode-btn ${mode === "login" ? "active" : ""}`}
              onClick={() => { setMode("login"); setError(null); }}
            >
              Sign In
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === "register"}
              className={`auth-mode-btn ${mode === "register" ? "active" : ""}`}
              onClick={() => {
                setMode("register");
                setUsername("");
                setPassword("");
                setError(null);
              }}
            >
              Create Account
            </button>
          </div>

          <div style={{ marginBottom: 18 }}>
            <h2 className="auth-form-title">
              {mode === "login" ? "Welcome back" : "Create a RoleLab account"}
            </h2>
            <p className="card-subtitle">
              {mode === "login"
                ? "Enter your credentials or pick a demo role below."
                : "Self-registration supports Teacher, Auditor, and Planner roles."}
            </p>
          </div>

          {error && (
            <div className="alert alert--danger" role="alert" style={{ marginBottom: 14 }}>
              <div>{error}</div>
            </div>
          )}

          <form onSubmit={handleSubmit} className="stack-md">
            <div>
              <label className="field-label" htmlFor="auth-username">
                {mode === "login" ? "Username or Email" : "Username"}
              </label>
              <input
                id="auth-username"
                className="input mt-1"
                type="text"
                required
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder={mode === "login" ? "admin or admin@rolelab.local" : "jane.doe"}
              />
            </div>

            {mode === "register" && (
              <>
                <div>
                  <label className="field-label" htmlFor="auth-name">Display Name</label>
                  <input
                    id="auth-name"
                    className="input mt-1"
                    type="text"
                    required
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder="Jane Doe"
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="auth-email">Email</label>
                  <input
                    id="auth-email"
                    className="input mt-1"
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="jane@example.com"
                  />
                </div>
                <div>
                  <label className="field-label" htmlFor="auth-role">Workspace Role</label>
                  <select
                    id="auth-role"
                    className="input mt-1"
                    value={registerRole}
                    onChange={(e) => setRegisterRole(e.target.value as Exclude<RoleName, "admin">)}
                  >
                    <option value="teacher">Teacher — Behavior Delta &amp; Personas</option>
                    <option value="auditor">Auditor — Isolation &amp; Failure Demo</option>
                    <option value="planner">Planner — Behavior Delta &amp; Handoff</option>
                  </select>
                </div>
              </>
            )}

            <div>
              <label className="field-label" htmlFor="auth-password">Password</label>
              <input
                id="auth-password"
                className="input mt-1"
                type="password"
                required
                minLength={mode === "register" ? 8 : 6}
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
              />
            </div>

            <button type="submit" className="btn btn-primary" style={{ width: "100%", padding: "11px 16px" }} disabled={loading}>
              {loading && <span className="spinner" />}
              {mode === "login" ? "Sign In" : "Create Account & Enter"}
            </button>
          </form>

          {mode === "login" && (
            <div className="demo-accounts-box">
              <div className="persona-block-label" style={{ marginBottom: 8 }}>
                Quick-Fill Demo Accounts (1-Click Sign In)
              </div>
              <div className="demo-grid">
                {DEMO_ACCOUNTS.map((acct) => (
                  <button
                    key={acct.role}
                    type="button"
                    disabled={loading}
                    className={`demo-acct-btn demo-acct-btn--${acct.role}`}
                    onClick={() => {
                      setUsername(acct.username);
                      setPassword(acct.password);
                      submitLogin(acct.username, acct.password);
                    }}
                  >
                    <span className={`role-tag role-tag--${acct.role}`}>{acct.role.toUpperCase()}</span>
                    <span className="demo-acct-user mono">{acct.username}</span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
