// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { readFileSync } from 'node:fs'
import * as THREE from 'three'
import { describe, expect, it, vi } from 'vitest'

vi.mock('@mochi/web', () => ({ createAppClient: () => ({}), getErrorMessage: (_error: unknown, fallback: string) => fallback }))
vi.mock('./preload', () => ({ asset: async () => new Uint8Array() }))
vi.mock('../assets/flight.wasm?url', () => ({ default: 'flight.wasm' }))
vi.mock('../assets/wasm_exec.js?url', () => ({ default: 'wasm_exec.js' }))

import { acmi, channels, type Recorded, type Sample } from './acmi'
import { airframe } from './airframes'
import { drift, ripped, slung } from './deployment'
import { SIZE, STATE } from './flight'
import { ditch, hung } from './parachute'
import { parse, scene } from './playback'
import { amplitudes } from './spectrum'
import { floating, type Water } from './waves'

const { Net } = await import('./net')

// The game's half of an aircraft's own parachute: how long ago each was pulled,
// from the flight core, a pose or a recording, and what a recording keeps of it.
// engine.ts cannot be imported, so its functions are cut from its source.
const source = readFileSync(new URL('./engine.ts', import.meta.url), 'utf8')
const lift = (name: string) => {
  const found = new RegExp(`^(?:function|const) ${name}\\b.*\\n(?:\\t.*\\n)*`, 'm').exec(source)?.[0]
  expect(found, `${name} in engine.ts`).toBeTruthy()
  return found!
}

function pulled(seconds: number, torn = 0) {
  const words = new Float64Array(SIZE)
  words[STATE.engine + 4] = seconds
  words[STATE.engine + 5] = torn
  return words
}

interface Flown { aircraft?: string; group?: unknown; pulled?: number; packed?: boolean; slung?: unknown; alighted?: boolean; speed?: number; pos?: object; fate?: string; canopy?: unknown; [key: string]: unknown }
function game(o: { water?: (time: number) => Water; share?: number; own?: string; words?: Float64Array | null; bandit?: Float64Array | null; time?: number; match?: boolean; replay?: boolean; lost?: boolean; ground?: number; speed?: number }) {
  const drawn: { seconds: number; torn: number; trail: number[]; rest: { seconds: number; height: number } | null }[] = []
  const made = new Function('o', 'THREE', 'airframe', 'hung', 'ditch', 'ripped', 'drift', 'STATE', 'drawn', `
    const ownship={ fate:"" }, bandit={ aircraft:"sr22" }, last_out=o.words??null, bandit_words=o.bandit??null, sim_time=o.time??0, MULTIPLAYER=!!o.match, playback=o.replay?{}:null, playback_absent=false;
    const jet_named=st=>st===ownship?o.own??"sr22":st.aircraft||"fa18c", lost=()=>!!o.lost, flight_wind=()=>({ x:0, y:0, z:0 }), airflow=()=>({ speed:o.speed??8 });
    const ground_height=()=>o.ground??-1e9, theatre={ frame:{ sea:()=>({ point:{ y:0 } }) } }, SHELTER=0.12, world_up=new THREE.Vector3(0,1,0), sea_calm=()=>o.share??0, ocean_mat={ uniforms:{ u_time:{ value:0 } } }, homeward=p=>({ ...p }), chart_point=homeward, earth_vector=(r,v)=>v, earth_attitude=(r,q)=>q.clone(), waves={ floating:()=>o.water??(()=>({ east:0, height:0, south:0, leans:[0,0] })) }, AIRCRAFT_MODELS={ sr22:{ parachute:{ layout:{}, fixing:{} } } };
    const parachute_hang=(c,layout,held,fixing,seconds,torn,trail,rest)=>drawn.push({ seconds, torn, trail:trail.toArray(), rest:rest&&{ seconds:rest.seconds, height:rest.height } });
    ${['_slung', 'parachute_state', 'parachute_down', 'AFLOAT', '_float', 'parachute_float', 'parachute_update', '_parachute_up'].map(lift).join('')}
    const seen=(st,pose)=>{ ${/if\(pose\.parachute\) st\.pulled.*$/m.exec(source)?.[0].replace(/\/\/.*/, '')} };
    return { ownship, bandit, AFLOAT, sea:time=>{ ocean_mat.uniforms.u_time.value=time; }, parachute_state, parachute_down, parachute_update, seen };`)(o, THREE, airframe, hung, ditch, ripped, drift, STATE, drawn) as {
    ownship: Flown; bandit: Flown
    AFLOAT: { stands: number; nose: number; reach: number; settles: number }
    sea(time: number): void
    parachute_state(st: Flown): { seconds: number; torn: number } | null
    parachute_down(st: Flown): boolean
    parachute_update(st: Flown, dt: number): void
    seen(st: Flown, pose: { parachute: boolean }): void
  }
  return { ...made, drawn }
}
const hanging = (over: Flown = {}): Flown => {
  const group = Object.assign(new THREE.Group(), { userData: { canopy: { visible: true } } })
  return { aircraft: 'sr22', group, pos: group.position, fwd: new THREE.Vector3(1, 0, 0), speed: 0, velx: 0, vely: -8, velz: 0, ...over }
}

