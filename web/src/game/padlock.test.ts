// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import * as THREE from 'three'
import { recent, told } from './fate'

// The look-at-target key (#243): a press latches the padlock and the head
// follows the target; the next press, a manual look, a view reset, losing the
// target or leaving the first-person views releases it and the head eases
// home. engine.ts cannot be imported (WebGL at module scope), so look_press and
// update_camera's padlock block are lifted as text and run with stand-ins.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = ((at: number) => (at >= 0 ? at : source.search(new RegExp(`\\n(?:const|let) ${name}=`)) + 1))(source.indexOf(`function ${name}(`)) // a function, or a scratch record declared on a line of its own
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  if (!end) return rest
  const cut = end.index + 1
  return rest.startsWith('\n}', cut) ? rest.slice(0, cut + 2) : rest.slice(0, cut) // a closing brace on its own line is the function's
}
const from = source.indexOf('\t// Padlock (#243)'), to = source.indexOf('\tif(cfg.view!=="chase" || map_on){   // HELD zoom keys')
if (from < 0 || to < from) throw new Error('the padlock block not found in update_camera')
const block = source.slice(from, to)
// pit runs a body against the padlock, in the HUD view with the target 45° left of the nose
function pit<T>(body: string): T {
  return new Function('THREE', `const cfg={ view:"hud" }, PIT_REST=0, _look_d=new THREE.Vector3(), notices=[];
    const ownship={ pos:new THREE.Vector3(), fwd:new THREE.Vector3(1,0,0), up:new THREE.Vector3(0,1,0), right:new THREE.Vector3(0,0,1) };
    let padlocked=false, look_home=false, head_az=0, head_el=0, gaze=1, crash_t=0, target={ pos:new THREE.Vector3(1000,0,-1000) }, landing=null, sim_time=5, view_events=[];
    const look_target=()=>target, look_landing=()=>landing, notice=(m)=>notices.push(m), translate=(m)=>m;
    ${lift('view_note')}
    ${lift('latch')}
    ${lift('look_deck')}
    ${lift('look_acquire')}
    ${lift('look_watched')}
    ${lift('look_press')}
    const frame=(dt)=>{ ${block} };
    const frames=(n)=>{ for(let i=0;i<n;i++) frame(1/60); };
    ${body}`)(THREE) as T
}
// fireball runs a body against the padlock with the real look_target and crash_ownship: a single-player
// joust in the HUD view, the bandit 45° left, and the jet about to be destroyed.
function fireball<T>(body: string): T {
  return new Function('THREE', 'told', 'recent', `const cfg={ view:"hud", callsign:"" }, own_damaged=-1, BANDIT="Bandit", PIT_REST=0, _look_d=new THREE.Vector3(), notices=[];
    const ownship={ pos:new THREE.Vector3(), fwd:new THREE.Vector3(1,0,0), up:new THREE.Vector3(0,1,0), right:new THREE.Vector3(0,0,1), group:{ visible:true }, speed:200, fate:undefined };
    const bandit={ pos:new THREE.Vector3(1000,0,-1000), group:{ visible:true } }, remotes=new Map(), net=null;
    let padlocked=false, look_home=false, head_az=0, head_el=0, gaze=1, crash_t=0, own_written=true, own_killer="", own_deaths=0, own_wreck=0, has_enemy=true, MULTIPLAYER=false, sim_time=5, view_events=[];
    const notice=(m)=>notices.push(m), translate=(m)=>m, feed=()=>{}, explosion_at=()=>{}, look_landing=()=>null;
    const missiles=[], own_aloft=0, burning_stores=()=>[], audio_remote_drop=()=>{}, DEV_MODE=false; let mission_done=false;   // nothing of the pilot's left flying: the bandit stands down at the crash (joust_pending)
    ${lift('lethal')}
    ${lift('joust_pending')}
    ${lift('stand_down')}
    ${lift('bandit_pending')}
    ${lift('view_note')}
    ${lift('latch')}
    ${lift('look_deck')}
    ${lift('look_acquire')}
    ${lift('look_watched')}
    ${lift('look_press')}
    ${lift('look_target')}
    ${lift('lost')}
    ${lift('crash_ownship').replace(/ as any/g, '')}
    const frame=(dt)=>{ ${block} };
    const frames=(n)=>{ for(let i=0;i<n;i++) frame(1/60); };
    ${body}`)(THREE, told, recent) as T
}

