// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { createElement, type ReactNode } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { i18n } from '@lingui/core'
import { I18nProvider } from '@lingui/react'
import { describe, expect, it, vi } from 'vitest'

// The loading page rendered on its own, as MissionSetup.test.ts renders the
// menu: no page for lib/web's theme provider to read.
vi.mock('@mochi/web/context/theme-provider.tsx', () => ({ ThemeProvider: ({ children }: { children: ReactNode }) => children, useTheme: () => ({ theme: 'light', setTheme: () => {} }) }))
const { Loading } = await import('./Loading')

i18n.load('en', {})
i18n.activate('en')
const page = (props: Parameters<typeof Loading>[0]) =>
  renderToStaticMarkup(createElement(I18nProvider, { i18n }, createElement(Loading, props))).replace(/&#x27;/g, "'")
const root = (shown: string) => /^<div class="([^"]*)"/.exec(shown)![1].split(' ')

describe('the loading page', () => {
  it('says it is loading and how far it has gone, on a dark page with the pointer hidden', () => {
    const shown = page({ mode: 'flight', progress: 40 })
    expect(shown).toMatch(/<h1[^>]*>Loading 40%<\/h1>/)
    expect(shown).toContain('role="progressbar"')
    expect(root(shown)).toEqual(expect.arrayContaining(['dark', 'bg-background', 'cursor-none'])) // the theme's dark palette, whatever the player's theme
    expect(shown).not.toContain('<button')
  })

  it('starts empty at 0%, never a bar of unknown length, until the engine first reports', () => {
    const shown = page({ mode: 'flight' })
    expect(shown).toMatch(/<h1[^>]*>Loading 0%<\/h1>/)
    expect(shown).toContain('aria-valuenow="0"')
  })

  it.each([
    ['carrier', "Couldn't download the carrier: 404 carrier.glb", 'flight', 'Exit mission'],
    ['aircraft', "Couldn't download the aircraft: 404 carrier.glb", 'match', 'Exit match'],
    ['map', "Couldn't download the map: 404 carrier.glb", 'flight', 'Exit mission'],
    ['core', "The flight model didn't start: 404 carrier.glb", 'replay', 'Exit play'],
    ['stalled', 'The download stopped', 'flight', 'Exit mission'],
  ] as const)('names a %s failure and offers the way back, the pointer shown', (part, said, mode, exit) => {
    const shown = page({ mode, failure: { part, detail: part === 'stalled' ? '' : '404 carrier.glb' } })
    expect(shown).toContain(`<p>${said}</p>`)
    expect(shown).toMatch(new RegExp(`<button[^>]*>.*${exit}</button>`))
    expect(shown).not.toContain('role="progressbar"')
    expect(root(shown)).toContain('dark')
    expect(root(shown)).not.toContain('cursor-none')
  })
})
