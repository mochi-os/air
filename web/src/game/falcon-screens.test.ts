// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { along, draw as dial, SCALES, show, SIZE as WINDOWS, swift, type Dial, type State as Needles, type Window } from './falcon-dials'
import { aimed, data, dispenser, draw, entry, fresh, HARM, LIGHT, PAGES, placed, press, rock, ROCKERS, shown, SIZE, span, strike, threats, type Contact, type Context, type Displays, type Edge, type Light, type Pod, type State } from './falcon-screens'

const D = Math.PI / 180, MILE = 1852, KNOT = 0.514444, FOOT = 0.3048
// what the display's typeface holds
const LETTERS = new Set(' "%\'()*+,-./:=?0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ\\_abcdefghijklmnopqrstuvwxyz°')

const contact = (name: string, bearing: number, range: number, more: Partial<Contact> = {}): Contact => ({
  name, north: range * MILE * Math.cos(bearing * D), east: range * MILE * Math.sin(bearing * D), altitude: 24000 * FOOT, heading: Math.PI, speed: 480 * KNOT, closure: 800 * KNOT, kind: 'hostile', source: 'radar', chosen: false, ...more,
})
const PICTURE = {} as CanvasImageSource
// watching is the pod at work, holding a thing.
const watching = (more: Partial<Pod> = {}): Pod => ({
  power: 'operating', mode: 'A-G', looks: true, masked: false, picture: PICTURE, narrow: true, zoom: 1.4, polarity: 'WHOT', track: 'POINT', gain: null,
  laser: { armed: true, firing: true, code: 1688 }, range: 9 * MILE, measured: true, bearing: 20 * D, elevation: -30 * D, half: { x: 0.3, y: 0.2 }, ...more,
})
function flying(more: Partial<State> = {}): State {
  return {
    clock: 63969, heading: 0, pitch: 3 * D, roll: -12 * D, altitude: 6400, groundspeed: 240, mode: 'MSL', arm: 'ARM',
    radar: { mode: 'TWS', silent: false, half: 30 * D, bars: 4, azimuth: 12 * D, elevation: 3 * D }, cursor: { azimuth: -14 * D, range: 26 * MILE, low: 2700, high: 9400 },
    contacts: [contact('first', 5, 19, { chosen: true }), contact('second', 20, 24), contact('third', -30, 31, { kind: 'unknown' }), contact('wing', 40, 8, { kind: 'friend', source: 'link' })], zone: { least: 1.5 * MILE, sure: 11 * MILE, most: 24 * MILE },
    stores: [{ station: 1, launcher: 'MRL', name: '120CP', count: 1, use: 'air' }, { station: 2, launcher: 'MRL', name: 'A-9X', count: 1, use: 'air' }, { station: 3, launcher: 'MAU', name: 'MK84', count: 1, use: 'ground' }, { station: 4, launcher: '', name: 'TK370', count: 1, use: '' }, { station: 7, launcher: 'MAU', name: 'MK82', count: 1, use: 'ground' }, { station: 9, launcher: 'MRL', name: '120CP', count: 1, use: 'air' }],
    gun: 510, weapon: '120CP', station: 1,
    emitters: [{ name: 'jet', letters: 'SU', bearing: 25 * D, place: null, level: 'lock', airborne: true, chosen: false }, { name: 'site', letters: '10', bearing: -50 * D, place: { north: 22 * MILE, east: -14 * MILE }, level: 'search', airborne: false, chosen: true }],
    pod: watching(),
    route: [{ number: 1, north: -9 * MILE, east: -3 * MILE }, { number: 2, north: 14 * MILE, east: 2 * MILE }], steer: { number: 2, bearing: 8 * D, range: 14.1 * MILE, time: 108, altitude: 900 }, floor: 500 * FOOT, fuel: { left: 2600, flow: 1.1, bingo: 900 },
    radios: ['305.00', '124.80'], code: '4000', countermeasures: { chaff: 60, flares: 14, low: 15, on: true }, ...more,
  }
}
// bare is the jet with everything that can be missing gone, and its numbers at their ends.
const bare = () => flying({
  clock: 0, pitch: -Math.PI / 2, roll: Math.PI, mode: 'NAV', arm: 'OFF', radar: { mode: 'STT', silent: true, half: 0, bars: 0, azimuth: 0, elevation: 0 }, cursor: null, contacts: [contact('on top', 0, 0, { speed: 0, chosen: true, altitude: 0 })],
  zone: null, stores: [], gun: 0, weapon: '', station: 0, emitters: [], pod: null, route: [], steer: null, floor: 0, fuel: { left: 0, flow: 0, bingo: 0 }, countermeasures: { chaff: 0, flares: 0, low: 0, on: false },
})

