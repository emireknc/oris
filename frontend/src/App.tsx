import { useEffect, useState, type FormEvent } from 'react'
import { api, ROLES, useApi, type Course, type Overview as OverviewData, type User } from './api'
import { Admin } from './pages/Admin'
import { Contacts } from './pages/Contacts'
import { Model } from './pages/Model'
import { MyAccount } from './pages/MyAccount'
import { Overview } from './pages/Overview'
import { Referrals } from './pages/Referrals'
import { Scan } from './pages/Scan'
import { Sources } from './pages/Sources'
import { Student } from './pages/Student'
import { Students } from './pages/Students'
import { Empty, Loaded, longDate } from './ui'

type Role = User['role']
const PAGES: { path: string; title: string; roles: Role[] }[] = [
  { path: 'genel', title: 'Genel Bakış', roles: ['lecturer', 'advisor'] },
  { path: 'riskli', title: 'Riskli Öğrenciler', roles: ['advisor'] },
  { path: 'yonlendirilen', title: 'Yönlendirilen Öğrenciler', roles: ['lecturer', 'advisor'] },
  { path: 'gorusmeler', title: 'Görüşülen Öğrenciler', roles: ['lecturer', 'advisor'] },
  { path: 'yoklama', title: 'Yoklama Okut', roles: ['lecturer'] },
  { path: 'yonetim', title: 'Yönetim', roles: ['admin'] },
  { path: 'model', title: 'Model Performansı', roles: ['admin'] },
  { path: 'kaynaklar', title: 'Veri Kaynakları', roles: ['admin'] },
  { path: 'hesabim', title: 'Hesabım', roles: ['lecturer', 'advisor', 'admin'] },
]

function useRoute() {
  const read = () => location.hash.replace(/^#\/?/, '').split('/')
  const [route, setRoute] = useState(read)
  useEffect(() => {
    const update = () => {
      setRoute(read())
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])
  return route
}

export function App() {
  const [user, setUser] = useState<User | null>()
  useEffect(() => {
    const signedOut = () => setUser(null)
    window.addEventListener('signed-out', signedOut)
    api<User>('/me').then(setUser, () => setUser(null))
    return () => window.removeEventListener('signed-out', signedOut)
  }, [])
  if (user === undefined) return <p className="message">Yükleniyor…</p>
  return user ? <Shell user={user} /> : <Login onLogin={setUser} />
}

function Login({ onLogin }: { onLogin: (user: User) => void }) {
  const [form, setForm] = useState({ username: '', password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    try {
      onLogin(await api<User>('/login', { method: 'POST', json: form }))
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }
  return (
    <main className="login">
      <form className="card" onSubmit={submit}>
        <h1>ÖRİS</h1>
        <p><b>Öğrenci Risk İzleme Sistemi</b></p>
        <p className="note">Kimin desteğe ihtiyacı olabileceğini erkenden görün.</p>
        <label>
          Kullanıcı adı
          <input required autoFocus autoComplete="username" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} />
        </label>
        <label>
          Parola
          <input
            type="password"
            required
            autoComplete="current-password"
            value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })}
          />
        </label>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button className="primary" disabled={busy}>
          {busy ? 'Giriş yapılıyor…' : 'Giriş yap'}
        </button>
      </form>
    </main>
  )
}

function LayersIcon() {
  return (
    <svg className="nav-icon" width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M12 2 2 7l10 5 10-5z" />
      <path d="m4.5 10.6-2.5 1.3 10 5 10-5-2.5-1.3L12 14.4z" opacity=".65" />
      <path d="m4.5 15.5-2.5 1.3 10 5 10-5-2.5-1.3-7.5 3.8z" opacity=".4" />
    </svg>
  )
}

function Shell({ user }: { user: User }) {
  const [path, id] = useRoute()
  const pages = PAGES.filter((p) => p.roles.includes(user.role))
  const active = path === 'ogrenci' ? (user.role === 'lecturer' ? 'yonlendirilen' : 'riskli') : path
  const page = pages.find((p) => p.path === active) ?? pages[0]
  async function logout() {
    await api('/logout', { method: 'POST' }).catch(() => null)
    location.hash = ''
    window.dispatchEvent(new Event('signed-out'))
  }
  const needsCourse = ['genel', 'riskli', 'yonlendirilen', 'gorusmeler', 'yoklama'].includes(page.path)
  return (
    <div className="shell">
      <header className="topbar">
        <strong className="brand">ÖRİS</strong>
        <div className="account">
          <span>
            {user.username}
            <small>{ROLES[user.role]}</small>
          </span>
          <button onClick={logout}>Çıkış</button>
        </div>
      </header>
      <nav aria-label="Sayfalar">
        {pages.map((p) => (
          <a key={p.path} href={`#/${p.path}`} aria-current={p === page ? 'page' : undefined}>
            <LayersIcon />
            {p.title}
          </a>
        ))}
      </nav>
      <main>
        <h1>{path === 'ogrenci' ? 'Öğrenci Detayı' : page.title}</h1>
        {needsCourse ? (
          <CoursePages user={user} page={path === 'ogrenci' && id ? 'ogrenci' : page.path} id={id} />
        ) : page.path === 'model' ? (
          <Model />
        ) : page.path === 'kaynaklar' ? (
          <Sources />
        ) : page.path === 'hesabim' ? (
          <MyAccount user={user} />
        ) : (
          <Admin me={user.username} />
        )}
      </main>
    </div>
  )
}

