// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { describe, expect, it } from 'vitest'
import { flown, KINDS } from './hang'
import { boost } from './missiles'
import { glass, glaze, glazed, repack, split, strip } from './model'
import { dress, holder, joined, motor_seen, MOTOR_SEEN, WHOLE } from './weapons'

// A model as the missile builds lay one out: a body along x, named.
function model(name: string, length: number): THREE.Group {
  const group = new THREE.Group()
  group.name = name
  group.add(new THREE.Mesh(new THREE.BoxGeometry(length, 0.13, 0.13)))
  return group
}

const PROTOTYPES = {
  aim9m: model('aim9m', 2.87),
  aim120c: model('aim120c', 3.66),
}

function dart(): THREE.Mesh {
  return new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.12, 2.4))
}

// the models a holder shows, by name, besides its fallback
function shown(group: THREE.Object3D): string[] {
  return group.children
    .filter((c) => c !== group.userData.fallback)
    .map((c) => c.name)
}

describe('joined', () => {
  // a round as its build lays it, its pictures left out (node decodes none), each paint on one sheet as the loader hangs it
  const load = async (kind: string) => {
    const file = readFileSync(fileURLToPath(new URL(`../assets/${kind}.glb`, import.meta.url)))
    const parts = split(file.buffer.slice(file.byteOffset, file.byteOffset + file.length) as ArrayBuffer)
    strip(parts.json)
    const { scene } = await new GLTFLoader().parseAsync(repack(parts.json, parts.bin), '')
    glass(scene)
    const sheet = new THREE.Texture(), surface = new THREE.Texture()
    scene.traverse((o) => {
      const m = (o as THREE.Mesh).material as THREE.MeshStandardMaterial
      if (m?.isMeshStandardMaterial && !m.userData.glass) Object.assign(m, { map: sheet, roughnessMap: surface, metalnessMap: surface, aoMap: surface, metalness: 1, roughness: 1 })
    })
    return scene
  }
  const meshes = (root: THREE.Object3D) => {
    const out: THREE.Mesh[] = []
    root.traverse((o) => { if ((o as THREE.Mesh).isMesh) out.push(o as THREE.Mesh) })
    return out
  }
  // every triangle a model draws, as text: its corners' places, facings and places on the sheet in the model's frame
  const triangles = (root: THREE.Object3D) => {
    root.updateMatrixWorld(true)
    return meshes(root).flatMap((mesh) => {
      const g = mesh.geometry.clone().applyMatrix4(mesh.matrixWorld).toNonIndexed(), { position, normal, uv } = g.attributes
      return Array.from({ length: position.count / 3 }, (_, k) => [0, 1, 2].map((i) => [position, normal, uv].map((a) => Array.from({ length: a.itemSize }, (_, c) => (Math.round(a.array[(3 * k + i) * a.itemSize + c] * 1e4) / 1e4 + 0).toFixed(4)).join()).join('/')).join(' ') + ((mesh.material as THREE.Material).userData.glass ? ' glass' : ''))
    }).sort()
  }

  it('draws each round in one piece, and its glass in its two passes', async () => {
    const pieces: Record<string, number[]> = {}
    for (const kind of WHOLE) {
      const round = await load(kind), before = meshes(round).length
      joined(round)
      pieces[kind] = [before, meshes(round).length]
    }
    expect(pieces).toEqual({ aim9m: [35, 3], aim9x: [22, 3], aim120c: [16, 1] })
  })

  it('leaves every triangle where it was, facing as it did and wearing the same paint', async () => {
    for (const kind of WHOLE) {
      const round = await load(kind), before = triangles(round)
      joined(round)
      expect(triangles(round)).toEqual(before)
    }
  })

  it('joins only what draws alike, and leaves the geometry other clones share', () => {
    const paint = (colour: number) => new THREE.MeshStandardMaterial({ color: colour }), box = new THREE.BoxGeometry(1, 1, 1)
    const root = new THREE.Group()
    root.add(...[1, 1, 2, 3].map((colour) => new THREE.Mesh(box, paint(colour))))
    root.children.forEach((o, k) => o.position.setX(k))
    Object.assign((root.children[3] as THREE.Mesh).material, { color: new THREE.Color(1), map: new THREE.Texture() }) // the first's colour, a sheet of its own
    joined(root)
    expect(root.children.length).toBe(3)
    expect(new THREE.Box3().setFromBufferAttribute(box.attributes.position as THREE.BufferAttribute).max.x).toBe(0.5)
    expect(new THREE.Box3().setFromObject(root.getObjectByName('whole')!).max.x).toBeCloseTo(1.5, 6)
  })

  it('joins no round that the game poses any part of', () => {
    const posed = [...readFileSync(fileURLToPath(new URL('engine.ts', import.meta.url)), 'utf8').matchAll(/hang_pose\([^;]*?,"(\w+)",/g)].map((m) => m[1])
    expect(posed).toContain('fold')
    for (const kind of WHOLE) {
      const { joints } = JSON.parse(readFileSync(fileURLToPath(new URL(`../assets/${kind}.json`, import.meta.url)), 'utf8')) as { joints: Record<string, { drive: string }> }
      for (const { drive } of Object.values(joints)) expect(posed).not.toContain(drive)
    }
  })

  it('is what the engine hangs and flies', () => {
    const source = readFileSync(fileURLToPath(new URL('engine.ts', import.meta.url)), 'utf8')
    expect(source).toMatch(/if\(round_whole\.has\(kind\)\) round_joined\(proto\);[^\n]*\n[^\n]*round_arrive[^\n]*\n\s*missile_protos\[kind\]=proto;/)
  })
})

describe('dress', () => {
  it("shows a round as its own kind's model, in the model's own frame", () => {
    const group = holder(dart())
    expect(dress(group, '120c', PROTOTYPES)).toBe(true)
    expect(shown(group)).toEqual(['aim120c'])
    const model = group.userData.model as THREE.Object3D
    expect(model).not.toBe(PROTOTYPES.aim120c) // a clone: the prototype stays shared
    expect(model.position.length()).toBe(0)
    expect(model.quaternion.equals(new THREE.Quaternion())).toBe(true)
    const size = new THREE.Box3()
      .setFromObject(group.userData.model)
      .getSize(new THREE.Vector3())
    expect(size.x).toBeCloseTo(3.66, 5)
    expect(group.userData.fallback.visible).toBe(false)
  })

  it("dresses the 9M as the 9M's model", () => {
    const group = holder(dart())
    expect(dress(group, '9m', PROTOTYPES)).toBe(true)
    expect(shown(group)).toEqual(['aim9m'])
  })

  it('swaps the model when the holder flies another kind', () => {
    const group = holder(dart())
    dress(group, '9m', PROTOTYPES)
    dress(group, '120c', PROTOTYPES)
    expect(shown(group)).toEqual(['aim120c'])
  })

  it('changes nothing when dressed as the same kind again', () => {
    const group = holder(dart())
    let prepared = 0
    dress(group, '9m', PROTOTYPES, () => prepared++)
    const first = group.userData.model
    dress(group, '9m', PROTOTYPES, () => prepared++)
    expect(group.userData.model).toBe(first)
    expect(prepared).toBe(1)
  })

  it('keeps the fallback until the model has loaded', () => {
    const group = holder(dart())
    dress(group, '9m', PROTOTYPES)
    expect(dress(group, '120c', { aim9m: PROTOTYPES.aim9m })).toBe(false)
    expect(shown(group)).toEqual([])
    expect(group.userData.fallback.visible).toBe(true)
    // and takes the model once it is in
    expect(dress(group, '120c', PROTOTYPES)).toBe(true)
    expect(shown(group)).toEqual(['aim120c'])
  })
})


describe("how much of a motor's glare is seen", () => {
  it('is all of it close in, and fades with range to none', () => {
    const [near, gone] = MOTOR_SEEN
    expect([motor_seen(0), motor_seen(near), motor_seen(gone), motor_seen(gone + 1000)]).toEqual([1, 1, 0, 0])
    expect(motor_seen((near + gone) / 2)).toBeCloseTo(0.5, 9)
  })
})

// The engine's side (engine.ts dress_round, draw_darts and the launches): every
// round in flight, ours, the bandit's or another player's, is drawn as its own
// model, pointing along its flight.
const engine = readFileSync(
  process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), // AIR_ENGINE_SOURCE: a negative control's scratch copy
  'utf8'
)
function lift(name: string): string {
  const start = engine.search(new RegExp(`function\\*? ${name}\\(`))
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  const rest = engine.slice(start)
  const end = /\n(?=[^\s}])/.exec(rest.slice(1)) // a lone closing brace ends the function, not the next line
  return end ? rest.slice(0, end.index + 1) : rest
}
// declared is the engine's one line that starts with the declaration given
function declared(start: string): string {
  const lines = engine.split('\n').filter((l) => l.startsWith(start))
  if (lines.length !== 1) throw new Error(`${start}: ${lines.length} lines`)
  return lines[0]
}

