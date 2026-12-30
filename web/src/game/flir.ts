// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The F/A-18C's FLIR format: the Litening pod's page on either DDI (the DCS F/A-18C guide's Litening chapter; where a
// pushbutton's place is not given there it is a guess). The pod itself is pod.ts's, its picture the engine's. Nothing
// here uses the laser but for the range: the spot tracker, and firing it for a weapon, are not made.
import * as pods from './pod'
import type { Pod, World } from './pod'

export interface Page {
  trigger: boolean // TRIG boxed: the trigger fires the laser, and a designation does not
  beam: 'MARK' | 'PTR' | 'BOTH' // the designator, the pointer, which is only seen and ranges nothing, or both
  reticle: boolean
  clean: boolean // DCLT boxed
  grey: boolean
  frozen: boolean
  step: number // Z0 to Z9
  knob: 'ZOOM' | 'LVL' | 'GAIN' // what the arrows work
  vector: boolean // VVSLV boxed: it looks where the jet is going
  until: number // s of the game: when a laser fired for a moment stops
}
export const fresh = (): Page => ({ trigger: false, beam: 'MARK', reticle: true, clean: false, grey: false, frozen: false, step: 0, knob: 'ZOOM', vector: false, until: -Infinity })

export const BURST = 2 // s, a press of the trigger or a designation fires the laser for
const STEPS = 9
const TURN = 0.05 // of the level's or the gain's range, a press
const FEET = 3.28084, NM = 1852
const D = Math.PI / 180

// track is the sensor control switch pressed toward the page's display: SCENE, an area track and a point track in turn;
// against aircraft a point track, or an area one where there is nothing to take or it has one already.
export function track(page: Page, pod: Pod, world: World, air: boolean): void {
  page.vector = false
  if (air) {
    if (pod.hold === 'point' || !pods.hold(pod, 'point', world)) pods.hold(pod, 'area', world)
  } else if (pod.hold === 'area') {
    if (!pods.hold(pod, 'point', world)) pods.hold(pod, 'place', world)
  } else pods.hold(pod, pod.hold === 'point' ? 'place' : 'area', world)
}

// fire is the trigger as it is pulled, and range a designation, each of which may set the laser off for a moment.
export function fire(page: Page, time: number): void {
  if (page.trigger) page.until = time + BURST
}
export function range(page: Page, time: number): void {
  if (!page.trigger) page.until = time + BURST
}
// lasing is whether the page asks for the laser now, held being the trigger.
export function lasing(page: Page, held: boolean, time: number): boolean {
  return time < page.until || (page.trigger && held)
}

const NOTHING: World = { meet: () => null, clear: () => false, things: [] } // what a pod let go of its track needs to know
function narrow(page: Page, pod: Pod, value: boolean): void {
  if (!page.frozen) pods.field(pod, value)
}
// field is the throttle's FLIR FOV button.
export function field(page: Page, pod: Pod): void {
  narrow(page, pod, !pod.narrow)
}

function turn(page: Page, pod: Pod, way: number): void {
  if (page.knob === 'ZOOM') {
    if (page.frozen) return
    page.step = Math.min(STEPS, Math.max(0, page.step + way))
    pods.zoom(pod, 1 + page.step / STEPS)
    return
  }
  const key = page.knob === 'LVL' ? 'level' : 'gain'
  pod[key] = Math.min(1, Math.max(0, (pod[key] ?? 0.5) + way * TURN))
}

// press works a pushbutton, and answers whether it did anything. UFC, for the laser's code, is the engine's.
export function press(page: Page, pod: Pod, button: number): boolean {
  if (pod.power !== 'operating') return false
  const infrared = pod.sensor === 'infrared'
  switch (button) {
    case 1:
      pods.sense(pod, infrared ? 'television' : 'infrared')
      if (pod.sensor === 'television') page.knob = 'ZOOM'
      return true
    case 2:
      if (infrared) pods.sense(pod, 'infrared', pod.polarity === 'white' ? 'black' : 'white')
      return infrared
    case 3:
      turn(page, pod, -1)
      return true
    case 4:
      if (pod.level === null || !infrared) return false
      page.knob = page.knob === 'ZOOM' ? 'LVL' : page.knob === 'LVL' ? 'GAIN' : 'ZOOM'
      return true
    case 5:
      turn(page, pod, 1)
      return true
    case 6:
      field(page, pod)
      return true
    case 7:
      page.vector = !page.vector
      pods.hold(pod, 'slave', NOTHING)
      return true
    case 9:
      if (!pod.laser.armed) return false
      page.beam = page.beam === 'MARK' ? 'PTR' : page.beam === 'PTR' ? 'BOTH' : 'MARK'
      return true
    case 10:
      page.frozen = !page.frozen
      return true
    case 11:
      if (!pod.laser.armed) return false
      page.trigger = !page.trigger
      page.until = -Infinity
      return true
    case 12:
      page.reticle = !page.reticle
      return true
    case 15:
      page.grey = !page.grey
      return true
    case 16:
      page.clean = !page.clean
      return true
    case 20:
      if (!infrared) return false
      pod.level = pod.gain = pod.level === null ? 0.5 : null
      page.knob = 'ZOOM'
      return true
  }
  return false
}

