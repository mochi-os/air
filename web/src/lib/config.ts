// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { KEY_DEFAULTS } from '../game/keys'
import { ruled } from '../game/aircraft'
import { known, STANDARD } from '../game/airframes'
import { REGISTRATION } from '../game/registration'
import { FUEL, PRESETS, matches, setup } from '../game/stores'

// One joystick's bindings: which pad axis drives each aircraft axis ('' = none),
// and which pad button provides each action ('' = none). Missing entries fall
// back to the engine's built-in device defaults.
export interface StickBindings {
  axes: Record<string, string>
  buttons: Record<string, string>
}

// A button binding names a button by its raw index, "15", or its HOLD, "15:hold"
// (#322); a value may list several, comma-separated. A plain index is the
// button's press while no hold is bound to it, and its click once one is: the
// button then waits, working its click on a release inside HOLD and its hold
// the moment HOLD passes (engine.ts pad_press). A level (LEVELS) reads its
// button as it stands, so it takes no hold, and a button a hold is bound to
// carries none but the hold's partner (PARTNERS).
export const HOLD = 450 // ms
// The VelocityOne's thumbwheel click chatters for 10 ms on the press and sends
// a phantom press of 4-22 ms from 2 ms after the release (#318): a release
// inside CHATTER of the press it ends, and a press inside PHANTOM of the
// release before it, are its contacts bouncing (engine.ts pad_sample, and
// detector below).
export const CHATTER = 15 // ms
export const PHANTOM = 30 // ms
export const LEVELS = new Set([
  'fire',
  'release',
  'brake.wheel',
  'pitch.up',
  'pitch.down',
  'roll.left',
  'roll.right',
  'yaw.left',
  'yaw.right',
  'throttle.up',
  'throttle.down',
  'trim.up',
  'trim.down',
  'trim.left',
  'trim.right',
  'override',
  'tdc.up',
  'tdc.down',
  'tdc.left',
  'tdc.right',
  'heading.left',
  'heading.right',
  'course.left',
  'course.right',
  'lights.test',
  'jettison.emergency',
  'look.up',
  'look.down',
  'look.left',
  'look.right',
  'zoom.in', // a notch on the press, scanned apart from the loop (engine.ts scan_zoom)
  'zoom.out',
])

// slot reads one part of a button binding: its index, NaN for none, and
// whether it names the hold.
export function slot(part: string): { index: number; hold: boolean } {
  const text = String(part ?? '').trim()
  const hold = text.endsWith(':hold')
  const index = hold ? text.slice(0, -5) : text
  return { index: index === '' ? NaN : Number(index), hold }
}

// caught is the binding Detect gives an action for a press of a button held
// for so many ms: its hold once held past HOLD, where the action can take
// one, else its click.
export function caught(action: string, index: number, held: number): string {
  return held >= HOLD && !LEVELS.has(action) ? `${index}:hold` : String(index)
}

// detector reads a stick for Detect, fed its buttons as they stand every few
// ms: the first button down that was up when Detect began, and how long it is
// held, give the binding caught names, the click on a release inside HOLD and
// the hold the moment HOLD passes; undefined until then. Both edges are timed
// as read, so a coarse poll moves the click and hold boundary by its period. A
// release read inside CHATTER of the press is the press chattering, so it is
// judged again at the next read; a button down when Detect began counts once
// it has read up for PHANTOM, past its release's bounce.
export function detector(
  action: string,
  baseline: readonly boolean[]
): (now: number, buttons: readonly boolean[]) => string | undefined {
  const held = [...baseline]
  const up: (number | undefined)[] = []
  let index = -1
  let at = 0
  return (now, buttons) => {
    if (index < 0) {
      held.forEach((down, k) => {
        if (!down) return
        if (buttons[k]) up[k] = undefined
        else if (now - (up[k] ??= now) >= PHANTOM) held[k] = false
      })
      const found = buttons.findIndex((down, k) => down && !held[k])
      if (found < 0) return undefined
      if (LEVELS.has(action)) return caught(action, found, 0) // a level takes no hold: bound on the press
      index = found
      at = now
      return undefined
    }
    if (!buttons[index]) return now - at < CHATTER ? undefined : caught(action, index, now - at)
    if (now - at >= HOLD) return caught(action, index, HOLD)
    return undefined
  }
}

// PARTNERS pairs the controls a default puts on one stick button on purpose:
// the trigger brakes the wheels on the ground, and the thumbwheel works the
// antenna under an air-to-air master and pitch trim otherwise, and the two
// thumb buttons work the radar, or pitch trim in an aircraft with nothing to
// fight with (engine.ts pad_press). A binding leaves its partner on the button
// they share.
export const PARTNERS: readonly (readonly [string, string])[] = [
  ['fire', 'brake.wheel'],
  ['trim.up', 'antenna.up'],
  ['trim.up', 'antenna.down'],
  ['trim.down', 'antenna.up'],
  ['trim.down', 'antenna.down'],
  ['trim.down', 'look.target'],
  ['trim.down', 'acquire'],
  ['trim.up', 'radar.mode'],
  ['trim.up', 'radar.undesignate'],
]

