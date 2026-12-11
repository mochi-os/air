// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import ts from 'typescript'
import { describe, expect, it } from 'vitest'
import { fit, fly, press as work, release, step, type Points } from './cockpit'
import { KEY_DEFAULTS } from './keys'

// The LAUNCH BAR switch (NATOPS 2.10.4, #127), EXTEND or RETRACT. Extended with
// weight on the wheels the bar rides on the deck and the crew can hook it over a
// shuttle; retracted, the flight core refuses the hook-up (flight/events.go).
// The shuttle holds the bar down through the stroke and its springs raise it as
// the jet flies off, whatever the switch says; the green L BAR follows the
// switch. engine.ts cannot be imported (WebGL at module scope).
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const bridge = readFileSync(fileURLToPath(new URL('./flight.ts', import.meta.url)), 'utf8')
const wire = readFileSync(fileURLToPath(new URL('./net.ts', import.meta.url)), 'utf8')
const writer = readFileSync(fileURLToPath(new URL('./acmi.ts', import.meta.url)), 'utf8')
const settings = readFileSync(fileURLToPath(new URL('../components/SettingsDialog.tsx', import.meta.url)), 'utf8')
const canvas = readFileSync(fileURLToPath(new URL('../components/GameCanvas.tsx', import.meta.url)), 'utf8')
const pressfn = /\nfunction pit_press\(action,direction\)\{ const d=[\s\S]*?\n\t\} \}\n/.exec(source)?.[0] ?? ''
const points = JSON.parse(readFileSync(fileURLToPath(new URL('../assets/fa18c-cockpit.json', import.meta.url)), 'utf8')) as Points
function lift(name: string): string {
  const start = source.indexOf(`\nfunction ${name}(`)
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  const end = /\n(?=\S)/.exec(source.slice(start + 1))
  return source.slice(start, end ? start + 1 + end.index + 1 : undefined)
}

