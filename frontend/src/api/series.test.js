import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { api, seriesApi } from './client'

describe('seriesApi', () => {
  const originalFetch = globalThis.fetch
  beforeEach(() => {
    globalThis.fetch = vi.fn()
  })
  afterEach(() => {
    globalThis.fetch = originalFetch
    localStorage.clear()
  })

  it('list GETs /series', async () => {
    globalThis.fetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => [],
    })
    await seriesApi.list()
    const [url, init] = globalThis.fetch.mock.calls[0]
    expect(url).toContain('/series')
    expect(init.method).toBeUndefined()
  })

  it('create POSTs JSON body to /series', async () => {
    globalThis.fetch.mockResolvedValueOnce({
      ok: true,
      status: 201,
      json: async () => ({ series: { id: 1 }, posts: [] }),
    })
    const payload = {
      name: 'Onboarding Drip',
      platform: 'instagram',
      cadence: 'daily',
      start_at: '2026-06-01T12:00:00.000Z',
      titles: ['Teaser', 'Reveal'],
    }
    await seriesApi.create(payload)
    const [url, init] = globalThis.fetch.mock.calls[0]
    expect(url).toContain('/series')
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body)).toEqual(payload)
  })

  it('delete sends DELETE and tolerates 204 No Content', async () => {
    globalThis.fetch.mockResolvedValueOnce({
      ok: true,
      status: 204,
    })
    const result = await seriesApi.delete(42)
    const [url, init] = globalThis.fetch.mock.calls[0]
    expect(url).toContain('/series/42')
    expect(init.method).toBe('DELETE')
    expect(result).toBeUndefined()
  })
})

describe('structured 409 spacing conflict', () => {
  const originalFetch = globalThis.fetch
  beforeEach(() => {
    globalThis.fetch = vi.fn()
  })
  afterEach(() => {
    globalThis.fetch = originalFetch
  })

  it('surfaces the human-readable message from the structured detail object', async () => {
    globalThis.fetch.mockResolvedValueOnce({
      ok: false,
      status: 409,
      json: async () => ({
        detail: {
          message: 'A post on instagram is already scheduled within 15 minutes of 2026-06-01T12:05:00.',
          conflict_at: '2026-06-01T12:05:00',
          other_at: '2026-06-01T12:00:00',
        },
      }),
    })
    await expect(
      api('/series', { method: 'POST', body: '{}' })
    ).rejects.toThrow(/already scheduled within 15 minutes/)
  })

  it('preserves status and structured detail on the thrown error for callers', async () => {
    globalThis.fetch.mockResolvedValueOnce({
      ok: false,
      status: 409,
      json: async () => ({
        detail: {
          message: 'Two new posts on instagram are within 15 minutes of each other.',
          conflict_at: '2026-06-01T12:00:00',
          other_at: '2026-06-01T12:10:00',
        },
      }),
    })
    try {
      await api('/series', { method: 'POST', body: '{}' })
      throw new Error('expected api() to reject')
    } catch (err) {
      expect(err.status).toBe(409)
      expect(err.detail).toMatchObject({
        message: expect.stringContaining('within 15 minutes'),
        conflict_at: expect.any(String),
        other_at: expect.any(String),
      })
    }
  })
})
