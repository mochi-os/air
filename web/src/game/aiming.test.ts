// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readdirSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import * as aiming from './aiming'
import * as delivery from './delivery'
import * as jdam from './jdam'
import * as pipper from './pipper'
import * as stores from './stores'

// Air-to-ground aiming (#21): the pure module's answers, then the engine's
// solution, designation and HUD symbology lifted from its source and run
// against stand-ins and a real camera, as bomb.test.ts and ground.test.ts do.

const D2R = Math.PI / 180
const FEET = 0.3048
const program = (over: Partial<delivery.Program> = {}): delivery.Program => ({ ...delivery.standard(), ...over })
function near(a: aiming.Point, b: aiming.Point, digits = 6): void {
  expect(a.x).toBeCloseTo(b.x, digits)
  expect(a.y).toBeCloseTo(b.y, digits)
  expect(a.z).toBeCloseTo(b.z, digits)
}

describe('the delivery the HUD works', () => {
  it('is the program\'s own, and AUTO for a CCIP program with a target designated off its cross (the DCS guide)', () => {
    expect(aiming.mode(program(), undefined)).toBe('ccip')
    expect(aiming.mode(program(), 'ccip')).toBe('auto')
    expect(aiming.mode(program(), 'radar')).toBe('ccip')
    expect(aiming.mode(program({ mode: 'auto' }), undefined)).toBe('auto')
    expect(aiming.mode(program({ mode: 'manual' }), 'ccip')).toBe('manual')
  })
})

describe('AUTO\'s solution', () => {
  const position = { x: 0, y: 1000, z: 0 }
  const velocity = { x: 0, y: 0, z: 200 }
  it('lets the first bomb fall half the train short of the target', () => {
    expect(aiming.lead(program())).toBe(0)
    expect(aiming.lead(program({ quantity: 4, interval: 100 }))).toBeCloseTo(1.5 * 100 * FEET, 9)
    expect(aiming.lead(program({ quantity: 4, multiple: 2, interval: 100 }))).toBeCloseTo(0.5 * 100 * FEET, 9)
    expect(aiming.lead(program({ quantity: 5, multiple: 2, interval: 100 }))).toBeCloseTo(100 * FEET, 9) // three releases, the last of one
  })
  it('times the release by the impact carried along the track to the target, and steers its bearing onto the target\'s', () => {
    expect(aiming.solve(program(), position, velocity, { x: 0, y: 0, z: 3000 }, { x: 0, y: 0, z: 5000 })).toEqual({ go: 10, steer: 0, command: 0, range: 5000 })
    const aside = aiming.solve(program(), position, velocity, { x: 0, y: 0, z: 3000 }, { x: 500, y: 0, z: 5000 })!
    expect(aside.go).toBeCloseTo(10, 9)
    expect(aside.steer).toBeCloseTo(Math.atan2(500, 5000), 9)
    expect(aside.command).toBeCloseTo(Math.atan2(500, 5000), 9)
    const drifting = aiming.solve(program(), position, velocity, { x: 300, y: 0, z: 3000 }, { x: 0, y: 0, z: 5000 })!   // a crosswind carrying the impact off the track
    expect(drifting.steer).toBeCloseTo(-Math.atan2(300, 3000), 9)
    expect(drifting.command).toBe(0)
    expect(aiming.solve(program(), position, velocity, { x: 0, y: 0, z: 3000 }, { x: 0, y: 0, z: 2000 })!.go).toBeCloseTo(-5, 9) // past the point
    expect(aiming.solve(program({ quantity: 3 }), position, velocity, { x: 0, y: 0, z: 3000 }, { x: 0, y: 0, z: 5000 })!.go).toBeCloseTo((2000 - 100 * FEET) / 200, 9)
    expect(aiming.solve(program(), position, { x: 0, y: -50, z: 0 }, { x: 0, y: 0, z: 0 }, { x: 0, y: 0, z: 5000 })).toBeNull() // no ground speed
  })
  it('steers within 90° of the flight path, and lets the train go at the time the solution gives', () => {
    const at = (command: number) => ({ go: 3, steer: 0, command, range: 1000 })
    expect([aiming.steered(at(Math.PI / 2)), aiming.steered(at(-Math.PI / 2)), aiming.steered(at(Math.PI / 2 + 1e-3))]).toEqual([true, true, false])
    expect(aiming.due(null, 5)).toBeNull()
    expect(aiming.due(at(0), 5)).toBe(8)
    expect(aiming.due(at(2), 5)).toBeNull()
    expect(aiming.wrap(1.5 * Math.PI)).toBeCloseTo(-Math.PI / 2, 9)
  })
  it('brings the release cue down the ASL over the last ANTICIPATION seconds', () => {
    const at = (go: number) => aiming.cue({ go, steer: 0, command: 0, range: 1000 })
    expect([at(-0.01), at(0), at(4), at(aiming.ANTICIPATION), at(aiming.ANTICIPATION + 0.01)]).toEqual([null, 0, 4, aiming.ANTICIPATION, null])
  })
})

describe('the pull-up cue, DUD, the AUTO reticle and the countdown', () => {
  it('stands the pull-up cue a degree under the velocity vector for each PULLUP.rate metres of clearance, at most PULLUP.most either way', () => {
    expect(aiming.pullup(2 * aiming.PULLUP.rate, false)).toEqual({ below: 2, breakaway: false })
    expect(aiming.pullup(0, false)).toEqual({ below: 0, breakaway: false })
    expect(aiming.pullup(Infinity, false)).toEqual({ below: aiming.PULLUP.most, breakaway: false })
    expect(aiming.pullup(-2 * aiming.PULLUP.rate, false)).toEqual({ below: -2, breakaway: true })
    expect(aiming.pullup(-1e9, false)).toEqual({ below: -aiming.PULLUP.most, breakaway: true })
  })
  it('puts the velocity vector under it, with the breakaway X, when the recovery meets the ground', () => {
    expect(aiming.pullup(300, true)).toEqual({ below: -1, breakaway: true })
    expect(aiming.pullup(-1e9, true)).toEqual({ below: -aiming.PULLUP.most, breakaway: true })
  })
  it('shows DUD when the fuze would not arm or the program cannot release', () => {
    expect([aiming.dud(true, true), aiming.dud(false, true), aiming.dud(true, false)]).toEqual([false, true, true])
  })
  it('keeps the AUTO reticle on the velocity vector, or DEPRESSION under the horizon when that is lower', () => {
    expect(aiming.reticle(-0.5)).toBe(-0.5)
    expect(aiming.reticle(0)).toBe(-aiming.DEPRESSION)
    expect(aiming.reticle(0.2)).toBe(-aiming.DEPRESSION)
  })
  it('counts whole seconds down to the impact, then nothing', () => {
    expect([aiming.remaining(102.1, 100), aiming.remaining(102, 100), aiming.remaining(100, 100), aiming.remaining(99, 100)]).toEqual([3, 2, null, null])
  })
})

describe('the A/G gun\'s solution', () => {
  const muzzle = { x: 0, y: 1000, z: 0 }
  const own = { x: 0, y: 0, z: 200 }
  const dive = (degrees: number) => ({ x: 0, y: -Math.sin(degrees * D2R), z: Math.cos(degrees * D2R) })
  it('flies a round as the director gunsight and the server do: the burst the pipper says arrives where the round is', () => {
    near(aiming.round(muzzle, dive(10), own, 0, 1000), muzzle)
    for (const t of [0.5, 1.5, 3]) {
      const p = aiming.round(muzzle, dive(10), own, t, 1000)
      const back = pipper.impact(muzzle, dive(10), own, p, { x: 0, y: 0, z: 0 }, 1000)
      near(back.point, p)
      expect(back.seconds).toBeCloseTo(t, 6)
    }
  })
  it('meets the ground the aiming takes at its slant from the muzzle, IN RNG while the round is still alive there', () => {
    const close = aiming.shot(muzzle, dive(20), own, 300, 1000)
    expect(close.point.y).toBeCloseTo(700, 6)
    expect(close.slant).toBeCloseTo(Math.hypot(close.point.x - muzzle.x, close.point.y - muzzle.y, close.point.z - muzzle.z), 6)
    near(aiming.round(muzzle, dive(20), own, close.time, 1000), close.point)
    expect(close).toMatchObject({ range: true, beyond: false })
    const far = aiming.shot(muzzle, dive(30), own, 2000, 1000)
    expect(far.point.y).toBeCloseTo(-1000, 6)
    expect(far.time).toBeGreaterThan(pipper.LIFE)
    expect(far).toMatchObject({ range: false, beyond: false })
  })
  it('stands at SLANT.most over ground it does not meet', () => {
    const s = aiming.shot(muzzle, dive(5), own, 1e6, 1000)
    expect(s.slant).toBeCloseTo(aiming.SLANT.most, 3)
    expect(s).toMatchObject({ range: false, beyond: true })
  })
  it('stands at a slant asked for, the ground notwithstanding: the cage\'s 5,000 ft and HOT GUN\'s 2,000 ft', () => {
    for (const slant of [aiming.SLANT.hot, aiming.SLANT.caged]) {
      const s = aiming.shot(muzzle, dive(5), own, 10, 1000, slant)
      expect(s.slant).toBeCloseTo(slant, 6)
      near(aiming.round(muzzle, dive(5), own, s.time, 1000), s.point)
      expect(s.beyond).toBe(false)
    }
    expect(aiming.SLANT).toEqual({ most: 23000 * FEET, caged: 5000 * FEET, hot: 2000 * FEET })
  })
})