describe('the engine draws each round in flight as its own model', () => {
  function engine_draw(prototypes: Record<string, THREE.Object3D>) {
    const fetched: string[] = []
    const smoke: { round: object; burning: boolean; size: number }[] = [], lit: { x: number; y: number; z: number; size: number }[] = [], shone: number[][] = []
    const scene = new THREE.Group()
    const darts_pool: { mesh: THREE.Group }[] = []
    const fox3_pool: { mesh: THREE.Group }[] = []
    const draw = new Function(
      'THREE',
      'dress',
      'holder',
      'missile_protos',
      'cfg',
      'init_missile_model',
      'round_kinds',
      'round_flown',
      'scene',
      'darts_pool',
      'fox3_pool',
      'missile_geo',
      'missile_mat',
      'flight_wind',
      'round_smoke',
      'fires',
      'motor_seen',
      'MOTOR_EXIT',
      'camera',
      'round_stage',
      `const _v=new THREE.Vector3(), _dart_q=new THREE.Quaternion(), missiles=[], _nose_heard=new THREE.Vector3(), audio_motor=()=>{}, playback=null, sim_time=0;
      ${declared('const _round_axis=')}\n${declared('const dart_poses=')}\n${declared('const dart_smokes=')}\n${declared('const MOTORS=')}\n${declared('const _flame_way=')}
      const bombs=new Map(), falling=[], dart_boosters=new Set(), dart_booster=()=>{};   // a round's booster is drilled apart, below
      ${['dress_round', 'draw_darts', 'dart_pose', 'dart_smoke', 'round_turn', 'rounds_frame', 'round_judge', 'round_flame'].map(lift).join('\n')}
      return Object.assign((darts,age,dt)=>{ draw_darts(darts,age,dt); rounds_frame(); }, { poses:dart_poses });` // the frame lights the rounds once the camera has moved (#314)
    )(
      THREE,
      dress,
      holder,
      prototypes,
      { shadows: true },
      (kind: string) => fetched.push(kind),
      KINDS,
      flown,
      scene,
      darts_pool,
      fox3_pool,
      new THREE.BoxGeometry(2.4, 0.24, 0.24),
      new THREE.MeshBasicMaterial(),
      () => ({ x: 0, y: 0, z: 0 }),
      (round: object, burning: boolean, ...rest: unknown[]) => smoke.push({ round, burning, size: (rest[6] as { size: number }).size }),
      { motor: (x: number, y: number, z: number, _back: object, size: number) => lit.push({ x, y, z, size }), glow: (x: number, y: number, z: number) => shone.push([x, y, z]) },
      motor_seen,
      { '9m': -1.4732, '120c': -1.63576 },
      { position: new THREE.Vector3(0, 3000, 2000) },
      () => {} // the round's distant stage is stages.test.ts's
    )
    return { draw, darts_pool, fox3_pool, fetched, smoke, lit, shone }
  }
  const darts = [
    { radar: true, store: '120c', position: [0, 3000, 0], velocity: [0, 0, 600] },
    { radar: false, store: '9m', position: [100, 3000, 0], velocity: [0, 600, 0] },
  ]

  it("draws another player's AIM-120 and AIM-9 as their models, nose along the flight", () => {
    const { draw, darts_pool, fox3_pool } = engine_draw(PROTOTYPES)
    draw(darts, 0, 0)
    const fox3 = fox3_pool[0].mesh,
      heater = darts_pool[0].mesh
    expect(fox3.userData.round).toBe('aim120c')
    expect(heater.userData.round).toBe('aim9m')
    for (const [group, along] of [
      [fox3, [0, 0, 1]],
      [heater, [0, 1, 0]],
    ] as const) {
      const nose = new THREE.Vector3(1, 0, 0).applyQuaternion(group.quaternion)
      expect(nose.distanceTo(new THREE.Vector3(...along))).toBeLessThan(1e-9)
      group.userData.model.traverse((o: THREE.Object3D) => {
        if ((o as THREE.Mesh).isMesh) expect(o.castShadow).toBe(true)
      })
    }
  })

  it('draws a Sidewinder as the AIM-9X its jet hung, and as an AIM-9M from a jet not known', () => {
    const { draw, darts_pool, fetched } = engine_draw({ ...PROTOTYPES, aim9x: PROTOTYPES.aim9m })
    const seat = { mount: [0, 0, 0], forward: [1, 0, 0], up: [0, 1, 0] }
    const jet = (kind: 'aim9x' | 'aim9m') => ({
      group: { userData: { exterior: { points: { carriage: { '9x1': { parts: ['pylon_left'], round: { part: 'pylon_left', kind, seat } } } } } } },
    })
    const heater = { ...darts[1], radar: false }
    draw([{ ...heater, launcher: jet('aim9x') }, { ...heater, launcher: jet('aim9m') }, heater] as never, 0, 0)
    expect(darts_pool.slice(0, 3).map((p) => p.mesh.userData.round)).toEqual(['aim9x', 'aim9m', 'aim9m'])
    expect(fetched).toEqual([])
  })

  // A round flying west, away from the x axis its model lies along, its path wobbling a little up and down and a
  // little across, as a guided round's does (#314): laid afresh from x each frame, it spun about its path.
  const west = (i: number) => [-600, 6 * Math.sin(i * 0.3), 0.6 * Math.cos(i * 0.3)] as [number, number, number]
  const up = (q: THREE.Quaternion) => new THREE.Vector3(0, 1, 0).applyQuaternion(q)
  const nose = (q: THREE.Quaternion) => new THREE.Vector3(1, 0, 0).applyQuaternion(q)
  const degrees = (a: THREE.Vector3, b: THREE.Vector3) => (a.angleTo(b) * 180) / Math.PI
  it('carries a round\'s roll from frame to frame as its path wobbles, turning it only as far as its path turns', () => {
    const { draw, fox3_pool } = engine_draw(PROTOTYPES)
    let was: THREE.Vector3 | null = null,
      most = 0
    for (let i = 0; i < 120; i++) {
      const velocity = west(i)
      draw([{ radar: true, store: '120c', number: 7, position: [-10 * i, 3000, 0], velocity }], 0, 1 / 60)
      const q = fox3_pool[0].mesh.quaternion
      expect(nose(q).distanceTo(new THREE.Vector3(...velocity).normalize())).toBeLessThan(1e-9)
      if (was) most = Math.max(most, degrees(was, up(q)))
      was = up(q)
    }
    expect(most).toBeLessThan(1)
  })
  it("keeps each round's turn with the round, whichever pool slot draws it", () => {
    const { draw, darts_pool } = engine_draw(PROTOTYPES)
    let was: THREE.Vector3 | null = null,
      most = 0
    for (let i = 1; i < 60; i++) {
      const away = { radar: false, number: 1, position: [-10 * i, 3000, 0], velocity: west(i) },
        north = { radar: false, number: 2, position: [0, 3000, -10 * i], velocity: [0, 0.6 * Math.sin(i), -600] }
      draw(i % 2 ? [away, north] : [north, away], 0, 1 / 60) // the nearest six come in a new order
      const q = darts_pool.find((p) => p.mesh.position.x < 0)!.mesh.quaternion
      if (was) most = Math.max(most, degrees(was, up(q)))
      was = up(q)
    }
    expect(most).toBeLessThan(1)
  })
  it('forgets a round gone, so a number used again is laid afresh', () => {
    const { draw, fox3_pool } = engine_draw(PROTOTYPES)
    draw([{ radar: true, store: '120c', number: 7, position: [0, 3000, 0], velocity: west(1) }], 0, 1 / 60)
    expect(draw.poses.size).toBe(1)
    draw([], 0, 1 / 60)
    expect(draw.poses.size).toBe(0)
    draw([{ radar: true, store: '120c', number: 7, position: [0, 3000, 0], velocity: [0, 0, 600] }], 0, 1 / 60)
    const laid = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(1, 0, 0), new THREE.Vector3(0, 0, 1))
    expect(fox3_pool[0].mesh.quaternion.angleTo(laid)).toBeLessThan(1e-6)
  })
  it('turns a flown round the same way, its turn carried within one shot and laid afresh on the next', () => {
    const steer = new Function('THREE', `${declared('const _round_axis=')}\n${lift('round_turn')}\n${lift('round_steer')}\nreturn round_steer;`)(THREE)
    const still = { x: 0, y: 0, z: 0 },
      m = { shot: 1, vx: 0, vy: 0, vz: 0, mesh: { quaternion: new THREE.Quaternion() } }
    let was: THREE.Vector3 | null = null,
      most = 0
    for (let i = 0; i < 120; i++) {
      ;[m.vx, m.vy, m.vz] = west(i)
      steer(m, still)
      expect(nose(m.mesh.quaternion).distanceTo(new THREE.Vector3(...west(i)).normalize())).toBeLessThan(1e-9)
      if (was) most = Math.max(most, degrees(was, up(m.mesh.quaternion)))
      was = up(m.mesh.quaternion)
    }
    expect(most).toBeLessThan(1)
    for (const way of [[0, 600, 0], [0, 0, 600], [600, 0, 0]]) {
      ;[m.vx, m.vy, m.vz] = way // a loop to end the shot, from which it comes back rolled
      steer(m, still)
    }
    m.shot = 2 // the pool slot fired again
    ;[m.vx, m.vy, m.vz] = west(0)
    steer(m, still)
    expect(m.mesh.quaternion.angleTo(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(1, 0, 0), new THREE.Vector3(...west(0)).normalize()))).toBeLessThan(1e-6)
    for (const name of ['step_missiles', 'step_guided']) expect(lift(name), name).toContain('round_steer(m,')
  })

  // A round launched as engine.ts launches it, and drawn frame by frame from there: the world steps the jet and the
  // rounds each on its own accumulator, and slow motion draws both on from their last steps.
  const leave = (launch: 'launch_missile' | 'launch_amraam' | 'launch_bandit_round', { rate, ahead, eject, within = false }: { rate: number; ahead: number; eject: boolean; within?: boolean }) =>
    new Function('THREE', 'launch', 'rate', 'ahead', 'eject', 'within', `
      const MULTIPLAYER=false, playback=null, has_enemy=true, world_up=new THREE.Vector3(0,1,0), _v=new THREE.Vector3(), _shown=new THREE.Vector3(), _datum=new THREE.Vector3(), D=1/60, dt=rate/60;
      let sim_time=0, compression=rate, flying=0, bandit_acc=0;
      ${['_round_axis', 'round_turn', 'round_steer', 'airflow', 'store_position', 'amraam_departure', 'round_leave', 'launch_missile', 'launch_amraam', 'launch_bandit_round', 'presented', 'datum', 'slowed', 'smooth_poses'].map((name) => (name === '_round_axis' ? declared('const _round_axis=') : lift(name))).join('\n')}
      let missile_acc=0, missile_due=0; ${lift('update_missiles')}
      const jet=()=>{ const q=new THREE.Quaternion().setFromEuler(new THREE.Euler(.5,.3,.2)), v=new THREE.Vector3(250,5,-3).applyQuaternion(q), group=new THREE.Group(), seat=new THREE.Group();
        seat.position.set(-.83,-.55,1.25); seat.quaternion.setFromAxisAngle(new THREE.Vector3(1,0,0),Math.PI/4); group.add(seat); group.quaternion.copy(q);
        return { group, seat, racks:{ nodes:{ hung:seat } }, pos:new THREE.Vector3(1000,3000,50), center:new THREE.Vector3(.3,.1,0), fwd:new THREE.Vector3(1,0,0).applyQuaternion(q), up:new THREE.Vector3(0,1,0).applyQuaternion(q), right:new THREE.Vector3(0,0,1).applyQuaternion(q),
          speed:v.length(), velx:v.x, vely:v.y, velz:v.z, loadout:{}, msl:1, amraam:1 }; };
      const ownship=jet(), bandit=jet(), st=launch==="launch_bandit_round"?bandit:ownship, flight_debt=()=>flying, flight_wind=()=>({ x:0, y:0, z:0 }), local_offset=()=>({ x:0, y:0, z:0 });
      const sequence=()=>({ heaters:["hung"], amraams:["hung"] }), departed=()=>0, stores_eject=()=>eject, round_record=()=>({ name:"120c", battery:60 }), round_words=()=>undefined, dress_round=()=>{}, fired_on=()=>null, filed=()=>null, sighted=()=>null, search_target=()=>null, round_launch=()=>{}, update_rails=()=>{}, bandit_remaining=()=>1;
      const missiles=[{ active:false, shot:3, turned:3, mesh:{ visible:false, position:new THREE.Vector3(9,9,9), quaternion:new THREE.Quaternion(0,1,0,0) } }], m=missiles[0];   // the slot as another round left it
      const step_missiles=(h)=>{ for(const m of missiles) if(m.active){ m.px+=m.vx*h; m.py+=m.vy*h; m.pz+=m.vz*h; m.mesh.position.set(m.px,m.py,m.pz); round_steer(m,flight_wind()); } };
      const fire=()=>launch==="launch_missile"?launch_missile(st,null):launch==="launch_amraam"?launch_amraam(st,null,null):launch_bandit_round(null);
      const frame=(launching)=>{ sim_time+=dt; missile_due=dt;
        for(const [jet,step] of [[ownship,1/240],[bandit,D]]){ let debt=(jet===ownship?flying:bandit_acc)+dt; const count=Math.floor(debt/step+1e-9); debt-=count*step; if(jet===ownship) flying=debt; else bandit_acc=debt;
          jet.pos.x+=jet.velx*count*step; jet.pos.y+=jet.vely*count*step; jet.pos.z+=jet.velz*count*step; jet.group.position.copy(datum(jet)); }
        if(launching) fire(); update_missiles(dt); smooth_poses(); };
      flying=ahead%(1/240); bandit_acc=ahead; missile_acc=ahead; ownship.group.position.copy(datum(ownship)); bandit.group.position.copy(datum(bandit)); smooth_poses();
      if(!within) fire();
      const seen=[]; for(let k=0;k<6;k++){ frame(within&&!k); st.group.updateMatrixWorld(true);
        const off=m.mesh.position.clone().sub(st.seat.getWorldPosition(new THREE.Vector3())), hung=st.seat.getWorldQuaternion(new THREE.Quaternion());
        seen.push({ off:off.length(), turned:m.mesh.quaternion.angleTo(hung)*180/Math.PI }); }
      return seen;`)(THREE, launch, rate, ahead, eject, within) as { off: number; turned: number }[]

  it('draws a launched round leaving its seat, not ahead of it, however much the rounds have yet to step', () => {
    for (const launch of ['launch_missile', 'launch_amraam', 'launch_bandit_round'] as const)
      for (const within of launch === 'launch_bandit_round' ? [true] : [false, true]) // from a key, between frames, or as its bay opens or the brain fires, within one
        for (const eject of launch === 'launch_missile' ? [false] : [false, true])
          for (const ahead of [0.0005, 0.004, 0.0085, 0.0121, 0.016]) {
            const seen = leave(launch, { rate: 0.25, ahead, eject, within })
            seen.forEach(({ off }, k) => expect(off, `${launch} ${ahead} ${k}`).toBeLessThan((k + 1) * (0.25 / 60) * 37 + 0.01)) // the 30 m/s it leaves at along the nose, the jet's own path a few off it, and no more
          }
    for (const launch of ['launch_missile', 'launch_amraam'] as const) for (const { off } of leave(launch, { rate: 1, ahead: 0.0085, eject: false })) expect(off).toBeLessThan(6 * (37 / 60) + 250 / 240 + 0.01) // at 1x each is drawn as it is stepped
  })
  it('lets a round leave turned as it hung, whatever way the pool slot was left', () => {
    for (const launch of ['launch_missile', 'launch_amraam', 'launch_bandit_round'] as const)
      for (const rate of [0.25, 1]) for (const { turned } of leave(launch, { rate, ahead: 0.0085, eject: true, within: launch === 'launch_bandit_round' })) expect(turned, `${launch} at ${rate}`).toBeLessThan(3) // its nose alone comes round, to the air it meets
  })

  it('marks every round lit as it leaves, whatever the pool slot last flew', () => {
    const launches = ['launch_missile', 'launch_amraam'].map(lift)
    for (const launch of launches) expect(launch).toContain('m.motor=true;')
    expect(engine.match(/m\.motor=true;/g)).toHaveLength(3) // the pilot's two and the bandit's AMRAAM
  })

  it("lights another player's round while its motor burns, at its own nozzle, and smokes only then", () => {
    const { draw, smoke, lit, shone } = engine_draw(PROTOTYPES)
    const again = (more: object) => { smoke.length = lit.length = shone.length = 0; draw(darts.map((d, i) => ({ ...d, number: i, ...more })), 0, 0.1) }
    again({ burning: true })
    expect(lit).toHaveLength(2)
    const at = (x: number, y: number, z: number) => ({ x: expect.closeTo(x, 6), y: expect.closeTo(y, 6), z: expect.closeTo(z, 6), size: 1 })
    expect(lit).toContainEqual(at(0, 3000, -1.63576)) // behind each, along its own flight
    expect(lit).toContainEqual(at(100, 3000 - 1.4732, 0))
    const place = (...p: number[]) => p.map((v) => expect.closeTo(v, 6))
    expect(shone).toHaveLength(2) // its light in each picture its flame is in, from the middle of the flame
    expect(shone).toContainEqual(place(0, 3000, -1.63576 - 0.8))
    expect(shone).toContainEqual(place(100, 3000 - 1.4732 - 0.8, 0))
    expect(smoke.map((s) => s.burning)).toEqual([true, true])
    const [first] = smoke
    again({ burning: true })
    expect(smoke[0].round).toBe(first.round) // one trail for a round, whichever pool slot draws it
    again({ burning: false })
    expect([lit, shone]).toEqual([[], []])
    expect(smoke.every((s) => !s.burning)).toBe(true) // burnt out: no smoke either
    again({}) // a dart that does not say: a recording from before the Motor channel
    expect(lit).toEqual([])
    expect(smoke.map((s) => s.burning)).toEqual([true, true]) // smokes throughout, as it always did
    again({ burning: true, sustaining: true }) // a ducted rocket past its boost: a smaller flame, and less smoke on the same trail
    expect(lit.map((l) => l.size)).toEqual([0.4, 0.4])
    expect(smoke.map((s) => [s.round === first.round, s.size])).toEqual([[true, 0.4], [false, 0.4]])
    again({ burning: true, shooter: -1, ship: 0 })
    expect([lit[0].size, smoke[0].size]).toEqual([2.6, 2.6]) // a ship's is a bigger motor
  })

  it('flies a round as the dart until its model lands, and fetches the model', () => {
    const { draw, fox3_pool, fetched } = engine_draw({
      aim9m: PROTOTYPES.aim9m,
    })
    draw(darts, 0, 0)
    expect(fox3_pool[0].mesh.userData.fallback.visible).toBe(true)
    expect(fetched).toContain('aim120c')
  })

  it('dresses a round fired before its model landed once it lands', async () => {
    const round = { active: true, kind: '9m', record: { name: '9m' }, mesh: holder(new THREE.Mesh()) }
    const prototypes: Record<string, THREE.Object3D> = {}
    let work: Iterator<unknown> | null = null
    const load = new Function(
      'THREE',
      'dress',
      'missile_protos',
      'missile_pending',
      'cfg',
      'round_kinds',
      'missiles',
      'load_split',
      'MISSILE_URLS',
      'apply_stores',
      'ownship',
      'bandit',
      'remotes',
      'hang_built',
      'mirror_mats',
      'mirror_env',
      'model_glazed',
      'round_whole',
      'round_joined',
      'arrivals',
      'model_ready',
      `const running=true, loading=false; let missiles_coming=0;\n${lift('round_arrive')}\n${lift('dress_round')}\n${lift('init_missile_model')}\nreturn init_missile_model;`
    )(
      THREE,
      dress,
      prototypes,
      {},
      { shadows: false },
      KINDS,
      [round],
      async () => PROTOTYPES.aim9m,
      { aim9m: 'aim9m.glb' },
      () => {},
      null,
      null,
      new Map(),
      {},
      [],
      null,
      glazed,
      WHOLE,
      joined,
      { add: (begin: () => Iterator<unknown>) => void (work = begin()) },
      function* () { yield }
    )
    expect(round.mesh.userData.round).toBeUndefined()
    const landed = load('aim9m')
    await new Promise((r) => setTimeout(r, 0))
    work!.next()
    await new Promise((r) => setTimeout(r, 0))
    expect(round.mesh.userData.round).toBeUndefined() // here, but not yet ready to be drawn at once
    expect(work!.next().done).toBe(true)
    await landed
    expect(round.mesh.userData.round).toBe('aim9m')
  })

  it('hangs a bomb by the model built for it, and fetches nothing for a kind without one', async () => {
    const fetched: string[] = []
    const sky = new THREE.Texture(), window = glaze(new THREE.MeshStandardMaterial()), pod = new THREE.Mesh(new THREE.BufferGeometry(), window as THREE.Material)
    const reflecting: THREE.Material[] = []
    const load = (built: Record<string, { url: string; points: unknown; far?: string }>, rounds_far: Record<string, THREE.Group> = {}, scene = new THREE.Group()) =>
      new Function(
        'THREE',
        'cfg',
        'rounds_far',
        'asset_bytes',
        'far_parse',
        'missile_protos',
        'missile_pending',
        'load_split',
        'hang_built',
        'aim9m_model_url',
        'amraam_model_url',
        'aim9m_points',
        'aim120c_points',
        'apply_stores',
        'ownship',
        'bandit',
        'remotes',
        'missiles',
        'mirror_mats',
        'mirror_env',
        'model_glazed',
        'round_whole',
        'round_joined',
        'present',
        `const running=false, loading=false; let missiles_coming=0;\n${declared('const MISSILE_URLS=')}\n${declared('for(const [kind,built] of Object.entries(hang_built))')}\n${lift('round_far')}\n${lift('far_paint')}\n${lift('init_missile_model')}\nreturn { init_missile_model, MISSILE_POINTS };`
      )(
        THREE,
        { shadows: true },
        rounds_far,
        async (url: string) => {
          fetched.push(url)
          return url
        },
        async (url: string) => {
          if (url.startsWith('broken')) throw new Error(url)
          return { scene }
        },
        {},
        {},
        async (url: string) => {
          fetched.push(url)
          return url.startsWith('litening') ? pod : new THREE.Group()
        },
        built,
        'aim9m.glb',
        'aim120c.glb',
        {},
        {},
        () => {},
        null,
        null,
        new Map(),
        [],
        reflecting,
        { texture: sky },
        glazed,
        WHOLE,
        joined,
        (url: string) => !url.startsWith('withheld/')
      ) as { init_missile_model: (kind: string) => Promise<void> | undefined; MISSILE_POINTS: Record<string, unknown> }
    const bare = load({})
    expect(bare.init_missile_model('blu111')).toBeUndefined()
    const points = { points: { length: 2.17, mount: [0, 0.139, 0] } }
    const built = load({ blu111: { url: 'blu111.glb', points } })
    await built.init_missile_model('blu111')
    expect(fetched).toEqual(['blu111.glb'])
    expect(built.MISSILE_POINTS.blu111).toBe(points)
    expect(load({ blu111: { url: 'withheld/blu111.glb', points } }).init_missile_model('blu111')).toBeUndefined() // nor for one this copy lacks (lib/held.ts)
    expect(fetched).toEqual(['blu111.glb'])
    expect(reflecting).toEqual([]) // a bomb has no glass
    // a targeting pod's windows reflect the sky the canopy does, each from a copy of its own that follows the sky as it changes
    await load({ 'litening-left': { url: 'litening-left.glb', points } }).init_missile_model('litening-left')
    expect(reflecting).toEqual([pod.material])
    expect(pod.material).not.toBe(window)
    expect((pod.material as THREE.MeshStandardMaterial).envMap).toBe(sky)
    // a distant stage of its own is fetched with it, and one that will not load leaves the full model at every range
    const scene = new THREE.Group()
    const part = new THREE.Mesh()
    part.name = 'pl15'
    const open = new THREE.Mesh()
    open.name = 'pl15_open'
    scene.add(part, open)
    const stages: Record<string, THREE.Group> = {}
    fetched.length = 0
    await load({ pl15: { url: 'pl15-new.glb', points, far: 'pl15-far-new.glb' } }, stages, scene).init_missile_model('pl15')
    expect(fetched.sort()).toEqual(['pl15-far-new.glb', 'pl15-new.glb'])
    expect(stages.pl15.children).toEqual([part])
    expect(stages.pl15_open.children).toEqual([open]) // and the one with its tail or wings out, where its file has one
    expect((part.material as THREE.MeshStandardMaterial).vertexColors).toBe(true)
    const none: Record<string, THREE.Group> = {}
    const without = load({ pl15: { url: 'pl15-new.glb', points, far: 'broken.glb' } }, none, scene)
    await without.init_missile_model('pl15')
    expect(none).toEqual({})
    expect(fetched).toContain('broken.glb')
  })

  it("dresses our own and the bandit's rounds at launch, by which missile they are", () => {
    for (const name of [
      'launch_missile',
      'launch_amraam',
      'launch_bandit_round',
    ])
      expect(lift(name), name).toMatch(
        /dress_round\(m\.mesh,(m\.)?record\.name,(st,entry|st,name|bandit,name)\);/
      )
    expect(engine).toMatch(
      /const missiles=\[\]; for\(let i=0;i<MSL_MAX;i\+\+\)\{ const m=holder\(new THREE\.Mesh\(missile_geo,missile_mat\)\);/
    )
  })
})

