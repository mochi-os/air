// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import { type Airframe } from './airframes'
import data from './airframes.json'
import * as delivery from './delivery'
import { carried, emptied, jammed, jettison, normalize, ORDNANCE, taken } from './stores'

// Air-to-ground stores management (#20): the weapons aboard, the one selected,
// its five delivery programs, and the order its stations release in.
const STRIKE = normalize({
  1: { fixture: 'rail', stores: ['9m'] },
  2: { fixture: 'pylon', stores: ['blu111'] },
  3: { fixture: 'pylon', stores: ['blu111'] },
  7: { fixture: 'pylon', stores: ['blu111'] },
  8: { fixture: 'pylon', stores: ['blu111'] },
  9: { fixture: 'rail', stores: ['9m'] },
})
const selected = () => {
  const state = delivery.fresh()
  delivery.select(state, STRIKE, 'blu111')
  return state
}

describe('the weapons aboard', () => {
  it('lists each air-to-ground store once, and no missile or tank', () => {
    expect(delivery.weapons(STRIKE)).toEqual(['blu111'])
    expect(delivery.weapons(normalize({ 1: { fixture: 'rail', stores: ['9m'] }, 5: { fixture: 'pylon', stores: ['tank'] } }))).toEqual([])
  })

  it('counts them', () => {
    expect(delivery.count(STRIKE, 'blu111')).toBe(4)
    expect(delivery.count(jettison(STRIKE, 3, 'stores'), 'blu111')).toBe(3)
  })
})

