"use client";

import { FormEvent, useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { api, type PackageRow } from "@/lib/api";

export default function PackagesPage() {
  const [rows, setRows] = useState<PackageRow[]>([]);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState<string | null>(null);

  async function load() {
    const data = await api<{ results: PackageRow[] }>("/admin/packages/");
    setRows(data.results);
  }

  useEffect(() => {
    load().catch((err: Error) => setError(err.message));
  }, []);

  async function save(event: FormEvent<HTMLFormElement>, code: string) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setSaving(code);
    setError("");
    try {
      await api(`/admin/packages/${code}/`, {
        method: "PATCH",
        body: JSON.stringify({
          name: form.get("name"),
          price_per_user_usd: form.get("price_per_user_usd"),
          max_devices: Number(form.get("max_devices")),
          max_members: Number(form.get("max_members")),
          event_retention_days: Number(form.get("event_retention_days")),
          trial_days: Number(form.get("trial_days")),
          is_active_listing: form.get("is_active_listing") === "on",
        }),
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(null);
    }
  }

  return (
    <AdminShell>
      <h2>Packages</h2>
      <p className="lead">Edit monthly per-user prices, seat caps, and trial length.</p>
      {error ? <p className="error">{error}</p> : null}
      <div className="two">
        {rows.map((row) => (
          <form key={row.code} onSubmit={(event) => save(event, row.code)} className="card">
            <p className="muted" style={{ color: "#0f766e", fontWeight: 700 }}>{row.code}</p>
            <label>
              Name
              <input name="name" defaultValue={row.name} />
            </label>
            <label>
              Price / user
              <input name="price_per_user_usd" defaultValue={row.price_per_user_usd} />
            </label>
            <label>
              Max users
              <input name="max_devices" type="number" defaultValue={row.max_devices} />
            </label>
            <label>
              Max members
              <input name="max_members" type="number" defaultValue={row.max_members} />
            </label>
            <label>
              Retention days
              <input name="event_retention_days" type="number" defaultValue={row.event_retention_days} />
            </label>
            <label>
              Trial days
              <input name="trial_days" type="number" defaultValue={row.trial_days} />
            </label>
            <label className="check">
              <input name="is_active_listing" type="checkbox" defaultChecked={row.is_active_listing} />
              Listed for customers
            </label>
            <button className="btn" style={{ marginTop: 16 }} disabled={saving === row.code}>
              {saving === row.code ? "Saving…" : "Save package"}
            </button>
          </form>
        ))}
      </div>
    </AdminShell>
  );
}
