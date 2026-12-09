// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as countermeasures from './countermeasures'
import { describe, expect, it } from 'vitest'

// The hands and feet on the controls (G2): the stick's trigger and paddle, the
// throttle grips' loose switches, the rudder pedals, the dispense switch, the
// nosewheel steering modes, the ejection seat's SAFE/ARMED handle and the
// canopy's emergency controls. engine.ts cannot be imported (WebGL at module
// scope), so the pieces are lifted as text and run against stand-ins.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = ((at: number) => (at >= 0 ? at : source.search(new RegExp(`\\n(?:const|let) ${name}=`)) + 1))(source.indexOf(`function ${name}(`)) // a function, or a scratch record declared on a line of its own
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}
const constant = (name: string) => new RegExp(`\\nconst ${name}=[^\\n]*\\n`).exec(source)?.[0] ?? ''
const grip = /\nconst GRIP=\[[\s\S]*?\];[^\n]*\n/.exec(source)?.[0] ?? ''

// The rig drives' cases for the trigger and the pedals, run as apply_anim runs them.
function drive(name: string, o: { own?: boolean; trigger?: boolean; pedals?: number } = {}): number {
  const cases = [/\n\t\tcase "trigger":[^\n]*\n/, /\n\t\tcase "pedals":[^\n]*\n/].map((re) => re.exec(source)?.[0] ?? '').join('')
  if (!cases.includes('trigger') || !cases.includes('pedals')) throw new Error('the trigger and pedal drives not found in engine.ts')
  return new Function('name', 'o', `${constant('PEDALS')} ${constant('hotas')}
    hotas.trigger=!!o.trigger; hotas.pedals=o.pedals??0;
    const ownship={}, st=o.own===false?{}:ownship, r={ name };
    let f; switch(name==="pedalleft"||name==="pedalright"?"pedals":name){ ${cases} } return f;`)(name, o) as number
}

describe('the stick and the pedals', () => {
  it('drive the trigger and the pedals from their clips, and nothing as the pedal adjust lever any more', () => {
    expect(source).toMatch(/\{ name:"trigger",\s+track:\/\^node95_AN\/i,\s+drive:"trigger" \}/)
    expect(source).toMatch(/\{ name:"pedalleft",\s+track:\/\^Rudder_Left_AN\/i,\s+drive:"pedals" \}/)
    expect(source).toMatch(/\{ name:"pedalright",\s+track:\/\^Rudder_Right_AN\/i,\s+drive:"pedals" \}/)
    expect(source).not.toMatch(/pedaladjust/) // node95_AN is the trigger (figure 2-13), never the panel's pedal adjust lever
  })

  it('squeezes the ownship\'s trigger while it is held, and no other jet\'s', () => {
    expect(drive('trigger', { trigger: true })).toBe(1)
    expect(drive('trigger')).toBe(0)
    expect(drive('trigger', { trigger: true, own: false })).toBe(0)
  })

  // The clips, measured in the model, ease in and out: the authored pose is full
  // left rudder, the left pedal 9.8 cm ahead of the right. Sampled from their
  // keyframes, they put both pedals level at 6.5215 m at 0.473 (left) and 0.439
  // (right), and 4.3 cm either side of it at 0.143 and 0.768 (left), 0.687 and
  // 0.134 (right).
  it('levels the pedals with the feet off them, and takes them 4.3 cm at full rudder, right rudder taking the right pedal forward', () => {
    expect(drive('pedalleft')).toBeCloseTo(0.473, 3)
    expect(drive('pedalright')).toBeCloseTo(0.439, 3)
    expect(drive('pedalleft', { pedals: 1 })).toBeCloseTo(0.768, 6)
    expect(drive('pedalright', { pedals: 1 })).toBeCloseTo(0.687, 6)
    expect(drive('pedalleft', { pedals: -1 })).toBeCloseTo(0.143, 6)
    expect(drive('pedalright', { pedals: -1 })).toBeCloseTo(0.134, 6)
    expect(drive('pedalleft', { pedals: 0.5 })).toBeCloseTo((0.473 + 0.768) / 2, 3)
    expect(drive('pedalleft', { pedals: 1, own: false })).toBeCloseTo(0.473, 3) // another jet's stay centred
  })

  it('reads the pedals before the rudder trim, the trigger and the paddle from their keys, every frame', () => {
    expect(source).toMatch(/\n\thotas\.pedals=Math\.abs\(py\)>Math\.abs\(key_axes\.yaw\)\?py:key_axes\.yaw;\n\tinput\.yaw=THREE\.MathUtils\.clamp\(hotas\.pedals\+rudder_trim\*RUDDER_TRIM,-1,1\);/)
    expect(source).toMatch(/\n\thotas\.trigger=keys\.has\(key_of\("fire"\)\)\|\|pad_fire; hotas\.paddle=keys\.has\(key_of\("override"\)\);\n\tnws_step\(\);/)
    expect(source).toMatch(/input\.yaw=last_controls\.yaw; hotas\.pedals=input\.yaw; hotas\.paddle=last_controls\.override;/) // a replay's, from the recording
  })
})