interface Said { words: string; x: number; y: number; turned: boolean }
// drawn runs a drawing on a canvas that keeps its words, and checks each number it is
// handed, each letter against the typeface, and that what it saves it restores.
function drawn(run: (c: Context) => void): Said[] {
  const said: Said[] = [], stack: { x: number; y: number; turned: boolean }[] = []
  let at = { x: 0, y: 0, turned: false }
  const own: Record<string, unknown> = {}
  const canvas = new Proxy(own, {
    get: (_, name: string) => name in own ? own[name] : (...list: unknown[]) => {
      for (const v of list.flat()) if (typeof v === 'number') expect(Number.isFinite(v), `${name}(${list})`).toBe(true)
      if (name === 'arc') expect(Number(list[2])).toBeGreaterThanOrEqual(0)
      if (name === 'save') stack.push(at)
      else if (name === 'restore') at = stack.pop()!
      else if (name === 'translate') at = { ...at, x: at.x + Number(list[0]), y: at.y + Number(list[1]) }
      else if (name === 'rotate') at = { ...at, turned: true }
      else if (name === 'fillText') {
        const words = String(list[0])
        expect([...words].filter((letter) => !LETTERS.has(letter)), words).toEqual([])
        expect(words).not.toMatch(/NaN|undefined|null|Infinity/)
        said.push({ words, x: at.x + Number(list[1]), y: at.y + Number(list[2]), turned: at.turned })
      }
    },
  })
  run(canvas as unknown as Context)
  expect(stack).toHaveLength(0)
  return said
}
const words = (run: (c: Context) => void) => drawn(run).map((s) => s.words)
const page = (d: Displays, s: State, side: 'left' | 'right' = 'left') => words((c) => draw(c, side, d, s))
const keys = (d: Displays, s: State, list: string[]) => list.map((key) => strike(d, s, key)).filter(Boolean)

