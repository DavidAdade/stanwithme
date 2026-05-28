// =============================================================================
// SeriesNew form.
//
// Single-page form for creating a series. Notable behaviors:
//   - Resizing the "Number of posts" input grows/shrinks the title input
//     array in lockstep. One title input per slot, always.
//   - The Submit button is gated on: name filled, start_at filled, every
//     title non-empty (trimmed).
//   - On submit, we DO NOT send a count field. The server derives it from
//     titles.length, so we just send the array.
//   - start_at goes out as an ISO Z string so the browser's local timezone
//     drift doesn't change what the server stores.
// =============================================================================
import { useState, useMemo } from "react";
import { useNavigate, Link } from "react-router-dom";
import { seriesApi } from "../api/client";

const PLATFORMS = ["youtube", "instagram", "twitter", "tiktok", "linkedin"];
const CADENCES = [
  { value: "daily", label: "Daily" },
  { value: "weekly", label: "Weekly" },
];
const MAX_COUNT = 52; // matches backend MAX_SERIES_COUNT

export default function SeriesNew() {
  const navigate = useNavigate();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    name: "",
    platform: "instagram",
    cadence: "daily",
    start_at: "",
    count: 3,
  });
  const [titles, setTitles] = useState(["", "", ""]);

  const resizeTitles = (newCount) => {
    const clamped = Math.max(1, Math.min(MAX_COUNT, Number(newCount) || 1));
    setForm((f) => ({ ...f, count: clamped }));
    setTitles((prev) => {
      const next = prev.slice(0, clamped);
      while (next.length < clamped) next.push("");
      return next;
    });
  };

  const updateTitle = (i, value) => {
    setTitles((prev) => prev.map((t, idx) => (idx === i ? value : t)));
  };

  const canSubmit = useMemo(() => {
    if (!form.name.trim()) return false;
    if (!form.start_at) return false;
    if (titles.length !== form.count) return false;
    if (titles.some((t) => !t.trim())) return false;
    return true;
  }, [form, titles]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSaving(true);
    try {
      await seriesApi.create({
        name: form.name.trim(),
        platform: form.platform,
        cadence: form.cadence,
        start_at: new Date(form.start_at).toISOString(),
        titles: titles.map((t) => t.trim()),
      });
      navigate("/");
    } catch (err) {
      setError(err.message || "Failed to create series");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="post-edit-page">
      <div className="page-header">
        <h1>New series</h1>
        <Link to="/" className="btn">Back to list</Link>
      </div>
      <form onSubmit={handleSubmit} className="post-form">
        {error && <div className="error">{error}</div>}

        <label>
          Series name
          <input
            type="text"
            value={form.name}
            onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
            placeholder="e.g. Onboarding Drip"
            required
          />
        </label>

        <label>
          Platform
          <select
            value={form.platform}
            onChange={(e) => setForm((f) => ({ ...f, platform: e.target.value }))}
          >
            {PLATFORMS.map((p) => (
              <option key={p} value={p}>{p}</option>
            ))}
          </select>
        </label>

        <label>
          Cadence
          <select
            value={form.cadence}
            onChange={(e) => setForm((f) => ({ ...f, cadence: e.target.value }))}
          >
            {CADENCES.map((c) => (
              <option key={c.value} value={c.value}>{c.label}</option>
            ))}
          </select>
        </label>

        <label>
          Start at
          <input
            type="datetime-local"
            value={form.start_at}
            onChange={(e) => setForm((f) => ({ ...f, start_at: e.target.value }))}
            required
          />
        </label>

        <label>
          Number of posts ({form.count})
          <input
            type="number"
            min={1}
            max={MAX_COUNT}
            value={form.count}
            onChange={(e) => resizeTitles(e.target.value)}
            required
          />
        </label>

        <fieldset className="titles-fieldset">
          <legend>Post titles ({titles.length})</legend>
          {titles.map((t, i) => (
            <label key={i} className="title-row">
              <span className="title-index">#{i + 1}</span>
              <input
                type="text"
                value={t}
                onChange={(e) => updateTitle(i, e.target.value)}
                placeholder={`Post ${i + 1} title`}
                required
              />
            </label>
          ))}
        </fieldset>

        <div className="form-actions">
          <button
            type="submit"
            disabled={!canSubmit || saving}
            className="btn primary"
          >
            {saving ? "Creating…" : `Create series (${form.count} posts)`}
          </button>
          <Link to="/" className="btn">Cancel</Link>
        </div>
      </form>
    </div>
  );
}
