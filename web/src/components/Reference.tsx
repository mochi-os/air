// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
//
// The speeds reference, opened from the pause menu: the flown aircraft's
// speeds at its altitude and weight, each with the light and heavy jet's on
// hover (game/speeds.ts).
import { type ReactNode } from 'react'
import { Trans } from '@lingui/react/macro'
import { useFormat } from '@mochi/web'
import {
  ResponsiveDialog,
  ResponsiveDialogContent,
  ResponsiveDialogHeader,
  ResponsiveDialogTitle,
} from '@mochi/web/components/ui/responsive-dialog'
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from '@mochi/web/components/ui/tooltip'
import { title } from '../game/aircraft'
import { airframe } from '../game/airframes'
import { reading, SPEEDS } from '../game/speeds'
import { MASS } from '../game/units'

// The jet the reference is read for, as the engine gives it (GameHandle.reference)
export type Flown = { aircraft: string; mass: number; altitude: number }

const LABELS: Record<string, ReactNode> = {
  'vx-mil': <Trans>Steepest climb (Vx, 100% thrust)</Trans>,
  'vx-ab': <Trans>Steepest climb (Vx, afterburner)</Trans>,
  'vy-mil': <Trans>Best climb (Vy, 100% thrust)</Trans>,
  'vy-ab': <Trans>Best climb (Vy, afterburner)</Trans>,
  vyse: <Trans>Single-engine best climb (Vyse, afterburner)</Trans>,
  'vyse-mil': <Trans>Single-engine best climb (Vyse)</Trans>,
  glide: <Trans>Best glide (engines out)</Trans>,
  corner: <Trans>Corner speed (best instant turn)</Trans>,
  sustained: <Trans>Best sustained turn speed</Trans>,
  tightest: <Trans>Tightest sustained turn speed</Trans>,
  vs1: <Trans>Stall, clean (Vs1)</Trans>,
  vs0: <Trans>Stall, landing config (Vs0)</Trans>,
  vapp: <Trans>Approach, on-speed (Vapp)</Trans>,
  vne: <Trans>Never exceed (Vne)</Trans>,
  'descent-off': <Trans>Slowest descent (engine out)</Trans>,
  'vne-off': <Trans>Never exceed (engine out)</Trans>,
  hover: <Trans>Hover ceiling</Trans>,
  vx: <Trans>Steepest climb (Vx)</Trans>,
  vy: <Trans>Best climb (Vy)</Trans>,
  'glide-one': <Trans>Best glide (engine out)</Trans>,
  vo: <Trans>Full control movement (Vo)</Trans>,
  'vs-half': <Trans>Stall, half flaps</Trans>,
  approach: <Trans>Approach (Vapp)</Trans>,
  vno: <Trans>Maximum in rough air (Vno)</Trans>,
}

// referable says whether there is a reference for the jet: an aircraft the
// survey has flown, outside a replay (where the engine gives none)
export function referable(flown: Flown | null | undefined): flown is Flown {
  return !!flown && !!SPEEDS[flown.aircraft]
}

// scales is what the aircraft's cockpit reads its speed and height in: km/h and
// metres where it counts distance in kilometres, knots and feet in any other
function scales(aircraft: string) {
  return airframe(aircraft).units.distance === 'km'
    ? { knot: 1.852, speed: 'km/h', foot: 1, height: ' m' }
    : { knot: 1, speed: 'KCAS', foot: 3.28084, height: '' }
}

// ReferenceTable is the reference's table for the jet: its altitude and
// weight, then each speed for them, the light and heavy jet's on hover where
// they differ
export function ReferenceTable({ flown }: { flown: Flown }) {
  const { formatNumber } = useFormat()
  const table = SPEEDS[flown.aircraft]
  if (!table) return null
  const { knot, foot, height } = scales(flown.aircraft)
  // the altitude as the HUD reads it, to the ten feet or metres
  const altitude =
    formatNumber(Math.max(0, Math.round((flown.altitude * foot) / 10) * 10)) +
    height
  // the gross weight as the loadout editor reads it, to the ten pounds or
  // kilograms, in the unit the aircraft is flown by
  const unit = airframe(flown.aircraft).units.weight
  const weight = formatNumber(Math.round(flown.mass / MASS[unit] / 10) * 10)
  return (
    <table className='w-full text-sm'>
      <thead>
        <tr className='text-muted-foreground border-border border-b text-left'>
          <th className='py-1.5 pr-3 font-medium'></th>
          <th className='px-3 py-1.5 text-right font-medium whitespace-nowrap'>
            <Trans>{altitude} AMSL</Trans>
            {' · '}
            {/* jsx-text-ok: cockpit unit annunciation, as on the loadout editor's gross weight */}
            {weight} {unit}
          </th>
        </tr>
      </thead>
      <tbody>
        {table.rows.map((row) => {
          const read = reading(
            table,
            row.cells,
            flown.mass,
            flown.altitude,
            knot
          )
          return (
            <tr
              key={row.id}
              className='border-border/40 border-b border-dashed last:border-0'
            >
              <td className='py-1.5 pr-3'>{LABELS[row.id]}</td>
              <td className='px-3 py-1.5 text-right whitespace-nowrap tabular-nums'>
                {read === 'vertical' ? (
                  <Trans>Vertical</Trans>
                ) : read === null ? (
                  '—'
                ) : read.light === read.heavy ? (
                  formatNumber(read.figure)
                ) : (
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <span>{formatNumber(read.figure)}</span>
                    </TooltipTrigger>
                    <TooltipContent className='tabular-nums'>
                      {formatNumber(read.light)}-{formatNumber(read.heavy)}
                    </TooltipContent>
                  </Tooltip>
                )}
              </td>
            </tr>
          )
        })}
        {table.worked?.map((row) => (
          <tr
            key={row.id}
            className='border-border/40 border-b border-dashed last:border-0'
          >
            <td className='py-1.5 pr-3'>{LABELS[row.id]}</td>
            <td className='px-3 py-1.5 text-right whitespace-nowrap tabular-nums'>
              {formatNumber(row.figure(flown.mass, flown.altitude))}
              {row.unit && ` ${row.unit}`}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export function ReferenceDialog({
  flown,
  onClose,
}: {
  flown: Flown
  onClose: () => void
}) {
  const aircraft = title(flown.aircraft)
  const { speed } = scales(flown.aircraft)
  return (
    <ResponsiveDialog
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
    >
      <ResponsiveDialogContent
        className='sm:max-w-lg'
        aria-describedby={undefined}
      >
        <ResponsiveDialogHeader>
          <ResponsiveDialogTitle>
            <Trans>{aircraft} reference</Trans>
          </ResponsiveDialogTitle>
        </ResponsiveDialogHeader>
        <div className='overflow-x-auto'>
          <ReferenceTable flown={flown} />
        </div>
        <div className='text-muted-foreground space-y-1 text-xs leading-relaxed'>
          <p>
            <Trans>
              Speeds in {speed}. Data derived experimentally in-game. Any
              differences from the real aircraft reflect simulator flight model
              errors.
            </Trans>
          </p>
        </div>
      </ResponsiveDialogContent>
    </ResponsiveDialog>
  )
}
