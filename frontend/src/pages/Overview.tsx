import { useApi, type Course, type Overview as Data } from '../api'
import { LevelBars, LineChart } from '../charts'
import { Card, LEVELS, LevelIcon, Loaded, decimal, percent } from '../ui'

export function Overview({ course, week, studentsPage }: { course: Course; week: number; studentsPage: string }) {
  const state = useApi<Data>(`/courses/${course.id}/overview?week=${week}`)
  return (
    <Loaded state={state}>
      {(data) => {
        const now = data.weeks[data.weeks.length - 1]
        const before = data.weeks[data.weeks.length - 2]
        const attention = data.levels.high + data.levels.medium
        const earlier = before?.levels && before.levels.high + before.levels.medium
        const difference = earlier ? attention - earlier : null
        return (
          <>
            <div className="tiles">
              {LEVELS.map((l) => (
                <a key={l.id} className="tile" href={`#/${studentsPage}`}>
                  <span className="tile-label">
                    <LevelIcon level={l.id} /> {l.label}
                  </span>
                  <strong>{data.levels[l.id]}</strong>
                  <span>{data.students} öğrenci içinde</span>
                </a>
              ))}
              <div className="tile">
                <span className="tile-label">Bu haftaki katılım</span>
                <strong>{percent(now.attendance_rate)}</strong>
                <span>{data.attendance_recorded ? 'Alınan yoklamaya göre' : 'Yoklama henüz girilmedi'}</span>
              </div>
              <div className="tile">
                <span className="tile-label">Öğrenci başına etkin gün</span>
                <strong>{decimal(now.active_days, 1)}</strong>
                <span>Bu hafta, 7 gün içinde</span>
              </div>
            </div>
            <Card
              title="Haftalık risk dağılımı"
              note={
                difference === null
                  ? 'Model en az 3 haftalık veriyle puan verir.'
                  : difference === 0
                    ? 'İlgi gerektirebilecek öğrenci sayısı geçen haftayla aynı.'
                    : `İlgi gerektirebilecek öğrenci sayısı geçen haftaya göre ${Math.abs(difference)} kişi ${difference > 0 ? 'arttı' : 'azaldı'}.`
              }
            >
              <LevelBars weeks={data.weeks.flatMap((w) => (w.levels ? [{ week: w.week, levels: w.levels }] : []))} />
            </Card>
            <div className="columns">
              <Card title="Derse katılım" note="Mazeretli öğrenciler orana katılmaz.">
                <LineChart
                  label="Haftalara göre derse katılım oranı"
                  weeks={data.weeks.map((w) => w.week)}
                  series={[{ name: 'Katılım', color: 'var(--series-1)', values: data.weeks.map((w) => w.attendance_rate) }]}
                  max={1}
                  format={percent}
                />
              </Card>
              <Card title="Sistemde etkin gün" note="Öğrenci başına haftalık ortalama.">
                <LineChart
                  label="Haftalara göre öğrenci başına etkin gün"
                  weeks={data.weeks.map((w) => w.week)}
                  series={[{ name: 'Etkin gün', color: 'var(--series-1)', values: data.weeks.map((w) => w.active_days) }]}
                  format={(v) => decimal(v, 1)}
                />
              </Card>
            </div>
          </>
        )
      }}
    </Loaded>
  )
}
