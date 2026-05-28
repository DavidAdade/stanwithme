# Content Series: What I Built and Why

This explains the thinking behind the Content Series feature. For setup and run commands, see [`readme.md`](./readme.md). For the assignment, see [`ASSIGNMENT.md`](./ASSIGNMENT.md).

## The short version

A Series owns a fixed group of posts. When you create one, the API generates all the posts up front, checks the 15-minute spacing rule on the whole batch, and either saves all of them or none of them. When you delete a series, anything already published stays put (just no longer grouped); drafts and scheduled posts get removed with it.

## Data model

```
Series ──< Post (series_id, series_index)
```

A Series row has `name`, `platform`, `cadence`, `start_at`, `count`, and `owner_id`. Each Post in the series carries a real `scheduled_at` plus a slot number (`series_index`).

I thought about a "virtual" series, where you only store the parent row and compute each post's time when someone reads it. I went with real posts instead because:

- The existing calendar and post list already read `scheduled_at`. Real rows mean nothing else has to change.
- Editing one post in a series stays a one-row update.
- We can validate the whole batch against the spacing rule before any row gets saved.
- Published posts can survive series deletion without losing their data.

The tradeoff: if you ever want to shift the whole series later (say, push everything out by two days), you have to go update every post's `scheduled_at` one by one. Left that as out of scope to stay within the timebox.

The request takes `titles` and derives `count` from `len(titles)`. One source of truth, fewer ways for the client and server to disagree.

## The 15-minute spacing rule

The rule applies to anything that sets a scheduled time, not just series. So there's one validator (`app/core/scheduling.py`) used in three places:

- `POST /posts` (single post)
- `PATCH /posts/{id}` (reschedule or change platform)
- `POST /series` (whole batch at once)

A few details:

- "Within 15 minutes" is strict. Exactly 15 minutes apart is allowed; 14 minutes 59 seconds is not. There's a test pinning the boundary.
- For a series, it checks pairs inside the batch and against existing posts in one pass.
- The DB query only scans a 15-minute window around the candidate times. There's a composite index `(owner_id, platform, scheduled_at)` so this stays fast no matter how many posts you have.
- It's per-user. Your spacing rule doesn't see anyone else's calendar.

A quick note on timezones: SQLite stores datetimes as naive, so the code normalizes everything before comparing. Otherwise you'd hit a `TypeError` mixing aware and naive datetimes.

## Concurrency: the honest gap

The spacing check and the inserts run in one transaction, and SQLite locks writes at the file level, which catches most concurrent attempts. But there's a small window between "I checked spacing" and "I saved the rows" where two simultaneous requests could both think they're clear and both succeed.

On a real production database (Postgres), the fix is either `SELECT ... FOR UPDATE` on the spacing window or a per-user advisory lock. The code is shaped so that change would be small. I left a comment about this in `series.py` rather than pretend it isn't there.

## Series deletion

When you delete a series:

- **Already published posts** stay. Their `series_id` is cleared so they're no longer grouped, but the posts themselves remain.
- **Drafts, scheduled, failed posts** get removed with the series. They were just scheduling intent.

This matches how creators actually think about their feed. It's implemented as three bulk SQL statements, so it's fast no matter how many posts the series has. There's a test that verifies both branches.

## What scales

| Concern | How |
|---|---|
| Spacing check | Composite index plus a window-bounded query. Constant cost per check. |
| Series size | Capped at 52 (a year of weekly posts). Big enough to be useful, small enough that batch validation stays cheap. |
| Series delete | Three bulk SQL statements, no per-row loop. |
| Slot integrity | Unique index on `(series_id, series_index)` prevents duplicate slots. |
| Concurrency | Needs Postgres + a lock to be truly safe. Documented, not implemented. |

## Tradeoffs I made

| Choice | Why | Cost |
|---|---|---|
| Real posts, not virtual | Everything else already reads `scheduled_at` | Can't shift a whole series after creation |
| One shared validator | Same rule, three call sites, one place to fix bugs | Slightly more indirection |
| Whole batch fails together | Predictable, easy to test | If one slot in a long series conflicts, the user retries the whole thing |
| Delete keeps published | Matches reality | A little extra SQL vs a simple cascade |

## What I'd add with more time

1. `PATCH /series/{id}` to rename or shift a series.
2. Postgres plus a lock to fully close the concurrency gap.
3. Calendar view: tint or group same-series events instead of showing them as individual points.
4. Seed data that includes a few series, so the UI shows series state on first login.
5. A real modal for delete confirmation instead of `window.confirm`.
6. Custom cadence (every N hours, specific weekdays, business days only).
7. Series templates so you don't have to type every title from scratch.

## Tests

53 tests in total, all passing.

**Backend (27).** New coverage: spacing allows the boundary, blocks within 15 min, per-platform and per-user isolation, PATCH self-edit logic, series generates the right posts, 409 rolls back the whole batch, past `start_at` rejected, empty titles rejected, selective delete works, double-delete returns 404.

**Frontend (26).** New coverage: `seriesApi` verbs, structured 409 surfaces the human message, error keeps `status` and `detail` for callers, form gating on empty and whitespace titles, the count input grows and shrinks the title list, submit sends the right payload, backend conflicts show up in the form.

Run instructions are in `readme.md`.