describe('a rocket\'s shot', () => {
  const from = { x: 100, y: 1000, z: 0 }
  it('stands where the core has it come down, in range as far as it is worth firing, and beyond with no ground inside the reticle\'s 23,000 ft', () => {
    expect(aiming.strike(from, { x: 100, y: 0, z: 3000 }, 9, 6000)).toEqual({ point: { x: 100, y: 0, z: 3000 }, time: 9, slant: Math.hypot(1000, 3000), range: true, beyond: false })
    expect(aiming.strike(from, { x: 100, y: 1000, z: 5999 }, 15, 6000)).toMatchObject({ range: true, beyond: false })
    expect(aiming.strike(from, { x: 100, y: 1000, z: 6001 }, 15, 6000)).toMatchObject({ range: false, beyond: false })
    expect(aiming.strike(from, { x: 100, y: 1000, z: aiming.SLANT.most }, 20, 8000)).toMatchObject({ range: false, beyond: true }) // however far it is worth firing
    expect(aiming.strike(from, { x: 100, y: 1000, z: aiming.SLANT.caged }, 3, 6000, aiming.SLANT.caged)).toMatchObject({ range: true, beyond: false })
  })
})

// The engine's half, lifted.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = source.indexOf(`function ${name}(`)
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}
const declarations = source.slice(source.indexOf('\nconst AIM_EVERY='), source.indexOf('\nfunction aim_mode(')) +
  source.slice(source.indexOf('\nconst LASER_JOINTS='), source.indexOf('\nfunction lasing_at(')) + ';\n' // the arm switch's joint names and pit_lasing, which lasing_at reads; terminated, since what follows is joined on by a space
const NAMES = ['aim_mode', 'aim_update', 'aim_solve', 'rocket_solve', 'rocket_range', 'aim_target', 'aim_point', 'aim_level', 'aim_ranging', 'aim_shot', 'aim_released', 'aim_reticle_line', 'hud_ground', 'hud_designate', 'hud_slew',
  'hud_aiming', 'hud_reticle', 'hud_pipper', 'hud_bombing', 'hud_crossed', 'aim_breakaway', 'agr_line', 'designation_line', 'proj_point', 'proj_dir', 'hud_room', 'hud_edge', 'guided_solve', 'guided_target', 'guided_salvo', 'guided_cue',
  'lasing_at', 'lasing_spot']
const STRIKE = { 2: { fixture: 'pylon', stores: ['blu111'] }, 3: { fixture: 'pylon', stores: ['blu111'] }, 7: { fixture: 'pylon', stores: ['blu111'] }, 8: { fixture: 'pylon', stores: ['blu111'] } }
// The HUD: 800 px square, a 40° view, its field a square 600 px across round the centre.
const harness = `const HW=800, HH=800, FOV=40, ppd=HH/FOV, FIELD=[{ a:[100,100], nx:1, ny:0 },{ a:[700,100], nx:-1, ny:0 },{ a:[100,100], nx:0, ny:1 },{ a:[100,700], nx:0, ny:-1 }];
  const camera=new THREE.PerspectiveCamera(FOV,1,0.1,1e7), _p=new THREE.Vector3(), _q=new THREE.Quaternion(), _hud_eye=new THREE.Vector3(), _hud_edge_at=[0,0];
  const _agr_line=new THREE.Vector3(), _aim_muzzle=new THREE.Vector3(), _aim_reticle=new THREE.Vector3();
  const _aim_edge={ at:[0,0], limited:false }, _aim_point=new THREE.Vector3(), _aim_dir=new THREE.Vector3(), _aim_at=[0,0], _aim_to=[0,0], _aim_end=[0,0];
  let aim_framed=false, aim_caged=false, SURFACE=true, master="ag", sim_time=100, ddi_dirty=false, glance=0, agr=null, baro=0, silent=false, fall=null;
  const D2R=Math.PI/180, muzzle_at=()=>({ x:0, y:0, z:0 }), _aim_line=null, gun_line=(st)=>st.fwd;
  const ownship={ pos:new THREE.Vector3(0,1000,0), fwd:new THREE.Vector3(0,0,1), up:new THREE.Vector3(0,1,0), velx:0, vely:0, velz:200, grounded:false, loadout:stores.normalize(STRIKE) };
  const loadout=()=>ownship.loadout, surfaced=()=>SURFACE&&master==="ag";
  const nav={ designation:null, auto:false }, error={ x:0, z:0 };
  const pod={ laser:{ armed:true, training:false, firing:true, code:1688 } };   // the laser on and the trigger pulled: what a designation alone does NOT mean
  let PIT_NEW_POINTS={ joints:{ sensor_laser:{ drive:"cockpit.sensor_laser" } } };   // the loaded cockpit's points: pit_lasing asks whether this one has an arm switch
  const navigate={ place:()=>({ x:ownship.pos.x+error.x, z:ownship.pos.z+error.z }) }, nav_sense=()=>({});
  const sms_delivery=delivery.fresh(), sms_guided=jdam.fresh(), stores_ordnance=stores.ORDNANCE, stores_mnemonic=stores.mnemonic, stores_captive=stores.captive, stores_rockets=stores.rockets, stores_reach=stores.reach;
  const theatre={ frame:{ altitude:(p)=>p.y } }, baro_error=()=>baro;
  const RADAR={ surface:true, silent:()=>silent }, radar_own=()=>null, sunk=()=>false, ground_height=()=>0;
  const radar_range=(own,fwd,line)=>line.y<0?ownship.pos.y/-line.y:null;   // flat ground at sea level
  const predicted=[], flight_bomb_predict=(...asked)=>{ predicted.push(asked); return fall; };
  const body_offset=(st,x,y,z,out)=>out.copy(st.pos);
  const ops=[], hctx={ beginPath(){}, closePath(){}, stroke(){}, fill(){ ops.push(["fill"]); }, setLineDash(d){ ops.push(["dash",...d]); }, moveTo(x,y){ ops.push(["move",x,y]); }, lineTo(x,y){ ops.push(["line",x,y]); },
    arc(x,y,r,a,b){ ops.push(["arc",x,y,r,a,b]); }, lineWidth:1, strokeStyle:"", fillStyle:"" };
  const look=()=>{ camera.position.copy(ownship.pos); camera.lookAt(_p.copy(ownship.pos).add(ownship.fwd)); camera.updateMatrixWorld(); };
  const project=(p)=>{ look(); return proj_point(new THREE.Vector3(p.x,p.y,p.z),[0,0]); };
  const toward=(d)=>{ look(); return proj_dir(new THREE.Vector3(d.x,d.y,d.z).normalize(),[0,0]); };
  const draw=()=>{ look(); ops.length=0; const bore=proj_dir(ownship.fwd,[0,0]), fpm=proj_dir(new THREE.Vector3(ownship.velx,ownship.vely,ownship.velz).normalize(),[0,0]);
    hud_aiming(hctx,"g",bore,fpm,FIELD,ppd,1); return { ops:ops.slice(), bore, fpm, framed:aim_framed }; };
  const select=()=>delivery.select(sms_delivery,ownship.loadout,"blu111");
  const load=(mode="ccip",pod="lau61")=>{ ownship.loadout=stores.normalize({ 2:{ fixture:"bru33", stores:[pod,""] }, 3:{ fixture:"pylon", stores:["blu111"] } }); delivery.select(sms_delivery,ownship.loadout,pod); delivery.aim(sms_delivery,mode); };
  const guide=()=>{ ownship.loadout=stores.normalize({ 2:{ fixture:"pylon", stores:["gbu38"] }, 8:{ fixture:"pylon", stores:["gbu38"] } }); delivery.select(sms_delivery,ownship.loadout,"gbu38"); jdam.power(sms_guided,"gbu38",0); };`
function run<T>(body: string): T {
  return new Function('THREE', 'delivery', 'aiming_lib', 'stores', 'STRIKE', 'jdam', `${harness} ${declarations} ${NAMES.map(lift).join('\n')} ${body}`)(THREE, delivery, aiming, stores, STRIKE, jdam) as T
}
const FALL = '{ impact:{ x:0, y:0, z:4000 }, time:12, armed:true, clear:500, low:false }'
type Op = [string, ...number[]]
interface Drawn { ops: Op[]; bore: number[]; fpm: number[]; framed: boolean }
const has = (ops: Op[], op: Op, digits = 6) => ops.some((o) => o[0] === op[0] && o.length === op.length && op.slice(1).every((v, i) => Math.abs((o[i + 1] as number) - (v as number)) < 10 ** -digits))
// arcs: the centres of the arcs drawn, a reticle's twelve ticks and its pipper
const centres = (ops: Op[]) => ops.filter((o) => o[0] === 'arc').map((o) => [o[1], o[2]])

