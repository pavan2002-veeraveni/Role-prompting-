import { FormEvent, useCallback, useEffect, useState } from "react";
import type { AuthUser, ManagedUser, RoleName } from "../types";

interface UsersModuleProps {
  currentUser: AuthUser;
  authFetch: (path: string, init?: RequestInit) => Promise<Response>;
  onError: (msg: string | null) => void;
}

const ROLES: RoleName[] = ["admin", "teacher", "auditor", "planner"];

export function UsersModule({ currentUser, authFetch, onError }: UsersModuleProps) {
  const [users, setUsers] = useState<ManagedUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);

  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<RoleName>("teacher");
  const [submitting, setSubmitting] = useState(false);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    try {
      const res = await authFetch("/users");
      const data = await res.json();
      if (!res.ok) {
        onError(typeof data?.detail === "string" ? data.detail : "Failed to load users.");
        return;
      }
      setUsers(data);
    } catch {
      onError("Could not load users list.");
    } finally {
      setLoading(false);
    }
  }, [authFetch, onError]);

  useEffect(() => {
    loadUsers();
  }, [loadUsers]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    onError(null);
    try {
      const res = await authFetch("/users", {
        method: "POST",
        body: JSON.stringify({ username, email, display_name: displayName, password, role, enabled: true }),
      });
      const data = await res.json();
      if (!res.ok) {
        onError(typeof data?.detail === "string" ? data.detail : "Could not create user.");
        return;
      }
      setUsername("");
      setEmail("");
      setDisplayName("");
      setPassword("");
      setRole("teacher");
      setShowCreate(false);
      await loadUsers();
    } catch {
      onError("Failed to create user.");
    } finally {
      setSubmitting(false);
    }
  }

  async function updateUser(userId: string, patch: { role?: RoleName; enabled?: boolean }) {
    onError(null);
    try {
      const res = await authFetch(`/users/${userId}`, {
        method: "PATCH",
        body: JSON.stringify(patch),
      });
      const data = await res.json();
      if (!res.ok) {
        onError(typeof data?.detail === "string" ? data.detail : "Could not update user.");
        return;
      }
      setUsers((prev) => prev.map((u) => (u.id === userId ? data : u)));
    } catch {
      onError("Failed to update user.");
    }
  }

  return (
    <section className="stack-md">
      <div className="section-head">
        <div>
          <h2 className="section-title">Users &amp; Role Assignments</h2>
          <span className="section-hint">Admin-only module for managing accounts, roles, and access status.</span>
        </div>
        <button type="button" className="btn btn-primary" onClick={() => setShowCreate((v) => !v)}>
          {showCreate ? "Cancel" : "+ Create User"}
        </button>
      </div>

      {showCreate && (
        <form onSubmit={handleCreate} className="card">
          <div className="card-header">
            <h3 className="card-title">Create New Account</h3>
          </div>
          <div className="card-body">
            <div className="form-grid">
              <div>
                <label className="field-label" htmlFor="new-username">Username</label>
                <input id="new-username" className="input mt-1" required value={username} onChange={(e) => setUsername(e.target.value)} placeholder="alex.smith" />
              </div>
              <div>
                <label className="field-label" htmlFor="new-display">Display Name</label>
                <input id="new-display" className="input mt-1" required value={displayName} onChange={(e) => setDisplayName(e.target.value)} placeholder="Alex Smith" />
              </div>
              <div>
                <label className="field-label" htmlFor="new-email">Email</label>
                <input id="new-email" className="input mt-1" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="alex@rolelab.local" />
              </div>
              <div>
                <label className="field-label" htmlFor="new-password">Password (min 8 chars)</label>
                <input id="new-password" className="input mt-1" type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="StrongPass@123" />
              </div>
              <div>
                <label className="field-label" htmlFor="new-role">Role</label>
                <select id="new-role" className="input mt-1" value={role} onChange={(e) => setRole(e.target.value as RoleName)}>
                  {ROLES.map((r) => (
                    <option key={r} value={r}>{r.toUpperCase()}</option>
                  ))}
                </select>
              </div>
            </div>
            <div className="actions-row mt-4">
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting && <span className="spinner" />}
                Save User
              </button>
            </div>
          </div>
        </form>
      )}

      <div className="card">
        {loading ? (
          <div className="card-body"><div className="skeleton" style={{ height: 120 }} /></div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>User</th>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => {
                  const isSelf = u.id === currentUser.id;
                  return (
                    <tr key={u.id}>
                      <td>
                        <div style={{ fontWeight: 600 }}>
                          {u.display_name} {isSelf && <span className="pill pill--info" style={{ marginLeft: 6 }}>You</span>}
                        </div>
                        <div className="persona-key">@{u.username}</div>
                      </td>
                      <td className="mono" style={{ fontSize: 12 }}>{u.email}</td>
                      <td>
                        <select
                          aria-label={`Role for ${u.username}`}
                          className="input"
                          style={{ padding: "5px 8px", width: 130, fontSize: 12 }}
                          value={u.role}
                          disabled={isSelf}
                          onChange={(e) => updateUser(u.id, { role: e.target.value as RoleName })}
                        >
                          {ROLES.map((r) => (
                            <option key={r} value={r}>{r.toUpperCase()}</option>
                          ))}
                        </select>
                      </td>
                      <td>
                        <span className={`pill ${u.enabled ? "pill--success" : "pill--danger"}`}>
                          {u.enabled ? "Active" : "Disabled"}
                        </span>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="btn btn-secondary"
                          style={{ padding: "5px 10px", fontSize: 12 }}
                          disabled={isSelf}
                          onClick={() => updateUser(u.id, { enabled: !u.enabled })}
                        >
                          {u.enabled ? "Disable" : "Enable"}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