// The grip switches the model draws as loose parts (#26, #30), each moved from
// its drawn place in its lever's frame. The frames were read off the model: in
// each lever's frame forward is +z, up +y and right -x.
type Part = { node: string; move: () => [number, number, number] }
function parts(o: { paddle?: boolean; tdc?: [number, number]; pressed?: number; target?: number; brake?: number; way?: number; dispensed?: number; atc?: number } = {}): Record<string, [number, number, number]> {
  if (!grip) throw new Error('GRIP not found in engine.ts')
  const list = new Function('o', `const glance=10, ownship={ speedbrakeTarget:o.target??0, speedbrake:o.brake??0 }; ${constant('hotas')} ${lift('speedbrake_switch')}
    hotas.paddle=!!o.paddle; hotas.tdc.x=(o.tdc||[0,0])[0]; hotas.tdc.y=(o.tdc||[0,0])[1]; hotas.tdc.at=o.pressed??-Infinity;
    hotas.dispense.way=o.way??0; hotas.dispense.at=o.dispensed??-Infinity; hotas.atc=o.atc??-Infinity;
    ${grip} return GRIP;`)(o) as Part[]
  return Object.fromEntries(list.map((p) => [p.node, p.move().map((v) => Math.round(v * 1e4) / 1e4 + 0) as [number, number, number]]))
}
describe('the grips\' loose switches', () => {
  it('rest where the model draws them', () => {
    const rest = parts({ target: 1, brake: 1 })
    for (const [node, move] of Object.entries(rest)) expect(move, node).toEqual([0, 0, 0])
    expect(Object.keys(rest).sort()).toEqual(['Push_Spoiler_584', 'node100_581', 'node102_582', 'node95001_376', 'node98_577'])
  })

  it('draw the paddle aft to the grip while it is held', () => {
    expect(parts({ paddle: true }).node95001_376).toEqual([-0.008, 0, 0])
  })

  it('rock the TDC with the slew, forward for up and down for right, and sink it in when pressed', () => {
    expect(parts({ tdc: [0, 1], target: 1, brake: 1 }).node100_581).toEqual([0.0015, 0, 0])
    expect(parts({ tdc: [1, 0], target: 1, brake: 1 }).node100_581).toEqual([0, -0.0015, 0])
    expect(parts({ pressed: 9.9, target: 1, brake: 1 }).node100_581).toEqual([0, 0, -0.0015])
    expect(parts({ pressed: 9.5, target: 1, brake: 1 }).node100_581).toEqual([0, 0, 0]) // released after a quarter second
  })

  it('throw the speedbrake switch aft while the brake extends, centre once it holds, and forward for in (2.8.4.8.1)', () => {
    expect(parts({ target: 1, brake: 0.4 }).Push_Spoiler_584).toEqual([-0.004, 0, 0])
    expect(parts({ target: 1, brake: 1 }).Push_Spoiler_584).toEqual([0, 0, 0])
    expect(parts({ target: 0.5, brake: 0.5 }).Push_Spoiler_584).toEqual([0, 0, 0])
    expect(parts({ target: 0, brake: 0.5 }).Push_Spoiler_584).toEqual([0.004, 0, 0])
  })

  it('throw the dispense switch forward for chaff and aft for the programme, springing back, and press the ATC button', () => {
    expect(parts({ way: 1, dispensed: 9.9, target: 1, brake: 1 }).node102_582).toEqual([0.003, 0, 0])
    expect(parts({ way: -1, dispensed: 9.9, target: 1, brake: 1 }).node102_582).toEqual([-0.003, 0, 0])
    expect(parts({ way: -1, dispensed: 9, target: 1, brake: 1 }).node102_582).toEqual([0, 0, 0])
    expect(parts({ atc: 9.9, target: 1, brake: 1 }).node98_577).toEqual([-0.002, 0, 0])
  })

  it('place each part from its rest in its lever\'s frame, for the ownship only', () => {
    expect(source).toMatch(/if\(st===ownship&&g\.userData\.grip\) for\(const p of g\.userData\.grip\)\{ const \[forward,up,right\]=p\.move\(\); p\.object\.position\.set\(p\.rest\.x-right,p\.rest\.y\+up,p\.rest\.z\+forward\); \}/)
    expect(source).toMatch(/g\.userData\.grip=GRIP\.map\(p=>\{ const o=m\.getObjectByName\(p\.node\); return o\?\{ \.\.\.p, object:o, rest:o\.position\.clone\(\) \}:null; \}\)\.filter\(Boolean\);/)
  })

  it('press the ATC button with the ATC key, and the TDC with its own', () => {
    expect(source).toMatch(/if\(ch===key_of\("atc"\)\)\{ hotas\.atc=glance; pit_press\("atc",0\); \}/) // the grip's button, not the UFC's A/P selector
    expect(lift('tdc_press')).toMatch(/hotas\.tdc\.at=glance;/)
  })
})

