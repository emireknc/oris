import { useEffect, useState, type FormEvent } from 'react'
import { api, useApi } from '../api'
import { Card, Empty, Loaded } from '../ui'
import { Users } from './Users'

type Rule = { row_medium: number; row_high: number; rate_medium: number; rate_high: number; rate_min_weeks: number }
type Settings = { attendance_rule: Rule; retention_days: number; midterm_week: number }
type Entry = { id: number; at: string; user: string | null; action: string; target: string }

const ACTIONS: Record<string, string> = {
  login: 'Giriş yaptı',
  login_failed: 'Hatalı giriş denemesi',
  view_student_list: 'Öğrenci listesini görüntüledi',
  view_student: 'Öğrenci ayrıntısını görüntüledi',
  view_contacts: 'Görüşme listesini görüntüledi',
  view_referrals: 'Yönlendirme listesini görüntüledi',
  refer_student: 'Öğrenciyi hocaya yönlendirdi',
  close_referral: 'Yönlendirmeyi tamamladı',
  add_intervention: 'Görüşme kaydı ekledi',
  print_roster: 'Yoklama listesi indirdi',
  save_attendance: 'Yoklama kaydetti',
  change_settings: 'Ayarları değiştirdi',
  create_user: 'Hesap açtı',
  update_user: 'Hesabı düzenledi',
  reset_password: 'Yeni parola verdi',
  close_user: 'Hesabı kapattı',
  change_password: 'Kendi parolasını değiştirdi',
}
const FIELDS: { key: keyof Rule; label: string; scale?: number }[] = [
  { key: 'row_medium', label: '“İzlenmeli” için üst üste devamsızlık' },
  { key: 'row_high', label: '“Destek gerekebilir” için üst üste devamsızlık' },
  { key: 'rate_medium', label: '“İzlenmeli” için devamsızlık oranı (%)', scale: 100 },
  { key: 'rate_high', label: '“Destek gerekebilir” için devamsızlık oranı (%)', scale: 100 },
  { key: 'rate_min_weeks', label: 'Oranın hesaplanması için en az yoklama sayısı' },
]

export function Admin({ me }: { me: string }) {
  const settings = useApi<Settings>('/settings')
  const log = useApi<Entry[]>('/audit-log')
  return (
    <>
      <Users me={me} onChange={log.reload} />
      <Loaded state={settings}>{(data) => <Form initial={data} onSaved={log.reload} />}</Loaded>
      <Loaded state={log}>
        {(entries) => (
          <Card title="Denetim kaydı" note="Son 50 işlem. Kimin hangi öğrenci verisine baktığı burada görülür.">
            {entries.length === 0 ? (
              <Empty>Henüz kayıt yok.</Empty>
            ) : (
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Zaman</th>
                      <th>Kullanıcı</th>
                      <th>İşlem</th>
                      <th>Kayıt</th>
                    </tr>
                  </thead>
                  <tbody>
                    {entries.map((e) => (
                      <tr key={e.id}>
                        <td>{new Date(e.at).toLocaleString('tr-TR')}</td>
                        <td>{e.user ?? '–'}</td>
                        <td>{ACTIONS[e.action] ?? e.action}</td>
                        <td>
                          <code>{e.target}</code>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        )}
      </Loaded>
    </>
  )
}

function Form({ initial, onSaved }: { initial: Settings; onSaved: () => void }) {
  const [form, setForm] = useState(initial)
  const [message, setMessage] = useState<{ text: string; ok: boolean }>()
  useEffect(() => setForm(initial), [initial])

  async function submit(event: FormEvent) {
    event.preventDefault()
    try {
      await api('/settings', { method: 'PUT', json: form })
      setMessage({ text: 'Ayarlar kaydedildi ve risk düzeyleri güncellendi.', ok: true })
      onSaved()
    } catch (e) {
      setMessage({ text: `${(e as Error).message} “İzlenmeli” sınırları diğerinden büyük olamaz.`, ok: false })
    }
  }

  return (
    <Card title="Ayarlar" note="Varsayılan yoklama sınırları bir öneridir ve gerçek veride doğrulanmamıştır.">
      <form className="settings" onSubmit={submit}>
        {FIELDS.map(({ key, label, scale = 1 }) => (
          <label key={key}>
            {label}
            <input
              type="number"
              required
              min={1}
              max={scale === 100 ? 100 : 14}
              value={Math.round(form.attendance_rule[key] * scale) || ''}
              onChange={(e) =>
                setForm({ ...form, attendance_rule: { ...form.attendance_rule, [key]: Number(e.target.value) / scale } })
              }
            />
          </label>
        ))}
        <label>
          Vize haftası
          <input
            type="number"
            required
            min={1}
            max={13}
            value={form.midterm_week || ''}
            onChange={(e) => setForm({ ...form, midterm_week: Number(e.target.value) })}
          />
        </label>
        <label>
          Kayıtların saklanma süresi (gün)
          <input
            type="number"
            required
            min={30}
            max={3650}
            value={form.retention_days || ''}
            onChange={(e) => setForm({ ...form, retention_days: Number(e.target.value) })}
          />
        </label>
        <button className="primary">Kaydet</button>
      </form>
      {message && (
        <p className={message.ok ? 'success' : 'error'} role={message.ok ? 'status' : 'alert'}>
          {message.text}
        </p>
      )}
    </Card>
  )
}
