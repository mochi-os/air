// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it, vi } from 'vitest'
import * as aiming from './aiming'
import { bays, type Bays } from './bays'
import * as delivery from './delivery'
import * as illumination from './flares'
import * as jdam from './jdam'
import * as stores from './stores'

// The bombs a jet releases (#36): the release, a bomb's flight and its end as
// the engine draws and records them. engine.ts cannot be imported (WebGL at
// module scope), so the functions are lifted from its source and run against
// stand-ins, as ground.test.ts does.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8') // AIR_ENGINE_SOURCE: a negative control's scratch copy
function lift(name: string): string {
  const start = source.indexOf(`function ${name}(`)
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}
const NAMES = ['bomb_release', 'bomb_drop', 'bombs_unload', 'release_ready', 'ship_held', 'bomb_asking', 'bomb_aboard', 'bomb_away', 'release_start', 'release_hold', 'release_tone', 'aim_mode', 'aim_released', 'store_held', 'bomb_piece', 'rocket_open', 'bomb_add', 'bombs_update', 'bomb_open', 'bomb_end', 'bomb_copied', 'bomb_burst', 'bomb_number', 'bomb_store', 'bomb_wet', 'bomb_kind', 'bombs_clear', 'bombs_record', 'playback_bomb', 'crater_read', 'cluster_open', 'pieces_read', 'playback_pieces', 'flares_shine', 'flare_fall', 'flare_piece', 'flare_dark', 'held_piece', 'rocket_piece', 'bomb_flame',
  'assign_loadout', 'stores_shed', 'ground_sync', 'ufc_bomb_page', 'ufc_bomb_close', 'guided_ready', 'guided_salvo', 'guided_target', 'aim_point', 'bomb_aim']
// CRASHED is fly_player's frame while the pilot is down or the mission done (#597)
const CRASHED = /\n\tif\(crash_t>0\|\|mission_done\)\{\n[\s\S]*?\n\t\treturn; \}\n/.exec(source)?.[0] ?? 'throw new Error("the crashed frame is not in engine.ts")'

interface Point {
  x: number
  y: number
  z: number
}
interface Falling {
  store: string
  owner: unknown
  piece: unknown
  position: THREE.Vector3
  velocity: THREE.Vector3
  landed: number | null
}
interface Recorded {
  id: number
  kind: string
  name: string
  colour: string
  x: number
  y: number
  round: { shooter: number; fate?: string; aloft?: boolean }
}
interface World {
  crashed(dt: number): void
  remotes: Map<number, { loadout?: Record<string, { fixture: string; stores: string[] }>; msl?: number }>
  bomb_release(stations: number[]): number[]
  aboard(): Record<string, { fixture: string; stores: string[]; spent?: number[] }>
  release_hold(down: boolean): void
  release_tone(): number
  bombs_unload(): void
  doors: Bays
  bombs_clear(): void
  hotas: { release: boolean }
  arms: { arm: boolean }
  uhf: Record<string, { on: boolean; volume: number }>
  power: { essential: boolean }
  sms_delivery: delivery.Delivery
  kit: jdam.Kit
  nav: { designation: (jdam.Target & { stage: string }) | null }
  bombs_update(dt: number): void
  bomb_copied(e: Record<string, unknown>, slot: number): void
  bomb_burst(e: Record<string, unknown>, slot: number): void
  bombs_record(list: Recorded[], recorded: (st: unknown) => number | undefined): void
  playback_bomb(pose: { id: number; final: boolean; x: number; y: number; z: number; properties: Record<string, string> }): void
  bombs: Map<number, Falling>
  bomb_ends: { number: number; fate: string }[]
  craters: number[][]
  strewn: { x: number; y: number; z: number; at: number; piece: string }[] // a cluster bomb's pieces still to land
  held: Map<number, { x: number; y: number; z: number; delay: number }[]> // what the core says of single player's
  posed: unknown[][]
  fetched: string[]
  flames: { group: THREE.Object3D; size: number }[]
  judged: [THREE.Object3D, number, boolean][]
  puffs: number[][]
  stars_lit: number[][] // where each flare's glare is
  smoke: { activeList: number[] }
  launches: string[] // the sound of each motor as it lights
  lights: { intensity: number; distance: number; position: THREE.Vector3 }[] // the scene's three
  blast_lights: unknown[] // those of them free
  sea: THREE.Vector4[]
  ownship: { loadout: Record<string, { fixture: string; stores: string[]; spent?: number[] }>; pos: Point; velx: number; velz?: number; msl?: number; amraam?: number; cooking?: Set<string> }
  ufc: { func: string }
  drops: [string, number, string, string, string, number, ({ x: number; y: number; z: number } | null)?][] // ..., the laser code it leaves on, the point it is to make
  copies: unknown[][]
  explosions: unknown[][]
  pieces: unknown[]
  owed(): { store: string; stations: number[]; mechanical: string; electronic: string; aim?: ([number, number, number] | null)[] } | null
  fallen(): { at: number; word: string } | null
  set(name: string, value: unknown): void
  tell(list: { number: number; position: Point; velocity: Point; fate: number; aloft?: boolean; crater?: number[] | null; open?: number; burning?: boolean }[]): void
}
interface Setting {
  multiplayer?: boolean
  rule?: boolean
  master?: string
  armed?: boolean
  grounded?: boolean
  refuse?: boolean
  selected?: string
  model?: boolean | 'whole'
  crashed?: boolean
  flying?: boolean
  hold?: boolean
  computer?: boolean
  program?: Partial<delivery.Program>
  sim?: boolean
  aiming?: { mode: string; fall: { time: number } | null; auto?: aiming.Solution | null }
  designation?: { stage: string; sensor?: string; x?: number; z?: number; elevation?: number } | null
  track?: { id: string | null; kind: string } | null // what the radar tracks on the surface
  night?: boolean
  aircraft?: string // the jet releasing, the F/A-18C if not given
  unfetched?: boolean // the rocket's model not landed yet
  loadout?: Record<string, { fixture: string; stores: string[]; spent?: number[] }>
}
const strike = () => ({
  '1': { fixture: 'rail', stores: ['9m'] },
  '2': { fixture: 'pylon', stores: ['blu111'] },
  '3': { fixture: 'pylon', stores: ['blu111'] },
  '5': { fixture: 'pylon', stores: ['fpu8'] },
  '7': { fixture: 'pylon', stores: ['blu111'] },
  '8': { fixture: 'pylon', stores: ['blu111'] },
})
function world(setting: Setting = {}): World {
  return new Function(
    'THREE',
    'setting',
    'loadout_given',
    'delivery',
    'aiming_lib',
    'stores',
    'jdam',
    'illumination',
    'bays',
    `const doors=bays(setting.aircraft), bays_of=()=>doors; let running=true, flight_active=setting.flying??true, crash_t=setting.crashed?1:0, weapons_hold=!!setting.hold, sim_time=0, bomb_numbers=0, bomb_owed=null, release_train=null;
     const playback_gone=new Set();
     let MULTIPLAYER=!!setting.multiplayer, ground_rule=setting.rule??true, master=setting.master??'ag';
     const bombs=new Map(), bomb_ends=[], BOMB_LANDED=10, ENDS=16, BOMBS_TOLD=64, BOMB_FALLING=0, BOMB_BURST=1, BOMB_OBJECT=2097152, BOMB_NAMES={ blu111:'BLU-111', cbu87:'CBU-87' }, PIECES=2048, soot_queue=[], held=new Map(), flight_bomb_pieces=()=>{ const out=new Map(held); held.clear(); return out; }, puff_burst=()=>{}, audio_explosion=()=>{}, ground_height=()=>12, BOMB_KIND='Weapon+Bomb';
     const _bomb_was=new THREE.Vector3(), _bomb_now=new THREE.Vector3(), _bomb_turn=new THREE.Quaternion(), _sunk={ x:0, y:0, z:0 };
     const lasing_at=()=>null, lasing_others=()=>undefined;   // holding no laser spot, and told of nobody else's: what a spot does to a weapon in the air is aiming.test.ts's, and these are its drawing, bursting and craters
     const pod={ laser:{ armed:false, training:false, firing:false, code:1688 } };   // the laser safe: a release still carries the code it is set to
     const pod_lib={ coded:(c)=>typeof c==='number'&&Number.isInteger(c)&&Math.floor(c/1000)===1 };   // the real rule's shape, so a copy with no code is given none rather than a NaN (pod.ts coded)
     const cfg={ record:true }, net={ slot:3 }, remotes=new Map([[5,{ name:'r5' }]]);
     const ownship={ pos:{ x:10, y:3000, z:20 }, velx:250, vely:0, velz:0, grounded:!!setting.grounded, aircraft:setting.aircraft, loadout:loadout_given };
     const node={ parent:{ matrixWorld:new THREE.Matrix4(), updateWorldMatrix(){} }, clone(){ return { applyMatrix4(){}, traverse(){}, layers:{ enable(){} }, position:new THREE.Vector3(), quaternion:new THREE.Quaternion() }; } };
     const whole=()=>{ const pylon=new THREE.Group(), bomb=new THREE.Group(), body=new THREE.Mesh(), hung=new THREE.Group(); body.name='body'; hung.name='hung'; hung.add(new THREE.Mesh()); bomb.add(body,hung); pylon.add(bomb); return { blu1112:bomb }; };
     if(setting.model) ownship.racks={ nodes:setting.model==='whole'?whole():{ blu1112:node, blu1113:node, kh582:node } };
     let aiming=setting.aiming??null, aiming_at=0, aiming_fallen=null, release_consent=false; const nav={ designation:setting.designation??null };
     const navigate={ place:()=>({ x:0, z:0 }) }, nav_sense=()=>0;   // the jet over its own navigation's origin, so an aim's words are its north and east of it
     const arms={ arm:!setting.sim }, armament={ armed:()=>!setting.sim&&(setting.armed??true), simulated:()=>!!setting.sim }, arm_sense=()=>0, mc=()=>({ two:setting.computer??true }), hotas={ release:false };
     const uhf={ one:{ on:true, volume:0.6 }, two:{ on:true, volume:0.8 } }, buses={ essential:true }, fed=()=>buses.essential;
     const sms_delivery=delivery.fresh(), sms_guided=jdam.fresh(); sms_delivery.selected=setting.selected??'blu111';
     { const program=delivery.current(sms_delivery); if(program) Object.assign(program,{ mechanical:'off', electronic:'delay1' },setting.program||{}); }
     const stores_mnemonic=stores.mnemonic, stores_captive=stores.captive, stores_ordnance={ blu111:{ mnemonic:'82LD', charge:89 }, gbu38:{ mnemonic:'J-82', charge:89, guidance:stores.ORDNANCE.gbu38.guidance }, gbu12:{ mnemonic:'82LG', charge:89, guidance:stores.ORDNANCE.gbu12.guidance }, cbu103:{ mnemonic:'CBU103', cluster:'burst', guidance:stores.ORDNANCE.cbu103.guidance }, yj83k:{ mnemonic:'YJ83', charge:90, ship:true }, agm65d:{ mnemonic:'AGM65D', missile:true, captive:true }, cbu87:{ mnemonic:'CBU87', cluster:'burst' }, suu25:stores.ORDNANCE.suu25, luu2:stores.ORDNANCE.luu2, lau61:stores.ORDNANCE.lau61, hydra70:stores.ORDNANCE.hydra70, lau131:stores.ORDNANCE.lau131, 'lau131-apkws':stores.ORDNANCE['lau131-apkws'], apkws:stores.ORDNANCE.apkws, mk82:{ mnemonic:'82LD', charge:89, guidance:stores.ORDNANCE.mk82.guidance }, lau10:stores.ORDNANCE.lau10, zuni:stores.ORDNANCE.zuni, kh58:stores.ORDNANCE.kh58, kh69:stores.ORDNANCE.kh69, agm88:stores.ORDNANCE.agm88, agm84d:stores.ORDNANCE.agm84d }, RADAR={ picture:{ track:setting.track??null } }, stores_normalize=(lo)=>JSON.parse(JSON.stringify(lo)), loadout=()=>({}), stores_carried=stores.carried, stores_stocked=stores.stocked, stores_rockets=stores.rockets, stores_taken=(lo,station,name,aircraft)=>{ if(lo[String(station)]?.stores.some(id=>id==='suu25'||id==='lau61'||id==='lau10')) return stores.taken(lo,station,name,aircraft); const next=stores_normalize(lo), slot=next[String(station)];
       if(slot){ const held=stores.carried(station,slot,aircraft); const e=held.find(c=>c.name===name); if(e) slot.stores[slot.fixture==='bru33'&&name.endsWith('d')?1:0]=''; } return next; };   // the loadouts here are not all ones normalize keeps
     const drops=[], copies=[], explosions=[], pieces=[], posed=[];
     const hang_pose=(...a)=>posed.push(a), round_kinds={ blu111:'blu111', kh58:'kh58', luu2:'luu2', hydra70:'hydra70', zuni:'zuni' }, MISSILE_POINTS={ kh58:{ joints:{ wing:{ drive:'fold' } } }, hydra70:{ points:{} }, zuni:{ points:{} }, blu111:{ points:{ length:2 } }, luu2:{ points:{ flame:[0.36,0,0] } } };
     const FLARE='luu2', FLARE_GLARE=0.012, _flare_nose=new THREE.Vector3(1,0,0), _flare_way=new THREE.Vector3(), camera={ position:new THREE.Vector3() }, puffs=[], smoke={ activeList:[], limit:2000 }, trail_puff=(...a)=>{ puffs.push(a); return true; }, stars_lit=[], fires={ star:(...a)=>stars_lit.push(a) };
     const stars={ material:{ uniforms:{ u_opacity:{ value:setting.night?0.95:0 } } } }, ocean_mat={ uniforms:{ ${/u_flares:\{value:\[[^\]]*\]\}/.exec(source)?.[0]} } }, flare_colour=new THREE.Color(1,0.86,0.66);
     const blast_lights=[0,1,2].map(()=>({ color:new THREE.Color(), intensity:0, distance:75, position:new THREE.Vector3() })), lights=[...blast_lights], flare_lamps=illumination.fresh().map(lamp=>({ ...lamp, light:null }));
     const missile_protos={ luu2:new THREE.Group() }, fetched=[], init_missile_model=(kind)=>{ fetched.push(kind); }, MOTOR_EXIT={ hydra70:-0.761, zuni:-1.359 };
     { const rocket=new THREE.Group(); for(const name of ['body','seal']){ const part=new THREE.Mesh(); part.name=name; rocket.add(part); } if(!setting.unfetched) missile_protos.hydra70=missile_protos.zuni=rocket; }
     const flames=[], round_smoke=(b,burning,x,y,z,vx,vy,vz,motor)=>flames.push({ round:[...bombs].find(([,held])=>held===b)?.[0], burning, at:[x,y,z], motor }), judged=[], round_judge=(group,exit,burning)=>judged.push([group,exit,burning]), launches=[], audio_launch=()=>{ launches.push('heard'); }; ${/\nconst MOTORS=[^\n]*\n/.exec(source)?.[0]}
     const flight_bomb_drop=(...a)=>{ drops.push(a); return !setting.refuse; }, flight_bomb_copy=(...a)=>{ copies.push(a); return ['blu111','luu2','hydra70'].includes(a[5]); };
     let told=[]; const flight_bomb_fall=()=>told;
     let loadout_rev=0, ufc_dirty=false; const bomb_asked=[], BOMB_ASKED=2, ufc={ func:'', option:-1, entry:'', error:false }, ufc_update=()=>{};
     const rearm_order=stores.rearm, stores_amraams=stores.amraams, stores_order=stores.order, sequence=stores.sequence, departed=stores.departed, stores_retain=stores.retain, apply_stores=()=>{}, update_rails=()=>{};
     const scene={ add(p){ pieces.push(p); }, remove(p){ const k=pieces.indexOf(p); if(k>=0) pieces.splice(k,1); } };
     const theatre={ frame:{ altitude:(p)=>p.y }, inward:'inward' };
     const theatre_point=(p)=>({ x:p.x+1000, y:p.y, z:p.z }), earth_vector=(r,v)=>({ x:v.x, y:v.y, z:-v.z });
     const explosion_at=(...a)=>explosions.push(a), craters=[], CRATERS=256, crater_lay=(at,radius,depth)=>craters.push([at.x,at.y,at.z,radius,depth]);
     ${NAMES.map(lift).join('\n')}
     let mission_done=false; const tones_update=()=>{}, recording_sample=()=>{}, fireball=()=>{}, falling_update=()=>{}, carrier_time=0, ships_pose=()=>{};
     const crashed=(dt)=>{ ${CRASHED} };
     return { crashed, remotes, bomb_release, bombs_unload, doors, aboard:bomb_aboard, release_hold, release_tone, bombs_clear, hotas, arms, uhf, power:buses, sms_delivery, kit:sms_guided, nav, bombs_update, bomb_copied, bomb_burst, bombs_record, playback_bomb, bombs, bomb_ends, craters, strewn:soot_queue, held, posed, puffs, stars_lit, smoke, launches, lights, blast_lights, sea:ocean_mat.uniforms.u_flares.value, ownship, ufc, drops, copies, explosions, pieces, fetched, flames, judged,
       owed:()=>bomb_owed, fallen:()=>aiming_fallen, set:(name,value)=>{ if(name==='sim_time') sim_time=value; if(name==='aiming') aiming=value; if(name==='aiming_at') aiming_at=value; if(name==='master') master=value; if(name==='bomb_owed') bomb_owed=value; if(name==='crash_t') crash_t=value; }, tell:(list)=>{ told=list; } };`
  )(THREE, setting, setting.loadout ?? strike(), delivery, aiming, stores, jdam, illumination, bays) as World
}
const at = (x: number, y: number, z: number) => ({ x, y, z })
const dropped = (w: World) => w.drops.map((d) => Number(/\d(?=[a-d]?$)/.exec(d[0])![0])) // the stations let go from, in order