describe("the F-16's two displays", () => {
  it('draws every page and the menu, plain or not, in any state, its words on the glass', () => {
    for (const s of [flying(), flying({ mode: 'AG', arm: 'SIM', weapon: 'gun' }), bare()])
      for (const name of PAGES)
        for (const change of [{}, { menu: true }, { plain: true }]) {
          const d = fresh()
          Object.assign(d.right, change)
          d.right.pages[0] = name
          const said = drawn((c) => draw(c, 'right', d, s))
          expect(said.map((w) => w.words)).toContain(name)
          for (const w of said) if (!w.turned) expect(w.x >= 0 && w.x <= 1000 && w.y >= 0 && w.y <= 1000, `${name}: ${w.words} at ${w.x}, ${w.y}`).toBe(true)
        }
  })

  it('opens the menu on the button of the page shown, and moves a page to where it is asked for', () => {
    const d = fresh(), s = flying()
    press(d, s, 'left', 'bottom', 2)
    expect(d.left.menu).toBe(true)
    press(d, s, 'left', 'right', 1) // SMS, which the right display had
    expect([shown(d.left), d.left.menu]).toEqual(['SMS', false])
    expect(d.right.pages).toEqual(['HSD', 'FCR', 'WPN']) // and takes what it gave way to
    const all = [...d.left.pages, ...d.right.pages].filter(Boolean)
    expect(new Set(all).size).toBe(all.length)
  })

  it('swaps the displays, the hands staying on the page they were on', () => {
    const d = fresh(), s = flying()
    press(d, s, 'right', 'bottom', 1)
    expect([shown(d.left), shown(d.right), d.sensor]).toEqual(['HSD', 'FCR', 'right'])
  })

  it('changes the range a step at a time and stops at its ends, the map following until it is parted', () => {
    const d = fresh(), s = flying()
    expect([d.range.radar, span(d)]).toEqual([40, 40])
    for (let i = 0; i < 9; i++) press(d, s, 'left', 'left', 1)
    expect([d.range.radar, span(d)]).toEqual([160, 160])
    press(d, s, 'right', 'left', 2) // coupled: the map's own arrows do nothing
    expect(span(d)).toBe(160)
    press(d, s, 'right', 'top', 2)
    press(d, s, 'right', 'left', 2)
    expect([d.range.radar, span(d)]).toEqual([160, 80])
    for (let i = 0; i < 9; i++) press(d, s, 'left', 'left', 2)
    expect([d.range.radar, span(d)]).toEqual([5, 80])
  })

  it('answers what a button asks of the jet', () => {
    const d = fresh(), s = flying()
    expect([press(d, s, 'left', 'top', 4), press(d, s, 'left', 'top', 2)]).toEqual(['radar silent', 'radar mode'])
    const ground = flying({ mode: 'AG', radar: { ...s.radar, mode: 'GM' } }) // the ground radar names itself alone, and its second button is bare
    expect(page(d, ground).filter((w) => ['GM', 'CRM', 'TWS'].includes(w))).toEqual(['GM'])
    expect(press(d, ground, 'left', 'top', 2)).toBe('')
    d.left.pages[0] = 'SMS'
    expect([press(d, s, 'left', 'left', 1), press(d, s, 'left', 'right', 1), press(d, s, 'left', 'bottom', 5)]).toEqual(['weapon gun', 'weapon A-9X', 'jettison'])
    expect(press(d, flying({ weapon: 'A-9X' }), 'left', 'right', 1)).toBe('weapon 120CP') // round again, past the bombs and the tank
    expect(['', 'MK84', 'MK82'].map((weapon) => press(d, flying({ mode: 'AG', weapon }), 'left', 'right', 1))).toEqual(['weapon MK84', 'weapon MK82', 'weapon MK84']) // against the ground, the bombs alone
    expect(press(d, bare(), 'left', 'right', 1)).toBe('')
    d.left.pages[0] = 'HAD'
    expect([press(d, s, 'left', 'right', 2), press(d, s, 'left', 'right', 3)]).toEqual(['emitter site', ''])
    d.left.pages[0] = 'TGP'
    expect([press(d, s, 'left', 'right', 1), press(d, bare(), 'left', 'right', 1)]).toEqual(['pod camera', ''])
  })

  it("shows the HARMs left, the station the next goes from, and what is heard ahead on its bearing", () => {
    const d = fresh(), stores: State['stores'] = [3, 7].map((station) => ({ station, launcher: 'LAU118', name: HARM, count: 1, use: 'ground' }))
    d.left.pages[0] = 'WPN'
    expect([press(d, flying(), 'left', 'top', 1), press(d, flying(), 'left', 'right', 2)]).toEqual(['', '']) // with none aboard
    expect(page(d, flying())).toContain('OFF')
    const s = flying({ mode: 'AG', weapon: HARM, station: 7, stores, emitters: [...flying().emitters, { name: 'behind', letters: '15', bearing: Math.PI, place: null, level: 'search', airborne: true, chosen: false }] })
    expect([press(d, s, 'left', 'top', 1), press(d, s, 'left', 'right', 2)]).toEqual([`weapon ${HARM}`, 'emitter site'])
    const said = drawn((c) => draw(c, 'left', d, s)), at = (letters: string) => said.filter((w) => w.words === letters && w.y === 500 && w.x < 900).map((w) => Math.round(w.x))
    expect([at('SU'), at('10'), at('15')]).toEqual([[658], [183], []]) // on the scale to the right and to the left, and off it behind: the names beside the buttons are past 900
    expect(said.map((w) => w.words)).toEqual(expect.arrayContaining([`2 ${HARM}`, 'STA 7', 'RDY']))
    expect(page(d, { ...s, weapon: '', station: 0 })).toEqual(expect.arrayContaining(['STA 3', 'STBY']))
  })

  it('places what the radar sees by its bearing and range, and names the one locked', () => {
    const d = fresh()
    expect(placed(d, 0, 40 * MILE)).toEqual({ x: 500, y: 90 })
    expect(placed(d, 60 * D, 0)).toEqual({ x: 930, y: 900 })
    const said = page(d, flying({ contacts: [contact('ahead', 0, 20, { chosen: true, altitude: 26000 * FOOT })] }))
    expect(said).toEqual(expect.arrayContaining(['26', '180', '480', '800'])) // its height, heading, speed and closure
    expect(said.some((w) => /^00[LR]$/.test(w) || /^18[LR]$/.test(w))).toBe(true)
  })

  it('shows on the radar only what the radar holds, and nothing while it is silent', () => {
    const friend = [contact('wing', 0, 10, { kind: 'friend', source: 'link', altitude: 33000 * FOOT })]
    expect(page(fresh(), flying({ contacts: friend, cursor: null }))).not.toContain('33')
    expect(page(fresh(), flying({ contacts: friend }), 'right')).toContain('33') // the map has the link's
    const quiet = page(fresh(), flying({ radar: { ...flying().radar, silent: true }, contacts: [contact('enemy', 0, 10, { altitude: 33000 * FOOT })] }))
    expect(quiet).toContain('STBY')
    expect(quiet).not.toContain('33')
  })

  it('counts the selected store over every station, and says whether the jet may fire', () => {
    const d = fresh()
    d.left.pages[0] = 'SMS'
    expect(page(d, flying())).toEqual(expect.arrayContaining(['2120CP', 'RDY', '51GUN', '1 TK370', 'S-J']))
    expect(page(d, flying({ arm: 'OFF' }))).toContain('SAF')
  })

  it('says on the pod’s page what it does, and why there is no picture', () => {
    const tgp = (more: Partial<Pod> | null) => { const d = fresh(); d.left.pages = ['TGP', 'FCR', '']; return page(d, flying({ clock: 0, pod: more && watching(more) })) }
    expect(tgp(null)).toContain('OFF')
    const cold = { looks: false, picture: null } as const
    expect(tgp({ ...cold, power: 'warming' })).toEqual(expect.arrayContaining(['STBY', 'NOT TIMED OUT']))
    expect(tgp({ ...cold, power: 'warming' })).not.toContain('CODE 1688')
    expect(tgp({ ...cold, power: 'standby' })).toContain('STBY')
    expect(tgp({ masked: true, picture: null })).toContain('MASK')
    const works = tgp({})
    expect(works).toEqual(expect.arrayContaining(['A-G', 'NARO', '1.4X', 'WHOT', 'IR  POINT', 'AGC', 'L 9.0']))
    expect(works).not.toContain('MASK')
    expect(tgp({ measured: false })).toContain('T 9.0')
    expect(tgp({ polarity: 'TV', track: '' })).toEqual(expect.arrayContaining(['TV']))
    expect(tgp({ gain: { gain: 1, level: 0 } })).toEqual(expect.arrayContaining(['MGC', '9G', '0L']))
  })

  it('answers the pod’s buttons with what they ask, the level’s only with the gain set by hand', () => {
    const d = fresh()
    d.left.pages = ['TGP', 'FCR', '']
    const asks = (pod: Pod) => (['top 1', 'top 2', 'top 3', 'right 1', 'left 3', 'left 4', 'left 5'] as const).map((key) => { const [edge, number] = key.split(' '); return press(d, flying({ pod }), 'left', edge as Edge, Number(number)) })
    expect(asks(watching())).toEqual(['pod mode', '', 'pod field', 'pod camera', 'pod gain', '', ''])
    expect(asks(watching({ gain: { gain: 0.5, level: 0.5 } })).slice(5)).toEqual(['pod level up', 'pod level down'])
    expect([aimed(d), aimed({ ...d, sensor: 'right' }), aimed({ ...d, left: { ...d.left, menu: true } })]).toEqual([true, false, false])
  })

  it("says the hands are elsewhere over the pod's picture", () => {
    const d = fresh()
    d.left.chosen = 2
    expect(page(d, flying())).not.toContain('NOT SOI')
    d.sensor = 'right'
    expect(page(d, flying())).toContain('NOT SOI')
  })
})