describe('how long ago a parachute was pulled', () => {
  it('is the flight core’s word for the aircraft it flies', () => {
    const own = game({ words: pulled(12, 0.25) })
    expect(own.parachute_state(own.ownship)).toEqual({ seconds: 12, torn: 0.25 })
    const other = game({ bandit: pulled(3) })
    expect(other.parachute_state(other.bandit)).toEqual({ seconds: 3, torn: 0 })
    expect(game({ words: null }).parachute_state(game({}).ownship)).toBeNull()
  })

  it('is nothing on an aircraft that carries none, whatever its words hold', () => {
    const own = game({ own: 'fa18c', words: pulled(12) })
    expect(own.parachute_state(own.ownship)).toBeNull()
  })

  it('counts from when another player’s pose first shows it', () => {
    const st: Flown = { aircraft: 'sr22' }
    game({ match: true, time: 100 }).seen(st, { parachute: false })
    expect(game({ match: true, time: 100 }).parachute_state(st)).toBeNull()
    for (const time of [101, 102, 103]) game({ match: true, time }).seen(st, { parachute: true })
    expect(game({ match: true, time: 104.5 }).parachute_state(st)).toEqual({ seconds: 3.5, torn: 0 })
    game({ match: true, time: 200 }).seen(st, { parachute: false }) // his next life
    expect(game({ match: true, time: 200 }).parachute_state(st)).toBeNull()
  })

  it('has it full already on a player first met under it', () => {
    const st: Flown = { aircraft: 'sr22' }
    game({ match: true, time: 5 }).seen(st, { parachute: true })
    expect(game({ match: true, time: 5 }).parachute_state(st)!.seconds).toBeGreaterThan(airframe('sr22').parachute!.full)
  })

  it('takes one falling fast under a full one for torn', () => {
    const st: Flown = { aircraft: 'sr22', pulled: 0 }
    expect(game({ match: true, time: 60, speed: 20 }).parachute_state(st)!.torn).toBeCloseTo(0.75, 6)
  })
})