describe('the look-at-target key', () => {
  it('latches the padlock on a press, and the head follows the target with the key up', () => {
    const s = pit<{ latched: boolean; left: number; right: number; notices: string[] }>('look_press(); const latched=padlocked; frames(120); const left=head_az; target.pos.set(1000,0,1000); frames(120); return { latched, left, right:head_az, notices };')
    expect(s.latched).toBe(true)
    expect(s.left).toBeCloseTo(Math.PI / 4, 3)
    expect(s.right).toBeCloseTo(-Math.PI / 4, 3)
    expect(s.notices).toEqual([])
  })
  it('releases on the next press, and the head eases home', () => {
    expect(pit<unknown[]>('look_press(); frames(120); look_press(); const released=!padlocked; frames(120); return [released, head_az, head_el, look_home];')).toEqual([true, 0, 0, false])
  })
  // The cockpit view's eyes glance below the head (pit_glance); the padlock holds them on its point with the
  // head, so the glance eases away while it is latched and back as the head eases home.
  it('takes the eyes onto its point with the head while latched, and gives the glance back on release', () => {
    expect(pit<number[]>('const r=[gaze]; look_press(); frames(5); r.push(gaze); frames(60); r.push(gaze); look_press(); frames(60); r.push(gaze); return r.map((g)=>Math.round(g*1000)/1000);'))
      .toEqual([1, 0.472, 0, 1]) // 0.11 s to ease: half gone in 5 frames, all of it in a second, and back
  })
  it('latches nothing without a target, and says so', () => {
    expect(pit('target=null; look_press(); frames(10); return { padlocked, notices, az:head_az };')).toEqual({ padlocked: false, notices: ['NO TARGET'], az: 0 })
  })
  it('does nothing outside the first-person views', () => {
    expect(pit('cfg.view="chase"; look_press(); return { padlocked, notices };')).toEqual({ padlocked: false, notices: [] })
  })
  it('lets go when the target is lost, says so, and eases home', () => {
    expect(pit('look_press(); frames(60); target=null; frames(1); const released=!padlocked; frames(180); return { released, notices, az:head_az };')).toEqual({ released: true, notices: ['NO TARGET'], az: 0 })
  })
  it('lets go quietly when the view leaves the first-person views', () => {
    expect(pit('look_press(); frames(60); cfg.view="chase"; frames(1); return { padlocked, notices, home:look_home };')).toEqual({ padlocked: false, notices: [], home: true })
  })
  it('lets go quietly when the jet is destroyed: the bandit stands down, and no NO TARGET follows', () => {
    const s = fireball<{ latched: boolean; padlocked: boolean; enemy: boolean; notices: string[]; az: number }>(
      'look_press(); frames(60); const latched=padlocked; crash_ownship("missile","Bandit"); frames(180); return { latched, padlocked, enemy:has_enemy, notices, az:head_az };')
    expect(s.latched).toBe(true)
    expect(s.enemy).toBe(false)
    expect(s.padlocked).toBe(false)
    expect(s.notices).toEqual([])
    expect(s.az).toBeCloseTo(Math.PI / 4, 3) // the head holds where it was looking; nothing eases it home over the fireball
  })
  it('ignores the look key over the fireball: no latch, no NO TARGET', () => {
    expect(fireball('crash_ownship("missile","Bandit"); look_press(); frames(10); return { padlocked, notices };')).toEqual({ padlocked: false, notices: [] })
  })
  it('is recorded on and off, with what did it (#70)', () => {
    expect(pit('look_press("key"); frames(60); target=null; frames(1); return view_events;')).toEqual(['5.0|padlock|on|key', '5.0|padlock|off|auto'])
    expect(pit('look_press("stick"); look_press("key"); return view_events;')).toEqual(['5.0|padlock|on|stick', '5.0|padlock|off|key'])
    expect(fireball('look_press("key"); frames(60); crash_ownship("missile","Bandit"); return view_events;')).toEqual(['5.0|padlock|on|key', '5.0|padlock|off|auto'])
  })
  it('landing, latches on where the jet will land in place of the target, and follows it', () => {
    const s = pit<{ deck: boolean; az: number; notices: string[] }>('landing={ pos:new THREE.Vector3(1000,0,1000) }; look_press(); frames(120); return { deck:look_deck, az:head_az, notices };')
    expect(s.deck).toBe(true)
    expect(s.az).toBeCloseTo(-Math.PI / 4, 3) // the landing point 45° right, not the target 45° left
    expect(s.notices).toEqual([])
    expect(pit('target=null; landing={ pos:new THREE.Vector3(1000,0,1000) }; look_press(); return { padlocked, notices };')).toEqual({ padlocked: true, notices: [] })
  })
  it('lets go of the landing point quietly once the jet is no longer landing, and does not move on to the target', () => {
    const s = pit<{ padlocked: boolean; notices: string[]; az: number }>('landing={ pos:new THREE.Vector3(1000,0,1000) }; look_press(); frames(60); landing=null; frames(180); return { padlocked, notices, az:head_az };')
    expect(s).toEqual({ padlocked: false, notices: [], az: 0 })
  })
  it('keeps a target latched before the jet was landing', () => {
    const s = pit<{ deck: boolean; az: number }>('look_press(); frames(60); landing={ pos:new THREE.Vector3(1000,0,1000) }; frames(120); return { deck:look_deck, az:head_az };')
    expect(s.deck).toBe(false)
    expect(s.az).toBeCloseTo(Math.PI / 4, 3)
  })
  it('takes the landing point up again after a glance head-down', () => {
    expect(lift('peek_release')).toContain('if(p.padlocked&&crash_t<=0&&look_acquire()) latch(true,source);')
  })
  it('is worked by the key press, which a stick button replays and a replay still answers', () => {
    expect(source).toContain('if(ch===key_of("look.target")) look_press(source);')
    expect(lift('watching')).toContain('"look.target"')
    expect(source).not.toContain('keys.has(key_of("look.target"))') // no hold is read
  })
  it('is released by a manual look, a mouse drag, a view reset and a respawn', () => {
    expect(source).toMatch(/if\(daz\|\|del\)\{[^\n]*look_home=false; latch\(false,"look"\); \}/)
    expect(source).toContain('if(head_drag){ if(press_moved>=6) latch(false,"mouse");') // a click on a switch is not a drag
    expect(lift('view_reset')).toContain('latch(false,source);')
    expect(lift('reset_ownship')).toContain('designated=-1; latch(false,"auto");')
    expect(source).toContain('net_waiting=false; latch(false,"auto");') // a match's respawn
  })
})

