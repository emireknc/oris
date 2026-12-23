import { useState, type FormEvent } from 'react'
import { api, useApi, type Contact, type Detail, type Status } from '../api'
import { LineChart } from '../charts'
import { Card, Empty, LevelBadge, Loaded, decimal, levelLabel, longDate, percent } from '../ui'
import { Reasons } from './Students'

const CHANNELS: Record<string, string> = {
  meeting: 'Yüz yüze görüşme',
  email: 'E-posta',
  phone: 'Telefon',
  extra_lesson: 'Ek ders verildi',
  online_lesson: 'Canlı ders yapıldı',
  extra_work: 'Ek ödev verildi (puan dışı)',
  referral: 'Danışmana yönlendirildi',
  other: 'Diğer',
}
const ATTENDANCE: Record<Status, [string, string]> = {
  present: ['✓', 'Katıldı'],
  absent: ['✕', 'Katılmadı'],
  excused: ['M', 'Mazeretli'],
}
const DAY = 86_400_000

const isoDay = (date: Date) => new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 10)

function weekOf(date: string, start: string | null) {
  return start ? Math.floor((Date.parse(date) - Date.parse(start)) / DAY / 7) + 1 : 0
}

function timing(days: number | null) {
  if (days === null) return '–'
  return days === 0 ? 'Son gün' : days > 0 ? `${days} gün erken` : `${-days} gün geç`
}

