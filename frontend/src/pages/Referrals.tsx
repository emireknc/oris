import { useState } from 'react'
import { api, useApi, type Course, type Level, type Referral, type User } from '../api'
import { Card, Empty, LevelBadge, Loaded, dayOf, longDate } from '../ui'

type Row = Referral & { enrollment_id: number; pseudonym: string; level: Level | null; last_contact: string | null }

/** Students an advisor passed on to the lecturer. This is the only student list a lecturer has. */
export function Referrals({ course, week, role }: { course: Course; week: number; role: User['role'] }) {
  const state = useApi<Row[]>(`/courses/${course.id}/referrals?week=${week}`)
  const [onlyOpen, setOnlyOpen] = useState(true)
  const [search, setSearch] = useState('')
  const [error, setError] = useState('')
  const lecturer = role === 'lecturer'
  const words = search.toLocaleLowerCase('tr').split(/\s+/).filter(Boolean)

  async function close(id: number) {
    setError('')
    try {
      await api(`/referrals/${id}/close`, { method: 'POST' })
      state.reload()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <Loaded state={state}>
      {(rows) => {
        const shown = rows.filter((r) => {
          const text = `${r.pseudonym} ${r.note} ${r.by}`.toLocaleLowerCase('tr')
          return (!onlyOpen || !r.closed_at) && words.every((word) => text.includes(word))
        })
        return (
          <Card
            title={lecturer ? 'Danışmanın size yönlendirdiği öğrenciler' : 'Hocaya yönlendirdiğiniz öğrenciler'}
            note={
              lecturer
                ? 'Risk listesini danışman izler. Siz yalnızca yönlendirilen öğrencileri görürsünüz. İlgilendiğinizde “Tamamlandı” deyin.'
                : 'Yeni yönlendirme, öğrencinin kendi sayfasından yapılır.'
            }
          >
            <div className="filters">
              <label className="grow">
                Ara
                <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Öğrenci kodu veya not" />
              </label>
              <label>
                Durum
                <select value={onlyOpen ? 'open' : 'all'} onChange={(e) => setOnlyOpen(e.target.value === 'open')}>
                  <option value="open">Bekleyenler</option>
                  <option value="all">Tümü</option>
                </select>
              </label>
              <span className="muted">{shown.length} yönlendirme</span>
            </div>
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
            {shown.length === 0 ? (
              <Empty>{rows.length === 0 ? 'Henüz yönlendirilen öğrenci yok.' : 'Bu ölçütlere uyan yönlendirme yok.'}</Empty>
            ) : (
              <table className="stack">
                <thead>
                  <tr>
                    <th>Öğrenci</th>
                    <th>{week}. hafta düzeyi</th>
                    <th>Danışmanın notu</th>
                    <th>Yönlendirme</th>
                    <th>Son görüşme</th>
                    <th>Durum</th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((r) => (
                    <tr key={r.id}>
                      <td data-label="Öğrenci">
                        <a href={`#/ogrenci/${r.enrollment_id}`}>{r.pseudonym}</a>
                      </td>
                      <td data-label={`${week}. hafta düzeyi`}>{r.level ? <LevelBadge level={r.level} /> : '–'}</td>
                      <td data-label="Danışmanın notu" className="contact-note">{r.note}</td>
                      <td data-label="Yönlendirme">
                        <span>
                          {dayOf(r.at)}
                          <small>{r.by}</small>
                        </span>
                      </td>
                      <td data-label="Son görüşme">{r.last_contact ? longDate(r.last_contact) : '–'}</td>
                      <td data-label="Durum">
                        {r.closed_at ? (
                          `✓ Tamamlandı, ${dayOf(r.closed_at)}`
                        ) : lecturer ? (
                          <button onClick={() => close(r.id)}>Tamamlandı</button>
                        ) : (
                          'Bekliyor'
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
        )
      }}
    </Loaded>
  )
}