// The dispense switch (NATOPS 2.1.1.7.3, ALE-47, #31): aft starts the programme
// (#107), its first release at once; forward dispenses chaff singles. Weight on
// the wheels inhibits it.
describe('the dispense switch', () => {
  type Dispensed = { flares: number; chaff: number; flare: boolean; solo: boolean; bloom: boolean; dropped: string[]; way: number; said: string[]; lit: boolean }
  function dispense(way: number, o: { flares?: number; chaff?: number; squish?: number; cheat?: boolean; dispenser?: string; programme?: string } = {}): Dispensed {
    return new Function('way', 'o', 'countermeasures', `const sim_time=5, glance=5, ownship={ flares:o.flares??10, chaff:o.chaff??10, squish:o.squish??0 }, dropped=[], said=[];
      let flare_flag=false, solo_flag=false, chaff_flag=false; ${constant('hotas')}
      const suite=countermeasures.fresh(true); suite.dispenser=o.dispenser||"on";
      const dispenser_programme=()=>countermeasures.PROGRAMMES[o.programme||"mixed"];
      const cheat=()=>!!o.cheat, dispense_flare=()=>dropped.push('flare'), dispense_chaff=()=>dropped.push('chaff'), audio_flare=()=>{}, notice=(text)=>said.push(text), translate=(s)=>s;
      ${lift('dispense')}
      ${lift('release')}
      dispense(way);
      return { flares:ownship.flares, chaff:ownship.chaff, flare:flare_flag, solo:solo_flag, bloom:chaff_flag, dropped, way:hotas.dispense.way, said, lit:countermeasures.dispensing(suite,sim_time) };`)(way, o, countermeasures) as Dispensed
  }
  it('starts the programme aft, its first release a flare and a chaff bloom, and dispenses chaff alone forward', () => {
    expect(dispense(-1)).toEqual({ flares: 9, chaff: 9, flare: true, solo: false, bloom: false, dropped: ['flare', 'chaff'], way: -1, said: [], lit: true })
    expect(dispense(1)).toEqual({ flares: 10, chaff: 9, flare: false, solo: false, bloom: true, dropped: ['chaff'], way: 1, said: [], lit: false })
  })
  it('sends a flare alone as solo, so a match\'s server puts out no bundle beside it', () => {
    expect(dispense(-1, { programme: 'heat' })).toMatchObject({ dropped: ['flare'], flare: true, solo: true, bloom: false, chaff: 10 })
    expect(dispense(-1, { chaff: 0 })).toMatchObject({ dropped: ['flare'], flare: true, solo: true }) // the bundle's magazine empty
    expect(dispense(-1, { flares: 0 })).toMatchObject({ dropped: ['chaff'], flare: false, bloom: true }) // a bundle alone goes as the chaff edge
    expect(source).toMatch(/solo:solo_flag, extinguish:extinguish_flag,/)
    expect(source).toMatch(/if\(sequence>0\)\{ flare_flag=false; solo_flag=false; chaff_flag=false;/)
  })
  it('puts out the rest of a programme as it falls due, every frame', () => {
    expect(source).toMatch(/\n\tif\(demonstration\) demonstration_drive\(dt\);[^\n]*\n\trelease\(countermeasures\.due\(suite,sim_time,\(ownship\.squish\?\?0\)>=0\.1\)\);/)
  })
  it('runs the match\'s programme: by its weapons rule and start in a match, by the bandit\'s weapons alone', () => {
    const chosen = (body: string) => new Function('countermeasures', `const calls=[]; const C={ programme:(rule,apart)=>{ calls.push([rule,apart]); return null; } };
      ${body} ${lift('dispenser_programme').replace(/countermeasures\./g, 'C.')} dispenser_programme(); return calls[0];`)(countermeasures)
    expect(chosen('const MULTIPLAYER=true, weapons_rule="open", net={ welcome:{ parameters:{ start:"bvr" }, spawn:{ mode:"joust" } } }, cfg={};')).toEqual(['open', true])
    expect(chosen('const MULTIPLAYER=true, weapons_rule="open", net={ welcome:{ parameters:{ start:"bvr" }, spawn:{ mode:"furball" } } }, cfg={};')).toEqual(['open', false]) // a start outside a joust is not one (#221)
    expect(chosen('const MULTIPLAYER=true, weapons_rule="fox2", net={ welcome:{ parameters:{} } }, cfg={};')).toEqual(['fox2', false])
    expect(chosen('const MULTIPLAYER=false, cfg={ task:"joust", duel:"bvr" }, missiles_on=()=>true;')).toEqual(['open', true])
    expect(chosen('const MULTIPLAYER=false, cfg={ task:"joust", duel:"merge" }, missiles_on=()=>true;')).toEqual(['fox2', false])
    expect(chosen('const MULTIPLAYER=false, cfg={ task:"free" }, missiles_on=()=>false;')).toEqual(['guns', false])
  })
  it('loads the dispenser in the match\'s programme ratio, the split the server arms the jet with, at every fill', () => {
    const filled = (body: string) => new Function('countermeasures', `const st={ flares:-1, chaff:-1 }; ${body}
      ${lift('dispenser_programme')}
      ${lift('dispenser_fill')}
      dispenser_fill(st); return st;`)(countermeasures)
    expect(filled('const MULTIPLAYER=true, weapons_rule="open", net={ welcome:{ parameters:{ start:"bvr" }, spawn:{ mode:"joust" } } }, cfg={};')).toEqual({ flares: 24, chaff: 36 })
    expect(filled('const MULTIPLAYER=true, weapons_rule="open", net={ welcome:{ parameters:{} } }, cfg={};')).toEqual({ flares: 36, chaff: 24 })
    expect(filled('const MULTIPLAYER=true, weapons_rule="fox2", net={ welcome:{ parameters:{} } }, cfg={};')).toEqual({ flares: 60, chaff: 0 })
    expect(filled('const MULTIPLAYER=false, cfg={ task:"joust", duel:"bvr" }, missiles_on=()=>true;')).toEqual({ flares: 24, chaff: 36 })
    expect(filled('const MULTIPLAYER=false, cfg={ task:"joust", duel:"merge" }, missiles_on=()=>true;')).toEqual({ flares: 60, chaff: 0 })
    // The pilot's own split, chosen in the loadout (#233), is the load in single
    // player and in a match alike - the split the server arms his jet with.
    expect(filled('const MULTIPLAYER=true, weapons_rule="open", net={ welcome:{ parameters:{ start:"bvr" }, spawn:{ mode:"joust" } } }, cfg={ chaff:50 };')).toEqual({ flares: 10, chaff: 50 })
    expect(filled('const MULTIPLAYER=false, cfg={ task:"joust", duel:"merge", chaff:36 }, missiles_on=()=>true;')).toEqual({ flares: 60, chaff: 0 }) // nothing radar-guided flies: flares alone, whatever was set (#221)
    expect(filled('const MULTIPLAYER=false, cfg={ task:"joust", duel:"bvr", chaff:null }, missiles_on=()=>true;')).toEqual({ flares: 24, chaff: 36 }) // a preset's null: the fight's own
    expect(filled('const MULTIPLAYER=false, cfg={ task:"joust", duel:"bvr", chaff:0 }, missiles_on=()=>true;')).toEqual({ flares: 60, chaff: 0 })
    expect(lift('reset_ownship')).toMatch(/dispenser_fill\(ownship\);/) // every single-player start and respawn
    expect(source.match(/ownship\.amraam=stores_amraams\(ownship\.loadout\|\|loadout\(\)\)\.length; dispenser_fill\(ownship\);/g)).toHaveLength(2) // the deck crew's and the strip's service
    expect(source).toMatch(/master=default_master\(\); default_radar\(\); sa_reset\(\); dispenser_fill\(ownship\);/) // a match's welcome: its rule and start set the mix
    expect(source).not.toMatch(/FLARE_LOAD|CHAFF_LOAD/)
  })

  it('keeps each half of the programme on its own magazine, and does nothing empty or on the wheels', () => {
    expect(dispense(-1, { flares: 0 }).dropped).toEqual(['chaff'])
    expect(dispense(1, { chaff: 0 })).toMatchObject({ dropped: [], bloom: false })
    const deck = dispense(-1, { squish: 1 })
    expect(deck).toMatchObject({ dropped: [], flare: false, flares: 10, way: -1 }) // the switch still moves
  })

  it('dispenses nothing with the DISPENSER switch at OFF, and says so', () => {
    expect(dispense(-1, { dispenser: 'off' })).toMatchObject({ dropped: [], flare: false, bloom: false, flares: 10, chaff: 10, said: ['DISPENSER OFF'], way: -1 })
    expect(dispense(-1, { dispenser: 'off', squish: 1 }).said).toEqual([]) // on the wheels the inhibit is the reason, not the switch
    expect(dispense(-1).said).toEqual([])
  })
  it('releases a flare alone aft and a bundle alone forward at BYPASS, with no programme light', () => {
    expect(dispense(-1, { dispenser: 'bypass' })).toMatchObject({ dropped: ['flare'], flare: true, bloom: false, flares: 9, chaff: 10, lit: false })
    expect(dispense(1, { dispenser: 'bypass' })).toMatchObject({ dropped: ['chaff'], flare: false, bloom: true, flares: 10, chaff: 9 })
    expect(dispense(-1, { dispenser: 'bypass' }).solo).toBe(true) // the server drops no bundle beside a flare sent solo
  })
  it('runs the programme from the console\'s dispense button, which is not the throttle\'s switch', () => {
    expect(dispense(0)).toMatchObject({ dropped: ['flare', 'chaff'], flare: true, way: 0, lit: true })
    expect(dispense(0, { dispenser: 'bypass' }).dropped).toEqual([])
    expect(source).toMatch(/\n\tcase "dispense": dispense\(0\); break;/)
  })

  it('binds aft to the flares key and forward to the chaff key, and sends the chaff edge on the wire', () => {
    expect(source).toMatch(/if\(ch===key_of\("flares"\)\) dispense\(-1\);/)
    expect(source).toMatch(/if\(ch===key_of\("chaff"\)\) dispense\(1\);/)
    expect(source).toMatch(/flare:flare_flag, chaff:chaff_flag,/)
    expect(source).toMatch(/if\(sequence>0\)\{ flare_flag=false; solo_flag=false; chaff_flag=false;/)
  })
})

// Nosewheel steering (NATOPS 2.10.2, #36, #28).
describe('nosewheel steering', () => {
  type World = { button?: boolean; paddle?: boolean; nose?: boolean; essential?: boolean; mech?: boolean; bar?: number; handle?: string }
  function wheels() {
    return new Function(`let held_button=false, w={}; const hotas={ paddle:false }, buses={ essential:true }, electrics={ mech:false };
      let fold_handle="lock"; const ownship={ grounded:true, bar:0, group:{ userData:{ spin:[{},{},{ depth:0.01 }] } } };
      const held=(a)=>a==="radar.undesignate"&&held_button;
      ${/\nconst NWS=\{[^\n]*\nlet steering=[^\n]*\n/.exec(source)?.[0] ?? ''} ${lift('nose_loaded')}
      ${lift('nws_step')}

      return { frame(next){ w={ ...w, ...next }; held_button=!!w.button; hotas.paddle=!!w.paddle; buses.essential=w.essential??true; electrics.mech=!!w.mech;
        ownship.bar=w.bar??0; fold_handle=w.handle??"lock"; ownship.grounded=w.nose??true; ownship.group.userData.spin[2].depth=(w.nose??true)?0.01:-0.1;
        nws_step(); return steering; } };`)() as { frame(next?: World): number }
  }
  it('engages LOW with weight on the nose gear, and HI while the button is held', () => {
    const s = wheels()
    expect(s.frame()).toBe(0)
    expect(s.frame({ button: true })).toBe(1)
    expect(s.frame({ button: false })).toBe(0)
  })

  it('disengages on the paddle until the button engages LOW again', () => {
    const s = wheels()
    s.frame()
    expect(s.frame({ paddle: true })).toBe(-1)
    expect(s.frame({ paddle: false })).toBe(-1)
    s.frame({ button: true })
    expect(s.frame({ button: false })).toBe(0)
  })

  it('latches HI on a press with the wing fold handle unlocked', () => {
    const s = wheels()
    s.frame({ handle: 'spread' })
    s.frame({ button: true })
    expect(s.frame({ button: false })).toBe(1)
  })

  it('disengages with the launch bar extended, the button held still giving LOW', () => {
    const s = wheels()
    expect(s.frame({ bar: 1 })).toBe(-1)
    expect(s.frame({ bar: 1, button: true })).toBe(0)
    expect(s.frame({ bar: 1, button: false })).toBe(-1)
  })

  it('disengages with the power off, on MECH ON and with the nose gear off the ground, and engages LOW as it comes back down', () => {
    expect(wheels().frame({ essential: false })).toBe(-1)
    expect(wheels().frame({ mech: true })).toBe(-1)
    const lifted = wheels()
    lifted.frame()
    expect(lifted.frame({ nose: false })).toBe(-1) // rotation: the nose gear unloads
    const s = wheels()
    s.frame({ paddle: true })
    s.frame({ paddle: false })
    expect(s.frame({ nose: false })).toBe(-1)
    expect(s.frame({ nose: true })).toBe(0) // the landing engages LOW, the paddle's disengagement forgotten
  })

  it('steers the core by the mode in single and multiplayer alike', () => {
    expect(source).toMatch(/fire:trigger_own\(\), steering, sequence:\+\+control_sequence \};/)
    expect(source).toMatch(/port:secured\[0\], starboard:secured\[1\], steering,\n/)
  })

  // The drawn nosewheel follows the core's law (gear.go, Strut.limit): LOW ±16°,
  // HI 75°, and off it castors, trailing the path its leg travels 5.4 m ahead of
  // the mains.
  function swivel(steering: number, o: { yaw?: number; rate?: number; speed?: number } = {}): number {
    const block = /\n\tif\(st===ownship&&steering<0\)\{[\s\S]*?\n\telse if\(st===ownship\)\{[^\n]*\n[^\n]*\n[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
    if (!block) throw new Error('the drawn nosewheel not found in engine.ts')
    return new Function('steering', 'o', `const D2R=Math.PI/180, THREE={MathUtils:{clamp:(v,lo,hi)=>Math.min(hi,Math.max(lo,v))}}, _NWS=75*D2R, dt=100;
      const ownship={ gauges:{ yaw:o.rate??0 } }, st=ownship, input={ yaw:o.yaw??0 }; st.speed=o.speed??0; st.squish=1; ${block} return st.steer/D2R;`)(steering, o) as number
  }
  it('draws the nosewheel at the mode\'s throw, and castoring with the steering off', () => {
    expect(swivel(0, { yaw: 1 })).toBeCloseTo(16)
    expect(swivel(1, { yaw: 1 })).toBeCloseTo(75)
    expect(swivel(-1, { yaw: 1 })).toBeCloseTo(0) // the pedal moves nothing
    expect(swivel(-1, { rate: 0.2, speed: 3 })).toBeCloseTo(Math.atan2(0.2 * 5.4, 3) * 180 / Math.PI) // a right turn trails it right
  })
})

// The ejection seat (2.15.3, #112) and the canopy's emergency controls (2.15.1.2, #113).
describe('the seat and the canopy\'s emergency controls', () => {
  it('puts the jettison handle, the hand crank and the SAFE/ARMED handle among the pit\'s click spots', () => {
    const spots = /\nconst PIT_SPOTS=\[([\s\S]*?)\];/.exec(source)?.[1] ?? ''
    for (const action of ['canopy.jettison', 'canopy.crank', 'seat']) expect(spots, action).toContain(`action:"${action}"`)
  })

  it('pulls the jettison handle with a middle click', () => {
    expect(source).toMatch(/else if\(s&&s\.action==="canopy\.jettison"\) pit_press\("canopy\.jettison",0\);/)
    expect(source).toMatch(/if\(ch===key_of\("canopy\.jettison"\)&&!playback\) pit_press\("canopy\.jettison",0\);/)
  })

  // The ejection chord as the key handler runs it.
  const chord = /\n\t\tif\(ch===key_of\("eject"\)[\s\S]*?else crash_ownship\("eject",""\); \}/.exec(source)?.[0] ?? ''
  const pull = (state: { armed?: boolean; waiting?: boolean; multiplayer?: boolean; dialing?: boolean }) => {
    expect(chord).not.toBe('')
    return new Function('state', `let seat_armed=state.armed??true, net_waiting=!!state.waiting, ejected=false, canopy_gone=false, eject_flag=false; const notices=[], crashes=[];
      const ch="E", dev_parked=false, MULTIPLAYER=state.multiplayer??true, net=state.dialing?null:{ slot:0 }; const key_of=()=>"E", lost=()=>false, notice=n=>notices.push(n), translate=s=>s, audio_eject=()=>{}, crash_ownship=(...a)=>crashes.push(a);
      ${chord}
      return { canopy_gone, ejected, eject_flag, notices, crashes };`)(state)
  }

  it('refuses the ejection handle at SAFE, and fires the canopy away first when it pulls', () => {
    expect(pull({ armed: false })).toMatchObject({ canopy_gone: false, ejected: false, notices: ['SEAT SAFE'], crashes: [] })
    expect(pull({ armed: true, multiplayer: false })).toMatchObject({ canopy_gone: true, ejected: true, eject_flag: false, notices: [], crashes: [['eject', '']] })
  })

  // In a match the handle fires the seat and tells the server, and the life
  // ends when the server's kill event comes (net_event), naming the wreck that
  // claimed him or whoever is credited. Ended here first, it ignored that
  // event, and his recording named neither.
  it('leaves a match’s life to the server’s kill, and tells the pilot meanwhile', () => {
    expect(pull({ armed: true })).toMatchObject({ canopy_gone: true, ejected: true, eject_flag: true, notices: ['EJECTED'], crashes: [] })
  })

  // A joust's waiting room holds the jet frozen at the ring, and its server
  // ignores an eject there: the chord does nothing, at SAFE or ARMED (#520).
  it('ignores the ejection handle in a joust\'s waiting room', () => {
    for (const armed of [true, false]) expect(pull({ armed, waiting: true })).toMatchObject({ canopy_gone: false, ejected: false, eject_flag: false, notices: [], crashes: [] })
  })

  // A match's seat needs its server, which there is none of on the loading
  // screen, through the dial or after the match ends. Pulled before the match
  // began, the handle was held through the waiting room, which ignores it, and
  // ejected the fresh jet on the match's first sample.
  it('ignores the ejection handle in a match with no server to tell', () => {
    for (const armed of [true, false]) expect(pull({ armed, dialing: true })).toMatchObject({ canopy_gone: false, ejected: false, eject_flag: false, notices: [], crashes: [] })
    expect(pull({ armed: true, dialing: true, multiplayer: false })).toMatchObject({ ejected: true, crashes: [['eject', '']] }) // single player has none to wait for
  })

  // A match's respawn is a fresh jet: the seat armed and the canopy on, as
  // reset_ownship leaves a new flight, whatever the last life fired (#520).
  it('gives a match respawn its seat and canopy back', () => {
    const respawn = /\n\tcase "respawn":[\s\S]*?\n\t\tbreak;\n/.exec(source)?.[0] ?? ''
    expect(respawn).not.toBe('')
    const after = new Function(`let seat_armed=false, canopy_gone=true, cranked=true, net_waiting=false, own_killer="x", ejected=true, eject_flag=true, crash_t=4;
      const fallen=new Map(), remotes=new Map(), net={ slot:3 }, ownship={ group:{ visible:false }, msl:2 }, hmd={}, helmet={ fresh:()=>({}) };
      const views_fresh=()=>{}, apply_own_state=()=>{}, arrival=s=>s, flight_push=()=>{}, latch=()=>{}, rearm_order=()=>{}, update_rails=()=>{}, systems_fresh=()=>{}, remote_magazine=()=>0, filled=[], dispenser_fill=(st)=>filled.push(st===ownship);
      const e={ kind:"respawn", slot:3, state:{} }, slot=3;
      switch(e.kind){ ${respawn} }
      return { seat_armed, canopy_gone, cranked, ejected, eject_flag, visible:ownship.group.visible, filled };`)()
    expect(after).toEqual({ seat_armed: true, canopy_gone: false, cranked: false, ejected: false, eject_flag: false, visible: true, filled: [true] }) // the dispenser refilled, as the server rearms the jet
  })

  it('hides every canopy the model carries once it has gone, leaving the actuator arm, and puts it back for a fresh jet', () => {
    expect(source).toMatch(/if\(\/\^Canopy_ParentAction_AN_Parent\/i\.test\(o\.name\)\) for\(const c of o\.children\) if\(!\/\^Canopy_Arm\/i\.test\(c\.name\)\) g\.userData\.canopy\.push\(c\);/)
    expect(source).toMatch(/if\(st===ownship&&g\.userData\.canopy\) for\(const c of g\.userData\.canopy\) c\.visible=!canopy_gone;/)
    expect(source).toMatch(/seat_armed=true; canopy_gone=false; cranked=false;/)
  })
})

// The weapon select switch on the stick (#123): positional, read from the castle's
// HID pair, x -1 left +1 right, y -1 forward +1 aft.
describe('the weapon select switch', () => {
  const hat = new Function(`${lift('weapon_hat')} return weapon_hat;`)() as (x: number, y: number) => string

  it('selects the AMRAAM up, the gun down, the 9M left and NAV right, and nothing centred', () => {
    expect(hat(0, -1)).toBe('120c')
    expect(hat(0, 1)).toBe('gun')
    expect(hat(-1, 0)).toBe('9m')
    expect(hat(1, 0)).toBe('nav')
    expect(hat(0, 0)).toBe('')
    expect(hat(0.4, -0.4)).toBe('') // inside the threshold is centred
  })

  it('reads a diagonal as up or down', () => {
    expect(hat(-1, -1)).toBe('120c')
    expect(hat(1, 1)).toBe('gun')
  })

  it('is what the stick\'s hat pair selects, once on the press edge', () => {
    expect(source).toMatch(/const want=weapon_hat\(hx,hy\);\n\t+if\(want&&want!==pad_weapon\) select_master\(want\);/)
  })
})

// The stick's bindings are asked for several times a frame; they are resolved
// again only when the stick or its saved map changes.
describe("the stick's bindings", () => {
  it('are resolved once for a stick and its saved map, and again when either changes', () => {
    const r = new Function(`let made=0; const cfg={ sticks:{} };
      const deviceDefaults=()=>{ made++; return { axes:{ roll:"a0", pitch:"a1" }, buttons:{ fire:"b0" } }; };
      ${[lift('UNSET'), lift('pad_resolved'), lift('pad_bindings')].join('\n')}
      const pad={ id:"stick", mapping:"" }, other={ id:"pedals", mapping:"standard" };
      const a=pad_bindings(pad), b=pad_bindings(pad), once=made;
      cfg.sticks={ stick:{ axes:{ roll:"a3" }, buttons:{} } }; const c=pad_bindings(pad), saved=made;
      const d=pad_bindings(other);
      return { same:a===b, once, saved, roll:c.axes.roll, pitch:c.axes.pitch, fire:c.buttons.fire, other:made, apart:d!==c };`)() as Record<string, unknown>
    expect(r).toEqual({ same: true, once: 1, saved: 2, roll: 'a3', pitch: 'a1', fire: 'b0', other: 3, apart: true })
  })
})
