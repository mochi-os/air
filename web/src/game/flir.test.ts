// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'
import * as F from './flir'
import * as P from './pod'

const D = Math.PI / 180
const world = (things: P.Thing[] = []): P.World => ({ meet: () => ({ x: 0, y: 0, z: -5000 }), clear: () => true, things })
// a pod at work, looking level north at a place 5 km off
function working(more: Partial<P.Pod> = {}): P.Pod {
  return { ...P.fresh(), power: 'operating', stowed: false, look: { x: 0, y: 0, z: -1 }, place: { x: 0, y: 0, z: -5000 }, range: 5000, field: 4 * D, ...more }
}
const facts: F.Facts = { picture: null, place: ['N 28°12.3', 'W177°22.1'], elevation: 10, knots: 350, mach: 0.62, height: 900, pitch: 0, roll: 0, look: { forward: 1, right: 0 }, flash: true }
const texts = (page: F.Page, pod: P.Pod, more: Partial<F.Facts> = {}) => F.words(page, pod, { ...facts, ...more }).map((one) => one.text)
const legends = (page: F.Page, pod: P.Pod) => Object.fromEntries(F.legends(page, pod, false).map((one) => [one.button, [one.text, one.boxed]]))
const one: P.Thing = { id: 7, position: { x: 0, y: 0, z: -5000 }, velocity: { x: 3, y: 0, z: 0 }, size: 5 }

describe('the FLIR page', () => {
  it('says what the pod is doing before it works, and offers nothing', () => {
    const page = F.fresh()
    expect(texts(page, working({ power: 'off' }))).toEqual(['OFF'])
    expect(texts(page, working({ power: 'warming' }))).toEqual(['NOT TIMED OUT'])
    expect(texts(page, working({ power: 'standby' }))).toContain('STBY')
    expect(F.legends(page, working({ power: 'warming' }), false)).toEqual([])
    expect(F.press(page, working({ power: 'standby' }), 1)).toBe(false)
  })
  it('shows OPR alone until something has sent the pod anywhere', () => {
    expect(texts(F.fresh(), working({ look: null }))).toEqual(['OPR'])
    expect(texts(F.fresh(), working())).toEqual(expect.arrayContaining(['OPR', 'N 28°12.3', 'W177°22.1', '33 FT', '2.7', '1688', '350', 'M 0.62']))
  })
  it('names the track, and INR once what it holds is out of sight', () => {
    const page = F.fresh()
    expect(texts(page, working({ hold: 'place' }))).not.toEqual(expect.arrayContaining(['ATRK']))
    expect(texts(page, working({ hold: 'area' }))).toContain('ATRK')
    expect(texts(page, working({ hold: 'point' }))).toContain('PTRK')
    const lost = texts(page, working({ hold: 'point', coasting: true }))
    expect(lost).toContain('INR'); expect(lost).not.toContain('PTRK')
  })
  it('gives the ways it points off the nose, and MASK flashing', () => {
    const pod = working({ bearing: -30 * D, elevation: -12 * D, masked: true })
    expect(texts(F.fresh(), pod)).toEqual(expect.arrayContaining(['30L', '-12', 'MASK']))
    expect(texts(F.fresh(), pod, { flash: false })).not.toContain('MASK')
  })
  it('marks a range the laser gave, and flashes LTD/R while it fires', () => {
    const laser = { armed: true, training: false, firing: false, code: 1511 }
    expect(texts(F.fresh(), working({ laser }), { flash: false })).toEqual(expect.arrayContaining(['LTD/R', '1511', '2.7']))
    const firing = working({ measured: true, laser: { ...laser, firing: true } })
    expect(texts(F.fresh(), firing)).toEqual(expect.arrayContaining(['LTD/R', '2.7 L']))
    expect(texts(F.fresh(), firing, { flash: false })).not.toContain('LTD/R')
    expect(texts(F.fresh(), working())).not.toContain('LTD/R')
  })
  it('gives the length one arm of the cross covers on the ground, looking down', () => {
    expect(texts(F.fresh(), working({ elevation: -10 * D }))).toContain('135M') // 198 of 256 px of the half of 4 degrees at 5 km
    expect(texts(F.fresh(), working()).filter((text) => /^\d+M$/.test(text))).toEqual([])
  })
  it('leaves out the speed with DCLT boxed', () => {
    const page = F.fresh(), pod = working()
    F.press(page, pod, 16)
    expect(texts(page, pod)).not.toContain('M 0.62')
    expect(legends(page, pod)[16]).toEqual(['DCLT', true])
  })
})