// The Maverick, the HARM and the Harpoon are only carried so far, so there is nothing to aim: a name, crossed out, is all the HUD shows
describe.each([['lau117', 'agm65e'], ['lau118', 'agm88'], ['pylon', 'agm84d']])('a missile on the %s selected', (fixture, missile) => {
  const carry = `ownship.loadout=stores.normalize({ 2:{ fixture:"${fixture}", stores:["${missile}"] } }); delivery.select(sms_delivery,ownship.loadout,"${missile}"); aim_update();`
  it('has no fall worked out, no reticle and no delivery block', () => {
    const r = run<{ a: { mode: string; kind: string }; predicted: unknown[]; ops: Op[]; block: unknown }>(`${carry} return { a:aiming, predicted, ops:draw().ops, block:hud_bombing() };`)
    expect([r.a.mode, r.a.kind, r.predicted, centres(r.ops), r.block]).toEqual(['captive', missile, [], [], null])
  })
  it('still shows a designated target', () => {
    const r = run<Drawn>(`${carry} nav.designation={ x:0, z:3000, elevation:900, stage:"tgt", sensor:"radar" }; aiming_at=-1e9; aim_update(); return draw();`)
    expect(r.ops.filter((o) => o[0] === 'line')).toHaveLength(3) // the diamond
  })
  it('has its name crossed out, corner to corner', () => {
    const drawn = run<unknown[]>(`const seen=[]; hud_crossed({ measureText:()=>({ width:30, actualBoundingBoxAscent:6, actualBoundingBoxDescent:5 }), fillText:(...a)=>seen.push(a), beginPath(){}, stroke(){ seen.push("stroke"); }, moveTo:(...a)=>seen.push(a), lineTo:(...a)=>seen.push(a) },"MAV",100,200); return seen;`)
    expect(drawn).toEqual([['MAV', 100, 200], [82, 192], [118, 207], [118, 192], [82, 207], 'stroke'])
  })
})

describe('the solution the engine works out', () => {
  it('works CCIP out over the sea the barometric altitude places (BARO), asking the core for the priority station\'s fall', () => {
    const r = run<{ a: { mode: string; level: unknown; fall: unknown }; predicted: unknown[][]; station: number }>(`select(); baro=100; fall=${FALL}; aim_update();
      return { a:aiming, predicted, station:delivery.priority(sms_delivery,ownship.loadout) };`)
    expect(r.a.mode).toBe('ccip')
    expect(r.a.level).toEqual({ altitude: -100 * FEET, source: 'BARO' })
    expect(r.predicted).toEqual([[`blu111${r.station}`, 'nose', 'instant', 'free', -100 * FEET]])
    expect(r.station).toBeGreaterThan(0)
  })
  it('ranges CCIP with AGR along the line to its last impact while the TDC is at the HUD (RDR)', () => {
    const r = run<unknown[]>(`select(); hud_priority=true; fall={ impact:{ x:0, y:0, z:3000 }, time:12, armed:true, clear:500, low:false };
      aim_update(); const first=aiming.level; agr={ range:Math.hypot(1000,3000)*0.9 }; sim_time+=0.06; aim_update(); return [first, aiming.level];`)
    expect(r[0]).toMatchObject({ source: 'BARO' }) // nothing ranged before the first impact
    expect((r[0] as { altitude: number }).altitude).toBeCloseTo(0, 9)
    expect((r[1] as { source: string }).source).toBe('RDR')
    expect((r[1] as { altitude: number }).altitude).toBeCloseTo(100, 6)
  })
  it('commands AGR for CCIP alone: a bomb or the gun in CCIP with the TDC at the HUD', () => {
    const ranging = (setup: string) => run<boolean>(`${setup}; return aim_ranging();`)
    expect(ranging('select(); hud_priority=true')).toBe(true)
    expect(ranging('select()')).toBe(false)
    expect(ranging('select(); hud_priority=true; delivery.current(sms_delivery).mode="auto"')).toBe(false)
    expect(ranging('select(); hud_priority=true; nav.designation={ x:0, z:5000, elevation:0, stage:"tgt", sensor:"ccip" }')).toBe(false) // AUTO on the CCIP designation
    expect(ranging('select(); hud_priority=true; master="nav"')).toBe(false)
    expect(ranging('delivery.gun(sms_delivery); hud_priority=true')).toBe(true)
    expect(ranging('delivery.gun(sms_delivery); delivery.aim(sms_delivery,"manual"); hud_priority=true')).toBe(false)
  })
  it('works the solution out every AIM_EVERY seconds, and drops it, the countdown, the TDC at the HUD and the cage outside A/G', () => {
    const r = run<unknown[]>(`select(); fall=${FALL}; aim_update(); const first=aiming; sim_time=100.04; aim_update(); const same=aiming===first; sim_time=100.06; aim_update(); const fresh=aiming!==first;
      aim_released(); const counting=!!aiming_fallen; hud_priority=true; aim_caged=true; master="nav"; aim_update(); return [same, fresh, counting, aiming, aiming_fallen, hud_priority, aim_caged];`)
    expect(r).toEqual([true, true, true, null, null, false, false])
    expect(run(`select(); fall=${FALL}; aim_update(); aim_released(); sim_time+=12; aim_update(); return aiming_fallen;`)).toBeNull() // the countdown done at the impact
  })
  it('solves nothing on the ground or with nothing selected, and asks the core nothing in MAN', () => {
    expect(run(`select(); fall=${FALL}; ownship.grounded=true; aim_update(); return aiming;`)).toBeNull()
    expect(run(`fall=${FALL}; aim_update(); return aiming;`)).toBeNull()
    expect(run(`select(); fall=${FALL}; delivery.current(sms_delivery).mode="manual"; aim_update(); return [aiming.mode, aiming.fall, predicted.length];`)).toEqual(['manual', null, 0])
  })
  it('enters AUTO on a target designated off the CCIP cross, laid where the INS places the jet, and solves for it', () => {
    const r = run<{ mode: string; target: unknown; level: unknown; auto: unknown; expected: unknown; predicted: unknown[][] }>(`select(); error.x=100; fall={ impact:{ x:0, y:20, z:3000 }, time:12, armed:true, clear:500, low:false };
      nav.designation={ x:500, z:5000, elevation:20, stage:"tgt", sensor:"ccip" }; aim_update();
      return { ...aiming, predicted, expected:aiming_lib.solve(delivery.current(sms_delivery),ownship.pos,{ x:0, y:0, z:200 },fall.impact,{ x:400, y:20, z:5000 }) };`)
    expect(r.mode).toBe('auto')
    expect(r.target).toEqual({ point: { x: 400, y: 20, z: 5000 }, elevation: 20 })
    expect(r.level).toEqual({ altitude: 20, source: '' })
    expect(r.predicted[0][4]).toBe(20)
    expect(r.auto).toEqual(r.expected)
    expect(run(`select(); fall=${FALL}; nav.designation={ x:500, z:5000, elevation:20, stage:"tgt", sensor:"radar" }; aim_update(); return [aiming.mode, aiming.target];`)).toEqual(['ccip', null])
  })
  it('solves the gun as the A/G weapon: CCIP over the level the aiming takes, at 5,000 ft with the cage, nothing to fly in MAN', () => {
    const r = run<{ gun: boolean; mode: string; shot: aiming.Shot; caged: aiming.Shot }>(`delivery.gun(sms_delivery); ownship.vely=-200*Math.tan(20*D2R); ownship.fwd.set(0,-Math.sin(20*D2R),Math.cos(20*D2R));
      aim_update(); const a=aiming; aim_caged=true; aiming_at=-1e9; aim_update(); return { ...a, caged:aiming.shot };`)
    expect([r.gun, r.mode]).toEqual([true, 'ccip'])
    expect(r.shot.point.y).toBeCloseTo(0, 6)
    expect(r.caged.slant).toBeCloseTo(aiming.SLANT.caged, 6)
    expect(run('delivery.gun(sms_delivery); delivery.aim(sms_delivery,"manual"); delivery.enter(sms_delivery,"RTCL",30); aim_update(); return [aiming.mode, aiming.shot, aiming.reticle];')).toEqual(['manual', null, 30])
    expect(run('select(); delivery.gun(sms_delivery); fall=' + FALL + '; aim_update(); return [aiming.gun, aiming.mode];')).toEqual([undefined, 'ccip']) // HOT GUN: the bomb's
  })
  it('ranges the gun\'s CCIP along the line to its rounds\' impact, and nothing over ground they do not meet', () => {
    const line = run<number[]>(`delivery.gun(sms_delivery); hud_priority=true; ownship.fwd.set(0,-Math.sin(20*D2R),Math.cos(20*D2R)); aim_update(); const l=agr_line(), p=aiming.shot.point;
      return [l.x, l.y, l.z, ...new THREE.Vector3(p.x,p.y-1000,p.z).normalize().toArray()];`)
    for (let k = 0; k < 3; k++) expect(line[k]).toBeCloseTo(line[k + 3], 9)
    expect(run('delivery.gun(sms_delivery); hud_priority=true; aiming={ gun:true, mode:"ccip", shot:{ point:{ x:0, y:0, z:7000 }, beyond:true } }; return agr_line();')).toBeNull()
  })
})

