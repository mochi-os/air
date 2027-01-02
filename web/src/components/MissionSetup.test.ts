// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { createElement, useState, type ReactNode } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { i18n } from '@lingui/core'
import { I18nProvider } from '@lingui/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { develop } from '../lib/developer'
import { propellers } from '../game/aircraft'
import type { Programme } from '../game/countermeasures'

// The main menu (MissionSetup.tsx) and the loadout editor its pages open,
// rendered on their own: no page (lib/web's theme provider reads the page's
// root element as it loads), no router round them, no WebGL to probe, no
// server to call and no flight core built.
vi.mock('@mochi/web/context/theme-provider.tsx', () => ({ ThemeProvider: ({ children }: { children: ReactNode }) => children, useTheme: () => ({ theme: 'light', setTheme: () => {} }) }))
vi.mock('@mochi/web', async (original) => ({ ...(await original<object>()), createAppClient: () => ({}) }))
vi.mock('../lib/config-store', async (original) => ({ ...(await original<object>()), useIdentityName: () => '' }))
vi.mock('@tanstack/react-router', async (original) => ({
  ...(await original<object>()),
  Link: ({ to, search, className, children }: { to: string; search: (previous: Record<string, unknown>) => Record<string, unknown>; className: string; children: ReactNode }) =>
    createElement('a', { href: to, className, 'data-search': JSON.stringify(search({ view: 'hud' })) }, children),
  useNavigate: () => () => {},
}))
// No core has a catalogue to give, as before it has loaded
vi.mock('../game/flight', async (original) => ({ ...(await original<object>()), flight_catalog: () => null }))
vi.mock('../lib/graphics', async (original) => ({ ...(await original<object>()), diagnose: () => null }))
vi.mock('../assets/flight.wasm?url', () => ({ default: 'flight.wasm' }))
vi.mock('../assets/wasm_exec.js?url', () => ({ default: 'wasm_exec.js' }))
// AIR_SETUP_MODULE, AIR_PARTS_MODULE and AIR_CONFIG_MODULE run a negative control's copy of one instead.
const { fetch_preview, MissionSetup, Weight } = (await import(/* @vite-ignore */ process.env.AIR_SETUP_MODULE ?? './MissionSetup')) as typeof import('./MissionSetup')
const { MenuPage, SplitRow } = (await import(/* @vite-ignore */ process.env.AIR_PARTS_MODULE ?? './menu-parts')) as typeof import('./menu-parts')
const { FeedbackDialog } = await import('./Feedback')
const { SettingsDialog } = await import('./SettingsDialog')
const { Multiplayer } = await import('./Multiplayer')
const { DEFAULT_CONFIG, arm } = await import('../lib/config')
const { launch_of } = (await import(/* @vite-ignore */ process.env.AIR_CONFIG_MODULE ?? '../lib/config')) as typeof import('../lib/config')
const countermeasures = await import('../game/countermeasures')
const { bots, FUEL, PRESETS } = await import('../game/stores')
const { DropdownMenuItem, DropdownMenuTrigger, SelectItem } = await import('@mochi/web')
const fleet = await import('../game/aircraft')
const { CATALOGUE, STANDARD } = fleet
const { MoreHorizontal } = await import('lucide-react')
type MissionConfig = typeof DEFAULT_CONFIG

// Development features as config has it, which the page's settings hook hands on (lib/config-store.ts)
afterEach(() => develop(false))

// A component run as React runs it, under a probe that draws none of it: each
// render is the tree of elements it returns, its buttons' handlers there to
// press, and a handler pressed while the probe renders is a click it takes
// before its next render (React renders a component again at once when its own
// state changes as it renders). What a part shows is its element rendered to
// markup, in English: no catalogue is loaded.
i18n.load('en', {})
i18n.activate('en')
type Element = { type: unknown; props: Record<string, unknown> }
const element = (node: unknown): node is Element => !!node && typeof node === 'object' && 'type' in node && 'props' in node
// every element of a tree, those its props hold (a page's title and footer) included
const elements = (node: unknown): Element[] => (Array.isArray(node) ? node.flatMap(elements) : element(node) ? [node, ...Object.values(node.props).flatMap(elements)] : [])
const markup = (node: unknown) => renderToStaticMarkup(createElement(I18nProvider, { i18n }, node as ReactNode))
const text = (node: unknown) => markup(node).replace(/<[^>]+>/g, '')
const named = (node: Element, name: string) => (node.type as { name?: string }).name === name
// probe renders component with props at an address whose query is search, pressing presses[k] on its k-th render:
// the trees it returned
function probe(component: unknown, props: object, search = '', ...presses: ((tree: Element) => void)[]): Element[] {
  const trees: Element[] = []
  function Probe() {
    const tree = (component as (props: object) => Element)(props)
    trees.push(tree)
    presses[trees.length - 1]?.(tree)
    return null
  }
  vi.stubGlobal('window', { location: { search } })
  try {
    renderToStaticMarkup(createElement(I18nProvider, { i18n }, createElement(Probe)))
  } finally {
    vi.unstubAllGlobals()
  }
  return trees
}
// routed flies the menu on a config at an address (a task's fly page, or the menu's own for null), pressing as
// it goes: each render, what the menu asked of the page in order (a config changed, a flight started), the config
// each change handed it, and where it moved the address (to a task's fly page, back from it), which the route
// answers by showing that page or none
function routed(config: MissionConfig, at: MissionConfig['task'] | null, ...presses: ((tree: Element) => void)[]) {
  return loading(true, config, at, ...presses)
}
// loading is routed with config/load answered (settled) or not yet
function loading(settled: boolean, config: MissionConfig, at: MissionConfig['task'] | null, ...presses: ((tree: Element) => void)[]) {
  const asked: string[] = [], changed: MissionConfig[] = [], moved: string[] = []
  const props = { config, settled, onChange: (next: MissionConfig) => { asked.push('change'); changed.push(next) }, tab: 'general', onTabChange: () => {}, onStart: () => asked.push('start'), onJoin: () => {} }
  function Routed(props: object) {
    const [page, setPage] = useState(at)
    const onPage = (task: MissionConfig['task']) => { moved.push(task); setPage(task) }
    const onBack = () => { moved.push('back'); setPage(null) }
    return (MissionSetup as (props: object) => Element)({ ...props, page, onPage, onBack })
  }
  return { renders: probe(Routed, props, '', ...presses), asked, changed, moved }
}
// menu flies the menu from its own address
const menu = (config: MissionConfig, ...presses: ((tree: Element) => void)[]) => routed(config, null, ...presses)
// the menu's buttons, two to a row, and what is open over it
const tiles = (tree: Element) => elements(tree).find((e) => String(e.props.className).split(' ').includes('grid-cols-2'))!.props.children as Element[]
const opened = (tree: Element) =>
  elements(tree).flatMap((e) =>
    e.type === MenuPage && e.props.open ? [text(e.props.title)] : e.type === FeedbackDialog && e.props.open ? ['feedback'] : e.type === SettingsDialog && e.props.open ? ['settings'] : named(e, 'ServerFlow') ? ['server'] : []
  )
const page = (tree: Element) => elements(tree).find((e) => e.type === MenuPage)!
// the page's own Fly, the one button its footer holds (found without drawing it: a press runs as the probe renders)
const fly = (tree: Element) => elements(page(tree).props.footer).find((e) => typeof e.props.onClick === 'function')!
const press = (tile: number) => (tree: Element) => (tiles(tree)[tile].props.onOpen as () => void)()
// the tile of the config's own task, which opens the fly page asking nothing of the route
const own = (config: MissionConfig) => press(config.task === 'joust' ? 1 : 0)
const unset = { ...DEFAULT_CONFIG, sharing: undefined }