describe('illumination flares', () => {
  const PODS = { '3': { fixture: 'pylon', stores: ['suu25'] }, '9': { fixture: 'pylon', stores: ['suu25'] } }
  const lit = (number: number, x: number, more = {}) => ({ number, position: { x, y: 600, z: 0 }, velocity: { x: 2, y: -2.5, z: 0 }, fate: 0, open: 1, burning: true, ...more })
  it('leave their dispenser one a press, and it stays on the jet', () => {
    const w = world({ aircraft: 'a10c', selected: 'suu25', loadout: structuredClone(PODS) })
    expect(w.bomb_release([3])).toEqual([3])
    expect(w.bomb_release([3])).toEqual([3])
    expect(w.ownship.loadout['3']).toEqual({ fixture: 'pylon', stores: ['suu25'], spent: [2] })
    expect([...w.bombs.values()].map((b) => b.store)).toEqual(['luu2', 'luu2'])
    expect(w.pieces).toHaveLength(2)
    for (let k = 0; k < 8; k++) w.bomb_release([3])
    expect(w.drops).toHaveLength(8) // it held eight
  })
  it('come off the pod of a jet in a match when the server names one, and it stays', () => {
    const w = world({ multiplayer: true, aircraft: 'a10c', selected: 'suu25', loadout: structuredClone(PODS) }), name = stores.carried(3, PODS['3'], 'a10c')[0].name
    expect(w.bomb_release([3])).toEqual([3])
    expect(w.bombs.size).toBe(0) // not before the server's word
    w.bomb_copied({ number: 7, store: 'luu2', station: 3, entry: name, position: [0, 900, 0], velocity: [60, 0, 0], retarded: true }, 3)
    expect(w.bombs.get(7)!.store).toBe('luu2')
    expect(w.copies).toHaveLength(1)
    expect(w.ownship.loadout['3']).toEqual({ fixture: 'pylon', stores: ['suu25'], spent: [1] })
  })
  it('light the ground and the sea by night from the two nearest, smoke, and give the lamps back when they are out', () => {
    const w = world({ night: true, aircraft: 'a10c', selected: 'suu25', loadout: structuredClone(PODS) })
    w.bomb_release([3, 9, 3])
    w.tell([lit(1, 100), lit(2, 5000), lit(3, 900)])
    w.bombs_update(1)
    expect(w.puffs.length).toBeGreaterThan(3)
    expect(w.stars_lit.map((star) => star[0]).sort((a, b) => a - b)).toEqual([100, 900, 5000].map((x) => expect.closeTo(x, 0))) // each its own glare
    expect(w.lights.filter((l) => l.intensity > 0).map((l) => l.position.x).sort((a, b) => a - b)).toEqual([100, 900])
    expect(w.lights.filter((l) => l.intensity > 0).every((l) => l.distance === 0)).toBe(true) // no edge to its light
    expect(w.blast_lights).toHaveLength(1)
    expect(w.sea.map((l) => l.x).sort((a, b) => a - b)).toEqual([100, 900])
    expect(w.sea.every((l) => l.w > 0)).toBe(true)
    w.tell([lit(1, 100, { fate: 2 }), lit(2, 5000), lit(3, 900)]) // one burnt out
    w.bombs_update(1)
    expect(w.bombs.has(1)).toBe(false)
    expect(w.explosions).toEqual([])
    expect(w.sea.map((l) => l.x).sort((a, b) => a - b)).toEqual([900, 5000])
    w.bombs_clear()
    expect(w.blast_lights).toHaveLength(3)
    expect(w.lights.every((l) => l.intensity === 0)).toBe(true)
    expect(w.sea.every((l) => l.w === 0)).toBe(true)
  })
  it('light nothing by day, nor before they burn', () => {
    for (const [night, burning] of [[false, true], [true, false]]) {
      const w = world({ night, aircraft: 'a10c', selected: 'suu25', loadout: structuredClone(PODS) })
      w.bomb_release([3])
      w.tell([lit(1, 100, { burning })])
      w.bombs_update(1)
      expect(w.blast_lights, `${night} ${burning}`).toHaveLength(3)
      expect(w.sea.every((l) => l.w === 0)).toBe(true)
      expect([w.puffs.length > 0, w.stars_lit.length > 0]).toEqual([burning, burning])
    }
  })
})