describe('the rockets\' aiming', () => {
  const DOWN = '{ impact:{ x:0, y:0, z:3000 }, time:9, armed:true, clear:500, low:false }'
  it('works CCIP out from the pod next to fire, over the level the aiming takes, no further than the reticle ranges, or at the cage\'s 5,000 ft', () => {
    const r = run<{ a: Record<string, unknown>; predicted: unknown[][] }>(`load(); baro=100; fall=${DOWN}; aim_update(); const a=aiming; aim_caged=true; aiming_at=-1e9; aim_update(); return { a, predicted };`)
    expect(r.a).toMatchObject({ mode: 'ccip', rocket: true, kind: 'lau61', fall: null, auto: null, level: { altitude: -100 * FEET, source: 'BARO' } })
    expect(r.a.shot).toEqual({ point: { x: 0, y: 0, z: 3000 }, time: 9, slant: Math.hypot(1000, 3000), range: true, beyond: false })
    expect(r.predicted).toEqual([aiming.SLANT.most, aiming.SLANT.caged].map((slant) => ['lau612c', 'nose', 'off', 'free', -100 * FEET, slant]))
  })
  it('asks the core nothing in MAN, and stands on nothing the core has no answer for', () => {
    expect(run(`load("manual"); fall=${DOWN}; aim_update(); return [aiming.mode, aiming.rocket, aiming.shot, predicted.length];`)).toEqual(['manual', true, null, 0])
    expect(run('load(); aim_update(); return [aiming.mode, aiming.shot];')).toEqual(['ccip', null])
  })
  it('ranges with AGR along the line to the pipper with the TDC at the HUD', () => {
    expect(run(`load(); hud_priority=true; fall=${DOWN}; aim_update(); const l=agr_line(); return [aim_ranging(), l.z/l.y];`)).toEqual([true, expect.closeTo(-3, 9)])
    expect(run('load("manual"); hud_priority=true; return aim_ranging();')).toBe(false)
  })
  it('designates the pipper\'s point on the ground and stays in CCIP, and nothing caged, or with no ground in reach', () => {
    const r = run<unknown[]>(`load(); fall={ impact:{ x:0, y:0, z:4000 }, time:9, armed:true, clear:500, low:false }; aim_update(); const framed=draw().framed; hud_designate(); const d=nav.designation; aim_update(); return [framed, d, aiming.mode, aiming.target];`)
    expect(r).toEqual([true, expect.objectContaining({ x: 0, z: 4000, stage: 'tgt', sensor: 'ccip' }), 'ccip', null])
    for (const setup of ['aim_caged=true', `fall.impact.z=${aiming.SLANT.most}`])
      expect(run(`load(); fall={ impact:{ x:0, y:0, z:4000 }, time:9, armed:true, clear:500, low:false }; ${setup}; aim_update(); const framed=draw().framed; hud_designate(); return [framed, nav.designation];`), setup).toEqual([true, null])
  })
  it('writes IN RNG over CCIP with the pipper\'s point in range, or SHOOT with a designated target in range, and MAN with its mils', () => {
    const cue = (far: number, target = 0, pod = 'lau61') => run<{ first: string; second: string }>(`load("ccip","${pod}"); fall={ impact:{ x:0, y:0, z:${far} }, time:9, armed:false, clear:-10, low:true }; ${target ? `nav.designation={ x:0, z:${target}, elevation:0, stage:"tgt", sensor:"radar" };` : ''} aim_update(); return hud_bombing();`)
    expect([cue(3000), cue(6500)]).toEqual([{ first: 'IN RNG', second: 'CCIP', dud: 0 }, { first: '', second: 'CCIP', dud: 0 }])
    expect([cue(3000, 5000).first, cue(6500, 5000).first, cue(3000, 7000).first]).toEqual(['SHOOT', 'SHOOT', ''])
    expect([cue(6500, 0, 'lau10').first, cue(3000, 7000, 'lau10').first, cue(3000, 8000, 'lau10').first]).toEqual(['IN RNG', 'SHOOT', '']) // a Zuni reaches further
    expect(run(`load("manual"); delivery.enter(sms_delivery,"RTCL",30); nav.designation={ x:0, z:3000, elevation:0, stage:"tgt", sensor:"radar" }; aim_update(); return hud_bombing();`)).toEqual({ first: '', second: 'MAN 30', dud: 0 })
    expect(run(`load(); fall={ impact:{ x:0, y:0, z:3000 }, time:9, armed:false, clear:-10, low:true }; aim_update(); aim_released(); return [aim_breakaway(), aiming_fallen];`)).toEqual([false, null]) // a bomb's cues, not a rocket's
  })
  it('draws the gun\'s reticle on the pipper\'s point with its range bar, and RTCL mils under the boresight in MAN', () => {
    const r = run<Drawn & { at: number[] }>('load(); fall={ impact:{ x:0, y:0, z:4000 }, time:9, armed:true, clear:500, low:false }; aim_update(); return { ...draw(), at:project(fall.impact) };')
    const bar = r.ops.find((o) => o[0] === 'arc' && (o[4] as number) === -Math.PI / 2)!
    expect([bar[1], bar[2]]).toEqual([r.at[0], r.at[1]])
    expect(bar[5]).toBeCloseTo(-Math.PI / 2 + (Math.hypot(1000, 4000) / FEET / 24000) * 2 * Math.PI, 9)
    expect(centres(r.ops)).toHaveLength(14)
    expect(r.ops.some((o) => o[0] === 'line')).toBe(false) // no cross, line to the impact or pull-up cue
    const manual = run<Drawn & { at: number[] }>('load("manual"); delivery.enter(sms_delivery,"RTCL",30); aim_update(); return { ...draw(), at:toward({ x:0, y:-Math.sin(0.03), z:Math.cos(0.03) }) };')
    expect(centres(manual.ops)).toHaveLength(13)
    for (const [x, y] of centres(manual.ops)) expect([x, y]).toEqual([expect.closeTo(manual.at[0], 6), expect.closeTo(manual.at[1], 6)])
  })
  it('names RKT with the rockets left, where the gun\'s rounds are', () => {
    expect(source).toMatch(/if\(surfaced\(\)&&aiming&&aiming\.rocket\)\{ hctx\.fillText\("RKT",cx,ly-0\.75\*ppdv\); hctx\.fillText\(String\(delivery\.count\(ownship\.loadout\|\|loadout\(\),aiming\.kind,ownship\.aircraft\)\),cx,ly\); \}/)
  })
})

describe('the HUD\'s designations', () => {
  it('designates CCIP\'s impact inside the field, entering AUTO, laid on the position the INS keeps; nothing with the cross off the field', () => {
    const r = run<unknown[]>(`select(); error.x=100; fall=${FALL}; aim_update(); draw(); hud_designate(); const d=nav.designation; aim_update(); return [d, aiming.mode, aiming_at];`)
    expect(r[0]).toMatchObject({ x: 100, z: 4000, stage: 'tgt', sensor: 'ccip' })
    expect((r[0] as { elevation: number }).elevation).toBeCloseTo(0, 9)
    expect(r[1]).toBe('auto')
    expect(run(`select(); fall={ impact:{ x:0, y:0, z:900 }, time:12, armed:true, clear:500, low:false }; aim_update(); const framed=draw().framed; hud_designate(); return [framed, nav.designation];`)).toEqual([false, null])
  })
  it('designates in AUTO where the reticle\'s line meets the ground: AGR\'s range, or the barometric level with the radar silent', () => {
    const z = 1000 / Math.tan(aiming.DEPRESSION)
    const d = run<{ x: number; z: number; elevation: number; sensor: string }>(`select(); delivery.current(sms_delivery).mode="auto"; fall=${FALL}; hud_priority=true; baro=100; aim_update(); hud_designate(); return nav.designation;`)   // AGR's range, whatever the barometric altitude says
    expect(d.z).toBeCloseTo(z, 6)
    expect([d.x, d.elevation, d.sensor]).toEqual([0, 0, 'hud'])
    const silent = run<{ z: number; elevation: number }>(`select(); delivery.current(sms_delivery).mode="auto"; fall=${FALL}; silent=true; baro=100; aim_update(); hud_designate(); return nav.designation;`)
    expect(silent.z).toBeCloseTo((1000 + 100 * FEET) / Math.tan(aiming.DEPRESSION), 6)
    expect(silent.elevation).toBeCloseTo(-100 * FEET, 6)
    expect(run(`select(); delivery.current(sms_delivery).mode="manual"; aim_update(); hud_designate(); return nav.designation;`)).toBeNull()
    expect(run(`select(); delivery.current(sms_delivery).mode="auto"; fall=${FALL}; master="nav"; hud_designate(); return nav.designation;`)).toBeNull()
  })
  it('slews a target designated at the HUD SLEW degrees a second at full deflection, laid on the ground again; a radar\'s it leaves alone', () => {
    const start = 1000 / Math.tan(10 * D2R)
    const across = run<{ x: number; z: number }>(`nav.designation={ x:0, z:${start}, elevation:0, stage:"tgt", sensor:"hud" }; hud_slew(1,0,1); return nav.designation;`)
    expect(Math.atan2(across.x, across.z) / D2R).toBeCloseTo(aiming.SLEW, 6)
    expect(Math.hypot(across.x, across.z)).toBeCloseTo(start, 6)
    const up = run<{ x: number; z: number }>(`nav.designation={ x:0, z:${start}, elevation:0, stage:"tgt", sensor:"ccip" }; hud_slew(0,0.5,1); return nav.designation;`)
    expect(Math.atan2(1000, up.z) / D2R).toBeCloseTo(10 - aiming.SLEW / 2, 6)
    expect(run(`nav.designation={ x:0, z:${start}, elevation:0, stage:"tgt", sensor:"radar" }; hud_slew(1,1,1); return nav.designation.z;`)).toBe(start)
  })
  it('puts the AUTO reticle on the velocity vector, or 7.5° under the horizon when that is lower', () => {
    const pitch = (vely: number) => run<number | null>(`ownship.vely=${vely}; const l=aim_reticle_line(); return l&&Math.asin(l.y);`)
    expect(pitch(0)! / D2R).toBeCloseTo(-7.5, 9)
    expect(pitch(-200 * Math.tan(20 * D2R))! / D2R).toBeCloseTo(-20, 9)
    expect(pitch(50)! / D2R).toBeCloseTo(-7.5, 9)
    expect(run('ownship.velz=0; return aim_reticle_line();')).toBeNull()
  })
})

