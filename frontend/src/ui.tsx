import type { ReactNode } from 'react'
import type { Level } from './api'

export const LEVELS: { id: Level; label: string; color: string }[] = [
  { id: 'high', label: 'Destek gerekebilir', color: 'var(--high)' },
  { id: 'medium', label: 'İzlenmeli', color: 'var(--medium)' },
  { id: 'low', label: 'Düşük riskli', color: 'var(--low)' },
]
export const levelLabel = (level: Level) => LEVELS.find((l) => l.id === level)!.label

export const percent = (value: number | null | undefined) =>
  value === null || value === undefined ? '–' : `%${Math.round(value * 100)}`
export const decimal = (value: number | null | undefined, digits = 2) =>
  value === null || value === undefined
    ? '–'
    : value.toLocaleString('tr-TR', { minimumFractionDigits: digits, maximumFractionDigits: digits })
export const whole = (value: number) => value.toLocaleString('tr-TR')
export const longDate = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long', year: 'numeric' })

export const dayOf = (time: string) =>
  new Date(time).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long', year: 'numeric' })

/** Shape and text carry the level, so it never depends on colour alone. */
export function LevelIcon({ level }: { level: Level }) {
  const color = `var(--${level})`
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
      {level === 'high' && <path d="M7 1 L13.5 12.5 L0.5 12.5 Z" fill={color} />}
      {level === 'medium' && <path d="M7 0.5 L13.5 7 L7 13.5 L0.5 7 Z" fill={color} />}
      {level === 'low' && <circle cx="7" cy="7" r="5" fill="none" stroke={color} strokeWidth="2.5" />}
    </svg>
  )
}

export function LevelBadge({ level }: { level: Level }) {
  return (
    <span className={`badge ${level}`}>
      <LevelIcon level={level} /> {levelLabel(level)}
    </span>
  )
}

export function Card({ title, note, children }: { title: string; note?: ReactNode; children: ReactNode }) {
  return (
    <section className="card">
      <h2>{title}</h2>
      {note && <p className="note">{note}</p>}
      {children}
    </section>
  )
}

/** Loading, error and content states in one place. */
export function Loaded<T>({
  state,
  children,
}: {
  state: { data?: T; error?: string; loading: boolean; reload: () => void }
  children: (data: T) => ReactNode
}) {
  if (state.error)
    return (
      <div className="card message" role="alert">
        <p>{state.error}</p>
        <button onClick={state.reload}>Yeniden dene</button>
      </div>
    )
  if (state.data === undefined)
    return (
      <div className="card message" role="status">
        Yükleniyor…
      </div>
    )
  return <div className={state.loading ? 'stale' : undefined}>{children(state.data)}</div>
}

export const Empty = ({ children }: { children: ReactNode }) => <p className="empty">{children}</p>