// assign binds a button to an action in a stick's button map, taking that
// button from every other action holding it but the action's partner. A
// button's click and its hold are two bindings. A hold takes its button from
// the levels on it, and a level takes a button from the holds on it; a level
// given a hold takes the button's press. Partners share a button's press and
// its hold alike.
export function assign(
  buttons: Record<string, string>,
  action: string,
  value: string
): Record<string, string> {
  const level = LEVELS.has(action)
  const parts = value
    .split(',')
    .map((part) => part.trim())
    .filter((part) => part !== '')
    .map((part) => (level ? String(slot(part).index) : part))
  const next = { ...buttons, [action]: parts.join(',') }
  const held = new Set(parts.filter((part) => slot(part).hold).map((part) => slot(part).index))
  const read = new Set(level ? parts.map((part) => slot(part).index) : [])
  for (const other of Object.keys(next)) {
    if (other === action || !next[other]) continue
    const partner = PARTNERS.some(
      ([one, two]) =>
        (one === action && two === other) || (two === action && one === other)
    )
    next[other] = next[other]
      .split(',')
      .filter((part) => {
        const { index, hold } = slot(part)
        if (!partner && parts.includes(part.trim())) return false
        if (partner) return true
        if (LEVELS.has(other) && held.has(index)) return false
        return !(hold && read.has(index))
      })
      .join(',')
  }
  return next
}

// One station's loadout: the fixture choice and one store id per fixture
// point. The full shape lives in game/stores.ts (normalize, presets, firing
// order); the config only persists it.
export interface StationSlot {
  fixture: string
  stores: string[]
}

// Built-in per-device bindings, the single source for the engine's pad_bindings
// and the menu's Joystick tab. "-N" = reversed axis sense; look = the axis pair
// (x index, y at x+1); a buttons value may list several indices
// comma-separated. `match` gets the pad's id AND its Gamepad API mapping, since
// the standard layout is known by the mapping, not by a product name.
export interface StickProfile {
  name: string // shown in the Joystick tab; a product name, not translated
  match: (id: string, mapping: string) => boolean
  // Indices are raw HID, as the kernel enumerates them. A browser that remaps
  // the pad to the standard layout reports FEWER of both - 4 axes, 17 buttons
  // - so every raw index past those is unreachable and skipped at the read
  // (engine.ts). Such a profile therefore stands aside for the mapping-matched
  // one; see profileFor.
  raw?: boolean
  axes: Record<string, string>
  buttons: Record<string, string>
}

// PROFILES is ordered, first match wins, so a named model beats the generic
// standard-gamepad entry and the catch-all sits last. A profile may only be
// added from MEASURED indices or a layout the platform guarantees - never
// inferred from a manual or a photo.
export const PROFILES: StickProfile[] = [
  {
    // Measured on the hardware. Buttons 8-11 are the END-OF-TRAVEL detents on
    // the throttle and speedbrake levers and carry nothing deliberately: they
    // duplicate what the axes already say, and an action bound to one fires on
    // every pull to idle. Everything past the base diamond is empty slots the
    // device reports, not bindings waiting to be found. The thumbwheel reaches
    // the Gamepad API only in its DIGITAL mode (12 forward, 13 back, 14 its
    // click, set on the stick's OLED); in its default mouse mode it arrives as
    // DOM wheel events and pitch trim is unavailable on the stick.
    name: 'Turtle Beach VelocityOne Flightstick',
    match: (id) => /velocityone|10f5/i.test(id),
    raw: true,
    // The castle POV pair at 8/9 is POSITIONAL weapon select - forward 120C,
    // aft GUN, left 9M, right NAV - so trim lives on the thumbwheel (12/13,
    // forward = nose down) and zoom keeps no stick binding.
    axes: {
      pitch: '1',
      roll: '0',
      yaw: '2',
      throttle: '-5',
      speedbrake: '-6',
      look: '3',
      trim: '',
      weapon: '8',
      zoom: '',
      tdc: '',
      antenna: '',
    }, // look = the smooth-hat ministick (axes 3/4, spring-centred); weapon = the castle POV pair (8/9). zoom: the thumbwheel is a SCROLL WHEEL on the stick's mouse interface — DOM wheel events, not a gamepad axis
    // Named by the stick's labels, each the raw index + 1 (#328): 1 the
    // G-limit override, 2 approach power, 3 chaff and 4 the countermeasures
    // programme. 16 looks at the target on a click - the padlock is a reflex
    // in a merge - and acquires on a hold; 17 steps RWS/TWS on a click and
    // undesignates on a hold; the thumbwheel's click, 15, steps the bars
    // (#318) and its hold opens the radio menu, where the wheel's roll moves
    // the selection and a click sends (#323). The wheel's roll trims in NAV
    // and steps the antenna under an air-to-air master, forward down for both
    // (PARTNERS). 16 and 17 trim an aircraft with nothing to fight with, held,
    // nose down and nose up: a notch of the wheel is over before a light
    // aircraft's trim motor has moved (the user, 2026-12-27). The view cycle
    // keeps no stick binding and stays on the keyboard.
    buttons: {
      fire: '17',
      'brake.wheel': '17',
      override: '0',
      atc: '1',
      chaff: '2',
      flares: '3',
      'look.target': '15',
      acquire: '15:hold',
      'radar.mode': '16',
      'radar.undesignate': '16:hold',
      'radar.bars': '14',
      radio: '14:hold',
      gear: '7',
      hook: '6',
      'flaps.extend': '4',
      'flaps.retract': '5',
      'view.reset': '18',
      'trim.down': '12,15',
      'trim.up': '13,16',
      'antenna.down': '12',
      'antenna.up': '13',
      // The base's front-centre diamond: displayed 20-23 in the Joystick tab,
      // stored 0-based as 19-22. Base buttons cannot be reached in a turn, so
      // they carry the deliberate actions.
      menu: '19',
      'trim.left': '20',
      'jettison.emergency': '21',
      'trim.right': '22',
    },
  },
  {
    // The W3C standard gamepad layout, not measured and not needing to be: with
    // mapping === 'standard' the indices are fixed by specification - 0 A, 1 B,
    // 2 X, 3 Y, 4/5 shoulders, 6/7 triggers, 8 back, 9 start, 10/11 stick
    // presses, 12-15 d-pad; axes 0/1 left stick, 2/3 right stick. No twist or
    // throttle lever, so rudder rides the shoulders and throttle steps on the
    // d-pad as button actions.
    name: 'Standard gamepad',
    match: (_id, mapping) => mapping === 'standard',
    axes: {
      pitch: '1',
      roll: '0',
      yaw: '',
      throttle: '',
      speedbrake: '',
      look: '2',
      trim: '',
      weapon: '',
      zoom: '',
      tdc: '',
      antenna: '',
    },
    buttons: {
      fire: '7',
      'brake.wheel': '6',
      gear: '0',
      flares: '1',
      select: '2',
      hook: '3',
      'yaw.left': '4',
      'yaw.right': '5',
      'throttle.up': '12',
      'throttle.down': '13',
      'flaps.extend': '15',
      'flaps.retract': '14',
      view: '10',
      'look.target': '11', // the right stick pressed; held, it acquires (#333)
      acquire: '11:hold',
      'radar.undesignate': '8', // back
      'view.reset': '9',
    },
  },
  {
    // Everything else: the HID convention every stick follows — X roll, Y pitch,
    // twist yaw, and the trigger on button 0. Enough to fly and shoot on an
    // unknown stick, with the radar's acquire and undesignate on the next two
    // buttons, the thumb's under the convention (#333); the rest is hand-bound
    // in the Joystick tab.
    name: 'Generic joystick',
    match: () => true,
    axes: {
      pitch: '1',
      roll: '0',
      yaw: '2',
      throttle: '3',
      speedbrake: '',
      look: '',
      trim: '',
      weapon: '',
      zoom: '',
      tdc: '',
      antenna: '',
    },
    buttons: { fire: '0', acquire: '1', 'radar.undesignate': '2' },
  },
]

