import { useState } from 'react'
import { useApi } from '../api'
import { LineChart } from '../charts'
import { Card, Empty, Loaded, decimal, percent, whole } from '../ui'

type Flag = {
  precision: number
  recall: number
  f1: number
  confusion: { tn: number; fp: number; fn: number; tp: number }
}
type Metrics = Flag & {
  pr_auc: number
  roc_auc: number
  brier: number
  calibration_error: number
  calibration: { from: number; students: number; predicted: number; observed: number }[]
  top_10_percent: { students: number; precision: number; recall: number; best_possible_recall: number }
}
type Group = Record<
  string,
  { students: number; at_risk_share: number; false_alarm_rate: number; missed_rate: number; roc_auc: number }
>
type Week = {
  test_students: number
  test_at_risk_share: number
  models: Record<string, Metrics>
  rule_no_activity_2_weeks: Flag
  by_module: Record<string, Group>
  fairness: Record<string, Record<string, Group>>
}
type Report = {
  model: { chosen_model: string; report_weeks: number[]; weeks: Record<string, Week> } | null
  scanner: {
    conditions: Record<string, { boxes: number; uncertain_share: number; accuracy_of_decided: number; wrong_signed: number; wrong_empty: number }>
  } | null
  contacts: {
    failures_without_contact: number
    assumptions: { classes: number; students_per_class: number; most_conversations_per_class: number; pass_grade: number }
    methods: Record<string, Record<string, Contacts>>
  } | null
}
type Contacts = { talked_to: number; talked_to_who_would_fail: number; of_these_listened: number; of_these_passed: number }

const METHODS: Record<string, string> = {
  random: 'Rastgele seçim',
  inactive_rule: 'Basit kural: 2 haftadır etkinlik yok',
  after_midterm: 'Vize sonucunu bekleyip en düşük notlular',
  oris: 'ÖRİS listesi',
  random_matched: 'Rastgele seçim + nedene göre ek ders',
  oris_matched: 'ÖRİS listesi + nedene göre ek ders',
}
const MODELS: Record<string, string> = {
  logistic_regression: 'Lojistik regresyon',
  gradient_boosting: 'Gradient boosting',
}
const GROUPS: Record<string, string> = { gender: 'Cinsiyet', age_band: 'Yaş', disability: 'Engellilik' }
const VALUES: Record<string, string> = { F: 'Kadın', M: 'Erkek', yes: 'Var', no: 'Yok', '55<=': '55 ve üzeri' }
// The dataset calls its courses AAA to GGG, which looks like letter grades.
const COURSES: Record<string, string> = Object.fromEntries([...'ABCDEFG'].map((c, i) => [c.repeat(3), `Ders ${i + 1}`]))
const CONDITIONS: Record<string, string> = {
  flat: 'Düz tarama',
  rotation: 'Dönük',
  perspective: 'Eğik açı',
  shadow: 'Gölgeli',
  noise: 'Gürültülü',
  blur: 'Bulanık',
  combined: 'Hepsi birlikte',
  small_signatures: 'Çok küçük imzalar',
  stray_marks: 'Boş kutularda kalem kaçığı',
}

function GroupTable({ head, groups }: { head: string; groups: [string, Group][] }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th>{head}</th>
            <th>Öğrenci</th>
            <th>Riskli payı</th>
            <th>Yanlış alarm</th>
            <th>Kaçırılan</th>
          </tr>
        </thead>
        <tbody>
          {groups.flatMap(([title, group]) =>
            Object.entries(group).map(([name, g]) => (
              <tr key={title + name}>
                <td>
                  {title && `${title}: `}
                  {VALUES[name] ?? COURSES[name] ?? name}
                </td>
                <td>{whole(g.students)}</td>
                <td>{percent(g.at_risk_share)}</td>
                <td>{percent(g.false_alarm_rate)}</td>
                <td>{percent(g.missed_rate)}</td>
              </tr>
            )),
          )}
        </tbody>
      </table>
    </div>
  )
}

