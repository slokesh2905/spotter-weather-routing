import { useEffect } from 'react'
import { useMutation } from '@tanstack/react-query'
import { ApiError, pingHealth, postHeatmap, postPlan } from './api/client'
import type { PlanRequest } from './api/types'
import { TripForm } from './components/TripForm'
import { RiskGuide } from './components/RiskGuide'

export default function App() {
  const plan = useMutation({ mutationFn: postPlan })
  const heatmap = useMutation({ mutationFn: postHeatmap })

  useEffect(() => { void pingHealth().catch(() => {}) }, [])

  function submit(request: PlanRequest) {
    const { origin, destination, departure, load_lb } = request
    plan.mutate(request)
    heatmap.mutate({ origin, destination, departure, load_lb })
  }

  return (
    <main className="workspace">
      <section className="sidebar" aria-label="Trip planner">
        <header className="flex items-center gap-3 px-5 pt-5 pb-3">
          <div className="app-logo" aria-hidden="true">
            <svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <path d="M3 12.5h14M5 12.5V8h6.5l2.5 4.5M6.5 15.5a1.2 1.2 0 1 0 0 .01M13.5 15.5a1.2 1.2 0 1 0 0 .01M6 4.5c0-1 1-1.8 2-1.8s2 .8 2 1.8" />
            </svg>
          </div>
          <h1 className="text-title font-bold">Weather-Aware Truck Routing</h1>
        </header>
        <TripForm onSubmit={submit} busy={plan.isPending || heatmap.isPending} />
        {[plan.error, heatmap.error].map((error, index) => error && (
          <p key={index} className="mx-5 my-2 text-invalid text-control" role="alert">
            {error instanceof ApiError ? error.detail : error.message}
          </p>
        ))}
        <RiskGuide />
      </section>
      <section className="map-overview" aria-label="Trip overview">
        <div className="overview-hint material" role="status">
          <svg width="28" height="28" viewBox="0 0 28 28" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" className="mx-auto mb-2 text-ocean" aria-hidden="true">
            <path d="M4 21c4-1 5-9 10-9s6 8 10 6" /><circle cx="6" cy="21" r="2" fill="currentColor" /><circle cx="22" cy="18" r="2" fill="currentColor" />
          </svg>
          {plan.isPending ? 'Planning…' : plan.data ? plan.data.recommendation.reason : 'Enter a trip to compare routes by weather risk.'}
        </div>
      </section>
    </main>
  )
}