describe('rockets', () => {
  const pair = { fixture: 'bru33', stores: ['lau61', 'lau61'] }
  const armed = (setting: Setting = {}) => world({ selected: 'lau61', program: { mechanical: 'nose', electronic: 'off' }, loadout: structuredClone({ '2': pair, '8': pair }), ...setting })
  const press = (w: World, at: number) => {
    w.set('sim_time', at)
    w.release_hold(true)
    w.release_hold(true) // held a frame more
    w.release_hold(false)
  }
  const spent = (w: World) => ['2', '8'].map((station) => w.ownship.loadout[station]?.spent ?? [0, 0])
  it('leave their pods one a press on SGL and two on SAL, and the pods stay on the jet', () => {
    const w = armed()
    for (let k = 0; k < 3; k++) press(w, k)
    expect(w.drops.map((drop) => [drop[0], ...drop.slice(2)])).toEqual(['lau612c', 'lau618c', 'lau612d'].map((name) => [name, 'nose', 'off', 'free', 1688, null]))
    expect(spent(w)).toEqual([[1, 1], [1, 0]])
    expect(w.ownship.loadout['2'].stores).toEqual(['lau61', 'lau61'])
    expect([...w.bombs.values()].map((b) => b.store)).toEqual(['hydra70', 'hydra70', 'hydra70'])
    delivery.fire(w.sms_delivery, w.ownship.loadout, 'salvo')
    press(w, 4)
    expect(w.drops.slice(3).map((drop) => drop[0])).toEqual(['lau618d', 'lau612c'])
    expect(spent(w)).toEqual([[2, 1], [1, 1]])
  })
  it('go one a press from the last pod with any, on SAL too, and none from an empty one', () => {
    const w = armed({ loadout: { '2': { fixture: 'bru33', stores: ['lau61', 'lau61'], spent: [17, 19] } } })
    Object.assign(delivery.current(w.sms_delivery)!, { quantity: 2, multiple: 2 }) // left on SAL
    press(w, 0)
    expect(w.drops.map((drop) => drop[0])).toEqual(['lau612c'])
    press(w, 1)
    press(w, 2)
    expect(w.drops).toHaveLength(2)
    expect([w.sms_delivery.selected, w.ownship.loadout['2'].spent]).toEqual(['', [19, 19]])
  })
  it('in a match are each asked for and answered by themselves, several of one pod at once (one never answered given up)', () => {
    const w = armed({ multiplayer: true, loadout: { '2': { fixture: 'bru33', stores: ['lau61', ''] } } })
    for (let k = 0; k < 3; k++) press(w, k / 10)
    expect(w.owed()).toEqual({ store: 'lau61', stations: [2, 2, 2], mechanical: 'nose', electronic: 'off', drag: 'free' })
    expect([w.bombs.size, spent(w)[0]]).toEqual([0, [0, 0]]) // not before the server's word
    const word = (number: number, slot = 3) => w.bomb_copied({ number, store: 'hydra70', station: 2, entry: 'lau612c', position: [0, 900, 0], velocity: [300, 0, 0], clock: 0.1 }, slot)
    word(7)
    expect([w.bombs.get(7)!.store, spent(w)[0]]).toEqual(['hydra70', [1, 0]])
    const left = () => stores.left({ ...w.aboard()['2'] }, 0)
    expect(left()).toBe(16) // one gone and two still asked for
    word(8)
    word(9)
    expect([left(), spent(w)[0]]).toEqual([16, [3, 0]])
    press(w, 1)
    expect(left()).toBe(15)
    w.set('sim_time', 3.1)
    expect(left()).toBe(16) // never answered
    press(w, 3.1)
    press(w, 3.2)
    word(10)
    expect(left()).toBe(14) // one more gone, and one asked for: the lost one is not counted against either
  })
  it('are drawn as rockets out of their tubes, never as their pod: fins open, the seal gone, along their path, their motor at the tail and its smoke a rocket\'s', () => {
    const w = armed({ model: true })
    Object.assign(w.ownship, { velx: 0, velz: 250 }) // its nose not along the model's own
    ;(w.ownship as unknown as { racks: { nodes: Record<string, unknown> } }).racks.nodes.lau612c = (w.ownship as unknown as { racks: { nodes: Record<string, unknown> } }).racks.nodes.blu1112
    press(w, 0)
    const piece = w.pieces[0] as THREE.Object3D
    expect([w.pieces.length, piece.getObjectByName('body')!.visible, piece.getObjectByName('seal')!.visible]).toEqual([1, true, false])
    expect(w.posed.map((posed) => posed.slice(2))).toEqual([['open', 1]])
    expect([piece.userData.round, piece.children.map((child) => child.name)]).toEqual(['hydra70', ['full']]) // held, for its distant stage to stand in
    w.tell([{ number: 1, position: { x: 50, y: 2990, z: 20 }, velocity: { x: 0, y: -300, z: 300 }, fate: 0, open: 0, burning: true }])
    w.bombs_update(0.1)
    expect(piece.position.toArray()).toEqual([50, 2990, 20])
    const nose = new THREE.Vector3(1, 0, 0).applyQuaternion(piece.quaternion)
    expect([nose.x, nose.y, nose.z].map((v) => v + 0)).toEqual([0, -Math.SQRT1_2, Math.SQRT1_2].map((v) => expect.closeTo(v, 6)))
    expect(w.judged).toEqual([])
    const rocket = piece.userData.burns as { size: number; life: number }
    expect([rocket.size, rocket.life].every((v) => v > 0)).toBe(true)
    expect(rocket.size).toBeLessThan(0.5) // of a missile's
    expect(w.launches).toEqual(['heard'])
    w.tell([{ number: 1, position: { x: 50, y: 2990, z: 80 }, velocity: { x: 0, y: 0, z: 800 }, fate: 0, open: 0, burning: false }])
    w.bombs_update(0.1)
    expect(w.flames).toEqual([{ round: 1, burning: true, at: [50, 2990, 20], motor: rocket }, { round: 1, burning: false, at: [50, 2990, 80], motor: rocket }]) // its smoke, and the end of it
    expect(w.launches).toHaveLength(1)
    w.tell([{ number: 1, position: { x: 900, y: 5, z: 20 }, velocity: { x: 300, y: -20, z: 0 }, fate: 1 }])
    w.bombs_update(1)
    expect([w.pieces.length, w.explosions[0].slice(0, 5)]).toEqual([0, [900, 5, 20, 'ground', 1.04]])
  })
  it('burn as large a motor as their own, a Zuni\'s between a Hydra 70\'s and a missile\'s, and burst with their own charge', () => {
    const w = armed({ model: true, selected: 'lau10', loadout: { '2': { fixture: 'bru33', stores: ['lau10', ''] } } })
    ;(w.ownship as unknown as { racks: { nodes: Record<string, unknown> } }).racks.nodes.lau102c = (w.ownship as unknown as { racks: { nodes: Record<string, unknown> } }).racks.nodes.blu1112
    press(w, 0)
    w.tell([{ number: 1, position: { x: 50, y: 2990, z: 20 }, velocity: { x: 0, y: -300, z: 300 }, fate: 0, open: 0, burning: true }])
    w.bombs_update(0.1)
    const [{ motor }] = w.flames as unknown as { motor: { size: number } }[]
    expect([motor.size > 0.5, motor.size < 1]).toEqual([true, true])
    expect(w.launches).toEqual(['heard'])
    w.tell([{ number: 1, position: { x: 900, y: 5, z: 20 }, velocity: { x: 300, y: -20, z: 0 }, fate: 1 }])
    w.bombs_update(1)
    expect(w.explosions[0].slice(3, 5)).toEqual(['ground', 4.31])
    expect(w.ownship.loadout['2']).toEqual({ fixture: 'bru33', stores: ['lau10', ''], spent: [1, 0] })
  })
  it('fly unseen until their model lands, which is fetched, and never as their pod', () => {
    const w = armed({ model: true, unfetched: true })
    ;(w.ownship as unknown as { racks: { nodes: Record<string, unknown> } }).racks.nodes.lau612c = (w.ownship as unknown as { racks: { nodes: Record<string, unknown> } }).racks.nodes.blu1112
    press(w, 0)
    expect([w.bombs.size, w.pieces.length, w.fetched]).toEqual([1, 0, ['hydra70']])
  })
  it('stay in CCIP with a target designated off its pipper, going on the press', () => {
    const w = armed({ designation: { stage: 'tgt', sensor: 'ccip' } })
    press(w, 0)
    expect(w.drops).toHaveLength(1)
  })
})

