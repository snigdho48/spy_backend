"use client";

import { FormEvent, useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { api, type FeatureRow, type PackageRow, type WorkspaceRow } from "@/lib/api";

export default function WorkspacesPage() {
  const [rows, setRows] = useState<WorkspaceRow[]>([]);
  const [packages, setPackages] = useState<PackageRow[]>([]);
  const [features, setFeatures] = useState<FeatureRow[]>([]);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState<string | null>(null);

  async function load() {
    const [workspaces, packageData, featureData] = await Promise.all([
      api<{ results: WorkspaceRow[] }>("/admin/workspaces/"),
      api<{ results: PackageRow[] }>("/admin/packages/"),
      api<{ results: FeatureRow[] }>("/admin/features/"),
    ]);
    setRows(workspaces.results);
    setPackages(packageData.results);
    setFeatures(featureData.results);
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

  async function confirmPayment(row: WorkspaceRow) {
    setError("");
    setSaving(row.id);
    try {
      await api(`/admin/workspaces/${row.id}/`, {
        method: "PATCH",
        body: JSON.stringify({ confirm_payment: true }),
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Payment confirm failed");
    } finally {
      setSaving(null);
    }
  }

  async function saveWorkspace(event: FormEvent<HTMLFormElement>, row: WorkspaceRow) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const featureCodes = features
      .filter((feature) => form.get(`feature_${feature.code}`) === "on")
      .map((feature) => feature.code);
    setSaving(row.id);
    setError("");
    try {
      await api(`/admin/workspaces/${row.id}/`, {
        method: "PATCH",
        body: JSON.stringify({
          plan_code: form.get("plan_code"),
          monitored_seats: Number(form.get("monitored_seats")),
          feature_codes: featureCodes,
        }),
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed");
    } finally {
      setSaving(null);
    }
  }

  return (
    <AdminShell>
      <h2>Workspaces</h2>
      <p className="lead">Review plan, seats, pending payments, and subscription status.</p>
      {error ? <p className="error">{error}</p> : null}
      <div className="stack">
        {rows.map((row) => (
          <form key={row.id} className="card" onSubmit={(event) => saveWorkspace(event, row)}>
            <div className="row">
              <div>
                <strong>{row.name}</strong>
                <div className="muted">{row.member_count} members · {row.device_count} devices</div>
              </div>
              <div>
                {row.is_active
                  ? row.subscription.trial_expired
                    ? "Trial ended"
                    : "Active"
                  : "Disabled"}
              </div>
            </div>
            {row.pending_payment ? (
              <p className="lead">
                Pending payment: {row.pending_payment.plan_code} · $
                {row.pending_payment.amount_usd.toFixed(2)} / month
              </p>
            ) : null}
            <label>
              Package
              <select name="plan_code" defaultValue={row.plan}>
                {packages.map((plan) => (
                  <option key={plan.code} value={plan.code}>
                    {plan.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Seats
              <input name="monitored_seats" type="number" min={1} defaultValue={row.monitored_seats} />
            </label>
            <div className="feature-grid">
              {features.map((feature) => (
                <label key={feature.code} className="check">
                  <input
                    name={`feature_${feature.code}`}
                    type="checkbox"
                    defaultChecked={row.selected_features.includes(feature.code)}
                  />
                  {feature.name}
                </label>
              ))}
            </div>
            <div className="actions">
              <button className="btn" disabled={saving === row.id}>
                {saving === row.id ? "Saving…" : "Save package"}
              </button>
              {row.pending_payment ? (
                <button
                  type="button"
                  className="btn"
                  disabled={saving === row.id}
                  onClick={() => confirmPayment(row)}
                >
                  Confirm payment
                </button>
              ) : null}
              <button type="button" className="linkish" onClick={() => toggleActive(row)}>
                {row.is_active ? "Disable" : "Enable"}
              </button>
            </div>
          </form>
        ))}
      </div>
    </AdminShell>
  );
}