// Mark is one thing drawn: how, in what colour and how strongly.
interface Mark { how: string; colour: unknown; alpha: number; words: string; whole: boolean }
function marks(run: (c: Context) => void): Mark[] {
  const all: Mark[] = [], held: Record<string, unknown> = { globalAlpha: 1 }, stack: unknown[] = []
  run(new Proxy(held, {
    get: (_, name: string) => name in held ? held[name] : (...list: unknown[]) => {
      if (name === 'save') stack.push(held.globalAlpha)
      else if (name === 'restore') held.globalAlpha = stack.pop()
      else if (/^(fill|stroke)/.test(name)) all.push({ how: name, colour: name.startsWith('fill') ? held.fillStyle : held.strokeStyle, alpha: held.globalAlpha as number, words: name === 'fillText' ? String(list[0]) : '', whole: name === 'fillRect' && list[2] === SIZE.display.width })
    },
  }) as unknown as Context)
  expect(stack).toHaveLength(0)
  expect(held.globalAlpha).toBe(1)
  return all
}

describe("the rockers at a display's corners", () => {
  const set = (more: Partial<Light>): Light => ({ ...LIGHT, ...more })
  const seen = (light?: Light, d = fresh(), side: 'left' | 'right' = 'left', s = flying()) => marks((c) => draw(c, side, d, s, light))
  const tgp = () => { const d = fresh(); d.left.pages = ['TGP', 'FCR', '']; return d }
  const BLACK = '#04060a'

  it('go a tenth a press, stop at their ends, and leave the rest alone', () => {
    for (const name of ROCKERS) {
      const light = set({})
      rock(light, name, 1)
      expect(light, name).toEqual(LIGHT)
      for (const at of [0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1, 0, 0]) {
        rock(light, name, -1)
        expect(light, name).toEqual(set({ [name]: at }))
      }
      rock(light, name, 0) // let go
      expect(light[name]).toBe(0)
      rock(light, name, 1)
      expect(light[name]).toBe(0.1)
    }
  })

  it('leave a display as it was drawn before, all of them up', () => {
    for (const mark of seen()) expect(mark.alpha).toBe(1)
    expect(seen(set({}))).toEqual(seen())
    expect(seen().filter((mark) => mark.whole)).toHaveLength(1)
  })

  it('dim the symbols of every page, not its black nor the letters cut out of a block', () => {
    for (const page of PAGES) {
      const d = fresh()
      d.left.pages = [page, '', '']
      const s = flying({ pod: watching({ picture: null }) }), [before, after] = [seen(undefined, d, 'left', s), seen(set({ symbol: 0.4 }), d, 'left', s)]
      expect(after.length, page).toBe(before.length)
      expect(after.some((mark) => mark.alpha === 0.4), page).toBe(true)
      after.forEach((mark) => expect(mark.alpha, `${page} ${mark.how} ${mark.words}`).toBe(mark.colour === BLACK ? 1 : 0.4))
    }
    expect(seen(set({ symbol: 0 }))).toEqual([expect.objectContaining({ whole: true, colour: BLACK })])
  })

  it("raise a picture's black as its contrast falls, under the symbols", () => {
    const veils = [0.7, 0.3, 0].map((contrast) => {
      const all = seen(set({ contrast })), at = all.findIndex((mark) => mark.whole && mark.colour !== BLACK)
      expect(at).toBe(1) // over the black, before any symbol
      expect(all.slice(2)).toEqual(seen().slice(1))
      return all[at].alpha
    })
    expect(veils[0]).toBeGreaterThan(0)
    expect(veils[1]).toBeGreaterThan(veils[0])
    expect(veils[2]).toBeGreaterThan(veils[1])
    expect(veils[2]).toBeLessThan(1) // the pod's picture never goes altogether
  })

  it("lie over the pod's picture without painting it out, laid afresh on black each time", () => {
    const order = (light?: Light, pod: Pod | null = watching()) => {
      const all: string[] = []
      const canvas = new Proxy({} as Record<string, unknown>, {
        get: (own, name: string) => name in own ? own[name] : (...list: unknown[]) => {
          if (name === 'drawImage') { expect(list).toEqual([PICTURE, 0, 0, 1000, 1000]); expect(own.globalAlpha).toBeCloseTo(0.8); all.push('picture') }
          if (name === 'fillRect' && list[2] === 1000) all.push(own.fillStyle === BLACK ? 'black' : 'veil')
          if (name === 'fillText') { expect(own.globalAlpha).toBe(1); all.push('words') } // the picture alone is dimmed
        },
      })
      draw(canvas as unknown as Context, 'left', tgp(), flying({ pod }), light)
      return all.filter((one, i) => one !== all[i - 1])
    }
    expect(order()).toEqual(['black', 'picture', 'words'])
    expect(order(set({ contrast: 0.5 }))).toEqual(['black', 'picture', 'veil', 'words'])
    expect(order(undefined, watching({ picture: null }))).toEqual(['black', 'words'])
    expect(order(undefined, null)).toEqual(['black', 'words'])
  })

  it('edge each symbol in black over the picture, and on no other page', () => {
    const strokes = (pod: Pod | null) => {
      const all: { how: string; colour: unknown; width: number; list: unknown[] }[] = []
      const canvas = new Proxy({} as Record<string, unknown>, {
        get: (own, name: string) => name in own ? own[name] : (...list: unknown[]) => { if (/^stroke/.test(name)) all.push({ how: name, colour: own.strokeStyle, width: own.lineWidth as number, list }) },
      })
      draw(canvas as unknown as Context, 'left', tgp(), flying({ pod }))
      return all
    }
    const all = strokes(watching()), half = all.length / 2, under = all.slice(0, half), over = all.slice(half)
    expect(half).toBeGreaterThan(20)
    over.forEach((one, i) => expect(under[i]).toEqual({ ...one, colour: BLACK, width: one.width + 8 }))
    const dim = seen(set({ symbol: 0.4 }), tgp()).filter((mark) => !mark.whole), edges = dim.slice(0, dim.length / 2)
    expect(edges.every((mark) => mark.colour === BLACK && mark.alpha === 0.4)).toBe(true) // they fade with their symbols
    expect(over.filter((one) => one.colour === BLACK).length).toBeLessThan(4) // the letters cut out of a lit label alone
    const plain = strokes(watching({ picture: null }))
    expect(over).toEqual(plain.map((one) => ({ ...one, width: one.width + 3 }))) // the same symbols, heavier
  })

  it("weaken what the radar has found, on its page alone, and none of the page's own marks", () => {
    const quiet = seen(set({ gain: 0.3 })), dim = quiet.filter((mark) => mark.alpha < 1)
    expect(dim.length).toBeGreaterThan(0)
    dim.forEach((mark) => expect(mark.alpha).toBeCloseTo(0.3))
    expect(dim.filter((mark) => mark.words).map((mark) => mark.words)).toEqual(['24', '24', '24']) // the three it holds, their heights; the link's wingman is not on it
    seen(set({ gain: 0.5, symbol: 0.5 })).filter((mark) => mark.words === '24').forEach((mark) => expect(mark.alpha).toBeCloseTo(0.25))
    for (const page of PAGES.filter((one) => one !== 'FCR')) {
      const d = fresh()
      d.left.pages = [page, '', '']
      expect(seen(set({ gain: 0 }), d), page).toEqual(seen(undefined, d))
    }
  })
})