describe('the main menu', () => {
  it('opens with Free flight and Joust against bot side by side, each opening the fly page on its task, which it shows without asking it again', () => {
    const [first] = menu(unset).renders
    const shown = tiles(first).slice(0, 2)
    expect(shown.map(text)).toEqual(['Free flight', 'Joust against bot'])
    expect(shown.map((tile) => /lucide-(plane|crosshair)\b/.exec(markup(tile))?.[1])).toEqual(['plane', 'crosshair'])
    expect(opened(first)).toEqual([]) // nothing over the menu as it opens
    for (const task of ['free', 'joust'] as const) {
      const config = { ...DEFAULT_CONFIG, task }
      // its own tile: the fly page, titled with the task, and nothing saved
      const flown = menu(config, own(config))
      expect(flown.renders.map(opened), task).toEqual([[], [task === 'joust' ? 'Joust against bot' : 'Free flight']])
      expect(flown.asked, task).toEqual([])
      // the other tile: the fly page, and the task saved as the player's
      const other = menu(config, press(task === 'joust' ? 0 : 1))
      expect(other.renders.map((tree) => !!page(tree).props.open), task).toEqual([false, true])
      expect(other.changed, task).toEqual([{ ...config, task: task === 'joust' ? 'free' : 'joust' }])
      // and the page holds no task to choose: its first control is the task's own
      const panel = page(flown.renders[1]).props.children as Element
      const controls = elements(probe(panel.type, panel.props)[0])
      expect(controls.some((e) => (e.props.options as { value: string }[] | undefined)?.some((o) => o.value === 'joust')), task).toBe(false)
      expect(controls.some((e) => named(e, 'StartPosition')), task).toBe(task === 'free')
    }
  })

  it('sets a flight up on a page, not a dialog: the whole screen, a way back, the content scrolling and Fly kept at the foot', () => {
    const shut = () => {}
    const props = { open: true, onClose: shut, title: 'Free flight', footer: createElement('button', null, 'Fly'), children: createElement('p', null, 'body') }
    expect(markup(createElement(MenuPage, props))).toMatch(
      /^<div class="bg-background fixed inset-0 z-50 flex flex-col"><div class="min-h-0 flex-1 overflow-y-auto">.*<button [^>]*aria-label="Back".*<h2[^>]*>Free flight<\/h2><\/div><p>body<\/p><\/div><\/div><div class="border-border border-t"><div [^>]*><button>Fly<\/button><\/div><\/div><\/div>$/
    )
    const [tree] = probe(MenuPage, props)
    expect(elements(tree).find((e) => e.props['aria-label'] === 'Back')!.props.onClick).toBe(shut) // back to the menu
    expect(probe(MenuPage, { ...props, open: false })).toEqual([null])
  })

  it("lays the fly page out with the player's own aircraft and its loadout in its first column and the start and the conditions in its second", () => {
    const config = { ...DEFAULT_CONFIG, task: 'free' as const }
    const panel = page(menu(config, own(config)).renders[1]).props.children as Element
    const controls = elements(probe(panel.type, panel.props)[0])
    const at = (found: (e: Element) => boolean) => controls.findIndex(found)
    const loadout = at((e) => named(e, 'Armed'))
    const start = at((e) => named(e, 'StartPosition'))
    const conditions = at((e) => named(e, 'Conditions'))
    expect([loadout, start, conditions].every((k) => k >= 0)).toBe(true)
    expect(loadout).toBeLessThan(start)
    expect(start).toBeLessThan(conditions)
    // the panel's two children are its two columns, the loadout's the first
    const columns = probe(panel.type, panel.props)[0].props.children as Element[]
    expect(columns.length).toBe(2)
    expect(columns.map((column) => elements(column).some((e) => named(e, 'Armed')))).toEqual([true, false])
    expect(String((elements(probe(panel.type, panel.props)[0])[0]).props.className)).toContain('lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]') // the loadout's the wider
  })

  it("sets the player's own aircraft right under its picture, on the fly page and a match's loadout page alike, its names in order", () => {
    const config = { ...DEFAULT_CONFIG, task: 'joust' as const }
    const panel = page(menu(config, own(config)).renders[1]).props.children as Element
    const server = elements(menu(config, press(2)).renders[1]).find((e) => named(e, 'ServerFlow'))!
    const lobby = elements(probe(server.type, server.props, '?server=w.example')[0]).find((e) => e.type === Multiplayer)!
    const match = (lobby.props.loadout as (match: object) => Element)({ parameters: {} })
    for (const tree of [probe(panel.type, panel.props)[0], match]) {
      const armed = elements(tree).find((e) => named(e, 'Armed'))!
      const [armament] = probe(armed.type, armed.props)
      const parts = elements(probe(armament.type, armament.props)[0])
      const picture = parts.findIndex((e) => named(e, 'Portrait'))
      expect(picture).toBeGreaterThanOrEqual(0)
      const under = parts.slice(picture + 1).find((e) => typeof e.type !== 'string')!
      expect(named(under, 'AircraftChoice')).toBe(true)
      expect(under.props.value).toBe(config.aircraft)
    }
    const choice = elements(probe(panel.type, panel.props)[0]).find((e) => named(e, 'AircraftChoice'))!
    const listed = (offered: unknown, value: string) => elements(probe(choice.type, { ...choice.props, offered, value })[0]).find((e) => named(e, 'Picker'))!.props as { value: string; options: { value: string; label: string }[] }
    const every = listed(CATALOGUE, 'su57')
    expect(every.options.map((o) => o.label)).toEqual(['A-10C Thunderbolt II', 'F-16C Block 52 Fighting Falcon', 'F-16C Block 52+ Fighting Falcon', 'F-22A Raptor', 'F-35A Lightning II', 'F-35B Lightning II V/STOL', 'F-35C Lightning II CATOBAR', 'F/A-18C Hornet', 'H125', 'J-15T Flying Shark', 'J-20', 'J-35', 'Rafale EH', 'SR22', 'SR22T', 'Su-57 Felon', 'Typhoon FGR4'])
    expect(every.value).toBe('su57')
    expect(listed(CATALOGUE, 'no such jet').value).toBe(STANDARD) // the one flown for it (aircraft.ts asked), not the list's first
  })

  // The engagement sets both jets' weapons (#358): the player's loadout is shown and offered as it will fly, and
  // an aircraft with no gun is offered to neither side of a joust of guns alone.
  it('offers three engagements, each with the stores and the aircraft it flies', () => {
    const joust = (config: Partial<MissionConfig>) => {
      develop(config.developer)
      const whole = { ...DEFAULT_CONFIG, task: 'joust' as const, ...config }
      const flown = menu(whole, own(whole))
      const panel = page(flown.renders[1]).props.children as Element
      const parts = elements(probe(panel.type, panel.props)[0])
      const chosen = parts.find((e) => named(e, 'Engagement'))!
      const engagement = elements(probe(chosen.type, chosen.props)[0]).find((e) => named(e, 'Picker'))!
      const armed = parts.find((e) => named(e, 'Armed'))!
      const [armament] = probe(armed.type, armed.props)
      const editor = probe(armament.type, armament.props)[0]
      const offered = new Set(elements(editor).filter((e) => e.type === SelectItem).map((e) => String(e.props.value)))
      return { flown, parts, engagement, armed, offered, choices: [armed.props.choice as Element, parts.filter((e) => named(e, 'AircraftChoice')).slice(-1)[0]] }
    }
    const { flown, engagement } = joust({ duel: 'merge' })
    expect(engagement.props.value).toBe('merge')
    expect((engagement.props.options as { value: string; label: ReactNode }[]).map((o) => [o.value, text(o.label)])).toEqual([
      ['guns', 'Gun dogfight, weapons disabled until merge'],
      ['merge', 'Missile dogfight, weapons disabled until merge'],
      ['bvr', 'Beyond visual range combat, weapons available immediately'],
    ])
    // the closed control has room for the name alone
    expect((engagement.props.options as { chosen: ReactNode }[]).map((o) => text(o.chosen))).toEqual(['Gun dogfight', 'Missile dogfight', 'Beyond visual range combat'])
    expect(text(elements(probe(engagement.type, engagement.props)[0]).find((e) => named(e, 'SelectValue'))!.props.children)).toBe('Missile dogfight')
    ;(engagement.props.onChange as (value: string) => void)('guns')
    expect(flown.changed.slice(-1)[0].duel).toBe('guns')
    // a loadout of everything, held to each
    const missiles = (offered: Set<string>) => [offered.has('9m'), offered.has('120c')]
    expect((['guns', 'merge', 'bvr'] as const).map((duel) => missiles(joust({ duel, stores: PRESETS.fox3 }).offered))).toEqual([[false, false], [true, false], [true, true]])
    // guns alone: no bomb and no empty pylon, but one aboard reads as it is, to be changed
    const offered = (duel: 'guns' | 'merge', stores: MissionConfig['stores']) => [...joust({ duel, stores, developer: true }).offered].sort()
    expect(offered('guns', PRESETS.gun)).toEqual(['none', 'tank'])
    expect(offered('guns', { ...PRESETS.gun, 2: { fixture: 'rail', stores: [''] } })).toEqual(['none', 'pylon', 'tank'])
    expect(offered('merge', PRESETS.gun)).toEqual(expect.arrayContaining(['9m', 'blu111', 'none', 'pylon', 'tank', 'twin0']))
    vi.spyOn(fleet, 'offered').mockReturnValue([...CATALOGUE])
    try {
      // the bandit pictured in the fit its aircraft flies in each, the standard one for one with no gun to bring
      const bandit = (duel: MissionConfig['duel']) => joust({ duel, opponent: 'j35', developer: true }).parts.filter((e) => named(e, 'Portrait')).map((e) => [e.props.aircraft, e.props.stores])
      expect((['guns', 'merge', 'bvr'] as const).map(bandit)).toEqual([[[STANDARD, bots('guns')]], [['j35', bots('fox2', 'j35')]], [['j35', bots('open', 'j35')]]])
      for (const [duel, gunless] of [['guns', false], ['merge', true], ['bvr', true]] as const)
        for (const choice of joust({ duel }).choices) expect((choice.props.offered as { kind: string }[]).some((a) => a.kind === 'j35'), duel).toBe(gunless)
      // one with nothing to fight with is the player's alone
      expect(joust({ duel: 'merge' }).choices.map((choice) => (choice.props.offered as { kind: string }[]).some((a) => a.kind === 'h125'))).toEqual([true, false])
      expect(joust({ duel: 'merge', opponent: 'h125', developer: true }).parts.find((e) => named(e, 'Portrait'))!.props.aircraft).toBe(STANDARD)
    } finally {
      vi.restoreAllMocks()
    }
  })

  it("changes the bandit's aircraft with the player's while the two are the same, and leaves one chosen apart", () => {
    expect(DEFAULT_CONFIG.opponent).toBe(DEFAULT_CONFIG.aircraft)
    const chosen = (config: Partial<MissionConfig>, label: string, kind: string) => {
      develop(true)
      const whole = { ...DEFAULT_CONFIG, ...config }
      const flown = menu(whole, own(whole))
      const panel = page(flown.renders[1]).props.children as Element
      const parts = elements(probe(panel.type, panel.props)[0])
      const choice = parts.find((e) => named(e, 'AircraftChoice') && text(e.props.label) === label)!
      ;(choice.props.onChange as (kind: string) => void)(kind)
      const { aircraft, opponent } = flown.changed.slice(-1)[0]
      return [aircraft, opponent]
    }
    for (const task of ['free', 'joust'] as const) {
      expect(chosen({ task }, 'Aircraft', 'f22'), task).toEqual(['f22', 'f22'])
      expect(chosen({ task, opponent: 'su57' }, 'Aircraft', 'f22'), task).toEqual(['f22', 'su57'])
    }
    expect(chosen({ task: 'joust' }, 'Bandit aircraft', 'su57')).toEqual(['fa18c', 'su57'])
    // one with no gun is shown, and flown, as the standard one in a fight of guns alone
    expect(chosen({ task: 'joust', duel: 'guns', aircraft: 'j35' }, 'Aircraft', 'f22')).toEqual(['f22', 'f22'])
    // one with nothing to fight with takes the player alone, and the bandit stays in what it had
    expect(chosen({ task: 'joust' }, 'Aircraft', 'h125')).toEqual(['h125', 'fa18c'])
    expect(chosen({ task: 'joust', aircraft: 'su57', opponent: 'su57' }, 'Aircraft', 'h125')).toEqual(['h125', 'su57'])
  })

  // A match is created on a page laid out as the joust's (#359): the creator's own aircraft and loadout, then the
  // match, its engagement and a switch for each aircraft, one of which at least stays on.
  it('creates a match on a page like the joust’s, with a switch for each aircraft', () => {
    const flown = menu(unset, press(2))
    const server = elements(flown.renders[1]).find((e) => named(e, 'ServerFlow'))!
    const lobby = elements(probe(server.type, server.props, '?server=w.example')[0]).find((e) => e.type === Multiplayer)!
    const rules: Record<string, unknown>[] = []
    develop(true)
    const every = vi.spyOn(fleet, 'offered').mockReturnValue([...CATALOGUE])
    try {
      // Create match, the panel's last button (found without drawing it, as fly is)
      const create = (tree: Element) => (elements(tree).filter((e) => typeof e.props.onClick === 'function').slice(-1)[0].props.onClick as () => void)()
      const drawn = (...presses: ((tree: Element) => void)[]) => {
        vi.stubGlobal('WebTransport', class {}) // probe puts every global back
        const trees = probe(Multiplayer, { ...lobby.props, onRules: (r: Record<string, unknown>) => rules.push(r) }, '?server=w.example', create, ...presses)
        const body = elements(trees[trees.length - 1]).find((e) => e.type === MenuPage && text(e.props.title) === 'Create match')! // beside the page a listed match is joined from
        const parts = elements(body.props.children)
        const switches = parts.filter((e) => named(e, 'SwitchRow') && String(e.props.id).startsWith('rule-aircraft-'))
        return { trees, body, parts, switches, on: switches.filter((e) => e.props.checked).map((e) => text(e.props.label)) }
      }
      const flip = (label: string) => (tree: Element) => {
        const row = elements(tree).find((e) => named(e, 'SwitchRow') && e.props.label === label)!
        ;(row.props.onChange as (on: boolean) => void)(!row.props.checked)
      }
      const engage = (duel: string) => (tree: Element) => (elements(tree).find((e) => named(e, 'Engagement'))!.props.onChange as (duel: string) => void)(duel)
      const page = drawn()
      expect([page.body.props.open, text(page.body.props.title), text(page.body.props.footer)]).toEqual([true, 'Create match', expect.stringContaining('Create and fly')])
      const columns = page.body.props.children as Element
      expect(String(columns.props.className)).toContain('lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]')
      expect((columns.props.children as Element[]).map((column) => elements(column).some((e) => named(e, 'Armed')))).toEqual([true, false])
      // each aircraft by name, those released on
      expect(page.switches.map((e) => e.props.label)).toEqual(['A-10C Thunderbolt II', 'F-16C Block 52 Fighting Falcon', 'F-16C Block 52+ Fighting Falcon', 'F-22A Raptor', 'F-35A Lightning II', 'F-35B Lightning II V/STOL', 'F-35C Lightning II CATOBAR', 'F/A-18C Hornet', 'H125', 'J-15T Flying Shark', 'J-20', 'J-35', 'Rafale EH', 'SR22', 'SR22T', 'Su-57 Felon', 'Typhoon FGR4'])
      expect(page.on).toEqual(CATALOGUE.filter((a) => a.released).map((a) => a.name))
      expect(page.switches.filter((e) => e.props.disabled).map((e) => e.props.label)).toEqual(['F/A-18C Hornet']) // the last one on stays on
      const two = drawn(flip('J-35'))
      expect([two.on, two.switches.some((e) => e.props.disabled)]).toEqual([['F/A-18C Hornet', 'J-35'], false])
      const one = drawn(flip('J-35'), flip('F/A-18C Hornet'))
      expect([one.on, one.switches.filter((e) => e.props.disabled).map((e) => e.props.label)]).toEqual([['J-35'], ['J-35']])
      const own = one.parts.find((e) => named(e, 'Armed'))!
      expect(own.props.aircraft).toBe('j35') // the creator flies one the match allows
      // its bots fly those with something to fight with, chosen among where there are two
      const flies = (page: { parts: Element[] }) => page.parts.filter((e) => named(e, 'Picker')).map((e) => (e.props.options as { value: string }[]).map((o) => o.value)).filter((values) => values.includes('mixed'))
      expect([flies(drawn(flip('H125'))), flies(drawn(flip('H125'), flip('J-35')))]).toEqual([[], [['mixed', STANDARD, 'j35']]])
      // guns alone: none without a gun is offered, and the match falls to the released ones
      const guns = drawn(flip('J-35'), flip('F/A-18C Hornet'), engage('guns'))
      expect([guns.on, guns.switches.some((e) => e.props.label === 'J-35'), guns.parts.find((e) => named(e, 'Armed'))!.props.weapons]).toEqual([['F/A-18C Hornet'], false, 'guns'])
      expect(rules.slice(-1)).toEqual([{ duel: 'guns' }]) // remembered for the next match
    } finally {
      every.mockRestore()
    }
  })

  it('never flies from the menu itself: only the fly page starts a flight', () => {
    for (const [k, tile] of tiles(menu(unset).renders[0]).entries())
      if (typeof tile.props.onOpen === 'function') expect(menu(unset, press(k)).asked, text(tile)).not.toContain('start')
    const flown = menu(unset, press(0), (tree) => (fly(tree).props.onClick as () => void)())
    expect(text(fly(flown.renders[1]))).toBe('Fly')
    expect(flown.asked).toEqual(['change', 'start'])
    // and the address stays the page's: a step back would reload the shell's frame, and the flight with it
    expect(flown.moved).toEqual(['free'])
    expect(flown.renders.map(opened)).toEqual([[], ['Free flight']])
  })

  it("opens each task's fly page at that task's own address, and shows the address's task whatever was saved last, saving it at Fly", () => {
    for (const [task, other] of [['free', 'joust'], ['joust', 'free']] as const) {
      // each tile moves the address to its own task's page
      expect(menu({ ...DEFAULT_CONFIG, task: other }, press(task === 'joust' ? 1 : 0)).moved, task).toEqual([task])
      // reached at its address with the other task saved: the page and its panel are the address's
      const saved = { ...DEFAULT_CONFIG, task: other, sharing: true }
      const [tree] = routed(saved, task).renders
      expect(opened(tree), task).toEqual([task === 'joust' ? 'Joust against bot' : 'Free flight'])
      const panel = page(tree).props.children as Element
      const controls = elements(probe(panel.type, panel.props)[0])
      expect(controls.some((e) => named(e, 'StartPosition')), task).toBe(task === 'free')
      // and Fly saves it as the player's task
      const flown = routed(saved, task, (tree) => (fly(tree).props.onClick as () => void)())
      expect(flown.asked, task).toEqual(['change', 'start'])
      expect(flown.changed, task).toEqual([{ ...saved, task }])
    }
  })

  it("leaves the fly page by the page's own way back, which steps the address back to the menu", () => {
    const left = menu(unset, press(0), (tree) => (page(tree).props.onClose as () => void)())
    expect(left.moved).toEqual(['free', 'back'])
    expect(left.renders.map(opened)).toEqual([[], ['Free flight'], []])
    expect(left.asked).toEqual([])
  })

  it('sets the tasks in the first row, Join server and Flight log in the second, Settings and Feedback in the third', () => {
    const shown = tiles(menu(unset).renders[0])
    expect(shown.map(text)).toEqual(['Free flight', 'Joust against bot', 'Join server', 'Flight log', 'Settings', 'Feedback'])
    expect(shown.map((tile) => /^<\w+ [^>]*class="[^"]*\bcol-span-2\b/.test(markup(tile)))).toEqual([false, false, false, false, false, false]) // two to every row
    expect(shown.map((tile) => /<svg [^>]*class="lucide lucide-([\w-]+)/.exec(markup(tile))?.[1])).toEqual(['plane', 'crosshair', 'users', 'history', 'settings', 'message-square'])
    expect([2, 4, 5].map((k) => menu(unset, press(k)).renders.map(opened))).toEqual([[[], ['server']], [[], ['settings']], [[], ['feedback']]])
    expect(markup(shown[3])).toMatch(/^<a href="\/log" [^>]*data-search="\{&quot;view&quot;:&quot;hud&quot;\}"/) // the flight log's page, the address's search kept
  })

  it('keeps Development features off until the settings switch them on, and links the model viewer beside the credits only then', () => {
    expect(DEFAULT_CONFIG.developer).toBe(false)
    const shown = (developer: boolean) => {
      const drawn = menu({ ...DEFAULT_CONFIG, developer })
      const settings = elements(drawn.renders[0]).find((e) => e.type === SettingsDialog)!
      const panel = elements(probe(settings.type, settings.props)[0]).find((e) => named(e, 'GeneralPanel'))!
      return {
        switched: /<button type="button" role="switch" aria-checked="(\w+)"[^>]*id="developer"/.exec(markup(panel))?.[1],
        linked: /<a href="\/models"[^>]*>.*?Model viewer/.test(markup(drawn.renders[0])),
      }
    }
    expect(shown(false)).toEqual({ switched: 'false', linked: false })
    expect(shown(true)).toEqual({ switched: 'true', linked: true })
  })

  it("asks about flight recordings with a switch left of the fly page's Fly, middle aligned, until it is set, allowed unless turned off, and never with a pop-up", () => {
    // the footer's row: the switch at its start, Fly pushed to its end, their middles level
    const footer = (config: MissionConfig) => markup(page(menu(config).renders[0]).props.footer)
    expect(footer(unset)).toMatch(/^<div class="flex items-center gap-4"><div [^>]*>.*?<button type="button" role="switch" aria-checked="true"[^>]*id="mission-sharing".*?<label [^>]*for="mission-sharing"[^>]*>Allow developers to read your flight recordings to improve the game<\/label><\/div><button [^>]*class="[^"]*\bms-auto\b[^"]*"[^>]*>.*?Fly<\/button><\/div>$/)
    for (const sharing of [true, false]) expect(footer({ ...DEFAULT_CONFIG, sharing }), String(sharing)).not.toContain('mission-sharing') // set: never asked again
    // judged once a page opening, so the switch stays while it is flipped, and shows the flip
    const asked = elements(page(menu(unset).renders[0]).props.footer).find((e) => named(e, 'SharingSwitch'))!
    const flips = [undefined, false, true]
    const trees = probe(function Flipping(props: object) {
      const [step, setStep] = useState(0)
      if (step + 1 < flips.length) setStep(step + 1) // flipped before the next render
      return (asked.type as (props: object) => Element)({ ...props, sharing: flips[step] })
    }, asked.props)
    expect(trees.map((tree) => /aria-checked="(\w+)"/.exec(markup(tree))?.[1])).toEqual(['true', 'false', 'true'])
    // Fly answers it as shown, allowed unless turned off, before the flight starts: nothing after it asks
    expect(menu(unset, press(0), (tree) => (fly(tree).props.onClick as () => void)()).changed.map((c) => c.sharing)).toEqual([true])
    for (const sharing of [true, false]) expect(menu({ ...DEFAULT_CONFIG, sharing }, press(0), (tree) => (fly(tree).props.onClick as () => void)()).asked, String(sharing)).toEqual(['start'])
    // and settings shows it always, allowed unless turned off
    const general = (sharing: boolean | undefined) => {
      const settings = elements(menu({ ...DEFAULT_CONFIG, sharing }).renders[0]).find((e) => e.type === SettingsDialog)!
      const panel = elements(probe(SettingsDialog, { ...settings.props, open: true })[0]).find((e) => named(e, 'GeneralPanel'))!
      return /<button type="button" role="switch" aria-checked="(\w+)"[^>]*id="sharing"/.exec(markup(panel))?.[1]
    }
    expect([undefined, true, false].map(general)).toEqual(['true', 'true', 'false'])
  })

  it("offers a propeller's turning effects in the settings where an aircraft with one may be flown, on until they are turned off", () => {
    const general = (config: MissionConfig) => {
      const settings = elements(menu(config).renders[0]).find((e) => e.type === SettingsDialog)!
      const panel = elements(probe(SettingsDialog, { ...settings.props, open: true })[0]).find((e) => named(e, 'GeneralPanel'))!
      return /<button type="button" role="switch" aria-checked="(\w+)"[^>]*id="turning"/.exec(markup(panel))?.[1]
    }
    expect(general(DEFAULT_CONFIG)).toBe(propellers(false) ? 'true' : undefined)
    develop(true)
    expect([general(DEFAULT_CONFIG), general({ ...DEFAULT_CONFIG, turning: false })]).toEqual(['true', 'false'])
    develop(false)
  })

  it('asks about flight recordings only once the saved config has loaded, and Fly before then answers nothing', () => {
    // a page opened before config/load answers reads the defaults' unset; the load brings what the player saved
    const asked = elements(page(menu(unset).renders[0]).props.footer).find((e) => named(e, 'SharingSwitch'))!
    const shown = (saved: boolean | undefined) => {
      const steps = [{ sharing: undefined, settled: false }, { sharing: saved, settled: true }, { sharing: saved, settled: true }]
      const trees = probe(function Loading(props: object) {
        const [step, setStep] = useState(0)
        if (step + 1 < steps.length) setStep(step + 1) // the load answers before the next render
        return (asked.type as (props: object) => Element)({ ...props, ...steps[step] })
      }, asked.props)
      return markup(trees[trees.length - 1]).includes('mission-sharing') // once the load has answered
    }
    expect([undefined, true, false].map(shown)).toEqual([true, false, false])
    // Fly pressed before the load saves no answer: no switch showed
    const early = loading(false, unset, 'free', (tree) => (fly(tree).props.onClick as () => void)())
    expect(early.asked).toEqual(['start'])
    expect(opened(early.renders[0])).toEqual(['Free flight'])
    expect(markup(page(early.renders[0]).props.footer)).not.toContain('mission-sharing')
    // and a match's Fly the same
    const join = (settled: boolean) => {
      const run = loading(settled, unset, null, press(2))
      const server = elements(run.renders[1]).find((e) => named(e, 'ServerFlow'))!
      const lobby = elements(probe(server.type, server.props, '?server=w.example')[0]).find((e) => e.type === Multiplayer)!
      ;(lobby.props.onFly as () => void)()
      return run.changed.map((c) => c.sharing)
    }
    expect([join(false), join(true)]).toEqual([[], [true]])
  })

  it('draws each button as a compact card, the icon beside its name, and a rule over Credits alone, the speeds reference being the pause menu\'s', () => {
    const [first] = menu(unset).renders
    for (const tile of tiles(first)) {
      const shown = markup(tile), card = /^<\w+ [^>]*class="([^"]*)"/.exec(shown)![1].split(' ')
      for (const box of ['bg-surface-1', 'border-border', 'border-[length:var(--card-border-width)]', 'rounded-lg', 'shadow-[var(--card-shadow)]', 'flex-row', 'py-3']) expect(card, `${text(tile)} ${box}`).toContain(box)
      expect(shown, text(tile)).toMatch(/^<\w+ [^>]*><span class="[^"]*\bsize-8\b[^"]*"><svg [^>]*class="lucide [^"]*\bsize-4\b[^"]*"[^>]*>.*?<\/svg><\/span><span class="[^"]*\btruncate text-sm font-semibold\b[^"]*">[^<]+<\/span><\/\w+>$/)
    }
    const rule = elements(first).find((e) => String(e.props.className).split(' ').includes('border-t'))!
    expect(String(rule.props.className).split(' ')).toEqual(expect.arrayContaining(['border-t', 'pt-4', 'justify-center']))
    expect(text(rule)).toBe('Credits')
  })
})