describe("a ship's round that leaves on a booster", () => {
  // the engine's own function, on the Standard Missile 6 as its points file and its record have it
  const points = JSON.parse(readFileSync(fileURLToPath(new URL('../assets/sm6.json', import.meta.url)), 'utf8')) as { points: { exit: number[] }; terminal: { exit: number[] } }
  const burn = boost('sm6')
  function flight(launch: object[], playback: object | null = null) {
    const falling: { piece: THREE.Object3D; vel: THREE.Vector3 }[] = [], scene = new THREE.Group(), clock = { now: 100 }
    const booster = new Function(
      'THREE', 'MISSILE_POINTS', 'playback', 'sailing', 'ship_batteries', 'missile_boost', 'scene', 'falling', 'clock', 'SHOTS',
      `${declared('const dart_boosters=')}\n${lift('dart_booster')}
      return dart_booster;`.replace(/playback_clock|carrier_time/g, 'clock.now')
    )(THREE, { sm6: points, aim120c: {} }, playback, [{ number: 1, reel: { battery: { launch } } }], new Map([[1, { launch }]]), boost, scene, falling, clock, 32768) as (group: THREE.Object3D, d: object) => void
    const round = (name = 'sm6') => {
      const group = new THREE.Group(), model = new THREE.Group(), part = new THREE.Mesh(new THREE.BoxGeometry(1.7, 0.5, 0.5))
      part.name = 'booster'
      part.position.x = -1.657
      model.add(part)
      group.add(model)
      Object.assign(group.userData, { round: name, model })
      return { group, part }
    }
    return { booster, falling, scene, clock, round }
  }
  const dart = { ship: 1, number: 32769, store: 'sm6', velocity: [0, 600, 0] }

  it('carries it until its first burn ends, and lets it fall once, from where it was', () => {
    for (const replay of [null, {}]) {
      const { booster, falling, scene, clock, round } = flight([{ from: 'cells_aft', number: 49, time: 100, round: 32769 }], replay), { group, part } = round()
      group.position.set(0, 1500, 0)
      group.quaternion.setFromUnitVectors(new THREE.Vector3(1, 0, 0), new THREE.Vector3(0, 1, 0))
      clock.now = 100 + burn - 0.1
      booster(group, dart)
      expect([part.visible, group.userData.bare, falling.length]).toEqual([true, undefined, 0])
      clock.now = 100 + burn + 0.1
      booster(group, dart)
      expect([part.visible, group.userData.bare, falling.length]).toEqual([false, points.terminal, 1])
      const at = falling[0].piece.getWorldPosition(new THREE.Vector3())
      expect(at.distanceTo(new THREE.Vector3(0, 1500 - 1.657, 0))).toBeLessThan(1e-6)
      expect([falling[0].piece.visible, falling[0].piece.parent, falling[0].vel.y > 500]).toEqual([true, scene, true])
      booster(group, dart)
      expect(falling).toHaveLength(1)
    }
  })

  it('has none left where the launch was not heard of, or where a replay is moved past its fall', () => {
    const unheard = flight([]), one = unheard.round()
    unheard.booster(one.group, dart)
    expect([one.part.visible, unheard.falling.length]).toEqual([false, 0])
    const moved = flight([{ from: 'cells_aft', number: 49, time: 100, round: 32769 }], {}), two = moved.round()
    moved.booster(two.group, dart)
    moved.clock.now = 100 + burn + 8
    moved.booster(two.group, dart)
    expect([two.part.visible, moved.falling.length]).toEqual([false, 0])
  })

  it('is drawn afresh for each round a slot of the pool shows, and leaves one without a booster alone', () => {
    const { booster, clock, round } = flight([{ from: 'cells_aft', number: 49, time: 100, round: 32769 }, { from: 'cells_aft', number: 50, time: 106, round: 32770 }]), { group, part } = round()
    clock.now = 107
    booster(group, dart)
    expect(part.visible).toBe(false)
    booster(group, { ...dart, number: 32770 })
    expect([part.visible, group.userData.bare]).toEqual([true, undefined])
    const plain = round('aim120c')
    plain.group.userData.bare = points.terminal
    booster(plain.group, { ...dart, store: '120c' })
    expect([plain.part.visible, plain.group.userData.bare]).toEqual([true, undefined])
  })

  it('burns from its own nozzle once the booster has gone', () => {
    const at = (bare: object | undefined) => {
      let exit = 0
      new Function('camera', 'MOTOR_EXIT', 'motor_seen', 'round_flame', 'round_stage', 'group', `${lift('round_judge')}\n round_judge(group,0,true)`)(
        { position: new THREE.Vector3() }, { sm6: points.points.exit[0] }, () => 1, (_: object, from: number) => (exit = from), () => {}, { position: new THREE.Vector3(), userData: { round: 'sm6', bare } })
      return exit
    }
    expect([at(undefined), at(points.terminal)]).toEqual([points.points.exit[0], points.terminal.exit[0]])
  })
})
