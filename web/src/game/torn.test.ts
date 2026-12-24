// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import data from './airframes.json'
import { airframe } from './airframes'
import * as stores from './stores'

// A wing torn off in a fight: its outer half stops being drawn on the jet and
// falls away, and the stores hung on it go with it, unfired. engine.ts cannot
// be imported (WebGL at module scope), so lift cuts its functions out.
const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = engine.indexOf(`\nfunction ${name}(`) + 1
  expect(start, name).toBeGreaterThan(0)
  const rest = engine.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}
const PANELS = /\nconst PANELS=[^\n]*\n/.exec(engine)?.[0] ?? ''

type Jet = {
  group: THREE.Group
  aircraft: string
  loadout: stores.Loadout
  shorn?: Record<string, boolean>
  shed?: Record<string, number>
}
const ELEMENTS = 32
const torn = (...strips: number[]) => {
  const words = new Array<number>(ELEMENTS).fill(0)
  for (const strip of strips) words[strip] = 1
  return words
}
const PORT = [4, 5, 6, 7], STARBOARD = [20, 21, 22, 23]

// jet is an F/A-18C with a Sidewinder on each wingtip, hung on the wing's
// outer half, and one on each outer wing pylon, hung on the jet.
function jet(): { st: Jet; node: (name: string) => THREE.Object3D } {
  const group = new THREE.Group()
  const nodes: Record<string, THREE.Object3D> = {}
  const add = (name: string, parent: THREE.Object3D) => {
    nodes[name] = new THREE.Mesh()
    nodes[name].name = name
    parent.add(nodes[name])
    return nodes[name]
  }
  for (const [side, tip, pylon] of [['left', '9m1', '9m2a'], ['right', '9m9', '9m8a']]) {
    add(tip, add(`wing_${side}`, group))
    add(pylon, group)
  }
  group.userData.exterior = { points: { sheds: { left: 'wing_left', right: 'wing_right' } } }
  const rail = () => ({ fixture: 'rail', stores: ['9m'] })
  const loadout = stores.normalize({ '1': rail(), '2': rail(), '8': rail(), '9': rail() }, 'fa18c')
  const st = { group, aircraft: 'fa18c', loadout, racks: { nodes, parts: {} }, velx: 100, vely: 0, velz: 0 }
  return { st, node: (name) => nodes[name] }
}

function world() {
  const falling: { piece: THREE.Object3D }[] = [], stripped: stores.Loadout[] = [], clock = { now: 100 }
  const run = new Function(
    'THREE', 'falling', 'stripped', 'clock', 'airframe', 'stores_normalize', 'stores_shear', 'stores_entries', 'stores_standard',
    `const STATE={ element:0 }, scene=new THREE.Group(), ownship=null, presenting=true, loadout=()=>({});
     const stores_shed=(st,next)=>{ stripped.push(next); st.loadout=next; };
     ${PANELS}
     ${['separate_debris', 'panel_node', 'panel_gone', 'panel_show', 'panel_fall', 'wings_torn', 'shed_panels'].map(lift).join('\n')}
     ${lift('remote_panels').replace(/glance/g, 'clock.now')}
     return { wings_torn, shed_panels, remote_panels, panel_fall, separate_debris };`
  )(THREE, falling, stripped, clock, airframe, stores.normalize, stores.shear, stores.entries, stores.standard) as {
    wings_torn(st: Jet, words: number[], falls?: boolean, stripped?: boolean): void
    shed_panels(st: Jet, words: number[]): void
    remote_panels(st: Jet, loss: number): void
    panel_fall(st: Jet, panel: { side: string }): void
    separate_debris(st: Jet, names: string[]): void
  }
  const fell = () => falling.map(({ piece }) => {
    const names: string[] = []
    piece.traverse((o) => names.push(o.name))
    return names
  })
  return { ...run, stripped, clock, fell }
}

