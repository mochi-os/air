// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { demise } from './fate'

// The server's kill event names its cause when there is one worth naming: a
// midair carries cause "midair" and the other jet's slot, and credits nobody.
// The client's handler turns that into the fate the banner and the feed
// read. engine.ts cannot be imported (WebGL at module scope), so the kill case
// is read out of the event switch and run with stand-ins.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const block = /\n\tcase "kill": \{[\s\S]*?\n\t\tbreak; \}/.exec(source)?.[0] ?? ''

interface Call {
  kind: string
  fate: string
  name: string
  victim?: string
  wreck?: number
}

// Runs the kill case for the event, as the client in slot `me`, with the
// names known; returns the crash and feed calls it made.
function kill(event: Record<string, unknown>, me: number, names: Record<number, string>): Call[] {
  if (!block) throw new Error('kill case not found in engine.ts')
  const run = new Function('e', 'slot', 'net', `const calls=[]; let own_deaths=0, own_kills=0, eject_flag=false;
    const remotes=new Map(), fallen=new Map(), explosion_at=()=>{}, notice=()=>{}, translate=(t)=>t;
    const crash_ownship=(fate,name,intact,wreck)=>calls.push({kind:'crash',fate,name,...(wreck?{wreck}:{})});
    const feed=(fate,name,victim)=>calls.push({kind:'feed',fate,name,victim});
    switch("kill"){ ${block} }
    return calls;`) as (e: Record<string, unknown>, slot: number, net: unknown) => Call[]
  return run(event, Number(event.slot), { slot: me, names: new Map(Object.entries(names).map(([k, v]) => [Number(k), v])) })
}

const names = { 0: 'Alpha', 1: 'Bravo', 2: 'Charlie' }

describe('the kill event on the client', () => {
  it('reads a midair as a collision with the other jet, credited to nobody', () => {
    const calls = kill({ kind: 'kill', slot: 0, by: -1, cause: 'midair', other: 1 }, 0, names)
    expect(calls).toEqual([
      { kind: 'crash', fate: 'midair', name: 'Bravo' },
      { kind: 'feed', fate: 'midair', name: 'Bravo', victim: 'Alpha' },
    ])
  })

  it('reads a credited kill as battle damage by the killer', () => {
    expect(kill({ kind: 'kill', slot: 0, by: 2 }, 0, names)).toEqual([
      { kind: 'crash', fate: 'battle', name: 'Charlie' },
      { kind: 'feed', fate: 'battle', name: 'Charlie', victim: 'Alpha' },
    ])
  })

  it('reads an uncredited kill as battle damage by nobody', () => {
    expect(kill({ kind: 'kill', slot: 0, by: -1 }, 0, names)).toEqual([
      { kind: 'crash', fate: 'battle', name: '' },
      { kind: 'feed', fate: 'battle', name: '', victim: 'Alpha' },
    ])
  })

  // A joust's winner whose death the loser's wreck claimed - its pieces lit his
  // fuel, or a clip tore a wing off and he then ejected - dies by that
  // mechanism, credited to nobody, and the recording names the wreck beside it.
  it("names the wreck that claimed a death by another mechanism, and only then", () => {
    expect(kill({ kind: 'kill', slot: 0, by: -1, wreck: 5 }, 0, names)[0]).toEqual({ kind: 'crash', fate: 'battle', name: '', wreck: 5 })
    expect(kill({ kind: 'kill', slot: 0, by: -1, cause: 'wreck', wreck: 5 }, 0, names)[0]).toEqual({ kind: 'crash', fate: 'wreck', name: '' }) // a ram is already the wreck's by its fate
    for (const wreck of [0, -1, 256, 2.5, '5', null]) expect(kill({ kind: 'kill', slot: 0, by: -1, wreck }, 0, names)[0]).toEqual({ kind: 'crash', fate: 'battle', name: '' })
  })

  it("tells everyone about another jet's midair without crashing this one", () => {
    expect(kill({ kind: 'kill', slot: 2, by: -1, cause: 'midair', other: 1 }, 0, names)).toEqual([
      { kind: 'feed', fate: 'midair', name: 'Bravo', victim: 'Charlie' },
    ])
  })

  // A jet already alight, or with its pilot dead, that rams a wreck dies of the
  // fight: the server credits its damager, whose client counts the kill, and
  // the victim's banner, the feed and the recording name him as any battle
  // death's do. The wreck's own pilot is never named.
  it('names the damager credited with a jet that rams a wreck, and nobody for one he did not', () => {
    expect(kill({ kind: 'kill', slot: 0, by: 1, cause: 'wreck', other: -1, wreck: 5 }, 0, names)).toEqual([
      { kind: 'crash', fate: 'wreck', name: 'Bravo' },
      { kind: 'feed', fate: 'wreck', name: 'Bravo', victim: 'Alpha' },
    ])
    expect(kill({ kind: 'kill', slot: 2, by: 1, cause: 'wreck', other: -1, wreck: 5 }, 0, names)).toEqual([
      { kind: 'feed', fate: 'wreck', name: 'Bravo', victim: 'Charlie' },
    ])
    expect(kill({ kind: 'kill', slot: 0, by: -1, cause: 'wreck', other: 2, wreck: 5 }, 0, names)).toEqual([
      { kind: 'crash', fate: 'wreck', name: '' },
      { kind: 'feed', fate: 'wreck', name: '', victim: 'Alpha' },
    ])
  })
})