describe('the TDC at the HUD', () => {
  const tdc = (priority: boolean, body: string) => new Function(`const calls=[], hotas={ tdc:{} }, glance=0, pit_station=null, pod={}, pod_lib={ slew:()=>{} }, ddi_state={ left:{ menu:false, page:"rdr" } }, designator="left", hmd={ priority:false }, surfaced=()=>true;
    let hud_priority=${priority};
    const hud_designate=()=>calls.push("hud"), hud_slew=(x,y,dt)=>calls.push(["hud",x,y,dt]), tdc_designate=()=>calls.push("radar"), hsi_designate=()=>calls.push("hsi"), grid_designate=()=>calls.push("grid");
    const hsi_slew=()=>calls.push("hsi slew"), grid_slew=()=>calls.push("grid slew"), map_slew=()=>calls.push("map");
    ${lift('tdc_press')} ${lift('tdc_slew')} ${lift('tdc_radar')} ${lift('tdc_hsi')} ${lift('tdc_grid')} ${lift('tdc_flir')} ${body}; return calls;`)() as unknown[]
  it('designates at the HUD on a press and slews its target, the displays taking none of it (the DCS guide)', () => {
    expect(tdc(true, 'tdc_press()')).toEqual(['hud'])
    expect(tdc(true, 'tdc_slew(1,-0.5,0.1)')).toEqual([['hud', 1, -0.5, 0.1]])
    expect(tdc(true, 'tdc_slew(0,0,0.1)')).toEqual([])
    expect(tdc(true, 'calls.push(tdc_radar(), tdc_hsi(), tdc_grid())')).toEqual([false, false, false])
  })
  it('designates and slews the targeting pod on its page', () => {
    const flir = 'const flir_designate=()=>calls.push("flir"); pod_lib.slew=(p,x,y)=>calls.push(["pod",x,y]); ddi_state.left.page="flir";'
    expect(tdc(false, `${flir} tdc_press(); tdc_slew(1,-1,0.1);`)).toEqual(['flir', ['pod', 1, -1], 'hsi slew'])
    expect(tdc(true, `${flir} tdc_slew(1,-1,0.1);`), 'the TDC at the HUD: the pod is let go').toEqual([['pod', 0, 0], ['hud', 1, -1, 0.1]])
    expect(tdc(false, 'tdc_press()')).toEqual(['radar'])
    expect(tdc(false, 'tdc_slew(1,0,0.1)')).toEqual(['hsi slew', 'map'])
    for (const page of ['hsi', 'grid']) {
      const shown = `ddi_state.left.page="${page}"; calls.push(tdc_${page}())`
      expect([tdc(true, shown), tdc(false, shown)], page).toEqual([[false], [true]])
    }
  })
})

describe('the solution for a GPS weapon', () => {
  const TOO = 'guide(); jdam.toggle(sms_guided,2); nav.designation={ x:0, z:6000, elevation:50, stage:"tgt" }'
  it('asks the core for the priority station\'s fall onto its target\'s level and solves the time to the point it lands there', () => {
    const r = run<{ a: { mode: string; label: string; single: boolean; station: number; level: unknown; target: { point: aiming.Point; elevation: number }; auto: aiming.Solution }; predicted: unknown[][] }>(
      `${TOO}; fall=${FALL}; aim_update(); return { a:aiming, predicted };`)
    expect([r.a.mode, r.a.label, r.a.single, r.a.station]).toEqual(['gps', 'J-82 TOO', true, 2])
    expect(r.predicted).toEqual([['gbu382', 'off', 'instant', 'free', 50]])
    expect(r.a.level).toEqual({ altitude: 50, source: '' })
    near(r.a.target.point, { x: 0, y: 50, z: 6000 })
    expect(r.a.auto.go).toBeCloseTo(10, 9) // 2,000 m short of the target at 200 m/s
  })
  it('lays a TOO target on the position the INS keeps, as AUTO does', () => {
    const r = run<{ target: { point: aiming.Point } }>(`${TOO}; error.x=300; error.z=-200; fall=${FALL}; aim_update(); return aiming;`)
    near(r.target.point, { x: -300, y: 50, z: 6200 })
  })
  it('takes a PP station to its own mission, whatever is designated, and names the mode PP', () => {
    const r = run<{ label: string; target: { point: aiming.Point; elevation: number } | null }[]>(`guide(); nav.designation={ x:0, z:6000, elevation:50, stage:"tgt" }; fall=${FALL};
      aim_update(); const none=aiming; jdam.place(sms_guided,0,100,9000); jdam.raise(sms_guided,0,20); aiming_at=-1e9; aim_update(); return [none, aiming];`)
    expect([r[0].label, r[0].target]).toEqual(['J-82 PP', null])
    near(r[1].target!.point, { x: 100, y: 20, z: 9000 })
  })
  it('asks the core nothing with no target, and is not single with a second station in the quantity', () => {
    const r = run<{ a: { fall: unknown; auto: unknown; single: boolean }; predicted: unknown[][] }>(`guide(); jdam.pick(sms_guided,8); fall=${FALL}; aim_update(); return { a:aiming, predicted };`)
    expect([r.a.fall, r.a.auto, r.a.single, r.predicted]).toEqual([null, null, false, []])
  })
})

