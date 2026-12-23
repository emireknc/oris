import { useEffect, useRef, useState, type ReactNode } from 'react'
import type { Level } from './api'
import { LEVELS } from './ui'

const HEIGHT = 220
const PAD = { top: 12, right: 14, bottom: 26, left: 44 }

function useWidth() {
  const ref = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(600)
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    observer.observe(ref.current!)
    return () => observer.disconnect()
  }, [])
  return [ref, width] as const
}

function niceMax(value: number) {
  const step = 10 ** Math.floor(Math.log10(value || 1))
  return [1, 2, 4, 5, 8, 10].map((m) => m * step).find((m) => m >= value)!
}

type Column = { name: string; color: string; values: (number | null)[]; dashed?: boolean }

/** Shared frame: axes, hover by week, tooltip, legend and a table with the same numbers. */
function Frame(props: {
  label: string
  weeks: number[]
  columns: Column[]
  max: number
  format: (value: number) => string
  marked?: number[]
  markedLabel?: string
  children: (x: (index: number) => number, y: (value: number) => number, slot: number) => ReactNode
}) {
  const { label, weeks, columns, max, format, marked = [] } = props
  const [ref, width] = useWidth()
  const [hover, setHover] = useState<number | null>(null)
  const slot = Math.max(1, (width - PAD.left - PAD.right) / weeks.length)
  const x = (index: number) => PAD.left + slot * (index + 0.5)
  const y = (value: number) => HEIGHT - PAD.bottom - (value / max) * (HEIGHT - PAD.top - PAD.bottom)
  const show = (value: number | null) => (value === null ? 'kayıt yok' : format(value))
  const at = hover !== null && hover < weeks.length ? hover : null
  return (
    <figure className="chart">
      {columns.length > 1 && (
        <div className="legend">
          {columns.map((c) => (
            <span key={c.name}>
              <i style={{ background: c.color }} /> {c.name}
            </span>
          ))}
        </div>
      )}
      <div ref={ref} className="plot">
        <svg
          width={width}
          height={HEIGHT}
          role="img"
          aria-label={label}
          onPointerLeave={() => setHover(null)}
          onPointerMove={(event) => {
            const left = event.clientX - event.currentTarget.getBoundingClientRect().left
            const index = Math.floor((left - PAD.left) / slot)
            setHover(index >= 0 && index < weeks.length ? index : null)
          }}
        >
          {[0, 0.25, 0.5, 0.75, 1].map((part) => (
            <g key={part}>
              <line className="grid" x1={PAD.left} x2={width - PAD.right} y1={y(part * max)} y2={y(part * max)} />
              <text className="tick" x={PAD.left - 8} y={y(part * max) + 4} textAnchor="end">
                {format(part * max)}
              </text>
            </g>
          ))}
          {at !== null && (
            <rect className="hover" x={x(at) - slot / 2} y={PAD.top} width={slot} height={HEIGHT - PAD.top - PAD.bottom} />
          )}
          {weeks.map((week, index) => (
            <text key={week} className="tick" x={x(index)} y={HEIGHT - 8} textAnchor="middle">
              {week}
            </text>
          ))}
          {props.children(x, y, slot)}
          {marked.map((week) =>
            weeks.includes(week) ? (
              <g key={week}>
                <line className="marked" x1={x(weeks.indexOf(week))} x2={x(weeks.indexOf(week))} y1={PAD.top} y2={y(0)} />
                {/* At the bottom, away from high scores, and to the left of the line so that the last week fits. */}
                <text className="tick" x={x(weeks.indexOf(week)) - 4} y={y(0) - 6} textAnchor="end">
                  {props.markedLabel}
                </text>
              </g>
            ) : null,
          )}
        </svg>
        {at !== null && (
          <div className="tooltip" style={x(at) > width / 2 ? { right: width - x(at) + 12 } : { left: x(at) + 12 }}>
            <strong>{weeks[at]}. hafta</strong>
            {columns.map((c) => (
              <span key={c.name}>
                <i style={{ background: c.color }} /> {c.name}: <b>{show(c.values[at])}</b>
              </span>
            ))}
          </div>
        )}
      </div>
      <details>
        <summary>Tablo olarak göster</summary>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Hafta</th>
                {columns.map((c) => (
                  <th key={c.name}>{c.name}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {weeks.map((week, index) => (
                <tr key={week}>
                  <td>{week}</td>
                  {columns.map((c) => (
                    <td key={c.name}>{show(c.values[index])}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  )
}

export function LineChart(props: {
  label: string
  weeks: number[]
  series: Column[]
  max?: number
  format: (value: number) => string
  marked?: number[]
  markedLabel?: string
}) {
  const max = props.max ?? niceMax(Math.max(...props.series.flatMap((s) => s.values.map((v) => v ?? 0))))
  return (
    <Frame {...props} columns={props.series} max={max}>
      {(x, y) =>
        props.series.map((s) => {
          // A week without a value breaks the line instead of being bridged.
          let pen = 'M'
          const path = s.values
            .map((v, i) => {
              if (v === null) {
                pen = 'M'
                return ''
              }
              const part = `${pen}${x(i)} ${y(v)}`
              pen = 'L'
              return part
            })
            .join(' ')
          return (
            <g key={s.name}>
              <path d={path} fill="none" stroke={s.color} strokeWidth="2" strokeDasharray={s.dashed ? '5 4' : undefined} />
              {s.values.map((v, i) =>
                v === null ? null : (
                  <circle key={i} cx={x(i)} cy={y(v)} r="4" fill={s.color} stroke="var(--surface)" strokeWidth="2" />
                ),
              )}
            </g>
          )
        })
      }
    </Frame>
  )
}

/** Number of students per level and week. "High" sits on the baseline, where it is easiest to compare. */
export function LevelBars({ weeks }: { weeks: { week: number; levels: Record<Level, number> }[] }) {
  const total = Math.max(1, ...weeks.map((w) => w.levels.low + w.levels.medium + w.levels.high))
  return (
    <Frame
      label="Haftalara göre öğrenci sayısı ve risk düzeyi"
      weeks={weeks.map((w) => w.week)}
      columns={LEVELS.map((l) => ({ name: l.label, color: l.color, values: weeks.map((w) => w.levels[l.id]) }))}
      max={total}
      format={(v) => String(Math.round(v))}
    >
      {(x, y, slot) => {
        const width = Math.min(34, slot * 0.7)
        return weeks.map((w, index) => {
          let base = 0
          return LEVELS.map((l) => {
            const count = w.levels[l.id]
            const bottom = y(base)
            base += count
            const height = bottom - y(base)
            return count === 0 ? null : (
              <g key={`${w.week}-${l.id}`}>
                <rect x={x(index) - width / 2} y={y(base) + 1} width={width} height={Math.max(1, height - 2)} rx="2" fill={l.color} />
                {height > 18 && width > 20 && (
                  <text className={`inside ${l.id}`} x={x(index)} y={bottom - height / 2 + 4} textAnchor="middle">
                    {count}
                  </text>
                )}
              </g>
            )
          })
        })
      }}
    </Frame>
  )
}