// profileFor names the built-in profile a pad resolves to (for the Joystick tab).
export function profileFor(id: string, mapping = ''): StickProfile {
  // A named model beats the generic standard layout - but that rule assumes
  // the device is reporting its OWN raw layout, and mapping === 'standard' is
  // precisely the signal that it is not. Remapped, the pad reports 4 axes and
  // 17 buttons, and the VelocityOne map's throttle (-5), speedbrake (-6),
  // castle pair (8/9), look pair (3/4) and TRIGGER (button 17 of 0..16) all
  // point past the end: three working axes and no way to shoot. The standard
  // map, written against that very layout, flies and fires. So a raw profile
  // stands aside for a standard-mapped pad - which scopes the rule to the
  // premise it was written for rather than overturning it.
  const fits = (p: StickProfile) =>
    p.match(id, mapping) && !(p.raw && mapping === 'standard')
  return PROFILES.find(fits) ?? PROFILES[PROFILES.length - 1]
}

// reaches reports whether a bound index is one the device actually offers.
// Unbound reaches trivially; a pair reads index and index+1, so it needs both.
// The sense prefix ("-5") is not part of the index, and a binding may list
// several indices comma-separated - every one of them has to land.
//
// The parse MIRRORS the engine's, because a mismatch here is silent in the
// direction that matters. A zoom binding may carry a trailing "+" - the
// half-axis pair wheel, where each roll direction sweeps its own axis - and
// the engine reads that form with parseInt, which takes the leading integer.
// Number("5+") is NaN, so judging it that way fell through the non-finite
// guard below and reported UNREACHABLE bindings as fine: the one silence this
// whole check exists to end, in the one form it did not cover. The "+" also
// makes the binding a PAIR whatever the row itself is, since zoom is not in
// the caller's PAIRS set.
// The axis bindings the engine reads as a PAIR - index and index+1. Canonical
// here because three places need the same answer and a fourth copy is how they
// drift: the engine's read, the Joystick tab's row marks, and unreachable()
// below. (A zoom value ending "+" is also a pair, but that is a property of
// the VALUE, so reaches() decides it rather than this set.)
export const PAIRS = new Set(['look', 'trim', 'weapon', 'tdc'])