// code takes a laser code keyed on the UFC: four digits, 1211 to 1688, none of them 0 or 9.
export function code(pod: Pod, entry: string): boolean {
  if (!/^1[2-6][1-8][1-8]$/.test(entry)) return false
  pod.laser.code = +entry
  return true
}

export interface Legend { button: number; text: string; boxed: boolean }
export function legends(page: Page, pod: Pod, keying: boolean): Legend[] {
  if (pod.power !== 'operating') return []
  const infrared = pod.sensor === 'infrared', manual = infrared && pod.level !== null
  const one = (button: number, text: string, boxed = false): Legend => ({ button, text, boxed })
  return [
    one(1, infrared ? 'FLIR' : 'CCD'),
    ...(infrared ? [one(2, pod.polarity === 'white' ? 'WHT' : 'BHT'), one(20, 'ALG', !manual)] : []),
    one(3, '↓'),
    one(4, page.knob === 'ZOOM' ? `Z${page.step}` : page.knob),
    one(5, '↑'),
    one(6, pod.narrow ? 'NARO' : 'WIDE'),
    one(7, 'VVSLV', page.vector),
    ...(pod.laser.armed ? [one(9, page.beam), one(11, 'TRIG', page.trigger)] : []),
    one(10, 'FRZ', page.frozen),
    one(12, 'RTCL', page.reticle),
    one(14, 'UFC', keying),
    one(15, 'GRAY', page.grey),
    one(16, 'DCLT', page.clean),
  ]
}

// Facts are what the page shows beside the pod's own: its picture, null with none, and the jet's.
export interface Facts {
  picture: CanvasImageSource | null
  place: readonly [string, string] | null // where the cross lies, as the jet writes a latitude and a longitude
  elevation: number // m, the ground's there
  knots: number
  mach: number
  height: number | null // m above the ground, by the radar altimeter
  pitch: number // rad
  roll: number
  look: { forward: number; right: number } // of the way it looks, in the jet's frame
  flash: boolean
}

const GREEN = '#39e07a', MIDDLE = 256
type Context = CanvasRenderingContext2D

function line(x: Context, ...points: number[]): void {
  x.beginPath()
  x.moveTo(points[0], points[1])
  for (let i = 2; i < points.length; i += 2) x.lineTo(points[i], points[i + 1])
  x.stroke()
}
const whole = (value: number): string => String(Math.round(value))

// words are the page's readings, each with its place: what a test can read without a canvas.
export function words(page: Page, pod: Pod, facts: Facts): { text: string; x: number; y: number; align: 'left' | 'center' | 'right' }[] {
  const out: ReturnType<typeof words> = []
  const put = (text: string, x: number, y: number, align: 'left' | 'center' | 'right' = 'left') => void out.push({ text, x, y, align })
  if (pod.power === 'off') put('OFF', MIDDLE, MIDDLE, 'center')
  else if (pod.power === 'warming') put('NOT TIMED OUT', MIDDLE, MIDDLE, 'center')
  if (pod.power === 'off' || pod.power === 'warming') return out
  put(pod.power === 'standby' ? 'STBY' : 'OPR', 64, 68)
  if (!pods.looks(pod)) return out
  if (pod.coasting) put('INR', 64, 90)
  else if (pod.hold === 'area' || pod.hold === 'point') put(pod.hold === 'area' ? 'ATRK' : 'PTRK', 64, 90)
  if (pod.masked && facts.flash) put('MASK', MIDDLE, 330, 'center')
  if (facts.place) {
    put(facts.place[0], 64, 116)
    put(facts.place[1], 64, 136)
    put(`${whole(facts.elevation * FEET)} FT`, 64, 156)
  }
  const bearing = Math.round(pod.bearing / D)
  put(bearing ? `${Math.abs(bearing)}${bearing > 0 ? 'R' : 'L'}` : '0', 448, 68, 'right')
  put(whole(pod.elevation / D), 64, 300)
  if (pod.range !== null) {
    put(`${(pod.range / NM).toFixed(1)}${pod.measured ? ' L' : ''}`, 448, 318, 'right') // i18n-format-ok: the display's own figures, English in every language as the cockpit's are
    if (pod.elevation < 0) put(`${whole((MIDDLE - 40 - GAP) / MIDDLE * Math.tan(pod.field / 2) * pod.range)}M`, 448, 340, 'right')
  }
  put(String(pod.laser.code), 448, 362, 'right')
  if (pod.laser.armed && (!pod.laser.firing || facts.flash)) put('LTD/R', 448, 384, 'right')
  if (facts.height !== null) put(`${whole(facts.height * FEET)}R`, 448, 430, 'right')
  if (!page.clean) {
    put(whole(facts.knots), 64, 408)
    put(`M ${facts.mach.toFixed(2)}`, 64, 430) // i18n-format-ok: the display's own figures, as above
  }
  return out
}