// The free flight's Position: the place, Midway Island or the carrier, then the
// starting point there, in the air over Midway among the island's.
describe('the start position', () => {
  // the fly page's two pickers for a config, as [value, options as value, label and icon], and the
  // config each pick hands the menu, and how the loadout beside them is told the jet leaves
  function position(config: MissionConfig) {
    develop(config.developer)
    const flown = menu(config, own(config))
    const panel = page(flown.renders[1]).props.children as Element
    const parts = elements(probe(panel.type, panel.props)[0])
    const start = parts.find((e) => named(e, 'StartPosition'))!, { launch } = parts.find((e) => named(e, 'Armed'))!.props
    const pickers = elements(probe(start.type, start.props)[0]).filter((e) => named(e, 'Picker'))
    const shown = pickers.map((p) => [p.props.value, (p.props.options as { value: string; label: ReactNode; icon: unknown }[]).map((o) => [o.value, text(o.label), /lucide-([\w-]+)/.exec(markup(createElement(o.icon as string)))?.[1]])])
    const pick = (k: number, value: string) => {
      ;(pickers[k].props.onChange as (value: string) => void)(value)
      return flown.changed.slice(-1)[0]
    }
    return { shown, pick, launch }
  }
  const midway = [
    ['runway:06', 'Runway 6', 'plane-takeoff'],
    ['runway:24', 'Runway 24', 'plane-takeoff'],
    ['apron', 'Parking', 'square-parking'],
    ['final:06', 'Final, runway 6', 'plane-landing'],
    ['final:24', 'Final, runway 24', 'plane-landing'],
    ['air', 'In air', 'plane'],
  ]
  const places = [['field', 'Midway Island', 'map-pin'], ['ship:ford', 'USS Gerald R. Ford', 'ship']]
  const tanker = ['tanker', 'KC-30A', 'fuel'] // for developers

  it('offers two places, the air over Midway last among the island’s starts', () => {
    for (const start of ['runway', 'apron', 'final', 'air'] as const)
      expect(position({ ...DEFAULT_CONFIG, task: 'free', start, end: '06' }).shown.map(([value, options]) => [value, options]), start).toEqual([
        ['field', places],
        [start === 'runway' || start === 'final' ? `${start}:06` : start, midway],
      ])
    const ship = position({ ...DEFAULT_CONFIG, task: 'free', start: 'carrier', cat: 2 }).shown
    expect([ship[0][0], ship[0][1], ship[1][0]]).toEqual(['ship:ford', places, 'carrier:2'])
  })

  it('offers an aircraft that does not work from the carrier no start on her, and the runway in place of hers', () => {
    const land: MissionConfig = { ...DEFAULT_CONFIG, developer: true, task: 'free', aircraft: 'su57', start: 'carrier', cat: 3, end: '06' }
    const { shown, pick, launch } = position(land)
    expect([shown.map(([value, options]) => [value, options]), launch]).toEqual([[['field', [places[0], tanker]], ['runway:06', midway]], 'runway'])
    expect(pick(1, 'air').start).toBe('air')
    expect(position({ ...land, start: 'case3' }).shown[1][0]).toBe('runway:06')
    expect(position({ ...land, start: 'apron' }).shown[1][0]).toBe('apron')
    // the saved start stands for an aircraft that can use it, and for the standard one a page without Development features flies
    for (const config of [{ ...land, aircraft: 'fa18c' }, { ...land, developer: false }]) {
      const hers = position(config)
      expect([hers.shown.map(([value]) => value), hers.launch]).toEqual([['ship:ford', 'carrier:3'], 'catapult'])
    }
  })

  it('names Midway to an aircraft that starts nowhere else', () => {
    for (const aircraft of ['h125', 'sr22'])
      expect(position({ ...DEFAULT_CONFIG, developer: true, task: 'free', aircraft, start: 'runway', end: '06' }).shown[0], aircraft).toEqual(['field', [places[0]]])
  })

  it('starts by the tanker as a place of its own, for developers', () => {
    const free: MissionConfig = { ...DEFAULT_CONFIG, developer: true, task: 'free', aircraft: 'fa18c', start: 'air' }
    const { shown, pick } = position(free)
    expect([shown[0][0], shown[0][1]]).toEqual(['field', [...places, tanker]])
    expect(pick(0, 'tanker').start).toBe('tanker')
    const behind = position({ ...free, start: 'tanker' })
    const ways = [['tanker', 'Behind', 'fuel'], ['closing', 'Closing', 'chevrons-right'], ['distant', 'Distant', 'radar']]
    expect([behind.shown.map(([value, options]) => [value, options]), behind.launch]).toEqual([[['tanker', [...places, tanker]], ['tanker', ways]], 'air'])
    for (const start of ['closing', 'distant'] as const) {
      expect(behind.pick(1, start).start).toBe(start)
      const other = position({ ...free, start })
      expect([other.shown.map(([value]) => value), other.launch]).toEqual([['tanker', start], 'air'])
      expect(position({ ...free, start, developer: false }).shown.map(([value]) => value)).toEqual(['field', 'air'])
      expect(position({ ...free, start, aircraft: 'h125' }).shown.map(([value]) => value)).toEqual(['field', 'air'])
    }
    expect(behind.pick(0, 'field').start).toBe('runway')
    expect(position({ ...free, start: 'tanker', developer: false }).shown.map(([value, options]) => [value, options])).toEqual([
      ['field', places],
      ['air', midway],
    ])
  })

  it('starts Midway on runway 06 and the carrier on her catapult, the air a pick within Midway', () => {
    const { pick } = position({ ...DEFAULT_CONFIG, task: 'free', start: 'carrier', cat: 3 })
    expect([pick(0, 'field').start, pick(0, 'field').end]).toEqual(['runway', '06'])
    const air = position({ ...DEFAULT_CONFIG, task: 'free', start: 'runway', end: '24' })
    expect(air.pick(1, 'air').start).toBe('air')
    expect([air.pick(0, 'ship:ford').start, air.pick(0, 'ship:ford').cat]).toEqual(['carrier', 2])
  })

  it('offers the F-35B both her own carrier and the Ford, each with her own runs', () => {
    const wales = ['ship:wales', 'HMS Prince of Wales', 'ship'], parking = ['deck', 'Parking', 'square-parking']
    const free: MissionConfig = { ...DEFAULT_CONFIG, developer: true, task: 'free', aircraft: 'f35b', start: 'air' }
    const ashore = position(free)
    expect(ashore.shown[0]).toEqual(['field', [places[0], wales, places[1], tanker]])
    // each start aboard keeps the ship it was picked on, and the run saved for the ship with more of them
    const hers = ashore.pick(0, 'ship:wales'), other = ashore.pick(0, 'ship:ford')
    expect([hers, other].map(({ start, ship, cat }) => [start, ship, cat])).toEqual([['carrier', 'wales', 2], ['carrier', 'ford', 2]])
    const runs = (...names: string[]) => names.map((name, k) => [`carrier:${k + 1}`, name, 'plane-takeoff'])
    expect(position(hers).shown).toEqual([['ship:wales', [places[0], wales, places[1], tanker]], ['carrier:2', [...runs(...[350, 450, 550, 650, 750, 850].map((feet) => `Takeoff run, ${feet} ft`)), parking]]])
    const ford = position(other)
    expect(ford.shown).toEqual([['ship:ford', [places[0], wales, places[1], tanker]], ['carrier:1', [...runs('Takeoff run'), parking]]])
    expect([ford.pick(1, 'deck').start, ford.pick(1, 'deck').ship]).toEqual(['deck', 'ford'])
    expect([ford.pick(0, 'field').start, ford.pick(0, 'field').ship]).toEqual(['runway', 'ford']) // for the next start aboard
    expect(position({ ...other, ship: undefined }).shown[0][0]).toBe('ship:wales')
  })

  it('leaves the ship chosen for an aircraft with a choice alone when one without starts aboard', () => {
    const own: MissionConfig = { ...DEFAULT_CONFIG, developer: true, task: 'free', aircraft: 'fa18c', start: 'air' }
    expect(position(own).pick(0, 'ship:ford').ship).toBeUndefined()
    const chosen = position({ ...own, ship: 'wales' })
    expect(chosen.pick(0, 'ship:ford').ship).toBe('wales')
    expect(position({ ...own, start: 'carrier', ship: 'wales' }).shown[0][0]).toBe('ship:ford')
  })
})