// unreachable names the bound actions this device does not report, sorted and
// comma-separated, or '' when everything bound is reachable. Recorded into the
// ACMI header (#152) so "was the stick healthy?" is answerable afterwards -
// the 2026-09-09 sortie could not be, and replugging the stick to fix it
// erased the evidence.
export function unreachable(
  bindings: StickBindings,
  axes: number,
  buttons: number
): string {
  const missed: string[] = []
  for (const [action, value] of Object.entries(bindings.axes ?? {}))
    if (!reaches(String(value ?? ''), axes, PAIRS.has(action)))
      missed.push(action)
  for (const [action, value] of Object.entries(bindings.buttons ?? {}))
    if (!reaches(String(value ?? ''), buttons)) missed.push(action)
  return missed.sort().join(',')
}

export function reaches(value: string, count: number, pair = false): boolean {
  const text = String(value ?? '').trim()
  if (text === '') return true
  return text.split(',').every((part) => {
    const one = part.trim().replace(/:hold$/, '') // a button's hold is on the button
    const wheel = one.endsWith('+')
    const index = Math.abs(wheel ? parseInt(one, 10) : Number(one))
    if (!Number.isFinite(index)) return true
    return count > (pair || wheel ? index + 1 : index)
  })
}

export function deviceDefaults(id: string, mapping = ''): StickBindings {
  const profile = profileFor(id, mapping)
  return { axes: { ...profile.axes }, buttons: { ...profile.buttons } }
}

// `typeof value === 'object'` is not the test for a map: it admits null and
// arrays, and spreading either is legal, so a file declaring null maps
// imported as a success that stored nothing.
export const record = (value: unknown): value is Record<string, unknown> =>
  !!value && typeof value === 'object' && !Array.isArray(value)

// BINDING is the form the engine reads a stick binding in: comma-separated
// indices, each with an optional "-" (the reversed axis sense) and an optional
// trailing "+" (the half-axis pair wheel). '' is unbound. A button's binding
// is BUTTON's: indices, each with an optional ":hold" (#322).
const BINDING = /^-?\d+\+?(,-?\d+\+?)*$/
const BUTTON = /^\d+(:hold)?(,\d+(:hold)?)*$/

// bindings keeps the entries of a binding map the Joystick tab and the engine
// can read, each as text: a whole number becomes its string, the way a
// hand-written profile says "pitch": 1, and anything else is dropped. The tab
// works on every value as a string, so one number or null among them threw on
// every render of it - on any device signed in to the account, with the tab's
// own Reset out of reach behind the throw. A button map passes buttons.
export function bindings(map: unknown, buttons = false): Record<string, string> {
  const kept: Record<string, string> = {}
  if (!record(map)) return kept
  for (const [action, value] of Object.entries(map)) {
    const text =
      typeof value === 'number' && Number.isSafeInteger(value)
        ? String(value)
        : typeof value === 'string'
          ? value.replace(/\s+/g, '')
          : null
    if (text !== null && (text === '' || (buttons ? BUTTON : BINDING).test(text)))
      kept[action] = text
  }
  return kept
}

// opposite is an axis binding read the other way round.
export const opposite = (binding: string): string =>
  binding === '' ? '' : binding.startsWith('-') ? binding.slice(1) : '-' + binding

// profileBindings resolves an imported joystick profile against a device's
// defaults, or null when the file is not one, or declares bindings and not one
// of them can be read. Both maps merge OVER the defaults - a profile exported
// before a binding existed carries no entry for it, and adopting its map
// wholesale would leave that action unbound - and an entry that is not a
// binding (bindings above) leaves its action at the default.
export function profileBindings(
  parsed: unknown,
  defaults: StickBindings
): StickBindings | null {
  if (!record(parsed) || parsed.air !== 'joystick') return null
  if (!record(parsed.axes) || !record(parsed.buttons)) return null
  const axes = bindings(parsed.axes)
  const buttons = carried(bindings(parsed.buttons, true)) // a profile exported before a control retired
  const declared =
    Object.keys(parsed.axes).length + Object.keys(parsed.buttons).length
  const kept = Object.keys(axes).length + Object.keys(buttons).length
  if (declared && !kept) return null
  return {
    axes: { ...defaults.axes, ...axes },
    buttons: { ...defaults.buttons, ...buttons },
  }
}

// SHARED pairs the controls the default keys deliberately put on one chord.
// Each pair is read where the other never is - Enter launches from the
// catapult on deck and acquires a target in the air; Space fires in flight
// and pauses a replay, which answers no key that works the jet - so a rebind
// that lands one on its partner's chord leaves the partner bound.
export const SHARED: readonly (readonly [string, string])[] = [
  ['acquire', 'launch'],
  ['fire', 'pause'],
]

// rebind puts a chord on an action in the keyboard overrides, taking it from
// every other control that holds it but the action's SHARED partner: two
// controls on one chord is otherwise worse than one unbound. typed is the
// character the key typed, unmodified but by Shift: a control bound to that
// character (the radio's backslash) is held by the same key. It answers the new
// overrides and the controls the chord was taken from, every one of them, so
// the Keys tab can say which are now unbound.
export function rebind(
  keys: Record<string, string>,
  action: string,
  chord: string,
  typed?: string
): { keys: Record<string, string>; taken: string[] } {
  const current = (id: string) => keys[id] ?? KEY_DEFAULTS[id]
  const partner = (id: string) =>
    SHARED.some(
      ([one, two]) =>
        (one === action && two === id) || (two === action && one === id)
    )
  const next = { ...keys }
  const taken: string[] = []
  for (const other of Object.keys(KEY_DEFAULTS))
    if (
      other !== action &&
      !partner(other) &&
      (current(other) === chord || (current(other).length === 1 && current(other) === typed))
    ) {
      next[other] = 'None'
      taken.push(other)
    }
  if (KEY_DEFAULTS[action] === chord) delete next[action]
  else next[action] = chord
  return { keys: next, taken }
}