// A match's ejection, from the handle to the server's word: the seat fires at
// the handle, and the kill event the server sends after its eject event ends
// the life, so what that kill names - the wreck that claimed him, whoever is
// credited - is what the life's end and its recording carry.
describe('an ejection in a match', () => {
  const chord = /\n\t\tif\(ch===key_of\("eject"\)[\s\S]*?else crash_ownship\("eject",""\); \}/.exec(source)?.[0] ?? ''
  const seat = /\n\tcase "eject": case "pilot":[\s\S]*?\n\t\tbreak;/.exec(source)?.[0] ?? ''
  const send = /\n\tif\(sequence>0\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const respawn = /\n\tcase "respawn":[\s\S]*?\n\t\tbreak;\n/.exec(source)?.[0] ?? ''
  // flown pulls the handle as the pilot in slot 0, then takes each step: a
  // sample sent ('send'), or an event heard. It answers what each sample
  // carried as the eject, the seat as it was left, and how the life ended, as
  // crash_ownship took it
  type Flown = { before: unknown; end: unknown; carried: boolean[]; eject_flag: boolean; ejected: boolean }
  function flown(steps: (string | Record<string, unknown>)[]): Flown {
    for (const [name, text] of [['the handle', chord], ['the eject case', seat], ['the kill case', block], ['the send', send], ['the respawn case', respawn]]) expect(text, name).not.toBe('')
    return new Function('steps', `let crash_t=0, ejected=false, canopy_gone=false, eject_flag=false, seat_armed=true, net_waiting=false, own_deaths=0, own_kills=0, end=null;
      let flare_flag=false, solo_flag=false, chaff_flag=false, missile_flag=false, fox3_flag=false, fox3_visual=false, extinguish_flag=false, onspeed_owed=false, reset_owed=false;
      let own_killer="", own_wreck=0, cranked=false, seat_lift=0, seat_aim=0;
      const own_aircraft=()=>"fa18c", control=()=>"seat", SEAT_START=1/3, ch="E", MULTIPLAYER=true, net={ slot:0, names:new Map([[0,'Alpha'],[1,'Bravo']]) };
      const key_of=()=>"E", lost=()=>crash_t>0, notice=()=>{}, translate=(t)=>t, audio_eject=()=>{};
      const remotes=new Map(), fallen=new Map(), explosion_at=()=>{}, feed=()=>{}, wreck_look=()=>({});
      const ownship={ group:{ visible:true }, msl:2 }, hmd={}, helmet={ fresh:()=>({}) };
      const views_fresh=()=>{}, apply_own_state=()=>{}, arrival=(s)=>s, flight_push=()=>{}, flight_tanker_broken=()=>{}, latch=()=>{}, belt=()=>578, magazine=()=>6, stores_amraams=()=>[], loadout=()=>({}), regrant=()=>{}, remote_racks=()=>{}, rearm_order=()=>{}, dispenser_fill=()=>{}, update_rails=()=>{}, systems_fresh=()=>{}, remote_magazine=()=>0;
      const crash_ownship=(why,killer,intact=false,wreck=0)=>{ if(lost()) return; crash_t=3; end={ why, killer, intact, wreck }; };
      ${chord}
      const before=end, carried=[];
      for(const step of steps){
        if(step==="send"){ carried.push(eject_flag); const sequence=1; ${send} continue; }
        const e=step, slot=Number(e.slot); switch(e.kind){ ${seat} ${block} ${respawn} } }
      return { before, end, carried, eject_flag, ejected };`)(steps) as Flown
  }
  function ended(events: Record<string, unknown>[]) {
    const { before, end } = flown(events)
    return { before, end }
  }

  it('ends the life at the kill, with the wreck that claimed him', () => {
    expect(ended([{ kind: 'eject', slot: 0, by: -1 }, { kind: 'kill', slot: 0, by: -1, wreck: 5, position: [0, 0, 0] }])).toEqual({
      before: null,
      end: { why: 'eject', killer: '', intact: true, wreck: 5 },
    })
  })

  it('ends the life at the kill, with whoever is credited', () => {
    expect(ended([{ kind: 'eject', slot: 0, by: 1 }, { kind: 'kill', slot: 0, by: 1, position: [0, 0, 0] }]).end).toEqual({ why: 'eject', killer: 'Bravo', intact: true, wreck: 0 })
  })

  // Sent as an edge, the eject rode its sample and the two repeating it, so
  // three lost datagrams left the seat fired here and the pilot in his jet
  // there, the handle locked out. Held until the server's word of the life's
  // end, it is on every sample to that; the server takes it once a life
  // (air.go a.ejected), and a life over lets go of it before the next begins.
  it('holds the handle on every sample until the server’s word of the seat or the life’s end', () => {
    expect(flown(['send', 'send', 'send', 'send', { kind: 'eject', slot: 0, by: -1 }, 'send'])).toMatchObject({ carried: [true, true, true, true, false], eject_flag: false })
    expect(flown(['send', { kind: 'pilot', slot: 0, by: 1 }, 'send']).carried).toEqual([true, false]) // the pilot killed first: the server ignores the seat
    expect(flown(['send', { kind: 'kill', slot: 0, by: 1 }, 'send']).carried).toEqual([true, false]) // a life ended without either
    expect(flown(['send', { kind: 'eject', slot: 1 }, { kind: 'pilot', slot: 1 }, { kind: 'kill', slot: 1, by: 0 }, 'send']).carried).toEqual([true, true]) // another pilot's
  })

  // A respawn is a fresh jet. A handle still held there - pulled before the
  // match began, and ignored by the joust's waiting room - ejected it on the
  // match's first sample, and the joust went to the opponent.
  it('lets go of the handle at a respawn', () => {
    expect(flown(['send', { kind: 'respawn', slot: 0, state: {} }, 'send'])).toMatchObject({ carried: [true, false], eject_flag: false, ejected: false })
    expect(flown(['send', { kind: 'respawn', slot: 1 }, 'send']).carried).toEqual([true, true]) // another pilot's
  })

  // A kill that overtook the pull - the jet destroyed, a midair, a ram - comes
  // with no eject or pilot event: the seat never fired there, and the banner
  // and the recording say how he died.
  it('reads a pull a plain kill overtook as no ejection', () => {
    for (const kill of [{ by: 1 }, { by: -1, cause: 'midair', other: 1 }, { by: -1, cause: 'wreck', other: -1, wreck: 5 }] as Record<string, unknown>[]) {
      const overtaken = flown(['send', { kind: 'kill', slot: 0, position: [0, 0, 0], ...kill }])
      expect([overtaken.ejected, (overtaken.end as { why: string }).why], JSON.stringify(kill)).toEqual([false, kill.cause ?? 'battle'])
    }
  })

  // The server killed the pilot on one tick, and a handle pulled within the
  // round trip reached it on the next and was ignored: its "pilot" event says
  // so, and the banner and the recording say he was killed, not that he
  // ejected.
  it('reads a pull the server had already overtaken as the pilot killed', () => {
    const overtaken = flown(['send', { kind: 'pilot', slot: 0, by: 1 }, { kind: 'kill', slot: 0, by: 1, position: [0, 0, 0] }])
    expect(overtaken).toMatchObject({ ejected: false, end: { why: 'pilot', killer: 'Bravo', intact: true, wreck: 0 } })
    expect(demise('pilot', 'Bravo', overtaken.ejected)).toEqual({ text: 'DESTROYED BY {callsign}', callsign: 'Bravo' })
    const seated = flown(['send', { kind: 'eject', slot: 0, by: 1 }, { kind: 'kill', slot: 0, by: 1, position: [0, 0, 0] }])
    expect(seated).toMatchObject({ ejected: true, end: { why: 'eject' } })
    expect(demise('eject', 'Bravo', seated.ejected)).toEqual({ text: 'EJECTED' })
    expect(flown([{ kind: 'pilot', slot: 1 }]).ejected).toBe(true) // another pilot's
  })

  // The core flies on for about a round trip after the pull, and the server
  // judges that jet's end: a ramp strike, a deck or the island met in that
  // trip ended the life here first, and the server's kill, naming the wreck
  // and whoever is credited, found it ended and was dropped. The single
  // player's seat ends the life at the pull, so nothing flies on there.
  const abandoned = /\nfunction abandoned\(\)[^\n]*\n/.exec(source)?.[0] ?? ''
  const verdict = /\nfunction verdict\(out\)\{[\s\S]*?\n\}\n/.exec(source)?.[0] ?? ''
  const probe = /\n\tif\(out\[STATE\.contact\]>=0\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  // met runs a frame's crash probe and touchdown verdict over a deck touchdown,
  // the airframe touching something or the hook short of the round-down as
  // asked, and answers the crashes it called
  function met(o: { multiplayer: boolean; ejected: boolean; contact?: boolean; ramp?: boolean }): string[] {
    for (const [name, text] of [['abandoned', abandoned], ['the verdict', verdict], ['the crash probe', probe]]) expect(text, name).not.toBe('')
    return new Function('o', `const own_aircraft=()=>'fa18c', airframe=()=>({}), gentle=()=>false, MULTIPLAYER=o.multiplayer, ejected=o.ejected, crashes=[];
      const THREE={ MathUtils:{ clamp:(v,a,b)=>Math.min(b,Math.max(a,v)) } }, STATE={ contact:0, touch:1, extension:5 };
      const out=[o.contact?0:-1, 1, 0, 0, 3, 1];   // the probe's contact; a touchdown, its sink, bank and kind (3, the deck); the gear down
      const ownship={ fwd:{ y:0 }, pos:{ x:0, z:0 }, speed:70, group:{ position:{ copy:()=>{} } } }, sim_time=0, datum=()=>({});
      const flight_clear=()=>{}, mains_fore_aft=()=>o.ramp?-163:0, hand={ SHIP:{ landing:{ ramp:-160.7 } } }, ship_under=()=>hand, with_ship=(b,f)=>f(b), crash_ownship=(why)=>crashes.push(why), touch_record=()=>{};
      ${abandoned}${verdict}
      const frame=()=>{ ${probe}
        if(out[STATE.touch]>0.5) verdict(out); };
      frame(); return crashes;`)(o) as string[]
  }
  it('leaves a jet its pilot has left to the server, whatever it meets before the kill', () => {
    for (const ejected of [false, true]) {
      expect(met({ multiplayer: true, ejected, contact: true }), `contact, ejected ${ejected}`).toEqual(ejected ? [] : ['probe'])
      expect(met({ multiplayer: true, ejected, ramp: true }), `ramp, ejected ${ejected}`).toEqual(ejected ? [] : ['verdict'])
      expect(met({ multiplayer: false, ejected, contact: true }), `single player contact, ejected ${ejected}`).toEqual(['probe'])
      expect(met({ multiplayer: false, ejected, ramp: true }), `single player ramp, ejected ${ejected}`).toEqual(['verdict'])
    }
    expect(met({ multiplayer: true, ejected: false })).toEqual([]) // a touchdown it survives
    // the other crashes judged here are single player's: the sea, the bandit's midair and rounds, and the damage cascade
    expect(source).toContain('if(!MULTIPLAYER && theatre.frame.altitude(p)<SEA')
    expect(source).toContain('if(has_enemy && swept(ownship,bandit,dt)<14)')
    expect(source).toContain('has_enemy=bandit_flown();')
    expect(source).toContain('function bandit_flown(){ return !MULTIPLAYER&&cfg.task==="joust"; }')
    expect(source).toContain('if(!MULTIPLAYER){   // SP damage cascade')
  })

  // Nor does that jet fly a pass: a wire it catches or a deck it bolters off
  // in the round trip gave a pilot who had left an LSO grade, a wire called
  // and a BOLTER.
  const trap = /\n\tif\(wire>=0&&prev_wire<0[^\n]*\n/.exec(source)?.[0] ?? ''
  const bolter = /\n\tif\([^\n]*prev_wow&&!ownship\.grounded&&!ownship\.trapped[^\n]*\n/.exec(source)?.[0] ?? ''
  // landed runs the trap and the bolter detection over a jet that caught a
  // wire, or touched the deck hook down and flew off it, and answers the
  // passes it ended and the notices it raised
  function landed(o: { multiplayer: boolean; ejected: boolean; wire: boolean; lifted?: object }) {
    for (const [name, text] of [['abandoned', abandoned], ['the trap', trap], ['the bolter', bolter]]) expect(text, name).not.toBe('')
    return new Function('o', `const MULTIPLAYER=o.multiplayer, ejected=o.ejected, ended=[], notices=[];
      const pass_end=(why)=>ended.push(why), notice=(n)=>notices.push(n), translate=(t)=>t, grade_text=()=>"OK", mission_start=()=>"case1";
      const ownship={ grounded:false, trapped:false, hookTarget:1, touch:{ deck:true, t:0 }, speed:70, lifted:o.lifted }, sim_time=1, wire=o.wire?2:-1;
      let prev_wire=-1, prev_wow=true;
      ${abandoned}${trap}${bolter}
      return { ended, notices };`)(o) as { ended: string[]; notices: string[] }
  }
  it('flies no pass for a jet its pilot has left: no grade, no wire, no bolter', () => {
    for (const wire of [true, false]) {
      const ending = wire ? 'trap' : 'bolter'
      expect(landed({ multiplayer: true, ejected: false, wire }).ended, ending).toEqual([ending])
      expect(landed({ multiplayer: true, ejected: true, wire }), ending).toEqual({ ended: [], notices: [] })
      expect(landed({ multiplayer: false, ejected: true, wire }).ended, `single player ${ending}`).toEqual([ending])
    }
  })

  it('calls no bolter on a jet leaving the deck on its lift fan, whose lever is the hook\'s', () => {
    expect(landed({ multiplayer: false, ejected: false, wire: false, lifted: {} })).toEqual({ ended: [], notices: [] })
  })

  // Nor does the LSO watch him: a jet left on short final and settling low, or
  // flown on past the deck, drew a WAVE OFF and a grade for a pilot who had
  // gone.
  const watch = /\n\tif\(carrier_ols && !ownship\.trapped[\s\S]*?\n\t\} else \{ ownship\.waving=false; ownship\.groove=false; \}\n/.exec(source)?.[0] ?? ''
  // watched flies the LSO watch over a pass in the groove, the handle pulled
  // after the second step where asked, and then low on short final or on past
  // the deck; it answers the passes ended and the radio calls made
  function watched(o: { multiplayer: boolean; pull: boolean; low: boolean }) {
    for (const [name, text] of [['abandoned', abandoned], ['the LSO watch', watch]]) expect(text, name).not.toBe('')
    const steps = [{ along: 900, dev: 0 }, { along: 600, dev: 0 }, { along: 400, dev: o.low ? -1 : 0 }, { along: -100, dev: o.low ? -1 : 0 }]
    return new Function('o', 'steps', `const MULTIPLAYER=o.multiplayer, ended=[], radios=[]; let ejected=false, sim_time=0, step=null;
      const carrier_ols={ ramp:-20 }, deck_closed=false, hook_ride=()=>({ below:0, aft:-5 }), GROOVE={ slope:3.5 }, D2R=Math.PI/180;
      const ownship={ trapped:false, hook:1, gear:0, speed:70, aoa:8, vely:-3, pos:{}, waving:false, groove:false, ended:false, grounded:false, pass:null, closing:null };
      const ols_dev=()=>({ along:step.along, dist:Math.abs(step.along), lat:0, dev:step.dev });
      const onspeed=()=>8.1, pass_start=()=>({}), pass_sample=()=>{}, pass_ramp=()=>{}, pass_end=(why)=>{ ended.push(why); ownship.ended=true; };
      const radio=(r)=>radios.push(r), translate=(t)=>t, mission_start=()=>"case1", ball_time=()=>{};
      ${abandoned}
      steps.forEach((s,k)=>{ step=s; sim_time=k; if(k===2&&o.pull) ejected=true;
        ${watch}
      });
      return { ended, radios };`)(o, steps) as { ended: string[]; radios: string[] }
  }
  it('watches no pass for a jet its pilot has left: no wave-off, no grade', () => {
    expect(watched({ multiplayer: true, pull: false, low: true })).toEqual({ ended: ['waveoff'], radios: ['Paddles: WAVE OFF'] })
    expect(watched({ multiplayer: true, pull: false, low: false })).toEqual({ ended: ['own'], radios: [] })
    for (const low of [true, false]) expect(watched({ multiplayer: true, pull: true, low }), `low ${low}`).toEqual({ ended: [], radios: [] })
    expect(watched({ multiplayer: false, pull: true, low: true }).ended).toEqual(['waveoff']) // single player's seat ends the life, and nothing flies on
  })
})