// The loadout presets, in the editor's ⋯ menu: each puts its fit, its fuel and
// the fight's own dispenser split in hand, which the start armed keeps.
describe('the loadout presets', () => {
  // the fly page's editor for a config: its ⋯ trigger and menu items, and the configs a pick hands the menu
  function presets(config: MissionConfig) {
    const flown = menu(config, own(config))
    const panel = page(flown.renders[1]).props.children as Element
    const armed = elements(probe(panel.type, panel.props)[0]).find((e) => named(e, 'Armed'))!
    const armament = probe(armed.type, armed.props)[0]
    const tree = probe(armament.type, armament.props)[0]
    const trigger = elements(elements(tree).find((e) => e.type === DropdownMenuTrigger)!.props.children)[0]
    const items = elements(tree).filter((e) => e.type === DropdownMenuItem)
    return { flown, trigger, items }
  }

  it('offers gun only, Fox 2 and Fox 3 behind a ghost ⋯ named More options, at the editor’s top end', () => {
    const { trigger, items } = presets(DEFAULT_CONFIG)
    expect([trigger.props.variant, trigger.props['aria-label'], trigger.props.children]).toEqual(['ghost', 'More options', undefined])
    expect(markup(trigger.props.icon)).toBe(markup(createElement(MoreHorizontal, { className: 'size-4' })))
    expect(String(trigger.props.className).split(' ')).toEqual(expect.arrayContaining(['absolute', 'end-0', 'top-0']))
    expect(items.map((item) => text(item.props.children))).toEqual(['Gun only', 'Fox 2', 'Fox 3'])
  })

  it('offers the loads against the ground and ships where air-to-ground is open, to the aircraft that has them and in no gun fight', () => {
    const offered = (config: Partial<MissionConfig>) => {
      develop(!!config.developer)
      return presets({ ...DEFAULT_CONFIG, ...config })
    }
    const names = (config: Partial<MissionConfig>) => offered(config).items.map((item) => text(item.props.children))
    expect(names({ task: 'free', developer: true })).toEqual(['Gun only', 'Fox 2', 'Fox 3', 'Strike', 'Close air support'])
    expect(names({ task: 'joust', duel: 'guns', developer: true })).toEqual(['Gun only'])
    expect(names({ task: 'free', developer: true, aircraft: 'f22' })).toEqual(['Gun only', 'Fox 2', 'Fox 3'])
    expect(names({ task: 'free', developer: true, aircraft: 'j15t' })).toEqual(['Gun only', 'Fox 2', 'Fox 3', 'Anti-ship'])
    expect(names({ task: 'free', developer: true, aircraft: 'a10c' })).toEqual(['Gun only', 'Fox 2', 'Strike', 'Close air support']) // no radar missiles
    expect(names({ task: 'free', developer: true, aircraft: 'j35' })).toEqual(['Fox 2', 'Fox 3', 'Anti-ship']) // no gun
    const { flown, items } = offered({ task: 'free', armed: 'free', developer: true })
    ;(items[3].props.onClick as () => void)()
    expect(flown.changed.slice(-1)[0]).toMatchObject({ stores: PRESETS.strike, fuel: FUEL.strike, chaff: null })
  })

  it('loads a copy of each preset with its fuel and the fight’s split, which the start keeps', () => {
    // a joust offers only what its engagement flies (#358)
    for (const [task, duel, names] of [['free', 'merge', ['gun', 'fox2', 'fox3']], ['joust', 'guns', ['gun']], ['joust', 'merge', ['gun', 'fox2']], ['joust', 'bvr', ['gun', 'fox2', 'fox3']]] as const) {
      const config = { ...DEFAULT_CONFIG, task, duel, armed: task === 'free' ? 'free' : duel, chaff: 23 }
      const { flown, items } = presets(config)
      expect(items, `${task} ${duel}`).toHaveLength(names.length)
      for (const [k, name] of names.entries()) {
        ;(items[k].props.onClick as () => void)()
        const picked = flown.changed.slice(-1)[0]
        expect(picked, `${task} ${name}`).toEqual({ ...config, stores: PRESETS[name], fuel: FUEL[name], chaff: null })
        expect(picked.stores, `${task} ${name}`).not.toBe(PRESETS[name]) // a copy: an edit after the pick leaves the preset as it is
      }
    }
    // kept for the start it was picked on: away to the dogfight and back finds it again
    const { flown, items } = presets({ ...DEFAULT_CONFIG, task: 'free', armed: 'free' })
    ;(items[2].props.onClick as () => void)()
    const back = arm(arm(flown.changed.slice(-1)[0], 'merge'), 'free')
    expect([back.stores, back.fuel, back.chaff]).toEqual([PRESETS.fox3, FUEL.fox3, null])
  })
})