describe('its pushbuttons', () => {
  it('change the camera, and offer polarity and the automatic level in infrared alone', () => {
    const page = F.fresh(), pod = working()
    expect(legends(page, pod)).toMatchObject({ 1: ['FLIR', false], 2: ['WHT', false], 20: ['ALG', true] })
    F.press(page, pod, 2)
    expect(pod.polarity).toBe('black')
    F.press(page, pod, 1)
    expect(pod.sensor).toBe('television')
    expect(legends(page, pod)[1]).toEqual(['CCD', false])
    expect([legends(page, pod)[2], legends(page, pod)[20]]).toEqual([undefined, undefined])
    expect(F.press(page, pod, 2)).toBe(false)
    expect(pod.polarity).toBe('black')
  })
  it('zoom from Z0 to Z9, which is twice', () => {
    const page = F.fresh(), pod = working()
    for (let i = 0; i < 12; i++) F.press(page, pod, 5)
    expect([page.step, pod.zoom, legends(page, pod)[4]]).toEqual([9, 2, ['Z9', false]])
    for (let i = 0; i < 12; i++) F.press(page, pod, 3)
    expect([page.step, pod.zoom]).toEqual([0, 1])
  })
  it('take the level and the gain in hand with ALG unboxed, and give them back', () => {
    const page = F.fresh(), pod = working()
    expect(F.press(page, pod, 4)).toBe(false) // nothing but the zoom while they are automatic
    F.press(page, pod, 20)
    expect([pod.level, pod.gain]).toEqual([0.5, 0.5])
    F.press(page, pod, 4); F.press(page, pod, 5)
    expect(legends(page, pod)[4]).toEqual(['LVL', false])
    expect([pod.level, pod.gain, pod.zoom]).toEqual([0.55, 0.5, 1])
    F.press(page, pod, 4); F.press(page, pod, 3)
    expect([pod.level, pod.gain]).toEqual([0.55, 0.45])
    F.press(page, pod, 20)
    expect([pod.level, pod.gain, page.knob]).toEqual([null, null, 'ZOOM'])
  })
  it('hold the picture still with FRZ boxed: neither its field nor its zoom changes', () => {
    const page = F.fresh(), pod = working()
    F.press(page, pod, 6)
    expect(pod.narrow).toBe(true)
    F.press(page, pod, 10); F.press(page, pod, 6); F.press(page, pod, 5)
    expect([pod.narrow, pod.zoom, page.step]).toEqual([true, 1, 0])
    F.press(page, pod, 10); F.field(page, pod)
    expect(pod.narrow).toBe(false) // the throttle's button, the picture let go
  })
  it('offer the laser\'s options only while it is armed', () => {
    const page = F.fresh(), pod = working()
    expect([F.press(page, pod, 9), F.press(page, pod, 11)]).toEqual([false, false])
    pod.laser.armed = true
    expect(legends(page, pod)).toMatchObject({ 9: ['MARK', false], 11: ['TRIG', false] })
    F.press(page, pod, 9)
    expect(page.beam).toBe('PTR')
    F.press(page, pod, 11)
    expect(legends(page, pod)[11]).toEqual(['TRIG', true])
  })
  it('has every legend answer its press, but UFC, which is the engine\'s', () => {
    const pod = working({ level: 0.5, gain: 0.5, laser: { armed: true, training: false, firing: false, code: 1688 } }), page = F.fresh()
    for (const { button } of F.legends(page, pod, false)) if (button !== 14) expect(F.press(F.fresh(), { ...pod, laser: { ...pod.laser } }, button), `${button}`).toBe(true)
  })
})

describe('the laser', () => {
  it('fires for two seconds on a designation, or with TRIG boxed on the trigger alone', () => {
    const page = F.fresh()
    F.fire(page, 10)
    expect(F.lasing(page, true, 10)).toBe(false) // the trigger does nothing without TRIG
    F.range(page, 10)
    expect([F.lasing(page, false, 11.9), F.lasing(page, false, 12.1)]).toEqual([true, false])
    const held = { ...F.fresh(), trigger: true }
    F.range(held, 10)
    expect(F.lasing(held, false, 10.5)).toBe(false)
    F.fire(held, 20)
    expect([F.lasing(held, false, 21.9), F.lasing(held, false, 22.1), F.lasing(held, true, 30)]).toEqual([true, false, true])
  })
  it('takes the codes a laser can be given and no others', () => {
    const pod = working()
    expect(['1511', '1688', '1211'].map((entry) => F.code(pod, entry))).toEqual([true, true, true])
    expect(['', '1111', '1210', '1691', '1788', '1519', '2511', '15111'].map((entry) => F.code(pod, entry))).toEqual(Array(8).fill(false))
    expect(pod.laser.code).toBe(1211)
  })
})

describe('the sensor control switch toward it', () => {
  it('steps SCENE, ATRK, PTRK and SCENE again', () => {
    const page = F.fresh(), pod = working(), here = world([one]), held: string[] = []
    for (let i = 0; i < 4; i++) { F.track(page, pod, here, false); held.push(pod.hold) }
    expect(held).toEqual(['area', 'point', 'place', 'area'])
  })
  it('lets go of what it holds with VVSLV pressed', () => {
    const page = F.fresh(), pod = working({ hold: 'point', held: 7 })
    F.press(page, pod, 7)
    expect([page.vector, pod.hold, pod.held]).toEqual([true, 'slave', null])
  })
  it('goes on to SCENE where there is nothing under the cross to take', () => {
    const page = F.fresh(), pod = working({ hold: 'area' })
    F.track(page, pod, world(), false)
    expect(pod.hold).toBe('place')
  })
  it('takes an aircraft under the cross first, then the area', () => {
    const page = { ...F.fresh(), vector: true }, pod = working()
    F.track(page, pod, world([one]), true)
    expect([pod.hold, pod.held, page.vector]).toEqual(['point', 7, false])
    F.track(page, pod, world([one]), true)
    expect(pod.hold).toBe('area')
  })
})

it('brackets the narrow field\'s share of the wide one', () => {
  expect(F.share(working())).toBeCloseTo(0.25, 2)
  expect(F.share(working({ field: 2 * D, zoom: 2 }))).toBeCloseTo(0.25, 2)
})
