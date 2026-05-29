import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import SeriesNew from './SeriesNew'

const mockCreate = vi.fn()
const mockNavigate = vi.fn()

vi.mock('../api/client', () => ({
  seriesApi: {
    create: (...args) => mockCreate(...args),
  },
}))

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual('react-router-dom')
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  }
})

function renderPage() {
  return render(
    <MemoryRouter>
      <SeriesNew />
    </MemoryRouter>
  )
}

function fillValidForm({ count = 3, titles = ['One', 'Two', 'Three'] } = {}) {
  fireEvent.change(screen.getByPlaceholderText(/e.g. Onboarding Drip/i), {
    target: { value: 'Onboarding Drip' },
  })
  fireEvent.change(screen.getByLabelText(/Start at/i), {
    target: { value: '2026-12-01T09:00' },
  })
  fireEvent.change(screen.getByLabelText(/Number of posts/i), {
    target: { value: String(count) },
  })
  titles.forEach((title, i) => {
    fireEvent.change(screen.getByPlaceholderText(`Post ${i + 1} title`), {
      target: { value: title },
    })
  })
}

describe('SeriesNew', () => {
  beforeEach(() => {
    mockCreate.mockReset()
    mockNavigate.mockReset()
  })

  it('disables submit until name, start_at, and all titles are filled', () => {
    renderPage()
    const submit = screen.getByRole('button', { name: /Create series/i })
    expect(submit).toBeDisabled()

    fillValidForm()
    expect(submit).not.toBeDisabled()
  })

  it('keeps submit disabled when a title is whitespace-only', () => {
    renderPage()
    fillValidForm({ titles: ['One', '   ', 'Three'] })
    expect(screen.getByRole('button', { name: /Create series/i })).toBeDisabled()
  })

  it('resizing post count grows and shrinks the title inputs', () => {
    renderPage()
    fireEvent.change(screen.getByLabelText(/Number of posts/i), {
      target: { value: '5' },
    })
    expect(screen.getByPlaceholderText('Post 5 title')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText(/Number of posts/i), {
      target: { value: '2' },
    })
    expect(screen.queryByPlaceholderText('Post 3 title')).not.toBeInTheDocument()
  })

  it('submits trimmed titles and start_at as an ISO Z string, omitting count', async () => {
    mockCreate.mockResolvedValueOnce({ series: { id: 1 }, posts: [] })
    renderPage()
    fillValidForm({ titles: ['  Teaser ', 'Reveal', 'Follow-up'] })
    fireEvent.click(screen.getByRole('button', { name: /Create series/i }))

    await waitFor(() => expect(mockCreate).toHaveBeenCalledTimes(1))
    const payload = mockCreate.mock.calls[0][0]
    expect(payload).not.toHaveProperty('count')
    expect(payload).toMatchObject({
      name: 'Onboarding Drip',
      platform: 'instagram',
      cadence: 'daily',
      titles: ['Teaser', 'Reveal', 'Follow-up'],
    })
    expect(payload.start_at).toMatch(/Z$/)
    expect(mockNavigate).toHaveBeenCalledWith('/')
  })

  it('surfaces backend spacing-conflict error in the form', async () => {
    mockCreate.mockRejectedValueOnce(
      new Error('A post on instagram is already scheduled within 15 minutes.')
    )
    renderPage()
    fillValidForm()
    fireEvent.click(screen.getByRole('button', { name: /Create series/i }))

    await waitFor(() => {
      expect(
        screen.getByText(/already scheduled within 15 minutes/i)
      ).toBeInTheDocument()
    })
    expect(mockNavigate).not.toHaveBeenCalled()
  })
})
