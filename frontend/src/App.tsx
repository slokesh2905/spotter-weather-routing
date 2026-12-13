import { useEffect, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { ApiError, pingHealth, postHeatmap, postPlan } from './api/client'
import type { HeatLayer, PlanRequest } from './api/types'
import { formatEta } from './lib/risk'
import { TripForm } from './components/TripForm'
import { RiskGuide } from './components/RiskGuide'
import { RouteCards } from './components/RouteCards'
import { MapView } from './components/MapView'
import { PlannerPanel, type SheetSnap } from './components/PlannerPanel'

function ErrorCard({ error, forecast, onAction }: { error: Error; forecast?: boolean; onAction(): void }) {
  const edit = !forecast && error instanceof ApiError && (error.status === 422 || error.status === 400)
  const heading = forecast ? 'Weather service is unavailable right now. Please try again.'
    : error instanceof ApiError && error.status === 422 ? 'No drivable route between these places. Try different locations.'
    : edit ? 'Check your trip details.' : 'Routing service is unavailable right now. Please try again.'
  return <div className="status-card error-card" role="alert">
    <span aria-hidden="true">ⓘ</span><p>{heading}</p>
    {error instanceof ApiError && error.detail !== heading && <small>{error.detail}</small>}
    <button className="press" onClick={onAction}>{edit ? 'Edit trip' : 'Retry'}</button>
  </div>
}

export default function App() {
  const plan = useMutation({ mutationFn: postPlan })
  const heatmap = useMutation({ mutationFn: postHeatmap })
  const health = useQuery({ queryKey: ['health'], queryFn: async () => { await pingHealth(); return true },
    retry: false, staleTime: Infinity, refetchOnWindowFocus: false })
  const [selected, setSelected] = useState<string>()
  const [hovered, setHovered] = useState<string>()
  const [editing, setEditing] = useState(false)
  const [sheetSnap, setSheetSnap] = useState<SheetSnap>('full')
  const [previousResults, setPreviousResults] = useState(false)
  const [slow, setSlow] = useState(false)
  const [heatLayer, setHeatLayer] = useState<HeatLayer>('risk')

  useEffect(() => {
    if (!plan.isPending || previousResults || health.isSuccess) return
    const timer = window.setTimeout(() => setSlow(true), 4000)
    return () => clearTimeout(timer)
  }, [plan.isPending, previousResults, health.isSuccess])

  function submit(request: PlanRequest) {
    if (plan.data) setPreviousResults(true)
    setSlow(false)
    setEditing(false)
    setSheetSnap('half')
    setSelected(undefined)
    setHovered(undefined)
    setHeatLayer('risk')
    const { origin, destination, departure, load_lb } = request
    plan.mutate(request)
    heatmap.mutate({ origin, destination, departure, load_lb })
  }

  const trip = plan.variables
  function editTrip(open: boolean) {
    setEditing(open)
    setSheetSnap(open ? 'full' : 'half')
  }
  const selectedId = selected ?? plan.data?.recommendation.route_id
  const showChip = trip && (plan.isSuccess || plan.isError)
  return (
    <main className="workspace">
      <PlannerPanel snap={sheetSnap} onSnap={setSheetSnap}>
        <header className="flex items-center gap-3 px-5 pt-5 pb-3">
          <div className="app-logo" aria-hidden="true">
            <svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <path d="M3 12.5h14M5 12.5V8h6.5l2.5 4.5M6.5 15.5a1.2 1.2 0 1 0 0 .01M13.5 15.5a1.2 1.2 0 1 0 0 .01M6 4.5c0-1 1-1.8 2-1.8s2 .8 2 1.8" />
            </svg>
          </div>
          <h1 className="text-title font-bold">Weather-Aware Truck Routing</h1>
        </header>
        {showChip && <div className="trip-chip">
          <span>{trip.origin.label.split(',')[0]} → {trip.destination.label.split(',')[0]} · {formatEta(trip.departure)} · {trip.load_lb.toLocaleString('en-US')} lb · every {trip.interval_mi} mi</span>
          <button className="press" aria-expanded={editing} onClick={() => editTrip(!editing)}>{editing ? 'Close' : 'Edit'}</button>
        </div>}
        <div hidden={Boolean(showChip && !editing)}><TripForm onSubmit={submit} busy={plan.isPending} active={!showChip || editing} /></div>
        {!plan.isIdle && <div className="result-panel">
          {slow && plan.isPending && !health.isSuccess && <div className="status-card waking-card" role="status">
            <span className="spinner" /><p>Waking up the server — the first request can take up to a minute.</p>
          </div>}
          {plan.error && trip && <ErrorCard error={plan.error} onAction={() => {
            if (plan.error instanceof ApiError && [400, 422].includes(plan.error.status)) editTrip(true)
            else submit(trip)
          }} />}
          {plan.data && heatmap.error && heatmap.variables && <ErrorCard forecast error={heatmap.error}
            onAction={() => heatmap.mutate(heatmap.variables!)} />}
          {(plan.isPending || plan.data) && <div className="card-stack" data-ready={!!plan.data} aria-busy={plan.isPending}>
            <div className="route-skeletons" aria-hidden="true">{[0, 1, 2].map(i => <div key={i} />)}</div>
            {plan.data && <div className="card-content"><RouteCards plan={plan.data} selectedId={selectedId}
              onSelect={setSelected} hoveredId={hovered} onHover={setHovered} stagger={!previousResults} /></div>}
          </div>}
        </div>}
        <RiskGuide />
      </PlannerPanel>
      <MapView plan={plan.data} selectedId={selectedId} onSelect={setSelected} hoveredId={hovered} onHover={setHovered}
        trip={trip} loading={plan.isPending} error={plan.isError} heatmap={heatmap.data} heatLayer={heatLayer} onLayer={setHeatLayer}
        forecastPending={plan.isSuccess && heatmap.isPending} />
    </main>
  )
}
