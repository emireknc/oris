import { useCallback, useEffect, useState } from 'react'

export type Level = 'low' | 'medium' | 'high'
export type Status = 'present' | 'absent' | 'excused'
export type User = { username: string; role: 'lecturer' | 'advisor' | 'admin' }
export const ROLES: Record<User['role'], string> = {
  lecturer: 'Öğretim elemanı',
  advisor: 'Akademik danışman',
  admin: 'Yönetici',
}
export type Course = {
  id: number
  code: string
  term: string
  title: string
  source: string
  first_week: number
  last_week: number
  week_notes: Record<number, string>
}
export type Overview = {
  week: number
  week_end: string | null
  students: number
  levels: Record<Level, number>
  attendance_recorded: boolean
  weeks: {
    week: number
    levels: Record<Level, number> | null
    attendance_rate: number | null
    active_days: number
  }[]
}
export type Score = {
  probability: number
  level: Level
  support: 'talk' | 'lesson' | null
  attendance_level: Level | null
  attendance_reason: string | null
  reasons: string[]
}
export type Ranked = Score & {
  id: number
  pseudonym: string
  change: number | null
  previous_level: Level | null
  last_contact: string | null
  referral: 'open' | 'closed' | null
}
export type Referral = { id: number; at: string; by: string; note: string; closed_at: string | null }
export type Contact = { id: number; date: string; channel: string; note: string; by: string }
export const CHANNELS: Record<string, string> = {
  meeting: 'Yüz yüze görüşme',
  email: 'E-posta',
  phone: 'Telefon',
  extra_lesson: 'Ek ders verildi',
  online_lesson: 'Canlı ders yapıldı',
  extra_work: 'Ek ödev verildi (puan dışı)',
  referral: 'Danışmana yönlendirildi',
  other: 'Diğer',
}
export type Detail = {
  id: number
  pseudonym: string
  start_date: string | null
  score: Score | null
  weeks: {
    week: number
    clicks: number
    class_clicks: number
    active_days: number
    class_active_days: number
    attendance: Status | null
    class_attendance_rate: number | null
    probability: number | null
  }[]
  submissions: {
    name: string
    is_exam: boolean
    due_date: string | null
    submitted: boolean
    days_early: number | null
    score: number | null
    class_average: number | null
  }[]
  interventions: Contact[]
  referrals: Referral[]
}
export type Box = {
  enrollment_id: number
  pseudonym: string
  number: number
  status: 'signed' | 'empty' | 'uncertain'
  crop: string | null
}

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message)
  }
}

export async function api<T>(path: string, options: { method?: string; json?: unknown; body?: FormData } = {}) {
  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method: options.method,
      headers: options.json === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: options.json === undefined ? options.body : JSON.stringify(options.json),
    })
  } catch {
    throw new ApiError('Sunucuya ulaşılamıyor. Uygulamanın çalıştığını kontrol edin.', 0)
  }
  if (response.status === 401 && path !== '/login') window.dispatchEvent(new Event('signed-out'))
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail
    const fallback =
      response.status === 422 ? 'Girilen bilgiler geçerli değil.' : 'Beklenmeyen bir hata oluştu.'
    throw new ApiError(typeof detail === 'string' ? detail : fallback, response.status)
  }
  return (response.status === 204 ? null : await response.json()) as T
}

/** Loads a path. Earlier data stays visible while the next week is loading. */
export function useApi<T>(path: string) {
  const [state, setState] = useState<{ data?: T; error?: string; loading: boolean }>({ loading: true })
  const [round, setRound] = useState(0)
  useEffect(() => {
    let current = true
    setState((old) => ({ data: old.data, loading: true }))
    api<T>(path).then(
      (data) => current && setState({ data, loading: false }),
      (error: Error) => current && setState({ error: error.message, loading: false }),
    )
    return () => {
      current = false
    }
  }, [path, round])
  return { ...state, reload: useCallback(() => setRound((n) => n + 1), []) }
}