describe('the release order', () => {
  it('runs outboard pair first, each pair port first', () => {
    expect(delivery.order(STRIKE, 'blu111')).toEqual([
      { station: 2, name: 'blu1112' },
      { station: 8, name: 'blu1118' },
      { station: 3, name: 'blu1113' },
      { station: 7, name: 'blu1117' },
    ])
    expect(delivery.stations(STRIKE, 'blu111')).toEqual([2, 8, 3, 7])
  })
  it('leaves the centreline till last, the port one of its two first', () => {
    const load = normalize({ ...STRIKE, 5: { fixture: 'bru33', stores: ['blu111', 'blu111'] } })
    expect(delivery.order(load, 'blu111').map((e) => e.name)).toEqual(['blu1112', 'blu1118', 'blu1113', 'blu1117', 'blu1115c', 'blu1115d'])
    expect(delivery.count(load, 'blu111')).toBe(6)
  })

  // Every jet's own stations and fixtures: read as the F/A-18C's, the Rafale's racks hold nothing.
  it('is that of the jet carrying them', () => {
    const rack = { fixture: 'at730', stores: ['hammer', 'hammer', 'hammer'] }
    const load = normalize({ 3: rack, 12: rack }, 'rafale'), state = delivery.fresh()
    expect(delivery.order(load, 'hammer', 'rafale').map((e) => e.name)).toEqual(['hammer3a', 'hammer12a', 'hammer3b', 'hammer12b', 'hammer3c', 'hammer12c'])
    expect([delivery.count(load, 'hammer', 'rafale'), delivery.count(load, 'hammer')]).toEqual([6, 0])
    expect([delivery.select(state, load, 'hammer'), delivery.priority(state, load, 'rafale'), delivery.salvo(state, load, 2, 'rafale')]).toEqual([true, 3, [3, 12]])
    expect([delivery.step(state, load, 'rafale'), delivery.next(state, load, 'rafale')]).toEqual([true, { station: 12, name: 'hammer12a' }])
  })
  it('pairs the stations as they stand on the wings, however they are numbered', () => {
    const load = Object.fromEntries([3, 4, 7, 8].map((station) => [station, { fixture: 'pylon', stores: ['paveway4'] }]))
    expect(delivery.stations(load, 'paveway4', 'typhoon')).toEqual([4, 3, 8, 7])
    expect(delivery.stations(Object.fromEntries([3, 7].map((station) => [station, { fixture: 'launcher', stores: ['agm88'] }])), 'agm88', 'f16c52')).toEqual([3, 7])
  })
  it('reaches every air-to-ground store any jet can hang', () => {
    const missed: string[] = []
    let tried = 0
    for (const [aircraft, { stores }] of Object.entries(data.aircraft as unknown as Record<string, Airframe>))
      stores.stations.forEach((station, at) => {
        for (const fixture of station.fixtures)
          for (const id of new Set((fixture.places ?? []).flatMap((place) => Object.keys(place)).filter((id) => id in ORDNANCE))) {
            tried++
            const slot = { fixture: fixture.name, stores: fixture.places!.map((place) => (id in place ? id : '')) }
            if (delivery.count({ [String(at + 1)]: slot }, id, aircraft) !== slot.stores.filter(Boolean).length * (ORDNANCE[id].holds?.count ?? 1)) missed.push(`${aircraft} ${at + 1} ${fixture.name} ${id}`)
          }
      })
    expect(tried).toBeGreaterThan(20)
    expect(missed).toEqual([])
  })

  it.each([['lau117', 'agm65e'], ['lau118', 'agm88'], ['pylon', 'agm84d']])('gives a missile only carried, on the %s, no program to step through and no option to set, but STEP', (fixture, missile) => {
    const load = normalize(Object.fromEntries([2, 3, 7, 8].map((station) => [station, { fixture, stores: [missile] }]))), state = delivery.fresh()
    expect(delivery.weapons(load)).toEqual([missile])
    expect(delivery.select(state, load, missile)).toBe(true)
    expect([delivery.offered(state), delivery.open(state, 'electronic'), delivery.cycle(state), state.program]).toEqual([[], false, false, {}])
    expect(delivery.stations(load, missile)).toEqual([2, 8, 3, 7])
    expect(delivery.step(state, load)).toBe(true)
    expect(delivery.priority(state, load)).toBe(8)
  })

  it("launches a HARM by hand, one a press, from either wing's launcher, with no fall worked out for it", () => {
    const load = normalize({ 3: { fixture: 'launcher', stores: ['agm88'] }, 7: { fixture: 'launcher', stores: ['agm88'] } }, 'f16c52'), state = delivery.fresh()
    expect(delivery.weapons(load)).toEqual(['agm88'])
    expect(delivery.select(state, load, 'agm88')).toBe(true)
    expect(delivery.current(state)).toMatchObject({ mode: 'manual', mechanical: 'off', electronic: 'instant', quantity: 1 })
    expect([delivery.offered(state, 'f16c52').length > 0, delivery.open(state, delivery.offered(state, 'f16c52')[0], 'f16c52'), delivery.cycle(state, 'f16c52')]).toEqual([true, true, true]) // the F/A-18C, which only carries it, has none of these
    delivery.cycle(state, 'f16c52')
    expect(delivery.salvo(state, load, 1, 'f16c52')).toEqual([3])
    expect(delivery.next(state, load, 'f16c52')).toEqual({ station: 3, name: 'agm883' })
    expect(normalize({ 3: { fixture: 'launcher', stores: ['agm88'] } }, 'f16c52plus')['3'].stores).toEqual([]) // Pakistan has none
  })

  it('launches an anti-ship missile by hand, one a press, the outer pair first', () => {
    const rack = { fixture: 'rack', stores: ['yj83k'] }, load = normalize({ 3: rack, 4: rack, 9: rack, 10: rack }, 'j15t'), state = delivery.fresh()
    expect(delivery.weapons(load)).toEqual(['yj83k'])
    expect(delivery.select(state, load, 'yj83k')).toBe(true)
    expect(delivery.current(state)).toMatchObject({ mode: 'manual', mechanical: 'off', electronic: 'instant', quantity: 1 })
    expect(delivery.valid(delivery.current(state)!, 'yj83k')).toBe(true)
    expect(delivery.stations(load, 'yj83k', 'j15t')).toEqual([3, 10, 4, 9])
    expect(delivery.salvo(state, load, 1, 'j15t')).toEqual([3])
  })

  it('releases from the order\'s first station, nothing with no weapon selected', () => {
    expect(delivery.priority(delivery.fresh(), STRIKE)).toBe(0)
    expect(delivery.priority(selected(), STRIKE)).toBe(2)
  })

  it('takes the two missiles of the Su-57 one a press, from the port station first', () => {
    const load = normalize({ 2: { fixture: 'ejector', stores: ['kh58'] }, 5: { fixture: 'ejector', stores: ['kh58'] } }, 'su57'), state = delivery.fresh()
    expect(delivery.weapons(load)).toEqual(['kh58'])
    expect(delivery.select(state, load, 'kh58')).toBe(true)
    expect(delivery.current(state)).toMatchObject({ mode: 'manual', electronic: 'instant', quantity: 1 })
    expect(delivery.stations(load, 'kh58', 'su57')).toEqual([2, 5])
    expect(delivery.next(state, load, 'su57')).toEqual({ station: 2, name: 'kh582' })
  })

  it('steps round the stations carrying the weapon', () => {
    const state = selected()
    const seen = [1, 2, 3, 4].map(() => (delivery.step(state, STRIKE), delivery.priority(state, STRIKE)))
    expect(seen).toEqual([8, 3, 7, 2])
    const none = delivery.fresh()
    expect(delivery.step(none, STRIKE)).toBe(false) // nothing selected: no station to step to, and the press is not taken
    expect(none.station).toBe(0)
  })

  it('tells a weapon\'s entries by the store each carries, not by a prefix of their names', () => {
    expect(delivery.order(STRIKE, '')).toEqual([])
    expect(delivery.order(STRIKE, 'blu')).toEqual([]) // a store id that begins another's takes none of its entries
    expect(delivery.count(STRIKE, 'blu1112')).toBe(0)
  })

  it('offers no step with the weapon on one station', () => {
    const one = normalize({ 3: { fixture: 'pylon', stores: ['blu111'] } })
    const state = delivery.fresh()
    delivery.select(state, one, 'blu111')
    expect(delivery.step(state, one)).toBe(false)
  })

  it('falls back to the order\'s first station once the one stepped to is empty', () => {
    const state = selected()
    delivery.step(state, STRIKE)
    expect(delivery.priority(state, jettison(STRIKE, 8, 'stores'))).toBe(2)
  })

  // A release takes MULT stations at once (#22), from the one releasing next
  it('lets the next stations in the order go together, from the one releasing next and round', () => {
    const state = selected()
    expect(delivery.salvo(state, STRIKE, 1)).toEqual([2])
    expect(delivery.salvo(state, STRIKE, 2)).toEqual([2, 8]) // a pair, port and starboard
    delivery.step(state, STRIKE)
    delivery.step(state, STRIKE)
    expect(delivery.salvo(state, STRIKE, 3)).toEqual([3, 7, 2]) // from the station a STEP chose, round the order
    expect(delivery.salvo(state, STRIKE, 6)).toEqual([3, 7, 2, 8]) // each station once
    expect(delivery.salvo(state, jettison(jettison(STRIKE, 2, 'stores'), 3, 'stores'), 2)).toEqual([8, 7]) // the stepped-to station gone, from the order's first left
    expect(delivery.salvo(delivery.fresh(), STRIKE, 2)).toEqual([]) // nothing selected
  })
})