describe('a wing torn off', () => {
  it('falls away once with the missile on its tip, which leaves the loadout', () => {
    const w = world(), { st, node } = jet()
    for (let step = 0; step < 3; step++) {
      w.wings_torn(st, torn(...PORT))
      w.shed_panels(st, torn(...PORT))
    }
    expect(w.fell()).toEqual([['wing_left', '9m1']]) // the missile falls on its rail, never beside it too
    expect([node('wing_left').visible, node('wing_right').visible]).toEqual([false, true])
    expect(w.stripped).toHaveLength(1)
    expect(stores.rounds(st.loadout, 'fa18c').map(({ name }) => name).sort()).toEqual(['9m2a', '9m8a', '9m9'])
    Object.assign(node('wing_left'), { visible: true, userData: {} }) // the jet's model drawn afresh
    w.wings_torn(st, torn(...PORT))
    w.shed_panels(st, torn(...PORT))
    expect([w.fell().length, node('wing_left').visible]).toEqual([1, false])
    w.wings_torn(st, torn(...PORT, ...STARBOARD))
    expect(w.fell()).toEqual([['wing_left', '9m1'], ['wing_right', '9m9']])
    expect(stores.rounds(st.loadout, 'fa18c').map(({ name }) => name).sort()).toEqual(['9m2a', '9m8a'])
  })

  it('stays on while a strip of its outer half holds', () => {
    const w = world(), { st, node } = jet(), words = torn(0, 1, 2, 3, 4, 5, 6)
    w.wings_torn(st, words)
    w.shed_panels(st, words)
    expect(w.fell()).toEqual([])
    expect(w.stripped).toEqual([])
    expect(node('wing_left').visible).toBe(true)
  })

  it('is back in the next life, and can be torn off again', () => {
    const w = world(), { st, node } = jet(), granted = st.loadout
    w.wings_torn(st, torn(...PORT))
    w.wings_torn(st, torn())
    w.shed_panels(st, torn())
    expect(node('wing_left').visible).toBe(true)
    st.loadout = granted
    w.wings_torn(st, torn(...PORT))
    expect(w.fell()).toHaveLength(2)
    expect(w.stripped).toHaveLength(2)
  })

  it('lets stores its model hangs clear of the wing fall by themselves', () => {
    const w = world(), { st, node } = jet()
    st.group.add(node('9m1'))
    w.wings_torn(st, torn(...PORT))
    expect(w.fell()).toEqual([['wing_left'], ['9m1']])
  })

  it('takes what hangs on a piece that falls once, on that piece', () => {
    const w = world(), { st, node } = jet()
    node('9m2a').add(node('9m8a')) // as a store hangs on its rack
    w.separate_debris(st, ['9m2a', '9m8a'])
    expect(w.fell()).toEqual([['9m2a', '9m8a']])
  })

  it('falls in a replay as it plays but not as its clock is moved, its stores left to the recording', () => {
    for (const [falls, pieces] of [[true, 1], [false, 0]] as const) {
      const w = world(), { st, node } = jet()
      w.wings_torn(st, torn(...PORT), falls, false)
      w.shed_panels(st, torn(...PORT))
      expect(w.fell()).toHaveLength(pieces)
      expect(node('wing_left').visible).toBe(false)
      expect(w.stripped).toEqual([])
    }
    expect(lift('playback_jet')).toContain('wings_torn(st,words,!playback_snap,false); shed_panels(st,words);')
    expect(engine).toContain('\twings_torn(ownship,o,!playback_snap,false); playback_loadout(p);\n')
  })

  it('is acted on every world step, in a match as in single player', () => {
    expect(engine).toContain('\n\twings_torn(ownship,out); shed_panels(ownship,out);') // outside any test for a match
    expect(lift('bandit_wounds')).toContain('wings_torn(bandit,bandit_words); shed_panels(bandit,bandit_words);')
  })
})