// SUCCEEDED names the control that took over a retired one's work: the weapon
// view the padlock view's key (#262), and the HUD view, whose key steps the
// overlay the display repeater toggled (#260).
const SUCCEEDED: Record<string, string> = {
  'view.padlock': 'view.weapon',
  repeater: 'view.hud',
}

// WITHDRAWN names the controls retired with no successor: the weapon view's
// camera place, the view having one camera (#315).
const WITHDRAWN = ['option.weapon']

// settle brings saved keyboard overrides up to the present controls: a retired
// control's chord goes to its successor where the successor has none of its
// own (the repeater's is dropped: the HUD view keeps its own key, and a
// withdrawn control's goes with it), and a default a later release put on a
// chord the player already holds for another control is left unbound, as
// rebind would have left it. Without it a layout saved before the change fired
// two controls on one key.
export function settle(keys: Record<string, string>): Record<string, string> {
  const next = { ...keys }
  const padlock = next['view.padlock']
  if (padlock !== undefined && padlock !== 'None' && next['view.weapon'] === undefined)
    next['view.weapon'] = padlock // a padlock key the player cleared is not carried: the weapon view is a new control, and keeps its own default
  const dropped = new Set<string>()
  for (const retired of Object.keys(SUCCEEDED)) {
    const chord = next[retired]
    if (chord !== undefined && chord !== 'None' && next[SUCCEEDED[retired]] !== chord) dropped.add(chord)
    delete next[retired]
  }
  for (const retired of WITHDRAWN) {
    const chord = next[retired]
    if (chord !== undefined && chord !== 'None') dropped.add(chord)
    delete next[retired]
  }
  const held = new Map<string, string[]>()
  for (const [id, chord] of Object.entries(next))
    if (chord !== 'None' && Object.prototype.hasOwnProperty.call(KEY_DEFAULTS, id))
      held.set(chord, [...(held.get(chord) ?? []), id])
  // A control rebind left unbound when a retired one took its default key gets
  // the key back, now that nothing holds it.
  for (const id of Object.keys(KEY_DEFAULTS))
    if (next[id] === 'None' && dropped.has(KEY_DEFAULTS[id]) && !held.has(KEY_DEFAULTS[id])) delete next[id]
  for (const id of Object.keys(KEY_DEFAULTS)) {
    if (next[id] !== undefined) continue
    const holders = held.get(KEY_DEFAULTS[id]) ?? []
    if (
      holders.some(
        (other) =>
          !SHARED.some(
            ([one, two]) =>
              (one === id && two === other) || (two === id && one === other)
          )
      )
    )
      next[id] = 'None'
  }
  return next
}

// carried moves a button bound to a retired control onto its successor, unless
// the successor has buttons of its own, and drops one bound to a withdrawn
// control.
function carried(buttons: Record<string, string>): Record<string, string> {
  const next = { ...buttons }
  for (const [retired, successor] of Object.entries(SUCCEEDED)) {
    if (!Object.prototype.hasOwnProperty.call(next, retired)) continue
    if (next[successor] === undefined) next[successor] = next[retired]
    delete next[retired]
  }
  for (const retired of WITHDRAWN) delete next[retired]
  return next
}

// succeed brings each saved stick's buttons up to the present controls.
export function succeed(sticks: Record<string, StickBindings>): Record<string, StickBindings> {
  const next = { ...sticks }
  for (const [id, stick] of Object.entries(sticks))
    if (record(stick) && record(stick.buttons))
      next[id] = { ...stick, buttons: carried(stick.buttons) }
  return next
}

