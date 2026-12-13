import { spring } from 'motion'
import type { MutableRefObject } from 'react'
import { clampHour } from './heatmap'
import { formatElapsed } from '../lib/risk'

const rubber = (distance: number) => 4 * (1 - 1 / (distance * 0.55 / 4 + 1))

// One frame writer for dragging, spring settling, and playback. Input events only
// replace the pending sample, so bursts of pointer events cannot queue map updates.
export function bindForecastSlider(slider: HTMLElement, play: HTMLButtonElement, hour: MutableRefObject<number>,
  startTime: number, renderHour: (value: number) => void) {
  const events = new AbortController()
  const opts = { signal: events.signal }
  const reduced = matchMedia('(prefers-reduced-motion: reduce)')
  const handle = slider.querySelector<HTMLElement>('.forecast-thumb')!
  const fill = slider.querySelector<HTMLElement>('.forecast-fill')!
  let visual = hour.current, frame = 0, width = slider.getBoundingClientRect().width
  let drag: { id: number; left: number; width: number; offset: number } | undefined
  let samples: { time: number; value: number }[] = []
  let playback: { start: number; from: number } | undefined
  let settling: { start: number; target: number; generator: ReturnType<typeof spring> } | undefined
  let displayedMinute = -1

  function draw(force = false) {
    const value = clampHour(visual)
    handle.style.transform = 'translate3d(' + (visual / 48 * width) + 'px,0,0)'
    fill.style.transform = 'scaleX(' + value / 48 + ')'
    if (!force && value === hour.current) return
    hour.current = value
    slider.setAttribute('aria-valuenow', value.toFixed(2))
    const minute = Math.round(value * 60)
    if (displayedMinute !== minute) {
      displayedMinute = minute
      slider.setAttribute('aria-valuetext', formatElapsed(startTime, minute))
    }
    renderHour(value)
  }

  function stop() {
    playback = settling = undefined
    cancelAnimationFrame(frame)
    frame = 0
    play.setAttribute('aria-pressed', 'false')
    play.setAttribute('aria-label', 'Play')
  }

  function tick(now: number) {
    frame = 0
    if (playback) {
      const delta = (now - playback.start) / 500
      visual = clampHour(reduced.matches ? Math.round(playback.from) + Math.floor(delta) : playback.from + delta)
      if (visual >= 48) stop()
    } else if (settling) {
      const step = settling.generator.next(now - settling.start)
      visual = step.value
      if (step.done || reduced.matches) { visual = settling.target; settling = undefined }
    }
    draw()
    if (playback || settling) schedule()
  }

  function schedule() {
    if (!frame) frame = requestAnimationFrame(tick)
  }

  function togglePlay() {
    if (drag) return
    if (playback) { stop(); return }
    stop()
    visual = hour.current >= 48 ? 0 : hour.current
    if (reduced.matches) visual = Math.round(visual)
    playback = { start: performance.now(), from: visual }
    play.setAttribute('aria-pressed', 'true')
    play.setAttribute('aria-label', 'Pause')
    draw()
    schedule()
  }

  function sample(e: PointerEvent) {
    if (!drag || e.pointerId !== drag.id) return
    const raw = (e.clientX - drag.left - drag.offset) / drag.width * 48
    visual = raw < 0 ? -rubber(-raw) : raw > 48 ? 48 + rubber(raw - 48) : raw
    samples = samples.filter(s => e.timeStamp - s.time <= 110)
    samples.push({ time: e.timeStamp, value: visual })
    schedule()
  }

  slider.addEventListener('pointerdown', e => {
    if (drag || e.button !== 0) return
    stop()
    const rect = slider.getBoundingClientRect()
    width = rect.width
    if (!width) return
    const onThumb = handle.contains(e.target as Node)
    drag = { id: e.pointerId, left: rect.left, width, offset: onThumb ? e.clientX - rect.left - visual / 48 * width : 0 }
    slider.focus({ preventScroll: true })
    slider.setPointerCapture(e.pointerId)
    slider.dataset.dragging = 'true'
    samples = []
    sample(e)
  }, opts)
  slider.addEventListener('pointermove', sample, opts)

  function release(e: PointerEvent) {
    if (drag?.id !== e.pointerId) return
    if (e.type === 'pointerup') sample(e)
    drag = undefined
    delete slider.dataset.dragging
    if (slider.hasPointerCapture(e.pointerId)) slider.releasePointerCapture(e.pointerId)
    const target = Math.round(clampHour(visual))
    const first = samples[0], last = samples[samples.length - 1]
    const velocity = first && last.time > first.time && e.timeStamp - last.time < 90
      ? (last.value - first.value) * 1000 / (last.time - first.time) : 0
    if (reduced.matches || e.type !== 'pointerup') { visual = target; draw(); return }
    // c = 2√(km). Explicit physics preserves Motion's initial velocity.
    settling = { start: performance.now(), target, generator: spring({
      keyframes: [visual, target], velocity, stiffness: 361, damping: 38, mass: 1, bounce: 0,
      restDelta: 0.002, restSpeed: 0.02,
    }) }
    schedule()
  }
  for (const type of ['pointerup', 'pointercancel', 'lostpointercapture'] as const) {
    slider.addEventListener(type, release, opts)
  }
  slider.addEventListener('keydown', e => {
    if (drag) return
    if (e.key === ' ') { e.preventDefault(); if (!e.repeat) togglePlay(); return }
    const increment = e.shiftKey ? 6 : 1
    const steps: Record<string, number> = { ArrowRight: increment, ArrowUp: increment, ArrowLeft: -increment,
      ArrowDown: -increment, PageUp: 6, PageDown: -6 }
    if (!(e.key in steps) && e.key !== 'Home' && e.key !== 'End') return
    e.preventDefault()
    stop()
    visual = e.key === 'Home' ? 0 : e.key === 'End' ? 48 : clampHour(Math.round(hour.current) + steps[e.key])
    draw()
  }, opts)
  play.addEventListener('click', togglePlay, opts)
  const resize = new ResizeObserver(() => { width = slider.getBoundingClientRect().width; draw() })
  resize.observe(slider)
  draw(true)
  return () => { events.abort(); resize.disconnect(); stop() }
}
