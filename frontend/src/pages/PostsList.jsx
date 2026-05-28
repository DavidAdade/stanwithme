// =============================================================================
// PostsList: extended for series.
//
// What's new vs the starter:
//   - Fetches /series in parallel with /posts. Builds a seriesById map.
//   - Renders an "Active series" management bar at the top when the user
//     has any series, with a Delete button per series.
//   - Adds a purple "Series N/M" badge next to each post title that belongs
//     to a series, using seriesById to resolve the name + count.
//   - Delete confirmation dialog explicitly names what survives (published)
//     and what gets removed (drafts + scheduled), so the destructive action
//     has no ambiguity.
// =============================================================================
import { useState, useEffect, useCallback } from "react";
import { Link } from "react-router-dom";
import { postsApi, seriesApi } from "../api/client";
import { format } from "date-fns";

export default function PostsList() {
  const [posts, setPosts] = useState([]);
  const [seriesList, setSeriesList] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState({ status: "", platform: "" });
  const [deletingId, setDeletingId] = useState(null);

  const seriesById = Object.fromEntries(seriesList.map((s) => [s.id, s]));

  const refresh = useCallback(() => {
    const params = {};
    if (filter.status) params.status = filter.status;
    if (filter.platform) params.platform = filter.platform;
    return Promise.all([
      postsApi.list(params),
      seriesApi.list().catch(() => []),
    ]).then(([postsData, seriesData]) => {
      setPosts(postsData);
      setSeriesList(seriesData);
    });
  }, [filter.status, filter.platform]);

  useEffect(() => {
    let cancelled = false;
    refresh()
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => { cancelled = true; };
  }, [refresh]);

  const handleDeleteSeries = async (s) => {
    const confirmed = window.confirm(
      `Delete series "${s.name}"?\n\nAlready-published posts will stay on your schedule (no longer grouped under this series). Drafts and scheduled posts in this series will be removed.`
    );
    if (!confirmed) return;
    setDeletingId(s.id);
    try {
      await seriesApi.delete(s.id);
      await refresh();
    } catch (err) {
      alert(err.message || "Failed to delete series");
    } finally {
      setDeletingId(null);
    }
  };

  if (loading) return <div className="loading">Loading posts…</div>;

  return (
    <div className="posts-list-page">
      <div className="page-header">
        <h1>Your posts</h1>
        <Link to="/posts/new" className="btn primary">New post</Link>
      </div>

      {seriesList.length > 0 && (
        <div className="series-bar">
          <div className="series-bar-header">Active series</div>
          <ul className="series-bar-list">
            {seriesList.map((s) => (
              <li key={s.id} className="series-bar-item">
                <span className="series-bar-name">{s.name}</span>
                <span className="series-bar-meta">
                  {s.platform} · {s.cadence} · {s.count} posts
                </span>
                <button
                  type="button"
                  className="btn small danger"
                  disabled={deletingId === s.id}
                  onClick={() => handleDeleteSeries(s)}
                >
                  {deletingId === s.id ? "Deleting…" : "Delete"}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="filters">
        <select
          value={filter.status}
          onChange={(e) => setFilter((f) => ({ ...f, status: e.target.value }))}
        >
          <option value="">All statuses</option>
          <option value="draft">Draft</option>
          <option value="scheduled">Scheduled</option>
          <option value="published">Published</option>
          <option value="failed">Failed</option>
        </select>
        <select
          value={filter.platform}
          onChange={(e) => setFilter((f) => ({ ...f, platform: e.target.value }))}
        >
          <option value="">All platforms</option>
          <option value="youtube">YouTube</option>
          <option value="instagram">Instagram</option>
          <option value="twitter">Twitter</option>
          <option value="tiktok">TikTok</option>
          <option value="linkedin">LinkedIn</option>
        </select>
      </div>
      <div className="table-wrap">
        <table className="posts-table">
          <thead>
            <tr>
              <th>Title</th>
              <th>Platform</th>
              <th>Scheduled</th>
              <th>Status</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {posts.length === 0 ? (
              <tr>
                <td colSpan={5}>No posts yet. <Link to="/posts/new">Create one</Link>.</td>
              </tr>
            ) : (
              posts.map((p) => {
                const series = p.series_id ? seriesById[p.series_id] : null;
                return (
                  <tr key={p.id}>
                    <td>
                      {p.title}
                      {series && (
                        <span className="series-badge" title={series.name}>
                          {series.name} {p.series_index + 1}/{series.count}
                        </span>
                      )}
                    </td>
                    <td><span className="platform">{p.platform}</span></td>
                    <td>
                      {p.scheduled_at
                        ? format(new Date(p.scheduled_at), "MMM d, yyyy HH:mm")
                        : "—"}
                    </td>
                    <td><span className={`status status-${p.status}`}>{p.status}</span></td>
                    <td>
                      <Link to={`/posts/${p.id}/edit`} className="btn small">Edit</Link>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
