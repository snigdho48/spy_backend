"use client";

import { useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { api, type WorkspaceRow } from "@/lib/api";

export default function WorkspacesPage() {
  const [rows, setRows] = useState<WorkspaceRow[]>([]);
  const [error, setError] = useState("");

  async function load() {
    const data = await api<{ results: WorkspaceRow[] }>("/admin/workspaces/");
    setRows(data.results);
  }

  useEffect(() => {
    load().catch((err: Error) => setError(err.message));
  }, []);

  async function toggleActive(row: WorkspaceRow) {
    setError("");
    try {
      await api(`/admin/workspaces/${row.id}/`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: !row.is_active }),
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed");
    }
  }

  return (
    <AdminShell>
      <h2>Workspaces</h2>
      <p className="lead">Review plan, seats, devices, and subscription status.</p>
      {error ? <p className="error">{error}</p> : null}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Workspace</th>
              <th>Package</th>
              <th>Seats</th>
              <th>Devices</th>
              <th>Monthly</th>
              <th>Status</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                <td>
                  <strong>{row.name}</strong>
                  <div className="muted">{row.member_count} members</div>
                </td>
                <td>{row.subscription.plan_name}</td>
                <td>{row.monitored_seats}</td>
                <td>{row.device_count}</td>
                <td>${row.subscription.price_monthly_usd.toFixed(2)}</td>
                <td>
                  {row.is_active
                    ? row.subscription.trial_expired
                      ? "Trial ended"
                      : "Active"
                    : "Disabled"}
                </td>
                <td>
                  <button className="linkish" onClick={() => toggleActive(row)}>
                    {row.is_active ? "Disable" : "Enable"}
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