// look_landing, the real one, against a carrier and a field: the carrier's touchdown 1 km east, landed westward,
// the field's aim point (PAPI_AT past its takeoff spot, the way its runway in use rolls) 3 km north, landed northward;
// the chart moved by shift from the frame flown (runway_aim carries the field into it).
describe('where the look-at-target key looks landing', () => {
  function look(body: string): unknown {
    return new Function('THREE', `const PAPI_AT=320, TAKEOFF_AT=55, theatre={ charted:null }; let shift=0;
      const earth_point=(r,p)=>({ x:p.x+shift, y:p.y, z:p.z }), earth_vector=(r,v)=>({ x:v.x, y:v.y, z:v.z });
      const ownship={ pos:new THREE.Vector3(0,300,0), fwd:new THREE.Vector3(1,0,0), gearTarget:0, grounded:false, launching:false, trapped:false };
      let carrier_ols={ tdx:1000, tdz:0, dy:20, apx:1, apz:0 };
      const airports=[{ start:{ x:0, z:-3000+265 }, dir:{ x:0, z:-1 }, sy:12.2 }];
      ${lift('on_ground')}
      ${lift('handle_down')}
      ${lift('landing_configured')}
      ${lift('runway_aim')}
      ${lift('_look_landing')}
      ${lift('look_weigh')}
      ${lift('look_landing')}
      const at=()=>{ const t=look_landing(); return t?[t.pos.x, t.pos.y, t.pos.z]:null; };
      ${body}`)(THREE)
  }
  it('watches the one the jet is lined up on, however far, on its surface', () => {
    expect(look('ownship.fwd.set(0,0,-1); return at();')).toEqual([0, 10, -3000]) // on the field's final, the ship nearer
    expect(look('ownship.pos.set(3000,300,0); ownship.fwd.set(-1,0,0); return at();')).toEqual([1000, 20, 0]) // in the ship's groove
  })
  it('watches the nearer when lined up on neither', () => {
    expect(look('return at();')).toEqual([1000, 20, 0])
    expect(look('ownship.pos.set(0,300,-2500); return at();')).toEqual([0, 10, -3000])
    expect(look('carrier_ols=null; return at();')).toEqual([0, 10, -3000])
  })
  it('finds the field in the frame flown, wherever the frame has moved off the chart', () => {
    expect(look('carrier_ols=null; shift=500; return at();')).toEqual([500, 10, -3000])
  })
  it('is nothing with the gear handle up, on the wheels or trapped', () => {
    expect(look('ownship.gearTarget=1; return at();')).toBeNull()
    expect(look('ownship.grounded=true; return at();')).toBeNull()
    expect(look('ownship.trapped=true; return at();')).toBeNull()
  })
})
