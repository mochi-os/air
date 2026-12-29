// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

// The scenery the flight core collides against (#28): one build of it on the
// client, flown directly in single player and, in a match, replaced by the
// copy the world server serves so prediction and the server's verdict agree.
// engine.ts cannot be imported (WebGL at module scope), so the pieces are read
// as text; scenery() is run with stand-ins.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const wire = readFileSync(fileURLToPath(new URL('./net.ts', import.meta.url)), 'utf8')

function body(name: string): string {
  const start = ((at: number) => (at >= 0 ? at : source.search(new RegExp(`\\n(?:const|let) ${name}=`)) + 1))(source.indexOf(`function ${name}(`)) // a function, or a scratch record declared on a line of its own
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  const end = source.indexOf('\nfunction ', start + 1)
  return source.slice(start, end < 0 ? undefined : end)
}

interface Prism {
  outline: { x: number; z: number }[]
  top: number
}
interface Post {
  position: { x: number; z: number }
  radius: number
  top: number
}
interface Field {
  height?: number
  strips?: unknown[]
  apron?: unknown[]
  coast?: unknown[]
  relief?: unknown
}
interface Scenery {
  sea: number
  fields: Field[]
  prisms: Prism[]
  posts: Post[]
}

// Runs scenery() over a two-building, one-post map.
function scenery(): Scenery {
  const block = /function scenery\(\)\{[\s\S]*?return \{ sea:SEA, fields, prisms, posts \};[^\n]*\n\}/.exec(source)?.[0] ?? ''
  if (!block) throw new Error('scenery not found in engine.ts')
  const run = new Function(`const SEA=3, PAVED=5, D2R=Math.PI/180;
    const physics_strips=[{a:[0,0],b:[100,0],w:46}];
    const runway_strips=[{a:[-1500,0],b:[1500,0],w:60}];
    const obstacles={ islands:[{relief:{field:{name:'sand',x:0,z:0,step:8,heights:'AwAA',crowns:'AwAB'}},coast:[[0,0],[10,0],[10,10]]}], aprons:[[[0,0],[9,0],[9,9]]], buildings:[{pts:[[0,0],[10,0],[10,10],[0,10]],topY:12},{pts:[[20,0],[30,0],[30,10]],topY:8}], posts:[{x:5,z:5,r:2,y1:9}] };
    ${block}
    return scenery();`) as () => Scenery
  return run()
}