describe('a bomb release', () => {
  it('lets each named station holding the selected bomb go in single player, with the program\'s fuzing, and takes it off the loadout', () => {
    const w = world({ model: true })
    expect(w.bomb_release([2, 8])).toEqual([2, 8])
    expect(w.drops).toEqual([['blu1112', 1, 'off', 'delay1', 'free', 1688, null], ['blu1118', 2, 'off', 'delay1', 'free', 1688, null]]) // a plain bomb is given no point to make
    expect(w.ownship.loadout['2'].stores).toEqual([''])
    expect(w.ownship.loadout['8'].stores).toEqual([''])
    expect(w.ownship.loadout['3'].stores).toEqual(['blu111'])
    expect([...w.bombs.keys()]).toEqual([1, 2])
    expect(w.bombs.get(1)!.position.toArray()).toEqual([10, 3000, 20])
    expect(w.pieces.length).toBe(1) // station 2's store copied off the jet; the model has no node for station 8's
    expect(w.owed()).toBeNull()
  })

  it('leaves the arming wire and the switch\'s cable and lanyard with the jet: the falling copy hides them', () => {
    const w = world({ model: 'whole' })
    expect(w.bomb_release([2])).toEqual([2])
    const copy = w.pieces[0] as THREE.Object3D
    expect(copy.getObjectByName('hung')!.visible).toBe(false)
    expect(copy.getObjectByName('body')!.visible).toBe(true)
    const hung = (w.ownship as unknown as { racks: { nodes: Record<string, THREE.Object3D> } }).racks.nodes.blu1112
    expect(hung.getObjectByName('hung')!.visible).toBe(true) // the one hung there, as it was
  })

  it('keeps a captive missile on its rail, never ready, asking the core for nothing', () => {
    const w = world({ aircraft: 'a10c', selected: 'agm65d', loadout: { '3': { fixture: 'lau117', stores: ['agm65d'] } } })
    expect([w.bomb_release([3]), w.drops.length]).toEqual([[], 0])
  })
  it('keeps the F/A-18C\'s Harpoon on its pylon, and lets a bomb beside it go', () => {
    const w = world({ selected: 'agm84d', loadout: { '3': { fixture: 'pylon', stores: ['agm84d'] } } })
    expect([w.bomb_release([3]), w.drops.length]).toEqual([[], 0])
    const b = world({ selected: 'blu111', loadout: { '3': { fixture: 'pylon', stores: ['blu111'] } } })
    expect([b.bomb_release([3]), b.drops.map((d) => d[0])]).toEqual([[3], ['blu1113']])
  })
  it('keeps the F/A-18C\'s HARM on its launcher, and lets the F-16\'s go', () => {
    const release = (aircraft: string | undefined, fixture: string) => {
      const w = world({ aircraft, selected: 'agm88', loadout: { '3': { fixture, stores: ['agm88'] } } })
      return [w.bomb_release([3]), w.drops.map((d) => d[0])]
    }
    expect([release(undefined, 'lau118'), release('f16c52', 'launcher')]).toEqual([[[], []], [[3], ['agm883']]])
  })
  it('lets an anti-ship missile go only at a ship the radar tracks, and a bomb whatever it tracks', () => {
    const load = { '3': { fixture: 'rack', stores: ['yj83k'] } }
    const gone = (track: Setting['track']) => world({ aircraft: 'j15t', selected: 'yj83k', loadout: structuredClone(load), track }).bomb_release([3])
    expect([gone({ id: 'ship', kind: 'sea' }), gone(null), gone({ id: null, kind: 'ftt' }), gone({ id: 'truck', kind: 'gmtt' })]).toEqual([[3], [], [], []])
    expect(world({ track: null }).bomb_release([7])).toEqual([7])
  })

  describe('from inside a weapon bay', () => {
    const load = () => ({ '2': { fixture: 'ejector', stores: ['kh58'] }, '5': { fixture: 'ejector', stores: ['kh69'] } })
    const bayed = (setting: Setting = {}) => world({ aircraft: 'su57', selected: 'kh58', loadout: load(), ...setting })
    const pass = (w: World, seconds: number) => {
      for (let t = 0; t < seconds * 60 - 1e-6; t++) {
        w.doors.step(1 / 60)
        w.bombs_unload()
      }
    }
    it('waits for the doors from the one press, and goes once, as they stand open', () => {
      const w = bayed()
      expect(w.bomb_release([2])).toEqual([2])
      expect([w.drops.length, w.doors.called(), w.ownship.loadout['2'].stores]).toEqual([0, 1, ['kh58']])
      expect(w.bomb_release([2])).toEqual([]) // it is on its way already
      pass(w, 0.9)
      expect(w.drops).toEqual([])
      pass(w, 0.2)
      expect(w.drops).toEqual([['kh582', 1, 'off', 'delay1', 'free', 1688, null]])
      expect([w.ownship.loadout['2'].stores, w.ownship.loadout['5'].stores, w.bombs.get(1)!.store]).toEqual([[''], ['kh69'], 'kh58'])
      w.sms_delivery.selected = 'kh69'
      expect([w.bomb_release([5]), w.drops.length]).toEqual([[5], 2]) // by the same open doors, on the press
    })
    it('stays with the doors kept shut, and does not wait for their switch', () => {
      const w = bayed()
      w.doors.order = -1
      expect(w.bomb_release([2])).toEqual([])
      w.doors.order = 0
      pass(w, 2)
      w.bomb_release([2])
      pass(w, 0.5)
      w.doors.order = -1 // shut in as they open
      pass(w, 0.1)
      w.doors.order = 0
      pass(w, 2)
      expect([w.drops, w.ownship.loadout['2'].stores, w.bomb_release([2])]).toEqual([[], ['kh58'], [2]])
    })
    it('stays with a jet that goes down as they open', () => {
      const w = bayed()
      w.bomb_release([2])
      w.set('crash_t', 1)
      pass(w, 2)
      expect([w.drops, w.ownship.loadout['2'].stores]).toEqual([[], ['kh58']])
    })
    it('in a match is asked for at once, and awaited as long again as the doors take', () => {
      const w = bayed({ multiplayer: true })
      expect(w.bomb_release([2])).toEqual([2])
      expect(w.owed()).toMatchObject({ store: 'kh58', stations: [2] })
      const waits = [0.5, 2.9, 3.1].map((time) => (w.set('sim_time', time), w.aboard()['2'].stores[0]))
      expect(waits).toEqual(['', '', 'kh58'])
      pass(w, 2)
      expect(w.drops).toEqual([]) // the server's to let go
    })
    it('spreads the wings it was carried with folded', () => {
      const w = bayed({ model: true })
      w.bomb_release([2])
      pass(w, 1.1)
      for (const open of [0, 0.25]) {
        w.tell([{ number: 1, position: at(500, 1500, 20), velocity: at(240, -20, 0), fate: 0, open }])
        w.bombs_update(1 / 60)
      }
      expect(w.posed.map((each) => each.slice(2))).toEqual([['open', 0.25], ['fold', 0.75]])
    })
  })

  it('releases nothing from a station the core does not find carrying the bomb', () => {
    const w = world({ refuse: true })
    expect(w.bomb_release([2])).toEqual([])
    expect(w.ownship.loadout['2'].stores).toEqual(['blu111'])
    expect(w.bombs.size).toBe(0)
  })

  it('leaves out a station that is not one, one named twice, and one holding another store', () => {
    const w = world()
    expect(w.bomb_release([1, 9, 5, 2.5, 3, 3])).toEqual([3])
    expect(dropped(w)).toEqual([3])
  })

  it('releases nothing outside a mission open to air-to-ground, outside A/G, unarmed, on the ground, before a joust\'s merge, with no bomb selected, without MC 2 or under a program that cannot release', () => {
    for (const setting of [{ rule: false }, { master: 'nav' }, { armed: false }, { grounded: true }, { crashed: true }, { flying: false }, { hold: true }, { selected: '' }, { selected: '9m' }, { computer: false }, { program: { electronic: 'off' } }]) {
      const w = world(setting)
      expect(w.bomb_release([1, 2, 3]), JSON.stringify(setting)).toEqual([]) // station 1 holds a 9M, which a 9M selected must not let go
      expect(w.ownship.loadout['1'].stores).toEqual(['9m'])
      expect(w.drops).toEqual([])
      expect(w.ownship.loadout['2'].stores).toEqual(['blu111'])
    }
  })

  it('in a match asks the server on the next sample, two releases before it goes riding together, and takes a bomb off when the server says it went (#592)', () => {
    const w = world({ multiplayer: true, model: true })
    expect(w.bomb_release([2])).toEqual([2])
    expect(w.bomb_release([8, 2])).toEqual([8]) // station 2 asked already: not asked again while its answer is awaited
    expect(w.owed()).toEqual({ store: 'blu111', stations: [2, 8], mechanical: 'off', electronic: 'delay1', drag: 'free' })
    expect(w.drops).toEqual([])
    expect(w.bombs.size).toBe(0) // the server's word brings its copy
    expect([w.ownship.loadout['2'].stores, w.ownship.loadout['8'].stores]).toEqual([['blu111'], ['blu111']]) // and the bombs stay aboard until it comes
    w.bomb_copied({ number: 40, station: 2, entry: 'blu1112', store: 'blu111', position: [0, 3000, 0], velocity: [250, 0, 0], clock: 1 }, 5)
    expect(w.ownship.loadout['2'].stores).toEqual(['blu111']) // another jet's bomb from his station 2 takes nothing off ours
    w.bomb_copied({ number: 41, station: 2, entry: 'blu1112', store: 'blu111', position: [0, 3000, 0], velocity: [250, 0, 0], clock: 1 }, 3)
    expect(w.ownship.loadout['2'].stores).toEqual(['']) // ours, the server's word: off the jet
    expect(w.pieces.length).toBe(1) // its copy took its store's piece off the jet before the racks lost it
    expect(w.ownship.loadout['8'].stores).toEqual(['blu111'])
    w.set('sim_time', 1.9)
    expect(w.bomb_release([8])).toEqual([]) // station 8's answer still awaited
    w.set('sim_time', 2)
    expect(w.bomb_release([8])).toEqual([8]) // never answered: the release the server did not take is asked again
  })

  it('in a match takes each train release from the next station, those asked and unanswered left out', () => {
    const w = world({ multiplayer: true, program: { quantity: 3, interval: 100 } })
    for (const t of [0, 0.13, 0.25]) {
      w.set('sim_time', t)
      w.release_hold(true)
    }
    expect(w.owed()!.stations).toEqual([2, 8, 3])
    expect(w.ownship.loadout['7'].stores).toEqual(['blu111'])
  })

  it('takes the UFC\'s program page off with the last bomb gone, as the weapon unselected by its pushbutton does (#591)', () => {
    const w = world({ loadout: { '3': { fixture: 'pylon', stores: ['blu111'] } } })
    w.ufc.func = 'bomb'
    expect(w.bomb_release([3])).toEqual([3])
    expect([w.sms_delivery.selected, w.ufc.func]).toEqual(['', ''])
    const left = world()
    left.ufc.func = 'bomb'
    left.bomb_release([2])
    expect([left.sms_delivery.selected, left.ufc.func]).toEqual(['blu111', 'bomb']) // bombs still aboard: the program stays
    const match = world({ multiplayer: true, loadout: { '3': { fixture: 'pylon', stores: ['blu111'] } } })
    match.ufc.func = 'bomb'
    match.bomb_release([3])
    expect(match.ufc.func).toBe('bomb') // asked, not gone
    match.bomb_copied({ number: 9, station: 3, entry: 'blu1113', store: 'blu111', position: [0, 3000, 0], velocity: [250, 0, 0], clock: 1 }, 3)
    expect([match.sms_delivery.selected, match.ufc.func]).toEqual(['', ''])
  })

  it('keeps the life\'s launch order, its fires and its magazines through a release: no AIM-120 fired comes back, and a burning round still goes first (#593)', () => {
    const fit = { '1': { fixture: 'rail', stores: ['9m'] }, '9': { fixture: 'rail', stores: ['9m'] }, '4': { fixture: 'rail', stores: ['120c'] }, '6': { fixture: 'rail', stores: ['120c'] },
      '2': { fixture: 'pylon', stores: ['blu111'] }, '8': { fixture: 'pylon', stores: ['blu111'] } }
    const w = world({ loadout: fit })
    Object.assign(w.ownship, { msl: 2, amraam: 1 }) // one AIM-120 fired
    stores.ignite(w.ownship, '9m1') // the port tip's motor alight on its rail: it goes next
    expect(stores.sequence(w.ownship).heaters[0]).toBe('9m1')
    expect(w.bomb_release([2])).toEqual([2])
    expect(w.ownship.loadout['2'].stores).toEqual([''])
    expect([w.ownship.amraam, w.ownship.msl]).toEqual([1, 2])
    expect(stores.sequence(w.ownship).heaters[0]).toBe('9m1')
    expect([...w.ownship.cooking!]).toEqual(['9m1'])
  })
})

// Pairs on BRU-33 racks: each release takes one bomb a station, the outboard first, side by side across the jet.
describe('a release from twin racks', () => {
  const pairs = () => ({ '2': { fixture: 'bru33', stores: ['blu111', 'blu111'] }, '8': { fixture: 'bru33', stores: ['blu111', 'blu111'] } })
  const held = (w: World) => [w.ownship.loadout['2'].stores, w.ownship.loadout['8'].stores]
  const copied = (number: number, station: number, entry: string) => ({ number, station, entry, store: 'blu111', position: [0, 3000, 0], velocity: [250, 0, 0], clock: 1 })
  it('lets one go at a time, and leaves the rack and its other bomb', () => {
    const w = world({ loadout: pairs() })
    expect(w.bomb_release([2])).toEqual([2])
    expect(w.drops.map((d) => d[0])).toEqual(['blu1112c'])
    expect(w.ownship.loadout['2']).toEqual({ fixture: 'bru33', stores: ['', 'blu111'] })
    expect(w.bomb_release([2, 2])).toEqual([2]) // one left there
    expect(w.drops.map((d) => d[0])).toEqual(['blu1112c', 'blu1112d'])
    expect(w.ownship.loadout['2']).toEqual({ fixture: 'bru33', stores: ['', ''] })
  })
  it('runs a train side by side, and two from one station when it is named twice', () => {
    const w = world({ loadout: pairs(), program: { quantity: 4, interval: 0 } })
    w.release_hold(true)
    expect(w.drops.map((d) => d[0])).toEqual(['blu1112c', 'blu1118c', 'blu1112d', 'blu1118d'])
    const both = world({ loadout: pairs() })
    expect(both.bomb_release([8, 8])).toEqual([8, 8])
    expect(both.drops.map((d) => d[0])).toEqual(['blu1118c', 'blu1118d'])
  })
  it('in SIM counts both of a pair, and lets neither go', () => {
    const w = world({ loadout: pairs(), sim: true })
    expect(w.bomb_release([2, 2, 2])).toEqual([2, 2])
    expect(w.drops).toEqual([])
    expect(held(w)).toEqual([['blu111', 'blu111'], ['blu111', 'blu111']])
  })
  it('in a match names a station again for each bomb it lets go, and takes each off as the server names it', () => {
    const w = world({ loadout: pairs(), multiplayer: true })
    expect(w.bomb_release([2])).toEqual([2])
    expect(w.bomb_release([2])).toEqual([2]) // the other one: the first is asked for already
    expect(w.bomb_release([2])).toEqual([])
    expect(w.owed()).toMatchObject({ store: 'blu111', stations: [2, 2] })
    w.bomb_copied(copied(1, 2, 'blu1112c'), 5)
    expect(held(w)[0]).toEqual(['blu111', 'blu111']) // another jet's
    w.bomb_copied(copied(2, 2, 'blu1112c'), 3)
    expect(held(w)[0]).toEqual(['', 'blu111'])
    expect(w.bomb_release([2])).toEqual([]) // the second's answer still awaited
    w.set('sim_time', 2)
    expect(w.bomb_release([2])).toEqual([2])
    w.bomb_copied(copied(3, 2, 'blu1112d'), 3)
    expect(held(w)[0]).toEqual(['', ''])
    w.bomb_copied(copied(4, 8, 'blu1112c'), 3) // an entry its station does not carry
    expect(held(w)[1]).toEqual(['blu111', 'blu111'])
  })
  it("takes another jet's bomb off his racks as the server names it, so that the roster after it finds nothing more gone", () => {
    const w = world({ multiplayer: true })
    Object.assign(w.remotes.get(5)!, { loadout: pairs(), msl: 0 })
    w.bomb_copied(copied(1, 8, 'blu1118c'), 5)
    expect(w.remotes.get(5)!.loadout!['8']).toEqual({ fixture: 'bru33', stores: ['', 'blu111'] })
    expect(w.remotes.get(5)!.loadout!['2']).toEqual(pairs()['2'])
    expect(w.ownship.loadout['8'].stores).toEqual(['blu111'])
  })
  it('in a match holds another weapon\'s release until the first has gone to the server', () => {
    const w = world({ multiplayer: true, loadout: { '2': { fixture: 'pylon', stores: ['blu111'] }, '8': { fixture: 'pylon', stores: ['gbu12'] } } })
    expect(w.bomb_release([2])).toEqual([2])
    w.sms_delivery.selected = 'gbu12'
    Object.assign(delivery.current(w.sms_delivery)!, { mechanical: 'off', electronic: 'delay1' })
    expect(w.bomb_release([8])).toEqual([])
    expect(w.owed()).toMatchObject({ store: 'blu111', stations: [2] })
    w.set('bomb_owed', null) // as a sample that carries it leaves it
    expect(w.bomb_release([8])).toEqual([8])
    expect(w.owed()).toMatchObject({ store: 'gbu12', stations: [8] })
  })
  it('goes by the order again once the station a STEP chose has let one go', () => {
    const w = world({ loadout: pairs() })
    expect(delivery.step(w.sms_delivery, w.ownship.loadout)).toBe(true)
    expect(delivery.priority(w.sms_delivery, w.ownship.loadout)).toBe(8)
    w.bomb_release([8])
    expect([w.sms_delivery.station, delivery.priority(w.sms_delivery, w.ownship.loadout)]).toEqual([0, 2])
  })
})