// A dispenser of flares lets them go one a press, and is a weapon while it has any.
describe('the release of flares from dispensers', () => {
  const PODS = normalize({ 3: { fixture: 'pylon', stores: ['suu25'] }, 9: { fixture: 'pylon', stores: ['suu25'] } }, 'a10c')
  const names = [3, 9].map((station) => carried(station, PODS[String(station)], 'a10c')[0].name)
  it('counts every flare, and turns from pod to pod', () => {
    const state = delivery.fresh()
    delivery.select(state, PODS, 'suu25')
    expect(delivery.count(PODS, 'suu25', 'a10c')).toBe(16)
    const order = delivery.order(PODS, 'suu25', 'a10c').map((e) => e.station)
    expect(order).toHaveLength(16)
    expect(new Set(order.slice(0, 2)).size).toBe(2)
    expect(delivery.current(state)).toMatchObject({ mode: 'manual', quantity: 1, interval: 0 })
  })
  it('drops a pod with nothing left from the order, and the weapon with the last of them', () => {
    let load = PODS
    for (let k = 0; k < 8; k++) load = taken(load, 3, names[0], 'a10c')
    expect(new Set(delivery.order(load, 'suu25', 'a10c').map((e) => e.station))).toEqual(new Set([9]))
    expect(delivery.weapons(load)).toContain('suu25')
    for (let k = 0; k < 8; k++) load = taken(load, 9, names[1], 'a10c')
    expect(delivery.weapons(load)).toEqual([])
    expect(delivery.count(load, 'suu25', 'a10c')).toBe(0)
  })
})