describe('the HUD\'s A/G text and breakaway', () => {
  const block = (setup: string) => run<{ first: string; second: string; dud: number } | null>(`${setup}; return hud_bombing();`)
  it('writes CCIP, with the time of fall counted down over it after a release, and DUD beside it while the bomb would not function', () => {
    expect(block(`select(); fall=${FALL}; aim_update()`)).toEqual({ first: '', second: 'CCIP', dud: 0 })
    expect(block(`select(); fall=${FALL}; aim_update(); aim_released(); sim_time+=0.5`)).toEqual({ first: '12 TOF', second: 'CCIP', dud: 0 })
    expect(block(`select(); fall={ ...${FALL}, armed:false }; aim_update()`)).toEqual({ first: '', second: 'CCIP', dud: 2 })
    expect(block(`select(); fall=${FALL}; delivery.current(sms_delivery).mechanical="off"; delivery.current(sms_delivery).electronic="off"; aim_update()`)!.dud).toBe(2) // a program that cannot release
  })
  it('writes AUTO over the seconds to the release, then to the impact (TTI), and nothing past 90° of steering', () => {
    const designated = `select(); fall=${FALL}; nav.designation={ x:0, z:6000, elevation:0, stage:"tgt", sensor:"ccip" }; aim_update()`
    expect(block(designated)).toEqual({ first: 'AUTO', second: '10 REL', dud: 0 })
    expect(block(`${designated}; aim_released()`)).toEqual({ first: 'AUTO', second: '12 TTI', dud: 0 })
    expect(block(`select(); fall=${FALL}; aim_update(); aim_released(); nav.designation={ x:0, z:6000, elevation:0, stage:"tgt", sensor:"ccip" }; aiming_at=-1e9; aim_update()`)).toEqual({ first: 'AUTO', second: '12 TOF', dud: 0 }) // the countdown named as the release was
    expect(block(`${designated}; aiming.auto.command=2`)).toEqual({ first: 'AUTO', second: '', dud: 0 })
    expect(block(`select(); fall={ ...${FALL}, armed:false }; nav.designation={ x:0, z:6000, elevation:0, stage:"tgt", sensor:"ccip" }; aim_update()`)!.dud).toBe(1)
  })
  it('writes a GPS weapon\'s range status over MANUAL: TMR in minutes and seconds, IN ZONE at the point, then the time to impact', () => {
    const TOO = 'guide(); jdam.toggle(sms_guided,2); nav.designation={ x:0, z:6000, elevation:0, stage:"tgt" }'
    expect(block(`${TOO}; fall=${FALL}; aim_update()`)).toEqual({ first: '0:10 TMR', second: 'MANUAL', dud: 0 }) // 10 s to the point, less half the zone
    expect(block(`${TOO}; fall={ ...${FALL}, impact:{ x:0, y:0, z:5950 } }; aim_update()`)).toEqual({ first: 'IN ZONE', second: 'MANUAL', dud: 0 })
    expect(block(`${TOO}; fall={ ...${FALL}, impact:{ x:0, y:0, z:6200 } }; aim_update()`)).toEqual({ first: '', second: 'MANUAL', dud: 0 }) // past it
    expect(block(`${TOO}; fall=${FALL}; aim_update(); aiming.auto.command=2`)).toEqual({ first: '', second: 'MANUAL', dud: 0 }) // the target behind
    expect(block(`${TOO}; fall=${FALL}; aim_update(); aim_released(); sim_time+=0.5`)).toEqual({ first: '12 TTI', second: 'MANUAL', dud: 0 })
    expect(block(`guide(); fall=${FALL}; aim_update()`)).toEqual({ first: '', second: 'MANUAL', dud: 0 }) // no target
    expect(block(`${TOO}; fall={ ...${FALL}, armed:false }; aim_update()`)!.dud).toBe(0)
  })
  it('writes MAN with the reticle\'s mils', () => {
    expect(block('select(); delivery.current(sms_delivery).mode="manual"; delivery.enter(sms_delivery,"RTCL",148); aim_update()')).toEqual({ first: 'MAN 148', second: '', dud: 0 })
  })
  it('writes the gun\'s IN RNG over its mode (figure 189)', () => {
    const steep = 'ownship.pos.y=300; ownship.fwd.set(0,-Math.sin(20*D2R),Math.cos(20*D2R))'
    expect(block(`delivery.gun(sms_delivery); ${steep}; aim_update()`)).toEqual({ first: 'IN RNG', second: 'CCIP', dud: 0 })
    expect(block('delivery.gun(sms_delivery); ownship.pos.y=3000; ownship.fwd.set(0,-Math.sin(20*D2R),Math.cos(20*D2R)); aim_update()')).toEqual({ first: '', second: 'CCIP', dud: 0 })
    expect(block('delivery.gun(sms_delivery); delivery.aim(sms_delivery,"manual"); delivery.enter(sms_delivery,"RTCL",30); aim_update()')).toEqual({ first: '', second: 'MAN 30', dud: 0 })
    expect(block('aim_update()')).toBeNull()
  })
  it('flashes the breakaway X with the fragments not cleared, the ground met in the recovery, or DUD, never for MAN or the gun', () => {
    const breakaway = (setup: string) => run<boolean>(`${setup}; aim_update(); return aim_breakaway();`)
    expect(breakaway(`select(); fall=${FALL}`)).toBe(false)
    expect(breakaway(`select(); fall={ ...${FALL}, clear:-10 }`)).toBe(true)
    expect(breakaway(`select(); fall={ ...${FALL}, low:true }`)).toBe(true)
    expect(breakaway(`select(); fall={ ...${FALL}, armed:false }`)).toBe(true)
    expect(breakaway(`select(); fall={ ...${FALL}, clear:-10 }; delivery.current(sms_delivery).mode="manual"`)).toBe(false)
    expect(breakaway('delivery.gun(sms_delivery)')).toBe(false)
    expect(breakaway(`guide(); jdam.toggle(sms_guided,2); nav.designation={ x:0, z:6000, elevation:0, stage:"tgt" }; fall={ ...${FALL}, clear:-10, armed:false }`)).toBe(false) // nor for a GPS weapon
  })
  it('draws a GPS weapon no reticle, cross or pull-up cue', () => {
    const r = run<Drawn>(`guide(); jdam.place(sms_guided,0,0,6000); jdam.raise(sms_guided,0,0); fall={ ...${FALL}, clear:-10 }; aim_update(); return draw();`)
    expect(r.ops).toEqual([['dash']]) // the line dash reset alone
  })
})

describe('the HUD\'s A/G symbology', () => {
  it('cues the breakaway X in A/G as the A/A breakaway does, drawn with the cluster', () => {
    expect(source).toMatch(/\n\tif\(brk\) hud_cue="break";[^\n]*\n\tif\(surfaced\(\)&&aim_breakaway\(\)\) hud_cue="break";/)
  })
  it('draws CCIP\'s cross on the impact, the DIL to it from the velocity vector, and the pull-up cue under the velocity vector', () => {
    const r = run<Drawn & { cross: number[] }>(`select(); fall={ ...${FALL}, clear:2*aiming_lib.PULLUP.rate }; aim_update(); return { ...draw(), cross:project(fall.impact) };`)
    const [x, y] = r.cross
    expect(r.framed).toBe(true)
    for (const op of [['move', x - 12, y], ['line', x + 12, y], ['move', x, y - 12], ['line', x, y + 12], ['move', r.fpm[0], r.fpm[1]], ['line', x, y]] as Op[]) expect(has(r.ops, op), JSON.stringify(op)).toBe(true)
    const cue = r.fpm[1] + 2 * 20
    expect(has(r.ops, ['line', r.fpm[0] - 4, cue])).toBe(true)
    expect(has(r.ops, ['move', r.fpm[0] + 4, cue])).toBe(true)
  })
  it('ends the DIL at the field\'s edge with the cross beyond it, a cue line across it short of the edge', () => {
    const r = run<Drawn>(`select(); fall={ ...${FALL}, impact:{ x:0, y:0, z:900 } }; aim_update(); return draw();`)
    expect(r.framed).toBe(false)
    const edge = r.ops.find((o) => o[0] === 'line' && Math.abs((o[2] as number) - 700) < 0.01)
    expect(edge).toBeDefined()
    expect(edge![1]).toBeCloseTo(r.fpm[0], 6)
  })
  it('draws AUTO\'s ASL through the bearing the impact must take, and the release cue across it within ANTICIPATION', () => {
    const ahead = run<Drawn & { lines: number[][] }>(`select(); fall=${FALL}; nav.designation={ x:0, z:5000, elevation:0, stage:"tgt", sensor:"ccip" }; aim_update(); return draw();`)
    const asl = ahead.ops.filter((o) => (o[0] === 'move' || o[0] === 'line') && Math.abs((o[1] as number) - ahead.fpm[0]) < 1e-6)
    expect(asl.length).toBeGreaterThan(8) // the polyline straight up the HUD through the velocity vector
    const cue = run<Drawn & { at: number[] }>(`select(); fall=${FALL}; nav.designation={ x:0, z:5000, elevation:0, stage:"tgt", sensor:"ccip" }; aim_update();
      return { ...draw(), at:toward({ x:0, y:Math.sin(5*D2R), z:Math.cos(5*D2R) }) };`)   // 5 s to go: five degrees up the ASL
    expect(has(cue.ops, ['move', cue.at[0] - 10, cue.at[1]], 3)).toBe(true)
    expect(has(cue.ops, ['line', cue.at[0] + 10, cue.at[1]], 3)).toBe(true)
    const far = run<Drawn>(`select(); fall=${FALL}; nav.designation={ x:0, z:7000, elevation:0, stage:"tgt", sensor:"ccip" }; aim_update(); return draw();`)
    expect(far.ops.filter((o) => o[0] === 'move').length).toBe(cue.ops.filter((o) => o[0] === 'move').length - 1) // 15 s: no cue yet
    const aside = run<Drawn & { target: number[]; level: number[]; steer: number }>(`select(); fall=${FALL}; nav.designation={ x:1500, z:5000, elevation:0, stage:"tgt", sensor:"ccip" }; aim_update();
      const steer=aiming.auto.steer; return { ...draw(), steer, target:project({ x:1500, y:0, z:5000 }), level:toward({ x:Math.sin(steer), y:0, z:Math.cos(steer) }) };`)
    expect(aside.steer).toBeCloseTo(Math.atan2(1500, 5000), 9)
    expect(has(aside.ops, ['line', aside.level[0], aside.level[1]])).toBe(true) // on the ASL where it crosses the horizon
    expect(Math.sign(aside.level[0] - aside.fpm[0])).toBe(Math.sign(aside.target[0] - aside.fpm[0])) // leaning toward the target
  })
  it('draws MAN\'s reticle RTCL mils under the boresight', () => {
    const r = run<Drawn & { at: number[] }>(`select(); delivery.current(sms_delivery).mode="manual"; delivery.enter(sms_delivery,"RTCL",148); aim_update(); return { ...draw(), at:toward({ x:0, y:-Math.sin(0.148), z:Math.cos(0.148) }) };`)
    const c = centres(r.ops)
    expect(c.length).toBe(13) // twelve ticks and the pipper
    for (const [x, y] of c) {
      expect(x).toBeCloseTo(r.at[0], 6)
      expect(y).toBeCloseTo(r.at[1], 6)
    }
  })
  it('draws the TD on the designated target, dashed with the pipper in it while the TDC at the HUD slews it', () => {
    const td = (priority: boolean) => run<Drawn & { at: number[] }>(`select(); fall=${FALL}; hud_priority=${priority}; nav.designation={ x:0, z:5000, elevation:0, stage:"tgt", sensor:"hud" }; delivery.current(sms_delivery).mode="auto"; aim_update();
      return { ...draw(), at:project({ x:0, y:0, z:5000 }) };`)
    const slewing = td(true)
    expect(has(slewing.ops, ['move', slewing.at[0], slewing.at[1] - 8])).toBe(true)
    expect(has(slewing.ops, ['dash', 3, 2])).toBe(true)
    expect(centres(slewing.ops).some(([x, y]) => Math.abs(x - slewing.at[0]) < 1e-6 && Math.abs(y - slewing.at[1]) < 1e-6)).toBe(true)
    const fixed = td(false)
    expect(has(fixed.ops, ['move', fixed.at[0], fixed.at[1] - 8])).toBe(true)
    expect(has(fixed.ops, ['dash', 3, 2])).toBe(false)
    expect(centres(fixed.ops).some(([x, y]) => Math.abs(x - fixed.at[0]) < 1e-6 && Math.abs(y - fixed.at[1]) < 1e-6)).toBe(false)
  })
  it('draws the reticle in AUTO with no target where the TDC at the HUD would designate, and a flashing dashed DIL to it', () => {
    const r = run<Drawn & { at: number[] }>(`select(); delivery.current(sms_delivery).mode="auto"; fall=${FALL}; hud_priority=true; aim_update(); return { ...draw(), at:toward(aim_reticle_line()) };`)
    expect(centres(r.ops)[0]).toEqual([r.at[0], r.at[1]])
    expect(has(r.ops, ['dash', 4, 4])).toBe(true)
    expect(centres(run<Drawn>(`select(); delivery.current(sms_delivery).mode="auto"; fall=${FALL}; aim_update(); return draw();`).ops)).toEqual([]) // the TDC elsewhere
  })
  it('draws the gun\'s CCIP reticle on its rounds\' impact, its range bar turning a full circle for 24,000 ft of slant', () => {
    const r = run<Drawn & { at: number[]; slant: number }>(`delivery.gun(sms_delivery); ownship.fwd.set(0,-Math.sin(20*D2R),Math.cos(20*D2R)); aim_update(); return { ...draw(), at:project(aiming.shot.point), slant:aiming.shot.slant };`)
    const bar = r.ops.find((o) => o[0] === 'arc' && (o[4] as number) === -Math.PI / 2)!
    expect([bar[1], bar[2]]).toEqual([r.at[0], r.at[1]])
    expect(bar[5]).toBeCloseTo(-Math.PI / 2 + (r.slant / FEET / 24000) * 2 * Math.PI, 9)
    expect(centres(r.ops).filter(([x, y]) => x === r.at[0] && y === r.at[1]).length).toBe(14) // the ring's ticks, the pipper and the bar
  })
  it('draws HOT GUN\'s cross where its rounds are at 2,000 ft, beside a weapon selected', () => {
    const r = run<Drawn & { at: number[] }>(`select(); delivery.gun(sms_delivery); fall=${FALL}; aim_update(); const hot=aim_shot(0,aiming_lib.SLANT.hot); return { ...draw(), at:project(hot.point) };`)
    const [x, y] = r.at
    for (const op of [['move', x - 6, y], ['line', x + 6, y], ['move', x, y - 6], ['line', x, y + 6]] as Op[]) expect(has(r.ops, op), JSON.stringify(op)).toBe(true)
    const unboxed = run<Drawn & { at: number[] }>(`select(); fall=${FALL}; aim_update(); const hot=aim_shot(0,aiming_lib.SLANT.hot); return { ...draw(), at:project(hot.point) };`)
    expect(has(unboxed.ops, ['move', unboxed.at[0] - 6, unboxed.at[1]])).toBe(false)
  })
})

