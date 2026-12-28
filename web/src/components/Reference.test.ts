// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { createElement, type ReactNode } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { i18n } from '@lingui/core'
import { I18nProvider } from '@lingui/react'
import { describe, expect, it, vi } from 'vitest'
import { SPEEDS } from '../game/speeds'

// The reference's table rendered on its own, as MissionSetup.test.ts renders the
// menu: no page for lib/web's theme provider to read.
vi.mock('@mochi/web/context/theme-provider.tsx', () => ({ ThemeProvider: ({ children }: { children: ReactNode }) => children, useTheme: () => ({ theme: 'light', setTheme: () => {} }) }))
// A tooltip's content portals only once hovered: drawn here in place, marked, so
// the test reads what the hover would show apart from what the cell shows.
vi.mock('@mochi/web/components/ui/tooltip', () => ({
  Tooltip: ({ children }: { children: ReactNode }) => children,
  TooltipTrigger: ({ children }: { children: ReactNode }) => children,
  TooltipContent: ({ children }: { children: ReactNode }) => createElement('span', { 'data-hover': '' }, children),
}))
// The F/A-18C's table as these tests read it, their own: a survey changes the game's.
vi.mock('../game/speeds', async (original) => {
  const real = await original<typeof import('../game/speeds')>()
  const fa18c: import('../game/speeds').Table = {
    weights: [11200, 15600],
    altitudes: [30, 4572, 9144],
    rows: [
      { id: 'vx-mil', cells: [[186, 318], [270, 337], [284, 343]] },
      { id: 'vx-ab', cells: ['vertical', [229, 219], [192, 259]] },
      { id: 'vy-mil', cells: [[562, 576], [445, 387], [342, 348]] },
      { id: 'vy-ab', cells: [[600, 530], [463, 475], [354, 273]] },
      { id: 'vyse', cells: [[359, 433], [366, 232], [178, 199]] },
      { id: 'glide', cells: [[223, 263], [225, 266], [229, 274]] },
      { id: 'corner', cells: [[339, 386], [337, 392], [336, 340]] },
      { id: 'sustained', cells: [[373, 470], [408, 437], [326, 328]] },
      { id: 'tightest', cells: [[167, 196], [173, 197], [186, 201]] },
      { id: 'vs1', cells: [[159, 186], [159, 187], [161, 191]] },
      { id: 'vs0', cells: [[110, 126], [108, 126], null] },
      { id: 'vapp', cells: [[126, 148], [126, 147], null] },
      { id: 'vne', cells: [[739, 739], [777, 777], [804, 804]] },
    ],
  }
  return { ...real, SPEEDS: { ...real.SPEEDS, fa18c } }
})
const { referable, ReferenceTable } = await import('./Reference')

i18n.load('en', {})
i18n.activate('en')
const table = (flown: Parameters<typeof ReferenceTable>[0]['flown']) =>
  renderToStaticMarkup(createElement(I18nProvider, { i18n }, createElement(ReferenceTable, { flown })))
const cells = (shown: string) =>
  [...shown.matchAll(/<td[^>]*>(.*?)<\/td>/g)].map((m) => m[1].replace(/<span data-hover="">.*?<\/span>/g, '').replace(/<[^>]+>/g, ''))
const hovers = (shown: string) =>
  [...shown.matchAll(/<td[^>]*>(.*?)<\/td>/g)].map((m) => m[1].match(/<span data-hover="">(.*?)<\/span>/)?.[1].replace(/<[^>]+>/g, '') ?? null)
// AIR_CANVAS_SOURCE and AIR_SETUP_SOURCE point a negative control at scratch copies.
const canvas = readFileSync(process.env.AIR_CANVAS_SOURCE ?? fileURLToPath(new URL('./GameCanvas.tsx', import.meta.url)), 'utf8')
const setup = readFileSync(process.env.AIR_SETUP_SOURCE ?? fileURLToPath(new URL('./MissionSetup.tsx', import.meta.url)), 'utf8')

