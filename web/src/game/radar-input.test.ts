// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { Radar, Picture, SCALES, BARS, GIMBAL, FRAME, boresight, geometry, pick, notched, fixes, type Track } from './radar'
import * as identification from './identification'
import * as mids from './mids'
import * as countermeasures from './countermeasures'
import { Rwr, live, arrived, band } from './rwr'
import { rwr_read } from './acmi'
import * as helmet from './helmet'
import { shown } from './navigation'
import { amraams as stores_amraams, eject as stores_eject, sequence, departed } from './stores'

// A pilot's account of a fight ("I couldn't get a lock") could not be checked
// against the recording (#33 debrief): Enter and Backspace either land on the
// radar's lock state or they do not, and nothing said which, or when. This
// tests the wrappers that decide it - radar_designate/lock/undesignate and the
// acquire_press/undesignate_press handlers that call them - against a REAL
// Radar instance, so a wrapper that agreed with a wrong stand-in could not
// pass by coincidence.
//
// engine.ts cannot be imported (WebGL at module scope): the functions are read
// as text and run against the real Radar class, as acmi.test.ts's lift() does.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts,
// so the pre-fix text never has to be swapped into the shared tree.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = ((at: number) => (at >= 0 ? at : source.search(new RegExp(`\\n(?:const|let) ${name}=`)) + 1))(source.indexOf(`function ${name}(`)) // a function, or a scratch record declared on a line of its own
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}

type Rig = {
  grid: (up: boolean) => unknown[]
  RADAR: Radar
  press(): void
  undesignate(): void
  rdrUndesignate(): void
  rdrClick(azimuth: number, range: number): void
  rdrX(azimuth: number): number
  rdrPress(pb: number): boolean
  events(): string[]
  clock(t: number): void
  sensor(way: string): void
  slew(x: number, y: number, dt: number): void
  tdc(): void
  acm(): void
  cursor: { azimuth: number; range: number }
  state(): { designator: string; master: string }
  set(designator: string, master: string): void
  show(display: string, page: string): void
  levers: Record<string, { armed: boolean; rest?: number }>
  helmet(on: boolean): void
  priority(): boolean
  castle(): number | null
  look(line: { x: number; y: number; z: number }): void
}

// track is a minimal TWS trackfile straight ahead of the ownship at `range`
// metres (the ownship sits at the origin facing -z, heading 0 - the engine's
// own convention, atan2(dx, -dz)).
const track = (id: string, range: number): Track => ({
  id,
  x: 0,
  y: 0,
  z: -range,
  vx: 0,
  vy: 0,
  vz: 0,
  at: 0,
  hits: 1,
})

// rig builds the stand-in engine: a real Radar, an ownship facing -z at the
// origin, and contacts() answering whatever a test supplies (a target at
// x,y,z, its velocity only where a test needs the clutter notch).
// rdrClick takes a target's azimuth/range directly and converts through the
// SAME rdr_x/rdr_y the DDI page draws with, rather than duplicating their
// magic numbers, so a page relayout cannot silently desync the test from what
// a click actually lands on.
function rig(contacts: { id: string; x: number; y: number; z: number; vx?: number; vy?: number; vz?: number }[] = []): Rig {
  const code = [
    lift('radar_own'),
    lift('radar_designate'),
    lift('radar_lock'),
    lift('radar_undesignate'),
    lift('acquire_press'),
    lift('undesignate_press'),
    lift('acquire_acm'),
    lift('rdr_x'),
    lift('rdr_azimuth'),
    lift('rdr_y'),
    lift('rdr_press'),
    lift('rdr_face'),
    lift('rdr_point'),
    lift('tdc_designate'),
    lift('antenna_step'),
    lift('tdc_radar'),
    lift('tdc_press'),
    lift('tdc_slew'),
    lift('sensor'),
    lift('aacq'),
    lift('acm_press'),
    'const surfaced=()=>false;',   // A/A: the ground modes are ground.test.ts's
  ].join('\n')
  const run = new Function(
    'Radar',
    'radar_geometry',
    'radar_pick',
    'radar_notched',
    'contactList',
    'RADAR_BARS',
    'helmet',
    `const THREE={MathUtils:{clamp:(v,a,b)=>Math.min(Math.max(v,a),b)}};
     const NM=1852;
     const RADAR=new Radar();
     const hmd=helmet.fresh(false,{ azimuth:0, elevation:0, roll:0 },0), mc=()=>({ one:true, two:true }), RADAR_GIMBAL=${GIMBAL};   // the helmet off unless a test turns it on
     let line={ x:0, y:0, z:-1 }; const hmd_line=()=>line;   // where the helmet reports it looks
     const wrap_axis=(v)=>v;
     const MULTIPLAYER=false; let designated=-1;
     let radar_events=[];
     let sim_time=0, glance=0, castle=null;
     const radar_cursor={ azimuth:0, range:0 };
     const ownship={ pos:{x:0,y:0,z:0}, fwd:{x:0,y:0,z:-1}, up:{x:0,y:1,z:0}, right:{x:1,y:0,z:0}, gauges:{heading:0} };
     const pad_levers={}, hotas={ tdc:{ x:0, y:0, at:-Infinity } };
     const ddi_state={ left:{ page:'sms', menu:'' }, right:{ page:'rdr', menu:'' }, center:{ page:'sa', menu:'' } };
     let designator='right', master='120c', ddi_dirty=false;
     let grid_up=false; const grid_calls=[]; const tdc_hsi=()=>false, hsi_designate=()=>{}, hsi_slew=()=>{}, tdc_grid=()=>grid_up, grid_designate=()=>grid_calls.push('designate'), grid_slew=(x,y,dt)=>grid_calls.push([x,y,dt]), nav={}, navigate={ undesignate:()=>false };   // the HSI's use of the TDC and the undesignate button is navigation-cockpit.test.ts's
     const contacts=()=>contactList;
     ${code}
     return { RADAR, press:acquire_press, undesignate:undesignate_press,
       rdrUndesignate:()=>rdr_press(10),
       rdrClick:(azimuth,range)=>rdr_face(rdr_x(azimuth,RADAR.half()),rdr_y(range,RADAR.scale*NM)),
       rdrX:(azimuth)=>rdr_x(azimuth,RADAR.half()),
       rdrPress:(pb)=>rdr_press(pb),
       events:()=>radar_events, clock:(t)=>{ sim_time=t; glance=t; },
       sensor, slew:tdc_slew, tdc:tdc_press, acm:acm_press, cursor:radar_cursor, grid:(up)=>{ grid_up=up; return grid_calls; },
       levers:pad_levers, state:()=>({ designator, master }), set:(d,m)=>{ designator=d; master=m; }, show:(d,p)=>{ ddi_state[d].page=p; },
       helmet:(on)=>{ Object.assign(hmd,helmet.fresh(on,{ azimuth:0, elevation:0, roll:0 },0)); }, look:(v)=>{ line=v; }, priority:()=>hmd.priority, castle:()=>castle };`
  )
  return run(Radar, geometry, pick, notched, contacts, BARS, helmet) as Rig
}

// The attack format's scan readouts (#47): the bars scanned on their bezel,
// where the scan points, the sector's edges about its centre, and the
// altitudes the bars span at the cursor's range.
describe('a new mission sets the radar up afresh', () => {
  // welcome: a match's, whose rules say how it starts; null for single player.
  // A match flies cfg.task "joust" whatever its mode, as the engine sets it.
  type Welcome = { spawn: { mode: string }; parameters: Record<string, unknown> }
  const spawn = (task: string, duel: string, master: string, welcome: Welcome | null = null) =>
    new Function(
      'Radar',
      'boresight',
      'welcome',
      'RadarPicture',
      `const NM=1852, cfg={ task:'${task}', duel:'${duel}' }, master='${master}';
       const MULTIPLAYER=welcome!==null, net=welcome&&{ welcome };
       const RADAR=new Radar(); const radar_cursor={ azimuth:0, range:0 }, map_cursor={ across:0, along:0 };
       ${[lift('joust_duel'), lift('bvr_start'), lift('merge_joust'), lift('radar_scale'), lift('rdr_reset'), lift('default_radar')].join('\n')}
       RADAR.bars=0; RADAR.elevation=0.3;
       default_radar();
       return RADAR;`
    )(Radar, boresight, welcome, Picture) as Radar
  const match = (mode: string, parameters: Record<string, unknown>): Welcome => ({ spawn: { mode }, parameters })
  it('starts a BVR joust on the 80 nm scale, where the format draws the bandit its opening puts 50-65 nm off', () => {
    expect(spawn('joust', 'bvr', '120c').scale).toBe(80)
    expect(spawn('joust', 'merge', '9m').scale).toBe(10)
    expect(spawn('furball', '', '120c').scale).toBe(40)
    expect(spawn('free', 'bvr', '120c').scale).toBe(40) // the menu remembers the joust's start through free flight
  })
  it("reads a match's start from its rules, never from the menu's single-player choice", () => {
    for (const welcome of [match('joust', { start: 'bvr' }), match('teams', { spaced: true })]) {
      const radar = spawn('joust', 'merge', '120c', welcome)
      expect([radar.scale, radar.mode, radar.auto], welcome.spawn.mode).toEqual([80, 'rws', false])
    }
    for (const welcome of [match('joust', {}), match('teams', {}), match('furball', { start: 'bvr' })]) {
      const radar = spawn('joust', 'bvr', '120c', welcome)
      expect([radar.scale, radar.auto], welcome.spawn.mode).toEqual([10, true]) // the visual arena: boresight, as a merge joust
    }
  })
  it('scans four bars level, whatever the last mission left', () => {
    const radar = spawn('joust', 'bvr', '120c')
    expect(radar.bars).toBe(2)
    expect(radar.elevation).toBe(0)
  })
  it('searches a BVR joust in RWS, whose scan takes in the bandit its opening puts up to 45 degrees off the nose', () => {
    const radar = spawn('joust', 'bvr', '120c')
    expect(radar.mode).toBe('rws')
    expect(radar.half()).toBeGreaterThan(54 * Math.PI / 180) // the user's 43 degree flank had opened to 54 when the minute was up
    expect(radar.auto).toBe(false) // a search, not the ACM conditions
  })
  it('keeps another AMRAAM fight in TWS, and a merge in boresight', () => {
    expect(spawn('furball', '', '120c').mode).toBe('tws')
    const merge = spawn('joust', 'merge', '9m')
    expect([merge.mode, merge.auto]).toEqual(['rws', true])
  })
})

