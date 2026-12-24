"use client";

import { useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { api, type StaffUser } from "@/lib/api";

export default function UsersPage() {
  const [query, setQuery] = useState("");
  const [users, setUsers] = useState<StaffUser[]>([]);
  const [error, setError] = useState("");

  async function load(search = query) {
    const data = await api<{ results: StaffUser[] }>(
      `/admin/users/${search ? `?q=${encodeURIComponent(search)}` : ""}`,
    );
    setUsers(data.results);
  }

  useEffect(() => {
    load("").catch((err: Error) => setError(err.message));
  }, []);

  async function toggleActive(user: StaffUser) {
    setError("");
    try {
      await api(`/admin/users/${user.id}/`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: !user.is_active }),
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed");
    }
  }

  async function toggleStaff(user: StaffUser) {
    setError("");
    try {
      await api(`/admin/users/${user.id}/`, {
        method: "PATCH",
        body: JSON.stringify({ is_staff: !user.is_staff }),
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed");
    }
  }

  return (
    <AdminShell>
      <div className="row">
        <div>
          <h2>Users</h2>
          <p className="lead">Activate or deactivate accounts.</p>
        </div>
        <form
          className="search"
          onSubmit={(event) => {
            event.preventDefault();
            load().catch((err: Error) => setError(err.message));
          }}
        >
          <input
            placeholder="Search email or name"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button className="btn">Search</button>
        </form>
      </div>
      {error ? <p className="error">{error}</p> : null}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>User</th>
              <th>Workspace</th>
              <th>Staff</th>
              <th>Status</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {users.map((user) => (
              <tr key={user.id}>
                <td>
                  <strong>{user.full_name || "—"}</strong>
                  <div className="muted">{user.email}</div>
                </td>
                <td>{user.workspace ? `${user.workspace.name} · ${user.workspace.plan}` : "—"}</td>
                <td>
                  {user.is_staff ? "Yes" : "No"}
                  <div>
                    <button className="linkish" onClick={() => toggleStaff(user)}>
                      {user.is_staff ? "Remove staff" : "Make staff"}
                    </button>
                  </div>
                </td>
                <td>{user.is_active ? "Active" : "Disabled"}</td>
                <td>
                  <button className="linkish" onClick={() => toggleActive(user)}>
                    {user.is_active ? "Disable" : "Enable"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </AdminShell>
  );
}