describe('the stations', () => {
  // the editor's columns from the left for an aircraft: each one's stations from the top down, and how it orders itself on a page read from the right
  function editor(aircraft: string) {
    develop(true)
    const config: MissionConfig = { ...DEFAULT_CONFIG, developer: true, task: 'free', aircraft }
    const panel = page(menu(config, own(config)).renders[1]).props.children as Element
    const armed = elements(probe(panel.type, panel.props)[0]).find((e) => named(e, 'Armed'))!
    const armament = probe(armed.type, armed.props)[0]
    return elements(probe(armament.type, armament.props)[0])
  }
  function columns(aircraft: string) {
    const row = editor(aircraft).find((e) => String(e.props.className).includes('grid-cols-[repeat(3,minmax(0,auto))]'))!
    return (row.props.children as Element[]).map((column) => ({
      stations: (column.props.children as { key: string }[]).map((cell) => Number(cell.key)),
      reversed: String(column.props.className).match(/rtl:order-\w+/)?.[0],
      names: (column.props.children as Element[]).map((cell) => text((cell.props.children as Element[])[0])),
    }))
  }

  it('lie as seen from behind, the left wing on the left on a page read either way', () => {
    expect(columns('fa18c').map(({ stations, reversed }) => ({ stations, reversed }))).toEqual([
      { stations: [1, 2, 3, 4], reversed: 'rtl:order-last' },
      { stations: [5], reversed: undefined },
      { stations: [9, 8, 7, 6], reversed: 'rtl:order-first' },
    ])
    // one laid out by where its sheet hangs its stores, to port negative, before there is a flight core to ask: the Typhoon's odd stations are its right wing's
    // and its centreline, 13, takes the targeting pod alone
    const laid = columns('typhoon').map((column) => column.stations)
    expect(laid).toEqual([[2, 4, 6, 8, 12, 10], [13], [1, 3, 5, 7, 11, 9]])
    // the F-16's pod hangs to starboard of its intake
    expect(columns('f16c52').map((column) => column.stations)).toEqual([[1, 2, 3, 4], [5], [9, 8, 7, 6, 11]])
    expect(columns('f16c52').map((column) => column.names.slice(-1)[0])).toEqual(['Left wing 4', 'Fuselage 5', 'Fuselage 11'])
  })

  it('stand under a picture that is there as the page opens, where the menu has fetched its code', async () => {
    const portrait = editor('fa18c').find((e) => named(e, 'Portrait'))!
    await fetch_preview()
    develop(false) // which would try a view from the page's address, and there is no page
    const markup = renderToStaticMarkup(createElement(I18nProvider, { i18n }, portrait as unknown as ReactNode))
    expect(markup).toContain('data-preview="loadout"')
  }, 60_000)
})

