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
import { DEFAULT_CONFIG, type MissionConfig } from '../lib/config'
import { develop } from '../lib/developer'

// The mapping tabs rendered on their own, as MissionSetup.test.ts renders the menu.
vi.mock('@mochi/web/context/theme-provider.tsx', () => ({ ThemeProvider: ({ children }: { children: ReactNode }) => children, useTheme: () => ({ theme: 'light', setTheme: () => {} }) }))
vi.mock('@mochi/web', async (original) => ({ ...(await original<object>()), createAppClient: () => ({}) }))
vi.mock('../lib/config-store', async (original) => ({ ...(await original<object>()), useIdentityName: () => '' }))
vi.mock('../game/ground', async (original) => ({ ...(await original<object>()), available: () => false })) // read from the page's address
// AIR_SETTINGS_MODULE renders a negative control's copy of SettingsDialog.tsx instead.
const { JoystickPanel, KeysPanel } = (await import(/* @vite-ignore */ process.env.AIR_SETTINGS_MODULE ?? './SettingsDialog')) as typeof import('./SettingsDialog')

i18n.load('en', {})
i18n.activate('en')
type Order = 'function' | 'binding'
const render = (panel: typeof KeysPanel, config: MissionConfig, order: Order) =>
  renderToStaticMarkup(createElement(I18nProvider, { i18n }, createElement(panel, { config, set: () => {}, order, onOrder: () => {} })))
// By key: each row's caps and the control each chooses, in the order the tab lists them
const picked = (row: string) => [...row.matchAll(/data-slot="select-value"[^>]*>([^<]*)</g)].map((m) => m[1])
// a cap as the player reads it: the markup escapes ' " & < and >
const unescaped = (text: string) =>
  text.replace(/&(#x27|quot|lt|gt|amp);/g, (_, name: string) => ({ '#x27': "'", quot: '"', lt: '<', gt: '>', amp: '&' })[name] ?? name)
const keyRows = (shown: string) =>
  shown
    .split(' data-key=')
    .slice(1)
    .map((row) => {
      const caps = [...row.matchAll(/<kbd[^>]*>([^<]*)<\/kbd>/g)].map((m) => unescaped(m[1]))
      return caps.map((cap, index) => [cap, picked(row)[index]])
    })
// By button: each row's button, then what its press and its hold choose
const buttonRows = (shown: string) =>
  shown
    .split(' data-button=')
    .slice(1)
    .map((row) => [row.match(/<span class="w-20[^"]*">([^<]*)</)?.[1], ...picked(row)])
// AIR_SETTINGS_SOURCE points a negative control at a scratch copy.
const settings = readFileSync(process.env.AIR_SETTINGS_SOURCE ?? fileURLToPath(new URL('./SettingsDialog.tsx', import.meta.url)), 'utf8')

describe('the mapping tabs, by function or key by key and button by button', () => {
  it('lists the Keys tab under its function headings, or each key in use with what it works alone and with Shift', () => {
    const grouped = render(KeysPanel, DEFAULT_CONFIG, 'function')
    expect(grouped).toContain('>Flight<')

    const keyed = render(KeysPanel, DEFAULT_CONFIG, 'binding')
    expect(keyed).not.toContain('>Flight<')
    const rows = keyRows(keyed)
    expect(rows.slice(0, 2)).toEqual([
      [['A', 'Roll left'], ['Shift+A', 'None']],
      [['B', 'Wheel brakes'], ['Shift+B', 'Parking brake']],
    ])
    expect(rows).toContainEqual([['\\', 'Radio']]) // bound by the character, so no Shift
    expect(rows).toContainEqual([['Enter', 'Launch (catapult) and Acquire target'], ['Shift+Enter', 'Launch bar']]) // a shared key names both
    const caps = rows.map((row) => row[0][0])
    expect(new Set(caps).size).toBe(caps.length) // each key once
    const kind = (cap: string) => (/^[A-Z]$/.test(cap) ? 0 : /^\d$/.test(cap) ? 1 : /^F\d+$/.test(cap) ? 2 : cap.length === 1 ? (/[←→↑↓]/.test(cap) ? 4 : 3) : 5)
    expect(caps.map(kind)).toEqual([...caps.map(kind)].sort((a, b) => a - b))
    // every control on a key is on exactly one row
    const chosen = rows.flatMap((row) => row.map(([, name]) => name)).filter((name) => name !== 'None')
    expect(chosen.join('|')).toContain('Landing gear')
    expect(new Set(chosen).size).toBe(chosen.length)
  })

  it('lists a control where the player put it, and a key only while a control is on it', () => {
    const rows = keyRows(render(KeysPanel, { ...DEFAULT_CONFIG, keys: { gear: 'Shift+KeyA', 'tone.silence': 'None' } }, 'binding'))
    expect(rows[0]).toEqual([['A', 'Roll left'], ['Shift+A', 'Landing gear']])
    expect(rows.map((row) => row[0][0])).not.toContain('G') // nothing left on G or Shift+G
    expect(render(KeysPanel, DEFAULT_CONFIG, 'binding')).toContain('>Add key<') // any other key, from a press of it
    expect(render(KeysPanel, DEFAULT_CONFIG, 'function')).not.toContain('>Add key<')
  })

  it("lists the Joystick tab's buttons under their functions, or each button with what its press and its hold work", () => {
    const buttons = { gear: '2', fire: '0', 'brake.wheel': '0', flares: '1:hold', 'radar.mode': '1' }
    const config = { ...DEFAULT_CONFIG, joystick: 'test', sticks: { test: { axes: {}, buttons } } } as MissionConfig
    const rows = buttonRows(render(JoystickPanel, config, 'binding'))
    expect(rows.slice(0, 4)).toEqual([
      ['Button 1', 'Wheel brakes and Fire weapon', 'None'], // a pair sharing a button names both
      ['Button 2', 'Radar mode (RWS/TWS)', 'Countermeasures'],
      ['Button 3', 'Landing gear', 'None'],
      ['Button 4', 'None', 'None'],
    ])
    expect(rows).toHaveLength(24) // a stick's buttons, none connected
    const far = { ...config, sticks: { test: { axes: {}, buttons: { ...buttons, gear: '29' } } } } as MissionConfig
    expect(buttonRows(render(JoystickPanel, far, 'binding'))[29]).toEqual(['Button 30', 'Landing gear', 'None']) // past them, still listed
    expect(render(JoystickPanel, config, 'function')).toContain('>Flight<')
  })

  it("offers the collective's sense where a helicopter may be flown, on until it is turned off", () => {
    const row = (config: MissionConfig) => /Helicopter collective reverses throttle[\s\S]*?aria-checked="(\w+)"/.exec(render(JoystickPanel, config, 'function'))?.[1]
    expect(row(DEFAULT_CONFIG)).toBeUndefined()
    develop(true)
    expect([row(DEFAULT_CONFIG), row({ ...DEFAULT_CONFIG, collective: false })]).toEqual(['true', 'false'])
    develop(false)
  })

  it('offers the view beside each search, one choice for both tabs, kept between visits', () => {
    expect(settings).toContain("const [order, setOrder] = useShellStorage<Order>(ORDER_STORAGE, 'function')")
    expect(settings.match(/order=\{order\}\n\s+onOrder=\{setOrder\}/g)).toHaveLength(2)
    expect(settings).toContain("binding={t({ message: 'Key', context: 'sort order' })}")
    expect(settings).toContain("binding={t({ message: 'Button', context: 'sort order' })}")
  })
})