// The weapon release button (#22): held, the program's train, QTY bombs, MULT at a time, INT apart.
describe('the weapon release button', () => {
  const hold = (w: World, t: number, down = true) => { w.set('sim_time', t); w.release_hold(down) }
  it('in CCIP lets the first go on the press and the rest INT feet of ground apart, QTY in all', () => {
    const w = world({ program: { mode: 'ccip', quantity: 3, multiple: 1, interval: 100 } }) // 100 ft at 250 m/s: 0.122 s
    hold(w, 0)
    expect(dropped(w)).toEqual([2])
    expect(w.hotas.release).toBe(true)
    hold(w, 0.12)
    expect(dropped(w)).toEqual([2])
    hold(w, 0.13)
    expect(dropped(w)).toEqual([2, 8])
    hold(w, 0.24)
    expect(dropped(w)).toEqual([2, 8])
    hold(w, 0.25)
    expect(dropped(w)).toEqual([2, 8, 3])
    hold(w, 1)
    expect(dropped(w)).toEqual([2, 8, 3]) // QTY away, the fourth stays
    expect(w.ownship.loadout['7'].stores).toEqual(['blu111'])
  })
  it('turns the feet into time by the ground speed', () => {
    const w = world({ program: { quantity: 2, interval: 100 } })
    w.ownship.velx = 0
    w.ownship.velz = -125 // 0.244 s, whichever way the jet goes
    hold(w, 0)
    hold(w, 0.24)
    expect(dropped(w)).toEqual([2])
    hold(w, 0.25)
    expect(dropped(w)).toEqual([2, 8])
  })
  it('in MAN spaces them INT milliseconds apart', () => {
    const w = world({ program: { mode: 'manual', quantity: 2, interval: 500 } })
    hold(w, 0)
    hold(w, 0.49)
    expect(dropped(w)).toEqual([2])
    hold(w, 0.5)
    expect(dropped(w)).toEqual([2, 8])
  })
  it('lets MULT go at once from the stations next in the order, and the whole train at once at INT 0', () => {
    const w = world({ program: { quantity: 4, multiple: 2, interval: 0 } })
    hold(w, 0)
    expect(dropped(w)).toEqual([2, 8, 3, 7])
    const pairs = world({ program: { quantity: 3, multiple: 2, interval: 100 } })
    hold(pairs, 0)
    expect(dropped(pairs)).toEqual([2, 8])
    hold(pairs, 0.13)
    expect(dropped(pairs)).toEqual([2, 8, 3]) // the last of QTY alone
  })
  it('stops the train when let go, and starts a new one on the next press', () => {
    const w = world({ program: { quantity: 3, interval: 100 } })
    hold(w, 0)
    hold(w, 0.05, false)
    expect(w.hotas.release).toBe(false)
    hold(w, 0.3, false)
    expect(dropped(w)).toEqual([2])
    hold(w, 0.5)
    expect(dropped(w)).toEqual([2, 8])
    hold(w, 0.6)
    expect(dropped(w)).toEqual([2, 8])
    hold(w, 0.63)
    expect(dropped(w)).toEqual([2, 8, 3])
  })
  it('lets nothing more go held past its train, until pressed again', () => {
    const w = world()
    hold(w, 0)
    hold(w, 2)
    expect(dropped(w)).toEqual([2])
    hold(w, 2.1, false)
    hold(w, 2.2)
    expect(dropped(w)).toEqual([2, 8])
  })
  it('ends the train at a refused release, and starts none held into a release condition', () => {
    const w = world({ program: { quantity: 3, interval: 100 } })
    hold(w, 0)
    w.set('master', 'nav')
    hold(w, 0.13)
    w.set('master', 'ag')
    hold(w, 0.26)
    expect(dropped(w)).toEqual([2])
    const late = world({ master: 'nav' })
    hold(late, 0)
    late.set('master', 'ag')
    hold(late, 0.5)
    expect(dropped(late)).toEqual([])
  })
  it('ends a train under way with the mission it flew in', () => {
    const w = world({ program: { quantity: 3, interval: 100 } })
    hold(w, 0)
    w.bombs_clear() // a new mission's reset
    hold(w, 0.13)
    expect(dropped(w)).toEqual([2])
  })
  // AUTO (#21): the press is consent; the train starts at the release point the solution gives, worked out at aiming_at
  const solved = (go: number, command = 0) => ({ mode: 'auto', fall: { time: 20 }, auto: { go, steer: 0, command, range: 5000 } })
  it('in AUTO lets the train go at the solution\'s release point while held, once a press', () => {
    const w = world({ program: { mode: 'auto', quantity: 2, interval: 100 }, aiming: solved(1) })
    hold(w, 0)
    hold(w, 0.99)
    expect(dropped(w)).toEqual([]) // the press alone lets nothing go
    hold(w, 1)
    expect(dropped(w)).toEqual([2])
    hold(w, 1.13)
    expect(dropped(w)).toEqual([2, 8]) // the rest INT feet apart, as in CCIP
    expect(w.fallen()).toEqual({ at: 21.13, word: 'TTI' })
    w.set('aiming_at', 2)
    hold(w, 3.5)
    expect(dropped(w)).toEqual([2, 8]) // still held past a train: no second
  })
  it('in AUTO releases nothing on a press made after the point, nor without a solution to steer by', () => {
    const late = world({ program: { mode: 'auto', quantity: 4, interval: 0 }, aiming: solved(1) })
    hold(late, 1 + aiming.LATE + 0.01)
    hold(late, 1.5)
    expect(dropped(late)).toEqual([]) // its bombs would fall long
    hold(late, 1.6, false)
    late.set('aiming_at', 2)
    hold(late, 2.5)
    hold(late, 3)
    expect(dropped(late)).toEqual([2, 8, 3, 7]) // the next press, made before its point, takes the next
    for (const setting of [{ aiming: { mode: 'auto', fall: { time: 20 }, auto: null } }, { aiming: solved(1, 2) }]) {
      const w = world({ program: { mode: 'auto', quantity: 4, interval: 0 }, ...setting })
      hold(w, 0)
      hold(w, 1)
      hold(w, 5)
      expect(dropped(w), JSON.stringify(setting)).toEqual([]) // no target, or one more than 90° off the flight path
    }
    const early = world({ program: { mode: 'auto', quantity: 4, interval: 0 }, aiming: solved(1) })
    hold(early, 0)
    hold(early, 0.5, false)
    hold(early, 1, false)
    expect(dropped(early), 'let go before the point: the consent goes with it').toEqual([])
    hold(early, 1 + aiming.LATE / 2)
    expect(dropped(early), 'a fresh press just past the point still makes it').toEqual([2, 8, 3, 7])
  })
  it('in CCIP with a target designated off its cross works as AUTO, and with one designated otherwise as CCIP', () => {
    const designated = world({ program: { mode: 'ccip', quantity: 1 }, aiming: solved(1), designation: { stage: 'tgt', sensor: 'ccip' } })
    hold(designated, 0)
    expect(dropped(designated)).toEqual([])
    hold(designated, 1)
    expect(dropped(designated)).toEqual([2])
    const waypoint = world({ program: { mode: 'ccip', quantity: 1 }, aiming: { mode: 'ccip', fall: { time: 9 } }, designation: { stage: 'tgt' } })
    hold(waypoint, 0)
    expect(dropped(waypoint)).toEqual([2])
    expect(waypoint.fallen()).toEqual({ at: 9, word: 'TOF' })
  })
  it('in SIM goes through the release for the HUD and lets nothing leave the jet', () => {
    const w = world({ sim: true, program: { mode: 'ccip', quantity: 2, interval: 0 }, aiming: { mode: 'ccip', fall: { time: 12 } } })
    hold(w, 0)
    expect(w.drops).toEqual([])
    expect(w.ownship.loadout['2'].stores).toEqual(['blu111'])
    expect(w.fallen()).toEqual({ at: 12, word: 'TOF' }) // the HUD counts down to an impact that never comes
    expect(world({ sim: true }).bomb_release([2, 2, 3, 5])).toEqual([2, 3]) // each station once, and none without the bomb
    expect(world({ sim: true, selected: '' }).bomb_release([2])).toEqual([])
    expect(world({ sim: true, master: 'nav' }).bomb_release([2])).toEqual([])
  })
  it('plays the release tone over the radio TONE names, at its volume, while held at ARM', () => {
    const w = world()
    hold(w, 0)
    expect(w.release_tone()).toBe(0) // TONE unboxed
    delivery.tone(w.sms_delivery)
    expect(w.release_tone()).toBe(0.6) // TONE1, COMM 1
    delivery.tone(w.sms_delivery)
    expect(w.release_tone()).toBe(0.8) // TONE2, COMM 2
    w.arms.arm = false
    expect(w.release_tone()).toBe(0)
    w.arms.arm = true
    w.uhf.two.on = false
    expect(w.release_tone()).toBe(0)
    w.uhf.two.on = true
    w.power.essential = false
    expect(w.release_tone()).toBe(0)
    w.power.essential = true
    hold(w, 1, false)
    expect(w.release_tone()).toBe(0)
  })
})