// The fuel is set in what the aircraft's own cockpit reads it in and kept in pounds (game/units.ts).
describe('the internal fuel', () => {
  // the fly page's editor for an aircraft: its rows by their labels, and the configs they hand the menu
  function rows(aircraft: string, fuel: number) {
    develop(true)
    const config = { ...DEFAULT_CONFIG, task: 'free', aircraft, fuel } as MissionConfig, flown = menu(config, own(config))
    const panel = page(flown.renders[1]).props.children as Element
    const armed = elements(probe(panel.type, panel.props)[0]).find((e) => named(e, 'Armed'))!
    // the aircraft given outright: the SR22 has a sheet and no place on the menu yet
    const armament = probe(armed.type, { ...armed.props, aircraft })[0], all = elements(probe(armament.type, armament.props)[0])
    return { flown, fuel: all.find((e) => e.props.label && text(e.props.label).endsWith('uel'))!, menus: all.filter((e) => e.type === DropdownMenuTrigger).length, splits: all.filter((e) => e.type === SplitRow).length }
  }

  it('is set in kilograms or gallons where the aircraft reads them, and kept in pounds', () => {
    for (const [aircraft, kept, least, most, unit, pounds] of [['fa18c', 6500, 1500, 10800, 'lb', 10800], ['j15t', 20944, 700, 9500, 'kg', 20944], ['sr22', 552, 12, 92, 'gal', 552]] as const) {
      const { flown, fuel } = rows(aircraft, kept)
      expect([fuel.props.min, fuel.props.max, fuel.props.suffix], aircraft).toEqual([least, most, ` ${unit}`])
      expect(fuel.props.value, aircraft).toBe(aircraft === 'fa18c' ? 6500 : most)
      ;(fuel.props.onChange as (value: number) => void)(most)
      expect(flown.changed.slice(-1)[0].fuel, aircraft).toBe(pounds)
    }
  })

  it('is called internal only on an aircraft that can hang a tank', () => {
    const named = (aircraft: string) => text(rows(aircraft, 5000).fuel.props.label)
    expect(['fa18c', 'f16c52', 'rafale', 'j20'].map(named)).toEqual(Array(4).fill('Internal fuel'))
    expect(['sr22', 'sr22t', 'h125', 'f35b', 'j15t', 'su57'].map(named)).toEqual(Array(6).fill('Fuel'))
  })

  it('stands alone on an aircraft with neither stations nor cartridges', () => {
    const { menus, splits } = rows('sr22', 552), fighter = rows('j15t', 20944)
    expect([menus, splits, fighter.menus, fighter.splits]).toEqual([0, 0, 1, 1])
  })
})