describe('the data entry display and its keys', () => {
  it('has five rows of 24 on every page', () => {
    for (const s of [flying(), bare()])
      for (const topic of ['CNI', 'ALOW', 'STPT', 'CRUS', 'TIME', 'COM1', 'COM2', 'IFF', 'LIST'] as const)
        for (const typed of ['', '12345'])
          for (const wrong of [false, true]) {
            const d = fresh()
            d.entry = { topic, typed, wrong }
            expect(entry(d, s).map((r) => r.length), topic).toEqual([24, 24, 24, 24, 24])
            drawn((c) => data(c, d, s))
          }
  })

  it("has the film's first page", () => {
    const rows = entry(fresh(), flying())
    expect([rows[0].trim(), rows[2].trim(), rows[4]]).toEqual([expect.stringMatching(/^UHF {2}305\.00 {2}STPT/), 'VHF  124.80  17:46:09', expect.stringMatching(/^M1234 C {2}4000 +14\.1/)])
  })

  it('takes a height to warn at, refuses one too high, and lets it be put right', () => {
    const d = fresh(), s = flying()
    expect(keys(d, s, ['digit_2', 'digit_8', 'digit_0', 'digit_0', 'enter'])).toEqual(['floor 800'])
    expect(keys(d, s, ['digit_9', 'digit_9', 'digit_9', 'digit_9', 'digit_9', 'digit_9', 'enter'])).toEqual([])
    expect([d.entry.wrong, d.entry.typed]).toEqual([true, '99999'])
    expect(keys(d, s, ['recall', 'digit_5', 'digit_0', 'digit_1', 'recall', 'enter'])).toEqual(['floor 50'])
    strike(d, s, 'entry_lateral', -1)
    expect(d.entry).toEqual({ topic: 'CNI', typed: '', wrong: false })
  })

  it('takes a point of the route, a frequency and a code, and only ones there are', () => {
    const s = flying()
    const after = (list: string) => keys(fresh(), s, list.split(' '))
    expect(after('digit_4 digit_2 enter')).toEqual(['steer 2'])
    expect(after('digit_4 digit_7 enter')).toEqual([])
    expect(after('radio_first digit_2 digit_5 digit_1 digit_2 digit_5 enter')).toEqual(['radio 1 251.25'])
    expect(after('radio_second digit_2 digit_5 digit_1 enter')).toEqual([])
    expect(after('radio_second digit_1 digit_2 digit_1 digit_5 enter')).toEqual(['radio 2 121.50'])
    expect(after('identify digit_1 digit_2 digit_0 digit_0 enter')).toEqual(['code 1200'])
    expect(after('identify digit_1 digit_9 digit_0 digit_0 enter')).toEqual([])
  })

  it('steps the route on the switch, and turns a mode off by its own key', () => {
    const d = fresh()
    expect([strike(d, flying(), 'entry_vertical', 1), strike(d, flying(), 'entry_vertical', -1)]).toEqual(['steer next', 'steer previous'])
    expect([strike(d, flying({ mode: 'NAV' }), 'mode_air'), strike(d, flying(), 'mode_air'), strike(d, flying(), 'mode_ground')]).toEqual(['mode MSL', 'mode NAV', 'mode AG'])
  })
})