// Pairs on BRU-33 racks: a release takes one of a pair, and the wings stay within a bomb of each other.
describe('the release order from twin racks', () => {
  const PAIRS = normalize({ 2: { fixture: 'bru33', stores: ['blu111', 'blu111'] }, 3: { fixture: 'pylon', stores: ['blu111'] }, 8: { fixture: 'bru33', stores: ['blu111', 'blu111'] } })
  const paired = () => {
    const state = delivery.fresh()
    delivery.select(state, PAIRS, 'blu111')
    return state
  }
  it('takes the outboard of each pair, port then starboard, then the inboard', () => {
    expect(delivery.order(PAIRS, 'blu111').map((e) => e.name)).toEqual(['blu1112c', 'blu1118c', 'blu1112d', 'blu1118d', 'blu1113'])
    expect(delivery.stations(PAIRS, 'blu111')).toEqual([2, 8, 3])
    expect(delivery.count(PAIRS, 'blu111')).toBe(5)
  })
  it('evens the wings first, from the station with the most left', () => {
    expect(delivery.order(emptied(PAIRS, 2, 'blu1112c'), 'blu111').map((e) => e.name)).toEqual(['blu1118c', 'blu1112d', 'blu1118d', 'blu1113'])
  })
  it('says which entry goes next, and lets a STEP choose the station of one release alone', () => {
    const state = paired()
    expect(delivery.next(state, PAIRS)).toEqual({ station: 2, name: 'blu1112c' })
    delivery.step(state, PAIRS)
    expect(delivery.next(state, PAIRS)).toEqual({ station: 8, name: 'blu1118c' })
    delivery.released(state, 2)
    expect(state.station).toBe(8) // another station's release leaves it
    delivery.released(state, 8)
    expect(delivery.next(state, PAIRS)).toEqual({ station: 2, name: 'blu1112c' })
    expect(delivery.next(delivery.fresh(), PAIRS)).toBeNull()
  })
  it('takes GBU-38s from BRU-55s in the same order', () => {
    const smart = normalize({ 2: { fixture: 'bru55', stores: ['gbu38', 'gbu38'] }, 3: { fixture: 'pylon', stores: ['gbu38'] }, 8: { fixture: 'bru55', stores: ['gbu38', 'gbu38'] } })
    expect(delivery.order(smart, 'gbu38').map((e) => e.name)).toEqual(['gbu382c', 'gbu388c', 'gbu382d', 'gbu388d', 'gbu383'])
    expect([delivery.stations(smart, 'gbu38'), delivery.count(smart, 'gbu38')]).toEqual([[2, 8, 3], 5])
    expect(delivery.order(emptied(smart, 2, 'gbu382c'), 'gbu38')[0].name).toBe('gbu388c')
  })
  it('lets a station go once in a salvo', () => {
    expect(delivery.salvo(paired(), PAIRS, 5)).toEqual([2, 8, 3])
  })
  it('passes over a jammed rack, whose weapon stays aboard and selected with nothing to let go', () => {
    const state = paired(), port = jammed(PAIRS, [2])
    expect(delivery.order(port, 'blu111').map((e) => e.name)).toEqual(['blu1118c', 'blu1118d', 'blu1113'])
    expect([delivery.priority(state, port), delivery.salvo(state, port, 5)]).toEqual([8, [8, 3]])
    const only = jammed(normalize({ 2: { fixture: 'bru33', stores: ['blu111', 'blu111'] } }), [2])
    expect([delivery.weapons(only), delivery.sync(state, only), state.selected]).toEqual([['blu111'], false, 'blu111'])
    expect([delivery.count(only, 'blu111'), delivery.next(state, only), delivery.priority(state, only), delivery.salvo(state, only, 2), delivery.step(state, only)]).toEqual([0, null, 0, [], false])
  })
})