// The detailed cockpit (#308) as the engine works it: cockpit.ts fits the points file's joints, each a node under its
// parent at rest, and engine.ts's pit_wiring, pit_new_click and pit_new_wire, their types stripped, tie the switch to
// the game, run in a scope that hands every name they reach the test's state or a stand-in answering everything.
const loose: unknown = new Proxy(function () {}, { get: (_t, k) => (k === Symbol.toPrimitive ? () => 0 : loose), apply: () => loose })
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
  const text = ts.transpileModule(['pit_wiring', 'pit_new_wire', 'pit_new_spring', 'pit_answering', 'pit_new_click', 'pit_press'].map(lift).join(''), { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText
  Object.assign(scope, { pit_wires: null, pit_answers: new WeakMap(), pit_wire_lists: new WeakMap(), pit_work: work, pit_let: release, pit_step: step, setTimeout: (fn: () => void) => fn() })
  const world = new Proxy(scope as Record<string | symbol, unknown>, {
    has: (t, k) => k in t || !(k in globalThis),
    get: (t, k) => (k in t ? t[k] : k === Symbol.unscopables ? undefined : loose),
    set: (t, k, v) => { t[k] = v; return true },
  })
  const engine = new Function('world', `with(world){ ${text}\n return { pit_new_click, pit_new_wire }; }`)(world)
  const ring = (name: string) => ({ name, x: 0, y: 0, radius: 1, depth: 1, world: new THREE.Vector3() })
  return {
    f,
    click: (name: string, d: number) => engine.pit_new_click(f, ring(name), d) as boolean,
    frame: () => { fly(f, engine.pit_new_wire(f, {})); return f }, // as pit_new_light flies the cockpit each frame
  }
}

describe('the launch bar switch', () => {
  it('is clicked from RETRACT to EXTEND and back, either button throwing it, and its key toggles it', () => {
    const scope: Record<string, unknown> = { bar_switch: 'retract' }
    const pit = cockpit(scope)
    const thrown = [1, 1, -1, 0].map((d) => { pit.click('launch_bar_switch', d); return scope.bar_switch })
    expect(thrown).toEqual(['extend', 'retract', 'extend', 'extend']) // two positions: either button throws it; the middle button pulls nothing
    expect(points.joints.launch_bar_switch.positions).toBe(2)
    expect(pressfn).not.toBe('')
    const key = (at: string) => new Function('at', `let bar_switch=at; ${pressfn} pit_press("launch.bar",0); return bar_switch;`)(at) as string
    expect([key('extend'), key('retract')]).toEqual(['retract', 'extend'])
    expect(source).toMatch(/\n\t\tif\(ch===key_of\("launch\.bar"\)\) pit_press\("launch\.bar",0\);/)
  })

  it('lowers the bar from the switch with weight on the wheels, holds it down through the stroke, and lets it up in the air', () => {
    const line = /\n\tif\(st===ownship\) st\.barTarget=[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(line).not.toBe('')
    const target = (at: string, squish: number, launching: boolean) =>
      new Function('at', 'squish', 'launching', `const bar_switch=at, st={ squish, launching }, ownship=st; ${line} return st.barTarget;`)(at, squish, launching) as number
    expect(target('extend', 1, false)).toBe(1) // on the deck
    expect(target('retract', 1, false)).toBe(0)
    expect(target('retract', 0, true)).toBe(1) // the shuttle holds it through the stroke
    expect(target('extend', 0, false)).toBe(0) // the springs raise it off the bow, the switch left at EXTEND
  })

  it('lights the green L BAR and throws the lever from the switch, not the bar', () => {
    const line = /\n\tlit\.launch_bar_advisory=bar_switch==="extend";[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(line).not.toBe('')
    const lit = (at: string) => new Function('at', `const lit={}, bar_switch=at; ${line} return lit.launch_bar_advisory;`)(at) as boolean
    expect([lit('extend'), lit('retract')]).toEqual([true, false])
    expect(points.cockpit.lamps!.launch_bar_advisory.colour).toBe('green')
    const joint = points.joints.launch_bar_switch, axis = new THREE.Vector3().fromArray(joint.axis!).normalize()
    for (const [at, bar, position] of [['extend', 0, 1], ['retract', 1, 0]] as [string, number, number][]) {
      const f = cockpit({ bar_switch: at, ownship: { barTarget: bar, bar, squish: 1 } }).frame()
      expect(f.values[joint.drive!], at).toBe(position)
      const lever = f.nodes.get('launch_bar_switch')!.quaternion, thrown = new THREE.Quaternion().setFromAxisAngle(axis, joint.keys![position][1])
      expect(lever.angleTo(thrown), at).toBeCloseTo(0, 6) // EXTEND 20 degrees down, RETRACT 20 up
    }
  })

  it('reaches the flight core as retract, flag bit 65536, in both samples', () => {
    expect(source).toMatch(/\n\t\tlaunch:launch_flag, retract:bar_switch==="retract", override:/)
    expect(source).toMatch(/override:c\?c\.override:false, retract:bar_switch==="retract"&&!!ownship\.grounded, unlocked:fold_handle!=="lock", dump:/) // on the wheels alone, where the crew could hook up: the airborne datagrams, the full ones, carry none of it
    expect(bridge).toMatch(/\n {2}retract: boolean/)
    expect(bridge).toMatch(/\n {4}\(controls\.retract \? 65536 : 0\) \|\n/)
    expect(wire).toMatch(/\n {2}retract: boolean/)
  })

  it('starts down on a catapult start and up on every other', () => {
    const line = /\n\tbar_switch=st==="carrier"[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(line).not.toBe('')
    const start = (st: string) => new Function('st', `let bar_switch=null; ${line} return bar_switch;`)(st) as string
    expect(start('carrier')).toBe('extend')
    for (const st of ['runway', 'case1', 'case2', 'case3', 'joust', 'free']) expect(start(st), st).toBe('retract')
  })

  it('asks for the bar on a catapult spot with it up, and takes the line down once it is down or the jet leaves the spot', () => {
    const lines = /\n\tif\(\(ownship\.squish\?\?0\)>0\.5&&!ownship\.launching&&bar_switch==="retract"&&on_cat_spot\(\)>=0\) hint\(HINT\.bar\);\n\telse \{ hint_retire\(HINT\.bar\); delete hinted\[HINT\.bar\]; \}\n/.exec(source)?.[0] ?? ''
    expect(lines).not.toBe('')
    // frames: the switch, the cat spot (-1 for none), and whether the jet is on its wheels; returns what the slot shows after each
    const watch = (frames: [string, number, number][]) => new Function('frames', `const HINT={ bar:"BAR" }, hinted={}, ownship={ launching:false, squish:1 };
      let bar_switch="retract", spot=-1, shown=null;
      const on_cat_spot=()=>spot, hint=(key)=>{ if(hinted[key]) return; hinted[key]=1; shown=key; }, hint_retire=(...keys)=>{ if(keys.includes(shown)) shown=null; };
      return frames.map(([at,cat,squish])=>{ bar_switch=at; spot=cat; ownship.squish=squish; ${lines} return shown; });`)(frames) as (string | null)[]
    expect(watch([['retract', -1, 1], ['retract', 0, 1], ['retract', 0, 1], ['extend', 0, 1]])).toEqual([null, 'BAR', 'BAR', null])
    expect(watch([['retract', 0, 1], ['retract', -1, 1], ['retract', 1, 1]])).toEqual(['BAR', null, 'BAR']) // re-armed for the next catapult
    expect(watch([['retract', 0, 0]])).toEqual([null]) // a jet in the air over a catapult is not on it
    expect(source).toMatch(/\tbar:"On catapult: extend launch bar to hook up",/)
    expect(source).toMatch(/const WAITING=new Set\(\[[^\]]*\bHINT\.bar,/) // it waits on the pilot, not the read
    expect(canvas).toMatch(/'On catapult: extend launch bar to hook up': msg`On catapult: extend launch bar to hook up`,/)
  })

  it('is recorded, and a replay lowers the bar from it before the shot', () => {
    expect(source).toMatch(/lights:!!ownship\.lights, bar:bar_switch==="extend", canopy:/)
    expect(writer).toMatch(/\['Bar', flag\(d\.bar\)\],/)
    const line = /\n\tconst bar=n\("Bar",-1\);[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(line).not.toBe('')
    const replay = (channels: Record<string, number>, at: string) =>
      new Function('channels', 'at', `let bar_switch=at; const n=(k,d)=>k in channels?channels[k]:d; ${line} return bar_switch;`)(channels, at) as string
    expect(replay({ Bar: 1 }, 'retract')).toBe('extend')
    expect(replay({ Bar: 0 }, 'extend')).toBe('retract')
    expect(replay({}, 'extend')).toBe('extend') // a recording from before the channel keeps the start's
  })

  it('is bound to Shift+Enter, a chord on the launch key, and offered in the Keys and Buttons tabs', () => {
    expect(KEY_DEFAULTS['launch.bar']).toBe('Shift+Enter')
    expect(KEY_DEFAULTS.launch).toBe('Enter')
    expect(settings).toMatch(/\{ id: 'launch\.bar', label: msg`Launch bar`, group: 'landing' \},/)
    expect(settings).toMatch(/\n {2}'launch',\n {2}'launch\.bar',\n/)
  })
})
