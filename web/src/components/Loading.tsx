// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The loading page, from Fly to the flight's first frame: while the game's
// code downloads (the routes' Suspense fallback), then while the engine loads
// and readies its assets (GameCanvas). Dark whatever the theme, as the flight
// it opens into is, with "Loading" and how far it has gone; if the loading
// fails, what failed and the way back. The pointer hides unless the mouse
// moved within the last two seconds, as over the game itself (engine.ts
// pointer_hidden, POINTER_IDLE), but never over a failure, whose button is
// there to be clicked.
import { useEffect, useRef, useState } from 'react'
import { Trans, useLingui } from '@lingui/react/macro'
import { cn, useFormat } from '@mochi/web'
import { Button } from '@mochi/web/components/ui/button'
import { Progress } from '@mochi/web/components/ui/progress'
import { LogOut } from 'lucide-react'
import type { Load } from '../game/engine' // the type alone: the engine stays out of the routes' first download

export const IDLE = 2000 // ms of stillness before the pointer hides again

// What failed, as the engine reports it (engine.ts Load)
type Failure = Extract<NonNullable<Load>, { failure: unknown }>['failure']

export function Loading({
  mode,
  progress = 0,
  failure,
  onExit,
}: {
  mode: 'flight' | 'match' | 'replay' // what is loading: single player's flight, a match or a replay, for the exit's name
  progress?: number // percent, nothing until the engine's first report: the game's code and world are its first share (engine.ts load_percent)
  failure?: Failure | null
  onExit?: () => void
}) {
  const { t } = useLingui()
  const { formatNumber } = useFormat()
  const [moving, setMoving] = useState(false)
  const timer = useRef(0)
  useEffect(() => () => window.clearTimeout(timer.current), [])
  const moved = () => {
    setMoving(true)
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => setMoving(false), IDLE)
  }
  const percent = formatNumber(progress)
  const detail = failure?.detail // the error as the browser or the flight core gave it

  return (
    <div
      className={cn(
        'dark bg-background text-foreground fixed inset-0 z-30 flex flex-col items-center justify-center p-6',
        !moving && !failure && 'cursor-none'
      )}
      onPointerMove={moved}
    >
      {failure ? (
        <div className='flex max-w-md flex-col items-center gap-4 text-center'>
          <p>
            {failure.part === 'carrier'
              ? t`Couldn't download the carrier: ${detail}`
              : failure.part === 'aircraft'
                ? t`Couldn't download the aircraft: ${detail}`
                : failure.part === 'map'
                  ? t`Couldn't download the map: ${detail}`
                  : failure.part === 'core'
                    ? t`The flight model didn't start: ${detail}`
                    : t`The download stopped`}
          </p>
          <Button type='button' onClick={onExit}>
            <LogOut className='size-4' />
            {mode === 'match' ? (
              <Trans>Exit match</Trans>
            ) : mode === 'replay' ? (
              <Trans>Exit play</Trans>
            ) : (
              <Trans>Exit mission</Trans>
            )}
          </Button>
        </div>
      ) : (
        <div className='flex w-80 max-w-full flex-col items-center gap-4'>
          <h1 className='text-xl font-medium tabular-nums'>
            <Trans>Loading {percent}%</Trans>
          </h1>
          <Progress value={progress} aria-label={t`Loading`} className='w-full' />
        </div>
      )}
    </div>
  )
}