export function Model() {
  const state = useApi<Report>('/model-performance')
  const [week, setWeek] = useState(8)
  return (
    <Loaded state={state}>
      {({ model, scanner, contacts }) => (
        <>
          {model ? <ModelReport model={model} week={week} setWeek={setWeek} /> : <Empty>Model raporu bulunamadı.</Empty>}
          {contacts && <ContactReport report={contacts} />}
          {scanner && (
            <Card
              title="Yoklama tarayıcısı"
              note={
                <>
                  <span className="tag">Sentetik test</span> Bilgisayarda üretilen kâğıtlarla ölçüldü, gerçek fotoğraflarla değil.
                </>
              }
            >
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Koşul</th>
                      <th>Kutu</th>
                      <th>Doğru (karar verilenlerde)</th>
                      <th>Emin değil</th>
                      <th>Yanlış</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(scanner.conditions).map(([name, c]) => (
                      <tr key={name}>
                        <td>{CONDITIONS[name] ?? name}</td>
                        <td>{whole(c.boxes)}</td>
                        <td>%{decimal(c.accuracy_of_decided * 100, 1)}</td>
                        <td>%{decimal(c.uncertain_share * 100, 1)}</td>
                        <td>{c.wrong_signed + c.wrong_empty}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
        </>
      )}
    </Loaded>
  )
}

function ContactReport({ report }: { report: NonNullable<Report['contacts']> }) {
  const rates = Object.keys(Object.values(report.methods)[0])
  const [rate, setRate] = useState(rates[Math.floor(rates.length / 2)])
  const { classes, students_per_class, most_conversations_per_class, pass_grade } = report.assumptions
  return (
    <Card
      title="Hoca öğrencilerle görüşseydi?"
      note={
        <>
          <span className="tag">Simüle senaryo</span> {classes} hayali sınıf, {students_per_class} kişilik. Her yöntemde sınıf başına en çok{' '}
          {most_conversations_per_class} görüşme. Öğrencinin dinleyip dinlemediği ve bunun etkisi varsayımdır; görüşmenin işe yaradığını kanıtlamaz.
        </>
      }
    >
      <div className="tabs" role="group" aria-label="Hocayı dinleyen öğrenci oranı">
        {rates.map((r) => (
          <button key={r} aria-pressed={r === rate} onClick={() => setRate(r)}>
            {percent(Number(r))} dinlerse
          </button>
        ))}
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Yöntem (100 öğrencide)</th>
              <th>Görüşülen</th>
              <th>Görüşülmese kalacak olan</th>
              <th>Bunlardan dinleyen</th>
              <th>Bunlardan dersi geçen</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(report.methods).map(([name, byRate]) => (
              <tr key={name}>
                <td>{METHODS[name] ?? name}</td>
                <td>{decimal(byRate[rate].talked_to, 1)}</td>
                <td>{decimal(byRate[rate].talked_to_who_would_fail, 1)}</td>
                <td>{decimal(byRate[rate].of_these_listened, 1)}</td>
                <td>{decimal(byRate[rate].of_these_passed, 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        Hiç görüşme olmasa 100 öğrenciden {decimal(report.failures_without_contact, 1)} kişi kalırdı. Geçme notu sabit {pass_grade} kabul edildi, çan
        eğrisi uygulanmadı. Riskli öğrenciyi bulmak tek başına yetmez: konu eksiği olan öğrenciye görüşmeden farklı bir destek gerekir.
      </p>
    </Card>
  )
}

function ModelReport(props: { model: NonNullable<Report['model']>; week: number; setWeek: (week: number) => void }) {
  const { model, week, setWeek } = props
  const all = Object.keys(model.weeks).map(Number)
  const result = model.weeks[week]
  const chosen = result.models[model.chosen_model]
  const rows: [string, Flag & Partial<Metrics>][] = [
    ...Object.entries(result.models).map(([name, m]): [string, Metrics] => [
      `${MODELS[name]}${name === model.chosen_model ? ' (kullanılan)' : ''}`,
      m,
    ]),
    ['Basit kural: 2 haftadır etkinlik yok', result.rule_no_activity_2_weeks],
  ]
  const values = (key: 'precision' | 'recall') => all.map((w) => model.weeks[w].models[model.chosen_model][key])
  const { tp, fp, fn, tn } = chosen.confusion
  return (
    <>
      <p className="banner real">
        <b>Gerçek veri (OULAD).</b> 2013 dönemleriyle eğitildi, 2014 dönemleriyle test edildi. İngiltere’deki bir uzaktan
        eğitim üniversitesine aittir; Sakarya için doğrulanmamıştır ve yoklama bilgisi içermez.
      </p>
      <Card title="Haftalar ilerledikçe başarı" note="Kesinlik: işaretlenenlerin ne kadarı gerçekten riskliydi. Duyarlılık: riskli olanların ne kadarı bulundu.">
        <LineChart
          label="Haftalara göre kesinlik ve duyarlılık"
          weeks={all}
          series={[
            { name: 'Kesinlik', color: 'var(--series-1)', values: values('precision') },
            { name: 'Duyarlılık', color: 'var(--series-2)', values: values('recall') },
          ]}
          max={1}
          format={percent}
        />
      </Card>
      <div className="tabs" role="group" aria-label="Rapor haftası">
        {model.report_weeks.map((w) => (
          <button key={w} aria-pressed={w === week} onClick={() => setWeek(w)}>
            {w}. hafta
          </button>
        ))}
      </div>
      <Card
        title={`${week}. hafta: karşılaştırma`}
        note={`${whole(result.test_students)} öğrenci test edildi. ${percent(result.test_at_risk_share)} oranında öğrenci sonunda kaldı veya dersi bıraktı.`}
      >
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Yöntem</th>
                <th>Kesinlik</th>
                <th>Duyarlılık</th>
                <th>F1</th>
                <th>PR-AUC</th>
                <th>ROC-AUC</th>
                <th>Kalibrasyon hatası</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(([name, m]) => (
                <tr key={name}>
                  <td>{name}</td>
                  <td>{decimal(m.precision)}</td>
                  <td>{decimal(m.recall)}</td>
                  <td>{decimal(m.f1)}</td>
                  <td>{decimal(m.pr_auc)}</td>
                  <td>{decimal(m.roc_auc)}</td>
                  <td>{decimal(m.calibration_error, 3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <div className="columns">
        <Card title="Yanlış alarmlar ve kaçırılanlar">
          <table>
            <thead>
              <tr>
                <th />
                <th>İşaretlendi</th>
                <th>İşaretlenmedi</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th>Riskliydi</th>
                <td>{whole(tp)} doğru bulundu</td>
                <td>{whole(fn)} kaçırıldı</td>
              </tr>
              <tr>
                <th>Başarılıydı</th>
                <td>{whole(fp)} yanlış alarm</td>
                <td>{whole(tn)} doğru elendi</td>
              </tr>
            </tbody>
          </table>
        </Card>
        <Card title="En yüksek puanlı %10" note="Bir öğretim elemanı az sayıda kişiyle görüşebilir. Her dersin ilk %10’u alınır.">
          <p>
            Seçilen {whole(chosen.top_10_percent.students)} öğrencinin <b>{percent(chosen.top_10_percent.precision)}</b> kadarı
            gerçekten riskliydi.
          </p>
          <p>
            Bu liste tüm riskli öğrencilerin <b>{percent(chosen.top_10_percent.recall)}</b> kadarını içerir. Bu uzunluktaki bir
            listeyle ulaşılabilecek en yüksek oran {percent(chosen.top_10_percent.best_possible_recall)}.
          </p>
        </Card>
      </div>
      <Card title="Kalibrasyon" note="Puanlar gerçek oranlara ne kadar yakın? İki sütun birbirine yakın olmalıdır.">
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Puan aralığı</th>
                <th>Öğrenci</th>
                <th>Ortalama puan</th>
                <th>Gerçekleşen oran</th>
              </tr>
            </thead>
            <tbody>
              {chosen.calibration.map((b) => (
                <tr key={b.from}>
                  <td>
                    {percent(b.from)} – {percent(b.from + 0.1)}
                  </td>
                  <td>{whole(b.students)}</td>
                  <td>{percent(b.predicted)}</td>
                  <td>{percent(b.observed)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <div className="columns">
        <Card title="Adalet kontrolü" note="Bu bilgiler modele verilmez; yalnızca hata oranlarını karşılaştırmak için kullanılır.">
          <GroupTable head="Grup" groups={Object.entries(result.fairness[model.chosen_model]).map(([k, g]) => [GROUPS[k], g])} />
        </Card>
        <Card title="Derslere göre hata" note="Veri kümesindeki 7 ders. Ders 3 eğitim yılında yoktu; model onu ilk kez testte gördü.">
          <GroupTable head="Ders" groups={[['', result.by_module[model.chosen_model]]]} />
        </Card>
      </div>
      <Card title="Sınırlamalar">
        <ul>
          <li>Erken haftalarda model zayıftır; 3. haftada riskli öğrencilerin yaklaşık yarısını kaçırır.</li>
          <li>Gradient boosting, lojistik regresyondan yalnızca biraz daha iyidir.</li>
          <li>Dersi bırakanlar arasında, ders dışı nedenlerle ayrılanlar da vardır.</li>
          <li>Öğretmenin okuduğu ödev notlarının 14 gün sonra bilindiği varsayılmıştır; veri kümesinde bu tarih yoktur.</li>
          <li>Yoklama göstergesi bu modelin parçası değildir ve gerçek veride doğrulanmamıştır.</li>
          <li>Demo sınıfındaki puanlar yalnızca arayüzü gösterir, doğruluk hakkında bilgi vermez.</li>
        </ul>
      </Card>
    </>
  )
}
