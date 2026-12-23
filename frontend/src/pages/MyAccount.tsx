import { useState, type FormEvent } from 'react'
import { api, ROLES, type User } from '../api'
import { Card } from '../ui'

const EMPTY = { current: '', new: '', again: '' }

export function MyAccount({ user }: { user: User }) {
  const [form, setForm] = useState(EMPTY)
  const [message, setMessage] = useState<{ text: string; ok: boolean }>()
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (form.new !== form.again) return setMessage({ text: 'Yeni parolalar aynı değil.', ok: false })
    setBusy(true)
    try {
      await api('/me/password', { method: 'POST', json: { current: form.current, new: form.new } })
      setForm(EMPTY)
      setMessage({ text: 'Parolanız değişti. Diğer cihazlardaki oturumlarınız kapatıldı.', ok: true })
    } catch (e) {
      setMessage({ text: (e as Error).message, ok: false })
    }
    setBusy(false)
  }
  const field = (key: keyof typeof EMPTY, label: string, autoComplete: string, minLength?: number) => (
    <label>
      {label}
      <input
        type="password"
        required
        minLength={minLength}
        autoComplete={autoComplete}
        value={form[key]}
        onChange={(e) => setForm({ ...form, [key]: e.target.value })}
      />
    </label>
  )
  return (
    <Card title="Parola değiştir" note={`${user.username} · ${ROLES[user.role]}. Yeni parola en az 10 karakter olmalıdır.`}>
      <form onSubmit={submit}>
        <div className="settings">
          {field('current', 'Şimdiki parola', 'current-password')}
          {field('new', 'Yeni parola', 'new-password', 10)}
          {field('again', 'Yeni parola (tekrar)', 'new-password', 10)}
        </div>
        {message && (
          <p className={message.ok ? 'success' : 'error'} role={message.ok ? 'status' : 'alert'}>
            {message.text}
          </p>
        )}
        <button className="primary" disabled={busy}>
          Parolayı değiştir
        </button>
      </form>
    </Card>
  )
}