// Mission configuration collected by the setup menu and handed to the engine.
// The index signature lets the engine treat it as a plain config bag (its cfg has
// a few more baked-in keys, e.g. the catapult spawn pose); the named fields keep
// their precise types for the menu.
export interface MissionConfig {
  task: 'free' | 'joust' // multiplayer is no longer a task: a MATCH is joined from the server page (#77)
  fuel: number
  chaff?: number | null // the dispenser's chaff bundles of its 60 cartridges, the rest flares (#233), as the pilot set them on the loadout's slider; null or none for the fight's own split, which a preset leaves it to (#221). A preset stores null, not undefined: a save sends JSON, which drops an undefined key, and config/save keeps the stored number it never hears replaced
  record: boolean // record flights for replay download
  turning: boolean // a propeller turns the aircraft as well as pulling it: its torque, its uneven pull, its slipstream's swirl and its gyroscope
  english: boolean // letter in English a cockpit whose own language is another (game/station.ts spoken)
  developer: boolean // Development features: what is not yet released, and the engine's scaffolding (lib/developer.ts)
  sharing?: boolean // whether the developers may read this player's flight recordings: unset reads as allowed, and only false leaves the player out (claude/scripts/recordings.py reads it the same way)
  bandit: 'novice' | 'intermediate' | 'expert' | 'superhuman'
  aircraft: string // the aircraft the player last chose (game/aircraft.ts); a page flies choose() of it, since this one may not be offered it
  opponent: string // and the bandit's, single player's
  joystick: string // menu-selected stick id ('' = first connected)
  sticks: Record<string, StickBindings> // per-device axis/button maps, keyed by pad id
  collective: boolean // whether a helicopter's collective reads the stick's throttle axis the other way round: pulled back it climbs, as the real lever does
  keys: Record<string, string> // keyboard remaps: action -> key code (defaults live in the engine's KEYS table)
  start: 'air' | 'runway' | 'apron' | 'final' | 'carrier' | 'deck' | 'groove' | 'case1' | 'case2' | 'case3' | 'tanker' | 'landing' // landing = legacy saved value, read as case2 (#205); apron and deck the parked starts, final and groove the approaches (#133); tanker behind the KC-30A, for developers (game/tanker.ts)
  cold: boolean // a parked start cold and dark rather than ready (#133); inert for every other start
  end: '06' | '24' // the runway end a runway start or final uses (#133), 06 into the trades
  servers: string // recently joined world servers, newline-separated, most recent first (#77) — the config's index signature is scalar-or-record, and a bare array does not fit it
  pilot: string // this account's pilot secret (net.ts pilot_mint): each world server sees only a token derived from it (pilot_token), which owns this player's match offers there across reconnects (#77)
  cat: number // carrier-start catapult 1-4
  ship?: string // the carrier a start aboard is on, by her key, for an aircraft that can start on more than one (game/fleet.ts deck)
  tod: 'day' | 'night'
  clouds: 'none' | 'cumulus' | 'high_stratus' | 'mid_stratus' | 'low_stratus'
  render_scale: number
  exterior_detail: number
  ocean_segments: number
  dyn_res: boolean
  shadows: boolean
  afterburner: boolean
  tracers: boolean
  effects_quality: number // 0..3: particle density/detail; presets keep effects inside their GPU budget
  stores: Record<string, StationSlot> // per-station loadout (#17), station number -> slot; replaced the missiles boolean (legacy saves migrate in the store's load merge)
  sound: boolean
  volume: Record<string, number> // Sound-tab mixer, percent per bus: master, engine, aircraft, weapons, environment, alerts
  framerate: boolean
  world: string
  callsign: string
  registration: string // the marks on the player's aircraft (game/registration.ts)
  // #57 parked: head: Record<string, number> // webcam head tracking (#57): on 0|1, gain (view amplification, ~5)
  cheats: Record<string, boolean> // invulnerable (humans only), ammunition, fuel — mission cheats; a multiplayer match takes its own set from the creator
  rules: Record<string, unknown> // the match creator's last choices: the engagement, or the weapons class a save from before #359 holds
  duel: 'guns' | 'merge' | 'bvr' // the joust's engagement (#358): a dogfight on guns alone or on heat-seekers, held until the merge, or a start beyond visual range (#32), weapons free
  loadouts: Partial<Record<string, Kept>> // the loadout each aircraft's start was last armed with (#293), by its tag; stores, fuel and chaff above are the one in hand
  armed?: string // the tag stores, fuel and chaff belong to; unset on a save from before #293, whose loadout is its task's
  [key: string]:
    | string
    | number
    | boolean
    | Record<string, string>
    | Record<string, number>
    | Record<string, boolean>
    | Record<string, unknown>
    | Record<string, StickBindings>
    | Record<string, StationSlot>
    | null // chaff, which a preset leaves to the fight
    | undefined // sharing, which is unset until the player changes it
}

// The starts a loadout is remembered for (#293): free flight, the dogfight joust
// and the BVR joust, single player's and a match's alike, and single player's
// gun dogfight (#358), each keeping the stores, fuel and dispenser split
// the pilot last armed it with.
export type Start = 'free' | 'guns' | 'merge' | 'bvr'
interface Kept {
  stores: Record<string, StationSlot>
  fuel: number
  chaff: number | null
}
// FRESH is the preset a start takes before the pilot has armed it.
export const FRESH: Record<Start, 'gun' | 'fox2' | 'fox3'> = { free: 'gun', guns: 'gun', merge: 'fox2', bvr: 'fox3' }

// tag names one aircraft's loadout for one start: the start alone for the
// standard aircraft, as saves from before there was another name it, else
// kind:start. untag reads one back, null for anything else.
export function tag(kind: string, start: Start): string {
  return kind === STANDARD ? start : `${kind}:${start}`
}
export function untag(value: unknown): { kind: string; start: Start } | null {
  if (typeof value !== 'string') return null
  const at = value.indexOf(':')
  const kind = at < 0 ? STANDARD : value.slice(0, at)
  const start = value.slice(at + 1)
  if (!known(kind) || !Object.prototype.hasOwnProperty.call(FRESH, start)) return null
  return tag(kind, start as Start) === value ? { kind, start: start as Start } : null
}

