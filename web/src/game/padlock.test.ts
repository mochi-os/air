// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import * as THREE from 'three'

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
    let padlocked=false, look_home=false, head_az=0, head_el=0, crash_t=0, target={ pos:new THREE.Vector3(1000,0,-1000) }, sim_time=5, view_events=[];
    const look_target=()=>target, notice=(m)=>notices.push(m), translate=(m)=>m;
    ${lift('view_note')}
    ${lift('latch')}
    ${lift('look_press')}
    const frame=(dt)=>{ ${block} };
    const frames=(n)=>{ for(let i=0;i<n;i++) frame(1/60); };
    ${body}`)(THREE) as T
}
// fireball runs a body against the padlock with the real look_target and crash_ownship: a single-player
// joust in the HUD view, the bandit 45° left, and the jet about to be destroyed.
function fireball<T>(body: string): T {
  return new Function('THREE', `const cfg={ view:"hud", callsign:"" }, PIT_REST=0, _look_d=new THREE.Vector3(), notices=[];
    const ownship={ pos:new THREE.Vector3(), fwd:new THREE.Vector3(1,0,0), up:new THREE.Vector3(0,1,0), right:new THREE.Vector3(0,0,1), group:{ visible:true }, speed:200, fate:undefined };
    const bandit={ pos:new THREE.Vector3(1000,0,-1000), group:{ visible:true } }, remotes=new Map(), net=null;
    let padlocked=false, look_home=false, head_az=0, head_el=0, crash_t=0, own_written=true, own_killer="", own_deaths=0, has_enemy=true, MULTIPLAYER=false, sim_time=5, view_events=[];
    const notice=(m)=>notices.push(m), translate=(m)=>m, feed=()=>{}, explosion_at=()=>{};
    const missiles=[], own_aloft=0, burning_stores=()=>[], audio_remote_drop=()=>{}, DEV_MODE=false; let mission_done=false;   // nothing of the pilot's left flying: the bandit stands down at the crash (joust_pending)
    ${lift('lethal')}
    ${lift('joust_pending')}
    ${lift('stand_down')}
    ${lift('bandit_pending')}
    ${lift('view_note')}
    ${lift('latch')}
    ${lift('look_press')}
    ${lift('look_target')}
    ${lift('lost')}
    ${lift('crash_ownship').replace(/ as any/g, '')}
    const frame=(dt)=>{ ${block} };
    const frames=(n)=>{ for(let i=0;i<n;i++) frame(1/60); };
    ${body}`)(THREE) as T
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
