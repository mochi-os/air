// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { type Cell, copies, laid, type Lidded, named } from './lids'
import { type Any, read } from './ship'

// A lid 1.3 m long, reaching aft of its hinge, and what is drawn of it: its hinge, its
// top's middle and the middle of its free edge
const middle: [number, number, number] = [-0.65, 0, 0]
const cell = (more: Partial<Cell> = {}): Cell => ({
  group: 'cells_forward',
  number: 1,
  pattern: 'strike',
  position: [50, 9, -3],
  hinge: 0,
  open: 90,
  ...more,
})
const at = (lid: Cell, point: [number, number, number], share = 0) =>
  new THREE.Vector3(...point)
    .applyMatrix4(new THREE.Matrix4().fromArray(laid(lid, middle, share)!))
    .toArray()
const near = (found: number[], wanted: number[]) =>
  found.forEach((v, k) => expect(v).toBeCloseTo(wanted[k], 6))

describe('laid', () => {
  it("puts a closed lid's top where the file has it, its hinge on the bearing given, positive to port", () => {
    for (const [hinge, x, z] of [
      [0, 1, 0],
      [180, -1, 0],
      [90, 0, -1],
      [-90, 0, 1],
    ]) {
      near(at(cell({ hinge }), middle), [50, 9, -3])
      near(at(cell({ hinge }), [0, 0, 0]), [50 + 0.65 * x, 9, -3 + 0.65 * z])
    }
  })

  it('swings it up about its hinge, which stays where it is', () => {
    for (const hinge of [0, 180, 90, -90]) {
      const lid = cell({ hinge })
      for (const share of [0.3, 1])
        near(at(lid, [0, 0, 0], share), at(lid, [0, 0, 0]))
      expect(at(lid, [-1.3, 0, 0], 0.5)[1]).toBeCloseTo(
        9 + 1.3 * Math.SQRT1_2,
        6
      )
      expect(at(lid, [-1.3, 0, 0], 1)[1]).toBeCloseTo(9 + 1.3, 6)
      expect(at(lid, [-1.3, 0, 0], 7)).toEqual(at(lid, [-1.3, 0, 0], 1))
    }
  })

  it('leans a lid with its cell, about the top of it', () => {
    const lean = (7 * Math.PI) / 180
    const lid = cell({
      hinge: 90,
      direction: [0, 2 * Math.cos(lean), -2 * Math.sin(lean)],
    })
    near(at(lid, middle), [50, 9, -3])
    const up = new THREE.Vector3(...at(lid, [-0.65, 1, 0])).sub(
      new THREE.Vector3(50, 9, -3)
    )
    near(up.toArray(), [0, Math.cos(lean), -Math.sin(lean)])
    const turn = new THREE.Matrix4().fromArray(laid(lid, middle, 0.4)!)
    expect(turn.determinant()).toBeCloseTo(1, 9)
  })

  it('takes a cover without a hinge away once it is fired', () => {
    const cover = cell({ hinge: null, open: null })
    near(at(cover, middle), [50, 9, -3])
    expect(laid(cover, middle, 1)).toBeNull()
  })
})

const ship: Lidded = {
  cells: [
    cell(),
    cell({ number: 2, position: [48, 9, -3], hinge: 180 }),
    cell({ group: 'cells_aft', pattern: 'cover', hinge: null, open: null }),
  ],
  vents: [cell({ pattern: 'hatch', position: [49, 9, -2] })],
  lids: {
    strike: { node: 'cell_lid_strike', middle },
    cover: { node: 'cell_lid_cover', middle: [0, 0, 0] },
    hatch: { node: 'cell_lid_hatch', middle },
    spare: { node: 'cell_lid_spare', middle },
  },
}

describe('copies', () => {
  it('has every cell and hatch once, under the lid it is copied from', () => {
    const found = copies(ship).map((v) => [v.node, v.list.map((c) => c.name)])
    expect(found).toEqual([
      ['cell_lid_strike', ['cells cells_forward 1', 'cells cells_forward 2']],
      ['cell_lid_cover', ['cells cells_aft 1']],
      ['cell_lid_hatch', ['vents cells_forward 1']],
    ])
  })

  it('refuses a cell whose lid the file does not give, and draws none for a ship without cells', () => {
    expect(() => copies({ ...ship, lids: {} })).toThrow(
      'no lid of the pattern strike'
    )
    const deck = {
      deck: {
        height: 5,
        outline: [
          [0, 0],
          [1, 0],
          [1, 1],
        ],
      },
    } as Any
    expect(copies(read(deck))).toEqual([])
    expect(copies(read({ ...deck, ...ship } as Any))).toHaveLength(3)
  })
})

// engine.ts cannot be imported (WebGL at module scope), so its functions are lifted from its text
const source = readFileSync(
  process.env.AIR_ENGINE_SOURCE ??
    fileURLToPath(new URL('./engine.ts', import.meta.url)),
  'utf8'
)
function lift(name: string): string {
  const start = source.search(new RegExp(`function ${name}\\(`))
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  let depth = 0
  for (let i = source.indexOf('){', start) + 1; i < source.length; i++) {
    if (source[i] === '{') depth++
    else if (source[i] === '}' && --depth === 0)
      return source.slice(start, i + 1)
  }
  throw new Error(`${name} never closes`)
}

