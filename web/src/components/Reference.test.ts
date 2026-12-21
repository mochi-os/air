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
    expect(read.slice(6, 8)).toEqual(['Best climb (Vy, afterburner)', '565'])
    expect(read.slice(2, 4)).toEqual(['Steepest climb (Vx, afterburner)', 'Vertical'])
    expect(read).toHaveLength(26)
    const hover = hovers(shown)
    expect(hover.slice(4, 8)).toEqual([null, '562-576', null, '600-530'])
    expect(hover[3]).toBeNull() // Vertical has no range
    expect(read.slice(24, 26)).toEqual(['Never exceed (Vne)', '739'])
    expect(hover[25]).toBeNull() // the same at either weight: no range to show
  })

  it('reads high up, where the landing configuration was not flown', () => {
    const read = cells(table({ aircraft: 'fa18c', mass: 11200, altitude: 9144 }))
    expect(table({ aircraft: 'fa18c', mass: 11200, altitude: 9144 })).toMatch(/<th[^>]*>30,000 AMSL · 24,690 lb<\/th>/)
    expect(read.slice(20, 24)).toEqual(['Stall, landing config (Vs0)', '—', 'Approach, on-speed (Vapp)', '—'])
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