describe('an aircraft under its parachute, drawn', () => {
  it('hides it until it is pulled', () => {
    const st = hanging(), g = game({ match: true })
    g.parachute_update(st, 0.02)
    expect(g.drawn).toEqual([])
    expect((st.group as THREE.Group).userData.canopy.visible).toBe(false)
  })

  it('carries it up as the aircraft comes down, and out behind as it flies', () => {
    const down = game({ match: true, time: 60 })
    down.parachute_update(hanging({ pulled: 0 }), 0.02)
    expect(down.drawn[0].trail.map((v) => +v.toFixed(6) + 0)).toEqual([0, 1, 0])
    const flying = game({ match: true, time: 1 })
    flying.parachute_update(hanging({ pulled: 0, velx: 60, vely: 0 }), 0.02)
    expect(flying.drawn[0].trail.map((v) => +v.toFixed(6) + 0)).toEqual([-1, 0, 0])
    expect(flying.drawn[0].rest).toBeNull()
  })

  it('lays it down once the aircraft stands, by the clock since', () => {
    const st = hanging({ alighted: true, slung: { seconds: 60, torn: 0 } }), g = game({ match: true, time: 60, ground: 2 })
    ;(st.pos as THREE.Vector3).y = 3
    for (let i = 0; i < 4; i++) g.parachute_update(st, 0.5)
    expect(g.drawn.map((one) => one.rest!.seconds)).toEqual([0.5, 1, 1.5, 2])
    expect(g.drawn[3].rest!.height).toBeCloseTo(1, 9)
  })

  it('lets one down on the sea fall on into the water, go under and come up to float, its wings level', () => {
    const st = hanging({ alighted: true, slung: { seconds: 60, torn: 0 } }), g = game({ match: true, time: 60 })
    ;(st.pos as THREE.Vector3).y = 3
    const group = st.group as THREE.Group, was = new THREE.Euler(0, 2, 0.4, 'YZX')
    group.quaternion.setFromEuler(was)
    group.quaternion.multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), 0.5)) // nose up and banked
    const heading = new THREE.Vector3(1, 0, 0).applyQuaternion(group.quaternion)
    let last = 3, lowest = 3, wet = 0
    for (let i = 0; i < 400; i++) {
      const before = group.quaternion.clone()
      g.parachute_update(st, 0.02)
      const y = (st.pos as THREE.Vector3).y
      expect(Math.abs(last - y)).toBeLessThan(0.02 * 8.5) // no faster than it came down
      expect(before.angleTo(group.quaternion)).toBeLessThan(0.01)
      if (!wet && y < 0.5) wet = i * 0.02
      lowest = Math.min(lowest, y)
      last = y
    }
    expect(wet).toBeLessThan(0.35) // it hangs in no air
    expect(lowest).toBeLessThan(-0.2)
    expect(lowest).toBeGreaterThan(-0.7) // its cabin stays over the water
    expect(last).toBeCloseTo(g.AFLOAT.stands, 9)
    const nose = new THREE.Vector3(1, 0, 0).applyQuaternion(group.quaternion), wing = new THREE.Vector3(0, 0, 1).applyQuaternion(group.quaternion)
    expect(wing.y).toBeCloseTo(0, 9) // its wings level
    expect(Math.asin(nose.y)).toBeCloseTo(g.AFLOAT.nose, 9)
    expect(Math.atan2(nose.z, nose.x)).toBeCloseTo(Math.atan2(heading.z, heading.x), 9) // and heading as it did
  })

  it('rides the waves once it floats: up and down, to and fro and leaning with the water, less in the lagoon', () => {
    const water = floating(amplitudes({ speed: 12.9, direction: 0.29, fetch: 200000 }, 1, 128), 128, 30, -70, 3)
    for (const calm of [0, 1]) {
      const st = hanging({ alighted: true, slung: { seconds: 60, torn: 0 } }), g = game({ match: true, time: 60, water, share: calm }), group = st.group as THREE.Group, at = st.pos as THREE.Vector3, share = calm ? 0.12 : 1
      at.set(30, 1, -70)
      let steepest = 0
      for (let time = 0; time < 60; time += 0.05) {
        g.sea(time)
        g.parachute_update(st, 0.05)
        if (time < 8) continue // down, level and at rest on it
        const { east, height, south, leans } = water(time), up = new THREE.Vector3(-share * leans[0], 1, -share * leans[1]).normalize(), nose = new THREE.Vector3(1, 0, 0).applyQuaternion(group.quaternion), wing = new THREE.Vector3(0, 0, 1).applyQuaternion(group.quaternion)
        expect(at.x).toBeCloseTo(30 + share * east, 9)
        expect(at.y).toBeCloseTo(share * height + g.AFLOAT.stands, 9)
        expect(at.z).toBeCloseTo(-70 + share * south, 9)
        expect(wing.dot(up)).toBeCloseTo(0, 9) // the wings lie on the water
        expect(Math.asin(nose.dot(up))).toBeCloseTo(g.AFLOAT.nose, 9)
        expect(g.drawn[g.drawn.length - 1].rest!.height).toBeCloseTo(g.AFLOAT.stands, 9)
        steepest = Math.max(steepest, Math.acos(up.y))
      }
      if (calm) expect(steepest).toBeLessThan(0.04)
      else expect(steepest).toBeGreaterThan(0.08)
    }
  })

  it('holds his own where it came down once his life has ended there', () => {
    const g = game({ words: pulled(60), lost: true })
    expect(g.parachute_down(g.ownship)).toBe(false)
    g.ownship.fate = 'parachute'
    expect(g.parachute_down(g.ownship)).toBe(true)
    expect(source).toContain('function own_park(){ if(!lost()&&!playback_absent||ownship.fate==="parachute") return;')
  })

  it('leaves another’s standing when the server says he came down by it', () => {
    expect(source).toMatch(/if\(down\) alight\(st\);\n\t+st\.group\.visible=false; st\.downed=true;/)
  })
})

describe('a pose', () => {
  it('gives the wire his hook holds and his parachute apart', () => {
    const net = new Net({} as WebTransport, {}), poses = net as unknown as { slot: number; handle(m: Record<string, unknown>): void }
    poses.slot = 0
    const blob = new Uint8Array(4 * 40)
    ;[0, 3, 0x80, 0x7b].forEach((last, i) => {
      blob[i * 40] = i + 1
      blob[i * 40 + 21] = 127
      blob[i * 40 + 26] = 17
      blob[i * 40 + 39] = last
    })
    poses.handle({ kind: 'poses', blob, tick: 60 })
    expect([1, 2, 3, 4].map((slot) => [net.remote(slot)!.wire, net.remote(slot)!.parachute])).toEqual([[0, false], [3, false], [0, true], [3, false]])
  })
})