describe('the lids in the game', () => {
  const engine = () =>
    new Function(
      'THREE',
      'lid_copies',
      'lid_laid',
      'lid_named',
      'SHIP',
      `
      const fresh=()=>({ SHIP, lids:new Map(), carrier_model:null, ship_drawn:{ map:"drawn" } }), one=fresh(), two=fresh(); let hand=one, carrier_model=null, ship_drawn=one.ship_drawn; const sailing=[one,two];
      const ship_take=(b)=>{ hand.carrier_model=carrier_model; hand.ship_drawn=ship_drawn; hand=b; ({ carrier_model, ship_drawn }=b); };
      const with_ship=(b,f)=>{ const was=hand; ship_take(b); try{ return f(b); } finally{ ship_take(was); } };
      ${/\nconst _lid_at=[^\n]*/.exec(source)![0]}
      ${['ship_lids', 'lid_stand', 'ship_lid', 'lid_words', 'ship_lids_shut'].map(lift).join('\n')}
      const material=new THREE.MeshStandardMaterial({ name:"mounts" }), plate=new THREE.BoxGeometry(1.3,0.1,1.3).translate(-0.65,-0.05,0);
      const built=()=>{ const grp=new THREE.Group(), scene=new THREE.Group(), hull=new THREE.Group(); grp.position.set(900,0,-400); grp.rotation.y=0.7; grp.add(scene); scene.add(hull);
        for(const name of ["cell_lid_strike","cell_lid_cover","cell_lid_hatch"]){ const node=new THREE.Group(), mesh=new THREE.Mesh(plate,material); node.name=name; mesh.position.y=0.02; node.position.set(3,-4,5); node.add(mesh); hull.add(node); }
        grp.updateMatrixWorld(true); return grp; };
      return { one, two, material, plate, dress:(b)=>with_ship(b,()=>{ const grp=built(); ship_lids(grp); carrier_model=grp; return grp; }), ship_lid, ship_lids_shut, drawn:(b)=>with_ship(b,()=>ship_drawn.map) };`
    )(THREE, copies, laid, named, ship)
  const mesh = (grp: THREE.Object3D, node: string) =>
    grp.getObjectByName(node + '_copies') as THREE.InstancedMesh
  // where the top's middle of a lid is, in the ship's own frame
  const top = (m: THREE.InstancedMesh, index: number) => {
    const each = new THREE.Matrix4()
    m.getMatrixAt(index, each)
    return new THREE.Vector3(-0.65, -0.02, 0).applyMatrix4(each).toArray()
  }

  it('draws every lid shut where the file has it, and the lid it is copied from no more', () => {
    const e = engine()
    const grp = e.dress(e.one)
    const strike = mesh(grp, 'cell_lid_strike')
    expect(strike.count).toBe(2)
    top(strike, 0).forEach((v, k) => expect(v).toBeCloseTo([50, 9, -3][k], 4))
    top(strike, 1).forEach((v, k) => expect(v).toBeCloseTo([48, 9, -3][k], 4))
    top(mesh(grp, 'cell_lid_hatch'), 0).forEach((v, k) =>
      expect(v).toBeCloseTo([49, 9, -2][k], 4)
    )
    for (const node of ['cell_lid_strike', 'cell_lid_cover', 'cell_lid_hatch'])
      expect(grp.getObjectByName(node)).toBeUndefined()
    expect(strike.geometry).toBe(e.plate) // the lid's own shape, still there to copy
    expect(strike.material).not.toBe(e.material) // and a paint of the ship's own, by the same name
    expect((strike.material as THREE.Material).name).toBe('mounts')
    expect(strike.matrixWorld.equals(grp.children[0].matrixWorld)).toBe(true)
  })

  it('opens one lid of one ship, and has her shadow drawn again', () => {
    const e = engine()
    const [first, second] = [e.dress(e.one), e.dress(e.two)].map(
      (g: THREE.Object3D) => mesh(g, 'cell_lid_strike')
    )
    const before = [...first.instanceMatrix.array]
    expect(e.ship_lid(e.one, 'cells', 'cells_forward', 2, 1)).toBe(true)
    expect([...first.instanceMatrix.array].slice(0, 16)).toEqual(
      before.slice(0, 16)
    )
    expect([...first.instanceMatrix.array].slice(16)).not.toEqual(
      before.slice(16)
    )
    expect([...second.instanceMatrix.array]).toEqual(before)
    expect([e.drawn(e.one), e.drawn(e.two)]).toEqual([null, 'drawn'])
    e.ship_lids_shut(e.one)
    expect([...first.instanceMatrix.array]).toEqual(before)
    expect(e.one.lids.size).toBe(0)
    expect(e.ship_lid(e.one, 'cells', 'cells_forward', 3, 1)).toBe(false) // she has none
    expect(e.ship_lid(e.one, 'vents', 'cells_forward', 2, 1)).toBe(false)
  })

  it('opens what was opened before her full model was there, and takes a cover away', () => {
    const e = engine()
    e.ship_lid(e.one, 'cells', 'cells_forward', 1, 0.5)
    e.ship_lid(e.one, 'cells', 'cells_aft', 1, 1)
    const grp = e.dress(e.one)
    const each = new THREE.Matrix4()
    mesh(grp, 'cell_lid_strike').getMatrixAt(0, each)
    expect(new THREE.Vector3(-1.3, 0, 0).applyMatrix4(each).y).toBeGreaterThan(
      9.8
    )
    mesh(grp, 'cell_lid_cover').getMatrixAt(0, each)
    expect(each.determinant()).toBe(0)
  })

  it('is done as each ship is dressed, before her paints are laid, and undone as a flight begins', () => {
    const dress = lift('ship_dress')
    expect(dress.indexOf('ship_lids(grp);')).toBeGreaterThan(
      dress.indexOf('build_deck_grid(')
    )
    expect(dress.indexOf('ship_lids(grp);')).toBeLessThan(
      dress.indexOf('ship_harm_receive(')
    )
    expect(lift('ships_stand')).toContain('ship_lids_shut(b);')
  })
})
