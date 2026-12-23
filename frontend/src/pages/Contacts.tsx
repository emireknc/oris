import { useState } from 'react'
import { CHANNELS, useApi, type Contact, type Course, type Level, type User } from '../api'
import { Card, Empty, LevelBadge, Loaded, longDate } from '../ui'

type Contacted = { id: number; pseudonym: string; level: Level | null; contacts: Contact[] }

/** Everyone the lecturers have talked to, so nobody has to open the students one by one. */
export function Contacts({ course, week, role }: { course: Course; week: number; role: User['role'] }) {
  const state = useApi<Contacted[]>(`/courses/${course.id}/contacts?week=${week}`)
  const [by, setBy] = useState('')
  const [channel, setChannel] = useState('')
  const [search, setSearch] = useState('')
  const words = search.toLocaleLowerCase('tr').split(/\s+/).filter(Boolean)
  return (
    <Loaded state={state}>
      {(students) => {
        const lecturers = [...new Set(students.flatMap((s) => s.contacts.map((c) => c.by)))].sort()
        const shown = students
          .map((s) => ({ ...s, contacts: s.contacts.filter((c) => (!by || c.by === by) && (!channel || c.channel === channel)) }))
          .filter((s) => {
            const text = [s.pseudonym, ...s.contacts.flatMap((c) => [CHANNELS[c.channel], c.note, c.by, longDate(c.date)])]
              .join(' ')
              .toLocaleLowerCase('tr')
            return s.contacts.length > 0 && words.every((word) => text.includes(word))
          })
        return (
          <Card title={role === 'lecturer' ? 'Kimlerle görüşüldü?' : 'Hoca kimlerle görüştü?'} note={`En son görüşülen öğrenci en üsttedir. ${role === 'lecturer' ? 'Yeni kayıt, öğrencinin kendi sayfasından eklenir.' : 'Kayıtları dersin hocası yazar; öğrenciyi açıp yeni bir öneriyle yeniden yönlendirebilirsiniz.'}`}>
            <div className="filters">
              <label className="grow">
                Ara
                <input
                  type="search"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Öğrenci kodu, not, tarih veya destek türü"
                />
              </label>
              <label>
                Hoca
                <select value={by} onChange={(e) => setBy(e.target.value)}>
                  <option value="">Herkes</option>
                  {lecturers.map((name) => (
                    <option key={name}>{name}</option>
                  ))}
                </select>
              </label>
              <label>
                Destek türü
                <select value={channel} onChange={(e) => setChannel(e.target.value)}>
                  <option value="">Tümü</option>
                  {Object.entries(CHANNELS).map(([value, text]) => (
                    <option key={value} value={value}>
                      {text}
                    </option>
                  ))}
                </select>
              </label>
              <span className="muted">{shown.length} öğrenci</span>
            </div>
            {shown.length === 0 ? (
              <Empty>{students.length === 0 ? role === 'lecturer' ? 'Henüz görüşme kaydı yok.' : 'Hoca henüz görüşme kaydı eklemedi.' : 'Bu ölçütlere uyan görüşme yok.'}</Empty>
            ) : (
              <table className="stack">
                <thead>
                  <tr>
                    <th>Öğrenci</th>
                    <th>{week}. hafta düzeyi</th>
                    <th>Son görüşme</th>
                    <th>Destek türü</th>
                    <th>Son not</th>
                    <th>Görüşme sayısı</th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((s) => {
                    const last = s.contacts[0]
                    return (
                      <tr key={s.id}>
                        <td data-label="Öğrenci">
                          <a href={`#/ogrenci/${s.id}`}>{s.pseudonym}</a>
                        </td>
                        <td data-label={`${week}. hafta düzeyi`}>{s.level ? <LevelBadge level={s.level} /> : '–'}</td>
                        <td data-label="Son görüşme">
                          <span>
                            {longDate(last.date)}
                            <small>{last.by}</small>
                          </span>
                        </td>
                        <td data-label="Destek türü">{CHANNELS[last.channel]}</td>
                        <td data-label="Son not" className="contact-note">{last.note}</td>
                        <td data-label="Görüşme sayısı">{s.contacts.length}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            )}
          </Card>
        )
      }}
    </Loaded>
  )
}