// Rockets, from the pods that hold them: aimed as the gun is, one a press or two from different pods.
describe('the rockets', () => {
  const pair = { fixture: 'bru33', stores: ['lau61', 'lau61'] }
  const PODS = normalize({ 2: pair, 3: { fixture: 'pylon', stores: ['blu111'] }, 8: { fixture: 'bru33', stores: ['lau61', ''] } })
  const ONE = normalize({ 2: { fixture: 'bru33', stores: ['lau61', ''] }, 3: { fixture: 'pylon', stores: ['blu111'] } })
  const armed = (load = PODS) => {
    const state = delivery.fresh()
    delivery.select(state, load, 'lau61')
    return state
  }
  const less = (load: typeof PODS, station: number, name: string, count: number) => {
    let out = load
    for (let k = 0; k < count; k++) out = taken(out, station, name)
    return out
  }
  it('are a weapon while any pod has one, counted one by one', () => {
    expect(delivery.weapons(PODS)).toEqual(['lau61', 'blu111'])
    expect([delivery.count(PODS, 'lau61'), delivery.count(less(PODS, 2, 'lau612d', 4), 'lau61')]).toEqual([57, 53])
    const empty = less(ONE, 2, 'lau612c', 19), state = armed(ONE)
    expect(delivery.weapons(empty)).toEqual(['blu111'])
    expect([delivery.sync(state, empty), state.selected]).toEqual([true, ''])
  })
  it('come in CCIP, one a press, ready to fire, and take CCIP or MAN and no other option', () => {
    const state = armed()
    expect(delivery.current(state)).toEqual({ mode: 'ccip', mechanical: 'nose', electronic: 'off', drag: 'free', quantity: 1, multiple: 1, interval: 0, reticle: 0 })
    expect(delivery.valid(delivery.current(state)!, 'lau61')).toBe(true)
    expect([delivery.offered(state), delivery.open(state, 'mode'), delivery.cycle(state)]).toEqual([[], false, false])
    expect([delivery.aim(state, 'auto'), delivery.current(state)!.mode]).toEqual([false, 'ccip'])
    expect([delivery.aim(state, 'manual'), delivery.current(state)!.mode, state.gun.mode]).toEqual([true, 'manual', 'ccip'])
    const bombs = delivery.fresh()
    delivery.select(bombs, PODS, 'blu111')
    expect([delivery.aim(bombs, 'manual'), delivery.current(bombs)!.mode]).toEqual([false, 'ccip']) // a bomb's mode is its program's option
  })
  it('take their reticle\'s depression in MAN alone, and no quantity', () => {
    const state = armed()
    expect(delivery.enter(state, 'RTCL', 30)).toBe(false)
    delivery.aim(state, 'manual')
    expect([delivery.enter(state, 'RTCL', 30), delivery.current(state)!.reticle]).toEqual([true, 30])
    expect(['QTY', 'MULT', 'INT'].map((field) => delivery.enter(state, field, 2))).toEqual([false, false, false])
    expect(delivery.current(state)!.quantity).toBe(1)
  })
  it('fire one a press on SGL, from wing to wing and a rack\'s two pods in turn, the heavier wing first', () => {
    const run = (load: typeof PODS) => {
      const state = armed(load), fired: string[] = []
      for (let k = 0; k < 6; k++) {
        const { station, name } = delivery.next(state, load)!
        expect(delivery.salvo(state, load, 1)).toEqual([station])
        fired.push(name.slice(5))
        load = taken(load, station, name)
      }
      return fired
    }
    expect(run(normalize({ 2: pair, 8: pair }))).toEqual(['2c', '8c', '2d', '8d', '2c', '8c'])
    expect(run(PODS)).toEqual(['2c', '2d', '2c', '2d', '2c', '2d'])
  })
  it('fire two on SAL, from different pods, a rack\'s two among them, and one from the last with any', () => {
    const state = armed()
    expect([delivery.firing(state, PODS), delivery.fire(state, PODS, 'salvo'), delivery.firing(state, PODS)]).toEqual(['single', true, 'salvo'])
    expect(delivery.current(state)).toMatchObject({ quantity: 2, multiple: 2 })
    expect(delivery.salvo(state, normalize({ 2: pair, 8: pair }), 2)).toEqual([2, 8])
    expect(delivery.salvo(state, PODS, 2)).toEqual([2, 2]) // one from each pod of the heavier wing's rack
    const rack = normalize({ 2: pair }), last = less(rack, 2, 'lau612d', 19)
    expect([delivery.firing(state, rack), delivery.salvo(state, rack, 2)]).toEqual(['salvo', [2, 2]])
    expect([delivery.firing(state, last), delivery.salvo(state, last, 2)]).toEqual(['', [2]])
    expect([delivery.fire(state, PODS, 'single'), delivery.current(state)!.quantity, delivery.current(state)!.multiple]).toEqual([true, 1, 1])
  })
  it('offer SGL and SAL with more than one pod alone, and STEP on SGL alone', () => {
    const one = armed(ONE)
    expect([delivery.firing(one, ONE), delivery.fire(one, ONE, 'salvo'), delivery.current(one)!.quantity]).toEqual(['', false, 1])
    const state = armed(), first = delivery.next(state, PODS)!.station
    expect(delivery.fire(state, PODS, 'both')).toBe(false)
    expect(delivery.step(state, PODS)).toBe(true)
    expect(delivery.next(state, PODS)!.station).not.toBe(first)
    delivery.fire(state, PODS, 'salvo')
    expect([state.station, delivery.step(state, PODS), delivery.next(state, PODS)!.station]).toEqual([0, false, first])
    const bombs = delivery.fresh()
    delivery.select(bombs, PODS, 'blu111')
    expect([delivery.firing(bombs, PODS), delivery.fire(bombs, PODS, 'salvo')]).toEqual(['', false])
  })
})

describe('the release tone option', () => {
  it('starts unboxed and cycles TONE1, TONE2 and unboxed', () => {
    const state = delivery.fresh()
    expect(state.tone).toBe('')
    expect([1, 2, 3, 4].map(() => (delivery.tone(state), state.tone))).toEqual(['one', 'two', '', 'one'])
  })
})

describe('the weapon selected', () => {
  it('is selected by its option and unselected by it again', () => {
    const state = delivery.fresh()
    expect(delivery.select(state, STRIKE, 'blu111')).toBe(true)
    expect(state.selected).toBe('blu111')
    expect(delivery.select(state, STRIKE, 'blu111')).toBe(true)
    expect(state.selected).toBe('')
  })

  it('must be aboard', () => {
    const state = delivery.fresh()
    expect(delivery.select(state, STRIKE, 'tank')).toBe(false)
    expect(delivery.select(state, normalize({}), 'blu111')).toBe(false)
    expect(state.selected).toBe('')
  })

  it('closes an option\'s choices and forgets a step when it changes', () => {
    const state = selected()
    delivery.step(state, STRIKE)
    delivery.open(state, 'mode')
    delivery.select(state, STRIKE, 'blu111')
    expect(state).toMatchObject({ option: '', station: 0 })
  })

  it('goes with the last of the weapon', () => {
    const state = selected()
    let lo = STRIKE
    for (const station of [2, 3, 7]) lo = jettison(lo, station, 'stores')
    expect(delivery.sync(state, lo)).toBe(false)
    expect(state.selected).toBe('blu111')
    expect(delivery.sync(state, jettison(lo, 8, 'stores'))).toBe(true) // it says so, for the UFC's program page to go too (#591)
    expect(state.selected).toBe('')
    expect(delivery.sync(state, jettison(lo, 8, 'stores'))).toBe(false)
  })
})