function CoursePages({ user, page, id }: { user: User; page: string; id?: string }) {
  const state = useApi<Course[]>('/courses')
  const [courseId, setCourseId] = useState<number>()
  return (
    <Loaded state={state}>
      {(courses) => {
        const course = courses.find((c) => c.id === courseId) ?? courses[0]
        if (!course) return <Empty>Size atanmış ders yok.</Empty>
        return <CourseView key={course.id} courses={courses} course={course} onCourse={setCourseId} user={user} page={page} id={id} />
      }}
    </Loaded>
  )
}

function CourseView(props: { courses: Course[]; course: Course; onCourse: (id: number) => void; user: User; page: string; id?: string }) {
  const { courses, course, page, id } = props
  const [week, setWeek] = useState(() => {
    const saved = Number(sessionStorage.getItem('week'))
    return saved >= course.first_week && saved <= course.last_week ? saved : course.last_week
  })
  const [playing, setPlaying] = useState(false)
  const overview = useApi<OverviewData>(`/courses/${course.id}/overview?week=${week}`)
  useEffect(() => sessionStorage.setItem('week', String(week)), [week])
  useEffect(() => {
    if (!playing) return
    if (week >= course.last_week) return setPlaying(false)
    const timer = setTimeout(() => setWeek(week + 1), 1800)
    return () => clearTimeout(timer)
  }, [playing, week, course.last_week])

  function play() {
    if (!playing && week >= course.last_week) setWeek(course.first_week)
    setPlaying(!playing)
  }
  const move = (next: number) => {
    setPlaying(false)
    setWeek(next)
  }
  return (
    <>
      <div className="toolbar">
        {courses.length > 1 ? (
          <select aria-label="Ders" value={course.id} onChange={(e) => props.onCourse(Number(e.target.value))}>
            {courses.map((c) => (
              <option key={c.id} value={c.id}>
                {c.code} · {c.title}
              </option>
            ))}
          </select>
        ) : (
          <b>
            {course.code} · {course.title}
          </b>
        )}
        <div className="weeks">
          <button aria-label="Önceki hafta" disabled={week <= course.first_week} onClick={() => move(week - 1)}>
            ◀
          </button>
          <input
            type="range"
            aria-label="Hafta"
            aria-valuetext={`${week}. hafta`}
            min={course.first_week}
            max={course.last_week}
            value={week}
            onChange={(e) => move(Number(e.target.value))}
          />
          <button aria-label="Sonraki hafta" disabled={week >= course.last_week} onClick={() => move(week + 1)}>
            ▶
          </button>
          <output>
            <b>{week}. hafta</b>
            <small>{overview.data?.week === week && overview.data.week_end ? `${longDate(overview.data.week_end)} sonu` : ' '}</small>
            <small>{course.week_notes[week] ?? ' '}</small>
          </output>
          {page !== 'yoklama' && <button onClick={play}>{playing ? 'Durdur' : 'Dönemi oynat'}</button>}
        </div>
      </div>
      {course.source === 'simulated' && (
        <p className="banner">
          <b>Simüle veri.</b> Bu sınıftaki öğrenciler ve kayıtlar kurgusaldır.
        </p>
      )}
      {page === 'genel' && <Overview course={course} week={week} studentsPage={props.user.role === 'lecturer' ? 'yonlendirilen' : 'riskli'} />}
      {page === 'riskli' && <Students course={course} week={week} />}
      {page === 'gorusmeler' && <Contacts course={course} week={week} me={props.user.username} />}
      {page === 'yonlendirilen' && <Referrals course={course} week={week} role={props.user.role} />}
      {page === 'ogrenci' && <Student key={id} id={id!} week={week} role={props.user.role} />}
      {page === 'yoklama' && <Scan key={week} course={course} week={week} />}
    </>
  )
}
