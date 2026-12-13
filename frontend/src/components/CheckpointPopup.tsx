import { useEffect, useState } from 'react'
import { Popup } from 'react-map-gl'
import type { Checkpoint } from '../api/types'
import { formatEta, LEVEL_COLORS, LEVEL_LABELS } from '../lib/risk'

interface Props {
  point: Checkpoint
  routeName: string
  onClose(): void
}

export function CheckpointPopup({ point, routeName, onClose }: Props) {
  const [closing, setClosing] = useState(false)
  useEffect(() => {
    if (!closing) return
    const timer = window.setTimeout(onClose, 140)
    return () => clearTimeout(timer)
  }, [closing, onClose])
  useEffect(() => {
    const escape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') { event.preventDefault(); onClose() }
    }
    document.addEventListener('keydown', escape)
    return () => document.removeEventListener('keydown', escape)
  }, [onClose])

  const reading = (value: number | null, digits: number, unit: string) =>
    value === null ? '—' : value.toFixed(digits) + ' ' + unit
  return <Popup longitude={point.lon} latitude={point.lat} className="checkpoint-popup"
    maxWidth="min(18rem, 92vw)" closeOnClick={false} closeButton={false} focusAfterOpen>
    <section className="checkpoint-detail material" data-closing={closing} role="dialog" aria-label="Checkpoint details">
      <header><div><h2>Mile {Number(point.mile.toFixed(1))}</h2><p>{routeName} · ETA {formatEta(point.eta)}</p></div>
        <button className="press" aria-label="Close checkpoint details" onClick={() => {
          if (matchMedia('(prefers-reduced-motion: reduce)').matches) onClose()
          else setClosing(true)
        }}>×</button>
      </header>
      <dl className="weather-grid">
        <div><dt>Wind</dt><dd>{reading(point.wind_mph, 0, 'mph')}</dd>
          <dd className="gust">{point.gust_mph === null ? 'no data' : 'gusts ' + reading(point.gust_mph, 0, 'mph')}</dd></div>
        <div><dt>Rain</dt><dd>{reading(point.rain_in, 2, 'in/hr')}</dd></div>
        <div><dt>Snow</dt><dd>{reading(point.snow_in, 1, 'in/hr')}</dd></div>
        <div><dt>Level</dt><dd><span className="level-badge" data-level={point.level}
          style={{ background: LEVEL_COLORS[point.level] }}>{LEVEL_LABELS[point.level]}</span></dd></div>
      </dl>
      {point.reasons.map(reason => <p key={reason} className="checkpoint-reason">{reason}</p>)}
      {!point.reasons.length && point.level === 'unknown' && <p className="checkpoint-reason">Weather unavailable for this checkpoint</p>}
    </section>
  </Popup>
}
