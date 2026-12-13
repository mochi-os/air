// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import * as delivery from './delivery'
import { jettison, normalize } from './stores'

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

  it('releases from the order\'s first station, nothing with no weapon selected', () => {
    expect(delivery.priority(delivery.fresh(), STRIKE)).toBe(0)
    expect(delivery.priority(selected(), STRIKE)).toBe(2)
  })

  it('steps round the stations carrying the weapon', () => {
    const state = selected()
    const seen = [1, 2, 3, 4].map(() => (delivery.step(state, STRIKE), delivery.priority(state, STRIKE)))
    expect(seen).toEqual([8, 3, 7, 2])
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
    delivery.sync(state, lo)
    expect(state.selected).toBe('blu111')
    delivery.sync(state, jettison(lo, 8, 'stores'))
    expect(state.selected).toBe('')
  })
})

describe('the delivery programs', () => {
  it('come fresh as CCIP, nose and instant fuzing, free fall, one bomb at 100 ft', () => {
    expect(delivery.current(selected())).toEqual({ mode: 'ccip', mechanical: 'nose', electronic: 'instant', drag: 'free', quantity: 1, multiple: 1, interval: 100 })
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
  })
})
