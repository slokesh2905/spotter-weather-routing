import { useCallback, useLayoutEffect, useRef, useState, useSyncExternalStore, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import * as Dialog from '@radix-ui/react-dialog'
import { Drawer } from 'vaul'

export type SheetSnap = 'peek' | 'half' | 'full'
const positions: SheetSnap[] = ['peek', 'half', 'full']
// Visible heights from the prototype's 844px viewport. Peek leaves room for the trip summary.
const snapPoints = ['150px', 444 / 844, 776 / 844]
const mobile = window.matchMedia('(max-width: 640px)')
function subscribe(onChange: () => void) {
  mobile.addEventListener('change', onChange)
  return () => mobile.removeEventListener('change', onChange)
}

export function PlannerPanel({ snap, onSnap, children }: {
  snap: SheetSnap
  onSnap(snap: SheetSnap): void
  children: ReactNode
}) {
  const isMobile = useSyncExternalStore(subscribe, () => mobile.matches)
  const index = positions.indexOf(snap)
  // Move one mounted editor between shells so rotation preserves drafts and validation.
  const [body] = useState(() => document.createElement('div'))
  const scroller = useRef<HTMLElement | null>(null)
  const gripStart = useRef(0)
  const attach = useCallback((node: HTMLElement | null) => {
    scroller.current = node
    node?.appendChild(body)
  }, [body])
  useLayoutEffect(() => {
    if (isMobile && scroller.current) scroller.current.scrollTop = 0
  }, [isMobile, snap])

  return <>
    {isMobile ? <Drawer.Root open modal={false} dismissible={false} handleOnly
      snapPoints={snapPoints} activeSnapPoint={snapPoints[index]}
      setActiveSnapPoint={point => onSnap(positions[snapPoints.indexOf(point ?? '')] ?? 'peek')}>
      {/* Vaul 1.1.2 leaves its Radix root modal even with modal={false}.
          Give the content a nonmodal focus scope so the exposed map stays usable. */}
      <Dialog.Root open modal={false}>
        <Drawer.Content className="planner-sheet" data-snap={snap} aria-describedby={undefined}>
          <Drawer.Title className="sr-only">Trip planner</Drawer.Title>
          <Drawer.Handle className="sheet-handle" aria-hidden={false} role="button" tabIndex={0}
            aria-label={`Resize trip planner, currently ${snap} height`}
            onPointerDownCapture={event => { gripStart.current = event.clientY }}
            onClick={event => {
              if (!event.detail || Math.abs(event.clientY - gripStart.current) < 8) onSnap(positions[(index + 1) % positions.length])
            }}
            onKeyDown={event => {
              if (event.key !== 'Enter' && event.key !== ' ') return
              event.preventDefault()
              event.currentTarget.click()
            }} />
          <div className="sheet-scroll" ref={attach} />
        </Drawer.Content>
      </Dialog.Root>
    </Drawer.Root> : <section className="sidebar" aria-label="Trip planner" ref={attach} />}
    {createPortal(children, body)}
  </>
}
