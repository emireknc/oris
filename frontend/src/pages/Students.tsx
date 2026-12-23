import { useState } from 'react'
import { useApi, type Course, type Level, type Ranked } from '../api'
import { Card, Empty, LEVELS, LevelBadge, Loaded, levelLabel, longDate, percent } from '../ui'

export function Change({ student }: { student: Ranked }) {
  if (student.change === null) return <>İlk puan</>
  const points = Math.round(student.change * 100)
  return (
    <>
      {points === 0 ? '● Aynı' : points > 0 ? `▲ ${points} puan arttı` : `▼ ${-points} puan azaldı`}
      {student.previous_level && student.previous_level !== student.level && (
        <small>Önceki düzey: {levelLabel(student.previous_level)}</small>
      )}
    </>
  )
}

export function Reasons({ student }: { student: Pick<Ranked, 'reasons' | 'attendance_reason' | 'level'> }) {
  if (!student.reasons.length && !student.attendance_reason)
    return (
      <span className="muted">
        {student.level === 'low' ? 'Belirgin bir işaret yok' : 'Tek bir belirgin neden yok; birkaç küçük etken birlikte'}
      </span>
    )
  return (
    <ul className="reasons">
      {student.reasons.map((reason) => (
        <li key={reason}>{reason}</li>
      ))}
      {student.attendance_reason && (
        <li>
          {student.attendance_reason} <span className="tag">yoklama kuralı</span>
        </li>
      )}
    </ul>
  )
}

export function Students({ course, week }: { course: Course; week: number }) {
  const state = useApi<Ranked[]>(`/courses/${course.id}/students?week=${week}`)
  const [filter, setFilter] = useState<Level | 'attention' | 'all'>('attention')
  const [search, setSearch] = useState('')
  return (
    <Loaded state={state}>
      {(students) => {
        const shown = students.filter(
          (s) =>
            (filter === 'all' || (filter === 'attention' ? s.level !== 'low' : s.level === filter)) &&
            s.pseudonym.toLocaleLowerCase('tr').includes(search.trim().toLocaleLowerCase('tr')),
        )
        return (
          <Card
            title={`${week}. haftada kimi hocaya yönlendirmeli?`}
            note="Öğrenciyi açıp işaretlere bakın, gerekirse notunuzla dersin hocasına yönlendirin. Sıralama bir öneridir, karar size aittir. Puan, not veya yaptırım için kullanılamaz."
          >
            <div className="filters">
              <label>
                Düzey
                <select value={filter} onChange={(e) => setFilter(e.target.value as typeof filter)}>
                  <option value="attention">İlgi gerektirebilecekler</option>
                  {LEVELS.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.label}
                    </option>
                  ))}
                  <option value="all">Tüm öğrenciler</option>
                </select>
              </label>
              <label>
                Öğrenci kodu
                <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="SIM-…" />
              </label>
              <span className="muted">{shown.length} öğrenci</span>
            </div>
            {shown.length === 0 ? (
              <Empty>Bu ölçütlere uyan öğrenci yok.</Empty>
            ) : (
              <table className="stack">
                <thead>
                  <tr>
                    <th>Öğrenci</th>
                    <th>Düzey</th>
                    <th>Model puanı</th>
                    <th>Geçen haftaya göre</th>
                    <th>Öne çıkan işaretler</th>
                    <th>Hocanın son görüşmesi</th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((s) => (
                    <tr key={s.id}>
                      <td data-label="Öğrenci">
                        <span>
                          <a href={`#/ogrenci/${s.id}`}>{s.pseudonym}</a>
                          {s.referral && <small>{s.referral === 'open' ? 'Hocaya yönlendirildi' : 'Hoca ilgilendi'}</small>}
                        </span>
                      </td>
                      <td data-label="Düzey">
                        <LevelBadge level={s.level} />
                      </td>
                      <td data-label="Model puanı" className="number">
                        {percent(s.probability)}
                      </td>
                      <td data-label="Geçen haftaya göre">
                        <Change student={s} />
                      </td>
                      <td data-label="İşaretler">
                        <Reasons student={s} />
                      </td>
                      <td data-label="Hocanın son görüşmesi">{s.last_contact ? longDate(s.last_contact) : '–'}</td>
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
