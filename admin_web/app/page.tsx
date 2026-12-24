"use client";

import { useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { api, type Overview } from "@/lib/api";

export default function OverviewPage() {
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Overview>("/admin/overview/")
      .then(setData)
      .catch((err: Error) => setError(err.message));
  }, []);

  const cards = data
    ? [
        ["Users", data.users],
        ["Active users", data.active_users],
        ["Staff", data.staff_users],
        ["Workspaces", data.workspaces],
        ["Active workspaces", data.active_workspaces],
        ["Devices", data.devices],
        ["Packages", data.packages],
        ["Features", data.features],
      ]
    : [];

  return (
    <AdminShell>
      <h2>Overview</h2>
      <p className="lead">Live counts for users, workspaces, packages, and devices.</p>
      {error ? <p className="error">{error}</p> : null}
      <div className="grid">
        {cards.map(([label, value]) => (
          <div key={label} className="card">
            <p className="muted">{label}</p>
            <p className="stat">{value}</p>
          </div>
        ))}
      </div>
    </AdminShell>
  );
}
