// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import ts from 'typescript'
import { fit, fly, press as work, release, step, type Fitted, type Points } from './cockpit'
import { airframe } from './airframes'
import * as countermeasures from './countermeasures'
import { CHATTER, HOLD, LEVELS, PHANTOM, deviceDefaults, slot, weapons_of } from '../lib/config'
import { KEY_DEFAULTS } from './keys'
import { describe, expect, it } from 'vitest'

// The hands and feet on the controls (G2): the stick's trigger and paddle, the
// throttle grips' loose switches, the rudder pedals, the dispense switch, the
// nosewheel steering modes, the ejection seat's SAFE/ARMED handle and the
// canopy's emergency controls. engine.ts cannot be imported (WebGL at module
// scope), so the pieces are lifted as text and run against stand-ins.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = ((at: number) => (at >= 0 ? at : source.search(new RegExp(`\\n(?:const|let) ${name}=`)) + 1))(source.indexOf(`function ${name}(`)) // a function, or a scratch record declared on a line of its own
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}
const constant = (name: string) => new RegExp(`\\nconst ${name}=[^\\n]*\\n`).exec(source)?.[0] ?? ''

// The detailed cockpit (#308) as the engine works it, the player's jet's alone (pit_new_attach): cockpit.ts fits the
// points file's joints, each a node under its parent at rest, and engine.ts's pit_wiring, pit_new_click and
// pit_new_wire, their types stripped, tie each control to the game; frame runs pit_new_pose's flight of the cockpit,
// the hands, feet and levers and every wired control, in a scope that hands every name they reach the test's state or
// a stand-in answering everything.
const points = JSON.parse(readFileSync(fileURLToPath(new URL('../assets/fa18c-cockpit.json', import.meta.url)), 'utf8')) as Points & { cockpit: Points['cockpit'] & { mirrors?: { joint: string }[] } }
const loose: unknown = new Proxy(function () {}, { get: (_t, k) => (k === Symbol.toPrimitive ? () => 0 : loose), apply: () => loose })
const flown = /\n\t\{ const g=ownship\.gauges, v=pit_values; if\(g\)\{[\s\S]*?\n\t\tif\(pit_fly\(pit_new\.fitted,pit_new_wire\(pit_new\.fitted,v\)\)\) pit_new\.pose\+\+; \} \}/.exec(source)?.[0] ?? ''
const hands = () => new Function(`${constant('hotas')} return hotas;`)() as { pedals: number; trigger: boolean; paddle: boolean; release: boolean; dispense: { way: number; at: number }; atc: number; tdc: { x: number; y: number; at: number; slewed: number } }
let stripped: string | undefined
function cockpit(scope: Record<string, unknown>) {
  const root = new THREE.Group(), nodes = new Map<string, THREE.Object3D>()
  const node = (name: string): THREE.Object3D => {
    const made = nodes.get(name)
    if (made) return made
    const o = new THREE.Object3D(); o.name = name; nodes.set(name, o)
    const parent = points.joints[name]?.parent
    ;(parent ? node(parent) : root).add(o)
    return o
  }
  for (const name of Object.keys(points.joints)) node(name)
  const f = fit(root, points, () => new THREE.MeshBasicMaterial())
  if (!flown) throw new Error('pit_new_pose\'s flight of the cockpit not found in engine.ts')
  const text = stripped ??= ts.transpileModule(['pit_wiring', 'pit_new_wire', 'pit_new_spring', 'pit_answering', 'pit_new_click', 'pit_press', 'speedbrake_switch'].map(lift).join('\n'), { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText
  Object.assign(scope, { pit_wires: null, pit_answers: new WeakMap(), pit_work: work, pit_let: release, pit_step: step, pit_fly: fly, pit_new: { fitted: f, pose: 0 }, pit_values: {}, pit_wire_lists: new WeakMap(), setTimeout: (fn: () => void) => fn() }, { hotas: hands(), ...scope })
  scope.ownship = { gauges: { throttleL: 0, throttleR: 0, stickPitch: 0, stickRoll: 0, compass: null }, ...(scope.ownship as object) }
  const world = new Proxy(scope as Record<string | symbol, unknown>, {
    has: (t, k) => k in t || !(k in globalThis),
    get: (t, k) => (k in t ? t[k] : k === Symbol.unscopables ? undefined : loose),
    set: (t, k, v) => { t[k] = v; return true },
  })
  const engine = new Function('world', `with(world){ ${text}\n return { click:pit_new_click, frame:()=>{ ${flown} } }; }`)(world)
  return {
    f,
    click: (name: string, d: number) => engine.click(f, { name, x: 0, y: 0, radius: 1, depth: 1, world: new THREE.Vector3() }, d) as boolean,
    frame: () => { engine.frame(); return f },
  }
}
// turned: how far a joint's node stands turned about its own axis from its rest, radians; slid: how far along it
const turned = (f: Fitted, name: string) => { const q = f.nodes.get(name)!.quaternion, axis = new THREE.Vector3().fromArray(points.joints[name].axis!).normalize(); return 2 * Math.atan2(new THREE.Vector3(q.x, q.y, q.z).dot(axis), q.w) }
const slid = (f: Fitted, name: string) => f.nodes.get(name)!.position.dot(new THREE.Vector3().fromArray(points.joints[name].axis!).normalize())

describe('the stick and the pedals', () => {
  it('drive the trigger from the hand on it and the pedals from the feet, through their joints', () => {
    expect(flown).toMatch(/v\["cockpit\.pitch"\]=g\.stickPitch\|\|0; v\["cockpit\.roll"\]=g\.stickRoll\|\|0; v\["cockpit\.rudder"\]=hotas\.pedals\|\|0;/)
    for (const pedal of ['pedal_left', 'pedal_right']) expect([points.joints[pedal].drive, points.joints[pedal].flown], pedal).toEqual(['cockpit.rudder', true])
    expect([points.joints.stick_trigger.parent, points.joints.stick_trigger.momentary]).toEqual(['stick_roll', true]) // on the grip, sprung
    const held = hands(); held.trigger = true; held.pedals = 0.5
    const f = cockpit({ hotas: held }).frame()
    expect([f.values['cockpit.stick_trigger'], f.values['cockpit.rudder']]).toEqual([1, 0.5])
  })

  // pit_new.pose counts the frames the cockpit moved, which the pointer's ring is found again on (pointer_draw)
  it('counts a pose only when a frame moves the cockpit', () => {
    const held = hands(), scope: Record<string, unknown> = { hotas: held }, pit = cockpit(scope)
    const pose = () => (scope.pit_new as { pose: number }).pose
    pit.frame(); const first = pose()
    pit.frame()
    expect([first, pose()]).toEqual([1, 1]) // the first frame lays the game's state; nothing moved since
    held.trigger = true; pit.frame()
    expect(pose()).toBe(2)
  })

  it('presses the weapon release button in while it is held (#22)', () => {
    const held = hands()
    expect(slid(cockpit({ hotas: held }).frame(), 'stick_release')).toBeCloseTo(0, 9)
    held.release = true
    const f = cockpit({ hotas: held }).frame()
    expect(f.values['cockpit.stick_release']).toBe(1)
    expect(slid(f, 'stick_release')).toBeCloseTo(-0.002032, 9) // 0.08 in (2 mm) into the grip
  })

  it('squeezes the ownship\'s trigger while it is held, and no other jet\'s', () => {
    const held = hands(); held.trigger = true
    expect(turned(cockpit({ hotas: held }).frame(), 'stick_trigger')).toBeCloseTo(4 * Math.PI / 180, 6) // to its first detent
    expect(turned(cockpit({}).frame(), 'stick_trigger')).toBeCloseTo(0, 9)
    expect(source).toMatch(/\n\tif\(g\.userData\.player\)\{ layer_own_group\(g\); pit_new_attach\(g\); \}/) // the detailed cockpit is the player's jet's alone
  })

  // The cockpit's stick stands where the hand holds the stick (#23): the command it gives the flight is shaped by a
  // deadzone and an expo, and drawn so the stick trailed the hand out of the middle, a tenth of the travel showing a
  // fortieth. Where the keys or the autopilot fly an axis, it stands at what flies it.
  it('draws the stick where the hand holds it, and where the keys or the autopilot fly it, at their command', () => {
    const reader = /\nfunction read_input\(dt\)\{[\s\S]*?\n\}\n/.exec(source)?.[0] ?? ''
    const axes = /\n\t\tconst ax=name=>\{[^\n]*\n[^\n]*\n\t\tpp=ax\("pitch"\);[^\n]*\n\t\tpr=ax\("roll"\);\n\t\tpy=ax\("yaw"\);\n\t\tconst hand=name=>\{[^\n]*\n\t\thp=hand\("pitch"\); hr=hand\("roll"\);\n/.exec(reader)?.[0] ?? ''
    const chosen = /\n\tinput\.pitch=Math\.abs\(pp\)[^\n]*\n\tinput\.roll=[^\n]*\n\t\{ const s=hotas\.stick;[^\n]*\n[^\n]*\n[^\n]*\}\n/.exec(reader)?.[0] ?? ''
    expect(axes, 'the pad axes').not.toBe('')
    expect(chosen, 'the command and the stick chosen').not.toBe('')
    expect(source).toMatch(/\n\tlast_controls=controls; stick_show\(controls\);/) // stood each frame from what was flown
    expect(lift('reset_ownship')).toMatch(/\n\thotas\.stick\.shown\.pitch=0; hotas\.stick\.shown\.roll=0;/) // and centred at each spawn, not where the last life left it
    expect(source).toMatch(/stickPitch:hotas\.stick\.shown\.pitch, stickRoll:hotas\.stick\.shown\.roll,/) // the cockpit's stick drawn from it
    expect(source).toMatch(/hotas\.paddle=last_controls\.override; hotas\.stick\.shown\.pitch=last_controls\.pitch; hotas\.stick\.shown\.roll=last_controls\.roll;/) // a replay's, from the recording
    const shape = /\nfunction pad_axis\(pad,i\)\{[\s\S]*?\n\}\n/.exec(source)?.[0] ?? ''
    expect(shape, 'pad_axis').not.toBe('')
    const run = new Function('THREE', 'o', `${constant('hotas')} ${shape} ${lift('stick_show')}
      const input={ pitch:0, roll:0 }, key_axes={ pitch:o.keys[0], roll:o.keys[1] }, pad={ axes:o.axes }, bind={ axes:{ pitch:"1", roll:"-0", yaw:"" } };
      let pp=0, pr=0, py=0, hp=0, hr=0;
      ${axes} ${chosen}
      const controls={ pitch:o.flown?.[0]??THREE.MathUtils.clamp(input.pitch,-1,1), roll:o.flown?.[1]??THREE.MathUtils.clamp(input.roll,-1,1) };
      stick_show(controls); return { flown:[controls.pitch, controls.roll], shown:[hotas.stick.shown.pitch, hotas.stick.shown.roll] };`)
    const fly = (o: { axes: number[]; keys?: number[]; flown?: number[] }) => run(THREE, { keys: [0, 0], ...o }) as { flown: number[]; shown: number[] }
    const tenth = fly({ axes: [0.3, 0.1] }) // a tenth back, three tenths right (the roll axis reversed: "-0")
    expect(tenth.flown[0]).toBeCloseTo(Math.pow(0.05 / 0.95, 1.25), 6) // the flight's: shaped, a fortieth
    expect(tenth.shown).toEqual([0.1, -0.3]) // the cockpit's: where the hand holds it
    expect(fly({ axes: [0, 0.03] }).shown).toEqual([0.03, -0]) // inside the deadzone too, the command nothing
    expect(fly({ axes: [0, 1.2] }).shown[0]).toBe(1) // a pad reading past its stops: at the stop the flight is held to
    expect(fly({ axes: [0, 0.1], keys: [0.4, 0] }).shown).toEqual([0.4, -0]) // the keys over the stick: theirs
    expect(fly({ axes: [0.3, 0.1], flown: [0.2, -0.5] }).shown).toEqual([0.2, -0.5]) // the autopilot's or a scripted pilot's command, flown in place of the hand's
  })

  // The pedals slide fore and aft on their adjuster, 3 in either way at full
  // rudder, the right one forward for right rudder.
  it('levels the pedals with the feet off them, and takes them 3 in at full rudder, right rudder taking the right pedal forward', () => {
    const travel = (pedals: number) => { const feet = hands(); feet.pedals = pedals; const f = cockpit({ hotas: feet }).frame(); return [slid(f, 'pedal_left'), slid(f, 'pedal_right')].map((m) => +(m / 0.0254).toFixed(6) + 0) } // inches forward
    expect(points.joints.pedal_left.axis!.map((v) => v + 0)).toEqual([1, 0, 0]) // forward
    expect(travel(0)).toEqual([0, 0])
    expect(travel(1)).toEqual([-3, 3])
    expect(travel(-1)).toEqual([3, -3])
    expect(travel(0.5)).toEqual([-1.5, 1.5])
  })

  it('reads the pedals before the rudder trim, the trigger, the paddle and the weapon release button from their keys, every frame', () => {
    expect(source).toMatch(/\n\thotas\.pedals=Math\.abs\(py\)>Math\.abs\(key_axes\.yaw\)\?py:key_axes\.yaw;\n\tinput\.yaw=THREE\.MathUtils\.clamp\(hotas\.pedals\+rudder_trim\*RUDDER_TRIM,-1,1\);/)
    expect(source).toMatch(/\n\thotas\.trigger=trigger_held\(\)\|\|pad_fire; hotas\.paddle=keys\.has\(key_of\("override"\)\);[^\n]*\n\taim_update\(\); if\(release_tapped\) release_hold\(false\); release_hold\(SURFACE&&\(release_tapped\|\|release_held\(\)\|\|pad_release\)\);[^\n]*\n\tnws_step\(\);/) // the trigger never as a chord's bare key: Shift+Space is the release button (#22), for developers, after the aiming that times AUTO's release (#21); keys.test.ts reads both (#318)
    expect(source).toMatch(/input\.yaw=last_controls\.yaw; hotas\.pedals=input\.yaw; hotas\.paddle=last_controls\.override;/) // a replay's, from the recording
  })

  it('reads a stick button on the weapon release as a level, never replaying Shift+Space, which would hold Space and pull the trigger (#22)', () => {
    expect(source).toMatch(/\n\t\t\tif\(action==="release"\)\{ if\(down\) pad_release=true; continue; \}[^\n]*\n\t\t\tif\(action==="fire"\)\{/)
    expect(source.match(/ pad_fire=false; pad_release=false; /g)?.length).toBe(2) // cleared each frame with the other levels, and with no stick
  })
})

// The grips' switches (#26, #30), each a joint of the detailed cockpit under its
// lever, drawn where the hand's keys put it: positions and travel from the points
// file's schedules, at glance 10 s on the pilot's clock.
interface Grips { paddle?: boolean; tdc?: [number, number]; slewed?: number; pressed?: number; target?: number; brake?: number; way?: number; dispensed?: number; atc?: number }
function grips(o: Grips = {}): Fitted {
  const held = hands()
  held.paddle = !!o.paddle; held.tdc.x = (o.tdc || [0, 0])[0]; held.tdc.y = (o.tdc || [0, 0])[1]; held.tdc.at = o.pressed ?? -Infinity; held.tdc.slewed = o.slewed ?? (o.tdc ? 10 : -Infinity)
  held.dispense.way = o.way ?? 0; held.dispense.at = o.dispensed ?? -Infinity; held.atc = o.atc ?? -Infinity
  return cockpit({ glance: 10, hotas: held, ownship: { speedbrakeTarget: o.target ?? 0, speedbrake: o.brake ?? 0 } }).frame()
}
const at = (f: Fitted, name: string) => f.values[points.joints[name].drive!]
const GRIP = ['throttle_speedbrake', 'throttle_dispense', 'stick_paddle', 'stick_trigger', 'throttle_designator_lateral', 'throttle_designator_longitudinal', 'throttle_designator_press', 'throttle_automatic']
describe('the grips\' switches', () => {
  it('rest at their rests with the hands off them', () => {
    const f = grips({ target: 1, brake: 1 })
    expect(GRIP.map((name) => at(f, name))).toEqual([1, 1, 0, 0, 0, 0, 0, 0]) // the speedbrake and dispense switches centred
    for (const name of GRIP) expect([turned(f, name), slid(f, name)].map((v) => +v.toFixed(9) + 0), name).toEqual([0, 0])
    expect([points.joints.throttle_speedbrake.rest, points.joints.throttle_dispense.rest]).toEqual([1, 1])
  })

  it('draw the paddle aft to the grip while it is held', () => {
    const f = grips({ paddle: true }), grip = new THREE.Vector3().fromArray(points.cockpit.grips.stick_paddle.centre)
    expect(at(f, 'stick_paddle')).toBe(1)
    expect(turned(f, 'stick_paddle')).toBeCloseTo(8 * Math.PI / 180, 6)
    const moved = grip.clone().applyQuaternion(f.nodes.get('stick_paddle')!.quaternion).sub(grip)
    expect(moved.length()).toBeCloseTo(0.0043, 4) // its middle 4.3 mm
    expect(moved.x).toBeLessThan(-0.9 * moved.length()) // aft, the grip's turn about its own axis carrying a little of it to the side
  })

  it('rock the TDC with the slew and sink it in when pressed', () => {
    expect(at(grips({ pressed: 9.9 }), 'throttle_designator_press')).toBe(1)
    expect(slid(grips({ pressed: 9.9 }), 'throttle_designator_press')).toBeCloseTo(-0.00127, 9) // 0.05 in
    expect(at(grips({ pressed: 9.5 }), 'throttle_designator_press')).toBe(0) // released after a quarter second
    for (const [tdc, lateral, longitudinal] of [[[0, 1], 0, 1], [[1, 0], 1, 0], [[-0.5, -1], -0.5, -1]] as [[number, number], number, number][]) {
      const f = grips({ tdc })
      expect([at(f, 'throttle_designator_lateral'), at(f, 'throttle_designator_longitudinal')], String(tdc)).toEqual([lateral, longitudinal]) // slewed, pressed or not
    }
    const left = grips({ tdc: [1, -1], slewed: 9.5 }) // the slew let go half a second ago: tdc_slew is not called again to zero it
    expect([at(left, 'throttle_designator_lateral'), at(left, 'throttle_designator_longitudinal')]).toEqual([0, 0])
    const slew = new Function('hotas', `let glance=10; const hsi_slew=()=>{}, tdc_grid=()=>false, grid_slew=()=>{}, tdc_radar=()=>false, tdc_flir=()=>false, pit_station={}, hud_priority=false; ${/\nfunction tdc_slew\(x,y,dt\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''} tdc_slew(0.5,0,0.02); const a=hotas.tdc.slewed; glance=11; tdc_slew(0,0,0.02); return [a, hotas.tdc.slewed];`)
    expect(slew(hands())).toEqual([10, 10]) // marked while it moves, not when it stops
  })

  it('throw the speedbrake switch aft while the brake extends, centre once it holds, and forward for in (2.8.4.8.1)', () => {
    expect([grips({ target: 1, brake: 0.4 }), grips({ target: 1, brake: 1 }), grips({ target: 0.5, brake: 0.5 }), grips({ target: 0, brake: 0.5 })].map((f) => at(f, 'throttle_speedbrake'))).toEqual([2, 1, 1, 0]) // EXTEND, OFF, OFF, RETRACT
    expect(slid(grips({ target: 1, brake: 0.4 }), 'throttle_speedbrake')).toBeCloseTo(-0.003048, 9) // its cap slid 0.12 in (3 mm) aft
    expect(points.joints.throttle_speedbrake.springs).toEqual([2]) // sprung back from EXTEND
  })

  it('throw the dispense switch forward for chaff and aft for the programme, springing back, and press the ATC button', () => {
    expect([grips({ way: 1, dispensed: 9.9 }), grips({ way: -1, dispensed: 9.9 }), grips({ way: -1, dispensed: 9 })].map((f) => at(f, 'throttle_dispense'))).toEqual([0, 2, 1]) // FWD, AFT, then OFF once let go
    expect(slid(grips({ way: 1, dispensed: 9.9 }), 'throttle_dispense')).toBeCloseTo(0.003048, 9) // its cap slid 0.12 in (3 mm) forward
    expect([at(grips({ atc: 9.9 }), 'throttle_automatic'), at(grips({ atc: 9 }), 'throttle_automatic')]).toEqual([1, 0]) // pressed by its key a quarter second
  })

  it('ride their levers, for the ownship only', () => {
    const under = (names: string[]) => names.map((name) => points.joints[name].parent)
    expect(under(['throttle_speedbrake', 'throttle_dispense', 'throttle_designator_longitudinal'])).toEqual(['throttle_right', 'throttle_right', 'throttle_right'])
    expect(under(['throttle_designator_lateral', 'throttle_designator_press'])).toEqual(['throttle_designator_longitudinal', 'throttle_designator_lateral'])
    expect(under(['throttle_automatic', 'stick_paddle', 'stick_trigger'])).toEqual(['throttle_left', 'stick_roll', 'stick_roll'])
    expect(source).toMatch(/\n\tif\(g\.userData\.player\)\{ layer_own_group\(g\); pit_new_attach\(g\); \}/)
  })

  it('press the ATC button with the ATC key, and the TDC with its own', () => {
    expect(source).toMatch(/if\(ch===key_of\("atc"\)\)\{ hotas\.atc=glance; pit_press\("atc",0\); \}/) // the grip's button, not the UFC's A/P selector
    expect(lift('tdc_press')).toMatch(/hotas\.tdc\.at=glance;/)
  })

  // The stick's trim and sensor control hats, its weapon select switch and undesignate button, and the throttle's
  // cage button, each drawn where its key holds it, and the antenna elevation wheel where the gimbal stands (#341)
  it('follow their keys: the hats, weapon select, undesignate and cage, and the elevation wheel the antenna', () => {
    const keyed = (down: string[], elevation = 0) => cockpit({ glance: 10, held: (action: string) => down.includes(action), RADAR: { elevation, fitted: { tilt: 1 } } }).frame()
    const still = keyed([])
    expect(['stick_trim_longitudinal', 'stick_trim_lateral', 'stick_sensor_longitudinal', 'stick_sensor_lateral', 'stick_undesignate', 'throttle_cage'].map((n) => at(still, n))).toEqual([0, 0, 0, 0, 0, 0])
    expect(at(still, 'stick_weapon')).toBe(1) // sprung to its middle
    for (const [keys, name, value] of [[['trim.down'], 'stick_trim_longitudinal', -1], [['trim.up'], 'stick_trim_longitudinal', 1], [['trim.left'], 'stick_trim_lateral', -1], [['trim.right'], 'stick_trim_lateral', 1],
      [['sensor.forward'], 'stick_sensor_longitudinal', -1], [['sensor.aft'], 'stick_sensor_longitudinal', 1], [['sensor.left'], 'stick_sensor_lateral', -1], [['sensor.right'], 'stick_sensor_lateral', 1],
      [['select'], 'stick_weapon', 0], [['radar.undesignate'], 'stick_undesignate', 1], [['uncage'], 'throttle_cage', 1]] as [string[], string, number][])
      expect(at(keyed(keys), name), `${keys} ${name}`).toBe(value)
    // the trim hat's forward is nose down: at drive -1 its cap stands forward of where it rests
    const crown = new THREE.Vector3().fromArray(points.cockpit.grips.stick_trim_longitudinal.centre)
    expect(crown.clone().applyQuaternion(keyed(['trim.down']).nodes.get('stick_trim_longitudinal')!.quaternion).sub(crown).x).toBeGreaterThan(0)
    expect([at(keyed([], -1), 'throttle_elevation'), at(keyed([], 0), 'throttle_elevation'), at(keyed([], 1), 'throttle_elevation')]).toEqual([0, 0.5, 1]) // the gimbal's travel the wheel's
  })
})

// The dispense switch (NATOPS 2.1.1.7.3, ALE-47, #31): aft starts the programme
// (#107), its first release at once; forward dispenses chaff singles. Weight on
// the wheels inhibits it.
describe('the dispense switch', () => {
  type Dispensed = { flares: number; chaff: number; flare: boolean; solo: boolean; bloom: boolean; dropped: string[]; way: number; said: string[]; lit: boolean }
  function dispense(way: number, o: { flares?: number; chaff?: number; squish?: number; cheat?: boolean; dispenser?: string; programme?: string } = {}): Dispensed {
    return new Function('way', 'o', 'countermeasures', `const sim_time=5, glance=5, ownship={ flares:o.flares??10, chaff:o.chaff??10, squish:o.squish??0 }, dropped=[], said=[];
      let flare_flag=false, solo_flag=false, chaff_flag=false; ${constant('hotas')}
      const suite=countermeasures.fresh(true); suite.dispenser=o.dispenser||"on";
      const dispenser_programme=()=>countermeasures.PROGRAMMES[o.programme||"mixed"];
      const cheat=()=>!!o.cheat, dispense_flare=()=>dropped.push('flare'), dispense_chaff=()=>dropped.push('chaff'), audio_flare=()=>{}, notice=(text)=>said.push(text), translate=(s)=>s;
      ${lift('dispense')}
      ${lift('release')}
      dispense(way);
      return { flares:ownship.flares, chaff:ownship.chaff, flare:flare_flag, solo:solo_flag, bloom:chaff_flag, dropped, way:hotas.dispense.way, said, lit:countermeasures.dispensing(suite,sim_time) };`)(way, o, countermeasures) as Dispensed
  }
  it('starts the programme aft, its first release a flare and a chaff bloom, and dispenses chaff alone forward', () => {
    expect(dispense(-1)).toEqual({ flares: 9, chaff: 9, flare: true, solo: false, bloom: false, dropped: ['flare', 'chaff'], way: -1, said: [], lit: true })
    expect(dispense(1)).toEqual({ flares: 10, chaff: 9, flare: false, solo: false, bloom: true, dropped: ['chaff'], way: 1, said: [], lit: false })
  })
  it('sends a flare alone as solo, so a match\'s server puts out no bundle beside it', () => {
    expect(dispense(-1, { programme: 'heat' })).toMatchObject({ dropped: ['flare'], flare: true, solo: true, bloom: false, chaff: 10 })
    expect(dispense(-1, { chaff: 0 })).toMatchObject({ dropped: ['flare'], flare: true, solo: true }) // the bundle's magazine empty
    expect(dispense(-1, { flares: 0 })).toMatchObject({ dropped: ['chaff'], flare: false, bloom: true }) // a bundle alone goes as the chaff edge
    expect(source).toMatch(/solo:solo_flag, extinguish:extinguish_flag,/)
    expect(source).toMatch(/if\(sequence>0\)\{ flare_flag=false; solo_flag=false; chaff_flag=false;/)
  })
  it('puts out the rest of a programme as it falls due, every frame', () => {
    expect(source).toMatch(/\n\tif\(pit_station\?\.hands\) station_hands\(dt\); else autopilot_frame\(dt\);[^\n]*\n\trelease\(countermeasures\.due\(suite,sim_time,\(ownship\.squish\?\?0\)>=0\.1\)\);/)
  })
  it('runs the match\'s programme: by its weapons rule and start in a match, by the bandit\'s weapons alone', () => {
    const chosen = (body: string) => new Function('countermeasures', 'weapons_of', `const calls=[]; const C={ programme:(rule,apart)=>{ calls.push([rule,apart]); return null; } };
      ${body} ${lift('dispenser_programme').replace(/countermeasures\./g, 'C.')} dispenser_programme(); return calls[0];`)(countermeasures, weapons_of)
    expect(chosen('const MULTIPLAYER=true, weapons_rule="open", net={ welcome:{ parameters:{ start:"bvr" }, spawn:{ mode:"joust" } } }, cfg={};')).toEqual(['open', true])
    expect(chosen('const MULTIPLAYER=true, weapons_rule="open", net={ welcome:{ parameters:{ start:"bvr" }, spawn:{ mode:"furball" } } }, cfg={};')).toEqual(['open', false]) // a start outside a joust is not one (#221)
    expect(chosen('const MULTIPLAYER=true, weapons_rule="fox2", net={ welcome:{ parameters:{} } }, cfg={};')).toEqual(['fox2', false])
    expect(chosen('const MULTIPLAYER=false, cfg={ task:"joust", duel:"bvr" }, missiles_on=()=>true;')).toEqual(['open', true])
    expect(chosen('const MULTIPLAYER=false, cfg={ task:"joust", duel:"merge" }, missiles_on=()=>false;')).toEqual(['fox2', false]) // the bandit's heaters, whatever the pilot loads (#358)
    expect(chosen('const MULTIPLAYER=false, cfg={ task:"joust", duel:"guns" }, missiles_on=()=>true;')).toEqual(['guns', false])
    expect(chosen('const MULTIPLAYER=false, cfg={ task:"free" }, missiles_on=()=>false;')).toEqual(['guns', false])
  })
  it('loads the dispenser with the match\'s default load, the split the server arms the jet with, at every fill', () => {
    const filled = (body: string) => new Function('countermeasures', 'airframe', 'weapons_of', `const st={ flares:-1, chaff:-1 }; ${body}
      ${lift('dispenser_programme')}
      ${lift('dispenser_fill')}
      dispenser_fill(st); return st;`)(countermeasures, airframe, weapons_of)
    expect(filled('const MULTIPLAYER=true, weapons_rule="open", net={ welcome:{ parameters:{ start:"bvr" }, spawn:{ mode:"joust" } } }, cfg={};')).toEqual({ flares: 15, chaff: 45 })
    expect(filled('const MULTIPLAYER=true, weapons_rule="open", net={ welcome:{ parameters:{} } }, cfg={};')).toEqual({ flares: 36, chaff: 24 })
    expect(filled('const MULTIPLAYER=true, weapons_rule="fox2", net={ welcome:{ parameters:{} } }, cfg={};')).toEqual({ flares: 60, chaff: 0 })
    expect(filled('const MULTIPLAYER=false, cfg={ task:"joust", duel:"bvr" }, missiles_on=()=>true;')).toEqual({ flares: 15, chaff: 45 })
    expect(filled('const MULTIPLAYER=false, cfg={ task:"joust", duel:"merge" }, missiles_on=()=>true;')).toEqual({ flares: 60, chaff: 0 })
    // The pilot's own split, chosen in the loadout (#233), is the load in single
    // player and in a match alike - the split the server arms his jet with.
    expect(filled('const MULTIPLAYER=true, weapons_rule="open", net={ welcome:{ parameters:{ start:"bvr" }, spawn:{ mode:"joust" } } }, cfg={ chaff:50 };')).toEqual({ flares: 10, chaff: 50 })
    expect(filled('const MULTIPLAYER=false, cfg={ task:"joust", duel:"merge", chaff:36 }, missiles_on=()=>true;')).toEqual({ flares: 60, chaff: 0 }) // nothing radar-guided flies: flares alone, whatever was set (#221)
    expect(filled('const MULTIPLAYER=false, cfg={ task:"joust", duel:"bvr", chaff:null }, missiles_on=()=>true;')).toEqual({ flares: 15, chaff: 45 }) // a preset's null: the fight's own
    expect(filled('const MULTIPLAYER=false, cfg={ task:"joust", duel:"bvr", chaff:0 }, missiles_on=()=>true;')).toEqual({ flares: 60, chaff: 0 })
    expect(lift('reset_ownship')).toMatch(/dispenser_fill\(ownship\);/) // every single-player start and respawn
    expect(source.match(/ownship\.amraam=stores_amraams\(ownship\.loadout\|\|loadout\(\),ownship\.aircraft\)\.length; dispenser_fill\(ownship\);/g)).toHaveLength(2) // the deck crew's and the strip's service
    expect(source).toMatch(/master=default_master\(\); default_radar\(\); sa_reset\(\); dispenser_fill\(ownship\);/) // a match's welcome: its rule and start set the mix
    expect(source).not.toMatch(/FLARE_LOAD|CHAFF_LOAD/)
  })

  it('keeps each half of the programme on its own magazine, and does nothing empty or on the wheels', () => {
    expect(dispense(-1, { flares: 0 }).dropped).toEqual(['chaff'])
    expect(dispense(1, { chaff: 0 })).toMatchObject({ dropped: [], bloom: false })
    const deck = dispense(-1, { squish: 1 })
    expect(deck).toMatchObject({ dropped: [], flare: false, flares: 10, way: -1 }) // the switch still moves
  })

  it('dispenses nothing with the DISPENSER switch at OFF, and says so', () => {
    expect(dispense(-1, { dispenser: 'off' })).toMatchObject({ dropped: [], flare: false, bloom: false, flares: 10, chaff: 10, said: ['DISPENSER OFF'], way: -1 })
    expect(dispense(-1, { dispenser: 'off', squish: 1 }).said).toEqual([]) // on the wheels the inhibit is the reason, not the switch
    expect(dispense(-1).said).toEqual([])
  })
  it('releases a flare alone aft and a bundle alone forward at BYPASS, with no programme light', () => {
    expect(dispense(-1, { dispenser: 'bypass' })).toMatchObject({ dropped: ['flare'], flare: true, bloom: false, flares: 9, chaff: 10, lit: false })
    expect(dispense(1, { dispenser: 'bypass' })).toMatchObject({ dropped: ['chaff'], flare: false, bloom: true, flares: 10, chaff: 9 })
    expect(dispense(-1, { dispenser: 'bypass' }).solo).toBe(true) // the server drops no bundle beside a flare sent solo
  })
  it('runs the programme from the console\'s dispense button, which is not the throttle\'s switch', () => {
    expect(dispense(0)).toMatchObject({ dropped: ['flare', 'chaff'], flare: true, way: 0, lit: true })
    expect(dispense(0, { dispenser: 'bypass' }).dropped).toEqual([])
    expect(source).toMatch(/\n\tcase "dispense": dispense\(0\); break;/)
  })

  it('binds aft to the flares key and forward to the chaff key, and sends the chaff edge on the wire', () => {
    expect(source).toMatch(/if\(ch===key_of\("flares"\)\) dispense\(-1\);/)
    expect(source).toMatch(/if\(ch===key_of\("chaff"\)\) dispense\(1\);/)
    expect(source).toMatch(/flare:flare_flag, chaff:chaff_flag,/)
    expect(source).toMatch(/if\(sequence>0\)\{ flare_flag=false; solo_flag=false; chaff_flag=false;/)
  })
})

// Nosewheel steering (NATOPS 2.10.2, #36, #28).
describe('nosewheel steering', () => {
  type World = { button?: boolean; paddle?: boolean; nose?: boolean; essential?: boolean; mech?: boolean; bar?: number; handle?: string }
  function wheels() {
    return new Function(`let held_button=false, w={}; const hotas={ paddle:false }, buses={ essential:true }, electrics={ mech:false };
      let fold_handle="lock"; const ownship={ grounded:true, bar:0, group:{ userData:{ spin:[{},{},{ depth:0.01 }] } } };
      const held=(a)=>a==="radar.undesignate"&&held_button;
      ${/\nconst NWS=\{[^\n]*\nlet steering=[^\n]*\n/.exec(source)?.[0] ?? ''} ${lift('nose_loaded')}
      ${lift('nws_step')}

      return { frame(next){ w={ ...w, ...next }; held_button=!!w.button; hotas.paddle=!!w.paddle; buses.essential=w.essential??true; electrics.mech=!!w.mech;
        ownship.bar=w.bar??0; fold_handle=w.handle??"lock"; ownship.grounded=w.nose??true; ownship.group.userData.spin[2].depth=(w.nose??true)?0.01:-0.1;
        nws_step(); return steering; } };`)() as { frame(next?: World): number }
  }
  it('engages LOW with weight on the nose gear, and HI while the button is held', () => {
    const s = wheels()
    expect(s.frame()).toBe(0)
    expect(s.frame({ button: true })).toBe(1)
    expect(s.frame({ button: false })).toBe(0)
  })

  it('disengages on the paddle until the button engages LOW again', () => {
    const s = wheels()
    s.frame()
    expect(s.frame({ paddle: true })).toBe(-1)
    expect(s.frame({ paddle: false })).toBe(-1)
    s.frame({ button: true })
    expect(s.frame({ button: false })).toBe(0)
  })

  it('latches HI on a press with the wing fold handle unlocked', () => {
    const s = wheels()
    s.frame({ handle: 'spread' })
    s.frame({ button: true })
    expect(s.frame({ button: false })).toBe(1)
  })

  it('disengages with the launch bar extended, the button held still giving LOW', () => {
    const s = wheels()
    expect(s.frame({ bar: 1 })).toBe(-1)
    expect(s.frame({ bar: 1, button: true })).toBe(0)
    expect(s.frame({ bar: 1, button: false })).toBe(-1)
  })

  it('disengages with the power off, on MECH ON and with the nose gear off the ground, and engages LOW as it comes back down', () => {
    expect(wheels().frame({ essential: false })).toBe(-1)
    expect(wheels().frame({ mech: true })).toBe(-1)
    const lifted = wheels()
    lifted.frame()
    expect(lifted.frame({ nose: false })).toBe(-1) // rotation: the nose gear unloads
    const s = wheels()
    s.frame({ paddle: true })
    s.frame({ paddle: false })
    expect(s.frame({ nose: false })).toBe(-1)
    expect(s.frame({ nose: true })).toBe(0) // the landing engages LOW, the paddle's disengagement forgotten
  })

  it('steers the core by the mode in single and multiplayer alike', () => {
    expect(source).toMatch(/fire:trigger_own\(\), steering, sequence:\+\+control_sequence \};/)
    expect(source).toMatch(/port:secured\[0\]\|\|!!station_work\?\.stop, starboard:secured\[1\]\|\|!!station_work\?\.stop, steering,\n/)
  })

  // The drawn nosewheel follows the core's law (gear.go, Strut.limit): LOW ±16°,
  // HI 75°, and off it castors, trailing the path its leg travels 5.4 m ahead of
  // the mains.
  function swivel(steering: number, o: { yaw?: number; rate?: number; speed?: number } = {}): number {
    const block = /\n\tif\(st===ownship&&steering<0\)\{[\s\S]*?\n\telse if\(st===ownship\)\{[^\n]*\n[^\n]*\n[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
    if (!block) throw new Error('the drawn nosewheel not found in engine.ts')
    return new Function('steering', 'o', `const D2R=Math.PI/180, THREE={MathUtils:{clamp:(v,lo,hi)=>Math.min(hi,Math.max(lo,v))}}, _NWS=75*D2R, dt=100;
      const ownship={ gauges:{ yaw:o.rate??0 } }, st=ownship, input={ yaw:o.yaw??0 }; st.speed=o.speed??0; st.squish=1; ${block} return st.steer/D2R;`)(steering, o) as number
  }
  it('draws the nosewheel at the mode\'s throw, and castoring with the steering off', () => {
    expect(swivel(0, { yaw: 1 })).toBeCloseTo(16)
    expect(swivel(1, { yaw: 1 })).toBeCloseTo(75)
    expect(swivel(-1, { yaw: 1 })).toBeCloseTo(0) // the pedal moves nothing
    expect(swivel(-1, { rate: 0.2, speed: 3 })).toBeCloseTo(Math.atan2(0.2 * 5.4, 3) * 180 / Math.PI) // a right turn trails it right
  })
})

// The ejection seat (2.15.3, #112) and the canopy's emergency controls (2.15.1.2, #113).
describe('the seat and the canopy\'s emergency controls', () => {
  it('puts the jettison handle, the hand crank and the SAFE/ARMED handle under the pilot\'s hand', () => {
    for (const name of ['canopy_jettison', 'canopy_crank', 'seat_safety']) expect(points.cockpit.grips[name], name).toBeDefined() // each ringed and clicked at its grip
    const cranked: number[] = [], scope: Record<string, unknown> = { seat_armed: true, canopy_gone: false, canopy_crank: (d: number) => cranked.push(d) }
    const pit = cockpit(scope)
    pit.click('seat_safety', 1); const safe = scope.seat_armed; pit.click('seat_safety', -1)
    expect([safe, scope.seat_armed]).toEqual([false, true]) // rotated up to SAFE, down to ARMED: two positions, either button
    pit.click('canopy_crank', 1); pit.click('canopy_crank', -1)
    expect(cranked).toEqual([1, -1])
  })

  it('pulls the jettison handle with a middle click', () => {
    const scope: Record<string, unknown> = { canopy_gone: false }
    const pit = cockpit(scope)
    pit.click('canopy_jettison', 1); pit.click('canopy_jettison', -1)
    expect(scope.canopy_gone).toBe(false) // a left or right click only touches it
    pit.click('canopy_jettison', 0)
    expect(scope.canopy_gone).toBe(true)
    expect(turned(pit.frame(), 'canopy_jettison')).toBeCloseTo(Math.PI / 4, 6) // drawn pulled
    expect(source).toMatch(/if\(ch===key_of\("canopy\.jettison"\)&&!playback\) pit_press\("canopy\.jettison",0\);/)
  })

  // The ejection chord as the key handler runs it.
  const chord = /\n\t\tif\(ch===key_of\("eject"\)[\s\S]*?else crash_ownship\("eject",""\); \}/.exec(source)?.[0] ?? ''
  const pull = (state: { armed?: boolean; waiting?: boolean; multiplayer?: boolean; dialing?: boolean }) => {
    expect(chord).not.toBe('')
    return new Function('state', `let seat_armed=state.armed??true, net_waiting=!!state.waiting, ejected=false, canopy_gone=false, eject_flag=false; const notices=[], crashes=[];
      const own_aircraft=()=>"fa18c", control=()=>"seat", ch="E", MULTIPLAYER=state.multiplayer??true, net=state.dialing?null:{ slot:0 }; const key_of=()=>"E", lost=()=>false, notice=n=>notices.push(n), translate=s=>s, audio_eject=()=>{}, crash_ownship=(...a)=>crashes.push(a);
      ${chord}
      return { canopy_gone, ejected, eject_flag, notices, crashes };`)(state)
  }

  it('refuses the ejection handle at SAFE, and fires the canopy away first when it pulls', () => {
    expect(pull({ armed: false })).toMatchObject({ canopy_gone: false, ejected: false, notices: ['SEAT SAFE'], crashes: [] })
    expect(pull({ armed: true, multiplayer: false })).toMatchObject({ canopy_gone: true, ejected: true, eject_flag: false, notices: [], crashes: [['eject', '']] })
  })

  // In a match the handle fires the seat and tells the server, and the life
  // ends when the server's kill event comes (net_event), naming the wreck that
  // claimed him or whoever is credited. Ended here first, it ignored that
  // event, and his recording named neither.
  it('leaves a match’s life to the server’s kill, and tells the pilot meanwhile', () => {
    expect(pull({ armed: true })).toMatchObject({ canopy_gone: true, ejected: true, eject_flag: true, notices: ['EJECTED'], crashes: [] })
  })

  // A joust's waiting room holds the jet frozen at the ring, and its server
  // ignores an eject there: the chord does nothing, at SAFE or ARMED (#520).
  it('ignores the ejection handle in a joust\'s waiting room', () => {
    for (const armed of [true, false]) expect(pull({ armed, waiting: true })).toMatchObject({ canopy_gone: false, ejected: false, eject_flag: false, notices: [], crashes: [] })
  })

  // A match's seat needs its server, which there is none of on the loading
  // screen, through the dial or after the match ends. Pulled before the match
  // began, the handle was held through the waiting room, which ignores it, and
  // ejected the fresh jet on the match's first sample.
  it('ignores the ejection handle in a match with no server to tell', () => {
    for (const armed of [true, false]) expect(pull({ armed, dialing: true })).toMatchObject({ canopy_gone: false, ejected: false, eject_flag: false, notices: [], crashes: [] })
    expect(pull({ armed: true, dialing: true, multiplayer: false })).toMatchObject({ ejected: true, crashes: [['eject', '']] }) // single player has none to wait for
  })

  // A match's respawn is a fresh jet: the seat armed and the canopy on, as
  // reset_ownship leaves a new flight, whatever the last life fired (#520).
  it('gives a match respawn its seat and canopy back', () => {
    const respawn = /\n\tcase "respawn":[\s\S]*?\n\t\tbreak;\n/.exec(source)?.[0] ?? ''
    expect(respawn).not.toBe('')
    const after = new Function(`let seat_armed=false, canopy_gone=true, cranked=true, net_waiting=false, own_killer="x", ejected=true, eject_flag=true, crash_t=4, seat_lift=-1, seat_aim=1;
      const SEAT_START=0.25;
      const fallen=new Map(), remotes=new Map(), net={ slot:3 }, ownship={ group:{ visible:false }, msl:2 }, hmd={}, helmet={ fresh:()=>({}) };
      const views_fresh=()=>{}, apply_own_state=()=>{}, arrival=s=>s, flight_push=()=>{}, flight_tanker_broken=()=>{}, latch=()=>{}, belt=()=>578, magazine=()=>6, stores_amraams=()=>[], loadout=()=>({}), regrant=()=>{}, remote_racks=()=>{}, rearm_order=()=>{}, update_rails=()=>{}, systems_fresh=()=>{}, remote_magazine=()=>0, filled=[], dispenser_fill=(st)=>filled.push(st===ownship);
      const e={ kind:"respawn", slot:3, state:{} }, slot=3;
      switch(e.kind){ ${respawn} }
      return { seat_armed, canopy_gone, cranked, ejected, eject_flag, visible:ownship.group.visible, filled, seat:[seat_lift, seat_aim] };`)()
    expect(after).toEqual({ seat_armed: true, canopy_gone: false, cranked: false, ejected: false, eject_flag: false, visible: true, filled: [true], seat: [0.25, 0.25] }) // the dispenser refilled, as the server rearms the jet
  })

  it('hides the canopy once it has gone, leaving its slide, and puts it back for a fresh jet', () => {
    expect(source).toMatch(/g\.userData\.exterior=\{ object:e, [^\n]*, canopy:e\.getObjectByName\("canopy"\),/) // our model's canopy, which rides its slide
    const line = /\n\tif\(st===ownship&&g\.userData\.exterior&&g\.userData\.exterior\.canopy\) g\.userData\.exterior\.canopy\.visible=!canopy_gone;[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(line).not.toBe('')
    const shown = (gone: boolean, own: boolean) => new Function('gone', 'own', `const canopy_gone=gone, ownship={}, canopy={ visible:true }, st=own?ownship:{}, g={ userData:{ exterior:{ canopy } } }; ${line} return canopy.visible;`)(gone, own) as boolean
    expect([shown(true, true), shown(false, true), shown(true, false)]).toEqual([false, true, true]) // the player's jet's alone
    for (const gone of [true, false]) expect(slid(cockpit({ canopy_gone: gone }).frame(), 'canopy_gone'), String(gone)).toBe(gone ? 50 : 0) // in the cockpit, what rides it leaves with it
    expect(points.cockpit.mirrors!.map((m) => m.joint)).toEqual(['canopy_gone', 'canopy_gone', 'canopy_gone'])
    expect(source).toMatch(/seat_armed=true; canopy_gone=false; cranked=false;/)
  })
})

// The weapon select switch on the stick (#123): positional, read from the castle's
// HID pair, x -1 left +1 right, y -1 forward +1 aft.
describe('the weapon select switch', () => {
  const hat = new Function(`${lift('weapon_hat')} return weapon_hat;`)() as (x: number, y: number) => string

  it('selects the AMRAAM up, the gun down, the 9M left and NAV right, and nothing centred', () => {
    expect(hat(0, -1)).toBe('120c')
    expect(hat(0, 1)).toBe('gun')
    expect(hat(-1, 0)).toBe('9m')
    expect(hat(1, 0)).toBe('nav')
    expect(hat(0, 0)).toBe('')
    expect(hat(0.4, -0.4)).toBe('') // inside the threshold is centred
  })

  it('reads a diagonal as up or down', () => {
    expect(hat(-1, -1)).toBe('120c')
    expect(hat(1, 1)).toBe('gun')
  })

  it('is what the stick\'s hat pair selects, once on the press edge', () => {
    expect(source).toMatch(/const want=weapon_hat\(hx,hy\);\n\t+if\(want&&want!==pad_weapon\) select_master\(want\);/)
  })
})

// The stick's bindings are asked for several times a frame; they are resolved
// again only when the stick or its saved map changes.
describe("the stick's bindings", () => {
  it('are resolved once for a stick and its saved map, and again when either changes', () => {
    const r = new Function(`let made=0; const cfg={ sticks:{} }, own_aircraft=()=>"fa18c", rotorcraft=()=>false;
      const deviceDefaults=()=>{ made++; return { axes:{ roll:"a0", pitch:"a1" }, buttons:{ fire:"b0" } }; };
      ${[lift('UNSET'), lift('pad_resolved'), lift('pad_bindings')].join('\n')}
      const pad={ id:"stick", mapping:"" }, other={ id:"pedals", mapping:"standard" };
      const a=pad_bindings(pad), b=pad_bindings(pad), once=made;
      cfg.sticks={ stick:{ axes:{ roll:"a3" }, buttons:{} } }; const c=pad_bindings(pad), saved=made;
      const d=pad_bindings(other);
      return { same:a===b, once, saved, roll:c.axes.roll, pitch:c.axes.pitch, fire:c.buttons.fire, other:made, apart:d!==c };`)() as Record<string, unknown>
    expect(r).toEqual({ same: true, once: 1, saved: 2, roll: 'a3', pitch: 'a1', fire: 'b0', other: 3, apart: true })
  })
})

// The stick's buttons (#322, #318): pad_frame and pad_press lifted, the actions they work recorded as "ms action
// down|up", over recorded edge sequences, each sample a time in ms and the buttons down then: a frame, or with
// true after them a read of the engine's poll between frames (pad_sample).
type Sample = [number, number[]] | [number, number[], true]
interface Worked { worked: string[]; fired: number[]; levels: { at: number; fire: boolean; release: boolean; looks: Record<string, boolean> }[] }
// The radio menu (#323) is stubbed: the radio action's press opens or shuts it, a send shuts it, and both are recorded.
let harness: ((...args: unknown[]) => Worked) | undefined // compiled once: lifting reads the whole engine source
function buttons(bindings: Record<string, string>, samples: Sample[], master = 'nav', changes: Record<number, string> = {}, fights = true): Worked {
  harness ??= new Function('pad_slot', 'PAD_HOLD', 'PAD_LEVELS', 'PAD_CHATTER', 'PAD_PHANTOM', 'bindings', 'samples', 'changes', 'start', 'fighting', `const own_fights=()=>fighting; let master=start, pad_fire=false, pad_release=false, now=0, radio_open=false; const pad_buttons={}, pad_looks={}, worked=[], fired=[], levels=[];
    const trigger_missile=()=>fired.push(now), pad_act=(action,down)=>{ worked.push(now+" "+action+" "+(down?"down":"up")); if(action==="radio"&&down) radio_open=!radio_open; };
    const radio_shown=()=>radio_open, radio_move=(step)=>worked.push(now+" move "+step), radio_send=()=>{ worked.push(now+" send"); radio_open=false; };
    ${[lift('PAD_POLL'), lift('pad_switches'), lift('pad_framed'), lift('pad_state'), lift('pad_sample'), lift('pad_frame'), lift('pad_holding'), lift('pad_layout'), lift('pad_trims'), lift('pad_slots'), lift('pad_press')].join('\n')}
    const bind={ buttons:bindings };
    for(const [at,down,poll] of samples){ const pad={ buttons:Array.from({ length:24 },(_,i)=>({ pressed:down.includes(i) })) };
      if(poll){ pad_sample(pad,at); continue; }
      now=at; if(changes[at]) master=changes[at]; pad_fire=false; pad_release=false; for(const k in pad_looks) pad_looks[k]=false;
      pad_frame(pad,at); pad_press(pad,bind,at); levels.push({ at, fire:pad_fire, release:pad_release, looks:{ ...pad_looks } }); }
    return { worked, fired, levels };`) as (...args: unknown[]) => Worked
  return harness(slot, HOLD, LEVELS, CHATTER, PHANTOM, bindings, samples, changes, master, fights)
}
const VELOCITYONE = 'Turtle Beach VelocityOne Flightstick (Vendor: 10f5 Product: 7055)'
const POLL = Number(/\bPAD_POLL=(\d+)/.exec(source)?.[1]) // ms between the engine's reads of the stick between frames

describe("the stick's buttons: a press, a click or a hold (#322), debounced (#318)", () => {
  it('works out which button clicks and holds what once per binding and stick, not every frame', () => {
    const slots = new Function('pad_slot', 'PAD_LEVELS', `${[lift('pad_layout'), lift('pad_trims'), lift('pad_slots')].join('\n')} return pad_slots;`)(slot, LEVELS) as (buttons: Record<string, string>, count: number) => { clicks: Record<string, string[]>; holds: Record<string, string[]>; wheels: Record<string, boolean> }
    const bound = { 'trim.up': '11', 'antenna.up': '11', acquire: '15:hold', 'look.target': '15' }
    const first = slots(bound, 24)
    expect([first.clicks, first.holds, first.wheels]).toEqual([{ 11: ['trim.up', 'antenna.up'], 15: ['look.target'] }, { 15: ['acquire'] }, { 11: true, 15: false }])
    expect(slots(bound, 24)).toBe(first) // the next frame's
    expect(slots({ ...bound }, 24)).not.toBe(first) // a binding changed in the settings
    expect(slots(bound, 12).clicks).toEqual({ 11: ['trim.up', 'antenna.up'] }) // another stick, with fewer buttons
  })

  it('works a button no hold is bound to on its press, with no wait, as it always has', () => {
    expect(buttons({ gear: '7' }, [[0, [7]], [16, [7]], [100, []]]).worked).toEqual(['0 gear down', '100 gear up'])
  })

  it('works the click of a button a hold is bound to on a release inside the threshold, down and up together', () => {
    expect(HOLD).toBeGreaterThanOrEqual(400)
    expect(HOLD).toBeLessThanOrEqual(500)
    expect(buttons({ 'look.target': '15', acquire: '15:hold' }, [[0, [15]], [16, [15]], [200, [15]], [216, []]]).worked).toEqual(['216 look.target down', '216 look.target up'])
  })

  it('works its hold the moment the threshold passes, not at the release, and nothing more at the release', () => {
    const { worked } = buttons({ 'look.target': '15', acquire: '15:hold' }, [[0, [15]], [400, [15]], [450, [15]], [900, [15]], [916, []], [1000, []]])
    expect(worked).toEqual(['450 acquire down', '916 acquire up'])
  })

  it('reads a level as it stands, never as a hold', () => {
    const r = buttons({ fire: '17:hold', 'brake.wheel': '17' }, [[0, [17]], [16, [17]], [500, [17]], [516, []]])
    expect(r.fired).toEqual([0]) // the trigger's press, at once
    expect(r.levels.map((level) => level.fire)).toEqual([true, true, true, false])
    expect(r.worked).toEqual(['0 brake.wheel down', '516 brake.wheel up'])
  })

  it('never reads an unbound action as button 0', () => {
    expect(buttons({ 'look.target': '', gear: '7' }, [[0, [0]], [100, []]]).worked).toEqual([])
  })

  it("ignores the thumbwheel click's bounce: chatter on the press, and a phantom press 2 ms after the release", () => {
    // Measured: 3 of 5 slow clicks sent a phantom second press 4-22 ms long, 2 ms after the release, and the press chattered 2 ms.
    const bounce: Sample[] = [[0, [14]], [2, []], [4, [14]], [190, []], [192, [14]], [202, []], [260, []]]
    expect(buttons({ 'radar.bars': '14' }, bounce).worked).toEqual(['0 radar.bars down', '190 radar.bars up'])
    expect(buttons({ 'radar.bars': '14', lights: '14:hold' }, bounce).worked).toEqual(['190 radar.bars down', '190 radar.bars up']) // one click, never a second
    expect(buttons({ 'radar.bars': '14' }, [...bounce, [300, [14]], [400, []]]).worked).toEqual(['0 radar.bars down', '190 radar.bars up', '300 radar.bars down', '400 radar.bars up']) // a press past the bounce counts
    // As recorded (stickwatch2): the press chattering for 10 ms, and the longest phantom, 22 ms from 2 ms after letting go.
    const recorded: Sample[] = [[0, [14]], [2, []], [4, [14]], [6, []], [10, [14]], [186, []], [188, [14]], [210, []], [260, []]]
    expect(buttons({ 'radar.bars': '14' }, recorded).worked).toEqual(['0 radar.bars down', '186 radar.bars up'])
  })

  it('counts every notch of a fast roll of the wheel, its pulses shorter than the bounce once was (#335)', () => {
    // 25 ms pulses 45 ms apart: past the press's chatter and the release's phantom, each a notch of its own.
    const roll: Sample[] = [[0, [12]], [25, []], [70, [12]], [95, []], [140, [12]], [165, []], [300, []]]
    expect(buttons({ 'trim.down': '12' }, roll).worked).toEqual(['0 trim.down down', '25 trim.down up', '70 trim.down down', '95 trim.down up', '140 trim.down down', '165 trim.down up'])
  })

  it('counts every notch of a fast roll and one click through the bounce, the stick polled between frames of any rate, uneven by 2 ms (#335)', () => {
    // The stick as the engine reads it: the browser's copy refreshed every 4 ms (Chrome) or at each change (Firefox),
    // the engine's poll every PAD_POLL and up to 1.5 ms late, and frames at 30-144 Hz each up to 2 ms early or late.
    let seed = 7
    const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647
    const read = (down: (t: number) => boolean, frame: number, browser: number, end: number): Sample[] => {
      const offset = random() * browser
      const seen = (t: number) => down((browser ? Math.floor((t - offset) / browser) * browser + offset : t) - 100) // from 100 ms in: a press before the first frame is forgotten
      const samples: Sample[] = []
      for (let t = random() * frame; t < end; t += frame + (random() * 2 - 1) * 2) samples.push([t, seen(t) ? [12] : []])
      for (let t = random() * POLL; t < end; t += POLL + random() * 1.5) samples.push([t, seen(t) ? [12] : [], true])
      return samples.sort((a, b) => a[0] - b[0])
    }
    const notches = (samples: Sample[]) => buttons({ 'trim.down': '12' }, samples).worked.filter((w) => w.endsWith('down')).length
    const rates = [30, 60, 75, 144]
    for (const [on, off] of [[25, 45], [30, 30], [25, 25], [20, 30]])
      for (const rate of rates)
        for (const browser of [0, 4])
          for (let trial = 0; trial < 6; trial++) {
            const pulses = 20, period = on + off
            const got = notches(read((t) => t >= 0 && t < pulses * period && t % period < on, 1000 / rate, browser, pulses * period + 1000)) // a second after it, for a frame rate slower than the notches to read them all
            expect(got, `${on}/${off} ms at ${rate} Hz, the browser's copy every ${browser} ms, trial ${trial}`).toBe(pulses)
          }
    // The recorded click: the press chattering for 10 ms, a 22 ms phantom 2 ms after letting go. One click at any rate.
    const click = (t: number) => (t >= 0 && t < 2) || (t >= 4 && t < 6) || (t >= 10 && t < 186) || (t >= 188 && t < 210)
    for (const rate of rates) for (const browser of [0, 4]) for (let trial = 0; trial < 6; trial++) expect(notches(read(click, 1000 / rate, browser, 400)), `${rate} Hz, the browser's copy every ${browser} ms, trial ${trial}`).toBe(1)
   })

  it('reads a notch pressed and let go between two frames, and none pressed while no frame read the stick (#335)', () => {
    // Pressed at 20 and let go at 40, between the frames at 16 and 50: the poll saw it, and the frame at 50 reads it down.
    const between: Sample[] = [[0, []], [16, []], [20, [12], true], [24, [12], true], [40, [], true], [44, [], true], [50, []], [66, []], [100, []]]
    expect(buttons({ 'trim.down': '12' }, between).worked).toEqual(['50 trim.down down', '66 trim.down up'])
    // Two notches between two frames 100 ms apart: each read down in turn, an up frame between them.
    const two: Sample[] = [[0, []], [10, [12], true], [30, [], true], [60, [12], true], [80, [], true], [100, []], [116, []], [133, []], [150, []]]
    expect(buttons({ 'trim.down': '12' }, two).worked).toEqual(['100 trim.down down', '116 trim.down up', '133 trim.down down', '150 trim.down up'])
    // A notch the poll saw in a replay, with no frame reading the stick for a second: forgotten, not stepped later.
    const idle: Sample[] = [[0, []], [400, [12], true], [430, [], true], [1000, []], [1016, []]]
    expect(buttons({ 'trim.down': '12' }, idle).worked).toEqual([])
  })

  it('works pitch trim on the thumbwheel in NAV and the antenna under an air-to-air master, a held trim let go as the master changes (#318)', () => {
    const wheel = deviceDefaults(VELOCITYONE).buttons
    const notches: Sample[] = [[0, [12]], [60, []], [200, [13]], [260, []]]
    const trims = ['0 trim.down down', '60 trim.down up', '200 trim.up down', '260 trim.up up']
    expect(buttons(wheel, notches, 'nav').worked).toEqual(trims)
    expect(buttons(wheel, notches, 'ag').worked).toEqual(trims)
    for (const master of ['gun', '9m', '120c'])
      expect(buttons(wheel, notches, master).worked, master).toEqual(['0 antenna.down down', '60 antenna.down up', '200 antenna.up down', '260 antenna.up up'])
    expect(buttons(wheel, [[0, [12]], [100, [12]], [200, []]], 'nav', { 100: 'gun' }).worked).toEqual(['0 trim.down down', '100 trim.down up', '100 antenna.down down', '200 antenna.down up'])
  })

  it("looks at the target on a click of the VelocityOne's 16 and acquires on its hold; steps RWS/TWS on 17's click and undesignates on its hold; steps the bars on 15's press (#318)", () => {
    const stick = deviceDefaults(VELOCITYONE).buttons
    expect(buttons(stick, [[0, [15, 16]], [200, []]], 'gun').worked).toEqual(['200 look.target down', '200 look.target up', '200 radar.mode down', '200 radar.mode up'])
    expect(buttons(stick, [[0, [15, 16]], [460, [15, 16]], [700, []]], 'gun').worked).toEqual(['460 acquire down', '460 radar.undesignate down', '700 acquire up', '700 radar.undesignate up'])
    expect(buttons(stick, [[0, [14]], [100, []]], 'gun').worked).toEqual(['100 radar.bars down', '100 radar.bars up']) // a click now, its hold the radio menu's (#323)
    expect(buttons(stick, [[0, [0, 1, 2, 3]], [100, []]]).worked).toEqual(['0 override down', '0 atc down', '0 chaff down', '0 flares down', '100 override up', '100 atc up', '100 chaff up', '100 flares up']) // labels 1-4 (#328)
  })

  it("trims nose down on the VelocityOne's 16 and nose up on its 17 while held, in an aircraft with nothing to fight with, and works no radar there", () => {
    const stick = deviceDefaults(VELOCITYONE).buttons
    const pressed: Sample[] = [[0, [15]], [200, []], [300, [16]], [900, [16]], [1000, []]]
    for (const master of ['nav', 'gun']) expect(buttons(stick, pressed, master, {}, false).worked, master).toEqual(['0 trim.down down', '200 trim.down up', '300 trim.up down', '1000 trim.up up'])
    expect(buttons(stick, pressed, 'nav').worked).toEqual(['200 look.target down', '200 look.target up', '750 radar.undesignate down', '1000 radar.undesignate up'].map((w) => w.replace('750', '900'))) // one that fights: the radar's alone
    expect(buttons({ ...stick, 'trim.down': '12', 'trim.up': '13' }, pressed, 'nav', {}, false).worked).toContain('200 look.target down') // a button the trim is not on keeps its own
  })

  it("opens the radio menu on a hold of the VelocityOne's 15, moves its selection on the wheel, forward down, and sends on 15's click (#323)", () => {
    const stick = deviceDefaults(VELOCITYONE).buttons
    expect(stick.radio).toBe('14:hold')
    const open: Sample[] = [[0, [14]], [460, [14]], [600, []]]
    expect(buttons(stick, [...open, [700, [12]], [760, []], [800, [13]], [860, []], [900, [14]], [1000, []]], 'gun').worked).toEqual(['460 radio down', '600 radio up', '700 move 1', '800 move -1', '1000 send']) // neither the antenna nor the bars while it is open
    expect(buttons(stick, [...open, [700, [14]], [800, []], [900, [14]], [1000, []], [1100, [12]], [1160, []]], 'nav').worked).toEqual(['460 radio down', '600 radio up', '800 send', '1000 radar.bars down', '1000 radar.bars up', '1100 trim.down down', '1160 trim.down up']) // sent, it is shut: the click and the wheel are theirs again
    expect(buttons(stick, [[0, [12]], [100, [12, 14]], [560, [12, 14]], [580, [12]], [700, [12]], [760, []], [900, [12]], [960, []]], 'nav').worked).toEqual(['0 trim.down down', '560 radio down', '580 trim.down up', '580 radio up', '900 move 1']) // a trim held as it opens comes up, and moves nothing until the next notch
    expect(buttons(stick, [...open, [700, [14]], [1150, [14]], [1300, []]], 'gun').worked).toEqual(['460 radio down', '600 radio up', '1150 radio down', '1300 radio up']) // a second hold shuts it
  })

  it('turns the head on a look button only while the radio menu is shut (#335)', () => {
    const samples: Sample[] = [[0, [5]], [100, []], [200, [6]], [300, []], [400, [5]], [500, []], [600, [6]], [700, []], [800, [5]]]
    const { levels } = buttons({ 'look.left': '5', radio: '6' }, samples)
    expect(levels.map((level) => !!level.looks.left)).toEqual([true, false, false, false, false, false, false, false, true])
  })

  it("looks at the target on a click of the standard gamepad's right stick and acquires on its hold; undesignates on back (#333)", () => {
    const pad = deviceDefaults('Xbox Wireless Controller', 'standard').buttons
    expect(buttons(pad, [[0, [11]], [150, []]], 'gun').worked).toEqual(['150 look.target down', '150 look.target up'])
    expect(buttons(pad, [[0, [11]], [460, [11]], [600, []]], 'gun').worked).toEqual(['460 acquire down', '600 acquire up'])
    expect(buttons(pad, [[0, [8]], [100, []]], 'gun').worked).toEqual(['0 radar.undesignate down', '100 radar.undesignate up'])
  })

  it('steps the zoom once a notch on a button, its bounce ignored as every button\'s (scan_zoom)', () => {
    const zoomed = new Function('pad_slot', 'PAD_CHATTER', 'PAD_PHANTOM', 'samples', `let now=0; const performance={ now:()=>now }, pad_buttons={}, steps=[]; const zoom_step=(d)=>steps.push(now+" "+d);
      ${[lift('PAD_POLL'), lift('pad_switches'), lift('pad_framed'), lift('pad_state'), lift('pad_sample'), lift('pad_frame'), lift('scan_zoom')].join('\n')}
      for(const [at,down] of samples){ now=at; const pad={ buttons:Array.from({ length:24 },(_,i)=>({ pressed:down.includes(i) })) }; pad_frame(pad,at); scan_zoom(pad,{ buttons:{ 'zoom.in':'12', 'zoom.out':'13' } }); }
      return steps;`)(slot, CHATTER, PHANTOM, [[0, [12]], [30, []], [32, [12]], [42, []], [150, [13]], [152, []], [154, [13]], [180, []], [300, [12]], [330, []]]) as string[]
    expect(zoomed).toEqual(['0 1', '150 -1', '300 1'])
  })

  it("replays a carried action's current key, and works the keyless ones on the press (pad_act)", () => {
    const r = new Function('KEYS', `const cfg={ view:"hud", keys:{ acquire:"KeyQ" } }, sent=[], acted=[];
      ${lift('key_of')}
      const target={ dispatchEvent:(e)=>sent.push(e.type+" "+(e.shiftKey?"Shift+":"")+e.code) }, window=target, document=target, stage=target;
      class KeyboardEvent { constructor(type,o){ this.type=type; Object.assign(this,o); } }
      const set_view=(v,s)=>acted.push(v+" "+s), pit_press=(n)=>acted.push(n), trim_reset=()=>acted.push("trim");
      ${lift('pad_act')}
      pad_act("radar.mode",true); pad_act("radar.mode",false); pad_act("acquire",true); pad_act("view",true); pad_act("view",false);
      return { sent:[...new Set(sent)], acted };`)(KEY_DEFAULTS) as { sent: string[]; acted: string[] }
    expect(r.sent).toEqual(['keydown Quote', 'keyup Quote', 'keydown KeyQ']) // the RWS/TWS key, and acquire as the player rebound it
    expect(r.acted).toEqual(['cockpit stick'])
    expect(source).toMatch(/\n\t\t\{ const now=performance\.now\(\); pad_frame\(pad,now\); pad_press\(pad,bind,now\); pad_read=true; \}/) // every frame read_input sees the stick
    expect(source).toMatch(/\n\tif\(cfg\.view==="map"&&running&&!pad_read\)\{ const pad=read_gamepad\(\); if\(pad\)\{ pad_frame\(pad,performance\.now\(\)\); scan_zoom\([^\n]*\n\tpad_read=false;\n/) // and the map's wheel, only where read_input has not read the stick this frame: read twice, a fast roll's two notches would be read as one
    expect(source).toMatch(/setInterval\(\(\)=>\{ if\(!running\) return; const pad=read_gamepad\(\); if\(pad\) pad_sample\(pad,performance\.now\(\)\); \},PAD_POLL\); on_stop\(\(\)=>clearInterval\(poll\)\)/) // and the poll between frames, for the engine's life
  })
})