describe('the speeds reference', () => {
  it("shows one column at the jet's altitude and weight, each speed for them, the light and heavy jet's on hover", () => {
    const shown = table({ aircraft: 'fa18c', mass: 13400, altitude: 30 })
    expect(shown).toMatch(/<th[^>]*>100 AMSL · 29,540 lb<\/th>/) // 30 m to the ten feet, 13,400 kg to the ten pounds
    const read = cells(shown)
    expect(read.slice(4, 6)).toEqual(['Best climb (Vy, 100% thrust)', '569'])
    expect(read.slice(6, 8)).toEqual(['Best climb (Vy, afterburner)', '564'])
    expect(read.slice(2, 4)).toEqual(['Steepest climb (Vx, afterburner)', 'Vertical'])
    expect(read).toHaveLength(26)
    const hover = hovers(shown)
    expect(hover.slice(4, 8)).toEqual([null, '562-576', null, '600-530'])
    expect(hover[3]).toBeNull() // Vertical has no range
    expect(read.slice(24, 26)).toEqual(['Never exceed (Vne)', '739'])
    expect(hover[25]).toBeNull() // the same at either weight: no range to show
  })

  it("reads km/h, metres and kilograms for a cockpit that counts in kilometres, as the Su-57's", () => {
    const tables = SPEEDS as Record<string, (typeof SPEEDS)[string]>, own = tables.su57
    tables.su57 = SPEEDS.fa18c // its own table's figures are not what is tested here
    try {
      const shown = table({ aircraft: 'su57', mass: 13380, altitude: 3004 })
      expect(shown).toMatch(/<th[^>]*>3,000 m AMSL · 13,380 kg<\/th>/)
      const [knots] = cells(table({ aircraft: 'fa18c', mass: 13380, altitude: 3004 })).slice(-1).map((s) => Number(s.replace(/,/g, '')))
      const [figure] = cells(shown).slice(-1).map((s) => Number(s.replace(/,/g, '')))
      expect(knots).toBeGreaterThan(500)
      expect(Math.abs(figure - knots * 1.852)).toBeLessThan(1.5)
    } finally {
      if (own) tables.su57 = own
      else delete tables.su57
    }
  })

  it("reads the J-20's own table, in km/h, metres and kilograms", () => {
    const shown = table({ aircraft: 'j20', mass: 24000, altitude: 30 })
    expect(shown).toMatch(/<th[^>]*>30 m AMSL · 24,000 kg<\/th>/)
    expect(cells(shown)).toHaveLength(26)
    expect(cells(shown).slice(-2)).toEqual(['Never exceed (Vne)', '1,404']) // 758 knots
  })

  it('reads high up, where the landing configuration was not flown', () => {
    const read = cells(table({ aircraft: 'fa18c', mass: 11200, altitude: 9144 }))
    expect(table({ aircraft: 'fa18c', mass: 11200, altitude: 9144 })).toMatch(/<th[^>]*>30,000 AMSL · 24,690 lb<\/th>/)
    expect(read.slice(20, 24)).toEqual(['Stall, landing config (Vs0)', '—', 'Approach, on-speed (Vapp)', '—'])
  })

  it.skipIf(!SPEEDS.rafale)('reads the weight in the unit the aircraft is flown by, and names the one flown', () => { // until its table is in
    const shown = table({ aircraft: 'rafale', mass: 12000, altitude: 30 })
    expect(shown).toMatch(/<th[^>]*>100 AMSL · 12,000 kg<\/th>/)
    expect(cells(shown)).toHaveLength(26)
    const source = readFileSync(fileURLToPath(new URL('./Reference.tsx', import.meta.url)), 'utf8')
    expect(source).toContain('const aircraft = title(flown.aircraft)')
    expect(source).toContain('<Trans>{aircraft} reference</Trans>')
  })

  it("shows a helicopter's own rows, its limits by altitude and its hover ceiling by weight in feet", () => {
    const shown = table({ aircraft: 'h125', mass: 1657, altitude: 3048 })
    expect(shown).toMatch(/<th[^>]*>10,000 AMSL · 1,660 kg<\/th>/)
    expect(cells(shown)).toEqual(['Best climb (Vy)', '46', 'Best glide (engine out)', '85', 'Slowest descent (engine out)', '48', 'Never exceed (Vne)', '125', 'Never exceed (engine out)', '95', 'Hover ceiling', '22,700 ft'])
    expect(referable({ aircraft: 'h125', mass: 1657, altitude: 30 })).toBe(true)
  })

  it('offers a reference only for an aircraft the survey has flown, and none in a replay', () => {
    expect(referable({ aircraft: 'fa18c', mass: 13400, altitude: 30 })).toBe(true)
    expect(referable({ aircraft: 'f16', mass: 9000, altitude: 30 })).toBe(false)
    expect(referable(null)).toBe(false) // the engine gives none in a replay
    expect(table({ aircraft: 'f16', mass: 9000, altitude: 30 })).toBe('')
  })

  it("opens from the pause menu, read for the jet afresh, with the keyboard kept from the jet; the main menu has none", () => {
    expect(canvas).toContain('setFlown(menu ? (handleRef.current?.reference() ?? null) : null)')
    expect(canvas).toMatch(/\{referable\(flown\) && \(\n\s*<Button[^]*?onClick=\{\(\) => setReference\(handleRef\.current\?\.reference\(\) \?\? flown\)\}[^]*?<Trans>Reference<\/Trans>/)
    expect(canvas).toMatch(/\{referable\(reference\) && \(\n\s*<ReferenceDialog\n\s*flown=\{reference\}/)
    expect(canvas).toContain('const dialog = settings || reference !== null\n  useEffect(() => {\n    if (!dialog) return\n    const fence')
    expect(setup).not.toMatch(/Reference/)
  })

  it("closes a dialog over the pause menu on Escape and leaves the menu: the fence outlasts the key that closed it", () => {
    expect(canvas).toMatch(/    return \(\) => \{\n      window\.setTimeout\(\(\) => \{\n        document\.removeEventListener\('keydown', fence\)\n        document\.removeEventListener\('keyup', fence\)\n        window\.removeEventListener\('keydown', padFence, \{ capture: true \}\)\n        window\.removeEventListener\('keyup', padFence, \{ capture: true \}\)\n      \}\)\n    \}\n  \}, \[dialog\]\)/)
  })
})
