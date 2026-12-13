import { useEffect, useState, type FormEvent } from 'react'
import type { Place, PlanRequest } from '../api/types'
import { PlaceField, type PlaceInput } from './PlaceField'

const chicago = { lat: 41.88, lon: -87.63, label: 'Chicago, IL' }
const denver = { lat: 39.74, lon: -104.99, label: 'Denver, CO' }
const intervals = [10, 25, 50] as const
const minute = 60_000
const week = 7 * 24 * 60 * minute

function localMinute(time: number) {
  const date = new Date(time)
  return new Date(time - date.getTimezoneOffset() * minute).toISOString().slice(0, 16)
}

function selected(place: Place): PlaceInput {
  return { text: place.label, place }
}

function validDeparture(departure: number, now: number) {
  return departure >= now - 15 * minute && departure <= now + week
}

interface Props {
  onSubmit(req: PlanRequest): void
  busy: boolean
  active?: boolean
}

export function TripForm({ onSubmit, busy, active = true }: Props) {
  const [origin, setOrigin] = useState<PlaceInput>({ text: '' })
  const [destination, setDestination] = useState<PlaceInput>({ text: '' })
  const [departure, setDeparture] = useState(() => localMinute(Math.round(Date.now() / minute) * minute + 60 * minute))
  const [load, setLoad] = useState('38000')
  const [interval, setInterval] = useState<PlanRequest['interval_mi']>(25)
  const [loadTouched, setLoadTouched] = useState(false)
  const [departureTouched, setDepartureTouched] = useState(false)
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    if (!active) return
    // Resume validation against the current clock when the trip editor reopens.
    const refresh = window.setTimeout(() => setNow(Date.now()), 0)
    const timer = window.setInterval(() => setNow(Date.now()), minute)
    return () => { window.clearTimeout(refresh); window.clearInterval(timer) }
  }, [active])
  const timestamp = new Date(departure).getTime()
  const departureValid = validDeparture(timestamp, now)
  const pounds = Number(load.replaceAll(',', ''))
  const loadValid = /^(?:\d+|\d{1,3}(?:,\d{3})+)$/.test(load) && pounds >= 1 && pounds <= 80000
  const loadError = loadTouched && !loadValid
  const departureError = departureTouched && !departureValid

  function submit(event: FormEvent) {
    event.preventDefault()
    setDepartureTouched(true)
    setLoadTouched(true)
    const submitTime = Date.now()
    setNow(submitTime)
    if (busy || !origin.place || !destination.place || !loadValid || !validDeparture(timestamp, submitTime)) return
    onSubmit({
      origin: origin.place, destination: destination.place, departure: new Date(timestamp).toISOString(),
      load_lb: pounds, interval_mi: interval,
    })
  }

  return (
    <form className="relative px-5 py-2" onSubmit={submit} noValidate>
      <PlaceField label="Origin" value={origin} onChange={setOrigin} />
      <PlaceField label="Destination" value={destination} onChange={setDestination} />
      <button type="button" className="swap-button press" aria-label="Swap origin and destination"
        onClick={() => { setOrigin(destination); setDestination(origin) }}>
        <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M6 15V3M6 3 3 6M6 3l3 3M12 3v12M12 15l-3-3M12 15l3-3" />
        </svg>
      </button>
      <div className="trip-field">
        <label htmlFor="departure" className="field-label">Departure date &amp; time</label>
        <input id="departure" className="field-control" type="datetime-local" value={departure}
          min={localMinute(Math.ceil((now - 15 * minute) / minute) * minute)} max={localMinute(now + week)}
          aria-invalid={departureError} aria-describedby="departure-message"
          onChange={event => setDeparture(event.target.value)} onBlur={() => setDepartureTouched(true)} />
        <div id="departure-message" className="field-message" aria-live="polite">
          {departureError && 'Departure must be within the next 7 days'}
        </div>
      </div>
      <div className="trip-field">
        <label htmlFor="load" className="field-label">Load weight (lb)</label>
        <div className="relative">
          <input id="load" className="field-control pr-10" inputMode="numeric" value={load}
            aria-invalid={loadError} aria-describedby="load-message"
            onChange={event => setLoad(event.target.value)} onBlur={() => setLoadTouched(true)} />
          <span className="unit" aria-hidden="true">lb</span>
        </div>
        <div id="load-message" className="field-message" aria-live="polite">
          {loadError ? 'Load must be between 1 and 80,000 lb' : <span className="text-white/70 font-normal">Load only, excluding truck</span>}
        </div>
      </div>
      <fieldset className="mt-2 mb-4">
        <legend className="field-label">Checkpoint spacing</legend>
        <div className="spacing-options">
          <span className="spacing-pill" style={{ transform: `translateX(${intervals.indexOf(interval) * 100}%)` }} aria-hidden="true" />
          {intervals.map(mi => (
            <label key={mi} className="spacing-choice press">
              <input className="sr-only peer" type="radio" name="interval" checked={interval === mi}
                onChange={() => setInterval(mi)} />
              <span className="peer-checked:text-action-ink peer-checked:font-extrabold">{mi} mi</span>
            </label>
          ))}
        </div>
      </fieldset>
      <button className="plan-button press" disabled={busy || !origin.place || !destination.place || !departureValid || !loadValid}>
        {busy && <span className="spinner mr-2 align-middle" aria-hidden="true" />}
        {busy ? 'Planning…' : 'Plan routes'}
      </button>
      {!destination.place && (
        <button type="button" className="sample-button press" onClick={() => { setOrigin(selected(chicago)); setDestination(selected(denver)) }}>
          Use sample trip: Chicago, IL → Denver, CO
        </button>
      )}
    </form>
  )
}
