import { useState, type FormEvent } from 'react'
import { api, ROLES, useApi, type User } from '../api'
import { Card, Loaded } from '../ui'

type Account = User & { id: number; active: boolean; course_ids: number[] }
type CourseOption = { id: number; code: string; term: string; title: string }
type Data = { users: Account[]; courses: CourseOption[] }
type Issued = { username: string; password: string }
type Draft = { id?: number; username: string; role: User['role']; course_ids: number[] }

const EMPTY: Draft = { username: '', role: 'lecturer', course_ids: [] }

export function Users({ me, onChange }: { me: string; onChange: () => void }) {
  const state = useApi<Data>('/users')
  const [draft, setDraft] = useState<Draft>()
  const [issued, setIssued] = useState<Issued>()
  const [message, setMessage] = useState<{ text: string; ok: boolean }>()
  const [busy, setBusy] = useState(false)

  /** Runs one change, then refreshes the list and the audit log. */
  async function run(change: () => Promise<Issued | null>, done: string) {
    setBusy(true)
    setIssued(undefined)
    setMessage(undefined)
    try {
      const answer = await change()
      if (answer) setIssued(answer)
      setMessage({ text: done, ok: true })
      setDraft(undefined)
      state.reload()
      onChange()
    } catch (e) {
      setMessage({ text: (e as Error).message, ok: false })
    }
    setBusy(false)
  }

  function save(event: FormEvent) {
    event.preventDefault()
    const { id, username, role, course_ids } = draft!
    if (id) run(() => api(`/users/${id}`, { method: 'PUT', json: { role, course_ids } }), `${username} güncellendi.`)
    else run(() => api('/users', { method: 'POST', json: { username, role, course_ids } }), `${username} hesabı açıldı.`)
  }
  function newPassword(user: Account) {
    if (confirm(`${user.username} için yeni parola oluşturulsun mu? Eski parola geçersiz olur.`))
      run(() => api(`/users/${user.id}/password`, { method: 'POST' }), `${user.username} için yeni parola oluşturuldu.`)
  }
  function close(user: Account) {
    if (confirm(`${user.username} hesabı kapatılsın mı? Yeni parola verilene kadar giriş yapamaz.`))
      run(() => api(`/users/${user.id}/close`, { method: 'POST' }), `${user.username} hesabı kapatıldı.`)
  }

  return (
    <Loaded state={state}>
      {({ users, courses }) => (
        <Card title="Kullanıcılar" note="Kayıt ekranı yoktur; hesapları yönetici açar. Herkes yalnızca kendisine atanan dersleri görür.">
          {message && (
            <p className={message.ok ? 'success' : 'error'} role={message.ok ? 'status' : 'alert'}>
              {message.text}
            </p>
          )}
          {issued && (
            <p className="warning" role="status">
              <b>{issued.username}</b> için geçici parola: <code className="password">{issued.password}</code>
              <br />
              Bu parola bir daha gösterilmez. Kullanıcı, girişten sonra “Hesabım” sayfasından değiştirebilir.
            </p>
          )}
          {draft ? (
            <AccountForm draft={draft} courses={courses} busy={busy} onChange={setDraft} onSubmit={save} onCancel={() => setDraft(undefined)} />
          ) : (
            <p>
              <button className="primary" onClick={() => setDraft(EMPTY)}>
                Yeni kullanıcı
              </button>
            </p>
          )}
          <div className="scroll">
            <table className="stack">
              <thead>
                <tr>
                  <th>Kullanıcı</th>
                  <th>Rol</th>
                  <th>Dersler</th>
                  <th>Durum</th>
                  <th>İşlemler</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id}>
                    <td data-label="Kullanıcı">
                      <b>{u.username}</b>
                    </td>
                    <td data-label="Rol">{ROLES[u.role]}</td>
                    <td data-label="Dersler">
                      {courses.filter((c) => u.course_ids.includes(c.id)).map((c) => c.code).join(', ') || '–'}
                    </td>
                    <td data-label="Durum">{u.active ? 'Açık' : 'Kapalı'}</td>
                    <td data-label="İşlemler">
                      {u.username === me ? (
                        <span className="muted">Sizin hesabınız</span>
                      ) : (
                        <div className="actions">
                          <button disabled={busy} onClick={() => setDraft(u)}>Düzenle</button>
                          <button disabled={busy} onClick={() => newPassword(u)}>{u.active ? 'Yeni parola' : 'Yeniden aç'}</button>
                          {u.active && <button disabled={busy} onClick={() => close(u)}>Kapat</button>}
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </Loaded>
  )
}

function AccountForm(props: {
  draft: Draft
  courses: CourseOption[]
  busy: boolean
  onChange: (draft: Draft) => void
  onSubmit: (event: FormEvent) => void
  onCancel: () => void
}) {
  const { draft, courses, onChange } = props
  const toggle = (id: number) =>
    onChange({
      ...draft,
      course_ids: draft.course_ids.includes(id) ? draft.course_ids.filter((c) => c !== id) : [...draft.course_ids, id],
    })
  return (
    <form className="account-form" onSubmit={props.onSubmit}>
      <h3>{draft.id ? `${draft.username} hesabını düzenle` : 'Yeni kullanıcı'}</h3>
      <div className="settings">
        {!draft.id && (
          <label>
            Kullanıcı adı
            <input
              required
              autoFocus
              autoComplete="off"
              pattern="[a-z0-9._\-]{3,50}"
              title="3–50 karakter: küçük harf (Türkçe karaktersiz), rakam, nokta, tire"
              placeholder="ayse.yilmaz"
              value={draft.username}
              onChange={(e) => onChange({ ...draft, username: e.target.value })}
            />
          </label>
        )}
        <label>
          Rol
          <select value={draft.role} onChange={(e) => onChange({ ...draft, role: e.target.value as Draft['role'] })}>
            {Object.entries(ROLES).map(([role, title]) => (
              <option key={role} value={role}>
                {title}
              </option>
            ))}
          </select>
        </label>
      </div>
      {draft.role === 'admin' ? (
        <p className="note">Yöneticiler öğrenci verisi görmez, bu yüzden ders atanmaz.</p>
      ) : (
        <fieldset>
          <legend>Görebileceği dersler</legend>
          {courses.length === 0 && <p className="note">Yüklü ders yok.</p>}
          {courses.map((c) => (
            <label key={c.id} className="check">
              <input type="checkbox" checked={draft.course_ids.includes(c.id)} onChange={() => toggle(c.id)} />
              {c.code} · {c.title} ({c.term})
            </label>
          ))}
        </fieldset>
      )}
      <div className="actions">
        <button className="primary" disabled={props.busy}>
          {draft.id ? 'Kaydet' : 'Hesabı aç'}
        </button>
        <button type="button" onClick={props.onCancel}>
          Vazgeç
        </button>
      </div>
    </form>
  )
}