describe('a bomb in its fall', () => {
  it('in single player follows the core, bursts where its fuze functions, at sea as spray, and is recorded once with its end', () => {
    const w = world({ model: true })
    w.bomb_release([2, 3])
    w.tell([
      { number: 1, position: at(500, 1500, 20), velocity: at(240, -100, 0), fate: 0 },
      { number: 2, position: at(5000, 0.2, 20), velocity: at(200, -200, 0), fate: 1 },
    ])
    w.bombs_update(1 / 60)
    expect(w.bombs.get(1)!.position.toArray()).toEqual([500, 1500, 20])
    expect(w.explosions).toEqual([[5000, 0.2, 20, 'water', 89]]) // sized by the BLU-111's charge (#44)
    expect([...w.bombs.keys()]).toEqual([1])
    expect(w.bomb_ends).toMatchObject([{ number: 2, fate: 'burst', aloft: false }])
    w.tell([{ number: 1, position: at(6000, 40, 20), velocity: at(200, -200, 0), fate: 1 }])
    w.bombs_update(1 / 60)
    expect(w.explosions[1]).toEqual([6000, 40, 20, 'ground', 89]) // on the land, fire and dust
    expect(w.pieces).toEqual([]) // both copies of the stores put away
  })

  it('opens its retarding tail as far as the core says it stands', () => {
    const w = world({ model: true })
    w.bomb_release([2])
    w.tell([{ number: 1, position: at(500, 1500, 20), velocity: at(240, -100, 0), fate: 0, open: 0 }])
    w.bombs_update(1 / 60)
    expect(w.posed).toEqual([])
    w.tell([{ number: 1, position: at(510, 1499, 20), velocity: at(238, -101, 0), fate: 0, open: 0.5 }])
    w.bombs_update(1 / 60)
    expect(w.posed).toHaveLength(1)
    expect(w.posed[0][0]).toBe(w.bombs.get(1)!.piece)
    expect(w.posed[0].slice(1)).toEqual([{ points: { length: 2 } }, 'open', 0.5])
    expect((w.bombs.get(1) as unknown as { open: number }).open).toBe(0.5) // which its distant stage is judged by
  })

  it('falls on and bursts after the pilot is down, its end recorded, in single player and in a match (#597)', () => {
    for (const multiplayer of [false, true]) {
      const w = world({ multiplayer })
      if (multiplayer) w.bomb_copied({ number: 1, station: 2, entry: 'blu1112', store: 'blu111', position: [0, 3000, 0], velocity: [250, 0, 0], clock: 1 }, 5)
      else w.bomb_release([2])
      w.set('crash_t', 1)
      w.tell([{ number: 1, position: at(400, 1500, 0), velocity: at(200, -150, 0), fate: 0 }])
      w.crashed(1 / 60)
      expect(w.bombs.get(1)!.position.toArray(), `multiplayer ${multiplayer}`).toEqual([400, 1500, 0])
      w.tell([{ number: 1, position: at(900, 30, 0), velocity: at(200, -200, 0), fate: 1 }])
      w.crashed(1 / 60)
      if (multiplayer) expect(w.bombs.get(1)!.landed).toBe(0) // landed, awaiting the server's burst
      else {
        expect(w.explosions).toEqual([[900, 30, 0, 'ground', 89]])
        expect(w.bomb_ends).toMatchObject([{ number: 1, fate: 'burst' }])
      }
    }
  })

  it('bursts on the ground wherever the land lies under the frame, and in the air on a jet it struck', () => {
    // Land far from the frame's anchor lies under the 2 m explosion_at reads a
    // burst of no kind as the sea by, so the ground is told outright.
    const w = world()
    w.bomb_release([2, 3])
    w.tell([
      { number: 1, position: at(7000, 1.5, 0), velocity: at(200, -200, 0), fate: 1 },
      { number: 2, position: at(900, 0.3, 0), velocity: at(200, -200, 0), fate: 1, aloft: true },
    ])
    w.bombs_update(1 / 60)
    expect(w.explosions).toEqual([
      [7000, 1.5, 0, 'ground', 89],
      [900, 0.3, 0, 'air', 89], // struck low over the sea, it bursts on the jet
    ])
    expect(w.bomb_ends).toMatchObject([{ number: 1, aloft: false }, { number: 2, aloft: true }])
  })

  it("reads each bomb's record in the words the core writes it", () => {
    const flight = readFileSync(fileURLToPath(new URL('./flight.ts', import.meta.url)), 'utf8')
    const core = readFileSync(fileURLToPath(new URL('../../../../../world/wasm/bomb.go', import.meta.url)), 'utf8')
    const words = Number(/\nconst bomb_record = (\d+)/.exec(core)?.[1])
    expect(Number(/\nconst BOMB_RECORD = (\d+)/.exec(flight)?.[1])).toBe(words)
    expect(words).toBe(13)
    expect(flight).toContain('aloft: bomb_out[at + 8] > 0.5,') // whether it met a jet in the air
    expect(flight).toContain('crater: bomb_out[at + 9] > 0 ? [bomb_out[at + 9], bomb_out[at + 10]] : null,') // the crater it dug
    expect(flight).toContain('open: bomb_out[at + 11],') // how far its retarding tail stands open
    expect(flight).toContain('burning: bomb_out[at + 12] > 0.5,') // whether a missile's motor burns
    expect(core).toMatch(/record := \[bomb_record\]float64\{float64\(b\.Number\), (?:[^,{}]+, ){7}flag\(b\.Aloft\), 0, 0, b\.Open\(\), flag\(b\.Burning\(\)\)\}/)
    expect(core).toContain('record[9], record[10] = radius, depth')
    // the most copies the engine asks the core to fly, which the core refuses past (#594)
    expect(Number(/\nexport const BOMBS_TOLD = (\d+)/.exec(flight)?.[1])).toBe(Number(/\nconst bomb_copies = (\d+)/.exec(core)?.[1]))
  })

  it('lays the crater the core says its burst dug', () => {
    const w = world()
    w.bomb_release([2, 3])
    w.tell([
      { number: 1, position: at(900, 0, 0), velocity: at(0, -100, 0), fate: 1, crater: [2, 1.3] },
      { number: 2, position: at(950, 0, 0), velocity: at(0, -100, 0), fate: 1, crater: null },
    ])
    w.bombs_update(1 / 60)
    expect(w.craters).toEqual([[900, 0, 0, 2, 1.3]])
  })

  it('falls dead with no burst when its fuze does not function', () => {
    const w = world()
    w.bomb_release([2])
    w.tell([{ number: 1, position: at(900, 0, 0), velocity: at(0, -100, 0), fate: 2 }])
    w.bombs_update(1 / 60)
    expect(w.explosions).toEqual([])
    expect(w.bomb_ends).toMatchObject([{ number: 1, fate: 'dud' }])
    expect(w.bombs.size).toBe(0)
  })

  it('goes when the core no longer flies it', () => {
    const w = world()
    w.bomb_release([2, 3])
    w.tell([{ number: 2, position: at(0, 2000, 0), velocity: at(0, -100, 0), fate: 0 }])
    w.bombs_update(1 / 60)
    expect([...w.bombs.keys()]).toEqual([2])
  })
})

describe("a match's bomb", () => {
  it('is copied from the state the server says it left at, in the server\'s frame, under its number and the shooter\'s slot', () => {
    const w = world({ multiplayer: true })
    w.bomb_copied({ number: 40, station: 3, entry: 'blu1113', store: 'blu111', position: [1, 2000, 3], velocity: [250, -2, 5], clock: 12.5 }, 5)
    expect(w.copies).toEqual([[40, { x: 1001, y: 2000, z: 3 }, { x: 250, y: -2, z: -5 }, 12.5, 5, 'blu111', false, null, false, 0]])
    expect(w.bombs.get(40)!.owner).toEqual({ name: 'r5' })
    w.bomb_copied({ number: 40, station: 3, entry: 'blu1113', store: 'blu111', position: [1, 2000, 3], velocity: [250, -2, 5], clock: 12.5 }, 5)
    w.bomb_copied({ number: 41, store: 'blu111', position: [1, 'x', 3], velocity: [250, -2, 5], clock: 12.5 }, 5)
    w.bomb_copied({ number: 42, store: '9m', position: [1, 2, 3], velocity: [250, -2, 5], clock: 12.5 }, 5)
    for (const number of [undefined, '43', 43.5, -1]) w.bomb_copied({ number, store: 'blu111', position: [1, 2, 3], velocity: [250, -2, 5], clock: 12.5 }, 5)
    expect(w.copies.length).toBe(1) // the repeat, the garbled one, the heater and the numbers that are none never reach the core
    expect([...w.bombs.keys()]).toEqual([40])
  })

  it("is copied with its tail opening only when the server says true", () => {
    const w = world({ multiplayer: true })
    w.bomb_copied({ number: 50, station: 3, entry: 'blu1113', store: 'blu111', position: [1, 2000, 3], velocity: [250, -2, 5], clock: 12.5, retarded: true }, 5)
    w.bomb_copied({ number: 51, station: 3, entry: 'blu1113', store: 'blu111', position: [1, 2000, 3], velocity: [250, -2, 5], clock: 12.5, retarded: 'yes' }, 5)
    expect(w.copies.map((c) => c.slice(5))).toEqual([['blu111', true, null, false, 0], ['blu111', false, null, false, 0]])
  })

  it("is copied for its terminal pop-up only when the server says true", () => {
    const w = world({ multiplayer: true })
    const skimmer = (number: number, more = {}) => ({ number, station: 2, entry: 'agm84d2', store: 'blu111', position: [1, 300, 3], velocity: [250, 0, 0], clock: 12.5, ...more })
    w.bomb_copied(skimmer(60, { pop: true }), 5)
    w.bomb_copied(skimmer(61, { pop: 'yes' }), 5)
    w.bomb_copied(skimmer(62), 5)
    expect(w.copies.map((c) => c[8])).toEqual([true, false, false]) // only the server's own true flies the climb and the dive; anything else is the skim
  })

  it('copies no more than the core reports a step, and asks for none again while that many fall (#594)', () => {
    const w = world({ multiplayer: true })
    const bomb = (number: number) => ({ number, station: 2, entry: 'blu1112', store: 'blu111', position: [0, 3000, 0], velocity: [250, 0, 0], clock: 1 })
    for (let n = 1; n <= 70; n++) w.bomb_copied(bomb(n), 5)
    expect([w.copies.length, w.bombs.size]).toEqual([64, 64])
    w.bomb_copied(bomb(70), 5)
    expect(w.copies.length).toBe(64)
    w.bombs.get(1)!.landed = 0 // one has landed: the core flies it no more
    w.bomb_copied(bomb(70), 5)
    expect([w.copies.length, w.bombs.has(70)]).toEqual([65, true])
  })

  it('lands and waits for the server\'s burst, which draws it where the server says, or goes after a while without it', () => {
    const w = world({ multiplayer: true, model: true })
    w.bomb_copied({ number: 7, station: 2, entry: 'blu1112', store: 'blu111', position: [0, 3000, 0], velocity: [250, 0, 0], clock: 1 }, 3)
    expect(w.pieces.length).toBe(1) // its store's copy, off the pilot's own jet
    w.tell([{ number: 7, position: at(900, 0.1, 0), velocity: at(0, -100, 0), fate: 2 }])
    w.bombs_update(1 / 60)
    expect(w.explosions).toEqual([]) // its copy's fuze is safe: the server's word says what it did
    expect(w.bombs.get(7)!.landed).toBe(0) // the time it landed, the clock at nought
    expect(w.pieces).toEqual([])
    w.set('sim_time', 9)
    w.tell([]) // the core flies it no more
    w.bombs_update(1 / 60)
    expect(w.bombs.has(7)).toBe(true)
    w.bomb_burst({ number: 7, position: [900, 30, 0], dud: false }, 3)
    expect(w.explosions).toEqual([[1900, 30, 0, 'ground', 89]])
    expect(w.bomb_ends).toMatchObject([{ number: 7, fate: 'burst' }])
    expect(w.bombs.size).toBe(0)
    w.bomb_copied({ number: 8, station: 2, entry: 'blu1112', store: 'blu111', position: [0, 3000, 0], velocity: [250, 0, 0], clock: 1 }, 3)
    w.bombs.get(8)!.landed = 5
    w.set('sim_time', 15)
    w.bombs_update(1 / 60)
    expect(w.bombs.has(8)).toBe(true)
    w.set('sim_time', 15.1)
    w.bombs_update(1 / 60)
    expect(w.bombs.has(8)).toBe(false)
  })

  it('draws no burst for a dud the server reports, and draws one it never saw fall, sized by the store it names', () => {
    const w = world({ multiplayer: true })
    w.bomb_burst({ number: 9, position: [0, 0.5, 0], dud: true }, 5)
    w.bomb_burst({ number: 10, store: 'blu111', position: [0, 0.5, 0], dud: false }, 5)
    w.bomb_burst({ number: 11, position: [0, 0.5, 0], dud: false }, 5)
    expect(w.explosions).toEqual([
      [1000, 0.5, 0, 'water', 89],
      [1000, 0.5, 0, 'water', undefined], // no store named: a warhead's size
    ])
    expect(w.bomb_ends).toMatchObject([{ number: 9, fate: 'dud' }, { number: 10, fate: 'burst', store: 'blu111' }, { number: 11 }])
  })

  it('draws and records nothing for a burst whose number is none, and no store the catalogue lacks (#595)', () => {
    const w = world({ multiplayer: true })
    for (const number of [undefined, 'x', 1.8, -2, '12']) w.bomb_burst({ number, store: 'blu111', position: [0, 0.5, 0], dud: false }, 5)
    expect([w.explosions, w.bomb_ends]).toEqual([[], []])
    w.bomb_burst({ number: 13, store: 'toString', position: [0, 0.5, 0], dud: false }, 5)
    expect(w.explosions).toEqual([[1000, 0.5, 0, 'water', undefined]])
    expect(w.bomb_ends).toMatchObject([{ number: 13, store: '' }])
  })

  it('bursts in the air where the server says it struck a jet', () => {
    const w = world({ multiplayer: true })
    w.bomb_copied({ number: 12, station: 2, entry: 'blu1112', store: 'blu111', position: [0, 3000, 0], velocity: [250, 0, 0], clock: 1 }, 3)
    w.bomb_burst({ number: 12, position: [400, 0.4, 0], dud: false, aloft: true }, 3)
    expect(w.explosions).toEqual([[1400, 0.4, 0, 'air', 89]])
    expect(w.bomb_ends).toMatchObject([{ number: 12, aloft: true }])
  })

  it('lays the crater the server says a burst dug, and none of a size out of reason', () => {
    const w = world({ multiplayer: true })
    w.bomb_burst({ number: 13, store: 'blu111', position: [400, 0.4, 0], dud: false, crater: [2, 1.3] }, 3)
    w.bomb_burst({ number: 14, store: 'blu111', position: [500, 0.4, 0], dud: false, crater: [5000, 1.3] }, 3)
    w.bomb_burst({ number: 15, store: 'blu111', position: [600, 0.4, 0], dud: true, crater: [2, 1.3] }, 3)
    expect(w.craters).toEqual([[1400, 0.4, 0, 2, 1.3]])
    expect(w.bomb_ends).toMatchObject([{ number: 13, crater: [2, 1.3] }, { number: 14, crater: null }, { number: 15 }])
  })
})

