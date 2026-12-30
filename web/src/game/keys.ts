// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Keyboard input mapping for the setup UI, co-located with the game layer: the
// codes mirror the engine's KEYS table (engine.ts key_of), and neither the
// KeyboardEvent.code identifiers nor the physical key display names are
// translatable UI prose — so this lives under the game/ lint scope.

// KEY_DEFAULTS maps each action to its default KeyboardEvent.code for display, or
// to a single character: the key that types it, whichever that is on the layout.
export const KEY_DEFAULTS: Record<string, string> = {
  'pitch.up': 'KeyS',
  'pitch.down': 'KeyW',
  'roll.right': 'KeyD',
  'roll.left': 'KeyA',
  'yaw.right': 'KeyE',
  'yaw.left': 'KeyQ',
  'throttle.up': 'BracketRight',
  'throttle.down': 'BracketLeft',
  fire: 'Space', // renamed from 'guns': the trigger serves the SELECTED weapon, not only the cannon.
  select: 'Tab', // the biggest left-edge key, and clear of X's Shift-chord neighbour (Shift+X secures an engine)
  'select.ground': 'Shift+Tab', // the air-to-ground weapon, stepped as the stores page's weapon options select it (#22): a chord on weapon select
  release: 'Shift+Space', // the stick's weapon release button (#22): a chord on the trigger, as the trigger never reads a held chord
  uncage: 'Delete', // one switch on the real jet: CIA <-> VISUAL for the AIM-120 (#27), the velocity vector cage in NAV, the 9M's seeker uncaged off the helmet's line of sight, and held or pressed in a helmet alignment (#103)
  acquire: 'Enter',
  launch: 'Enter',
  'launch.bar': 'Shift+Enter', // the LAUNCH BAR switch, EXTEND <-> RETRACT (NATOPS 2.10.4): a chord on the launch key, as it is rarely needed
  'brake.wheel': 'KeyB',
  'brake.parking': 'Shift+KeyB',
  'trim.up': 'Period',
  'trim.down': 'Comma',
  'trim.left': 'Shift+Comma',
  'trim.right': 'Shift+Period',
  'trim.reset': 'None',
  'flaps.extend': 'KeyF',
  'flaps.retract': 'Shift+KeyF',
  override: 'KeyO',
  'brake.speed': 'Slash',
  gear: 'KeyG',
  'gear.emergency': 'None', // the gear handle turned and pulled (NATOPS 2.10.1.6): unbound, as a middle click on the handle does it
  hook: 'KeyH',
  'index.down': 'KeyN', // the radar altimeter's low-altitude index knob, anticlockwise (NATOPS 2.12.5.4.1): for the views without the panel
  'index.up': 'Shift+KeyN',
  'baro.down': 'None', // the standby altimeter's barometric set knob (NATOPS 2.12.4): unbound, as a click on the altimeter turns it
  'baro.up': 'None',
  'hook.bypass': 'Shift+KeyH', // the hook bypass switch, CARRIER <-> FIELD: FIELD stops the AOA indexer flashing with the hook up (NATOPS 2.12.10) and drops back to CARRIER when the hook comes down
  atc: 'KeyP',
  lights: 'KeyL',
  'lights.test': 'Shift+KeyL', // the LT TEST switch, held (NATOPS 2.6.2.11)
  flares: 'KeyC', // the dispense switch aft (#31): starts the match's dispenser programme (#107)
  chaff: 'KeyZ', // ...and forward: chaff singles
  eject: 'Shift+KeyE',
  map: 'KeyM',
  chat: 'Backquote',
  shout: 'Shift+Backquote',
  radio: '\\', // the radio menu's calls (#323): the key that types \ on the player's layout, wherever it is (engine.ts typed), never the # in a UK board's Backslash place
  menu: 'Escape',
  view: 'None',
  probe: 'KeyR',
  parachute: 'Shift+KeyP', // the braking parachute, on a jet with one: out, and let go
  canopy: 'Shift+KeyC',
  'canopy.jettison': 'None', // the canopy jettison handle (#113): unbound, as a middle click on it pulls it
  'heading.left': 'None', // the heading and course set switches beside the AMPCD (#8): unbound, as a click on each works it
  'heading.right': 'None',
  'course.left': 'None',
  'course.right': 'None',
  fold: 'Shift+KeyW',
  altitude: 'KeyK',
  reject: 'None',
  'view.reset': 'Digit0',
  'view.cockpit': 'Digit1', // the number row selects the views, head-forward on 1-3 and external on 4-6; pressed again in its view, each steps its major option, and with Shift its minor one (#260)
  'view.hud': 'Digit2',
  'view.displays': 'Digit3',
  'view.chase': 'Digit4',
  'view.flypast': 'Digit5',
  'view.weapon': 'Digit6',
  'option.cockpit': 'Shift+Digit1', // the HUD's reject switch
  'option.hud': 'Shift+Digit2', // the HUD's reject switch
  'option.displays': 'Shift+Digit3', // the display's next page
  'look.up': 'ArrowUp', // the head in the first-person views, the chase camera's orbit, and the map's pan
  'look.down': 'ArrowDown',
  'look.left': 'ArrowLeft',
  'look.right': 'ArrowRight',
  pause: 'Space', // a replay's pause: Space fires in flight, and a replay answers no key that works the jet
  'look.target': 'KeyY',
  'zoom.in': 'Shift+Equal', // a chord on the range keys (#329): every view's zoom, as the mouse wheel
  'zoom.out': 'Shift+Minus',
  'range.up': 'Minus', // the radar's range scale, longer, in the cockpit and HUD views (#329); the focused page's in the display view, and the zoom elsewhere
  'range.down': 'Equal',
  'time.faster': 'Home', // single player's time compression: Home doubles the rate, End halves it, and the view reset returns it to 1×
  'time.slower': 'End',
  'jettison.tanks': 'KeyJ',
  'jettison.emergency': 'Shift+KeyJ',
  'caution.reset': 'Shift+KeyM',
  'tone.silence': 'Shift+KeyG', // the warning tone silence button next to the gear handle
  dump: 'Shift+KeyD',
  'secure.port': 'Shift+KeyZ',
  'secure.starboard': 'Shift+KeyX',
  'radar.silent': 'Shift+KeyR',
  'sensor.forward': 'KeyV', // the stick's sensor control switch (#27): forward is ACM, its one keyboard default; left and right give the TDC to a DDI, and toward the display that has it work its page; aft is unbound
  'sensor.aft': 'None',
  'sensor.left': 'Shift+BracketLeft',
  'sensor.right': 'Shift+BracketRight',
  'tdc.up': 'Shift+ArrowUp', // the throttle designator controller (#32), on the look keys' chord (#324): the radar cursor in every view while an air-to-air master puts the attack format under the TDC
  'tdc.down': 'Shift+ArrowDown',
  'tdc.left': 'Shift+ArrowLeft',
  'tdc.right': 'Shift+ArrowRight',
  'tdc.designate': 'None', // Enter acquires
  'antenna.down': 'KeyT', // the throttle's antenna elevation wheel, a step each press
  'antenna.up': 'Shift+KeyT',
  'radar.mode': 'Quote', // the attack format's RWS/TWS, pushbutton 6, and out of ACM to search (#318, #330): beside acquire on Enter
  'radar.bars': 'KeyI', // the attack format's bars, pushbutton 13 (#318)
  jammer: 'KeyX', // XMIT on the key marked X (#31): arm the jammer; it radiates only while a threat paints us
  arm: 'KeyU', // the MASTER ARM switch, ARM <-> SAFE (NATOPS 2.17.1.2): for the views without the panel
  dispenser: 'Shift+KeyU', // the DISPENSER switch, ON <-> OFF
  'radar.undesignate': 'Backspace', // the erase key un-designates; in TWS it steps the L&S to the next trackfile
}

