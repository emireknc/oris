import { useEffect, useState } from 'react'
import { api, useApi, type Box, type Course, type Overview, type Status } from '../api'
import { Card, Loaded } from '../ui'

const READ: Record<Box['status'], string> = { signed: 'İmza var', empty: 'Boş', uncertain: 'Emin değil' }
const FROM_BOX: Record<Box['status'], Status | ''> = { signed: 'present', empty: 'absent', uncertain: '' }

// On a phone, `capture` opens the back camera directly. Computers ignore it, so the camera button is hidden there.
function PhotoButton(props: { label: string; camera?: boolean; disabled: boolean; onFile: (file: File) => void }) {
  return (
    <label className={props.camera ? 'button primary camera' : 'button'} aria-disabled={props.disabled}>
      {props.label}
      <input
        type="file"
        accept="image/jpeg,image/png"
        capture={props.camera ? 'environment' : undefined}
        disabled={props.disabled}
        onChange={(e) => {
          const file = e.target.files?.[0]
          e.target.value = ''
          if (file) props.onFile(file)
        }}
      />
    </label>
  )
}

export function Scan({ course, week }: { course: Course; week: number }) {
  const overview = useApi<Overview>(`/courses/${course.id}/overview?week=${week}`)
  const [preview, setPreview] = useState('')
  const [boxes, setBoxes] = useState<Box[]>()
  const [choice, setChoice] = useState<Record<number, Status | ''>>({})
  const [message, setMessage] = useState<{ text: string; ok: boolean }>()
  const [busy, setBusy] = useState(false)

  useEffect(() => () => URL.revokeObjectURL(preview), [preview])

  async function upload(file: File) {
    setBusy(true)
    setBoxes(undefined)
    setMessage(undefined)
    setPreview(URL.createObjectURL(file))
    const body = new FormData()
    body.append('file', file)
    try {
      const result = await api<{ boxes: Box[] }>(`/courses/${course.id}/scan?week=${week}`, { method: 'POST', body })
      setBoxes(result.boxes)
      setChoice(Object.fromEntries(result.boxes.map((b) => [b.enrollment_id, FROM_BOX[b.status]])))
    } catch (e) {
      setMessage({ text: (e as Error).message, ok: false })
    }
    setBusy(false)
  }

  async function save() {
    setBusy(true)
    try {
      const entries = boxes!.map((b) => ({ enrollment_id: b.enrollment_id, status: choice[b.enrollment_id] }))
      await api(`/courses/${course.id}/attendance?week=${week}`, { method: 'PUT', json: { recorded_by: 'scanner', entries } })
      setMessage({ text: `${week}. hafta yoklaması kaydedildi ve risk düzeyleri güncellendi.`, ok: true })
      setBoxes(undefined)
      setPreview('')
      overview.reload()
    } catch (e) {
      setMessage({ text: (e as Error).message, ok: false })
    }
    setBusy(false)
  }

  const open = boxes?.filter((b) => !choice[b.enrollment_id]).length ?? 0
  const count = (status: Status) => Object.values(choice).filter((s) => s === status).length
  // Uncertain boxes come first, because they need a decision.
  const ordered = boxes && [...boxes].sort((a, b) => Number(b.status === 'uncertain') - Number(a.status === 'uncertain'))

  return (
    <>
      <div className="columns">
        <Card title="1. Listeyi yazdırın" note={`${week}. hafta için. Her öğrenci kendi kutusunu imzalar.`}>
          <a className="button" href={`/api/courses/${course.id}/roster.pdf?week=${week}`} download>
            Yoklama listesini indir (PDF)
          </a>
        </Card>
        <Card title="2. Fotoğrafı yükleyin" note="JPEG veya PNG, en fazla 10 MB. Dört köşe işareti de görünmelidir. Görüntü saklanmaz.">
          <Loaded state={overview}>
            {(data) => (
              <>
                {data.attendance_recorded && <p className="warning">Bu haftanın yoklaması kayıtlı. Kaydederseniz üzerine yazılır.</p>}
                <div className="uploads">
                  <PhotoButton label="Fotoğraf çek" camera disabled={busy} onFile={upload} />
                  <PhotoButton label="Galeriden veya dosyadan seç" disabled={busy} onFile={upload} />
                </div>
              </>
            )}
          </Loaded>
        </Card>
      </div>
      {busy && !boxes && (
        <div className="card message" role="status">
          Görüntü okunuyor…
        </div>
      )}
      {message && (
        <p className={message.ok ? 'success' : 'error'} role={message.ok ? 'status' : 'alert'}>
          {message.text}
        </p>
      )}
      {ordered && (
        <Card
          title="3. Kontrol edin ve kaydedin"
          note="Sistem yalnızca kutuda iz olup olmadığına bakar; imzanın kime ait olduğunu bilmez. Onaylamadan hiçbir şey kaydedilmez."
        >
          <div className="review">
            <img src={preview} alt="Yüklenen yoklama kâğıdı" />
            <div>
              <div className="savebar">
                <span>
                  Katıldı: <b>{count('present')}</b> · Katılmadı: <b>{count('absent')}</b> · Mazeretli: <b>{count('excused')}</b>
                  {open > 0 && (
                    <>
                      {' '}
                      · Karar bekleyen: <b>{open}</b>
                    </>
                  )}
                </span>
                <button className="primary" disabled={busy || open > 0} onClick={save}>
                  {open > 0 ? `Önce ${open} kutuya karar verin` : 'Onayla ve kaydet'}
                </button>
              </div>
              <table>
                <thead>
                  <tr>
                    <th>Sıra</th>
                    <th>Öğrenci</th>
                    <th>Okunan</th>
                    <th>Yoklama</th>
                  </tr>
                </thead>
                <tbody>
                  {ordered.map((b) => (
                    <tr key={b.enrollment_id} className={b.status === 'uncertain' ? 'uncertain' : undefined}>
                      <td>{b.number}</td>
                      <td>{b.pseudonym}</td>
                      <td>
                        {b.status === 'uncertain' ? '? ' : ''}
                        {READ[b.status]}
                        {b.crop && <img className="crop" src={b.crop} alt={`${b.pseudonym} kutusunun yakın görüntüsü`} />}
                      </td>
                      <td>
                        <select
                          aria-label={`${b.pseudonym} yoklama durumu`}
                          value={choice[b.enrollment_id]}
                          onChange={(e) => setChoice({ ...choice, [b.enrollment_id]: e.target.value as Status })}
                        >
                          <option value="" disabled>
                            Seçin…
                          </option>
                          <option value="present">Katıldı</option>
                          <option value="absent">Katılmadı</option>
                          <option value="excused">Mazeretli</option>
                        </select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </Card>
      )}
    </>
  )
}