describe('the delivery programs', () => {
  it('come fresh as CCIP, nose and instant fuzing, free fall, one bomb at 100 ft', () => {
    expect(delivery.current(selected())).toEqual({ mode: 'ccip', mechanical: 'nose', electronic: 'instant', drag: 'free', quantity: 1, multiple: 1, interval: 100, reticle: 0 })
    expect(delivery.current(delivery.fresh())).toBeNull()
  })

  it('are five a weapon, each kept as it was set', () => {
    const state = selected()
    delivery.enter(state, 'QTY', 4)
    expect(delivery.cycle(state)).toBe(true)
    expect(delivery.current(state)!.quantity).toBe(1)
    for (let k = 0; k < 4; k++) delivery.cycle(state)
    expect(state.program.blu111).toBe(0)
    expect(delivery.current(state)!.quantity).toBe(4)
  })

  it('offer DRAG only for a weapon whose tail can retard it', () => {
    expect(delivery.offered(selected())).toEqual(['mode', 'mechanical', 'electronic'])
    expect(delivery.offered(delivery.fresh())).toEqual([])
  })

  it('set an option to one of its choices, which closes them', () => {
    const state = selected()
    expect(delivery.open(state, 'mechanical')).toBe(true)
    expect(state.option).toBe('mechanical')
    expect(delivery.choose(state, 'both')).toBe(true)
    expect(delivery.current(state)!.mechanical).toBe('both')
    expect(state.option).toBe('')
  })

  it('refuse a choice the option has not, and an option the weapon has not', () => {
    const state = selected()
    delivery.open(state, 'mode')
    expect(delivery.choose(state, 'nose')).toBe(false)
    expect(delivery.current(state)!.mode).toBe('ccip')
    expect(delivery.open(selected(), 'drag')).toBe(false)
    expect(delivery.choose(selected(), 'manual')).toBe(false) // no option open
  })

  it('take the UFC\'s quantity, multiples and interval within their ranges', () => {
    const state = selected()
    expect(delivery.enter(state, 'QTY', 30)).toBe(true)
    expect(delivery.enter(state, 'MULT', 2)).toBe(true)
    expect(delivery.enter(state, 'INT', 9999)).toBe(true)
    expect(delivery.current(state)).toMatchObject({ quantity: 30, multiple: 2, interval: 9999 })
    for (const [field, value] of [['QTY', 0], ['QTY', 31], ['MULT', 0], ['INT', 10000], ['QTY', 2.5], ['RTCL', 5]] as const)
      expect(delivery.enter(state, field, value), `${field} ${value}`).toBe(false)
    expect(delivery.current(state)).toMatchObject({ quantity: 30, multiple: 2, interval: 9999 })
    expect(delivery.enter(delivery.fresh(), 'QTY', 2)).toBe(false)
  })

  it('take the manual reticle\'s depression in MAN alone, 0 to 270 mils (#21)', () => {
    const state = selected()
    expect(delivery.enter(state, 'RTCL', 148)).toBe(false) // CCIP: RTCL is not offered
    delivery.current(state)!.mode = 'manual'
    expect(delivery.enter(state, 'RTCL', 148)).toBe(true)
    expect(delivery.enter(state, 'RTCL', 270)).toBe(true)
    for (const value of [271, -1, 12.5]) expect(delivery.enter(state, 'RTCL', value), String(value)).toBe(false)
    expect(delivery.current(state)!.reticle).toBe(270)
    expect(delivery.enter(state, 'RTCL', 0)).toBe(true)
    expect(delivery.current(state)!.reticle).toBe(0)
  })

  // The gun on the A/G format (#21, the DCS guide): GUN boxed makes it the A/G weapon with nothing else selected,
  // and HOT GUN beside a weapon; its own CCIP and MAN, and its MAN reticle entered on the UFC.
  it('make the gun the A/G weapon with GUN boxed and nothing selected, and HOT GUN beside a weapon selected', () => {
    const state = delivery.fresh()
    expect(state.gun).toEqual({ boxed: false, mode: 'ccip', reticle: 0 })
    expect(delivery.gunnery(state)).toBe('')
    state.option = 'mode'
    expect(delivery.gun(state)).toBe(true)
    expect([delivery.gunnery(state), state.option]).toEqual(['priority', ''])
    delivery.select(state, STRIKE, 'blu111')
    expect(delivery.gunnery(state)).toBe('hot')
    delivery.select(state, STRIKE, 'blu111')
    expect(delivery.gunnery(state)).toBe('priority')
    delivery.gun(state)
    expect(delivery.gunnery(state)).toBe('')
  })

  it('set the gun\'s CCIP or MAN only while it is the A/G weapon', () => {
    const state = delivery.fresh()
    expect(delivery.aim(state, 'manual')).toBe(false)
    delivery.gun(state)
    expect(delivery.aim(state, 'manual')).toBe(true)
    expect(delivery.aim(state, 'auto')).toBe(false) // the gun has no AUTO
    expect(state.gun.mode).toBe('manual')
    expect(delivery.aim(state, 'ccip')).toBe(true)
    delivery.select(state, STRIKE, 'blu111')
    expect(delivery.aim(state, 'manual')).toBe(false) // HOT GUN: the weapon's options
    expect(state.gun.mode).toBe('ccip')
  })

  it('take the gun\'s RTCL in MAN alone, as the A/G weapon, leaving the weapon\'s program', () => {
    const state = delivery.fresh()
    delivery.gun(state)
    expect(delivery.enter(state, 'RTCL', 30)).toBe(false) // CCIP
    delivery.aim(state, 'manual')
    expect(delivery.enter(state, 'RTCL', 30)).toBe(true)
    for (const [field, value] of [['RTCL', 271], ['RTCL', -1], ['RTCL', 2.5], ['QTY', 2]] as const) expect(delivery.enter(state, field, value), `${field} ${value}`).toBe(false)
    expect(state.gun.reticle).toBe(30)
    delivery.select(state, STRIKE, 'blu111')
    delivery.current(state)!.mode = 'manual'
    expect(delivery.enter(state, 'RTCL', 148)).toBe(true) // HOT GUN: into the weapon's program
    expect([state.gun.reticle, delivery.current(state)!.reticle]).toEqual([30, 148])
  })

  it('cannot release with no fuzing, more multiples than bombs, or a retarded drag the tail cannot give', () => {
    const fresh = delivery.standard()
    expect(delivery.valid(fresh, 'blu111')).toBe(true)
    expect(delivery.valid({ ...fresh, mechanical: 'off', electronic: 'off' }, 'blu111')).toBe(false)
    expect(delivery.valid({ ...fresh, mechanical: 'off' }, 'blu111')).toBe(true)
    expect(delivery.valid({ ...fresh, quantity: 2, multiple: 3 }, 'blu111')).toBe(false)
    expect(delivery.valid({ ...fresh, drag: 'retarded' }, 'blu111')).toBe(false)
  })

  it('write each value as the page does', () => {
    expect(delivery.legend('mechanical', 'both')).toBe('NT')
    expect(delivery.legend('mode', 'manual')).toBe('MAN')
    expect(delivery.legend('electronic', 'delay2')).toBe('DLY2')
    expect(delivery.legend('electronic', 'proximity')).toBe('VT')
  })

  it('offer EFUZ its choices in the guide\'s order, VT for the proximity sensor among them', () => {
    expect(delivery.OPTIONS.electronic.choices).toEqual([['off', 'OFF'], ['proximity', 'VT'], ['instant', 'INST'], ['delay1', 'DLY1'], ['delay2', 'DLY2']])
    const state = selected()
    delivery.open(state, 'electronic')
    expect(delivery.choose(state, 'proximity')).toBe(true)
    expect(delivery.current(state)!.electronic).toBe('proximity')
    expect(delivery.valid({ ...delivery.standard(), mechanical: 'off', electronic: 'proximity' }, 'blu111')).toBe(true)
  })
})