describe('the recording', () => {
  it('writes each bomb falling under its number, its shooter\'s colour, and each done once more with its fate', () => {
    const w = world()
    w.bomb_release([2, 3])
    w.tell([
      { number: 1, position: at(500, 1500, 20), velocity: at(0, -100, 0), fate: 0 },
      { number: 2, position: at(5000, 0, 20), velocity: at(200, -200, 0), fate: 1 },
    ])
    w.bombs_update(1 / 60)
    const list: Recorded[] = [{ id: 1, kind: 'Air+FixedWing', name: 'FA-18C', colour: 'Blue', x: 0, y: 0, round: { shooter: 0 } }]
    w.bombs_record(list, (st) => (st === w.ownship ? 1 : undefined))
    expect(list.slice(1)).toMatchObject([
      { id: 2097153, kind: 'Weapon+Bomb', name: 'BLU-111', colour: 'Blue', x: 500, y: 1500, round: { shooter: 1 } },
      { id: 2097154, kind: 'Weapon+Bomb', x: 5000, y: 0, round: { shooter: 1, fate: 'burst' } },
    ])
    expect(list[1].round.fate).toBeUndefined()
    expect(list[2].round.aloft).toBeUndefined() // it met the sea
    const next: Recorded[] = []
    w.bombs_record(next, (st) => (st === w.ownship ? 1 : undefined))
    expect(next.map((o) => o.id)).toEqual([2097153]) // the end is written once
    w.tell([{ number: 1, position: at(600, 900, 20), velocity: at(0, -100, 0), fate: 1, aloft: true }])
    w.bombs_update(1 / 60)
    const struck: Recorded[] = []
    w.bombs_record(struck, (st) => (st === w.ownship ? 1 : undefined))
    expect(struck).toMatchObject([{ id: 2097153, round: { fate: 'burst', aloft: true } }]) // a replay draws it in the air
  })
})

// A cluster bomb (world battle/scatter.go) ends as its case opens in the air, and what it held lands after.
describe('a cluster bomb', () => {
  const opened = (store = 'cbu87') => {
    const w = world({ selected: store, loadout: { '2': { fixture: 'pylon', stores: [store] } } })
    w.bombs.set(4, { store, owner: w.ownship, piece: null, position: new THREE.Vector3(500, 400, 20), velocity: new THREE.Vector3(150, -90, 0), landed: null } as never)
    w.set('sim_time', 100)
    w.held.set(4, [{ x: 900, y: 3, z: 40, delay: 2.5 }, { x: 870, y: 3, z: -10, delay: 3 }])
    w.tell([{ number: 4, position: at(520, 270, 20), velocity: at(150, -100, 0), fate: 1, aloft: true }])
    w.bombs_update(1 / 60)
    return w
  }
  it('opens in the air with no blast of its own, its pieces to burst where and when the core says', () => {
    const w = opened()
    expect([w.explosions, w.bombs.size]).toEqual([[], 0])
    expect(w.strewn).toMatchObject([{ x: 900, y: 3, z: 40, at: 102.5, piece: 'burst' }, { x: 870, z: -10, at: 103 }])
  })
  it("is recorded with where they landed, and a replay lays them on its own ground", () => {
    const w = opened(), list: Recorded[] = []
    w.bombs_record(list, (st) => (st === w.ownship ? 1 : undefined))
    expect(list).toMatchObject([{ name: 'CBU-87', round: { fate: 'burst', aloft: true, pieces: [380, 20, 2.5, 350, -30, 3] } }])
    w.strewn.length = 0
    w.playback_bomb({ id: 4, final: true, x: 20, y: 270, z: 0, properties: { Fate: 'burst', Aloft: '1', Name: 'CBU-87', Pieces: '380|20|2.5|350|-30|3|7' } })
    expect(w.explosions).toEqual([])
    expect(w.strewn).toMatchObject([{ x: 400, y: 12, z: 20, at: 102.5 }, { x: 370, y: 12, z: -30, at: 103 }])
  })
  it("takes a match's from the server, untrusted", () => {
    const w = world({ multiplayer: true })
    w.set('sim_time', 100)
    w.bomb_burst({ number: 9, store: 'cbu87', position: [500, 270, 0], aloft: true, pieces: [[10, 2, 30, 1.5], [1, 2, 3], ['x', 2, 3, 4], [1, 2, 3, -1], [1, 2, 3, 1e9]] }, 5)
    expect(w.explosions).toEqual([])
    expect(w.strewn).toMatchObject([{ x: 1010, y: 2, z: 30, at: 101.5 }]) // in the client's frame, and only the one that can be drawn
    expect(w.strewn.length).toBe(1)
    w.bomb_burst({ number: 10, store: 'cbu87', position: [500, 270, 0], aloft: true, pieces: Array.from({ length: 5000 }, () => [0, 0, 0, 1]) }, 5)
    expect(w.strewn.length).toBe(257)
    w.bomb_burst({ number: 11, store: 'cbu87', position: [500, 270, 0], aloft: true, dud: true }, 5)
    expect([w.explosions, w.strewn.length]).toEqual([[], 257])
  })
})

describe('a replay', () => {
  it("draws a recorded bomb's burst once, where it went off, at sea as spray; a dud's end and its fall draw nothing", () => {
    const w = world()
    const pose = (id: number, final: boolean, fate: string, y: number) => ({ id, final, x: 1, y, z: 2, properties: fate ? { Fate: fate } : ({} as Record<string, string>) })
    w.playback_bomb(pose(1, false, 'burst', 900))
    w.playback_bomb(pose(1, true, 'burst', 0.3))
    w.playback_bomb(pose(1, true, 'burst', 0.3))
    w.playback_bomb(pose(2, true, 'dud', 30))
    w.playback_bomb(pose(3, true, 'burst', 30))
    expect(w.explosions).toEqual([[1, 0.3, 2, 'water', undefined], [1, 30, 2, 'ground', undefined]]) // a bomb named nothing it knows: a warhead's size
  })

  it("draws it the kind it was, sized by the store its name says (#44)", () => {
    const w = world()
    const pose = (id: number, y: number, properties: Record<string, string>) => ({ id, final: true, x: 1, y, z: 2, properties: { Fate: 'burst', Name: 'BLU-111', ...properties } })
    w.playback_bomb(pose(1, 1.5, {}))
    w.playback_bomb(pose(2, 300, { Aloft: '1' }))
    w.playback_bomb(pose(3, 0.2, {}))
    w.playback_bomb(pose(4, 1, { Crater: '2|1.3' }))
    expect(w.explosions).toEqual([
      [1, 1.5, 2, 'ground', 89],
      [1, 300, 2, 'air', 89],
      [1, 0.2, 2, 'water', 89],
      [1, 1, 2, 'ground', 89],
    ])
    expect(w.craters).toEqual([[1, 1, 2, 2, 1.3]]) // the recorded crater, laid where the bomb went off
  })
})

// bombs_harm (#33) shows what flight_bomb_harm says single player's bombs did
// on a step.
describe("single player's bomb harm", () => {
  interface Harm {
    kill: boolean
    hits: number
    mask: number
    by: number
    ship: number
  }
  interface Harmed {
    bombs_harm(h: { own: Harm; bandit: Harm; impacts: Point[]; clouds: number }): void
    state(): { hit_flash: number; own_kills: number; audio: number[]; crashes: unknown[][]; sparks: number[][]; destroyed: string[]; harm: { shot: number; shooter: number; self: number } }
  }
  function harmed(setting: { enemy?: boolean; crashed?: boolean } = {}): Harmed {
    return new Function(
      'THREE',
      'setting',
      `let hit_flash=0, crash_t=setting.crashed?1:0, own_kills=0, has_enemy=setting.enemy??true;
       const audio=[], crashes=[], sparks=[], destroyed=[];
       const audio_hit=(n)=>audio.push(n), crash_ownship=(...a)=>crashes.push(a), hit_sparks=(...a)=>sparks.push(a.slice(0,6)), bandit_destroy=(why)=>destroyed.push(why);
       const _v=new THREE.Vector3(), ship_called=(n)=>n===3?"Zhuhai":"";
       const bandit={ harm:{ shot:-1, shooter:-1, self:4 }, group:{ position:new THREE.Vector3(100,2000,0), quaternion:new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0,1,0),Math.PI/2) }, velx:200, vely:0, velz:-5 };
       ${lift('bombs_harm')}
       return { bombs_harm, state:()=>({ hit_flash, own_kills, audio, crashes, sparks, destroyed, harm:bandit.harm }) };`
    )(THREE, setting) as Harmed
  }
  const none: Harm = { kill: false, hits: 0, mask: 0, by: -1, ship: -1 }

  it("gives a ship's shell's kills to her, whichever jet it was", () => {
    const w = harmed(), shell = { kill: true, hits: 3, mask: 4, by: 131, ship: 3 }
    w.bombs_harm({ own: shell, bandit: none, impacts: [], clouds: 1 })
    expect(w.state().crashes).toEqual([['battle', 'Zhuhai']])
    w.bombs_harm({ own: none, bandit: shell, impacts: [], clouds: 1 })
    expect(w.state().destroyed).toEqual(['battle'])
    expect(w.state().harm).toEqual({ shot: 0, shooter: 3, self: -1 }) // her doing, though it hurt itself before
  })

  it("flashes and thuds for strikes on the pilot's jet, and brings it down by his own weapon when the blast kills it", () => {
    const w = harmed()
    w.bombs_harm({ own: { kill: false, hits: 6, mask: 0, by: 0, ship: -1 }, bandit: none, impacts: [], clouds: 1 })
    expect(w.state()).toMatchObject({ hit_flash: 1, audio: [4], crashes: [] })
    w.bombs_harm({ own: { kill: true, hits: 0, mask: 4, by: 0, ship: -1 }, bandit: none, impacts: [], clouds: 1 })
    expect(w.state().crashes).toEqual([['self', '']])
    const down = harmed({ crashed: true })
    down.bombs_harm({ own: { kill: true, hits: 0, mask: 4, by: 0, ship: -1 }, bandit: none, impacts: [], clouds: 1 })
    expect(down.state().crashes).toEqual([]) // already going down
  })

  it('sparks where the bandit was struck, on its airframe as it flies, and downs it as the pilot\'s weapon\'s verdict when the blast kills it', () => {
    const w = harmed()
    w.bombs_harm({ own: none, bandit: { kill: false, hits: 2, mask: 0, by: 0, ship: -1 }, impacts: [{ x: 1, y: 0, z: 0 }, { x: 0, y: 1, z: 0 }], clouds: 1 })
    const s = w.state()
    expect(s.sparks).toHaveLength(2)
    expect(s.sparks[0][0]).toBeCloseTo(100) // the body's nose turned a quarter about up: +x goes to -z
    expect(s.sparks[0][2]).toBeCloseTo(-1)
    expect(s.sparks[1].slice(1, 6)).toEqual([2001, 0, 200, 0, -5])
    expect([s.own_kills, s.destroyed]).toEqual([0, []])
    w.bombs_harm({ own: none, bandit: { kill: true, hits: 0, mask: 4, by: 0, ship: -1 }, impacts: [], clouds: 1 })
    expect(w.state().destroyed).toEqual(['verdict']) // the kill is bandit_destroy's to count (#577)
  })

  it('leaves the bandit alone when there is none', () => {
    const w = harmed({ enemy: false })
    w.bombs_harm({ own: none, bandit: { kill: true, hits: 1, mask: 4, by: 0, ship: -1 }, impacts: [{ x: 1, y: 0, z: 0 }], clouds: 1 })
    expect([w.state().sparks, w.state().own_kills, w.state().destroyed]).toEqual([[], 0, []])
  })

  it('runs every single-player frame after the rounds fly, open to air-to-ground or not, since shells from the ships burst in any, with the bandit only while it is shown', () => {
    expect(source).toMatch(/battle_fly\([^\n]*\n(?:[^\n]*\n){0,6}\t\t\{ const harmed=flight_bomb_harm\(dt, !!cheat\("invulnerable"\), \(has_enemy&&bandit\.group\.visible\)\?battle_aim\(bandit\):null\); if\(harmed\) bombs_harm\(harmed\); \}/)
    const live = source.indexOf('carriage_update(dt); falling_update(dt); bombs_update(dt);')
    expect(live).toBeGreaterThan(0)
    expect(live).toBeLessThan(source.indexOf('const harmed=flight_bomb_harm(dt, !!cheat(')) // the fall flies the step the harm judges
  })
})

// #561: the core tells as many bombs as the page's output holds and answers how
// many it had no room for, keeping a finished one it could not tell for the
// next call with room (world wasm bomb.go bomb_fall). flight.ts asks again at
// once, so past BOMBS_TOLD in the air no bomb goes undrawn and no burst
// unheard. The stand-in keeps the core's rules: what it owes first, then each
// bomb as it stands, a falling one with no room flown on untold.
describe('flight_bomb_fall', () => {
  it('asks again, with room, for the bombs the core had no room to tell', async () => {
    const RECORD = 13
    let falling = Array.from({ length: 70 }, (_, k) => ({ number: k + 1, bursts: k === 69 }))
    let owed: number[][] = []
    const steps: number[] = []
    const g = globalThis as unknown as { Go?: unknown; air_flight?: unknown }
    g.Go = class { importObject = {}; run() { return new Promise<void>(() => {}) } }
    g.air_flight = {
      bomb_fall: (dt: number, given: Uint8Array) => {
        steps.push(dt)
        const view = new Float64Array(given.buffer)
        const room = Math.floor((view.length - 1) / RECORD)
        const report: number[][] = []
        const waiting = owed
        owed = []
        const tell = (record: number[]) => (report.length < room ? report.push(record) : owed.push(record))
        waiting.forEach(tell)
        let untold = 0
        const kept = []
        for (const b of falling) {
          const record = [b.number, b.number, 100, 0, 0, -50, 0, dt > 0 && b.bursts ? 1 : 0, 0, 0, 0, 0, 0]
          if (record[7] !== 0) tell(record)
          else {
            kept.push(b)
            if (report.length < room) report.push(record)
            else untold++
          }
        }
        falling = kept
        view[0] = report.length
        report.forEach((record, k) => view.set(record, 1 + k * RECORD))
        return owed.length + untold
      },
    }
    vi.doMock('../assets/flight.wasm?url', () => ({ default: 'flight.wasm' }))
    vi.doMock('../assets/wasm_exec.js?url', () => ({ default: 'wasm_exec.js' }))
    vi.doMock('./preload', () => ({ asset: async () => new Uint8Array() }))
    vi.doMock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))
    const instantiate = vi.spyOn(WebAssembly, 'instantiate').mockResolvedValue({ instance: {} } as never)
    try {
      const { flight_load, flight_bomb_fall, BOMBS_TOLD, BOMB_BURST, BOMB_FALLING } = await import('./flight')
      await flight_load()
      expect(70).toBeGreaterThan(BOMBS_TOLD)
      const told = flight_bomb_fall(0.1)!
      expect(told.map((b) => b.number).sort((a, b) => a - b)).toEqual(Array.from({ length: 70 }, (_, k) => k + 1)) // every bomb, each once
      expect(told.find((b) => b.number === 70)?.fate).toBe(BOMB_BURST) // the burst past the first answer is heard
      expect(told.filter((b) => b.fate === BOMB_FALLING)).toHaveLength(69)
      expect(steps).toEqual([0.1, 0]) // asked again at once, flying nothing more
      expect(flight_bomb_fall(0.1)!).toHaveLength(69) // the next frame's output has room for them all: one call
      expect(steps).toEqual([0.1, 0, 0.1])
    } finally {
      instantiate.mockRestore()
      vi.doUnmock('../assets/flight.wasm?url')
      vi.doUnmock('../assets/wasm_exec.js?url')
      vi.doUnmock('./preload')
      vi.doUnmock('@mochi/web')
      delete g.Go
      delete g.air_flight
    }
  })
})