describe('the A/G gun in the engine', () => {
  const trigger = /\n\tinput\.guns=([^;]*);/.exec(source)?.[1] ?? ''
  const fires = (o: { master?: string; boxed?: boolean; selected?: boolean; arm?: boolean; surface?: boolean }) => new Function('delivery', 'o', `const hotas={ trigger:true }, master=o.master??"ag", arms={ arm:o.arm??true }, fed=()=>true, SURFACE=o.surface??true;
    const surfaced=()=>SURFACE&&master==="ag", sms_delivery=delivery.fresh(); if(o.boxed) delivery.gun(sms_delivery); if(o.selected) sms_delivery.selected="blu111"; return ${trigger};`)(delivery, o) as boolean
  it('fires on the trigger in A/G with GUN boxed, as the A/G weapon and as HOT GUN, armed, for developers', () => {
    expect(trigger).not.toBe('')
    expect([fires({ boxed: true }), fires({ boxed: true, selected: true }), fires({ master: 'gun' })]).toEqual([true, true, true])
    expect([fires({}), fires({ boxed: true, arm: false }), fires({ boxed: true, surface: false }), fires({ master: 'nav', boxed: true })]).toEqual([false, false, false, false])
  })
  const cage = /\n\t\tif\(ch===key_of\("uncage"\)\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const caged = (setup: string) => new Function('delivery', 'stores_rockets', `const hmd={ mode:false }, key_of=(a)=>a, ch="uncage", master="ag", surfaced=()=>true, sms_delivery=delivery.fresh(); let aim_caged=false, aiming_at=5, caged=false, amraam_visual=false;
    ${setup}; ${cage} return [aim_caged, aiming_at];`)(delivery, stores.rockets) as [boolean, number]
  it('fixes the gun\'s CCIP reticle at 5,000 ft with the cage switch, and frees it again; not in MAN or with a weapon selected', () => {
    expect(caged('delivery.gun(sms_delivery)')).toEqual([true, -1e9])
    expect(caged('delivery.gun(sms_delivery); aim_caged=true')).toEqual([false, -1e9])
    expect(caged('delivery.gun(sms_delivery); delivery.aim(sms_delivery,"manual")')).toEqual([false, 5])
    expect(caged('delivery.gun(sms_delivery); sms_delivery.selected="blu111"')).toEqual([false, 5])
    expect([caged('sms_delivery.selected="lau61"'), caged('sms_delivery.selected="lau61"; aim_caged=true')]).toEqual([[true, -1e9], [false, -1e9]]) // and the rockets'
    expect(caged('sms_delivery.selected="lau61"; delivery.aim(sms_delivery,"manual")')).toEqual([false, 5])
  })
})

// The laser spot a jet holds for its own weapons already in the air (world
// air.go lased, battle/guided.go Fins.Laser). It is the same designation
// bomb_aim gives a weapon at its release, read the same way, so the weapon
// flies to the spot it was sent to and then follows it as the pilot slews.
// There is deliberately no word for the lasing having stopped: the spot simply
// stops being sent, and the weapon drops it a quarter second later.
describe('the laser spot a sample carries', () => {
  const spot = (set: string) => run<number[] | undefined>(`${set}; return lasing_spot();`)
  // A designation is where the jet is LOOKING. Light on the target needs the pod operating, its arm switch off SAFE,
  // the trigger pulled and the pod unmasked by the jet's own body and stores, all of which pod.laser.firing answers.
  // Without this a Paveway guided with the laser safe and nobody's finger on the trigger.
  // The harness's cockpit carries an arm switch, so the gate applies; a cockpit with none exempts the jet (below).
  const DESIGNATED = 'ownship.aircraft="fa18c"; nav.designation={ x:0, z:3000, elevation:120, stage:"tgt", sensor:"pod" }'
  const NO_SWITCH = 'PIT_NEW_POINTS={ joints:{ seat_bucket:{ drive:"cockpit.seat" } } }' // a cockpit with joints but no laser arm
  it('needs the laser firing, not merely a designation', () => {
    expect(spot(`${DESIGNATED}; pod.laser.firing=false`)).toBeUndefined()
    expect(spot(`${DESIGNATED}; pod.laser.firing=true`)).toEqual([0, 120, 3000, 1688])
  })
  // The gate is only fair where the pilot has the switch. A jet whose cockpit models no laser arm switch would
  // otherwise lose laser guidance outright, with nothing to reach for and no sign why.
  it('takes a designation as the whole laser where the cockpit has no laser switch', () => {
    expect(spot(`${DESIGNATED}; ${NO_SWITCH}; pod.laser.firing=false`)).toEqual([0, 120, 3000, 1688])
    expect(spot(`${DESIGNATED}; pod.laser.firing=false`)).toBeUndefined() // the harness's cockpit has one
  })
  // It reads THE COCKPIT, under whichever name that cockpit gives the switch, and not a list of aircraft. A list was
  // tried first and was wrong: it held the four cockpits whose joint is called sensor_laser, which silently exempted
  // the A-10C, the F-16 and the Rafale, each of which has had the switch all along under its own name. So what this
  // pins is that LASER_JOINTS still names every laser arm joint the cockpit files actually carry - a cockpit
  // introducing a fourth name would otherwise arm a laser the guidance takes no notice of.
  it('knows the arm switch under every name the cockpits give it', () => {
    const named = new Function(`${source.slice(source.indexOf('\nconst LASER_JOINTS='), source.indexOf('\nfunction pit_lasing('))}\nreturn LASER_JOINTS;`)() as string[]
    const assets = fileURLToPath(new URL('../assets/', import.meta.url))
    const files = readdirSync(assets).filter((name) => name.endsWith('-cockpit.json'))
    expect(files.length).toBeGreaterThan(0) // the glob found the cockpits at all
    const found = new Set<string>()
    for (const file of files) {
      const joints = (JSON.parse(readFileSync(assets + file, 'utf8')) as { joints?: Record<string, { drive?: string }> }).joints ?? {}
      // A laser arm switch is a driven joint whose name is the word on its own or qualified: sensor_laser, laser_arm,
      // laser. navigate_laser is the navigation laser's own readout and is deliberately not one.
      for (const [name, joint] of Object.entries(joints)) if (joint?.drive && /(^|_)laser(_arm)?$/.test(name) && name !== 'navigate_laser') found.add(name)
    }
    expect([...found].sort()).toEqual([...named].sort())
  })
  // Every jet that carries a laser-guided store needs the switch, or its pilot cannot light his own bombs. This reads
  // the airframes' stations and the stores' own taxonomy rather than naming jets, so a store newly hung on a jet
  // without a switch is caught here rather than in the game.
  //
  // THE TYPHOON IS THE ONE KNOWN GAP and is named rather than quietly filtered out. Its Paveway IV is dual-guided, so
  // it reaches a radar-designated point on its satellite half and the aircraft is not unarmed; what it cannot do is
  // light one. The missing part is NOT a switch, which is why it is not simply added: nothing steps a pod in that
  // cockpit at all (typhoon-station.ts declares no pod carrier, unlike a10c-station.ts and falcon-station.ts), so
  // pod.laser.firing could never become true however the pilot armed it. Giving the Typhoon a laser means building its
  // targeting-pod integration - a carrier, a sight, a picture and a display format for it - which is aircraft work of
  // its own size. Until then this entry records the gap; any OTHER jet appearing here is a regression.
  const NO_LASER = ['typhoon']
  it('gives every jet carrying a laser-guided store a cockpit switch to light it with', () => {
    const assets = fileURLToPath(new URL('../assets/', import.meta.url))
    const laser = new Set(Object.entries(stores.ORDNANCE).filter(([, o]) => o.guidance === 'laser' || o.guidance === 'dual').map(([name]) => name))
    const aircraft = fileURLToPath(new URL('../../../../../world/games/air/aircraft/', import.meta.url))
    const without: string[] = []
    for (const jet of readdirSync(aircraft, { withFileTypes: true }).filter((e) => e.isDirectory()).map((e) => e.name)) {
      let stations = ''
      try { stations = readFileSync(`${aircraft}${jet}/stations.go`, 'utf8') } catch { continue }
      if (![...laser].some((store) => stations.includes(`"${store}"`))) continue
      let joints: Record<string, { drive?: string }> = {}
      try { joints = (JSON.parse(readFileSync(`${assets}${jet}-cockpit.json`, 'utf8')) as { joints?: Record<string, { drive?: string }> }).joints ?? {} } catch { /* flown in the Hornet's pit */ }
      if (!['sensor_laser', 'laser_arm', 'laser'].some((name) => joints[name]?.drive)) without.push(jet)
    }
    expect(without.sort()).toEqual([...NO_LASER].sort())
  })
  it('refuses the training laser, which no seeker can see', () => {
    expect(spot(`${DESIGNATED}; pod.laser.training=true`)).toBeUndefined()
  })
  it('is the target designation, in the theatre\'s frame', () => {
    expect(spot('nav.designation={ x:0, z:3000, elevation:120, stage:"tgt", sensor:"pod" }')).toEqual([0, 120, 3000, 1688])
    expect(spot('nav.designation={ x:-250, z:4000, elevation:0, stage:"tgt", sensor:"hud" }')).toEqual([-250, 0, 4000, 1688])
  })
  it('follows the designation as it is slewed, so a weapon in the air is walked with it', () => {
    const walked = run<(number[] | undefined)[]>(`nav.designation={ x:0, z:3000, elevation:0, stage:"tgt", sensor:"hud" };
      const first=lasing_spot(); hud_slew(1,0,1); return [first, lasing_spot()];`)
    expect(walked[0]).not.toEqual(walked[1])
    expect(walked[1]![0]).not.toBe(walked[0]![0]) // slewed across, so the point moved across
  })
  it('is nothing at all where there is no target designation, which is how the spot goes out', () => {
    expect(spot('')).toBeUndefined()
    expect(spot('nav.designation=null')).toBeUndefined()
    expect(spot('nav.designation={ x:0, z:3000, elevation:0, stage:"wypt", sensor:"hud" }')).toBeUndefined()
  })
  it('is nothing where the designation does not resolve to a real place', () => {
    expect(spot('nav.designation={ x:NaN, z:3000, elevation:0, stage:"tgt", sensor:"hud" }')).toBeUndefined()
    expect(spot('nav.designation={ x:0, z:3000, elevation:Infinity, stage:"tgt", sensor:"hud" }')).toBeUndefined()
  })
  it('and lasing_at gives the same point as an object, for the core this page flies its own bombs with', () => {
    const both = run<{ at: { x: number; y: number; z: number } | null; wire: number[] | undefined }>(
      `nav.designation={ x:10, z:2000, elevation:55, stage:"tgt", sensor:"pod" }; return { at:lasing_at(), wire:lasing_spot() };`)
    expect(both.at).toEqual({ x: 10, y: 55, z: 2000 })
    expect(both.wire).toEqual([10, 55, 2000, 1688])
  })
})

// A host flies every jet's bombs itself from the state the release gave it,
// which works only while each host can work out the same path. A weapon
// following a spot walked across the ground is the first thing in the game for
// which that is not so, so the server tells every browser where each lasing
// pilot holds his (world air.go spots) and those spots are flown here.
describe('the spots the other pilots hold', () => {
  const extra = source.slice(source.indexOf('\nconst LASED_SENT='), source.indexOf('\nfunction lasing_others('))
  const others = <T,>(body: string): T => new Function(`${extra}\n${lift('lasing_others')}\n${body}`)() as T

  it('are sent to the core as a flat list, slot and point each, for it to match against every copy\'s shooter', () => {
    expect(others(`lased_spots.set(5,{ at:{ x:10, y:20, z:30 }, code:1688, told:performance.now() });
      lased_spots.set(9,{ at:{ x:-40, y:0, z:70 }, code:1688, told:performance.now() });
      return lasing_others();`)).toEqual([5, 10, 20, 30, 1688, 9, -40, 0, 70, 1688])
  })
  it('are nothing at all where none is held, so the argument is left off rather than sent empty', () => {
    expect(others('return lasing_others();')).toBeUndefined()
  })
  // The code is what pairs a spot with the weapons allowed to take it, so it
  // rides with every spot: the core matches it against the code each copy left
  // its jet on (world wasm bomb.go buddy, games/air/air.go lit).
  it('carry each pilot\'s own laser code, which is what pairs a spot with a weapon', () => {
    expect(others(`lased_spots.set(3,{ at:{ x:1, y:2, z:3 }, code:1511, told:performance.now() });
      return lasing_others();`)).toEqual([3, 1, 2, 3, 1511])
  })
  // Nothing says a pilot has stopped lasing: a word that went missing would
  // otherwise leave his weapon flying to a spot nobody holds, so silence is the
  // stop. A spot kept past its welcome would be far worse than none, since each
  // Lase marks it fresh again in the core and the weapon would steer for the
  // rest of its fall.
  it('go out on their own once they stop being refreshed, and are forgotten', () => {
    expect(others(`lased_spots.set(5,{ at:{ x:10, y:20, z:30 }, code:1688, told:performance.now()-LASED_HELD-1 });
      return lasing_others();`)).toBeUndefined()
    expect(others(`lased_spots.set(5,{ at:{ x:10, y:20, z:30 }, code:1688, told:performance.now()-LASED_HELD-1 });
      lasing_others(); return lased_spots.size;`)).toBe(0)
  })
  it('are held longer than the gap between two of the server\'s words, so no copy blinks between steering and blind', () => {
    expect(others('return [LASED_SENT, LASED_HELD];')).toEqual([200, 400])
    const [sent, heldFor] = others<number[]>('return [LASED_SENT, LASED_HELD];')
    expect(heldFor).toBeGreaterThan(sent)
  })
})