// A laser-guided bomb: delivered as a general purpose bomb, on its own
// programs, but with its seeker in the nose well it comes MFUZ OFF, and EFUZ
// VT, which needs the DSU-33 there, is neither offered nor valid.
describe('a laser-guided bomb\'s program', () => {
  const LASER = normalize({ 2: { fixture: 'pylon', stores: ['gbu12'] }, 3: { fixture: 'pylon', stores: ['blu111'] } })
  const laser = () => {
    const state = delivery.fresh()
    delivery.select(state, LASER, 'gbu12')
    return state
  }

  it('comes CCIP with MFUZ OFF and EFUZ INST, one at 100 ft, and can release', () => {
    const program = delivery.current(laser())!
    expect(program).toEqual({ ...delivery.standard(), mechanical: 'off' })
    expect(delivery.valid(program, 'gbu12')).toBe(true)
  })

  it('offers a general purpose bomb\'s options but no drag, and its electronic fuzing without VT', () => {
    const state = laser()
    expect(delivery.offered(state)).toEqual(['mode', 'mechanical', 'electronic'])
    expect(delivery.open(state, 'electronic')).toBe(true)
    expect(delivery.choices(state).map((c) => c[0])).toEqual(['off', 'instant', 'delay1', 'delay2'])
    expect(delivery.choose(state, 'proximity')).toBe(false)
    expect(delivery.choose(state, 'delay1')).toBe(true)
    expect(delivery.valid({ ...delivery.current(state)!, electronic: 'proximity' }, 'gbu12')).toBe(false)
    delivery.select(state, LASER, 'blu111')
    expect(delivery.open(state, 'electronic')).toBe(true)
    expect(delivery.choices(state).map((c) => c[0])).toContain('proximity')
  })

  it('steps its programs and takes the UFC\'s entries', () => {
    const state = laser()
    expect(delivery.cycle(state)).toBe(true)
    expect(state.program.gbu12).toBe(1)
    expect(delivery.enter(state, 'QTY', 2)).toBe(true)
    expect(delivery.current(state)!.quantity).toBe(2)
  })
})