const GAP = 18 // px: the cross's open middle, either side

// draw is the page but for its legends, on a canvas 512 across.
export function draw(x: Context, page: Page, pod: Pod, facts: Facts): void {
  const shows = pods.looks(pod)
  x.save()
  if (shows && facts.picture) {
    x.drawImage(facts.picture, 0, 0, 512, 512)
    x.globalCompositeOperation = 'multiply' // the display is green alone
    x.fillStyle = '#3fc474'
    x.fillRect(0, 0, 512, 512)
    x.globalCompositeOperation = 'source-over'
  }
  x.strokeStyle = x.fillStyle = GREEN
  x.shadowColor = '#000000' // so that its lines are made out over a bright picture
  x.shadowBlur = shows ? 4 : 0
  x.lineWidth = 2
  x.font = '18px monospace'
  x.textBaseline = 'middle'
  for (const one of words(page, pod, facts)) {
    x.textAlign = one.align
    x.fillText(one.text, one.x, one.y)
  }
  if (shows) {
    if (page.reticle) {
      line(x, 40, MIDDLE, MIDDLE - GAP, MIDDLE)
      line(x, MIDDLE + GAP, MIDDLE, 472, MIDDLE)
      line(x, MIDDLE, 90, MIDDLE, MIDDLE - GAP)
      line(x, MIDDLE, MIDDLE + GAP, MIDDLE, 422)
      if (!pod.narrow) corners(x, pod)
    }
    if (pod.half) {
      const w = Math.max(8, pod.half.x * MIDDLE), h = Math.max(8, pod.half.y * MIDDLE)
      x.strokeRect(MIDDLE - w, MIDDLE - h, w * 2, h * 2)
    }
    north(x, pod)
    x.fillRect(MIDDLE + facts.look.right * 180 - 5, MIDDLE - facts.look.forward * 180 - 5, 10, 10) // the SA cue: in the middle looking straight down
    if (!page.clean) attitude(x, facts)
  }
  if (page.grey)
    for (let i = 0; i < 10; i++) {
      x.fillStyle = `rgb(${i * 6},${i * 25},${i * 13})`
      x.fillRect(136 + i * 24, 440, 24, 14)
    }
  x.restore()
}

// corners mark the part of the wide picture the narrow one shows.
function corners(x: Context, pod: Pod): void {
  const h = MIDDLE * share(pod), arm = Math.min(14, h / 2)
  for (const a of [-1, 1]) for (const b of [-1, 1]) line(x, MIDDLE + a * (h - arm), MIDDLE + b * h, MIDDLE + a * h, MIDDLE + b * h, MIDDLE + a * h, MIDDLE + b * (h - arm))
}
// share is how much of the wide picture's width the narrow one is: 1 degree of the pod's 4 or 3.5.
export function share(pod: Pod): number {
  const wide = pod.field * pod.zoom
  return Math.min(1, Math.tan(D / 2) / Math.tan(wide / 2))
}

function north(x: Context, pod: Pod): void {
  x.save()
  x.translate(420, 112)
  x.rotate(pod.north)
  line(x, 0, 20, 0, -20)
  line(x, -6, -12, 0, -20, 6, -12)
  line(x, -12, 0, 12, 0)
  x.restore()
}

// attitude is a small horizon: the ground's half of the circle filled.
function attitude(x: Context, facts: Facts): void {
  const r = 24, down = Math.max(-0.95, Math.min(0.95, facts.pitch / (45 * D))), half = Math.acos(-down)
  x.save()
  x.translate(168, 420) // clear of the Mach number beside it
  x.rotate(-facts.roll)
  x.beginPath()
  x.arc(0, 0, r, Math.PI / 2 - (Math.PI - half), Math.PI / 2 + (Math.PI - half))
  x.closePath()
  x.fill()
  x.beginPath()
  x.arc(0, 0, r, 0, Math.PI * 2)
  x.stroke()
  x.restore()
}