// A GPS weapon (jdam.ts): its release waits for the warm-up and a target for the
// priority station, and one press takes the stations its quantity boxes.
describe("a GPS weapon's release", () => {
  const guided = () => ({
    '2': { fixture: 'pylon', stores: ['gbu38'] },
    '3': { fixture: 'pylon', stores: ['gbu38'] },
    '7': { fixture: 'pylon', stores: ['gbu38'] },
    '8': { fixture: 'pylon', stores: ['gbu38'] },
  })
  const target = { x: 0, z: 0, elevation: 0, stage: 'tgt' }
  const jet = () => {
    const w = world({ loadout: guided(), selected: 'gbu38' })
    jdam.power(w.kit, 'gbu38', 0)
    return w
  }

  it('lets nothing go until the warm-up is complete', () => {
    const w = jet()
    jdam.toggle(w.kit, 2) // the priority station to TOO
    w.nav.designation = target
    w.set('sim_time', jdam.WARMUP - 1)
    expect(w.bomb_release([2])).toEqual([])
    w.set('sim_time', jdam.WARMUP)
    expect(w.bomb_release([2])).toEqual([2])
    expect(w.drops).toEqual([['gbu382', 1, 'off', 'delay1', 'free', 1688, { x: 10, y: 0, z: 20 }]]) // the designated point, the jet over its navigation's origin
  })

  it('lets nothing go without a target for the priority station: no designation in TOO, no mission entered in PP', () => {
    const w = jet()
    w.set('sim_time', 200)
    expect(w.bomb_release([2])).toEqual([]) // PP1 not entered
    jdam.place(w.kit, 0, 5, 5)
    expect(w.bomb_release([2])).toEqual([]) // no elevation yet
    jdam.raise(w.kit, 0, 10)
    expect(w.bomb_release([2])).toEqual([2])
    jdam.toggle(w.kit, 8) // the next station to TOO, nothing designated
    expect(w.bomb_release([8])).toEqual([])
    w.nav.designation = target
    expect(w.bomb_release([8])).toEqual([8])
  })

  it('takes the priority station and then the stations boxed for the quantity at one press, and a plain bomb its program as ever', () => {
    const w = jet()
    jdam.toggle(w.kit, 2)
    w.nav.designation = target
    jdam.pick(w.kit, 3)
    jdam.pick(w.kit, 8)
    w.set('sim_time', 200)
    w.release_hold(true)
    expect(dropped(w)).toEqual([2, 8, 3]) // the priority station first, the rest in the release order
    w.release_hold(false)
    w.release_hold(true)
    expect(w.drops.length).toBe(3) // station 7 is next, in PP with no mission: nothing goes
    const plain = world({ program: { quantity: 2, multiple: 2 } })
    plain.release_hold(true)
    expect(dropped(plain)).toEqual([2, 8]) // a plain bomb's train, by its program
  })
})

// The point a guided weapon is given as it leaves (#23). The jet hands over the
// point it holds, never the point the weapon makes of it: every host puts the
// weapon's own error on that one from the match's seed and the weapon's number
// (world battle/guided.go), so each flies the path the server flies.
describe('the point a guided weapon is given', () => {
  const GUIDED = () => ({ '3': { fixture: 'pylon', stores: ['gbu12'] }, '9': { fixture: 'pylon', stores: ['gbu38'] } })
  const TARGET = { x: 4000, z: 300, elevation: 120, stage: 'tgt' }
  const POINT = { x: 10 + 4000, y: 120, z: 20 + 300 } // the jet stands at x 10, z 20 over its navigation's origin
  const laser = (more: Setting = {}) => world({ aircraft: 'a10c', selected: 'gbu12', loadout: GUIDED(), designation: TARGET, ...more })

  it('is where the designation stands, in the world the weapon flies in', () => {
    const w = laser()
    expect(w.bomb_release([3])).toEqual([3])
    expect(w.drops[0][6]).toEqual(POINT)
  })

  it('is none while nothing is designated, and the weapon falls as it is aimed', () => {
    const w = laser({ designation: null })
    expect(w.bomb_release([3])).toEqual([3])
    expect(w.drops[0][6]).toBeNull()
  })

  it('is none until the designation is a target', () => {
    const w = laser({ designation: { ...TARGET, stage: 'wpt' } })
    expect(w.bomb_release([3])).toEqual([3])
    expect(w.drops[0][6]).toBeNull()
  })

  it('a wind-corrected dispenser takes the designated point as a laser weapon does', () => {
    const w = laser({ selected: 'cbu103', loadout: { '3': { fixture: 'pylon', stores: ['cbu103'] } } })
    expect(w.bomb_release([3])).toEqual([3])
    expect(w.drops[0][6]).toEqual(POINT)
  })

  it('an unguided bomb is given none, whatever is designated', () => {
    const w = laser({ selected: 'mk82', loadout: { '3': { fixture: 'pylon', stores: ['mk82'] } } })
    expect(w.bomb_release([3])).toEqual([3])
    expect(w.drops[0][6]).toBeNull()
  })

  it('a GPS weapon in TOO takes the designation', () => {
    const w = laser({ selected: 'gbu38' })
    jdam.power(w.kit, 'gbu38', 0)
    jdam.toggle(w.kit, 9)
    w.set('sim_time', jdam.WARMUP)
    expect(w.bomb_release([9])).toEqual([9])
    expect(w.drops[0][6]).toEqual(POINT)
  })

  it("a GPS weapon takes its own station's mission, and the designation is then nothing to it", () => {
    const w = laser({ selected: 'gbu38' })
    jdam.power(w.kit, 'gbu38', 0)
    jdam.place(w.kit, 0, -2000, 50)
    jdam.raise(w.kit, 0, 300)
    w.set('sim_time', jdam.WARMUP)
    expect(jdam.mode(w.kit, 9)).toBe('pp')
    expect(w.bomb_release([9])).toEqual([9])
    expect(w.drops[0][6]).toEqual({ x: 10 - 2000, y: 300, z: 20 + 50 })
  })

  it('a guided rocket takes the point through its launcher, which is what the pilot selects', () => {
    const w = laser({ selected: 'lau131-apkws', loadout: { '3': { fixture: 'pylon', stores: ['lau131-apkws'] } } })
    expect(w.bomb_release([3])).toEqual([3])
    expect(w.drops[0][6]).toEqual(POINT)
  })

  it('rides the sample a match sends, one for each station and in their order', () => {
    const w = laser({ multiplayer: true })
    expect(w.bomb_release([3])).toEqual([3])
    expect(w.owed()).toMatchObject({ store: 'gbu12', stations: [3], aim: [[POINT.x, POINT.y, POINT.z]] })
  })

  it('is left off the sample of a release that steers nothing', () => {
    const w = laser({ selected: 'mk82', loadout: { '3': { fixture: 'pylon', stores: ['mk82'] } }, multiplayer: true })
    expect(w.bomb_release([3])).toEqual([3])
    expect(w.owed()).not.toHaveProperty('aim')
  })

  it('is carried to a bomb copied from another host, and nothing is given where the event names none', () => {
    const w = world({})
    const told = (number: number, more = {}) =>
      w.bomb_copied({ number, station: 2, entry: 'blu1112', store: 'blu111', position: [0, 3000, 0], velocity: [250, 0, 0], clock: 1, ...more }, 5)
    told(40, { aim: [100, 7, 200] })
    expect(w.copies[0][7]).toEqual({ x: 100, y: 7, z: 200 })
    told(41)
    expect(w.copies[1][7]).toBeNull()
    told(42, { aim: [100, 7] }) // a point of two words is no point
    expect(w.copies[2][7]).toBeNull()
  })
})