// A GPS weapon (jdam.ts): released by hand with its tail fuze set
// electrically, no programs to step and no quantity to enter.
describe('a GPS weapon\'s program', () => {
  const GUIDED = normalize({ 2: { fixture: 'pylon', stores: ['gbu38'] }, 3: { fixture: 'pylon', stores: ['blu111'] }, 8: { fixture: 'pylon', stores: ['gbu38'] } })
  const guided = () => {
    const state = delivery.fresh()
    delivery.select(state, GUIDED, 'gbu38')
    return state
  }

  it('comes MAN with EFUZ INST and no mechanical fuzing, one a press, and can release', () => {
    const program = delivery.current(guided())!
    expect(program).toEqual({ mode: 'manual', mechanical: 'off', electronic: 'instant', drag: 'free', quantity: 1, multiple: 1, interval: 0, reticle: 0 })
    expect(delivery.valid(program, 'gbu38')).toBe(true)
    expect(delivery.standard('blu111')).toEqual(delivery.standard()) // a plain bomb's as ever
    expect(delivery.standard('bsu49')).toEqual({ ...delivery.standard(), drag: 'retarded' }) // the A-10C's pages have no DRAG to open its ballute by
  })

  it('offers its electrical fuzing alone, and a plain bomb beside it its own options', () => {
    const state = guided()
    expect(delivery.offered(state)).toEqual(['electronic'])
    expect(delivery.open(state, 'mode')).toBe(false)
    expect(delivery.open(state, 'electronic')).toBe(true)
    expect(delivery.choose(state, 'proximity')).toBe(true)
    expect(delivery.current(state)!.electronic).toBe('proximity')
    delivery.select(state, GUIDED, 'blu111')
    expect(delivery.offered(state)).toEqual(['mode', 'mechanical', 'electronic'])
    expect(delivery.current(state)!.mode).toBe('ccip')
  })

  it('has no programs to step through and takes no UFC entry', () => {
    const state = guided()
    expect(delivery.cycle(state)).toBe(false)
    expect(state.program.gbu38 ?? 0).toBe(0)
    expect(['QTY', 'MULT', 'INT', 'RTCL'].map((field) => delivery.enter(state, field, 2))).toEqual([false, false, false, false])
    expect(delivery.current(state)!.quantity).toBe(1)
  })
})

// A laser JDAM: delivered as a GPS weapon, its stations and targets kept by
// its own format, but fuzed as a bomb with a proximity sensor in its nose,
// which its seeker holds: EFUZ VT is offered and valid.
describe('a laser JDAM\'s program', () => {
  const DUAL = normalize({ 2: { fixture: 'pylon', stores: ['gbu54'] } })
  const dual = () => {
    const state = delivery.fresh()
    delivery.select(state, DUAL, 'gbu54')
    return state
  }

  it('comes as a GPS weapon\'s, with only its electronic fuzing to set and no programs to step through', () => {
    const state = dual()
    expect(delivery.current(state)).toEqual(delivery.standard('gbu38'))
    expect(delivery.offered(state)).toEqual(['electronic'])
    expect(delivery.cycle(state)).toBe(false)
    expect(delivery.enter(state, 'QTY', 2)).toBe(false)
  })

  it('offers VT among its electronic fuzing', () => {
    const state = dual()
    expect(delivery.open(state, 'electronic')).toBe(true)
    expect(delivery.choices(state).map((c) => c[0])).toEqual(['off', 'proximity', 'instant', 'delay1', 'delay2'])
    expect(delivery.choose(state, 'proximity')).toBe(true)
    expect(delivery.valid(delivery.current(state)!, 'gbu54')).toBe(true)
  })
})