// start_of is the start single player's setup is armed for.
export function start_of(config: Pick<MissionConfig, 'task' | 'duel'>): Start {
  return config.task !== 'joust' ? 'free' : config.duel === 'guns' || config.duel === 'bvr' ? config.duel : 'merge'
}

// weapons_of is single player's weapons class, as a match's rule names one: a
// joust's engagement sets it for both jets, whatever either loads (#358), and
// free flight has none. It reads the dogfight for an engagement it does not know.
export type Weapons = 'guns' | 'fox2' | 'open'
export function weapons_of(config: Pick<MissionConfig, 'task' | 'duel'>): Weapons {
  if (config.task !== 'joust') return 'open'
  return config.duel === 'guns' ? 'guns' : config.duel === 'bvr' ? 'open' : 'fox2'
}

// Launch is how a start's jet leaves: off a catapult, down Midway's runway,
// or already in the air.
export type Launch = 'catapult' | 'runway' | 'air'
// launch_of is single player's: a joust starts in the air, and free flight from its start.
export function launch_of(config: Pick<MissionConfig, 'task' | 'start'>): Launch {
  if (config.task === 'joust') return 'air'
  if (config.start === 'carrier' || config.start === 'deck') return 'catapult'
  if (config.start === 'runway' || config.start === 'apron') return 'runway'
  return 'air'
}

// engaged is what a match's parameters carry for the engagement its creator
// chose (#359): its weapons class, with missiles derived from it for an old
// server, a joust's start, and whether a teams match's sides are anchored a
// radar shot apart. An open match places every arrival clear of the fight
// already, so its engagement is its weapons alone.
export function engaged(mode: string, duel: MissionConfig['duel']): Record<string, unknown> {
  const weapons = weapons_of({ task: 'joust', duel })
  const beyond = duel === 'bvr'
  return {
    weapons,
    missiles: weapons !== 'guns',
    ...(mode === 'joust' ? { start: beyond ? 'bvr' : 'merge' } : {}),
    ...(mode === 'teams' ? { spaced: beyond } : {}),
  }
}
// fight_of reads a match's engagement back: a match of guns or heaters is that
// dogfight, and one of every weapon is fought beyond visual range unless its
// start is the merge's.
export function fight_of(fight: { mode: string; parameters: Record<string, unknown> }): Exclude<Start, 'free'> {
  const { mode, parameters } = fight
  const weapons = ruled(parameters)
  if (weapons !== 'open') return weapons === 'guns' ? 'guns' : 'merge'
  return (mode === 'joust' && parameters.start !== 'bvr') || (mode === 'teams' && parameters.spaced !== true) ? 'merge' : 'bvr'
}

// arm puts the loadout remembered for an aircraft's start in hand - the config's
// own stores, fuel and split, which the engine and a join read - keeping the one
// they held for the start they were armed for. A start never armed takes the
// aircraft's preset.
export function arm(config: MissionConfig, start: Start, kind: string = STANDARD): MissionConfig {
  const wanted = tag(kind, start)
  const from = config.armed ?? start_of(config)
  if (from === wanted) return config.armed === wanted ? config : { ...config, armed: wanted }
  const loadouts = { ...config.loadouts, [from]: { stores: config.stores, fuel: config.fuel, chaff: config.chaff ?? null } }
  const { presets, fuel } = setup(kind)
  const kept = loadouts[wanted] ?? { stores: presets[FRESH[start]], fuel: fuel[FRESH[start]], chaff: null }
  return { ...config, loadouts, armed: wanted, stores: structuredClone(kept.stores), fuel: kept.fuel, chaff: kept.chaff }
}

// rearm is the edit a loadout editor opened for start makes: that start's
// loadout put in hand (arm), or null with nothing to write. It arms only once
// config/load has answered (settled): before that config is the cache or the
// defaults, and an arm is an edit, which the load lays over the saved config,
// kept loadouts and all.
export function rearm(config: MissionConfig, settled: boolean, start: Start, kind: string = STANDARD): MissionConfig | null {
  return settled && config.armed !== tag(kind, start) ? arm(config, start, kind) : null
}

// answered is the config once a flight starts with the recordings question
// (sharing) shown: flying answers it as its switch showed it, allowed. An
// answer the player has given stands, and the config comes back as it was.
export function answered(config: MissionConfig): MissionConfig {
  return config.sharing === undefined ? { ...config, sharing: true } : config
}

// seedStart applies a start choice with everything it defines: the recovery
// cases seed their weather and every start seeds matching fuel (NATOPS 4.1.7:
// full internal exceeds the 33,000 lb carrier landing limit). A launch start
// seeds the fuel of the preset the stores in hand match (as arm gives a start
// never armed), and full internal for any other fit, each the aircraft's own
// (stores.ts setup). Seeded values stay overridable; re-picking re-seeds.
export function seedStart(
  config: MissionConfig,
  start: MissionConfig['start'],
  kind: string = STANDARD
): MissionConfig {
  const seeded = { ...config, start }
  const { fuel, full, recovery } = setup(kind)
  if (start === 'groove' || start === 'final' || start === 'tanker') {
    seeded.fuel = recovery // a recovery's fuel, as the cases seed it, and room to take the tanker's
  } else if (start === 'case1') {
    seeded.tod = 'day'
    seeded.clouds = 'none'
    seeded.fuel = recovery
  } else if (start === 'case2') {
    seeded.tod = 'day'
    seeded.clouds = 'mid_stratus' // the Case II band (1,000-3,000 ft); low_stratus is a Case III ceiling and the two cases shared it until 2026-08-09
    seeded.fuel = recovery
  } else if (start === 'case3') {
    seeded.tod = 'night'
    seeded.clouds = 'low_stratus'
    seeded.fuel = recovery
  } else {
    seeded.fuel = fuel[matches(config.stores, kind)] ?? full
  }
  return seeded
}