export function Student({ id, week }: { id: string; week: number }) {
  const state = useApi<Detail>(`/students/${id}?week=${week}`)
  return (
    <>
      <p>
        <a href="#/riskli">← Listeye dön</a>
      </p>
      <Loaded state={state}>
        {(data) => {
          const weeks = data.weeks.map((w) => w.week)
          const compare = (own: 'active_days' | 'clicks', average: 'class_active_days' | 'class_clicks') => [
            { name: data.pseudonym, color: 'var(--series-1)', values: data.weeks.map((w) => w[own]) },
            { name: 'Sınıf ortalaması', color: 'var(--series-2)', dashed: true, values: data.weeks.map((w) => w[average]) },
          ]
          const contacted = [...new Set(data.interventions.map((c) => weekOf(c.date, data.start_date)))]
          return (
            <>
              <Card title={`${data.pseudonym} · ${week}. hafta`}>
                {data.score ? (
                  <div className="summary">
                    <div>
                      <LevelBadge level={data.score.level} />
                      <p>
                        Model puanı: <b>{percent(data.score.probability)}</b>
                      </p>
                      <p>
                        Yoklama göstergesi:{' '}
                        <b>{data.score.attendance_level ? levelLabel(data.score.attendance_level) : 'Kayıt yok'}</b>
                      </p>
                    </div>
                    <div>
                      <h3>Öne çıkan işaretler</h3>
                      <Reasons student={data.score} />
                      {data.score.support && (
                        <p>
                          <b>Önerilen destek:</b>{' '}
                          {data.score.support === 'lesson' ? 'Konu eksiği için ek ders veya canlı ders' : 'Görüşme: ne zorlaştırıyor, birlikte bakın'}
                          . Karar sizindir.
                        </p>
                      )}
                      <p className="note">
                        Bunlar puanla birlikte görülen işaretlerdir, neden değildir. Yoklama göstergesi ayrı bir kuraldır ve
                        gerçek veride doğrulanmamıştır.
                      </p>
                    </div>
                  </div>
                ) : (
                  <Empty>Bu hafta için puan yok.</Empty>
                )}
              </Card>
              <Card title="Model puanının seyri" note="Görüşme yapılan haftalar çizgiyle işaretlenir. Sonraki değişim, görüşmenin sonucu olarak yorumlanamaz.">
                <LineChart
                  label="Haftalara göre model puanı"
                  weeks={weeks}
                  series={[{ name: 'Model puanı', color: 'var(--series-1)', values: data.weeks.map((w) => w.probability) }]}
                  max={1}
                  format={percent}
                  marked={contacted}
                  markedLabel="Görüşme"
                />
              </Card>
              <div className="columns">
                <Card title="Etkin gün sayısı">
                  <LineChart label="Haftalık etkin gün" weeks={weeks} series={compare('active_days', 'class_active_days')} max={8} format={(v) => decimal(v, 0)} />
                </Card>
                <Card title="Tıklama sayısı">
                  <LineChart label="Haftalık tıklama" weeks={weeks} series={compare('clicks', 'class_clicks')} format={(v) => decimal(v, 0)} />
                </Card>
              </div>
              <Card title="Yoklama" note="Alt satır, aynı hafta sınıfın katılım oranıdır.">
                <ol className="attendance">
                  {data.weeks.map((w) => {
                    const [sign, text] = w.attendance ? ATTENDANCE[w.attendance] : ['–', 'Kayıt yok']
                    return (
                      <li key={w.week} className={w.attendance ?? 'none'} title={`${w.week}. hafta: ${text}`}>
                        <small>{w.week}. hf</small>
                        <b aria-hidden="true">{sign}</b>
                        <span>{text}</span>
                        <small>{percent(w.class_attendance_rate)}</small>
                      </li>
                    )
                  })}
                </ol>
              </Card>
              <Card title="Teslimler ve vize">
                {data.submissions.length === 0 ? (
                  <Empty>Bu haftaya kadar süresi dolan teslim yok.</Empty>
                ) : (
                  <div className="scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>Çalışma</th>
                          <th>Son tarih</th>
                          <th>Durum</th>
                          <th>Zaman</th>
                          <th>Not</th>
                          <th>Sınıf ortalaması</th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.submissions.map((s) => (
                          <tr key={s.name}>
                            <td>{s.name}</td>
                            <td>{s.due_date ? longDate(s.due_date) : '–'}</td>
                            <td>{s.submitted ? (s.is_exam ? '✓ Sınava girdi' : '✓ Teslim edildi') : s.is_exam ? '✕ Sınava girmedi' : '✕ Eksik'}</td>
                            <td>{s.is_exam ? '–' : timing(s.days_early)}</td>
                            <td>{s.score === null ? (s.submitted ? 'Açıklanmadı' : '–') : `${s.score}/100`}</td>
                            <td>{decimal(s.class_average, 1)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Card>
              <Contacts id={id} start={data.start_date} week={week} contacts={data.interventions} onSaved={state.reload} />
            </>
          )
        }}
      </Loaded>
    </>
  )
}

function Contacts(props: { id: string; start: string | null; week: number; contacts: Contact[]; onSaved: () => void }) {
  const today = isoDay(new Date())
  const weekEnd = props.start ? isoDay(new Date(Date.parse(props.start) + (7 * props.week - 1) * DAY)) : today
  const [form, setForm] = useState({ contacted_on: weekEnd < today ? weekEnd : today, channel: 'meeting', note: '' })
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    setError('')
    try {
      await api(`/students/${props.id}/interventions`, { method: 'POST', json: form })
      setForm({ ...form, note: '' })
      props.onSaved()
    } catch (e) {
      setError((e as Error).message)
    }
    setSaving(false)
  }

  return (
    <Card title="Görüşme ve destek kaydı" note="Yalnızca destek için gerekli bilgiyi yazın. Sağlık gibi özel bilgileri kaydetmeyin.">
      <form className="filters" onSubmit={submit}>
        <label>
          Tarih
          <input
            type="date"
            required
            min={props.start ?? undefined}
            max={today}
            value={form.contacted_on}
            onChange={(e) => setForm({ ...form, contacted_on: e.target.value })}
          />
        </label>
        <label>
          Destek türü
          <select value={form.channel} onChange={(e) => setForm({ ...form, channel: e.target.value })}>
            {Object.entries(CHANNELS).map(([value, text]) => (
              <option key={value} value={value}>
                {text}
              </option>
            ))}
          </select>
        </label>
        <label className="grow">
          Not
          <textarea required maxLength={1000} rows={2} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
        </label>
        <button className="primary" disabled={saving || !form.note.trim()}>
          {saving ? 'Kaydediliyor…' : 'Kaydet'}
        </button>
      </form>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {props.contacts.length === 0 ? (
        <Empty>Henüz görüşme kaydı yok.</Empty>
      ) : (
        <ul className="contacts">
          {props.contacts.map((c) => (
            <li key={c.id}>
              <b>{longDate(c.date)}</b> · {CHANNELS[c.channel]} · {c.by}
              <p>{c.note}</p>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