// The dispenser split (#233): one slider across the 60 cartridges, chaff left
// of the thumb and flares right of it, in the one loadout editor the fly page
// and the lobby both open, read and written as the config's
// chaff, which the engine, a join and each start's kept loadout carry (#221,
// #293). The lobby's half of a join is decided in game/net.ts (lobby_fight and
// lobby_request), which Multiplayer.test.ts runs.
describe('the dispenser split', () => {
  // the fly page's editor for a config: what it is armed for, the editor and its slider, and what
  // the menu was asked as it moved
  function editor(config: MissionConfig) {
    const flown = menu(config, own(config))
    const panel = page(flown.renders[1]).props.children as Element
    const armed = elements(probe(panel.type, panel.props)[0]).find((e) => named(e, 'Armed'))!
    const armament = probe(armed.type, armed.props)[0]
    const slider = elements(probe(armament.type, armament.props)[0]).find((e) => e.type === SplitRow)!
    return { flown, armed, armament, slider }
  }

  it('wires the dispenser split from the fly page to the join and each start’s kept loadout', () => {
    // the fight each start is armed for: free flight on guns, a joust its engagement's, the BVR one the radar programme
    const fights: [Partial<MissionConfig>, Programme][] = [
      [{ task: 'free', stores: PRESETS.gun }, countermeasures.programme('guns', false)],
      [{ task: 'joust', duel: 'guns', stores: PRESETS.gun }, countermeasures.programme('guns', false)],
      [{ task: 'joust', duel: 'merge', stores: PRESETS.gun }, countermeasures.programme('fox2', false)], // the bandit's heaters, whatever the pilot loads (#358)
      [{ task: 'joust', duel: 'bvr', stores: PRESETS.fox3 }, countermeasures.programme('open', true)],
    ]
    for (const [start, fight] of fights)
      for (const chaff of [null, 0, 23]) {
        const config = { ...DEFAULT_CONFIG, ...start, chaff }, label = `${JSON.stringify(start)} chaff ${chaff}`
        const { flown, armed, armament, slider } = editor(config)
        expect(armed.props.fight, label).toEqual(fight)
        expect(armament.props.chaff, label).toBe(chaff)
        // the slider shows what the jet loads in this fight: his own split where chaff is carried, the fight's
        // where he set none, and none, unmovable, where nothing radar-guided flies
        expect([slider.props.value, slider.props.total, slider.props.disabled], label).toEqual([countermeasures.split(chaff ?? undefined, fight, 60).chaff, 60, fight.chaff.count === 0])
        ;(slider.props.onChange as (value: number) => void)(31)
        expect([flown.asked.slice(-1), flown.changed.slice(-1)], label).toEqual([['change'], [{ ...config, chaff: 31 }]]) // the pilot's split, into the config
      }
    // the lobby's: the editor armed for the match the dialog opens on, a start counting in a joust alone, as the
    // server's, and the class an old server's match sends as its missiles boolean
    const config = { ...DEFAULT_CONFIG, chaff: 23 }
    const server = elements(menu(config, press(2)).renders[1]).find((e) => named(e, 'ServerFlow'))!
    const lobby = elements(probe(server.type, server.props, '?server=w.example')[0]).find((e) => e.type === Multiplayer)!
    expect(lobby.props.chaff).toBe(23)
    const matches: [{ mode: string; parameters: Record<string, unknown> }, Programme][] = [
      [{ mode: 'joust', parameters: { weapons: 'open', start: 'bvr' } }, countermeasures.programme('open', true)],
      [{ mode: 'joust', parameters: { weapons: 'open', start: 'merge' } }, countermeasures.programme('open', false)],
      [{ mode: 'furball', parameters: { weapons: 'open', start: 'bvr' } }, countermeasures.programme('open', false)],
      [{ mode: 'joust', parameters: { weapons: 'fox2', start: 'bvr' } }, countermeasures.programme('fox2', true)],
      [{ mode: 'teams', parameters: { weapons: 'guns' } }, countermeasures.programme('guns', false)],
      [{ mode: 'furball', parameters: { missiles: true } }, countermeasures.programme('open', false)],
      [{ mode: 'furball', parameters: {} }, countermeasures.programme('guns', false)],
    ]
    for (const [match, fight] of matches) {
      const armed = elements((lobby.props.loadout as (match: object) => Element)(match)).find((e) => named(e, 'Armed'))!
      expect(armed.props.fight, JSON.stringify(match)).toEqual(fight)
      expect(armed.props.config, JSON.stringify(match)).toBe(config) // the same config, its split with it
    }
  })

  // The thumb divides the whole: the track left of it is the left load, so
  // the slider's value is that load and the right one is the remainder.
  it('shows the left load at the thumb and the rest to its right', () => {
    const shown = markup(createElement(SplitRow, { left: 'Chaff', right: 'Flares', value: 23, total: 60, onChange: () => {} }))
    expect(shown.replace(/<[^>]+>/g, ' ').trim().split(/\s+/).slice(0, 4)).toEqual(['Chaff', '23', 'Flares', '37'])
    expect(shown).toMatch(/role="slider" aria-valuemin="0" aria-valuemax="60"/)
    const range = /data-slot="slider-range"[^>]*style="left:([\d.]+)%;right:([\d.]+)%"/.exec(shown)!
    expect([Number(range[1]), 100 - Number(range[2])].map((v) => +v.toFixed(6))).toEqual([0, +((23 / 60) * 100).toFixed(6)]) // the track filled from its start to the thumb
  })
})

