// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The setup dialog's live jet: a picture of the airframe wearing the edited
// loadout, from behind, so that its wings lie as the editor's columns do, by the
// direction its points file's `preview` names. A drag turns it, and a double-click
// turns it back. The pictures are taken in the studio (game/studio.ts), which the
// menu has ready before a page opens; this draws one per loadout change or turn on
// a canvas of its own. Until the first the box says it is loading.
import { useLayoutEffect, useRef, useState, type PointerEvent } from 'react'
import { Trans } from '@lingui/react/macro'
import { STANDARD } from '../game/airframes'
import { normalize } from '../game/stores'
import { draw, fetch_rest, hold, pictured, raise, ready, viewed } from '../game/studio'
import type { StationSlot } from '../lib/config'
import { turned, type View } from '../lib/orbit'

export interface PreviewProps {
  stores: Record<string, StationSlot>
  aircraft?: string
}

// LoadoutPreview draws an aircraft that has a model here, and leaves the box
// empty for one that has none yet.
export function LoadoutPreview({ stores, aircraft = STANDARD }: PreviewProps) {
  return pictured(aircraft) ? <Preview key={aircraft} stores={stores} aircraft={aircraft} /> : <div className='aspect-[29/10] w-full' />
}

function Preview({
  stores,
  aircraft,
}: {
  stores: Record<string, StationSlot>
  aircraft: string
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const wanted = useRef(stores)
  wanted.current = stores
  const view = useRef(viewed(aircraft))
  const held = useRef<{ pointer: number; x: number; y: number } | null>(null) // where a drag has got to
  const frame = useRef(0)
  const shape = JSON.stringify(normalize(stores, aircraft))
  const [settled, setSettled] = useState(() => ready(aircraft)) // it can be drawn, or cannot be at all and the box stays blank

  const show = () => {
    const drawn = () => canvas.current && draw(canvas.current, aircraft, wanted.current, view.current)
    if (ready(aircraft)) drawn()
    else if (settled) void raise(aircraft).then(drawn) // the browser took the studio's context away: it is set up again
  }

  // The box is CSS aspect-locked, so that the picture is framed the same at any
  // dialog width: only the pixels are drawn again as the window's size changes it.
  // All before the page is painted, so that one that is ready is there from the
  // first.
  useLayoutEffect(() => {
    const box = canvas.current
    if (!box) return
    const letgo = hold()
    let gone = false
    const fit = () => {
      const ratio = Math.min(window.devicePixelRatio || 1, 2)
      const width = Math.round(box.clientWidth * ratio)
      const height = Math.round(box.clientHeight * ratio)
      if (!width || !height || (box.width === width && box.height === height)) return
      box.width = width
      box.height = height
      show()
    }
    fit()
    const watch = new ResizeObserver(fit)
    watch.observe(box)
    void raise(aircraft).then(() => {
      if (!gone) setSettled(true)
    })
    return () => {
      gone = true
      cancelAnimationFrame(frame.current)
      watch.disconnect()
      letgo()
    }
  }, [aircraft])

  useLayoutEffect(() => {
    if (!settled) return
    show()
    // a round newly carried hangs once its model lands, drawn then
    let gone = false
    void fetch_rest(aircraft, wanted.current).then((added) => {
      if (added && !gone) show()
    })
    return () => {
      gone = true
    }
  }, [shape, settled, aircraft])

  // see draws the aircraft from another direction, once a frame however often the
  // pointer moves
  const see = (next: View) => {
    view.current = next
    cancelAnimationFrame(frame.current)
    frame.current = requestAnimationFrame(show)
  }
  const down = (event: PointerEvent) => {
    if (!event.isPrimary || event.button !== 0 || !settled) return
    event.currentTarget.setPointerCapture(event.pointerId)
    held.current = { pointer: event.pointerId, x: event.clientX, y: event.clientY }
  }
  // Up and down is a mouse's to tilt with: a finger scrolls the page by it.
  const move = (event: PointerEvent) => {
    const from = held.current
    if (event.pointerId !== from?.pointer) return
    see(turned(view.current, event.clientX - from.x, event.pointerType === 'mouse' ? event.clientY - from.y : 0, event.currentTarget.clientWidth))
    held.current = { ...from, x: event.clientX, y: event.clientY }
  }

  return (
    <div className='relative w-full'>
      <div
        className='aspect-[29/10] w-full cursor-grab touch-pan-y overflow-hidden select-none active:cursor-grabbing'
        onPointerDown={down}
        onPointerMove={move}
        onLostPointerCapture={() => (held.current = null)}
        onDoubleClick={() => see(viewed(aircraft))}
      >
        <canvas ref={canvas} data-preview='loadout' className='block size-full' />
      </div>
      {!settled && (
        <div className='text-muted-foreground pointer-events-none absolute inset-0 flex items-center justify-center font-mono text-xs'>
          <Trans>Loading aircraft</Trans>
        </div>
      )}
    </div>
  )
}