describe('the threat scope and the dispenser', () => {
  it('puts an emitter on its bearing, nearer the middle the worse it is', () => {
    const at = (level: 'search' | 'lock' | 'launch') => {
      const one = drawn((c) => threats(c, flying({ emitters: [{ name: 'site', letters: '10', bearing: Math.PI / 2, place: null, level, airborne: false, chosen: false }] })))[0]
      expect(one.y).toBeCloseTo(SIZE.threat_scope.height / 2, 3)
      return one.x - SIZE.threat_scope.width / 2
    }
    expect(at('search')).toBeGreaterThan(at('lock'))
    expect(at('lock')).toBeGreaterThan(at('launch'))
    expect(at('launch')).toBeGreaterThan(44)
  })
  it('warns of what runs low, and shows nothing switched off', () => {
    expect(words((c) => dispenser(c, flying()))).toEqual(['   0', '   0', '  60', 'LO 14'])
    expect(words((c) => dispenser(c, bare()))).toEqual([])
  })
})

const steady = (more: Partial<Needles> = {}): Needles => ({
  powered: true, clock: 36615, airspeed: 350 * KNOT, mach: 0.82, altitude: 14830 * FOOT, pressure: 1013.25, pitch: 8 * D, roll: -20 * D, heading: 205 * D, alpha: 9 * D, climb: 12, course: { set: 240 * D, bearing: 300 * D, range: 38 * MILE, off: 0.8, to: true }, bug: Math.PI,
  engine: { speed: 0.91, heat: 780, nozzle: 0.12, oil: 45, flow: 0.9 }, fuel: { total: 4100, forward: 1300, aft: 1150 }, hydraulics: [3050, 3020], oxygen: 4.2, emergency: 1, cabin: 2400, channel: 12, speedbrake: 0, ...more,
})
const DIALS: Dial[] = ['airspeed', 'altitude', 'attitude', 'course', 'standby_attitude', 'oil_pressure', 'nozzle_position', 'engine_speed', 'engine_temperature', 'fuel_quantity', 'hydraulic_a', 'hydraulic_b', 'oxygen', 'emergency_fuel', 'cabin_altitude', 'clock']

