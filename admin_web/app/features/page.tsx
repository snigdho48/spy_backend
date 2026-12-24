"use client";

import { FormEvent, useEffect, useState } from "react";
import { AdminShell } from "@/components/AdminShell";
import { api, type FeatureRow } from "@/lib/api";

export default function FeaturesPage() {
  const [rows, setRows] = useState<FeatureRow[]>([]);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState<string | null>(null);

  async function load() {
    const data = await api<{ results: FeatureRow[] }>("/admin/features/");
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
      await api(`/admin/features/${code}/`, {
        method: "PATCH",
        body: JSON.stringify({
          name: form.get("name"),
          description: form.get("description"),
          price_per_user_usd: form.get("price_per_user_usd"),
          included_in_free: form.get("included_in_free") === "on",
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
      <h2>Features</h2>
      <p className="lead">Feature add-on prices are charged per monitored user, per month.</p>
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
              Description
              <textarea name="description" defaultValue={row.description} rows={3} />
            </label>
            <label>
              Price / user
              <input name="price_per_user_usd" defaultValue={row.price_per_user_usd} />
            </label>
            <label className="check">
              <input name="included_in_free" type="checkbox" defaultChecked={row.included_in_free} />
              Included in Free trial
            </label>
            <label className="check">
              <input name="is_active_listing" type="checkbox" defaultChecked={row.is_active_listing} />
              Listed for customers
            </label>
            <button className="btn" style={{ marginTop: 16 }} disabled={saving === row.code}>
              {saving === row.code ? "Saving…" : "Save feature"}
            </button>
          </form>
        ))}
      </div>
    </AdminShell>
  );
}