describe('the gross weight line', () => {
  // weight shows the line for a loadout: its text, and the lines it takes (each a block of its own)
  const weight = (gross: number, moment: number, launch: 'catapult' | 'runway' | 'air') => {
    const line = createElement(Weight, { gross, moment, launch })
    return { text: text(line), lines: markup(line).match(/<div/g)!.length }
  }

  it("ends its own line with how far the jet is over NATOPS's 51,900 lb maximum, however it leaves", () => {
    for (const launch of ['catapult', 'runway', 'air'] as const) {
      expect(weight(52760, 0, launch), launch).toEqual({ text: 'Gross weight 52,760 lb860 lb over maximum weight', lines: 1 })
      expect(weight(51900, 0, launch), launch).toEqual({ text: 'Gross weight 51,900 lb', lines: 1 })
    }
    expect(weight(52760, 1230, 'runway')).toEqual({ text: 'Gross weight 52,760 lb (asymmetry 1,230 ft·lb)860 lb over maximum weight', lines: 1 })
  })

  it("ends the same line with how far the asymmetry is past NATOPS's limit for how the jet leaves", () => {
    // a catapult launch: 6,000 ft·lb up to a 36,000 lb weight board, 22,000 ft·lb above it
    expect(weight(36000, 6010, 'catapult')).toEqual({ text: 'Gross weight 36,000 lb (asymmetry 6,010 ft·lb)10 ft·lb over asymmetry limit', lines: 1 })
    expect(weight(36000, 6000, 'catapult').text).toBe('Gross weight 36,000 lb (asymmetry 6,000 ft·lb)')
    expect(weight(36010, 22000, 'catapult').text).toBe('Gross weight 36,010 lb (asymmetry 22,000 ft·lb)')
    expect(weight(48860, 22100, 'catapult').text).toBe('Gross weight 48,860 lb (asymmetry 22,100 ft·lb)100 ft·lb over asymmetry limit')
    // a field takeoff: 22,000 ft·lb at any weight
    expect(weight(30000, 22000, 'runway').text).toBe('Gross weight 30,000 lb (asymmetry 22,000 ft·lb)')
    expect(weight(30000, 22100, 'runway').text).toBe('Gross weight 30,000 lb (asymmetry 22,100 ft·lb)100 ft·lb over asymmetry limit')
    // in flight: 26,000 ft·lb
    expect(weight(30000, 26000, 'air').text).toBe('Gross weight 30,000 lb (asymmetry 26,000 ft·lb)')
    expect(weight(30000, 26100, 'air').text).toBe('Gross weight 30,000 lb (asymmetry 26,100 ft·lb)100 ft·lb over asymmetry limit')
    // both past their limits: the weight's first, all on the one line
    expect(weight(52760, 26100, 'air')).toEqual({ text: 'Gross weight 52,760 lb (asymmetry 26,100 ft·lb)860 lb over maximum weight100 ft·lb over asymmetry limit', lines: 1 })
  })

  it("is in the aircraft's own unit, with no warning where its limits are not known", () => {
    const line = (aircraft: string) => text(createElement(Weight, { aircraft, gross: 60000, moment: 30000, launch: 'catapult' }))
    expect([line('j15t'), line('sr22')]).toEqual(['Gross weight 60,000 kg (asymmetry 30,000 kg·m)', 'Gross weight 60,000 lb (asymmetry 30,000 ft·lb)'])
  })

  it('judges a carrier or deck start as a catapult launch, a runway or apron start as a field takeoff, and every other start and every joust in flight', () => {
    const starts: MissionConfig['start'][] = ['carrier', 'deck', 'runway', 'apron', 'air', 'final', 'groove', 'case1', 'case2', 'case3', 'landing']
    expect(starts.map((start) => launch_of({ ...DEFAULT_CONFIG, task: 'free', start }))).toEqual(['catapult', 'catapult', 'runway', 'runway', 'air', 'air', 'air', 'air', 'air', 'air', 'air'])
    expect(starts.map((start) => launch_of({ ...DEFAULT_CONFIG, task: 'joust', start })).every((launch) => launch === 'air')).toBe(true)
  })
})