// The picture at a BVR start (#196): the controller's call, from the jets as
// they are three seconds in. The pilot sits at the origin; the engine's bearing
// convention is atan2(dx, -dz), so north is -z.
describe('the picture at a BVR start', () => {
  const NM = 1852
  const D = Math.PI / 180
  const called = (bandit: { x: number; y: number; z: number; vx: number; vz: number }) =>
    new Function(
      'bandit',
      `const NM=${NM};
       const ownship={ pos:{ x:0, y:6000, z:0 } };
       const theatre={ frame:{ altitude:(p)=>p.y } };
       const compass=(dx,dz)=>String(Math.round((Math.atan2(dx,-dz)/${D}+360)%360)||360).padStart(3,'0');   // true bearings: the variation is navigation.ts's
       const translate=(text,values)=>values?Object.keys(values).reduce((t,k)=>t.split('{'+k+'}').join(String(values[k])),text):text;
       ${lift('picture_call')}
       return picture_call();`
    )({ pos: { x: bandit.x, y: bandit.y, z: bandit.z }, velx: bandit.vx, velz: bandit.vz, fwd: { x: 0, z: 1 } }) as string
  it('gives his bearing, range and height', () => {
    expect(called({ x: 0, y: 18000 / 3.281, z: -52 * NM, vx: 0, vz: 270 })).toBe('SINGLE GROUP BRAA 360/52, 18 THOUSAND, HOT')
    const east = 50 * NM * Math.sin(43 * D), north = 50 * NM * Math.cos(43 * D)
    expect(called({ x: east, y: 25000 / 3.281, z: -north, vx: 0, vz: 270 })).toMatch(/^SINGLE GROUP BRAA 043\/50, 25 THOUSAND, /)
  })
  it('calls his aspect HOT, FLANK, BEAM or DRAG by his track against the line to the pilot', () => {
    const at = (off: number) => {
      const toward = Math.atan2(0, 1) // from him at z=-50 nm the pilot lies along +z
      const a = toward + off * D
      return called({ x: 0, y: 6000, z: -50 * NM, vx: 270 * Math.sin(a), vz: 270 * Math.cos(a) }).split(', ').pop()
    }
    expect([at(0), at(29), at(31), at(-60), at(75), at(-109), at(115), at(180)]).toEqual(['HOT', 'HOT', 'FLANK', 'FLANK', 'BEAM', 'BEAM', 'DRAG', 'DRAG'])
  })
  it('is called once, three seconds of the world in, and only while there is a bandit', () => {
    const run = (enemy: boolean) =>
      new Function(
        `let sim_time=0, picture_due=-1, picture_line=null; const calls=[], has_enemy=${enemy}, bandit={ group:{ visible:true } }, performance={ now:()=>0 };
         const radio=(text)=>{ calls.push(text); return { until:1e9, held:false }; }, picture_call=()=>'PICTURE', radar_contact=()=>false;
         ${/\nconst PICTURE_AFTER=[^\n]*\n/.exec(source)?.[0] ?? ''}${/\nconst PICTURE_HOLD=[^\n]*\n/.exec(source)?.[0] ?? ''}${/\nconst PICTURE_LEAST=[^\n]*\n/.exec(source)?.[0] ?? ''}${lift('picture_watch')}
         picture_due=sim_time+PICTURE_AFTER;
         const heard=[];
         for(let k=0;k<6*15;k++){ sim_time+=1/15; picture_watch(); heard.push(calls.length); }
         return { first:heard.indexOf(1), calls };`
      )() as { first: number; calls: string[] }
    const live = run(true)
    expect(live.calls).toEqual(['AWACS: PICTURE'])
    expect(live.first).toBeGreaterThanOrEqual(3 * 15 - 1)
    expect(live.first).toBeLessThanOrEqual(3 * 15)
    expect(run(false).calls).toEqual([])
  })
  // The call stays up for the run-in it is made for (#236): until the radar
  // first holds a contact, a minute at most, past the lines that follow it;
  // every other line keeps its ten seconds.
  const log = () =>
    new Function(`let now=0, sim_time=0, picture_due=-1, picture_line=null, contact=false; const comms=[], cfg={ record:false }, playback=false, record_radio=[], DEV_MODE=false, dev_global={};
      const performance={ now:()=>now }, has_enemy=true, bandit={ group:{ visible:true } }, picture_call=()=>'PICTURE', radar_contact=()=>contact;
      const ownship={ up:{ y:1 } }, uhf={ one:{ on:true }, panel:{ antenna:'auto' } }, buses={ essential:true }, fed=()=>true;
      ${/\nconst PICTURE_AFTER=[^\n]*\n/.exec(source)?.[0] ?? ''}${/\nconst PICTURE_HOLD=[^\n]*\n/.exec(source)?.[0] ?? ''}${/\nconst PICTURE_LEAST=[^\n]*\n/.exec(source)?.[0] ?? ''}
      ${lift('radio')}
      ${lift('comm').replace(/ as any/g, '')}
      ${lift('picture_watch')}
      return { start(){ picture_due=sim_time+PICTURE_AFTER; }, tick(s){ now+=s*1000; sim_time+=s; picture_watch(); }, say(t){ comm(t,'#fff'); }, contact(){ contact=true; },
        shown(){ return comms.filter(c=>c.until>now).map(c=>c.text); } };`)() as { start(): void; tick(s: number): void; say(t: string): void; contact(): void; shown(): string[] }
  it('holds the call past ten seconds and past the lines that follow it, until the radar first holds a contact', () => {
    const l = log()
    l.start(); l.tick(3.1)
    expect(l.shown()).toEqual(['AWACS: PICTURE'])
    for (const t of ['a', 'b', 'c', 'd', 'e']) l.say(t)
    expect(l.shown()).toEqual(['AWACS: PICTURE', 'b', 'c', 'd', 'e']) // past five lines, the oldest one not held makes way
    l.tick(15)
    expect(l.shown()).toEqual(['AWACS: PICTURE']) // the others had their ten seconds
    l.contact(); l.tick(0.1)
    expect(l.shown()).toEqual(['AWACS: PICTURE']) // fading over the log's two seconds
    l.tick(2.1)
    expect(l.shown()).toEqual([])
  })
  it("keeps a line's ten seconds when the radar already holds a contact as the call is made (#221)", () => {
    const l = log()
    l.contact()
    l.start(); l.tick(3.1)
    expect(l.shown()).toEqual(['AWACS: PICTURE'])
    l.tick(0.1) // the next frame lets it go
    l.tick(9.7)
    expect(l.shown()).toEqual(['AWACS: PICTURE']) // not cut to the fade's two seconds
    l.tick(0.3)
    expect(l.shown()).toEqual([])
  })
  it('lets the call go after a minute with no contact, as any line', () => {
    const l = log()
    l.start(); l.tick(3.1)
    for (let k = 0; k < 59; k++) l.tick(1)
    expect(l.shown()).toEqual(['AWACS: PICTURE'])
    l.tick(1.1)
    expect(l.shown()).toEqual([])
    l.say('later')
    for (const t of ['a', 'b', 'c', 'd', 'e']) l.say(t)
    expect(l.shown()).toEqual(['a', 'b', 'c', 'd', 'e']) // no longer held: it makes way like any other
  })
  it('is set at a BVR joust start and cleared at any other', () => {
    expect(source).toMatch(/\n\t\tpicture_due=bvr\?sim_time\+PICTURE_AFTER:-1; picture_line=null;\n\t\tif\(bvr&&!MULTIPLAYER\) merge_events\.push/)
    expect(source).toMatch(/function step_world\(dt\)\{[^\n]*\n\t[^\n]*picture_watch\(\);/)
  })
})

describe('the RDR page draws the scan volume', () => {
  function draw(set: (radar: Radar) => void, cue = { shoot: false, brk: false }) {
    const text: string[] = []
    const at: [string, number][] = [] // each text with where it was drawn across
    const boxes: number[] = [] // each strokeRect's left edge
    const run = new Function(
      'Radar',
      'radar_geometry',
      'set',
      'text',
      'at',
      'boxes',
      'cue',
      `const THREE={MathUtils:{clamp:(v,a,b)=>Math.min(Math.max(v,a),b)}};
       const NM=1852, D2R=Math.PI/180, wrap_axis=(v)=>v, sim_time=0;
       const RADAR=new Radar();
       const radar_cursor={ azimuth:0, range:20*NM };
       const ownship={ pos:{x:0,y:6096,z:0}, gauges:{heading:0}, speed:250, fwd:{x:0,y:0,z:-1} };
       const attack_cue=()=>cue, breakaway=()=>{}, surfaced=()=>false;
       const theatre={ frame:{ altitude:(p)=>p.y } };   // the frame's level the sea's here: a flat test world
       ${[lift('radar_own'), lift('ddi_legend'), lift('rdr_x'), lift('rdr_y'), lift('rdr_stick'), lift('rdr_star'), lift('_rdr_at'), lift('rdr_height'), lift('rdr_block'), lift('ddi_rdr')].join('\n')}
       set(RADAR);
       const x=new Proxy({}, { get:(t,k)=>k==='fillText'?(s,px)=>{ text.push(String(s)); at.push([String(s),px]); }:k==='strokeRect'?(bx)=>boxes.push(bx):k==='measureText'?(s)=>({ width:10*String(s).length }):()=>{}, set:()=>true });
       ddi_rdr(x);
       return RADAR;`
    )
    const radar = run(Radar, geometry, set, text, at, boxes, cue) as Radar
    return { text, at, boxes, radar }
  }
  it('labels the bars scanned, TWS dropping bars as it caps the width', () => {
    expect(draw(() => {}).text).toContain('4B')
    expect(draw((r) => { r.mode = 'tws' }).text).toContain('2B')
  })
  it("writes the missile's SHOOT centred under the tactical region, with the mission computer's cue (attack_cue)", () => {
    expect(draw(() => {}, { shoot: true, brk: false }).at).toContainEqual(['SHOOT', 256])
    expect(draw(() => {}).text).not.toContain('SHOOT')
  })
  it('says where the scan points, and nothing when it points level', () => {
    expect(draw(() => {}).text.some((t) => t.startsWith('EL '))).toBe(false)
    expect(draw((r) => { r.centre = { azimuth: 0, elevation: (10 * Math.PI) / 180 } }).text).toContain('EL +10°')
  })
  it('labels the sector about its centre', () => {
    const { text } = draw((r) => {
      r.mode = 'tws'
      r.width = 2
      r.centre = { azimuth: (30 * Math.PI) / 180, elevation: 0 }
    })
    for (const edge of ['10', '30', '50']) expect(text).toContain(edge)
  })
  it('draws trackfiles, strobes and the cursor about an off-nose centre', () => {
    const off = (40 * Math.PI) / 180 // 10° right of a centre at 30°: three quarters across a ±20° face
    const { at, boxes } = draw((r) => {
      r.mode = 'tws'
      r.width = 2
      r.centre = { azimuth: (30 * Math.PI) / 180, elevation: 0 }
      r.tracks = [{ id: 'b', x: 20000 * Math.sin(off), y: 6096, z: -20000 * Math.cos(off), vx: 0, vy: 0, vz: 0, at: 0, hits: 1 }]
      r.strobes = [off]
    })
    const across = 256 + 0.5 * 180
    expect(boxes.some((bx) => Math.abs(bx - (across - 6)) < 0.5)).toBe(true) // the trackfile's box
    expect(at.some(([s, px]) => s === 'JAM' && Math.abs(px - across) < 0.5)).toBe(true)
    const { at: cursor } = draw((r) => {
      r.mode = 'tws'
      r.width = 2
      r.centre = { azimuth: (30 * Math.PI) / 180, elevation: 0 }
    })
    // The TDC sits at the cursor's azimuth, 0° here: past the sector's left edge, so pinned to it.
    expect(cursor.some(([s, px]) => /^-?\d+--?\d+$/.test(s) && Math.abs(px - (76 + 12)) < 0.5)).toBe(true)
  })

  it('gives the altitudes the bars span at the cursor', () => {
    const { text, radar } = draw(() => {})
    const reach = 20 * 1852, cover = radar.coverage()
    const hi = Math.round(((6096 + reach * Math.tan(cover)) * 3.281) / 1000)
    const lo = Math.round(((6096 - reach * Math.tan(cover)) * 3.281) / 1000)
    expect(text).toContain(`${hi}-${lo}`)
    expect(hi - lo).toBeLessThan(30) // four bars at 20 nm: about ±14,000 ft, not the old ±10° band's ±21,000
  })
})

describe('acquire (Enter / the stick\'s acquire button)', () => {
  it('first press on a fresh TWS trackfile claims it as the L&S, not a lock', () => {
    const r = rig()
    r.RADAR.mode = 'tws'
    r.RADAR.tracks = [track('bandit', 20000)]
    r.clock(160.8)
    r.press()
    expect(r.RADAR.ls).toBe('bandit')
    expect(r.RADAR.stt).toBeNull()
    expect(r.events()).toEqual(['160.8|acquire|ls'])
  })

  it('a second press on the SAME L&S hardens it into a true lock (STT)', () => {
    const r = rig()
    r.RADAR.mode = 'tws'
    r.RADAR.tracks = [track('bandit', 20000)]
    r.clock(160.8)
    r.press()
    r.clock(161.8)
    r.press()
    expect(r.RADAR.stt).toBe('bandit')
    expect(r.events()).toEqual(['160.8|acquire|ls', '161.8|acquire|stt'])
  })

  it('a contact inside the boresight cone locks straight to STT (visual/uncage path)', () => {
    const r = rig([{ id: 'bandit', x: 0, y: 0, z: -5000 }])
    r.RADAR.mode = 'rws' // no TWS trackfile to climb: the only route left is the cone
    r.clock(5)
    r.press()
    expect(r.RADAR.stt).toBe('bandit')
    expect(r.events()).toEqual(['5.0|acquire|cone'])
  })

  it('the cone takes no jet in the clutter notch, as a bot cannot (#97)', () => {
    const beaming = { id: 'bandit', x: 0, y: -400, z: -5000, vx: 250, vy: 0, vz: 0 } // below the horizon, the sea behind it, crossing
    const r = rig([beaming])
    r.RADAR.mode = 'rws'
    r.press()
    expect(r.RADAR.stt).toBe(null)
    const hot = rig([{ ...beaming, vx: 0, vz: 250 }]) // the same jet flying at us: out of the notch
    hot.RADAR.mode = 'rws'
    hot.press()
    expect(hot.RADAR.stt).toBe('bandit')
    const above = rig([{ ...beaming, y: 400 }]) // the same beam above the horizon: the sky behind it
    above.RADAR.mode = 'rws'
    above.press()
    expect(above.RADAR.stt).toBe('bandit')
  })

  it('locks a return the RWS scan holds at any range with the AIM-120 up, where the cone reaches 10 nm', () => {
    const far = { id: 'bandit', x: 0, y: 0, z: -40 * 1852 }
    const r = rig([far])
    r.RADAR.mode = 'rws'
    r.RADAR.bricks = [{ id: 'bandit', azimuth: 0, range: 40 * 1852, at: 0, x: 0, z: -40 * 1852 }]
    r.clock(7)
    r.press()
    expect(r.RADAR.stt).toBe('bandit')
    expect(r.events()).toEqual(['7.0|acquire|aacq'])
  })
  it('leaves Enter the boresight cone in RWS with the AIM-9 or the gun up, or the ACM conditions on', () => {
    const far = { id: 'bandit', x: 0, y: 0, z: -40 * 1852 }
    const brick = { id: 'bandit', azimuth: 0, range: 40 * 1852, at: 0, x: 0, z: -40 * 1852 }
    for (const master of ['9m', 'gun']) {
      const r = rig([far])
      r.RADAR.mode = 'rws'
      r.RADAR.bricks = [brick]
      r.set('right', master)
      r.press()
      expect(r.RADAR.stt, master).toBeNull() // 40 nm is outside the cone
    }
    const acm = rig([far])
    acm.RADAR.mode = 'rws'
    acm.RADAR.bricks = [brick]
    acm.RADAR.auto = true
    acm.press()
    expect(acm.RADAR.stt).toBeNull()
  })

  it('a press that finds nothing to acquire, and holds nothing, lands on nothing: no event', () => {
    const r = rig() // empty scope, empty cone
    r.RADAR.mode = 'rws'
    r.clock(3)
    r.press()
    expect(r.RADAR.stt).toBeNull()
    expect(r.RADAR.ls).toBeNull()
    expect(r.events()).toEqual([])
  })

  // A lock held at range is what a round in flight rides on: the boresight
  // cone reaches 10 nm, so running its flow on a press there would find it
  // empty and drop the lock.
  it('pressing acquire again with a lock held outside the ACM conditions keeps the lock, whatever the cone holds', () => {
    for (const mode of ['tws', 'rws'] as const) {
      const r = rig() // empty cone: nothing in contacts()
      r.RADAR.mode = mode
      r.RADAR.stt = 'bandit'
      r.RADAR.ls = 'bandit'
      r.clock(20)
      r.press()
      expect(r.RADAR.stt, mode).toBe('bandit')
      expect(r.events(), mode).toEqual([])
    }
  })

  it('inside the ACM conditions a press on an empty cone still drops the lock: the change-of-target flow', () => {
    const r = rig()
    r.RADAR.mode = 'rws'
    r.RADAR.auto = true
    r.RADAR.stt = 'bandit'
    r.clock(20)
    r.press()
    expect(r.RADAR.stt).toBeNull()
    expect(r.events()).toEqual(['20.0|acquire|lost'])
  })
})

describe("undesignate (Backspace / the stick's undesignate button)", () => {
  it('steps the L&S to the next trackfile in TWS with no lock held', () => {
    const r = rig()
    r.RADAR.mode = 'tws'
    r.RADAR.tracks = [track('near', 1000), track('far', 5000)]
    r.RADAR.ls = 'near'
    r.clock(7)
    r.undesignate()
    expect(r.RADAR.ls).toBe('far')
    expect(r.events()).toEqual(['7.0|undesignate|step'])
  })

  it('drops a hard lock back to search, labeled break', () => {
    const r = rig()
    r.RADAR.mode = 'tws'
    r.RADAR.tracks = [track('bandit', 1000)] // one track: the step branch does not apply
    r.RADAR.stt = 'bandit'
    r.RADAR.ls = 'bandit'
    r.clock(15)
    r.undesignate()
    expect(r.RADAR.stt).toBeNull()
    expect(r.events()).toEqual(['15.0|undesignate|break'])
  })

  it('drops a bare L&S to nothing, labeled clear', () => {
    const r = rig()
    r.RADAR.mode = 'tws'
    r.RADAR.tracks = [track('bandit', 1000)]
    r.RADAR.ls = 'bandit'
    r.clock(9)
    r.undesignate()
    expect(r.RADAR.ls).toBeNull()
    expect(r.events()).toEqual(['9.0|undesignate|clear'])
  })

  it('with nothing held, lands on nothing: no event', () => {
    const r = rig()
    r.RADAR.mode = 'tws'
    r.clock(1)
    r.undesignate()
    expect(r.events()).toEqual([])
  })
})

// The match server judges each lock on its own copy of the fight (#231). When
// it breaks one first, it tells the client, whose radar drops to search as the
// pilot's own Backspace drops it: a lock the client kept showing was one every
// AMRAAM launch on it was refused.
describe("the server's unlock event", () => {
  const unlock = /\n\tcase "unlock":[\s\S]*?break;[^\n]*\n/.exec(source)?.[0] ?? ''
  // heard runs the event against a radar holding a lock (or not), the client
  // on slot 4, and answers the radar and the breaks recorded
  function heard(event: Record<string, unknown>, held: number | null, latest = 0) {
    return new Function(
      'Radar',
      'event',
      'held',
      'radar_sequence',
      `const RADAR=new Radar(); let designated=-1, sim_time=31.2, radar_sent={ mode:2, target:9 }; const radar_breaks=[]; const net={ slot:4 };
       if(held){ RADAR.mode='tws'; RADAR.stt=held; RADAR.ls=held; designated=held; }
       ${lift('radar_undesignate')}
       const e=event, slot=Number(e.slot);
       switch(e.kind){ ${unlock.trim()}
       }
       return { stt:RADAR.stt, ls:RADAR.ls, mode:RADAR.mode, designated, breaks:radar_breaks, sent:radar_sent };`
    )(Radar, event, held, latest) as { stt: unknown; ls: unknown; mode: string; designated: unknown; breaks: string[]; sent: unknown }
  }
  // The unlock names the report the server judged. One older than the last
  // report sent has been overtaken: the server will judge the newer report
  // itself, and acting on the old one would drop a lock just retaken. One with
  // no number comes from a server that sends none, and is acted on as before.
  it('ignores an unlock older than the last report, and acts on one that answers it', () => {
    expect(heard({ kind: 'unlock', slot: 4, target: 9, sequence: 7 }, 9, 8)).toMatchObject({ stt: 9, breaks: [] })
    expect(heard({ kind: 'unlock', slot: 4, target: 9, sequence: 8 }, 9, 8)).toMatchObject({ stt: null, breaks: ['31.2|server'], sent: { mode: -1, target: -1 } })
    expect(heard({ kind: 'unlock', slot: 4, target: 9 }, 9, 8)).toMatchObject({ stt: null, breaks: ['31.2|server'] })
  })
  it('drops our own lock to search, keeping the L&S, and records why it went', () => {
    expect(unlock).not.toBe('')
    expect(heard({ kind: 'unlock', slot: 4, target: 9 }, 9)).toMatchObject({ stt: null, ls: 9, mode: 'tws', designated: 9, breaks: ['31.2|server'] })
  })
  it("leaves the radar alone for another pilot's lock, and with no lock held", () => {
    expect(heard({ kind: 'unlock', slot: 5, target: 9 }, 9)).toMatchObject({ stt: 9, breaks: [], sent: { mode: 2, target: 9 } })
    expect(heard({ kind: 'unlock', slot: 4, target: 9 }, null)).toMatchObject({ stt: null, breaks: [] })
  })
  it('keeps a lock already on another jet: the one broken is the target the event names', () => {
    expect(heard({ kind: 'unlock', slot: 4, target: 9 }, 11)).toMatchObject({ stt: 11, breaks: [] })
    expect(heard({ kind: 'unlock', slot: 4, target: null }, null).breaks).toEqual([]) // no target named, and no lock: the two are not the same jet
    for (const target of [undefined, null, '9']) expect(heard({ kind: 'unlock', slot: 4, target }, 9)).toMatchObject({ stt: 9, sent: { mode: 2, target: 9 } })
  })
  // The server broke the lock it was last told of, and may since have taken a
  // retake of it sent before the unlock arrived: the client forgets what it
  // told, so the next radar step reports its real state, whatever that is.
  it('forgets what it told the server, so the next radar step reports the real state', () => {
    expect(heard({ kind: 'unlock', slot: 4, target: 9 }, 9).sent).toEqual({ mode: -1, target: -1 })
    expect(heard({ kind: 'unlock', slot: 4, target: 9 }, null).sent).toEqual({ mode: -1, target: -1 }) // the pilot had let go, and not yet said so
    expect(heard({ kind: 'unlock', slot: 4, target: 8 }, 8).sent).toEqual({ mode: -1, target: -1 }) // told of another lock since: told again, the server judges it again
  })
  // An unlock older than the last report names a report the server judged
  // before the newer ones, which may never have reached it: its inbox drops
  // what does not fit. Ignored and left matching, the lock the server dropped
  // stays on the client's screen and is never told again. The next radar step
  // reports it under a new number, and the server judges it afresh.
  it('tells the server again of the lock a stale unlock leaves standing', () => {
    const step = /if\(mode!==radar_sent\.mode\|\|target!==radar_sent\.target\)\{.*?; \}/.exec(source)?.[0] ?? ''
    expect(step).not.toBe('')
    const told = new Function(
      'radar_sent', 'mode', 'target',
      `const sends=[]; let radar_sequence=8; const net={ radar:(m,t,s)=>sends.push([m,t,s]) }; ${step.trim()} return sends;`,
    ) as (sent: { mode: number; target: number }, mode: number, target: number) => number[][]
    const stale = heard({ kind: 'unlock', slot: 4, target: 9, sequence: 6 }, 9, 8)
    expect(stale).toMatchObject({ stt: 9, breaks: [], sent: { mode: -1, target: -1 } })
    expect(told(stale.sent as { mode: number; target: number }, 2, 9)).toEqual([[2, 9, 9]])
  })
  // The cross the review found: the server broke lock 9 and the pilot's ACM
  // retook it before the unlock arrived, and the server took the retake. The
  // unlock then drops the client to search; the next radar step must tell the
  // server so, or it holds STT on a lock the cockpit has dropped.
  it('tells the server of the search after an unlock that crossed a retake', () => {
    const step = /if\(mode!==radar_sent\.mode\|\|target!==radar_sent\.target\)\{.*?; \}/.exec(source)?.[0] ?? '' // the report, without the brace that closes its multiplayer block
    expect(step).not.toBe('')
    const told = new Function(
      'radar_sent', 'mode', 'target',
      `const sends=[]; let radar_sequence=8; const net={ radar:(m,t,s)=>sends.push([m,t,s]) }; ${step.trim()} return sends;`,
    ) as (sent: { mode: number; target: number }, mode: number, target: number) => number[][]
    const after = heard({ kind: 'unlock', slot: 4, target: 9 }, 9).sent as { mode: number; target: number }
    expect(told(after, 1, -1)).toEqual([[1, -1, 9]]) // numbered after the last report sent
  })
})

// The RDR attack page's mouse-driven designate/undesignate (rdr_face,
// rdr_press's UNDES bezel) reach the exact same radar_designate/undesignate
// wrappers as the HOTAS controls above - a fight worked entirely from this
// page must not read as silence on the Input channel, or the channel's own
// documented claim ("no landing here means no lock ever formed") would be
// false for it.
describe('the radar page click (rdr_face) and its UNDES bezel (rdr_press)', () => {
  it('a first click on a TWS trackfile claims it, a second click on the SAME one locks it', () => {
    const r = rig()
    r.RADAR.mode = 'tws'
    r.RADAR.tracks = [track('bandit', 20000)]
    r.clock(50)
    r.rdrClick(0, 20000)
    expect(r.RADAR.ls).toBe('bandit')
    expect(r.RADAR.stt).toBeNull()
    r.clock(51)
    r.rdrClick(0, 20000)
    expect(r.RADAR.stt).toBe('bandit')
    expect(r.events()).toEqual(['50.0|acquire|ls', '51.0|acquire|stt'])
  })

  it('draws and clicks about the scan centre when TWS follows an L&S off the nose', () => {
    const r = rig()
    r.RADAR.mode = 'tws'
    r.RADAR.width = 2 // ±20°
    const off = 0.7 // 40° right: outside a ±20° face on the nose
    r.RADAR.tracks = [{ ...track('bandit', 0), x: 20000 * Math.sin(off), z: -20000 * Math.cos(off) }]
    r.RADAR.centre = { azimuth: 0.6, elevation: 0 }
    expect(r.rdrX(0.6)).toBe(256) // the scan's centre is the face's
    r.clock(40)
    r.rdrClick(off, 20000)
    expect(r.RADAR.ls).toBe('bandit')
  })

  it('steps the bars on its bezel, and slews the antenna on EL', () => {
    const r = rig()
    expect(r.RADAR.bars).toBe(2) // four
    const seen = [1, 2, 3].map(() => (r.rdrPress(13), r.RADAR.bars))
    expect(seen).toEqual([3, 0, 1])
    r.rdrPress(11)
    expect(r.RADAR.elevation).toBeCloseTo((5 * Math.PI) / 180, 6)
    r.rdrPress(12)
    r.rdrPress(12)
    expect(r.RADAR.elevation).toBeCloseTo((-5 * Math.PI) / 180, 6)
  })

  it('a click on an RWS brick locks straight to STT, one click', () => {
    // rdr_face confirms an RWS click against contacts() (the truth) within a
    // snap tolerance, so both the brick and a matching contact are needed.
    const r = rig([{ id: 'bandit', x: 0, y: 0, z: -20000 }])
    r.RADAR.mode = 'rws'
    r.RADAR.bricks = [{ id: 'bandit', azimuth: 0, range: 20000, at: 0, x: 0, z: -20000 }]
    r.clock(30)
    r.rdrClick(0, 20000)
    expect(r.RADAR.stt).toBe('bandit')
    expect(r.events()).toEqual(['30.0|acquire|stt'])
  })

  it("the UNDES bezel button drops a hard lock, labeled break", () => {
    const r = rig()
    r.RADAR.stt = 'bandit'
    r.RADAR.ls = 'bandit'
    r.clock(60)
    r.rdrUndesignate()
    expect(r.RADAR.stt).toBeNull()
    expect(r.events()).toEqual(['60.0|undesignate|break'])
  })

  it('the UNDES bezel button with nothing held lands on nothing: no event', () => {
    const r = rig()
    r.clock(2)
    r.rdrUndesignate()
    expect(r.events()).toEqual([])
  })
})

describe('the range scale (the RDR page\'s arrows, the castle zoom)', () => {
  // rdr_range, lifted as the rig does, stepping a real Radar's scale.
  function stepper() {
    return new Function(
      'Radar',
      'RADAR_SCALES',
      `const THREE={MathUtils:{clamp:(v,a,b)=>Math.min(Math.max(v,a),b)}};
       const RADAR=new Radar();
       ${lift('rdr_range')}
       return { RADAR, out:()=>rdr_range(-1), in:()=>rdr_range(1) };`
    )(Radar, SCALES) as { RADAR: Radar; out(): void; in(): void }
  }

  it("steps out through the F/A-18C's scales to 160 nm and no further, and back in to 5", () => {
    expect(SCALES).toEqual([5, 10, 20, 40, 80, 160])
    const r = stepper()
    expect(r.RADAR.scale).toBe(40) // the search scale a fight starts on
    const seen = [r.RADAR.scale]
    for (let i = 0; i < 4; i++) {
      r.out()
      seen.push(r.RADAR.scale)
    }
    expect(seen).toEqual([40, 80, 160, 160, 160])
    for (let i = 0; i < 6; i++) r.in()
    expect(r.RADAR.scale).toBe(5)
  })
})

describe('the HUD box: what the pilot has designated, and nothing else', () => {
  // hud_target and radar_held, lifted as the rig does, with the
  // bandit alone or a match's remotes.
  type Jet = { group: { visible: boolean }; name: string }
  function world(multiplayer: boolean) {
    return new Function(
      'Radar',
      `const RADAR=new Radar();
       const MULTIPLAYER=${multiplayer}, has_enemy=!MULTIPLAYER, net=MULTIPLAYER?{}:null, playback=null;
       const bandit={ group:{ visible:true }, name:'bandit' };
       const remotes=new Map([[3,{ group:{ visible:true }, name:'three' }]]);
       let designated=-1;
       ${lift('radar_held')}
       ${lift('hud_target')}
       return { RADAR, bandit, remotes, hud_target, radar_held,
         designate:(id)=>{ designated=id; }, designated:()=>designated };`
    )(Radar) as {
      RADAR: Radar
      bandit: Jet
      remotes: Map<number, Jet>
      hud_target(): Jet | null
      radar_held(): void
      designate(id: number | string): void
      designated(): number | string
    }
  }

  it('boxes no bandit the pilot has not designated, however near, alone', () => {
    const w = world(false)
    expect(w.hud_target()).toBeNull() // at a BVR joust's start: nothing designated, nothing boxed
    w.designate('bandit')
    expect(w.hud_target()).toBe(w.bandit) // once acquired, boxed
    w.bandit.group.visible = false
    expect(w.hud_target()).toBeNull() // shot down: gone, and the designation with it
    expect(w.designated()).toBe(-1)
  })

  it("boxes a match's designated remote, and drops a designation that has gone", () => {
    const w = world(true)
    expect(w.hud_target()).toBeNull()
    w.designate(3)
    expect(w.hud_target()?.name).toBe('three')
    w.designate(9) // left the match
    expect(w.hud_target()).toBeNull()
    expect(w.designated()).toBe(-1)
  })

  it('drops the designation when the radar lets it go, and keeps a silent radar\'s visual one', () => {
    const w = world(false)
    w.designate('bandit')
    w.RADAR.stt = 'bandit'
    w.radar_held()
    expect(w.designated()).toBe('bandit') // the radar holds it: it stands
    w.RADAR.stt = null // the lock broke: range, gimbal, memory
    w.radar_held()
    expect(w.designated()).toBe(-1) // and the box goes with it
    w.designate('bandit')
    w.RADAR.ls = 'bandit' // a TWS L&S holds it too
    w.radar_held()
    expect(w.designated()).toBe('bandit')
    w.RADAR.ls = null
    w.RADAR.sil = true // silent: a visual designation, the radar holding nothing
    w.designate('bandit')
    w.radar_held()
    expect(w.designated()).toBe('bandit')
  })

  it('draws with these: the box from hud_target, the seeker looked for in every view, the designation checked each radar step', () => {
    const hud = lift('draw_hud')
    expect(hud).toMatch(/const dst=hud_target\(\); if\(dst\)\{ boxed=dst;/)
    expect(hud).not.toMatch(/if\(has_enemy\)\{[^}]*boxed=bandit/) // never the bandit for being there
    expect(lift('tones_update')).toMatch(/\n\tseeker_now=seeker_look\(hud_target\(\),pa\);/) // stepped with the jet, so every view and the line sent to the server have it
    expect(source).not.toMatch(/heat_quarry/)
    expect(lift('seeker_look')).not.toMatch(/0\.866/) // no cone on the client: the seeker's own 2.5° field about its line
    expect(lift('seeker_look')).toMatch(/if\(master!=="9m"\|\|pa\|\|!seeker_aboard\(\)\)/)
    expect(hud).toMatch(/const look=lockon\?quarry\.pos:seeker_now\.line\?_seek_look\.copy\(camera\.position\)\.addScaledVector\(seeker_now\.line,1000\):null;/) // the seeker circle on its heat, boxed or not
    expect(lift('radar_step')).toMatch(/RADAR\.step\(dt,radar_own\(\),contacts\(\)\); radar_stamp=sim_time;\n\tagr=radar_agr\(\);\n\tif\(RADAR\.surface\) map_step\(dt\);\n\tradar_held\(\);/) // stamped with the world's clock, which filed carries a trackfile on from
  })

  it('designates the bandit alone as a match designates its remotes: the acquire key, the TWS L&S, the ACM cone', () => {
    for (const name of ['radar_designate', 'radar_lock'])
      expect(lift(name)).toMatch(/\tdesignated=id; return true; \}/)
    expect(lift('acquire_press')).toMatch(/\t\tdesignated=RADAR\.ls;/)
    expect(lift('undesignate_press')).toMatch(/\t\tdesignated=RADAR\.ls;/)
    expect(lift('acquire_acm')).toMatch(/\tdesignated=id;\n\tif\(radar_lock\(id\)/)
    for (const name of ['radar_designate', 'radar_lock', 'radar_undesignate', 'acquire_press', 'undesignate_press', 'acquire_acm'])
      expect(lift(name)).not.toMatch(/MULTIPLAYER/) // nothing kept for a match alone
  })
})

describe('the known picture: what the SA page and the map draw', () => {
  // known lifted with the bandit alone, or a match with the pilot on blue, a
  // blue teammate (slot 2) and a red hostile (slot 3); the pilot at the origin.
  // The identification and link helpers run as they are, on the real modules; statuses is what the session has relayed
  // of each slot, none for an aircraft nobody has reported for. The teammate flies level, 1,000 m below the pilot.
  type Mark = { id: number | string | null; x: number; y: number | null; z: number; fx: number; fz: number; team: string; name: string }
  type Page = { RADAR: Radar; known(): Mark[]; statuses: Map<number, mids.Status>; squawk: identification.Identification; terminal: mids.Terminal; power(ac: boolean): void; emission(on: boolean): void; challenges(): { challenged: boolean; answered: boolean }; status(): mids.Report; lit(slot: number, visible: boolean): void; suite: countermeasures.Suite; dark(bus: string): void }
  function page(multiplayer: boolean, night = false, far = 100000) {
    return new Function(
      'Radar', 'identification', 'mids', 'countermeasures',
      `const RADAR=new Radar(), statuses=new Map(), squawk=identification.fresh(), terminal=mids.fresh(), suite=countermeasures.fresh(true), world_up={ x:0, y:1, z:0 };
       let buses={ ac:true }, emcon=false, unfed=''; const fed=(bus,half)=>bus+half!==unfed;
       const MULTIPLAYER=${multiplayer}, net=MULTIPLAYER?{ slot:1, teams:new Map([[1,'blue'],[2,'blue'],[3,'red']]), statuses }:null;
       const cfg={ tod:${night}?'night':'day' }, ownship={ pos:{ x:0, y:0, z:0 }, up:{ x:0, y:1, z:0 } }, wrap_axis=(v)=>v;
       const jets=MULTIPLAYER
         ?[{ id:2, x:100, y:-1000, z:-50000, fwd:{ x:1, z:0 }, name:'two', team:'blue' }, { id:3, x:0, y:0, z:-${far}, fwd:{ x:0, z:1 }, name:'three', team:'red' }]
         :[{ id:'bandit', x:0, y:0, z:-${far}, fwd:{ x:0, z:1 }, name:'', team:'' }];
       const contacts=()=>jets, remotes=new Map(jets.map(j=>[j.id,{ pos:{ x:j.x, y:j.y, z:j.z }, up:{ x:0, y:1, z:0 }, group:{ visible:true } }]));
       ${['own_team', 'status_of', 'link_sense', 'LINK_NONE', 'link_picture16', 'overhead', 'identified', 'challenges', 'status_own'].map(lift).join('\n')}
       const SIGHT=12000; ${/\nconst _known=\[\];\nfunction known\(\)\{[\s\S]*?\nfunction known_newer\([^\n]*\n/.exec(source)?.[0] ?? ''}
       return { RADAR, known, statuses, squawk, terminal, power(ac){ buses={ ac }; }, emission(on){ emcon=on; }, challenges, status:status_own, lit(slot,visible){ remotes.get(slot).group.visible=visible; }, suite, dark(bus){ unfed=bus; } };`
    )(Radar, identification, mids, countermeasures) as Page
  }
  const standing = (over: Partial<mids.Status> = {}): mids.Status => ({ ...mids.STANDING, ...over })
  const track = (id: number | string, z: number, at = 0) => ({ id, x: 0, y: 0, z, vx: 0, vy: 0, vz: 250, at, hits: 1 })
  const paint = (id: number | string, z: number, at: number) => ({ id, azimuth: 0, range: -z, at, x: 0, z })

  it('shows no bandit beyond sight that the radar does not hold', () => {
    expect(page(false).known()).toEqual([])
  })
  it('shows a hostile close enough to see as it is, unnamed, radar or none', () => {
    expect(page(false, false, 11000).known()).toEqual([{ id: 'bandit', x: 0, y: 0, z: -11000, fx: 0, fz: 1, team: '', name: '' }])
    expect(page(false, false, 13000).known()).toEqual([])
  })
  it("names no hostile in sight in a match: the eyes read no callsign", () => {
    expect(page(true, false, 11000).known().map((m) => m.name)).toEqual(['two', ''])
  })
  it('sees half as far at night', () => {
    expect(page(false, true, 7000).known()).toEqual([])
    expect(page(false, true, 5000).known()).toHaveLength(1)
  })
  it('draws a trackfile where its last fix, carried on by its velocity, puts it, unnamed', () => {
    const p = page(false)
    p.RADAR.tracks = [track('bandit', -80000)]
    p.RADAR.time = 4
    expect(p.known()).toEqual([{ id: 'bandit', x: 0, y: 0, z: -79000, fx: 0, fz: 250, team: '', name: '' }])
  })
  it('draws a seen hostile once, as seen, over its trackfile', () => {
    const p = page(false, false, 9000)
    p.RADAR.tracks = [track('bandit', -9500)]
    expect(p.known()).toEqual([{ id: 'bandit', x: 0, y: 0, z: -9000, fx: 0, fz: 1, team: '', name: '' }])
  })
  it('marks an RWS paint without a heading: its newest paint, and none beside a trackfile', () => {
    const p = page(false)
    p.RADAR.bricks = [paint('bandit', -90000, 0), paint('bandit', -89500, 2)]
    expect(p.known()).toEqual([{ id: 'bandit', x: 0, y: null, z: -89500, fx: 0, fz: 0, team: '', name: '' }]) // a paint carries no height
    p.RADAR.tracks = [track('bandit', -89000, 2)]
    p.RADAR.time = 2
    expect(p.known().map((m) => m.fz)).toEqual([250])
  })
  it("shows a match's teammate by datalink at any range, named, and a hostile only as tracked, unnamed", () => {
    const p = page(true)
    expect(p.known().map((m) => m.name)).toEqual(['two'])
    p.RADAR.tracks = [track(3, -30000), track(2, -50000)] // the teammate's own trackfile adds nothing
    expect(p.known()).toEqual([
      { id: 2, x: 100, y: -1000, z: -50000, fx: 1, fz: 0, team: 'blue', name: 'two' },
      { id: 3, x: 0, y: 0, z: -30000, fx: 0, fz: 250, team: '', name: '' }, // the radar gives a track no side
    ])
  })

  // Link 16 (#99): a member of the side is on the page by its own report, sent by its terminal and taken by the pilot's.
  it('takes a teammate off the link picture once its terminal stops sending, or the pilot\'s stops receiving', () => {
    const p = page(true)
    p.statuses.set(2, standing({ link: false }))
    expect(p.known()).toEqual([])
    p.statuses.set(2, standing())
    expect(p.known()).toHaveLength(1)
    p.terminal.on = false
    expect(p.known()).toEqual([])
    p.terminal.on = true; p.power(false)
    expect(p.known()).toEqual([])
    p.power(true); p.squawk.held = false // the crypto variables zeroed
    expect(p.known()).toEqual([])
  })
  it('goes on receiving the link in EMCON', () => {
    const p = page(true)
    p.emission(true)
    expect(p.known().map((m) => m.name)).toEqual(['two'])
  })
  it('adds the tracks a member\'s radar holds, where the pilot holds nothing of his own, with no side and no name', () => {
    const p = page(true)
    p.statuses.set(2, standing({ tracks: [3, 1, 2] })) // the hostile, the pilot himself and the member
    expect(p.known()).toEqual([{ id: 2, x: 100, y: -1000, z: -50000, fx: 1, fz: 0, team: 'blue', name: 'two' }, { id: 3, x: 0, y: 0, z: -100000, fx: 0, fz: 1, team: '', name: '' }])
    p.RADAR.tracks = [track(3, -30000)]
    expect(p.known().map((m) => m.z)).toEqual([-50000, -30000]) // his own trackfile, once
    p.RADAR.tracks = []; p.statuses.set(2, standing({ tracks: [3], link: false }))
    expect(p.known()).toEqual([]) // a member not sending gives nothing
  })

  // IFF (#98): off the link, a track gets a side only by answering the pilot's mode 4 challenge.
  it('gives a tracked teammate off the link its side by its answer to a mode 4 challenge, and no name', () => {
    const p = page(true)
    p.statuses.set(2, standing({ link: false }))
    p.RADAR.tracks = [track(2, -50000)]
    expect(p.known()).toEqual([{ id: 2, x: 0, y: 0, z: -50000, fx: 0, fz: 250, team: 'blue', name: '' }])
  })
  it('gives it no side when it does not answer: its transponder off, or the answering antenna on the far side', () => {
    const p = page(true)
    p.RADAR.tracks = [track(2, -50000)]
    const team = (status: Partial<mids.Status>) => { p.statuses.set(2, standing({ link: false, ...status })); return p.known()[0].team }
    expect(team({ reply: false })).toBe('')
    expect(team({ antenna: 'lower' })).toBe('') // the pilot is above it
    expect(team({ antenna: 'upper' })).toBe('blue')
    expect(team({ antenna: 'both' })).toBe('blue')
  })
  it('gives it no side when the pilot does not challenge: the interrogator off, mode 4 disabled, the codes gone, EMCON, or no ac power', () => {
    const fresh = () => { const p = page(true); p.statuses.set(2, standing({ link: false })); p.RADAR.tracks = [track(2, -50000)]; return p }
    const team = (set: (p: Page) => void) => { const p = fresh(); set(p); return p.known()[0].team }
    expect(team(() => {})).toBe('blue')
    expect(team((p) => { p.squawk.on = false })).toBe('')
    expect(team((p) => { p.squawk.interrogator.modes.four = false })).toBe('')
    expect(team((p) => { p.squawk.held = false })).toBe('')
    expect(team((p) => { p.emission(true) })).toBe('')
    expect(team((p) => { p.power(false) })).toBe('')
    expect(team((p) => { p.squawk.transponder.modes.four = false })).toBe('blue') // his own answering is another matter
  })
  it('never gives a hostile a side, whatever it reports', () => {
    const p = page(true)
    p.statuses.set(3, standing())
    p.RADAR.tracks = [track(3, -30000)]
    expect(p.known().find((m) => m.z === -30000)?.team).toBe('')
  })
  it('gives nothing a side with the bandit alone, where there are no sides', () => {
    const p = page(false)
    p.RADAR.tracks = [track('bandit', -80000)]
    expect(p.known().map((m) => m.team)).toEqual([''])
  })

  // The challenges arriving (23.6.2.2.1, 23.6.2.3): from a member of the side challenging in mode 4 whose radar holds
  // the pilot; answered when his transponder replies to every one of them.
  it('counts a valid challenge from a member whose radar holds the pilot, and its answer', () => {
    const p = page(true)
    expect(p.challenges()).toEqual({ challenged: false, answered: false })
    p.statuses.set(2, standing({ tracks: [1] }))
    expect(p.challenges()).toEqual({ challenged: true, answered: true })
    p.statuses.set(2, standing({ tracks: [1], challenge: false }))
    expect(p.challenges().challenged).toBe(false)
    p.statuses.set(3, standing({ tracks: [1] })) // a hostile's challenge is not a valid one
    expect(p.challenges().challenged).toBe(false)
  })
  it('leaves a challenge unanswered with the transponder not replying, or its antenna on the far side', () => {
    const p = page(true)
    p.statuses.set(2, standing({ tracks: [1] }))
    p.squawk.transponder.modes.four = false
    expect(p.challenges()).toEqual({ challenged: true, answered: false })
    p.squawk.transponder.modes.four = true; p.squawk.antenna = 'upper' // the challenger is below
    expect(p.challenges().answered).toBe(false)
    p.squawk.antenna = 'lower'
    expect(p.challenges().answered).toBe(true)
    p.emission(true)
    expect(p.challenges().answered).toBe(false)
  })
  it('counts no challenge from an aircraft that is not flying', () => {
    const p = page(true)
    p.statuses.set(2, standing({ tracks: [1] })); p.lit(2, false)
    expect(p.challenges().challenged).toBe(false)
  })

  // What the session is told of this aircraft, for the others' pictures.
  it('reports its own transponder, interrogator, terminal, antenna and radar tracks', () => {
    const p = page(true)
    p.RADAR.tracks = [track(2, -50000)]; p.RADAR.stt = 3 // a trackfile, and the single target track
    expect(p.status()).toEqual({ reply: true, challenge: true, link: true, antenna: 'both', tracks: [2, 3], deaf: false })
    p.RADAR.tracks = [track(3, -30000), track(2, -50000)]
    expect(p.status().tracks).toEqual([3, 2]) // each once
    p.emission(true); p.squawk.antenna = 'upper'
    expect(p.status()).toEqual({ reply: false, challenge: false, link: false, antenna: 'upper', tracks: [3, 2], deaf: false })
    p.emission(false); p.terminal.on = false; p.squawk.transponder.modes.four = false
    expect(p.status()).toMatchObject({ reply: false, challenge: true, link: false })
  })
  it('reports its jammer set deaf at every position it does not listen at, and with its power gone', () => {
    const p = page(true)
    const flag = () => mids.pack(p.status())[0] & 32
    const heard = countermeasures.JAMMER.map((position) => { p.suite.jammer = position; return [position, flag()] })
    expect(heard).toEqual([['off', 32], ['standby', 32], ['test', 32], ['receive', 0], ['transmit', 0]])
    p.power(false)
    expect(flag()).toBe(32) // at XMIT, and no ac power
    p.power(true); p.dark('3a')
    expect(flag()).toBe(32) // nor its own breaker's feed, as jammer_loud() reads it
    p.dark('')
    expect([flag(), p.status().tracks]).toEqual([0, []])
  })
  it('reports no more than sixteen tracks, and none that is not a slot', () => {
    const p = page(true)
    p.RADAR.tracks = Array.from({ length: 20 }, (_, k) => track(k + 2, -30000))
    expect(p.status().tracks).toHaveLength(16)
    const solo = page(false)
    solo.RADAR.tracks = [track('bandit', -30000)]
    expect(solo.status().tracks).toEqual([])
  })
  it('sends its status with every input sample, and takes the others\' from the session\'s status events', () => {
    expect(source).toMatch(/solo:solo_flag, extinguish:extinguish_flag, status:status_own\(\), seeker:seeker_now\.line\?seeker_wire\(seeker_now\.line\):null, watched:watched_dart\(\), release:bomb_owed\?\?undefined \};/) // whatever it is slaved to, whenever the 9M is selected (#143); the weapon view's round beside it (#285)
    const net = readFileSync(fileURLToPath(new URL('./net.ts', import.meta.url)), 'utf8')
    expect(net).toMatch(/if \(ev\.kind === 'status' && validSlot\(ev\.slot\)\) this\.statuses\.set\(ev\.slot as number, status_read\(ev, MAX_SLOT\)\)/)
  })
  it('builds the picture from the link, the eyes, the trackfiles, the newest paint of each and the members\' donated tracks, in one list rewritten in place', () => {
    const block = /\nconst _known=\[\];\nfunction known\(\)\{[\s\S]*?\nfunction known_newer\([^\n]*\n/.exec(source)?.[0] ?? ''
    expect(block).not.toBe('')
    expect(block).not.toMatch(/=>|\.filter\(|\.map\(|\.some\(|\.find\(|\.\.\./) // no closures and no copies, as the map draws it every frame
    const run = new Function(`const SIGHT=12000, cfg={ tod:"day" }, ownship={ pos:{ x:0, y:0, z:0 } }, own_team=()=>"blue", identified=(c)=>!!c.answered;
      const jet=(id,x,team,name,answered)=>({ id, x, y:0, z:0, fwd:{ x:1, z:0 }, team, name, answered });
      const all=[jet(1,50000,"blue","WING"), jet(2,5000,"red","BAD"), jet(3,30000,"red","C",true), jet(4,40000,"red","D"), jet(5,60000,"blue","E"), jet(6,70000,"red","F")];
      const contacts=()=>all, link_picture16=()=>({ members:[1], donated:[5,1,99] });
      const RADAR={ time:10, tracks:[{ id:2, x:5000, y:0, z:0, vx:1, vy:0, vz:0, at:9 }, { id:3, x:30000, y:1000, z:0, vx:10, vy:-5, vz:0, at:8 }],
        bricks:[{ id:4, x:40000, z:0, at:5 }, { id:4, x:41000, z:0, at:7 }, { id:3, x:30000, z:0, at:9 }] };
      ${block} const first=known(), again=known(); return { list:first.map((c)=>({ ...c })), same:first===again };`)
    const { list, same } = run() as { list: unknown[]; same: boolean }
    expect(list).toEqual([
      { id: 1, x: 50000, y: 0, z: 0, fx: 1, fz: 0, team: 'blue', name: 'WING' }, // on the link, by its own report
      { id: 2, x: 5000, y: 0, z: 0, fx: 1, fz: 0, team: 'red', name: '' }, // seen, no name
      { id: 3, x: 30020, y: 990, z: 0, fx: 10, fz: 0, team: 'red', name: '' }, // a trackfile, carried on in height too, its side by its mode 4 answer
      { id: 4, x: 41000, y: null, z: 0, fx: 0, fz: 0, team: '', name: '' }, // the newest paint, no heading and no height
      { id: 5, x: 60000, y: 0, z: 0, fx: 1, fz: 0, team: '', name: '' }, // a member's donated track
    ])
    expect(same).toBe(true)
  })
  it('draws the SA page and the map from it, a paint with no heading as a plain mark', () => {
    const sa = lift('ddi_sa'), map = lift('draw_map')
    expect(sa).toContain('for(const c of known()) jet(c,')
    expect(sa).toMatch(/if\(!c\.fx&&!c\.fz\)\{ x\.beginPath\(\); x\.arc\(dx,dz,6,0,Math\.PI\*2\); x\.stroke\(\); \}/)
    expect(map).toContain('for(const c of known()){ const q=engine(theatre.frame.sea(c.x,c.z).point); if(q.seen) jet(q.x,q.y,c.fx,c.fz,')
    expect(map).toMatch(/if\(!fx&&!fz\)\{ [^\n]*mctx\.arc\(x2,y2,5,0,Math\.PI\*2\); mctx\.stroke\(\); return; \}/)
    expect(map).not.toMatch(/remotes\.entries\(\)|bandit\.pos/)
  })

  // The SA page's other marks (#110): the air-to-air waypoint, and in a band outside the ring the bearings the RWR
  // hears (#236). The page runs against a recording context, the picture empty, at the 20 nm scale: its ring 150 px out
  // at 20 nm, the band at 198.
  type Emitter = { bearing: number; at: number; locked?: boolean; missile?: boolean; engaged?: boolean }
  type Known = { id: number | string | null; x: number; y: number | null; z: number; fx: number; fz: number; team: string; name: string }
  function sa(o: { surfaced?: boolean; designation?: { x: number; z: number; elevation: number; stage: string } | null; error?: { x: number; z: number }; track?: { id: string } | null; air?: number | null; waypoint?: { x: number; z: number } | null; emitters?: Emitter[]; power?: boolean; limit?: boolean; heading?: number; magnetic?: boolean; variation?: number; known?: Known[]; stt?: number | string | null; ls?: number | string | null; glance?: number; panel?: boolean; carrier?: { x: number; z: number }; display?: string; scale?: number } = {}) {
    return new Function('o', 'countermeasures', 'shown', 'live', `const NM=1852, D2R=Math.PI/180, sa_state={ scale:o.scale??20 }, wrap_axis=(v)=>v, CARRIER=o.carrier||{ x:1e7, z:1e7 }, known=()=>o.known||[], link={ selected:false }, legends=[], ddi_legend=(x,pb,label)=>legends.push(label);
      const ownship={ pos:{ x:0, y:0, z:0 }, gauges:{ heading:o.heading||0 } }, hsi_state={ air:o.air??null }, nav={ magnetic:!!o.magnetic, variation:o.variation??0, designation:o.designation??null }, navigate={ spot:(n,i)=>i===3?o.waypoint:null, shown, place:(n,t)=>({ x:t.x+(o.error?o.error.x:0), z:t.z+(o.error?o.error.z:0) }) };
      const nav_sense=()=>({ x:0, z:0 }), surfaced=()=>!!o.surfaced;
      const suite=countermeasures.fresh(true); suite.receiver.power=o.power??true; suite.receiver.limit=!!o.limit; const RWR={ time:10, contacts:o.emitters||[], live(c){ return live(c,this.time); } };
      const RADAR={ stt:o.stt??null, ls:o.ls??null, picture:{ track:o.track??null } }, theatre={ frame:{ altitude:(p)=>p.y } }, glance=o.glance??0;
      const arcs=[], spans=[], frames=[], text=[], shifts=[], turns=[], strokes=[], boxes=[], style={};
      ${/\nconst SA_REACH=[^\n]*\n/.exec(source)?.[0] ?? ''}
      const x=new Proxy(style, { get:(t,k)=>k==="fillRect"?(bx,by)=>boxes.push([Math.round(bx),Math.round(by),style.fillStyle]):k==="arc"?(ax,ay,r,a0,a1)=>{ arcs.push([Math.round(ax),Math.round(ay),r]); spans.push([r,a0,a1]); }:k==="strokeRect"?(bx,by,bw,bh)=>frames.push([bx,by,bw,bh]):k==="fillText"?(w,px,py)=>text.push([String(w),px,py,style.font]):k==="translate"?(px,py)=>shifts.push([Math.round(px)+0,Math.round(py)+0]):k==="rotate"?(a)=>turns.push(a):k==="moveTo"?(px,py)=>strokes.push([px,py]):()=>{}, set:(t,k,v)=>{ style[k]=v; return true; } });
      ${lift('rwr_symbol')}
      ${lift('rwr_flash')}
      ${lift('rdr_star')}
      ${lift('ddi_sa')}
      ddi_sa(x,o.display||"left",!!o.panel); return { arcs, spans, frames, text, shifts, turns, strokes, legends, boxes };`)(o, countermeasures, shown, live) as { arcs: number[][]; spans: number[][]; frames: number[][]; text: [string, number, number, string][]; shifts: number[][]; turns: number[]; strokes: number[][]; legends: string[]; boxes: [number, number, string][] }
  }
  const rings = (d: ReturnType<typeof sa>) => d.arcs.filter((a) => a[2] === 8)
  // In A/G (#46) the page, and the HUD view's panel it draws, shows the target: the HSI's pointer at its bearing inside
  // the ring, and its diamond, drawn at a translate of its own, where it lies.
  const tgt = (z: number, x = 0) => ({ x, z, elevation: 0, stage: 'tgt' })
  const diamond = (d: ReturnType<typeof sa>) => d.shifts.slice(1)
  const points = (d: ReturnType<typeof sa>) => d.strokes.map((p) => p.map((v) => Math.round(v) + 0))
  it('points to the target in A/G and puts its diamond where it lies, from the position the suite keeps', () => {
    const d = sa({ surfaced: true, designation: tgt(-10 * 1852, 10 * 1852) })
    expect(diamond(d)).toEqual([[75, -75]]) // ten miles east and ten north: half the scale each way
    expect(points(d)).toContainEqual([103, -103]) // the pointer's head 4 px inside the ring, to the north-east
    expect(points(d)).toContainEqual([-103, 103]) // and its tail across the rose
    expect(diamond(sa({ surfaced: true, designation: tgt(-10 * 1852, 10 * 1852), error: { x: 10 * 1852, z: 0 } })), 'the suite ten miles east of the truth').toEqual([[0, -75]])
    expect(diamond(sa({ surfaced: true, designation: tgt(-30 * 1852) })), 'past the scale: held inside the pointer').toEqual([[0, -124]])
    expect(diamond(sa({ surfaced: true, designation: tgt(-10 * 1852), panel: true })), 'the panel: its ring 186 out').toEqual([[0, -93]])
    expect(sa({ surfaced: true, designation: tgt(-10 * 1852), heading: 0.5 }).turns, 'upright as the page turns').toEqual([-0.5, 0.5])
  })
  it('draws no target outside A/G or without the gate, nor an offset aimpoint waiting for its offset, nor with none', () => {
    expect(diamond(sa({ designation: tgt(-10 * 1852) }))).toEqual([])
    expect(diamond(sa({ surfaced: true, designation: { ...tgt(-10 * 1852), stage: 'oap' } }))).toEqual([])
    expect(diamond(sa({ surfaced: true, designation: null }))).toEqual([])
    expect(sa({ surfaced: true, designation: null }).strokes, 'nor its pointer').toEqual(sa({}).strokes)
  })
  it('rings the ship while the radar\'s SEA tracks her', () => {
    const ship = { x: 0, z: -10 * 1852 }
    expect(sa({ carrier: ship, track: { id: 'ship' } }).arcs).toContainEqual([0, -75, 12])
    expect(sa({ carrier: ship }).arcs.filter((a) => a[2] === 12)).toEqual([])
  })
  it('reads the heading and puts north as the HSI does: magnetic with HDG MAG, true with HDG TRUE (24.2.5.7)', () => {
    const D = Math.PI / 180, heading = 92 * D, variation = 7 * D
    const north = (d: ReturnType<typeof sa>) => d.text.find((t) => t[0] === 'N')!.slice(1, 3).map((v) => Math.round(Number(v)))
    const truly = sa({ heading, variation }), magnetic = sa({ heading, variation, magnetic: true })
    expect(truly.text[0][0]).toBe('092')
    expect(magnetic.text[0][0]).toBe('085')
    expect(north(truly)).toEqual([Math.round(Math.cos(-heading - Math.PI / 2) * 120), Math.round(Math.sin(-heading - Math.PI / 2) * 120 + 6)])
    expect(north(magnetic)).toEqual([Math.round(Math.cos(variation - heading - Math.PI / 2) * 120), Math.round(Math.sin(variation - heading - Math.PI / 2) * 120 + 6)]) // magnetic north, the variation east of true
  })
  it('marks the air-to-air waypoint with a ring where it lies, north up the page', () => {
    expect(rings(sa())).toEqual([])
    expect(rings(sa({ air: 3, waypoint: { x: 10 * 1852, z: -10 * 1852 } }))).toEqual([[75, -75, 8]]) // ten miles east and ten north: half the scale each way
  })
  it('marks none with no waypoint made the A/A waypoint, one that holds nothing, or one off the scale', () => {
    expect(rings(sa({ air: null, waypoint: { x: 0, z: -18520 } }))).toEqual([])
    expect(rings(sa({ air: 3, waypoint: null }))).toEqual([])
    expect(rings(sa({ air: 3, waypoint: { x: 0, z: -25 * 1852 } }))).toEqual([])
    expect(rings(sa({ air: 3, waypoint: { x: 0, z: -20.5 * 1852 } }))).toEqual([]) // just past the ring, in the RWR's band
  })
  // each emitter is written at a translate of its own: the first is the page's centre
  const emitters = (d: ReturnType<typeof sa>) => d.shifts.slice(1).map((at, k) => [d.text.filter((t) => t[0] === '18' || t[0] === 'M')[k][0], ...at])
  it('writes each bearing the RWR hears in the band outside the ring, at its true bearing, a missile as M', () => {
    const d = sa({ emitters: [{ bearing: Math.PI / 2, at: 10 }, { bearing: Math.PI, at: 10, missile: true }] })
    expect(emitters(d)).toEqual([['M', 0, 198], ['18', 198, 0]]) // the missile first, by priority: due south, and the search radar due east
  })
  it('keeps the bearings upright as the page turns with the heading', () => {
    expect(sa({ heading: 0.5, emitters: [{ bearing: 0, at: 10 }] }).turns).toEqual([-0.5, 0.5]) // the page turned to the heading, the symbol turned back
  })
  it('writes none with the RWR off, and the six of highest priority with its DISPLAY at LIMIT', () => {
    const eight: Emitter[] = Array.from({ length: 8 }, (_, k) => ({ bearing: k * 0.4, at: k }))
    expect(emitters(sa({ emitters: eight }))).toHaveLength(8)
    expect(emitters(sa({ emitters: eight, power: false }))).toEqual([])
    expect(emitters(sa({ emitters: eight, limit: true }))).toHaveLength(6)
  })
  // The RWR's own marks on the rim (#241): ringed for a lock and doubly for a
  // seeker, as the azimuth indicator draws them, and flashing for a threat
  // engaging us.
  it('rings a lock once and a seeker twice at the rim, sized to the 15 px symbol', () => {
    const d = sa({ emitters: [{ bearing: 0, at: 10, locked: true }, { bearing: Math.PI, at: 10, missile: true, locked: true }] })
    const symbol = d.arcs.filter((a) => a[0] === 0 && a[1] === 0 && a[2] < 20).map((a) => a[2]) // each drawn at its own translate's origin, not the page's range rings about the centre
    const want = [13 * 15 / 18, 13 * 15 / 18, 17 * 15 / 18]
    expect(symbol).toHaveLength(3)
    symbol.sort((a, b) => a - b).forEach((r, k) => expect(r).toBeCloseTo(want[k], 9))
  })
  it('rings no lock the RWR no longer hears, and flashes none (#248)', () => {
    const d = sa({ emitters: [{ bearing: 0, at: 9, locked: true, engaged: true }] }) // heard a second ago
    expect(d.arcs.filter((a) => a[0] === 0 && a[1] === 0 && a[2] < 20)).toEqual([])
    expect(sa({ emitters: [{ bearing: 0, at: 9, locked: true, engaged: true }], glance: 0.5 }).text.filter((t) => t[0] === '18')).toHaveLength(1)
  })
  it('flashes a threat engaging us at the rim, and holds a lock steady', () => {
    const marks: Emitter[] = [{ bearing: 0, at: 10, locked: true, engaged: true }, { bearing: 2, at: 10, locked: true }]
    expect(emitters(sa({ emitters: marks, glance: 0 })).map((e) => e[0])).toEqual(['18', '18'])
    expect(sa({ emitters: marks, glance: 0.5 }).text.filter((t) => t[0] === '18')).toHaveLength(1)
  })

  // The SA page's own marks for the picture (#236): a hostile's height, the
  // radar page's STT circle and L&S star.
  const jet = (over: Partial<Known>): Known => ({ id: 'bandit', x: 0, y: 7620, z: -10 * 1852, fx: 0, fz: 1, team: '', name: '', ...over })
  it('prints each hostile track\'s height in thousands of feet under it, a friend\'s callsign instead, and nothing for a paint with no height', () => {
    expect(sa({ known: [jet({})] }).text.map((t) => t[0])).toContain('25') // 7,620 m
    expect(sa({ known: [jet({ name: 'two', id: 2 })] }).text.map((t) => t[0])).toContain('two')
    const paint = sa({ known: [jet({ y: null, fx: 0, fz: 0 })] }).text.map((t) => t[0])
    expect(paint).not.toContain('25')
    expect(paint.filter((t) => /^\d+$/.test(t))).toEqual(['000', '20']) // only the heading and the scale
  })
  it('circles the jet the STT holds, as the radar page does, and nothing else', () => {
    const held = sa({ known: [jet({}), jet({ id: 7, z: -5 * 1852 })], stt: 'bandit' })
    expect(held.arcs.filter((a) => a[2] === 16)).toEqual([[0, -75, 16]]) // ten miles north at 150 px to 20
    expect(sa({ known: [jet({})] }).arcs.filter((a) => a[2] === 16)).toEqual([])
  })
  it('stars the L&S with no STT, and leaves the star off once the radar holds it', () => {
    const star = (o: Parameters<typeof sa>[0]) => sa(o).strokes.length
    const plain = star({ known: [jet({})] })
    expect(star({ known: [jet({})], ls: 'bandit' })).toBe(plain + 4) // the star's four strokes
    expect(star({ known: [jet({})], ls: 'bandit', stt: 'bandit' })).toBe(plain)
  })
  // The ring is the scale's edge and the band outside it the RWR's (#236): a
  // track sitting at the ring keeps its marks clear of a bearing heard on the
  // same line, so the two never read as one symbol.
  // The scale is the distance to the ring (#249), as the HSI's is to its rose
  // and the radar's its reach: at 80 the radar showed a bandit 50 nm out that
  // the SA, its ring then at 40, left off.
  it('puts a jet at the scale\'s distance on the ring, and one at half of it halfway', () => {
    const height = (scale: number, nm: number) => sa({ scale, known: [jet({ z: -nm * 1852 })], stt: 'bandit' }).arcs.find((a) => a[2] === 16)
    expect(height(80, 79.9)).toEqual([0, -150, 16]) // on the ring at 80
    expect(height(80, 40)).toEqual([0, -75, 16])
    expect(height(40, 50)).toBeUndefined() // past the ring at 40
  })
  it('shows no track or boat past the ring, where the RWR\'s band begins', () => {
    const heights = (z: number) => sa({ known: [jet({ z: z * 1852 })] }).text.filter((t) => t[0] === '25')
    expect(heights(-19.9)).toHaveLength(1)
    expect(heights(-20.5)).toEqual([])
    expect(sa({ carrier: { x: 0, z: -19.9 * 1852 } }).boxes).toHaveLength(1)
    expect(sa({ carrier: { x: 0, z: -20.5 * 1852 } }).boxes).toEqual([])
  })
  it('keeps a track at the ring clear of a lock heard on its bearing: its STT circle, the height under it and the L&S star over it', () => {
    const lock = 13 * 15 / 18 + 1 // the mark's lock ring, half its line included
    const ahead = { bearing: 0, at: 10, locked: true }, astern = { bearing: Math.PI, at: 10, locked: true }
    const held = sa({ known: [jet({ z: -19.99 * 1852 })], stt: 'bandit', emitters: [ahead] })
    const circle = held.arcs.find((a) => a[2] === 16)!, mark = held.shifts[held.shifts.length - 1]
    expect(circle).toEqual([0, -150, 16])
    expect(mark).toEqual([0, -198])
    expect(Math.hypot(mark[0] - circle[0], mark[1] - circle[1]) - 16 - 1.25 - lock).toBeGreaterThan(2)
    const plain = sa({ known: [jet({ z: -19.99 * 1852 })], emitters: [ahead] }).strokes.length
    const star = sa({ known: [jet({ z: -19.99 * 1852 })], ls: 'bandit', emitters: [ahead] }).strokes.slice(plain) // drawn at the track's own origin
    expect(star).toHaveLength(4)
    const top = Math.min(...star.map((p) => p[1])) - 1 // the star's highest point over the track, its line included
    expect(-150 + top - (-198 + lock)).toBeGreaterThan(2)
    const below = sa({ known: [jet({ z: 19.99 * 1852 })], emitters: [astern] })
    const height = below.text.find((t) => t[0] === '25')!
    expect(198 - lock - (150 + height[2] + 7)).toBeGreaterThan(0) // the 14 px figure's lower edge
    const panel = sa({ known: [jet({ z: 19.99 * 1852 })], emitters: [astern], panel: true })
    const label = panel.text.find((t) => t[0] === '25')!
    expect(panel.shifts[panel.shifts.length - 1]).toEqual([0, 234]) // the panel's band, 48 outside its wider ring (#265)
    expect(234 - lock - (186 + label[2] + 11)).toBeGreaterThan(0) // and the panel's 22 px figure (#247)
    const above = sa({ known: [jet({ z: -19.99 * 1852 })], stt: 'bandit', emitters: [ahead], panel: true })
    expect(above.arcs.find((a) => a[2] === 16)).toEqual([0, -186, 16])
    expect(above.shifts[above.shifts.length - 1]).toEqual([0, -234])
  })
  // The panel shows the face at about half size (#247): its labels are drawn
  // larger so they read at some 12 px on the screen, and the carrier is in its
  // side's blue, apart from an unidentified track's amber.
  // The panel lays the page out for its disc (#265): the ring three quarters of
  // the way out, the RWR's band outside it as on the page, the heading boxed on
  // the ring's top and the scale, the distance to the ring, in a gap at its bottom.
  it('draws the panel\'s ring at 186 of its disc\'s 250, with the RWR\'s band and a seeker\'s outer ring inside the disc', () => {
    const on = (nm: number) => sa({ panel: true, scale: 40, known: [jet({ z: -nm * 1852 })], stt: 'bandit' }).arcs.find((a) => a[2] === 16)
    expect(on(39.9)).toEqual([0, -186, 16]) // at the scale's distance: on the ring
    expect(on(20)).toEqual([0, -93, 16])
    expect(on(40.5)).toBeUndefined()
    expect(sa({ emitters: [{ bearing: 0, at: 10 }], panel: true }).shifts[1]).toEqual([0, -234])
    expect(250).toBeGreaterThanOrEqual(234 + 17 * 15 / 18 + 1)
  })
  it('boxes the panel\'s heading on the ring\'s top and writes its scale in a gap at the bottom; the page keeps both beside the rose', () => {
    const panel = sa({ panel: true, heading: 92 * Math.PI / 180, scale: 160 })
    const at = (d: ReturnType<typeof sa>, w: string) => d.text.filter((t) => t[0] === w).map((t) => [t[1], t[2], t[3]])
    expect(at(panel, '092')).toEqual([[0, -186, '22px monospace']])
    expect(at(panel, '160')).toEqual([[0, 186, '22px monospace']])
    const digit = 22 * 0.6, [bx, by, bw, bh] = panel.frames[0]
    expect(panel.frames).toHaveLength(1)
    expect([bx + bw / 2, by + bh / 2]).toEqual([0, -186]) // centred on the ring's top
    expect(bw).toBeGreaterThan(3 * digit); expect(bh).toBeGreaterThan(22)
    const ring = panel.spans.filter((a) => a[0] === 186)
    expect(ring).toHaveLength(2) // two halves of the ring, broken at the top and the bottom
    const top = -Math.PI / 2 + Math.asin(bw / 2 / 186) - 0.01, bottom = Math.PI / 2 - Math.asin((3 * digit / 2 + 2) / 186) + 0.01
    expect(ring[0][1]).toBeGreaterThan(top); expect(ring[0][2]).toBeLessThan(bottom) // the right half clear of the box and of the scale's three figures
    expect(ring[1][1]).toBeCloseTo(Math.PI - ring[0][2], 9); expect(ring[1][2]).toBeCloseTo(Math.PI - ring[0][1], 9) // the left half its mirror
    const page = sa({ heading: 92 * Math.PI / 180, scale: 160 })
    expect(at(page, '092').map((t) => t.slice(0, 2))).toEqual([[256, 30]])
    expect(at(page, '160').map((t) => t.slice(0, 2))).toEqual([[14, 216]])
    expect(page.frames).toEqual([])
    expect(page.spans.filter((a) => a[0] === 150)).toEqual([[150, 0, Math.PI * 2]])
  })
  it('leaves the panel\'s rose ticks out of its gaps, and the page\'s all in', () => {
    const ticks = (o: Parameters<typeof sa>[0]) => sa(o).strokes.filter((p) => Math.abs(Math.hypot(p[0], p[1]) - (o?.panel ? 186 : 150)) < 1e-6).length
    expect(ticks({})).toBe(12)
    expect(ticks({ panel: true })).toBe(10) // north under the heading's box, south in the scale's gap
    expect(ticks({ panel: true, heading: 15 * Math.PI / 180 })).toBe(12) // turned 15 degrees: both clear of the gaps
    expect(sa({ panel: true }).text.map((t) => t[0])).toContain('N') // north is still named
  })
  it('labels the panel\'s tracks at 22 px and the page\'s at 14', () => {
    const font = (panel: boolean) => sa({ known: [jet({})], panel }).text.find((t) => t[0] === '25')![3]
    expect(font(false)).toBe('14px monospace')
    expect(font(true)).toBe('22px monospace')
  })
  it('draws the carrier in its side\'s blue on the AMPCD, and green on a DDI', () => {
    const boat = (display: string) => sa({ carrier: { x: 0, z: -10 * 1852 }, display }).boxes[0][2]
    expect(boat('center')).toBe('#5a86ff')
    expect(boat('left')).toBe('#39e07a')
  })
  it('leaves the range legends off the HUD view\'s panel, which nothing presses', () => {
    expect(sa().legends).toEqual(['↑', '↓'])
    expect(sa({ panel: true }).legends).toEqual([])
  })
})

// The attack format's SHOOT and breakaway X, worked out by the mission computer rather than read from
// the HUD's frame, which the head-down view never draws. The HUD's own cues come from the same pieces.
describe("the attack format's cues (attack_cue)", () => {
  const cue = (body: string) => new Function(`let master='9m', weapons_hold=false, glance=0, steered=true, landing=false;
    const THREE={MathUtils:{clamp:(v,a,b)=>Math.min(Math.max(v,a),b)}};
    const ownship={ msl:2, amraam:2 }, seeker_now={ lockon:true };
    let boxed={}, radar={ range:2000, closure:100 };
    const heat={ range:2000, minimum:300, escape:1000, max:4000 }, amraam={ range:20000, minimum:2000, escape:10000, max:40000 };
    const hud_target=()=>boxed, ranging=()=>radar, heat_zone=()=>heat, launch_zone=()=>amraam, heat_steered=()=>steered, hud_landing=()=>landing;
    ${['attack_cue', 'breakaway_due', 'heat_lit', 'heat_cue', 'zone_cue', 'shoot_cue'].map(lift).join('\n')}
    ${body}`)() as { shoot: boolean; brk: boolean }
  it("lights the heater's SHOOT with a lock in its zone and the dot in the circle, flashing inside Rne", () => {
    expect(cue('return attack_cue();')).toEqual({ shoot: true, brk: false })
    for (const off of ['steered=false;', 'weapons_hold=true;', 'seeker_now.lockon=false;', 'ownship.msl=0;']) expect(cue(`${off} return attack_cue();`), off).toEqual({ shoot: false, brk: false })
    expect([cue('heat.range=800; return attack_cue();').shoot, cue('heat.range=800; glance=0.3; return attack_cue();').shoot]).toEqual([true, false])
  })
  it("lights the AMRAAM's from its zone, flashing inside Rne", () => {
    expect(cue("master='120c'; return attack_cue();")).toEqual({ shoot: true, brk: false })
    expect([cue("master='120c'; amraam.range=5000; return attack_cue();").shoot, cue("master='120c'; amraam.range=5000; glance=0.3; return attack_cue();").shoot]).toEqual([true, false])
  })
  it("crosses the format for the closing breakaway or either missile's minimum range, and holds SHOOT off then", () => {
    expect(cue('heat.range=200; return attack_cue();')).toEqual({ shoot: false, brk: true })
    expect(cue("master='120c'; amraam.range=1000; return attack_cue();")).toEqual({ shoot: false, brk: true })
    expect(cue("master='120c'; radar={ range:250, closure:100 }; return attack_cue();")).toEqual({ shoot: false, brk: true }) // 150 m plus 1.5 s, in the AMRAAM's zone
    expect(cue('radar={ range:400, closure:100 }; return attack_cue();')).toEqual({ shoot: false, brk: true }) // 300 m plus 1.5 s at 100 m/s
    expect(cue("master='gun'; radar={ range:250, closure:100 }; return attack_cue();")).toEqual({ shoot: false, brk: true })
    expect(cue("master='gun'; return attack_cue();")).toEqual({ shoot: false, brk: false })
  })
  it('shows nothing in NAV, in A/G, which has no store to cue, or on the gear', () => {
    expect(cue("master='nav'; radar={ range:100, closure:100 }; return attack_cue();")).toEqual({ shoot: false, brk: false })
    expect(cue("master='ag'; radar={ range:100, closure:100 }; return attack_cue();")).toEqual({ shoot: false, brk: false })
    expect(cue('landing=true; return attack_cue();')).toEqual({ shoot: false, brk: false })
  })
  it("is the HUD's decision too", () => {
    const hud = lift('draw_hud')
    expect(hud).toContain('const brk=breakaway_due(boxed,rng,vc);')
    expect(hud).toContain('const heat_shown=_heat_shown; heat_shown.shoot=heat_lit(lockon,brk,cue);')
  })
})

describe('the launch zones fly the radar trackfile, not the jet', () => {
  // radar_target, launch_zone and heat_zone lifted with the ladders stubbed to
  // record what they are flown against; the bandit, alone, is somewhere else
  // by now than the radar last saw it.
  type Fed = { position: { x: number; y: number; z: number }; velocity: { x: number; y: number; z: number } }
  function zones(wind = { x: 0, y: 0, z: 0 }) {
    return new Function(
      'Radar', 'THREE', 'stores_amraams', 'stores_eject', 'sequence', 'departed',
      `const RADAR=new Radar();
       const MULTIPLAYER=false, has_enemy=true, remotes=new Map(), WORLD_WRAP=0, wrap_axis=(v)=>v, RADAR_FRAME=${FRAME};
       const bandit={ group:{ visible:true }, pos:{ x:0, y:6000, z:-30000 }, velx:0, vely:0, velz:250, fwd:{ x:0, y:0, z:1 }, speed:250, reheat:0.5 };
       const ownship={ pos:{ x:0, y:6000, z:0 }, velx:0, vely:0, velz:-250, speed:250, fwd:{ x:0, y:0, z:-1 }, loadout:{}, amraam:0 };
       let sim_time=10, zone_at=0, zone=null, zone_track=null, heat_at=0, heat=null, heat_track=null, heat_prev=null;
       const fed={ amraam:null, heater:null, reheat:null, shooter:null, launcher:null };
       const round_ladder=(own,target)=>{ fed.launcher=own; fed.amraam=target; return { max:40000, escape:20000, minimum:800 }; };
       const heater_ladder=(own,target,swing,reheat)=>{ fed.shooter=own; fed.heater=target; fed.reheat=reheat; return { max:8000, escape:4000, minimum:500 }; };
       const flight_wind=()=>(${JSON.stringify(wind)}); // the air the jet flies, still unless a test blows it
       ${lift('airflow')} ${lift('radar_target')} ${lift('amraam_departure')} ${lift('launch_zone')} ${lift('heat_zone')} ${lift('ranging')} ${lift('heat_lead')} ${lift('track_range')}
       return { RADAR, bandit, ownship, fed, launch_zone, heat_zone, ranging, heat_lead, track_range };`
    )(Radar, THREE, stores_amraams, stores_eject, sequence, departed) as { RADAR: Radar; bandit: { group: { visible: boolean } }; ownship: { velx: number; vely: number; velz: number; fwd: { x: number; y: number; z: number }; loadout: Record<string, { fixture: string; stores: string[] }>; amraam: number }; fed: { amraam: Fed | null; heater: Fed | null; reheat: number | null; shooter: Fed | null; launcher: Fed | null }; launch_zone(): { range: number; lead: { z: number } } | null; heat_zone(): { range: number } | null; ranging(): { range: number; closure: number } | null; heat_lead(): unknown; track_range(): number | null }
  }
  // the trackfile's last fix: 40 km out two seconds ago, inside a scan frame, closing at 250 m/s
  const held = { id: 'bandit', x: 0, y: 6000, z: -40000, vx: 0, vy: 0, vz: 250, at: 0, hits: 1 }

  it('flies the AMRAAM zone against the trackfile carried on, not the jet', () => {
    const z = zones()
    z.RADAR.tracks = [held]
    z.RADAR.ls = 'bandit'
    z.RADAR.time = 2
    const zone = z.launch_zone()
    expect(z.fed.amraam?.position).toEqual({ x: 0, y: 6000, z: -39500 })
    expect(z.fed.amraam?.velocity).toEqual({ x: 0, y: 0, z: 250 })
    expect(zone?.range).toBeCloseTo(39500, 6)
    expect(zone?.lead.z).toBeCloseTo(-39500 + 250 * (39500 / (250 + 650)), 6) // the steering dot leads the track, not the jet at 30 km
  })
  it("flies the AMRAAM zone for the round the next station fires: along the nose with the launcher's push", () => {
    const shot = (left: number) => {
      const z = zones()
      z.RADAR.tracks = [held]
      z.RADAR.ls = 'bandit'
      z.RADAR.time = 2
      const alpha = 30 * Math.PI / 180 // the nose 30° above a level flight path at 250 m/s
      z.ownship.fwd = { x: 0, y: Math.sin(alpha), z: -Math.cos(alpha) }
      z.ownship.loadout = { 4: { fixture: 'rail', stores: ['120c'] }, 2: { fixture: 'rail', stores: ['120c'] } } // the cheek fires first, then the wing rail
      z.ownship.amraam = left
      z.launch_zone()
      return { v: z.fed.launcher?.velocity, sin: Math.sin(alpha), cos: Math.cos(alpha) }
    }
    const cheek = shot(2) // the cheek's LAU-116 ejects: 15 m/s along the nose and 8 m/s down, as the server's departure
    expect(cheek.v?.x).toBeCloseTo(0, 9)
    expect(cheek.v?.y).toBeCloseTo(265 * cheek.sin - 8, 9)
    expect(cheek.v?.z).toBeCloseTo(-265 * cheek.cos, 9)
    const wing = shot(1) // the wing's LAU-127 rail: 30 m/s along the nose
    expect(wing.v?.y).toBeCloseTo(280 * wing.sin, 9)
    expect(wing.v?.z).toBeCloseTo(-280 * wing.cos, 9)
  })
  it('fires the AMRAAM with the departure the zone flies', () => {
    expect(lift('launch_amraam')).toContain('const { name, velocity }=amraam_departure(st);')
    expect(lift('launch_amraam')).toContain('m.vx=velocity.x; m.vy=velocity.y; m.vz=velocity.z;')
  })
  const shoot = (tracks: object[], clock = 10, radar: object = {}, jet: object = {}) => {
    const handed: unknown[][] = []
    new Function(
      'missiles',
      'RADAR',
      'round_launch',
      'radar_fixes',
      `let sim_time=${clock}, radar_stamp=10;
       const local_offset=()=>({ x:0, y:3000, z:0 }), amraam_departure=()=>({ name:null, velocity:{ x:280, y:0, z:0 } }), store_position=()=>null, launch_puff=()=>{}, dress_round=()=>{};
       const radar_own=()=>({ x:0, y:3000, z:0, heading:Math.PI/2 }); // the nose east, toward him
       ${lift('filed')}
       ${lift('sighted')}
       ${lift('launch_amraam')}
       launch_amraam({}, { pos:{ x:9000, y:3000, z:600 }, velx:0, vely:0, velz:250, ...${JSON.stringify(jet)} }, 7);`
    )([{ active: false, mesh: {} }], { time: 50, tracks, silent: () => false, ...radar }, (...a: unknown[]) => handed.push(a), fixes)
    return handed[0]
  }
  it("hands a fresh AMRAAM what the radar's trackfile holds of the target, not where he is", () => {
    // painted 2 s ago at 9,500 m flying west at 250 m/s; he has since turned north
    const [, , , estimate, supported] = shoot([{ id: 7, x: 9500, y: 3000, z: 0, vx: -250, vy: 0, vz: 0, at: 48 }])
    expect(estimate).toEqual({ position: { x: 9000, y: 3000, z: 0 }, velocity: { x: -250, y: 0, z: 0 } })
    expect(supported).toBe(true)
    // the world has stepped half a second since the radar last did: the file is carried on to the world's clock
    const [, , , later] = shoot([{ id: 7, x: 9500, y: 3000, z: 0, vx: -250, vy: 0, vz: 0, at: 48 }], 10.5)
    expect((later as { position: { x: number } }).position.x).toBe(9500 - 250 * 2.5)
    const [, , , none, blind] = shoot([]) // no trackfile: a visual shot
    expect(none).toBeNull()
    expect(blind).toBe(false)
  })
  it('starts a fresh AMRAAM with its time ahead of it, whatever the pool slot held (#302)', () => {
    const pool = [{ active: false, mesh: {}, life: -3 }] // a slot a spent 9M left
    new Function(
      'missiles',
      'RADAR',
      `let sim_time=10, radar_stamp=10;
       const local_offset=()=>({ x:0, y:3000, z:0 }), amraam_departure=()=>({ name:null, velocity:{ x:280, y:0, z:0 } }), store_position=()=>null, launch_puff=()=>{}, dress_round=()=>{}, round_launch=()=>{}, radar_fixes=()=>null;
       const radar_own=()=>({ x:0, y:3000, z:0, heading:Math.PI/2 });
       ${lift('filed')}
       ${lift('sighted')}
       ${lift('launch_amraam')}
       launch_amraam({}, { pos:{ x:9000, y:3000, z:600 }, velx:0, vely:0, velz:250 }, 7);`
    )(pool, { time: 50, tracks: [], silent: () => false })
    expect(pool[0].active).toBe(true)
    expect(pool[0].life).toBe(Infinity) // its battery is its core's, read back from its first step
  })
  it('hands a round fired before a fresh lock is first fixed the jet as that fix reads him (#221)', () => {
    const [, , , first, supported] = shoot([], 10, { stt: 7 }) // locked this frame: no trackfile until the radar steps
    expect(first).toEqual({ position: { x: 9000, y: 3000, z: 600 }, velocity: { x: 0, y: 0, z: 250 } })
    expect(supported).toBe(true)
    expect(shoot([], 10, { stt: 7, silent: () => true })[3]).toBeNull() // a silent radar fixes nothing
    expect(shoot([], 10, { stt: 8 })[3]).toBeNull() // a lock on another jet
    expect(shoot([], 10, { stt: null })[3]).toBeNull() // no lock
    expect(shoot([], 10, { stt: 7 }, { jamming: true })[3]).toBeNull() // his jammer, beyond burn-through, starves the fix
    expect(shoot([], 10, { stt: 7 }, { jamming: true, pos: { x: 5000, y: 3000, z: 600 } })[3]).not.toBeNull() // inside it, the skin echo wins
    expect(shoot([], 10, { stt: 7 }, { pos: { x: -9000, y: 3000, z: 600 } })[3]).toBeNull() // behind: off the gimbal, the step breaks the lock
    expect(shoot([], 10, { stt: 7 }, { pos: { x: 400000, y: 3000, z: 600 } })[3]).toBeNull() // past the hold range
  })
  it("flies the 9M's zone against it too, with the jet's own plume", () => {
    const z = zones()
    z.RADAR.tracks = [held]
    z.RADAR.stt = 'bandit'
    z.RADAR.time = 2
    const heat = z.heat_zone()
    expect(z.fed.heater?.position).toEqual({ x: 0, y: 6000, z: -39500 })
    expect(heat?.range).toBeCloseTo(39500, 6)
    expect(z.fed.reheat).toBe(0.5)
  })
  it("launches the 9M zone's trial round along the nose at the jet's speed, as the round is fired, not down the flight path", () => {
    const z = zones()
    z.RADAR.tracks = [held]
    z.RADAR.stt = 'bandit'
    z.RADAR.time = 2
    const alpha = 30 * Math.PI / 180 // fighting alpha: the nose 30° above a level flight path at 250 m/s
    z.ownship.fwd = { x: 0, y: Math.sin(alpha), z: -Math.cos(alpha) }
    z.heat_zone()
    const v = z.fed.shooter?.velocity
    expect(v?.x).toBeCloseTo(0, 9)
    expect(v?.y).toBeCloseTo(250 * Math.sin(alpha), 9)
    expect(v?.z).toBeCloseTo(-250 * Math.cos(alpha), 9)
  })
  it('launches both trial rounds at the jet\'s speed through the air along the nose, the wind carrying them', () => {
    const wind = { x: -30, y: 0, z: 12 }
    const z = zones(wind)
    z.RADAR.tracks = [held]
    z.RADAR.stt = 'bandit'
    z.RADAR.time = 2
    z.ownship.velx += wind.x // the jet flies its 250 m/s through air that moves
    z.ownship.velz += wind.z
    z.heat_zone()
    z.launch_zone()
    const heater = z.fed.shooter?.velocity, rail = z.fed.launcher?.velocity
    expect(heater?.x).toBeCloseTo(wind.x, 9)
    expect(heater?.z).toBeCloseTo(-250 + wind.z, 9)
    expect(rail?.x).toBeCloseTo(wind.x, 9)
    expect(rail?.z).toBeCloseTo(-280 + wind.z, 9) // the wing rail's 30 m/s on the airspeed
  })
  it("ranges the HUD on the trackfile carried on: range, and closure on the track's velocity", () => {
    const z = zones()
    z.RADAR.tracks = [held]
    z.RADAR.stt = 'bandit'
    z.RADAR.time = 2
    const r = z.ranging()
    expect(r?.range).toBeCloseTo(39500, 6)
    expect(r?.closure).toBeCloseTo(500, 6) // 250 m/s each, nose to nose
  })
  it('ranges nothing from a trackfile that has missed a scan frame: no zone, no steering dot, no range', () => {
    // An RWS search paints no trackfile, so the one a broken lock leaves is never
    // refreshed; coasted straight for its whole 8 s it lit the 9M's SHOOT across his turn.
    const cues = (age: number, lock: 'stt' | 'ls') => {
      const z = zones()
      z.RADAR.tracks = [held]
      z.RADAR[lock] = 'bandit'
      z.RADAR.time = age
      return [z.heat_zone(), z.launch_zone(), z.heat_lead(), z.track_range(), z.ranging()]
    }
    for (const lock of ['stt', 'ls'] as const) {
      expect(cues(FRAME - 0.1, lock).every((cue) => cue != null), `${lock} inside the frame`).toBe(true)
      expect(cues(FRAME + 0.1, lock), `${lock} past the frame`).toEqual([null, null, null, null, null])
    }
    expect(FRAME).toBe(2.5) // the radar's own revisit: the longest frame TWS scans
  })
  it('has no ranging from a silent radar or without a trackfile', () => {
    const z = zones()
    z.RADAR.stt = 'bandit'
    expect(z.ranging()).toBeNull()
    z.RADAR.tracks = [held]
    z.RADAR.sil = true
    expect(z.ranging()).toBeNull()
  })
  it('feeds both HUDs the radar ranging, and shows the data block only with it', () => {
    for (const name of ['draw_hud', 'ddi_hud']) {
      const body = lift(name)
      expect(body, name).toMatch(/const r=ranging\(\); if\(r\)\{ rng=r\.range; vc=r\.closure; ranged=true; \}/)
      expect(body, name).not.toMatch(/rng=wrap_distance\(ownship\.pos,dst\.pos\)/)
      expect(body, name).toContain('vc,ranged?rng:null')
    }
    expect(lift('hud_cluster')).toContain('if(aa&&boxed&&rng!=null&&!limited)')
  })
  it('has no zone without a trackfile, or once the jet is gone', () => {
    const z = zones()
    z.RADAR.ls = 'bandit'
    expect(z.launch_zone()).toBeNull()
    expect(z.heat_zone()).toBeNull()
    z.RADAR.tracks = [held]
    z.bandit.group.visible = false
    expect(z.launch_zone()).toBeNull()
    expect(z.heat_zone()).toBeNull()
  })
})

// The stick's sensor control switch (#27, NATOPS 2.8.2.2.2) and the throttle's
// TDC (#32), against the real Radar: in BVR the switch hands the TDC between the
// displays and commands ACM forward; toward the display that already has the TDC
// and the attack format it commands AACQ; in ACM it picks BST, VACQ and WACQ,
// and right returns to search.
describe('the sensor control switch and the TDC', () => {
  it('in BVR gives the TDC to the display it points at, aft to the AMPCD, and commands ACM in boresight forward', () => {
    const r = rig()
    r.set('center', '120c')
    r.sensor('left')
    expect(r.state().designator).toBe('left')
    r.sensor('aft')
    expect(r.state().designator).toBe('center')
    r.sensor('right')
    expect(r.state().designator).toBe('right')
    expect(r.RADAR.auto).toBe(false)
    r.sensor('forward')
    expect([r.RADAR.auto, r.RADAR.acm]).toEqual([true, 'bst'])
  })

  it('in ACM selects BST, VACQ and WACQ, and returns to search on the right, the TDC staying where it is', () => {
    const r = rig()
    r.RADAR.auto = true
    r.sensor('aft')
    expect(r.RADAR.acm).toBe('vacq')
    r.sensor('left')
    expect(r.RADAR.acm).toBe('wacq')
    r.sensor('forward')
    expect(r.RADAR.acm).toBe('bst')
    r.sensor('right')
    expect(r.RADAR.auto).toBe(false)
    expect(r.state().designator).toBe('right')
  })

  it('in ACM selects HACQ for VACQ while the helmet can slave the radar, and locks the jet it looks at inside its field and the gimbal (2.21.17)', () => {
    const off = (degrees: number, range: number) => ({ id: `at${degrees}`, x: range * Math.sin(degrees * Math.PI / 180), y: 0, z: -range * Math.cos(degrees * Math.PI / 180) })
    const toward = (degrees: number) => ({ x: Math.sin(degrees * Math.PI / 180), y: 0, z: -Math.cos(degrees * Math.PI / 180) })
    const r = rig([off(35, 4000), off(0, 3000), off(80, 3000)])
    r.helmet(true)
    r.RADAR.auto = true
    r.sensor('aft')
    expect(r.RADAR.acm).toBe('hacq')
    r.look(toward(35))
    r.press()
    expect(r.RADAR.stt).toBe('at35') // off the nose, where the helmet looks - not the nearer jet on the nose
    const away = rig([off(35, 4000)])
    away.helmet(true)
    away.RADAR.auto = true
    away.RADAR.acm = 'hacq'
    away.look(toward(50))
    away.press()
    expect(away.RADAR.stt).toBeNull() // 15° off the line: outside the field
    const past = rig([off(80, 3000)])
    past.helmet(true)
    past.RADAR.auto = true
    past.RADAR.acm = 'hacq'
    past.look(toward(80))
    past.press()
    expect(past.RADAR.stt).toBeNull() // past the antenna's 70° gimbal
    const bare = rig()
    bare.RADAR.auto = true
    bare.sensor('aft')
    expect(bare.RADAR.acm).toBe('vacq') // the helmet off
  })

  it('from BST takes HACQ forward, timing the press for LACQ, and to 40 nm in LACQ where HACQ stops at 10 (the DCS guide)', () => {
    const off = (degrees: number, range: number) => ({ id: `at${degrees}_${range}`, x: range * Math.sin(degrees * Math.PI / 180), y: 0, z: -range * Math.cos(degrees * Math.PI / 180) })
    const toward = (degrees: number) => ({ x: Math.sin(degrees * Math.PI / 180), y: 0, z: -Math.cos(degrees * Math.PI / 180) })
    const r = rig([off(20, 30000)])
    r.helmet(true)
    r.RADAR.auto = true
    r.clock(5)
    r.sensor('forward')
    expect([r.RADAR.acm, r.castle()]).toEqual(['hacq', 5])
    r.look(toward(20))
    r.press()
    expect(r.RADAR.stt).toBeNull() // 16 nm: past HACQ's 10
    r.RADAR.acm = 'lacq'
    r.press()
    expect(r.RADAR.stt).toBe('at20_30000')
    const back = rig()
    back.helmet(true)
    back.RADAR.auto = true
    back.RADAR.acm = 'hacq'
    back.sensor('forward')
    expect([back.RADAR.acm, back.castle()]).toEqual(['bst', null]) // forward again: BST
    const bare = rig()
    bare.RADAR.auto = true
    bare.sensor('forward')
    expect(bare.RADAR.acm).toBe('bst') // no helmet: forward stays BST
    const near = rig([off(20, 4000), off(23, 4000)])
    near.helmet(true)
    near.RADAR.auto = true
    near.RADAR.acm = 'hacq'
    near.look(toward(23))
    near.press()
    expect(near.RADAR.stt).toBe('at23_4000')
    near.undesignate()
    near.look(toward(25.6))
    near.press()
    expect(near.RADAR.stt).toBeNull() // 2.6° off the line: outside the reticle's 2.5°
  })

  it('in NAV forward gives the TDC to the HMD with the helmet working, which the attack format then gives up; a display assigned takes it back (2.21.14.1)', () => {
    const r = rig()
    r.set('right', 'nav')
    r.sensor('forward')
    expect(r.priority()).toBe(false) // the helmet off
    r.helmet(true)
    r.sensor('forward')
    expect([r.priority(), r.state().designator]).toEqual([true, 'right'])
    const before = r.cursor.azimuth
    r.slew(1, 0, 1)
    expect(r.cursor.azimuth).toBe(before) // the TDC is the helmet's
    r.sensor('left')
    expect([r.priority(), r.state().designator]).toEqual([false, 'left'])
  })

  it('steps the ACM legend BST, HACQ, WACQ while the helmet can slave the radar', () => {
    const r = rig()
    r.helmet(true)
    const seen: string[] = []
    for (let k = 0; k < 4; k++) {
      r.acm()
      seen.push(r.RADAR.auto ? r.RADAR.acm : 'search')
    }
    expect(seen).toEqual(['bst', 'hacq', 'wacq', 'search'])
  })

  it('in NAV only assigns the TDC: no ACM forward, no AACQ', () => {
    const r = rig()
    r.set('right', 'nav')
    r.RADAR.mode = 'tws'
    r.RADAR.tracks = [track('bandit', 8000)]
    r.sensor('forward')
    expect(r.RADAR.auto).toBe(false)
    r.sensor('right')
    expect(r.RADAR.stt).toBeNull()
  })

  it('commands AACQ toward the display that has the TDC and the attack format: the target under the cursor, else the nearest', () => {
    const under = rig()
    under.RADAR.mode = 'tws'
    under.RADAR.tracks = [track('near', 8000), track('far', 20000)]
    under.cursor.azimuth = 0
    under.cursor.range = 20000
    under.clock(4)
    under.sensor('right')
    expect([under.RADAR.stt, under.RADAR.ls]).toEqual(['far', 'far'])
    expect(under.events()).toEqual(['4.0|acquire|aacq'])
    const nearest = rig()
    nearest.RADAR.mode = 'tws'
    nearest.RADAR.tracks = [track('far', 20000), track('near', 8000)]
    nearest.cursor.azimuth = 0.4
    nearest.cursor.range = 60000
    nearest.sensor('right')
    expect(nearest.RADAR.stt).toBe('near')
  })

  it('gives AACQ nothing to do away from the attack format, or silent', () => {
    const away = rig()
    away.RADAR.mode = 'tws'
    away.RADAR.tracks = [track('bandit', 8000)]
    away.show('right', 'fuel')
    away.sensor('right')
    expect(away.RADAR.stt).toBeNull()
    const silent = rig()
    silent.RADAR.mode = 'tws'
    silent.RADAR.tracks = [track('bandit', 8000)]
    silent.RADAR.sil = true
    silent.sensor('right')
    expect(silent.RADAR.stt).toBeNull()
  })

  it('acquires in WACQ 30° either side of the nose and 10° about the horizon, to 10 nm', () => {
    const at = (bearing: number, elevation: number, range: number) => {
      const b = bearing * Math.PI / 180, e = elevation * Math.PI / 180
      return { id: 'bandit', x: Math.sin(b) * Math.cos(e) * range, y: Math.sin(e) * range, z: -Math.cos(b) * Math.cos(e) * range }
    }
    const locks = (bearing: number, elevation: number, range = 9000) => {
      const r = rig([at(bearing, elevation, range)])
      r.RADAR.mode = 'rws'
      r.RADAR.auto = true
      r.RADAR.acm = 'wacq'
      r.press()
      return r.RADAR.stt
    }
    expect(locks(20, 0)).toBe('bandit')
    expect(locks(-28, 8)).toBe('bandit')
    expect(locks(35, 0)).toBeNull()
    expect(locks(0, 12)).toBeNull()
    expect(locks(0, 0, 19000)).toBeNull()
  })

  it('steps the ACM legend BST, VACQ, WACQ and back to search', () => {
    const r = rig()
    const seen: string[] = []
    for (let i = 0; i < 4; i++) { r.acm(); seen.push(r.RADAR.auto ? r.RADAR.acm : 'off') }
    expect(seen).toEqual(['bst', 'vacq', 'wacq', 'off'])
  })

  it('slews the cursor with the TDC on the attack format, a full deflection crossing the scan in two seconds, and nothing elsewhere', () => {
    const r = rig()
    const half = r.RADAR.half(), scale = r.RADAR.scale * 1852
    r.cursor.azimuth = 0
    r.cursor.range = scale / 4
    r.slew(1, 0, 0.5)
    expect(r.cursor.azimuth).toBeCloseTo(half / 2)
    r.slew(0, 1, 1)
    expect(r.cursor.range).toBeCloseTo(scale * 3 / 4)
    r.slew(1, 1, 10)
    expect([r.cursor.azimuth, r.cursor.range]).toEqual([half, scale]) // held at the format's edges
    r.set('left', '120c')
    r.slew(-1, -1, 1)
    expect([r.cursor.azimuth, r.cursor.range]).toEqual([half, scale])
  })

  it('designates under the cursor when the TDC is pressed on the attack format', () => {
    const r = rig()
    r.RADAR.mode = 'tws'
    r.RADAR.tracks = [track('bandit', 9000)]
    r.cursor.azimuth = 0
    r.cursor.range = 9000
    r.tdc()
    expect(r.RADAR.ls).toBe('bandit')
    r.set('left', '120c')
    r.tdc()
    expect(r.RADAR.stt).toBeNull() // the TDC on the stores page: nothing to designate
  })

  it('works the square identification grid\'s cursor when the TDC is on that display, and leaves it alone otherwise', () => {
    const r = rig()
    r.set('left', 'nav'); r.show('left', 'sms')
    const calls = r.grid(false)
    r.tdc(); r.slew(1, -1, 0.25)
    expect(calls).toEqual([])
    r.grid(true)
    r.tdc(); r.slew(1, -1, 0.25); r.slew(0, 0, 0.25)
    expect(calls).toEqual(['designate', [1, -1, 0.25]]) // a centred TDC slews nothing
  })

  it('takes the antenna back from a wheel bound on the stick when the keys or the EL bezel step it', () => {
    const r = rig()
    r.levers.antenna = { armed: true, rest: 0.5 }
    r.rdrPress(11)
    expect(r.levers.antenna.armed).toBe(false)
    expect(r.RADAR.elevation).toBeCloseTo(5 * Math.PI / 180)
  })
})

// A replay runs no radar: the pilot's recorded picture (Radar, and the Lock and
// Target ids, in hex as the recorder writes them) is put back each step, so
// the HUD boxes the jet he boxed and ranges it as his radar did.
describe('the HUD box in a replay: the recorded lock and target', () => {
  type Jet = { group: { visible: boolean }; pos: THREE.Vector3; velx: number; vely: number; velz: number; reheat: number }
  function replay() {
    return new Function(
      'Radar',
      'THREE',
      'Rwr',
      'rwr_read',
      'countermeasures',
      'rwr_arrived',
      'rwr_band',
      `const RADAR=new Radar(), RADAR_FRAME=${FRAME}, RADAR_BARS=${JSON.stringify(BARS)}, D2R=Math.PI/180, RWR=new Rwr();
       const suite=countermeasures.fresh(true), tones={ paints:0, alarm:0 };
       const rwr_level=()=>1, audio_rwr_paint=()=>{ tones.paints++; }, audio_rwr=(alarm)=>{ tones.alarm=alarm; };
       const buses={ ac:true }, fed=()=>true, ASPJ_TEST=2, sim_time=100;
       let playback_radiating=null, playback_dispensing=false, playback_symbols=[], playback_alarm=null;
       ${lift('rwr_alarm')}
       const MULTIPLAYER=false, has_enemy=false, net=null, playback={};
       const bandit={ group:{ visible:false } };
       const jet=(x)=>({ group:{ visible:true }, pos:new THREE.Vector3(x,3000,0), velx:-200, vely:0, velz:0, reheat:0 });
       const remotes=new Map([[2,jet(1500)],[15,jet(6000)]]);
       let designated=-1;
       ${lift('hud_target')}
       ${lift('radar_target')}
       ${lift('playback_sensor')}
       ${lift('jammer_loud')}
       ${lift('jammer_lamps')}
       ${lift('dispenser_lit')}
       return { RADAR, RWR, suite, tones, remotes, hud_target, radar_target, jammer_loud, jammer_lamps, dispenser_lit, step:(properties)=>playback_sensor(properties&&{ properties }) };`
    )(Radar, THREE, Rwr, rwr_read, countermeasures, arrived, band) as {
      RADAR: Radar
      RWR: Rwr
      suite: countermeasures.Suite
      tones: { paints: number; alarm: number }
      remotes: Map<number, Jet>
      hud_target(): Jet | null
      radar_target(track: number): { position: { x: number }; velocity: { x: number } } | null
      jammer_loud(): boolean
      jammer_lamps(): { transmit: boolean; receive: boolean }
      dispenser_lit(): boolean
      step(properties: Record<string, string> | null): void
    }
  }

  it('boxes and ranges the jet his radar held locked', () => {
    const r = replay()
    r.step({ Radar: 'stt', Lock: '2', Target: '2' })
    expect(r.hud_target()).toBe(r.remotes.get(2))
    expect(r.RADAR.stt).toBe(2)
    expect(r.radar_target(2)?.position.x).toBe(1500) // a trackfile where the recording has him
    expect(r.radar_target(2)?.velocity.x).toBe(-200)
  })

  it('reads the ids as the recorder writes them, in hex', () => {
    const r = replay()
    r.step({ Radar: 'stt', Lock: 'f', Target: 'f' })
    expect(r.hud_target()).toBe(r.remotes.get(15))
    expect(r.radar_target(15)?.position.x).toBe(6000)
  })

  it("holds a box without a lock as the radar's L&S, and a silent radar's as visual only", () => {
    const r = replay()
    r.step({ Radar: 'tws', Target: '2' })
    expect([r.RADAR.stt, r.RADAR.ls, r.RADAR.mode]).toEqual([null, 2, 'tws'])
    expect(r.hud_target()).toBe(r.remotes.get(2))
    expect(r.radar_target(2)).not.toBeNull()
    r.step({ Radar: 'sil', Target: '2' })
    expect(r.RADAR.silent()).toBe(true)
    expect(r.hud_target()).toBe(r.remotes.get(2)) // boxed by eye
    expect(r.radar_target(2)).toBeNull() // and nothing to range it with
  })

  it('boxes nothing he had not boxed, nothing gone, and nothing once the lock is recorded broken', () => {
    const r = replay()
    r.step({ Radar: 'rws' })
    expect(r.hud_target()).toBeNull()
    r.step({ Radar: 'stt', Lock: '2', Target: '2' })
    r.remotes.get(2)!.group.visible = false
    r.step({ Radar: 'stt', Lock: '2', Target: '2' })
    expect(r.hud_target()).toBeNull()
    expect(r.RADAR.stt).toBeNull()
    r.remotes.get(2)!.group.visible = true
    r.step({ Radar: 'stt', Lock: '2', Target: '2' })
    r.step({ Radar: 'rws' }) // the lock dropped
    expect([r.RADAR.stt, r.RADAR.tracks.length, r.hud_target()]).toEqual([null, 0, null])
    r.step(null) // no jet of his at this moment
    expect(r.hud_target()).toBeNull()
  })

  // The jammer, the RWR and the scan come back as the flight had them: the
  // HUD's XMIT and JAM ARM, the RWR's symbols, lamps and tones, and the RDR
  // page's antenna and bars are drawn from what was recorded.
  it('puts the ECM knob and whether the jammer radiated back, older recordings reading 1 and 0', () => {
    const r = replay()
    r.step({ Radar: 'rws', Jammer: 'transmit', Radiating: '1' })
    expect([r.suite.jammer, r.jammer_loud()]).toEqual(['transmit', true])
    r.step({ Radar: 'rws', Jammer: 'transmit' }) // armed, nothing painting him
    expect([r.suite.jammer, r.jammer_loud()]).toEqual(['transmit', false])
    r.step({ Radar: 'rws', Jammer: 'standby' })
    expect(r.suite.jammer).toBe('standby')
    r.step({ Radar: 'rws', Jammer: '0' })
    expect(r.suite.jammer).toBe('receive')
    r.step({ Radar: 'rws', Jammer: '1' })
    expect(r.suite.jammer).toBe('transmit')
  })

  it('lights XMIT and REC as the recording says the set radiated, whatever the rebuilt threat picture says (#221)', () => {
    const r = replay()
    r.step({ Radar: 'rws', Jammer: 'transmit', Radiating: '0', Rwr: '90l' }) // a lock on him, and the set silent: in its hold, or the lock seen too late
    expect([r.jammer_lamps().transmit, r.jammer_lamps().receive]).toEqual([false, true])
    r.step({ Radar: 'rws', Jammer: 'transmit', Radiating: '1', Rwr: '' }) // radiating through the hold after the lock went
    expect([r.jammer_lamps().transmit, r.jammer_lamps().receive]).toEqual([true, false])
    r.step({ Radar: 'rws', Jammer: 'standby', Radiating: '0' })
    expect([r.jammer_lamps().transmit, r.jammer_lamps().receive]).toEqual([false, false])
    r.step({ Radar: 'rws', Jammer: '1', RwrLock: '1', RwrMissile: '0' }) // a recording from before the radiation was recorded: the threat picture decides
    expect([r.jammer_loud(), r.jammer_lamps().transmit]).toEqual([true, true])
  })

  it('puts the DISPENSER switch and the DISP light back, leaving the switch alone on an older recording', () => {
    const r = replay()
    r.suite.dispenser = 'off' // the replaying client's own
    r.step({ Radar: 'rws', Dispenser: 'bypass', Dispensing: '0' })
    expect([r.suite.dispenser, r.dispenser_lit()]).toEqual(['bypass', false])
    r.step({ Radar: 'rws', Dispenser: 'on', Dispensing: '1' }) // a programme running
    expect([r.suite.dispenser, r.dispenser_lit()]).toEqual(['on', true])
    r.step({ Radar: 'rws', Dispenser: 'on', Dispensing: '0' })
    expect(r.dispenser_lit()).toBe(false)
    r.suite.dispenser = 'off'
    r.step({ Radar: 'rws' }) // a recording from before the switch was recorded
    expect([r.suite.dispenser, r.dispenser_lit()]).toEqual(['off', false])
  })

  it('draws the RWR contacts recorded, aged as they were, and sounds a new one', () => {
    const r = replay()
    r.step({ Radar: 'rws', Rwr: '90l;180@3;270m' })
    expect(r.RWR.contacts.map((c) => [Math.round((c.bearing * 180) / Math.PI), c.locked, !!c.missile, r.RWR.time - c.at]))
      .toEqual([[90, true, false, 0], [180, false, false, 3], [270, false, true, 0]])
    expect([r.RWR.locked(), r.RWR.warned(), r.tones.alarm, r.tones.paints]).toEqual([true, true, 1, 1]) // a recording from before the engagement flag: the lock's slow warble
    r.step({ Radar: 'rws', Rwr: '92l;180@3;270m' }) // the same three: no new paint
    expect(r.tones.paints).toBe(1)
    r.step({ Radar: 'rws', RwrLock: '0', RwrMissile: '0', Rwr: '' }) // the contacts gone
    expect([r.RWR.contacts.length, r.RWR.locked(), r.tones.alarm]).toEqual([0, false, 0])
  })
  it("keys a match's seeker by its round, so one round keeps one symbol and one tone as it closes (#253)", () => {
    expect(source).toMatch(/seekers\.push\(\{ id:"m"\+d\.number, x:at\.x, z:at\.z \}\)/)
    const rwr = new Rwr()
    const own = { x: 0, z: 0 }
    let fresh = 0
    for (let reach = 18000; reach > 2000; reach -= 250) fresh += rwr.step(0.1, own, [], () => 0, [{ id: 'm' + 9, x: 0, z: -reach }]).fresh
    expect([fresh, rwr.contacts.length]).toEqual([1, 1])
  })
  it('sounds the short tone for a symbol moved between the search and lock bands, as the live set does (#221)', () => {
    const r = replay()
    r.step({ Radar: 'rws', Rwr: '90' })
    expect(r.tones.paints).toBe(1)
    r.step({ Radar: 'rws', Rwr: '91l' }) // the same radar, now locked on
    expect(r.tones.paints).toBe(2)
    r.step({ Radar: 'rws', Rwr: '92' }) // and back to search
    expect(r.tones.paints).toBe(3)
    r.step({ Radar: 'rws', Rwr: '93' })
    expect(r.tones.paints).toBe(3)
    r.step({ Radar: 'rws', Rwr: '200' }) // one search radar gone and another heard in the same step: the count holds, the symbol is new
    expect(r.tones.paints).toBe(4)
  })
  it('draws and sounds a recorded engagement (#241): the contact flagged, the fast warble', () => {
    const r = replay()
    r.step({ Radar: 'rws', Rwr: '90le;270lme' })
    expect(r.RWR.contacts.map((c) => !!c.engaged)).toEqual([true, true])
    expect(r.tones.alarm).toBe(2)
    r.step({ Radar: 'rws', Rwr: '90l' }) // he stopped guiding: the lock alone
    expect(r.tones.alarm).toBe(1)
  })

  it('sounds a recording without contacts by its bare lock warning, with no symbol to draw', () => {
    const r = replay()
    r.step({ Radar: 'rws', RwrLock: '1', RwrMissile: '0' })
    expect([r.RWR.contacts.length, r.tones.alarm]).toEqual([0, 1])
    r.step({ Radar: 'rws', RwrLock: '1', RwrMissile: '1', RwrEngaged: '1' })
    expect(r.tones.alarm).toBe(2)
    r.step({ Radar: 'rws', RwrLock: '0', RwrMissile: '0' })
    expect(r.tones.alarm).toBe(0)
  })

  it('points the antenna and sets the bars as they were', () => {
    const r = replay()
    r.step({ Radar: 'rws', Antenna: '-10', Bars: '4' })
    expect(r.RADAR.elevation).toBeCloseTo((-10 * Math.PI) / 180)
    expect(r.RADAR.centre.elevation).toBeCloseTo((-10 * Math.PI) / 180)
    expect(r.RADAR.count()).toBe(4)
  })

  it('is put back once every jet of the step is placed', () => {
    const step = lift('playback_step')
    expect(step).toMatch(/seen\.add\(pose\.id\); playback_jet\(pose,dt\); \}[\s\S]*\n\tplayback_sensor\(own\);/)
  })
})
