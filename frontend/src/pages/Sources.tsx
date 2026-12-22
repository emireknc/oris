import { useApi } from '../api'
import { Card, Loaded, whole } from '../ui'

const FIELDS = ['Yoklama', 'Sistem etkinliği', 'Teslimler', 'Notlar', 'Dönem sonu sonucu']
const SOURCES = [
  {
    key: 'oulad',
    name: 'OULAD',
    kind: 'Gerçek veri',
    has: [false, true, true, true, true],
    text: 'Open University’nin 2013–2014 uzaktan eğitim verisi. Modeli eğitmek ve değerlendirmek için kullanılır. Kaynak: Kuzilek, Hlosta, Zdrahal (2017), Scientific Data 4:170171, CC BY 4.0.',
  },
  {
    key: 'simulated',
    name: 'Örnek sınıf',
    kind: 'Simüle veri',
    has: [true, true, true, true, false],
    text: 'Bilgisayarda üretilen 60 kurgusal öğrenci. Yalnızca demo içindir; hiçbir başarı ölçümünde kullanılmaz.',
  },
  {
    key: 'csv',
    name: 'CSV dosyaları',
    kind: 'Kullanıcının verisi',
    has: [true, true, true, true, true],
    text: 'Bir dersin verisi, belirli biçimdeki CSV dosyalarından içe aktarılabilir.',
  },
  {
    key: 'university',
    name: 'Üniversite sistemi',
    kind: 'Planlanan',
    has: [true, true, true, true, true],
    text: 'Henüz yok. Hiçbir üniversite sistemine bağlanılmaz. Gerçek bir bağlantı için kurum izni ve KVKK açısından hukuki inceleme gerekir.',
  },
]

export function Sources() {
  const state = useApi<Record<string, { courses: number; enrollments: number }>>('/data-sources')
  return (
    <Loaded state={state}>
      {(counts) => (
        <div className="columns">
          {SOURCES.map((s) => (
            <Card key={s.key} title={s.name}>
              <p>
                <span className="tag">{s.kind}</span>
              </p>
              <p>{s.text}</p>
              <ul className="provides">
                {FIELDS.map((field, i) => (
                  <li key={field}>
                    {s.has[i] ? '✓' : '✕'} {field}
                    {!s.has[i] && ' yok'}
                  </li>
                ))}
              </ul>
              <p className="muted">
                {counts[s.key]
                  ? `Yüklü: ${whole(counts[s.key].courses)} ders dönemi, ${whole(counts[s.key].enrollments)} öğrenci kaydı`
                  : 'Yüklü veri yok'}
              </p>
            </Card>
          ))}
        </div>
      )}
    </Loaded>
  )
}