describe('the scenery', () => {
  it('carries the buildings as prisms and the posts as posts, and no ship: the core has those from their own files', () => {
    const world = scenery()
    expect(world.sea).toBe(3)
    expect(world.fields).toHaveLength(4)
    expect(world.prisms).toHaveLength(2)
    expect(world.prisms[0]).toEqual({ outline: [{ x: 0, z: 0 }, { x: 10, z: 0 }, { x: 10, z: 10 }, { x: 0, z: 10 }], top: 12 })
    expect(world.posts).toEqual([{ position: { x: 5, z: 5 }, radius: 2, top: 9 }])
    expect(Object.keys(world).sort()).toEqual(['fields', 'posts', 'prisms', 'sea'])
  })

  // World.surface returns the first field a point is on, so the pavement leads
  // the land about it, which is graded to the same height.
  it('collides the pavement at the height it is drawn, and ahead of the land', () => {
    const world = scenery()
    expect(world.fields.slice(0, 3).map((f) => f.height)).toEqual([5, 5, 5])
    expect(world.fields[0].strips).toHaveLength(1)
    expect(world.fields[2].apron).toHaveLength(3)
    expect(world.fields[3]).toEqual({ coast: [{ x: 0, z: 0 }, { x: 10, z: 0 }, { x: 10, z: 10 }], relief: { x: 0, z: 0, step: 8, heights: 'AwAA', crowns: 'AwAB' } })
    // and what is drawn reads the same constant, not a repeated literal
    expect(source).toMatch(/const PAVED=5;/)
    expect(source).toMatch(/build_airport\(\{x:cx,z:cz,h:PAVED,hd:H\}/)
    expect(source).toMatch(/paint_geometry\(lines,PAVED\)/)
  })

  it('is what single player flies, and what the developer export writes', () => {
    expect(source).toMatch(/return \{ aircraft:own_aircraft\(\), environment:weather\(\), world:scenery\(\), ships:\(\(\[layout,developer\]\)=>\(\{ layout, developer, still:DEV_MODE&&new URLSearchParams\(window\.location\.search\)\.has\(\"still\"\) \}\)\)\(ships_layout\(\)\), parked:\{ map:LOT_MAP, single:true \} \};/)
    expect(source).toMatch(/dev_geometry=\(\)=>\(airports\.length&&carrier_model\)\?geometry_canonical\(scenery\(\)\):null/)
  })

  it('is replaced in a match by the copy the server serves, which the core waits for', () => {
    expect(source).toMatch(/if\(MULTIPLAYER\) return \{ aircraft:own_aircraft\(\),[^\n]*world:\(net&&net\.geometry\)\|\|\{ sea:3 \}, ships:\(\(\{ layout, developer \}\)=>\(\{ layout, developer \}\)\)\(net\?\.welcome\?\.spawn\?\.ships\?\?\{\}\), parked:\{ map:net\?\.welcome\?\.spawn\?\.map\?\.name, single:false \} \};/)
    expect(source).toMatch(/if\(MULTIPLAYER && !\(net&&net\.welcome&&net\.geometry\)\) return;/)
    expect(wire).toMatch(/net\.geometry = \{ sea: 3 \}/)
    expect(wire).toMatch(/fetch\(join\.server \+ '\/maps\/' \+ encodeURIComponent\(chart\.name\)/)
    expect(wire).toMatch(/map\?: \{ name: string; hash: string \}/)
  })

  it('sweeps the midair over the world step, so a long step cannot fly two jets through each other', () => {
    const run = (dt: number, gap: number) => new Function('dt', 'gap', `const THREE={ MathUtils:{ clamp:(v,a,b)=>Math.min(b,Math.max(a,v)) } }, wrap_axis=(v)=>v;
      const crashed=[]; let crash_t=0, has_enemy=true; const MULTIPLAYER=false, BANDIT='bandit', bandit_destroy=()=>{}, crash_ownship=(why)=>{ crashed.push(why); }, ground_height=()=>0, theatre={ frame:{ altitude:(p)=>p.y } }, drones_up=[];
      const ownship={ pos:{ x:0, y:3000, z:0 }, velx:0, vely:0, velz:-250 }, bandit={ pos:{ x:5, y:3000, z:gap }, velx:0, vely:0, velz:250 };
      ${body('swept')}
${body('check_collisions')}
check_collisions(dt); return crashed;`)(dt, gap) as string[]
    // head on at 500 m/s closure, 5 m apart abeam: at the end of a 1/15 s step they are 20 m past
    // each other, having passed within 5 m 0.04 s before
    expect(run(1 / 15, 20)).toEqual(['midair'])
    expect(run(1 / 15, 60)).toEqual([]) // 60 m past at the step's end: within the step they came no closer than 27 m
    expect(run(1 / 15, -20)).toEqual([]) // 20 m apart and still closing: the pass is the next step's
  })
  it('leaves the client no scenery test of its own: the crash probes judge buildings, masts and the island', () => {
    const check = body('check_collisions')
    expect(check).not.toMatch(/obstacles\.buildings|obstacles\.posts|deck_y_at|"building"|"post"|"island"/)
    expect(check).toMatch(/crash_ownship\("sea"\)/)
    expect(check).toMatch(/crash_ownship\("midair",BANDIT\)/)
    expect(source).toMatch(/if\(out\[STATE\.contact\]>=0\)\{ flight_clear\(\);[^\n]*crash_ownship\("probe"\)/)
  })
})