// Another player's: the server says it is torn as it happens, and each pose
// after carries it, but poses are drawn a little late.
describe("another player's wing", () => {
  it('is gone from the word of it, through the poses still to say so, and as long as they do', () => {
    const w = world(), { st, node } = jet(), wing = node('wing_left')
    const drawn = (loss: number) => {
      w.remote_panels(st, loss)
      return wing.visible
    }
    expect(drawn(0)).toBe(true)
    st.shed = { left: w.clock.now }
    w.panel_fall(st, { side: 'left' })
    expect(w.fell()).toEqual([['wing_left', '9m1']])
    w.separate_debris(st, ['9m1', '9m2a']) // the roster drops what the wing took: it has fallen already; the pylon's round has not
    expect(w.fell()).toEqual([['wing_left', '9m1'], ['9m2a']])
    w.clock.now += 0.3
    expect(drawn(0)).toBe(false)
    w.clock.now += 2
    expect(drawn(1)).toBe(false)
    expect(st.shorn).toEqual({ left: true, right: false })
    expect(drawn(0)).toBe(true) // a new life's
    expect([drawn(1 << 4), node('wing_right').visible]).toEqual([true, false]) // the starboard wing is the fifth surface
    expect(w.fell()).toHaveLength(2)
  })

  it('falls once, on the server’s word of that jet’s wing', () => {
    const heard = (events: object[], shorn?: object) => {
      const st = { aircraft: 'fa18c', shorn }, fell: string[] = []
      new Function('events', 'st', 'fell', 'airframe', `const net={ slot:2 }, remotes=new Map([[7,st]]), glance=50, panel_fall=(jet,panel)=>fell.push(panel.side);
        ${PANELS}
        ${lift('net_event')}
        for(const e of events) net_event(e);`)(events, st, fell, airframe)
      return { fell, st }
    }
    const shed = { kind: 'shed', slot: 7, engine: -1, surface: 4 }
    expect(heard([shed, shed])).toEqual({ fell: ['right'], st: { aircraft: 'fa18c', shorn: { right: true }, shed: { right: 50 } } })
    expect(heard([shed], { right: true }).fell).toEqual([]) // the poses told of it first
    expect(heard([{ ...shed, surface: 2 }, { ...shed, slot: 2 }, { ...shed, slot: 5 }]).fell).toEqual([]) // a tail, the pilot's own, one not drawn
    expect(engine).toContain('\t\tremote_panels(st,pose.loss||0);\n')
  })
})

// The parts a model hangs on what it sheds are those of the stations the
// server takes with the wing, or a missile would be drawn on a wing it is no
// longer on, or left in the air where the wing was.
describe('the stations a wing takes with it', () => {
  type Places = { sheds?: Record<string, string>; hardpoints?: Record<string, { parts?: string[]; rounds?: object }> }
  const names = Object.keys((data as unknown as { aircraft: object }).aircraft)
  const files = names.flatMap((kind) => [kind, `${kind}-new`].map((file) => [kind, file] as const)).filter(([, file]) => existsSync(fileURLToPath(new URL(`../assets/${file}.glb`, import.meta.url))) && existsSync(fileURLToPath(new URL(`../assets/${file}.json`, import.meta.url))))
  const shed = files.map(([kind, file]) => [kind, file, (JSON.parse(readFileSync(fileURLToPath(new URL(`../assets/${file}.json`, import.meta.url)), 'utf8')) as { points?: Places }).points ?? {}] as const).filter(([, , points]) => points.sheds)
  it('covers the F/A-18C', () => expect(shed.map(([, file]) => file)).toContain('fa18c'))
  it.each(shed)('%s: are those drawn on it (%s)', (kind, file, points) => {
    const b = readFileSync(fileURLToPath(new URL(`../assets/${file}.glb`, import.meta.url)))
    const { nodes } = JSON.parse(b.subarray(20, 20 + b.readUInt32LE(12)).toString('utf8')) as { nodes: { name?: string; children?: number[] }[] }
    for (const [side, stations] of [['left', airframe(kind).breaks?.left?.stations], ['right', airframe(kind).breaks?.right?.stations]] as const) {
      const on = new Set<string>(), root = nodes.findIndex((n) => n.name === points.sheds?.[side])
      expect(root, `${side}: ${points.sheds?.[side]}`).toBeGreaterThanOrEqual(0)
      const walk = (i: number) => {
        on.add(nodes[i].name ?? '')
        nodes[i].children?.forEach(walk)
      }
      walk(root)
      const hung = Object.entries(points.hardpoints ?? {}).filter(([, h]) => [...(h.parts ?? []), ...Object.keys(h.rounds ?? {})].some((part) => on.has(part))).map(([station]) => Number(station))
      expect(hung.sort((a, b) => a - b), side).toEqual([...(stations ?? [])].sort((a, b) => a - b))
    }
  })
})