// Mirrors the engine's defaults so the menu reflects what an unconfigured game uses.
// Which config fields each Settings tab's Reset button restores. It lives here
// rather than beside the dialog because its correctness is a property of
// DEFAULT_CONFIG, not of the UI: a field listed here with no default has
// nothing to reset TO, and assigning undefined is worse than doing nothing --
// JSON.stringify drops the key, config/save upserts only what arrives, and the
// stored row keeps its old value while the switch shows the opposite (#116).
// config.test.ts pins the invariant.
export const TAB_FIELDS: Record<string, string[]> = {
  general: ['callsign', 'registration', 'record', 'turning', 'english', 'developer'],
  controls: ['joystick', 'sticks', 'collective'],
  keys: ['keys'],
  sound: ['sound', 'volume'],
  graphics: [
    'render_scale',
    'dyn_res',
    'shadows',
    'exterior_detail',
    'effects_quality',
    'ocean_segments',
    'afterburner',
    'tracers',
    'framerate',
  ],
}

export const DEFAULT_CONFIG: MissionConfig = {
  task: 'free', // a first-time player starts in free flight, in the air over Midway; a returning player's saved task and start stand
  bandit: 'expert',
  fuel: FUEL.gun, // the load of the gun-only preset free flight starts on (#293)
  turning: true,
  english: false,
  developer: false,
  record: true, // flight recorder (#212): always running, saved from the log
  aircraft: 'fa18c',
  opponent: 'fa18c',
  joystick: '',
  sticks: {},
  collective: false,
  keys: {},
  start: 'air',
  cold: false,
  end: '06',
  servers: '',
  pilot: '',
  cat: 2,
  tod: 'day',
  clouds: 'none',
  render_scale: 1.0,
  exterior_detail: 3,
  ocean_segments: 256,
  // Dynamic resolution defaults ON (#148): the frame-time governor sheds
  // render_scale (floor 0.45) when frames exceed 18 ms, so slow machines get a
  // smooth game instead of a slideshow. The Graphics tab switch still disables it.
  dyn_res: true,
  shadows: false,
  afterburner: true,
  tracers: true,
  effects_quality: 2,
  stores: PRESETS.gun, // new players start in free flight, on its preset (#293): the dogfight's is Fox 2 and the BVR start's Fox 3 (FRESH)
  loadouts: {},
  armed: 'free',
  sound: true,
  volume: {
    master: 80,
    engine: 100,
    aircraft: 100,
    weapons: 100,
    environment: 100,
    alerts: 100,
  },
  framerate: false,
  world: '',
  callsign: '',
  registration: REGISTRATION,
  // #57 parked: head: { on: 0, gain: 5 },
  cheats: {},
  rules: {},
  duel: 'merge',
}

export type GraphicsPreset = 'low' | 'med' | 'high' | 'ultra'

// A concrete patch (no index signature / undefined) so spreading it over a
// MissionConfig stays a MissionConfig.
type GraphicsPatch = Pick<
  MissionConfig,
  | 'render_scale'
  | 'ocean_segments'
  | 'exterior_detail'
  | 'effects_quality'
  | 'shadows'
>

export const GRAPHICS_PRESETS: Record<GraphicsPreset, GraphicsPatch> = {
  low: {
    render_scale: 0.6,
    ocean_segments: 96,
    exterior_detail: 1,
    effects_quality: 0,
    shadows: false,
  },
  med: {
    render_scale: 1.0,
    ocean_segments: 192,
    exterior_detail: 3,
    effects_quality: 1,
    shadows: false,
  },
  high: {
    render_scale: 1.0,
    ocean_segments: 320,
    exterior_detail: 4,
    effects_quality: 2,
    shadows: true,
  },
  ultra: {
    render_scale: 1.5,
    ocean_segments: 512,
    exterior_detail: 5,
    effects_quality: 3,
    shadows: true,
  },
}

// Which preset the current settings ARE, so the Graphics tab can mark the one
// in force. Equality is over the five preset fields only, and render_scale
// comes off a range input so it is compared with a tolerance.
export function graphicsPreset(config: MissionConfig): GraphicsPreset | null {
  const same = (a: number | boolean, b: number | boolean) =>
    typeof a === 'number' && typeof b === 'number'
      ? Math.abs(a - b) < 1e-6
      : a === b
  const keys = Object.keys(GRAPHICS_PRESETS.low) as (keyof GraphicsPatch)[]
  return (
    (Object.keys(GRAPHICS_PRESETS) as GraphicsPreset[]).find((p) =>
      keys.every((k) => same(config[k], GRAPHICS_PRESETS[p][k]))
    ) ?? null
  )
}