describe('a recording', () => {
  const jet = (data: Recorded['data']): Recorded => ({ data, id: 1, x: 0, y: 500, z: 0, roll: 0, pitch: 0, yaw: 90, name: 'SR22', label: 'Viper', colour: 'Blue', kind: 'Air+FixedWing' })
  const at = (samples: Sample[], time: number) => scene(parse(acmi(samples, new Date(0), 'Mochi Air: flight')), time)[0].properties

  it('keeps the seconds since the pull and what has torn, blended between samples', () => {
    const samples = [0, 1, 2].map((time) => ({ time, objects: [jet({ parachute: { seconds: 4 + time, torn: time / 4 } })] }))
    expect(slung(at(samples, 1).Parachute)).toEqual({ seconds: 5, torn: 0.25 })
    expect(slung(at(samples, 1.5).Parachute)!.seconds).toBeCloseTo(5.5, 6)
    expect(slung(at(samples, 1.5).Parachute)!.torn).toBeCloseTo(0.375, 6)
  })

  it('has the next life’s packed, and says nothing of one never pulled', () => {
    const samples = [{ seconds: 60, torn: 0 }, null, null].map((parachute, time) => ({ time, objects: [jet({ parachute })] }))
    expect(slung(at(samples, 0).Parachute)).toEqual({ seconds: 60, torn: 0 })
    expect(slung(at(samples, 1).Parachute)).toBeNull()
    expect(slung(at(samples, 2).Parachute)).toBeNull()
    expect(at([{ time: 0, objects: [jet({})] }, { time: 1, objects: [jet({})] }], 0).Parachute).toBeUndefined()
  })

  it('takes another player’s as it is told it, and holds no reference to it', () => {
    const told = { seconds: 9, torn: 0 }, kept = channels({ parachute: told }).parachute
    told.seconds = 10
    expect(kept).toEqual({ seconds: 9, torn: 0 })
    expect(channels({}).parachute).toBeUndefined()
  })

  it('gives the propeller and the parachute back to the words the drawing reads', () => {
    const block = /\t\{ const s=slung\(p\.Parachute\);[\s\S]*?\n(?=\to\[STATE\.engine_harm\])/.exec(source)?.[0]
    expect(block).toBeTruthy()
    const read = (p: Record<string, string>) => {
      const o = new Float64Array(SIZE)
      new Function('o', 'p', 'slung', 'STATE', block!)(o, p, slung, STATE)
      return o
    }
    const o = read(at([{ time: 0, objects: [jet({ parachute: { seconds: 7, torn: 0.5 }, propeller: [0.9, 0.7, 0.4] })] }, { time: 1, objects: [jet({ parachute: { seconds: 8, torn: 0.5 }, propeller: [0.9, 0.7, 0.4] })] }], 0))
    expect(hung(o)).toEqual({ seconds: 7, torn: 0.5 })
    expect([o[STATE.engine], o[STATE.engine + 1], o[STATE.rundown]]).toEqual([0.9, 0.7, 0.4])
    expect(read({}).every((word) => word === 0)).toBe(true) // an older recording, or a jet's
  })
})

describe('an engine without an afterburner', () => {
  const levers = (kind: string) =>
    new Function('THREE', 'airframe', `const ownship={ throttle:0, burner:0 }, own_aircraft=()=>"${kind}", locked_out=()=>false; ${lift('throttle_dry')}${lift('throttle_lever')}${lift('throttle_travel')} return { ownship, throttle_lever, throttle_travel };`)(THREE, airframe) as {
      ownship: { throttle: number; burner: number }; throttle_lever(power: number): void; throttle_travel(): number
    }

  it('has the lever’s whole travel for its power', () => {
    const cirrus = levers('sr22')
    for (const power of [0, 0.3, 0.75, 0.9, 1]) {
      cirrus.throttle_lever(power)
      expect([cirrus.ownship.throttle, cirrus.ownship.burner, cirrus.throttle_travel()]).toEqual([power, 0, power])
    }
  })

  it('leaves a jet’s as it was', () => {
    const hornet = levers('fa18c')
    hornet.throttle_lever(0.75)
    expect([hornet.ownship.throttle, hornet.ownship.burner, hornet.throttle_travel()]).toEqual([1, 0, 0.75])
    hornet.throttle_lever(0.875)
    expect([hornet.ownship.throttle, hornet.ownship.burner, hornet.throttle_travel()]).toEqual([1, 0.5, 0.875])
  })
})