// pretty renders a KeyboardEvent.code as its physical key label (a glyph or the
// key's own printed name), and a character binding as itself; '—' for an
// unbound action.
export function pretty(code: string): string {
  if (!code || code === 'None') return '—'
  // Chords are stored as "Shift+<code>" — prettify the code half and keep the
  // modifier, or the settings screen shows raw KeyboardEvent codes back to the
  // player ("Shift+KeyB" where the key cap says B).
  if (code.includes('+')) {
    const parts = code.split('+')
    return parts
      .slice(0, -1)
      .concat(pretty(parts[parts.length - 1]))
      .join('+')
  }
  const table: Record<string, string> = {
    Space: 'Space',
    Enter: 'Enter',
    Escape: 'Esc', // the cap is printed Esc, and the help line said Esc before it was derived
    Slash: '/',
    Backslash: '\\',
    BracketLeft: '[',
    BracketRight: ']',
    Comma: ',',
    Period: '.',
    Semicolon: ';',
    Quote: "'",
    Backquote: '`',
    Minus: '−',
    Equal: '=',
    Tab: 'Tab',
    Backspace: 'Backspace',
    Delete: 'Del',
    ShiftLeft: 'Shift',
    ShiftRight: 'Shift',
    ArrowUp: '↑',
    ArrowDown: '↓',
    ArrowLeft: '←',
    ArrowRight: '→',
  }
  if (table[code]) return table[code]
  if (code.startsWith('Key')) return code.slice(3)
  if (code.startsWith('Digit')) return code.slice(5)
  if (code.startsWith('Numpad')) return 'Num ' + code.slice(6)
  return code
}
