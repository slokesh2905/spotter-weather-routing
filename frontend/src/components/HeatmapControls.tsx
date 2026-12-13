import { forwardRef, useEffect, useImperativeHandle, useLayoutEffect, useMemo, useRef, useState, type MutableRefObject } from 'react'
import type { HeatLayer, RouteResult } from '../api/types'
import { LAYERS, LAYER_NAMES } from '../map/heatmap'
import { bindForecastSlider } from '../map/forecastSlider'
import { formatElapsed } from '../lib/risk'

const tickClock = new Intl.DateTimeFormat(undefined, { weekday: 'short', hour: 'numeric' })

function truckMile(points: { time: number; mile: number }[], distance: number, time: number) {
  const next = points.findIndex(p => p.time >= time)
  if (next < 0) return distance
  if (!next) return 0
  const a = points[next - 1], b = points[next]
  return a.mile + (b.mile - a.mile) * (time - a.time) / Math.max(1, b.time - a.time)
}

interface ReadoutHandle { setHour(hour: number): void }
interface ReadoutProps { start: number; route: RouteResult; destination: string }
const ForecastReadout = forwardRef<ReadoutHandle, ReadoutProps>(function ForecastReadout({ start, route, destination }, ref) {
  const [hour, setHour] = useState(0)
  useImperativeHandle(ref, () => ({ setHour }), [])
  const points = useMemo(() => route.checkpoints.map(p => ({ time: Date.parse(p.eta), mile: p.mile })), [route])
  const time = start + hour * 3600000
  const minutes = Math.round(hour * 60)
  const status = time >= Date.parse(route.arrival) ? 'Truck arrived at ' + destination : 'Truck at mile ' + Math.round(truckMile(points, route.distance_mi, time))
  return <div className="forecast-readout">
    <strong>{formatElapsed(start, minutes)}</strong>
    <span>{status} on {route.name}</span>
  </div>
})

interface Props extends ReadoutProps {
  hours: string[]
  layer: HeatLayer
  onLayer(layer: HeatLayer): void
  hour: MutableRefObject<number>
  onFrame(hour: number): void
}

export function HeatmapControls({ hours, start, route, destination, hour, onFrame, layer, onLayer }: Props) {
  const slider = useRef<HTMLDivElement>(null)
  const play = useRef<HTMLButtonElement>(null)
  const menu = useRef<HTMLDetailsElement>(null)
  const readout = useRef<ReadoutHandle>(null)
  const paint = useRef(onFrame)
  useLayoutEffect(() => { paint.current = onFrame }, [onFrame])
  useLayoutEffect(() => bindForecastSlider(slider.current!, play.current!, hour, start, h => {
    paint.current(h)
    readout.current?.setHour(h)
  }), [hour, start])
  useEffect(() => {
    const outside = (e: PointerEvent) => {
      if (menu.current?.open && !menu.current.contains(e.target as Node)) menu.current.open = false
    }
    document.addEventListener('pointerdown', outside)
    return () => document.removeEventListener('pointerdown', outside)
  }, [])

  function closeMenu() {
    if (!menu.current) return
    menu.current.open = false
    menu.current.querySelector('summary')?.focus()
  }
  return <section className="forecast-controls material" aria-label="48-hour forecast">
    <div className="forecast-toolbar">
      <details className="layer-picker" ref={menu} onKeyDown={e => {
        if (e.key === 'Escape') { e.preventDefault(); closeMenu() }
      }} onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false }}>
        <summary className="forecast-button press">
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" aria-hidden="true">
            <path d="M8 2 1.5 5.5 8 9l6.5-3.5zM1.5 8.5 8 12l6.5-3.5" />
          </svg>Layer: {LAYER_NAMES[layer]} <span aria-hidden="true">⌃</span>
        </summary>
        <div className="layer-options" role="group" aria-label="Heatmap layer">
          {LAYERS.map(l => <button key={l} className="press" aria-pressed={layer === l}
            onClick={() => { onLayer(l); closeMenu() }}>{LAYER_NAMES[l]}<span aria-hidden="true">{l === layer && '✓'}</span></button>)}
        </div>
      </details>
      <button ref={play} className="forecast-button play-button press" aria-label="Play" aria-pressed="false">
        <span aria-hidden="true" className="play-icon">▶</span><span aria-hidden="true" className="pause-icon">Ⅱ</span>
      </button>
      <ForecastReadout ref={readout} start={start} route={route} destination={destination} />
    </div>
    <div className="forecast-slider" ref={slider} tabIndex={0} role="slider" aria-label="Forecast time"
      aria-orientation="horizontal" aria-valuemin={0} aria-valuemax={48} aria-valuenow={0} aria-valuetext={formatElapsed(start, 0)}>
      <div className="forecast-rail" /><div className="forecast-fill" />
      {hours.map((iso, i) => <span key={iso} aria-hidden="true" className="forecast-tick" data-major={i % 6 === 0}
        data-halfday={i % 12 === 0} data-day={i % 24 === 0} style={{ left: i / 48 * 100 + '%' }}>
        {i % 6 === 0 && <span>{tickClock.format(new Date(iso))}</span>}
      </span>)}
      <span className="forecast-thumb"><span /></span>
    </div>
  </section>
}