describe("the F-16's dials", () => {
  it('draws every dial and window, at rest, in flight and past its scale', () => {
    const still = steady({ powered: false, clock: 0, airspeed: 0, mach: 0, altitude: -90, pitch: 0, roll: 0, heading: 0, alpha: 0, climb: 0, course: { set: 0, bearing: null, range: null, off: null, to: false }, bug: 0, engine: { speed: 0, heat: 15, nozzle: 1, oil: 0, flow: 0 }, fuel: { total: 0, forward: 0, aft: 0 }, hydraulics: [0, 0], oxygen: 0, emergency: 0, cabin: -90, channel: 0, speedbrake: 0 })
    const past = steady({ clock: 86399, airspeed: 700, mach: 2.4, altitude: 30000, pitch: -Math.PI / 2, roll: Math.PI, heading: -7, alpha: 1.6, climb: -400, engine: { speed: 1.3, heat: 1500, nozzle: 1.2, oil: 200, flow: 9 }, fuel: { total: 9000, forward: 4000, aft: 4000 }, hydraulics: [9000, 9000], oxygen: 9, emergency: 2, cabin: 30000, channel: 99, speedbrake: 1 })
    for (const s of [still, steady(), past]) {
      for (const name of DIALS) drawn((c) => dial(c, name, s))
      for (const name of Object.keys(WINDOWS) as Window[]) drawn((c) => show(c, name, s))
    }
  })

  it("stands its needles where the photo's numbers are", () => {
    for (const [knots, angle] of [[100, 35], [200, 134], [300, 185], [400, 228], [500, 260], [600, 288], [700, 314]]) expect(Math.abs(swift(knots) - angle), `${knots} knots`).toBeLessThanOrEqual(4.1)
    expect([along(SCALES.speed, 70), along(SCALES.speed, 100), along(SCALES.heat, 800) , along(SCALES.hydraulic, 3000), along(SCALES.oil, 100), along(SCALES.fuel, 0), along(SCALES.nozzle, 100)]).toEqual([138, 282, 270, 340, 405, 227, 293].map((v) => expect.closeTo(v, 0)))
    expect([along(SCALES.oil, -5), along(SCALES.oil, 500)]).toEqual([135, 405]) // held at its ends
  })

  it('counts height, fuel and course on its drums', () => {
    expect(words((c) => dial(c, 'altitude', steady()))).toEqual(expect.arrayContaining(['1', '4', '8', '2992']))
    expect(words((c) => show(c, 'fuel_flow', steady())).join('')).toBe('07100')
    expect(words((c) => show(c, 'course_distance', steady())).join('')).toBe('038')
    expect(words((c) => show(c, 'course_selected', steady({ course: { ...steady().course, set: 359.8 * D } }))).join('')).toBe('000')
  })

  it("reads the standby compass's card as it lies, its numbers falling to the right", () => {
    const said = drawn((c) => show(c, 'compass', steady({ heading: 195 * D }))).sort((a, b) => a.x - b.x).map((w) => w.words)
    expect(said).toEqual(['24', '21', 'S', '15'])
  })

  it('shows its flags without current', () => {
    for (const run of [(c: Context) => show(c, 'alpha_tape', steady({ powered: false })), (c: Context) => show(c, 'vertical_speed_tape', steady({ powered: false })), (c: Context) => dial(c, 'attitude', steady({ powered: false }))]) expect(words(run)).toContain('OFF')
  })
})

// The cockpit's build stays out of git until it ships: a clone without it skips this.
const at = `${process.env.AIR_FALCON_COCKPIT ?? fileURLToPath(new URL('../assets/f16-cockpit-new', import.meta.url))}.json`
describe.skipIf(!existsSync(at))("the screens against the cockpit's points file", () => {
  const cockpit = () => (JSON.parse(readFileSync(at, 'utf8')) as { cockpit: { screens: Record<string, unknown>; dials: Record<string, unknown>; grips: Record<string, unknown> } }).cockpit
  it('draws each dial and each screen it has, and no other', () => {
    expect(Object.keys(cockpit().dials).sort()).toEqual([...DIALS].sort())
    expect(Object.keys(cockpit().screens).sort()).toEqual([...Object.keys(WINDOWS), 'data_entry', 'threat_scope', 'dispenser_readout', 'display_left', 'display_right'].sort())
  })
  it('knows its keys by the names of the grips', () => {
    const grips = cockpit().grips
    const named = [...Array.from({ length: 10 }, (_, i) => `digit_${i}`), 'radio_first', 'radio_second', 'identify', 'list', 'list_step', 'recall', 'enter', 'mode_air', 'mode_ground', 'entry_vertical']
    for (const side of ['left', 'right']) for (const edge of ['top', 'right', 'bottom', 'left'] as Edge[]) for (let i = 1; i <= 5; i++) named.push(`display_${side}_${edge}_${i}`)
    expect(named.filter((name) => !(name in grips))).toEqual([])
  })
})
