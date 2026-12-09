// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import { describe, expect, it } from 'vitest'
import * as countermeasures from './countermeasures'

// The pit's flap position lights (NATOPS 2.8.4.3): HALF and FULL are green
// for the switch in that position below 250 kt; FLAPS is amber for HALF or
// FULL selected above 250 kt, or any flap off; none of them reads flap
// position. engine.ts cannot be imported (WebGL at module scope), so the flap
// lines of lamps_update are read as text and stepped against stand-ins.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const block = /\n\tif\(l\.half\)\{ const slow=[\s\S]*?lamp_set\(l\.flaps,[^\n]*\n/.exec(source)?.[0] ?? ''

interface Case { flap: number; kt: number; jam?: number; hyd?: [number, number] }
// Returns the names of the flap lights on for a switch position, an airspeed
// (knots calibrated) and the leading-edge flap jam word.
function lit(c: Case): string[] {
  if (!block) throw new Error('flap lamp block not found in engine.ts')
  const run = new Function('c', `const STATE={cas:0, jam:1}, out=[c.kt/1.944, 0,0,0,0,0, c.jam||0];
    const lamp_set=(m,on)=>{ m.on=!!on; }, l={half:{}, full:{}, flaps:{}}, ownship={ gauges:{ hyd1:(c.hyd??[2.83,2.83])[0], hyd2:(c.hyd??[2.83,2.83])[1] } };
    const flap_select=c.flap; ${block}
    return Object.keys(l).filter((k)=>l[k].on);`)
  return run(c) as string[]
}

describe('the flap position lights', () => {
  it('show HALF or FULL in green for the switch below 250 kt', () => {
    expect(lit({ flap: 1, kt: 150 })).toEqual(['half'])
    expect(lit({ flap: 2, kt: 150 })).toEqual(['full'])
    expect(lit({ flap: 0, kt: 150 })).toEqual([])
  })

  it('carry their legends, NOSE, LEFT RIGHT, HALF FULL and FLAPS, dark until lit and facing the pilot (FO-5 item 21)', () => {
    const build = /\nfunction build_lamps\(g\)\{[\s\S]*?\n\tconst hook=/.exec(source)?.[0] ?? ''
    for (const [name, text, colour] of [['nose', 'NOSE', '#2fd24a'], ['left', 'LEFT', '#2fd24a'], ['right', 'RIGHT', '#2fd24a'], ['half', 'HALF', '#2fd24a'], ['full', 'FULL', '#2fd24a'], ['flaps', 'FLAPS', '#ffc23a']])
      expect(build, name).toMatch(new RegExp(`lamps\\.${name}=legend\\("${text}","${colour}",0\\.016,0\\.008\\);`))
    expect(build).toMatch(/lamps\.transit=lamp\(0xe23b2e,0\.011,0\.011\);/) // the handle's light has no legend
    expect(build).toMatch(/gear\.children\.forEach\(m=>\{ m\.rotateY\(-Math\.PI\/2\); m\.layers\.set\(LAYER_OWN\); \}\); g\.add\(gear\);/) // painted face aft, as the glareshield's
  })

  it('show amber FLAPS for flaps without hydraulic pressure (2.8.4.3), and not while either system has it', () => {
    expect(lit({ flap: 0, kt: 150, hyd: [0, 0] })).toEqual(['flaps'])
    expect(lit({ flap: 1, kt: 150, hyd: [0, 0] })).toEqual(['half', 'flaps'])
    expect([lit({ flap: 1, kt: 150, hyd: [2.83, 0] }), lit({ flap: 1, kt: 150, hyd: [0, 2.83] })]).toEqual([['half'], ['half']])
  })

  it('show amber FLAPS instead once the switch is out of AUTO above 250 kt', () => {
    expect(lit({ flap: 1, kt: 260 })).toEqual(['flaps'])
    expect(lit({ flap: 2, kt: 300 })).toEqual(['flaps'])
    expect(lit({ flap: 0, kt: 300 })).toEqual([])
  })

  it('show amber FLAPS for a flap off at any speed, beside the green', () => {
    expect(lit({ flap: 1, kt: 150, jam: 1 })).toEqual(['half', 'flaps'])
    expect(lit({ flap: 0, kt: 400, jam: 1 })).toEqual(['flaps'])
  })

  it('build the three lamps into the gear light unit', () => {
    const build = /\nfunction build_lamps\(g\)\{[\s\S]*?g\.userData\.lamps=lamps;/.exec(source)?.[0] ?? ''
    expect(build).toMatch(/lamps\.half=legend\("HALF","#2fd24a"/)
    expect(build).toMatch(/lamps\.full=legend\("FULL","#2fd24a"/)
    expect(build).toMatch(/lamps\.flaps=legend\("FLAPS","#ffc23a"/)
    expect(build).toMatch(/gear\.add\(lamps\.transit,lamps\.nose,lamps\.left,lamps\.right,lamps\.half,lamps\.full,lamps\.flaps\)/)
  })
})

// The glareshield panels (NATOPS 2.14.1, 2.17.2, foldout FO-5 items 4-10):
// FIRE, MASTER CAUTION and the left panel port of the HUD, the right panel,
// APU FIRE and FIRE starboard. The drivable lamps are stepped from the
// updater's own lines; the layout is pinned from the builder's source.
// jammer: the ECM knob's position; painted: a radar has the jet locked or a missile is guiding; tested: seconds since
// the knob came to BIT; dispensed: seconds since a programme ran; contacts: what
// the RWR holds, each a lock or a search paint, a missile's seeker or not, heard that long ago; receiver: its POWER.
interface Panel { speedbrake?: number; bar?: number; target?: number; extend?: boolean; jammer?: string; painted?: boolean; engaged?: boolean; glance?: number; tested?: number; dispensed?: number; contacts?: { locked?: boolean; missile?: boolean; age?: number }[]; receiver?: boolean; playback?: boolean; alarm?: { lock: boolean; missile: boolean; engaged?: boolean }; radiating?: boolean; lit?: boolean; ac?: boolean; master?: string; taping?: string }
function panel(p: Panel): string[] {
  const block = /\n\t\/\/ glareshield panels \(#12\)[\s\S]*?lamp_set\(l\.rcdr,[^\n]*\n/.exec(source)?.[0] ?? ''
  const recording = /\nfunction recording\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const alarm = /\nfunction rwr_alarm\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const lit = /\nfunction dispenser_lit\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const ai = /\nfunction rwr_ai\(\)\{[\s\S]*?\?1:0; \}\n/.exec(source)?.[0] ?? ''
  const flash = /\nfunction rwr_flash\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const jam = /\nfunction jammer_lamps\(\)\{[^\n]*\n[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!block || !recording || !alarm || !lit || !ai || !flash || !jam) throw new Error('glareshield panel block not found in engine.ts')
  const run = new Function('p', 'countermeasures', `const STATE={speedbrake:0}, out=[p.speedbrake||0], ownship={bar:p.bar||0, barTarget:p.target??p.bar??0}, bar_switch=p.extend?"extend":"retract", sim_time=100, ASPJ_TEST=20;
    const suite=countermeasures.fresh(true); suite.jammer=p.jammer||"off"; suite.tested=100-(p.tested??0); if(p.dispensed!==undefined) suite.dispensed=100-p.dispensed; suite.receiver.power=p.receiver??true;
    const RWR={ time:100, contacts:(p.contacts||[]).map(c=>({ locked:!!c.locked, missile:!!c.missile, at:100-(c.age||0) })), locked:()=>!!p.painted, warned:()=>false, engaging:()=>!!p.engaged }, glance=p.glance??0;
    const buses={ ac:p.ac??true }, fed=()=>true, master=p.master||"nav", taping=p.taping||"automatic"; ${recording}
    const playback=p.playback?{}:null, playback_alarm=p.alarm??null, playback_dispensing=!!p.lit, playback_radiating=p.radiating??null; ${alarm}${lit}${ai}${flash}${jam}
    const l={spdbrk:{},lbar:{},aspj:{},xmit:{},rec:{},stby:{},go:{},nogo:{},disp:{},ai:{},rcdr:{}}, lamp_set=(m,on)=>{ m.on=!!on; }; ${block}
    return Object.keys(l).filter((k)=>l[k].on);`)
  return run(p, countermeasures) as string[]
}

// the glareshield's lights where the model paints them, and the bezels' heights, as engine.ts declares them
const B = new Function(`${/\nconst BROW=[\s\S]*?\};\n/.exec(source)?.[0] ?? ''} return BROW;`)() as { x: number; top: number; pitch: number; lens: number[]; left: number[]; right: number[]; caution: number[]; fireL: number[]; apufire: number[]; fireR: number[] }
const BEZEL = new Function(`${/\nconst BEZEL=[^\n]*\n/.exec(source)?.[0] ?? ''} return BEZEL;`)() as { lift: number }
const BUTTON = Number(/\nconst BROW_BUTTON=([\d.]+)/.exec(source)?.[1])

describe('the glareshield panels', () => {
  it('lay FIRE, MASTER CAUTION and the left grid, and the right grid, APU FIRE and FIRE, on the lights the model paints (#140)', () => {
    const { lamps, brow } = built()
    expect(brow.position.toArray()).toEqual([B.x, 0, 0]) // the glareshield's aft face, which the DDIs' bezels share
    for (const [name, [y, z, w, h]] of [['caution', B.caution], ['fireL', B.fireL], ['apufire', B.apufire], ['fireR', B.fireR]] as const) {
      expect(lamps[name].position.toArray(), name).toEqual([-(BEZEL.lift + BUTTON + 0.0002), y, z]) // on its push-button's body
      expect(lamps[name].userData.size, name).toEqual([w, h])
    }
    expect([lamps.caution.userData.text, lamps.fireL.userData.text, lamps.apufire.userData.text, lamps.fireR.userData.text]).toEqual(['MASTER\nCAUTION', 'FIRE', 'APU\nFIRE', 'FIRE'])
    expect([lamps.fireL.position.z, lamps.caution.position.z, lamps.go.position.z, lamps.nogo.position.z]).toEqual([...[lamps.fireL, lamps.caution, lamps.go, lamps.nogo].map((m) => m.position.z)].sort((a, b) => a - b)) // outboard to inboard on the left
    expect([lamps.rcdr.position.z, lamps.disp.position.z, lamps.apufire.position.z, lamps.fireR.position.z]).toEqual([...[lamps.rcdr, lamps.disp, lamps.apufire, lamps.fireR].map((m) => m.position.z)].sort((a, b) => a - b)) // and inboard to outboard on the right
    for (const m of brow.children.filter((k) => !['MASTER\nCAUTION', 'FIRE', 'APU\nFIRE'].includes(k.userData.text))) {
      expect(m.position.x).toBeCloseTo(-(BEZEL.lift + 0.0003), 9) // a grid's lenses on the plate
      expect(m.userData.size).toEqual(B.lens)
    }
    expect(source).toMatch(/brow\.children\.forEach\(m=>\{ m\.rotateY\(-Math\.PI\/2\);/) // painted face aft: the back of a lens reads mirrored
    expect(brow.children.every((m) => m.renderOrder === 1 && m.name === 'brow.lens')).toBe(true) // drawn after the plate behind them, as a lens writes no depth
  })

  // Each lens by its row from the top and its column, 0 inboard and 1 outboard,
  // as build_lamps places it on the brow.
  const place = (m: THREE.Object3D) => { const side = Math.sign(m.position.z), [inboard, outboard] = side < 0 ? B.left : B.right
    return [Math.round((B.top - m.position.y) / B.pitch), Math.abs(m.position.z - inboard) < Math.abs(m.position.z - outboard) ? 0 : 1, side] }
  it('lay the right panel six rows deep as FO-5 item 8 does, with legendless lenses where it draws a dash', () => {
    const { lamps, brow } = built()
    const at = Object.fromEntries(['rcdr', 'disp', 'sam', 'ai', 'aaa', 'cw'].map((n) => [n, place(lamps[n])]))
    expect(at).toEqual({ rcdr: [0, 0, 1], disp: [0, 1, 1], sam: [3, 1, 1], ai: [4, 0, 1], aaa: [4, 1, 1], cw: [5, 0, 1] })
    const blanks = brow.children.filter((m) => m.userData.text === '' && m.position.z > 0).map((m) => place(m).slice(0, 2))
    expect(blanks).toEqual([[1, 0], [1, 1], [2, 0], [2, 1], [3, 0]])
    expect(Object.values(lamps).filter((m) => m.userData.text === '')).toEqual([]) // no lamp for a legendless lens
  })

  it('put ASPJ ON in the left panel\'s inboard column under XMIT (FO-5 item 6)', () => {
    const { lamps } = built()
    expect(place(lamps.aspj)).toEqual([5, 0, -1])
    expect(place(lamps.xmit)).toEqual([4, 0, -1])
    expect(place(lamps.lbarfault)).toEqual([4, 1, -1])
    expect(place(lamps.go)).toEqual([0, 1, -1])
  })

  it('light the green L BAR from the switch: out at RETRACT while the bar is still down, and on at EXTEND before it moves and after the springs raise it (2.10.4)', () => {
    expect(panel({ bar: 1, target: 0 })).toEqual([])
    expect(panel({ bar: 0.02, target: 1, extend: true })).toEqual(['lbar']) // on as the bar starts down
    expect(panel({ bar: 0, target: 0, extend: true })).toEqual(['lbar']) // off the bow with the switch left at EXTEND, which on this jet it does not leave by itself
  })

  it('light SPD BRK off the stop and L BAR extended', () => {
    expect(panel({})).toEqual([])
    expect(panel({ speedbrake: 0.5 })).toEqual(['spdbrk'])
    expect(panel({ bar: 1, extend: true })).toEqual(['lbar'])
  })

  it('show the jammer by the ECM knob: STBY, REC alone at REC, ASPJ ON with REC at XMIT, and XMIT while it radiates', () => {
    expect(panel({ jammer: 'off' })).toEqual([])
    expect(panel({ jammer: 'standby' })).toEqual(['stby'])
    expect(panel({ jammer: 'receive' })).toEqual(['aspj', 'rec'])
    expect(panel({ jammer: 'receive', painted: true })).toEqual(['aspj', 'rec']) // receiving only: it never radiates there
    expect(panel({ jammer: 'transmit' })).toEqual(['aspj', 'rec'])
    expect(panel({ jammer: 'transmit', painted: true })).toEqual(['aspj', 'xmit'])
    expect(panel({ jammer: 'transmit', painted: true, ac: false })).toEqual([])
  })
  it('light GO once the knob\'s test at BIT has run, and nothing while it runs; NO GO has no failure to show', () => {
    expect(panel({ jammer: 'test', tested: 5 })).toEqual([])
    expect(panel({ jammer: 'test', tested: 21 })).toEqual(['go'])
    expect(panel({ jammer: 'test', tested: 21, ac: false })).toEqual([])
    expect(source).toMatch(/\nconst ASPJ_TEST=avionics\.UNITS\.find\(u=>u\.key==="aspj"\)\.seconds;/) // the BIT display's own time for it
  })
  it('light DISP for a second after a dispenser programme runs', () => {
    expect(panel({ dispensed: 0.5 })).toEqual(['disp']); expect(panel({ dispensed: 1.5 })).toEqual([]); expect(panel({})).toEqual([])
  })
  it('light DISP in a replay as the recording had it, not by the replaying jet\'s own dispenser', () => {
    expect(panel({ playback: true, lit: true })).toEqual(['disp'])
    expect(panel({ playback: true, lit: false, dispensed: 0.5 })).toEqual([])
  })
  it('light RCDR ON while the recorder runs: at MAN, or at AUTO out of the navigation master mode, on ac power', () => {
    expect(panel({ taping: 'manual' })).toEqual(['rcdr']); expect(panel({ taping: 'automatic' })).toEqual([]); expect(panel({ taping: 'automatic', master: '9m' })).toEqual(['rcdr'])
    expect(panel({ taping: 'off', master: '9m' })).toEqual([]); expect(panel({ taping: 'manual', ac: false })).toEqual([])
  })

  // The lights are the jammer's cockpit indication: the radar attack format
  // carries no JAM ARM or XMIT text, and a monochrome DDI no amber.
  it('are the jammer\'s indication, with nothing about it on the radar page', () => {
    const start = source.indexOf('function ddi_rdr('), end = source.indexOf('\nfunction ', start + 1)
    expect(start).toBeGreaterThan(0)
    const page = source.slice(start, end)
    expect(page).not.toMatch(/JAM ARM|"XMIT"|jammer_/)
    expect(page).not.toMatch(/#ffc14d/)
  })

  it('light AI for an air intercept radar locked on, as the RWR hears it, and not for a search paint or a missile', () => {
    expect(panel({ contacts: [{ locked: true }] })).toEqual(['ai'])
    expect(panel({ contacts: [{}, {}] })).toEqual([]); expect(panel({ contacts: [{ locked: true, missile: true }] })).toEqual([])
    expect(panel({ contacts: [{ locked: true, age: 1 }] })).toEqual([]) // a lock no longer heard
    expect(panel({ contacts: [{ locked: true }], receiver: false })).toEqual([]); expect(panel({ contacts: [{ locked: true }], ac: false })).toEqual([])
  })
  // A threat engaging us (#241): his STT guiding a round at us, or a round's own seeker. The light flashes.
  it('flash AI for a threat engaging us, lit and dark with the RWR\'s flash, the lock beside it or not', () => {
    expect(panel({ engaged: true, contacts: [{ locked: true }], glance: 0 })).toEqual(['ai'])
    expect(panel({ engaged: true, contacts: [{ locked: true }], glance: 0.5 })).toEqual([])
    expect(panel({ engaged: true, glance: 0 })).toEqual(['ai']) // a seeker on us with the shooter's lock gone
    expect(panel({ engaged: true, glance: 0, receiver: false })).toEqual([])
    expect(panel({ playback: true, alarm: { lock: true, missile: true, engaged: true }, glance: 0.5 })).toEqual([]) // a replay flashes it too
  })

  it('light AI and XMIT in a replay of a recording that carries the lock warning but no contacts', () => {
    const lock = { lock: true, missile: false }
    expect(panel({ playback: true, alarm: lock })).toEqual(['ai'])
    expect(panel({ playback: true, alarm: lock, jammer: 'transmit' })).toEqual(['aspj', 'xmit', 'ai'])
    expect(panel({ playback: true, alarm: { lock: false, missile: true }, jammer: 'transmit' })).toEqual(['aspj', 'xmit']) // a missile's seeker: XMIT, not AI
    expect(panel({ alarm: lock, jammer: 'transmit' })).toEqual(['aspj', 'rec']) // left over once the replay has ended: the live set decides
  })
  it('light XMIT in a replay as the recording says the set radiated, where it says (#221)', () => {
    const lock = { lock: true, missile: false }
    expect(panel({ playback: true, alarm: lock, jammer: 'transmit', radiating: false })).toEqual(['aspj', 'rec', 'ai']) // locked on, the set silent
    expect(panel({ playback: true, jammer: 'transmit', radiating: true })).toEqual(['aspj', 'xmit']) // radiating through its hold with nothing locked on
    expect(panel({ playback: true, jammer: 'receive', radiating: false })).toEqual(['aspj', 'rec'])
  })

  it('kept the gear unit as it was', () => {
    const build = /\nfunction build_lamps\(g\)\{[\s\S]*?g\.userData\.lamps=lamps;/.exec(source)?.[0] ?? ''
    expect(build).toMatch(/lamps\.half=legend\("HALF","#2fd24a"/)
    expect(build).toMatch(/lamps\.full=legend\("FULL","#2fd24a"/)
    expect(build).toMatch(/lamps\.flaps=legend\("FLAPS","#ffc23a"/)
    expect(build).toMatch(/gear\.add\(lamps\.transit,lamps\.nose,lamps\.left,lamps\.right,lamps\.half,lamps\.full,lamps\.flaps\)/)
  })
})

// The HOOK light (NATOPS 2.10.5.1): on while the hook is in transit, out at the
// selected position, on while the hook rests on the deck short of the down
// proximity switch, and any time the hook disagrees with the handle.
interface Hook { hook: number; target: number; grounded?: boolean }
function hooklit(h: Hook): boolean {
  const line = /\n\tlamp_set\(l\.hook,[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!line) throw new Error('HOOK lamp line not found in engine.ts')
  const run = new Function('h', `const ownship={hook:h.hook, hookTarget:h.target, grounded:!!h.grounded};
    const l={hook:{}}, lamp_set=(m,on)=>{ m.on=!!on; }; ${line}
    return l.hook.on;`)
  return run(h) as boolean
}

describe('the HOOK light', () => {
  it('is out with the hook up and latched, or fully down in the air', () => {
    expect(hooklit({ hook: 0, target: 0 })).toBe(false)
    expect(hooklit({ hook: 1, target: 1 })).toBe(false)
    expect(hooklit({ hook: 0, target: 0, grounded: true })).toBe(false)
  })

  it('is on while the hook travels either way', () => {
    expect(hooklit({ hook: 0.5, target: 1 })).toBe(true)
    expect(hooklit({ hook: 0.5, target: 0 })).toBe(true)
    expect(hooklit({ hook: 0.5, target: 0, grounded: true })).toBe(true)
  })

  it('stays on with the hook down on deck, resting short of the down switch', () => {
    expect(hooklit({ hook: 1, target: 1, grounded: true })).toBe(true)
  })

  it('rides the handle node, and the handle reads the selection so the light means disagreement', () => {
    const build = /\nfunction build_lamps\(g\)\{[\s\S]*?g\.userData\.lamps=lamps;/.exec(source)?.[0] ?? ''
    expect(build).toMatch(/const hook=g\.getObjectByName\("LANDING_Gear_Lever_Hook_AN_Hook_569"\), knob=hook&&hook\.getObjectByName\("Object_986"\);/) // the clip moves this node, not its parent; the knob is its second mesh
    expect(build).toMatch(/const b=node_box\(g,knob\);/)
    expect(build).toMatch(/lamps\.hook=legend\("HOOK","#e23b2e",0\.020,0\.012\);/)
    expect(build).toMatch(/hook\.attach\(lamps\.hook\);/)
    expect(source).toMatch(/case "hooklever": f=\(st\.hookTarget\?\?0\)>0\.5\?1:0; break;/)
  })
})

// The caution lights panel (FO-5 item 46): FUEL LO on the feed-tank hardware
// caution, L GEN and R GEN when their generator drops off the line but neither
// in a dual failure (NATOPS 2.5.1.1), FCES with any FCS caution (2.8.4.5.1).
interface Cautions { low?: boolean; spoolL?: number; spoolR?: number; harmL?: number; harmR?: number; jam?: number[]; seat?: boolean; accumulator?: boolean; tie?: boolean; ac?: boolean }
const generators = [/\nconst _generators=[^\n]*\n/, /\nfunction generators\(out\)\{[^\n]*\n/, /\nfunction turning\(out,e\)\{[^\n]*\n/].map((re) => re.exec(source)?.[0] ?? '').join('') + 'const electrics={ switches:[true,true], tie:true };'
const fcs = /\nconst FCS_CHANNELS=[^\n]*\nfunction fcs_jammed\(words\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
// The DDI side of the generators (NATOPS 2.5.1.1): cautions_update's L GEN and R
// GEN captions and its battery state, from the core's spools and harm.
function gencaptions(c: Cautions): { captions: string[]; battery: boolean } {
  const lines = /\n\tconst \[genL,genR\]=core\?generators\(core\):GENERATING[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!lines || !generators) throw new Error('generator captions not found in engine.ts')
  return new Function('c', `const STATE={engine:0, engine_harm:4}, THREE={MathUtils:{clamp:(v,lo,hi)=>Math.min(hi,Math.max(lo,v))}}; ${generators}
    const core=[c.spoolL??0.7, 0, c.spoolR??0.7, 0, c.harmL||0, c.harmR||0], captions=[], buses={ ac:generators(core).some(Boolean) }, fed=()=>true; ${lines} return { captions, battery };`)(c) as { captions: string[]; battery: boolean }
}
function cautionlit(c: Cautions): string[] {
  const block = /\n\t\/\/ the caution lights panel \(#13\)[\s\S]*?lamp_set\(l\.fces,fcs_jammed\(out\)\);\n/.exec(source)?.[0] ?? ''
  if (!block || !generators || !fcs) throw new Error('caution panel block not found in engine.ts')
  const run = new Function('c', `const FUELLO=726, STATE={engine:0, engine_harm:4, jam:6}, THREE={MathUtils:{clamp:(v,lo,hi)=>Math.min(hi,Math.max(lo,v))}}; ${generators}
    ${fcs} const out=[c.spoolL??0.7, 0, c.spoolR??0.7, 0, c.harmL||0, c.harmR||0, 0,0,0,0,0,0,0,0]; for(const ch of c.jam||[]) out[6+ch]=1;
    const ownship={group:{userData:{}}}, cfg={view:'cockpit'}, EMERGENCY_LIGHT=0.5, buses={ ac:c.ac??true, essential:true }, fed=()=>true, battery_switch=()=>false, check_seat=()=>!!c.seat, accumulator_low=()=>!!c.accumulator, ground_power=()=>false; let unpowered=false; electrics.tie=c.tie??true;
    const l={fuello:{},genL:{},genR:{},fces:{},battsw:{},ckseat:{},apuacc:{},gentie:{}}, lamp_set=(m,on)=>{ m.on=!!on; }, fuel_low=()=>!!c.low; ${block}
    return Object.keys(l).filter((k)=>l[k].on);`)
  return run(c) as string[]
}

describe('the caution lights panel', () => {
  it('raises the L GEN or R GEN caution on the DDI with its light, neither in a dual failure, which is the battery (2.5.1.1)', () => {
    expect(gencaptions({})).toEqual({ captions: [], battery: false })
    expect(gencaptions({ spoolL: 0 })).toEqual({ captions: ['L GEN'], battery: false })
    expect(gencaptions({ harmR: 1 })).toEqual({ captions: ['R GEN'], battery: false })
    expect(gencaptions({ spoolL: 0, spoolR: 0 })).toEqual({ captions: [], battery: true })
  })

  it('lights FUEL LO with the FUEL LO state, the feed tanks\' or a fuel low BIT\'s (fuel_low)', () => {
    expect(cautionlit({ low: true })).toEqual(['fuello'])
  })

  it('is dark with FUEL LO out, both engines turning and no jam', () => {
    expect(cautionlit({})).toEqual([])
  })

  it('lights CK SEAT on its condition (2.15.3.5.1, #112)', () => {
    expect(cautionlit({ seat: true })).toEqual(['ckseat'])
  })
  it('lights APU ACC with the APU accumulator low (2.4.2.2)', () => {
    expect(cautionlit({ accumulator: true })).toEqual(['apuacc'])
  })
  it('lights GEN TIE with the bus tie open, and not in a dual generator failure (2.5.1.1)', () => {
    expect(cautionlit({ tie: false })).toEqual(['gentie'])
    expect(cautionlit({ tie: false, ac: false })).toEqual([])
  })

  it('lights the generator whose engine has stopped or died, and neither when both have', () => {
    expect(cautionlit({ spoolL: 0 })).toEqual(['genL'])
    expect(cautionlit({ harmR: 1 })).toEqual(['genR'])
    expect(cautionlit({ spoolL: 0, spoolR: 0 })).toEqual([])
  })

  it('lights FCES for a jammed flight control, and not for a jammed speedbrake, which is not the FCS\'s (2.8.4.5.1, 2.8.4.8)', () => {
    for (const channel of [0, 1, 2, 3, 4, 5]) expect(cautionlit({ jam: [channel] }), String(channel)).toEqual(['fces'])
    expect(cautionlit({ jam: [6] })).toEqual([]) // the speedbrake
    expect(cautionlit({ jam: [7] })).toEqual([]) // reserved
  })

  it('raises the DDI FCS caution on the same flight control channels', () => {
    const line = /\n\tif\(core\)\{ if\(fcs_jams\(core\)>buttons\.jams\) push\("FCS"\);/.exec(source)?.[0] ?? ''
    const jams = /\nfunction fcs_jams\(words\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(line).not.toBe(''); expect(jams).not.toBe('')
    const raised = (channels: number[], reset = 0, restricted = 1) => new Function('channels', 'reset', 'restricted', `const STATE={ jam:0 }, buttons={ jams:reset }; ${fcs} ${jams} const core=[0,0,0,0,0,0,0,0], rows=[], push=(k)=>rows.push(k); for(const c of channels) core[c]=restricted; ${line} } return rows;`)(channels, reset, restricted) as string[]
    expect([raised([4]), raised([6])]).toEqual([['FCS'], []])
    expect([raised([4], 0, 0.3), raised([4], 0, 0.15)]).toEqual([['FCS'], []]) // a channel restricted past a fifth is failed
    expect([raised([4], 1), raised([4, 5], 1)]).toEqual([[], ['FCS']]) // FCS RESET takes it off with the failure standing, and another failure brings it back (2.8.4.5.2)
  })

  // The model's painted caution lenses, their centres in the group frame: each
  // lens's texture centre mapped through the mesh that carries it and the
  // model's placement (scale, yaw and offset, which dev_box confirms node for
  // node), rows top down and left to right.
  const PAINTED = [
    [[6.178, -0.0122, 0.3229], [6.1684, -0.005, 0.3473], [6.159, 0.0021, 0.3713]],
    [[6.1723, -0.0217, 0.3234], [6.1627, -0.0144, 0.3478], [6.1532, -0.0073, 0.3718]],
    [[6.1665, -0.031, 0.3239], [6.1568, -0.0238, 0.3483], [6.1475, -0.0167, 0.3723]],
    [[6.161, -0.0401, 0.3244], [6.1514, -0.0329, 0.3488], [6.1419, -0.0258, 0.3728]],
  ]
  it('lays the twelve lights four by three as FO-5 item 46 does, each on its painted lens', () => {
    const { lamps, cautions } = built()
    const names = [['ckseat', 'apuacc', 'battsw'], ['fcshot', 'gentie', null], ['fuello', 'fces', null], ['genL', 'genR', null]]
    expect(cautions.children.length).toBe(12)
    names.forEach((row, r) => row.forEach((name, c) => {
      const m = cautions.children[r * 3 + c]
      expect(m.userData.text === '', `${r},${c}`).toBe(name === null)
      if (name) expect(lamps[name], name).toBe(m)
      const normal = new THREE.Vector3(0, 0, 1).applyQuaternion(m.quaternion)
      const lens = m.position.clone().addScaledVector(normal, -0.0015)
      expect(lens.distanceTo(new THREE.Vector3(...PAINTED[r][c])), `${r},${c}`).toBeLessThan(0.0006)
    }))
  })

  it('faces each light toward the pilot, its legend upright on the canted panel and a lens in size', () => {
    const { cautions } = built()
    for (const m of cautions.children) {
      const normal = new THREE.Vector3(0, 0, 1).applyQuaternion(m.quaternion), across = new THREE.Vector3(1, 0, 0).applyQuaternion(m.quaternion)
      expect(normal.x).toBeLessThan(-0.7) // aft
      expect(normal.y).toBeGreaterThan(0.4) // up
      expect(normal.z).toBeLessThan(-0.4) // inboard
      expect(across.z).toBeGreaterThan(0.8) // the legend reads outboard
      expect(m.userData.size).toEqual([0.026, 0.0095]) // inside the 27 by 11 mm cell, the painted frame showing between
    }
  })
})

// build_lamps's brow and caution panel blocks, run on three.js with the layout
// constants and a stand-in lens that records its legend and size.
function built(): { lamps: Record<string, THREE.Mesh>; brow: THREE.Object3D; cautions: THREE.Object3D } {
  const constants = ['GLARESHIELD', 'BROW', 'CAUTION_LIGHTS', 'CAUTION_GRID'].map((n) => {
    const m = new RegExp(`\\nconst ${n}=[\\s\\S]*?;\\n`).exec(source)?.[0]
    if (!m) throw new Error(`${n} not found in engine.ts`)
    return m
  }).join('')
  const cut = (from: string, to: string) => {
    const start = source.indexOf(from), end = source.indexOf(to, start)
    if (start < 0 || end < 0) throw new Error(`${from} not found in engine.ts`)
    return source.slice(start, end)
  }
  const place = /\nfunction caution_place\([^\n]*\n/.exec(source)?.[0] ?? ''
  const lines = ['BEZEL', 'BROW_BUTTON'].map((n) => /\nconst [A-Z_]+=[^\n]*\n/.exec(source.slice(source.indexOf(`\nconst ${n}=`)))?.[0] ?? '').join('')
  const brow = cut('\tconst brow=new THREE.Group();', '\tconst handle=')
  const cautions = cut('\t// The caution lights panel (FO-5 item 46', '\t// The emergency instrument light')
  return new Function('THREE', `${constants} ${place} ${lines} const LAYER_OWN=1, lamps={}, g=new THREE.Group(), build_brow=()=>{};
    const legend=(text,colour,w=0.026,h=0.010)=>{ const m=new THREE.Mesh(new THREE.PlaneGeometry(w,h)); m.userData.text=text; m.userData.size=[w,h]; return m; };
    ${brow} ${cautions} return { lamps, brow, cautions };`)(THREE)
}

// The canopy bow lights (FO-5 item 1): LOCK while the radar holds a single
// target track, SHOOT whenever the HUD draws its SHOOT cue, so the bow light
// flashes exactly as the cue does.
function bowlit(stt: number | null, shoot: boolean, mode = 'day', instrument = 0.22): string[] {
  const line = /\n\tlamp_set\(l\.lock,[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!line) throw new Error('bow light line not found in engine.ts')
  const run = new Function('stt', 'shoot', 'mode', 'instrument', `const RADAR={stt}, hud_shoot=shoot, lighting={ mode, instrument };
    const l={lock:{},shoot:{}}, lamp_set=(m,on)=>{ m.on=!!on; }; ${line}
    return Object.keys(l).filter((k)=>l[k].on);`)
  return run(stt, shoot, mode, instrument) as string[]
}

describe('the LOCK and SHOOT lights', () => {
  it('keep the strobe SHOOT light dark with the instrument lights up at night (2.6.2.4)', () => {
    expect(bowlit(7, true, 'nite', 0.62)).toEqual(['lock'])
    expect(bowlit(7, true, 'nite', 0)).toEqual(['lock', 'shoot']) // INST PNL off
    expect(bowlit(7, true, 'day', 0.22)).toEqual(['lock', 'shoot']) // the day wash is not the lights on
  })

  it('follow the single target track and the drawn SHOOT cue', () => {
    expect(bowlit(null, false)).toEqual([])
    expect(bowlit(7, false)).toEqual(['lock'])
    expect(bowlit(7, true)).toEqual(['lock', 'shoot'])
    expect(bowlit(null, true)).toEqual(['shoot'])
  })

  it('take the SHOOT word from every HUD site that draws it, reset each frame', () => {
    expect(source).toMatch(/hud_cue=""; hud_shoot=false;/)
    expect(source.match(/hud_shoot=true/g)?.length).toBe(5) // the AMRAAM cue and the Sidewinder cue, each on the HUD or the helmet, and the gun director
    expect(source).toMatch(/hctx\.fillText\("SHOOT",at\[0\],at\[1\]\); hud_shoot=true; \}/) // the AMRAAM's on the HUD, kept on its field (#243)
    expect(source).toMatch(/hctx\.fillText\("SHOOT",at\[0\],at\[1\]-26\*hud_scale\(\)\); hud_shoot=true; \}/)
    expect(source).toMatch(/hctx\.fillText\("SHOOT",word\[0\],word\[1\]\); hud_shoot=true; \}/) // the Sidewinder's on the HUD, kept on its field (#243)
    expect(source).toMatch(/hctx\.fillText\("SHOOT",at\[0\],at\[1\]-r-16\); hud_shoot=true; \}/)
  })

  it('sit on the arch pendant, LOCK over SHOOT', () => {
    const build = /\nfunction build_lamps\(g\)\{[\s\S]*?g\.userData\.lamps=lamps;/.exec(source)?.[0] ?? ''
    expect(build).toMatch(/const PENDANT=\{ x:6\.033, y:0\.740, z:0\.160, pitch:0\.011 \};/) // the pendant face, measured by panel click
    expect(build).toMatch(/lamps\.lock=legend\("LOCK","#2fd24a",0\.026,0\.010\); lamps\.lock\.position\.set\(0,0,0\);/)
    expect(build).toMatch(/lamps\.shoot=legend\("SHOOT","#2fd24a",0\.026,0\.010\); lamps\.shoot\.position\.set\(0,-PENDANT\.pitch,0\);/)
    expect(build).toMatch(/bow\.children\.forEach\(m=>\{ m\.rotateY\(-Math\.PI\/2\);/)
  })
})

// The emergency instrument light (NATOPS 2.6.2.8): on with both generators off
// the line, when the integral lighting goes dark, so the standby instruments
// stay readable at night. No cockpit control.
interface Power { spoolL?: number; spoolR?: number; view?: string; essential?: boolean; cart?: boolean }
function emergency(p: Power): { unpowered: boolean; intensity: number } {
  const block = /\n\t\{ const \[genL,genR\]=generators\(out\);[\s\S]*?EMERGENCY_LIGHT:0; \}[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!block || !generators) throw new Error('generator block not found in engine.ts')
  const run = new Function('p', `const STATE={engine:0, engine_harm:4}, THREE={MathUtils:{clamp:(v,lo,hi)=>Math.min(hi,Math.max(lo,v))}}; ${generators}
    const out=[p.spoolL??0.7, 0, p.spoolR??0.7, 0, 0, 0];
    const ownship={group:{userData:{emergency:{intensity:0}}}}, cfg={view:p.view||'cockpit'}, EMERGENCY_LIGHT=0.5, buses={ essential:p.essential??true }, fed=()=>true, ground_power=()=>!!p.cart; let unpowered=false;
    const l={genL:{},genR:{}}, lamp_set=(m,on)=>{ m.on=!!on; }; ${block}
    return { unpowered, intensity:ownship.group.userData.emergency.intensity };`)
  return run(p) as { unpowered: boolean; intensity: number }
}
interface Lights { mode: string; instrument: number; consoles: number; flood: number; warn: number }
function lights(tod: string, lights: boolean, unpowered: boolean, turned?: Record<string, number>): Lights {
  const state = /\nconst lighting=\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const fn = /\nfunction lighting_set\(\)\{[\s\S]*?lighting\.warn=[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!state || !fn) throw new Error('lighting_set not found in engine.ts')
  const knob = /\nconst knobs=\{[^\n]*\nfunction knob_level\(k\)\{[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!knob) throw new Error('knob_level not found in engine.ts')
  const flood = /\nconst FLOOD=[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!flood) throw new Error('FLOOD not found in engine.ts')
  const run = new Function('tod', 'lights', 'unpowered', 'turned', `const cfg={tod}, ownship={lights}, travel_at=()=>1; ${knob} Object.assign(knobs,turned||{}); ${flood} ${state} ${fn} lighting_set(); return { ...lighting };`) // the FLOOD switch at COCKPIT
  return run(tod, lights, unpowered, turned) as Lights
}
function backlight(tod: string, on: boolean, unpowered: boolean): number {
  return lights(tod, on, unpowered).instrument
}

describe('the emergency instrument light', () => {
  it('stays off with either generator on the line', () => {
    expect(emergency({})).toEqual({ unpowered: false, intensity: 0 })
    expect(emergency({ spoolL: 0 })).toEqual({ unpowered: false, intensity: 0 })
  })

  it('comes on with both off, in the cockpit view only', () => {
    expect(emergency({ spoolL: 0, spoolR: 0 })).toEqual({ unpowered: true, intensity: 0.5 })
    expect(emergency({ spoolL: 0, spoolR: 0, view: 'hud' })).toEqual({ unpowered: true, intensity: 0 })
  })

  it("stays off with both off on the ground power cart's power, which keeps the integral lighting (#133)", () => {
    expect(emergency({ spoolL: 0, spoolR: 0, cart: true })).toEqual({ unpowered: false, intensity: 0 })
  })

  it('takes the integral backlight down with the generators', () => {
    expect(backlight('day', false, false)).toBe(0.22)
    expect(backlight('night', true, false)).toBe(0.62)
    expect(backlight('night', true, true)).toBe(0)
  })

  it('is a white spot on the ownship layer aimed at the standby cluster, reported by the probe', () => {
    const build = /\nfunction build_lamps\(g\)\{[\s\S]*?g\.userData\.lamps=lamps;/.exec(source)?.[0] ?? ''
    expect(build).toMatch(/const emergency=new THREE\.SpotLight\(0xffffff,0,0\.9,0\.55,0\.6,2\); emergency\.position\.set\(6\.10,0\.34,0\.42\);/)
    expect(build).toMatch(/emergency\.target\.position\.set\(6\.30,0\.13,0\.19\); emergency\.layers\.set\(LAYER_OWN\); g\.add\(emergency\); g\.add\(emergency\.target\);/)
    expect(source).toMatch(/emergency:u\.emergency\?u\.emergency\.intensity:null, backlight:lighting\.instrument, lighting:\{ \.\.\.lighting \},/)
  })
})

// The gear handle light and the landing gear aural (NATOPS 2.10.1.4): the red
// light in the handle is on in transit; on for 15 s it brings the tone; under
// the wheels warning it flashes with the beep; and the warning tone silence
// button latches the tone off until its condition clears.
interface Handle { ext: number; t: number; lit?: number; wheels?: boolean; up?: boolean; harm?: number[] }
function handle(c: Handle): { opacity: number; lit: number; greens: number[] } {
  const block = /\n\tif\(l\.transit\)\{ const locked=[\s\S]*?lamp_set\(l\.right,locked\[2\]\); \}\n/.exec(source)?.[0] ?? ''
  const collapse = /\nconst GEAR_COLLAPSE=[^\n]*\n/.exec(source)?.[0] ?? ''
  const down = /\nfunction handle_down\(st\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!block || !collapse || !down) throw new Error('gear handle light block not found in engine.ts')
  const run = new Function('c', `const ext=c.ext, sim_time=c.t, glance=c.t, wheels_warning=()=>!!c.wheels; let handle_lit=c.lit??-1; ${collapse} ${down}
    const STATE={ gear_harm:0 }, out=c.harm??[0,0,0], ownship={ gearTarget:c.up?1:0 }, buses={ essential:true };
    const lamp_set=(m,on)=>{ m.on=!!on; }, l={transit:{material:{opacity:0}},nose:{},left:{},right:{}}; ${block}
    return { opacity:l.transit.material.opacity, lit:handle_lit, greens:[+!!l.nose.on,+!!l.left.on,+!!l.right.on] };`)
  return run(c) as { opacity: number; lit: number; greens: number[] }
}
function tone(lit: number, t: number, wheels: boolean, silenced: boolean): { tone: boolean; silenced: boolean } {
  const fn = /\nfunction gear_tone\(\)\{[\s\S]*?return due&&!tone_silenced; \}\n/.exec(source)?.[0] ?? ''
  if (!fn) throw new Error('gear_tone not found in engine.ts')
  const run = new Function('lit', 't', 'wheels', 'silenced', `const handle_lit=lit, sim_time=t, wheels_warning=()=>wheels; let tone_silenced=silenced;
    ${fn} const tone=gear_tone(); return { tone, silenced:tone_silenced };`)
  return run(lit, t, wheels, silenced) as { tone: boolean; silenced: boolean }
}

describe('the gear handle light and tone', () => {
  it('lights the handle in transit and remembers when it came on', () => {
    expect(handle({ ext: 0.5, t: 10 })).toMatchObject({ opacity: 1, lit: 10 })
    expect(handle({ ext: 0.5, t: 12, lit: 10 })).toMatchObject({ opacity: 1, lit: 10 })
    expect(handle({ ext: 1, t: 15, lit: 10 })).toMatchObject({ opacity: 0, lit: -1, greens: [1, 1, 1] })
  })

  it('keeps it on with UP selected until the gear is up', () => {
    expect(handle({ ext: 0.5, t: 10, up: true })).toMatchObject({ opacity: 1, greens: [0, 0, 0] })
    expect(handle({ ext: 0.01, t: 20, up: true, lit: 10 })).toMatchObject({ opacity: 0, lit: -1 })
  })

  it('gives each leg its own green, and keeps the handle light on while a folded strut is not down and locked (2.10.1.4, 2.10.1.5)', () => {
    expect(handle({ ext: 1, t: 10, harm: [0, 0.8, 0] })).toEqual({ opacity: 1, lit: 10, greens: [1, 0, 1] })
    expect(handle({ ext: 1, t: 10, harm: [0.75, 0, 0] }).greens).toEqual([0, 1, 1])
    expect(handle({ ext: 1, t: 10, harm: [0, 0, 0.71] }).greens).toEqual([1, 1, 0])
    expect(handle({ ext: 1, t: 10, harm: [0.69, 0.69, 0.69] })).toEqual({ opacity: 0, lit: -1, greens: [1, 1, 1] }) // damaged, still standing
  })

  it('carries the handle light on the handle as it moves', () => {
    const cut = (from: string, to: string) => { const a = source.indexOf(from), b = source.indexOf(to, a); if (a < 0 || b < 0) throw new Error(`${from} not found`); return source.slice(a, b) }
    const lamp = /\n\tconst lamp=\(c,w,h\)=>[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
    const gear = cut('\tconst handle=g.getObjectByName("Gear_handle_483");', '\t// The HOOK light')
    const built = new Function('THREE', `const LAYER_OWN=1, lamps={}, g=new THREE.Group(), node=new THREE.Group(), lever=new THREE.Group();
      node.name="Gear_handle_483"; lever.name="Gear_handle_AN_handle_482"; node.position.set(6.25,0.076,-0.338); node.add(lever); g.add(node); ${lamp}
      const legend=()=>new THREE.Mesh(new THREE.PlaneGeometry(0.016,0.008), new THREE.MeshBasicMaterial()); ${gear}
      g.updateMatrixWorld(true); const rest=lamps.transit.getWorldPosition(new THREE.Vector3());
      lever.rotation.z=0.6; g.updateMatrixWorld(true); const up=lamps.transit.getWorldPosition(new THREE.Vector3());
      return { parent:lamps.transit.parent===lever, name:lamps.transit.name, rest, up, silence:g.userData.silence.parent!==lever };`)(THREE) as { parent: boolean; name: string; rest: THREE.Vector3; up: THREE.Vector3; silence: boolean }
    expect(built.parent).toBe(true)
    expect(built.name).toBe('transitlamp')
    expect(built.rest.toArray().map((v) => Math.round(v * 1000) / 1000)).toEqual([6.23, 0.121, -0.318]) // on the knob at rest, where it was
    expect(built.rest.distanceTo(built.up)).toBeGreaterThan(0.01) // and it travels with the handle
    expect(built.silence).toBe(true) // the rest of the unit stays on the panel
  })

  it('flashes the handle with the beep under the wheels warning', () => {
    expect(handle({ ext: 0, t: 0.2, wheels: true, up: true }).opacity).toBe(1)
    expect(handle({ ext: 0, t: 0.8, wheels: true, up: true }).opacity).toBe(0)
    expect(handle({ ext: 0, t: 0.2, up: true }).opacity).toBe(0)
  })

  it('sounds the tone once the light has been on 15 s, or under the wheels warning', () => {
    expect(tone(10, 24.9, false, false).tone).toBe(false)
    expect(tone(10, 25, false, false).tone).toBe(true)
    expect(tone(-1, 25, true, false).tone).toBe(true)
  })

  it('holds the tone off once silenced, and lets the latch go when the condition clears', () => {
    expect(tone(10, 25, false, true)).toEqual({ tone: false, silenced: true })
    expect(tone(-1, 25, false, true)).toEqual({ tone: false, silenced: false })
  })

  it('drives the horn from the tone, resets on a spawn and offers the button to the dev hook', () => {
    expect(source).toMatch(/\n\t\taudio_horn\(gear_tone\(\)\|\|lamps_testing\);/)
    expect(source).toMatch(/\n\thandle_lit=-1; tone_silenced=false;/)
    expect(source).toMatch(/dev_silence=function\(\)\{ tone_silence\(\); return tone_silenced; \};/)
  })
})

// The MASTER CAUTION light and the warning tone silence button as click
// targets (#20): the light's press is one function the key and the click
// share (NATOPS 2.17.2.1), and the button next to the gear handle has a key
// and a quad in the gear unit.
function caution_press(lit: boolean): { lamp: boolean; restacked: number; dirty: boolean } {
  const fn = /\nfunction caution_press\(\)\{[^\n]*\}\n/.exec(source)?.[0] ?? ''
  if (!fn) throw new Error('caution_press not found in engine.ts')
  const run = new Function('lit', `let caution_lamp=lit, caution_slots=['a'], advisory_slots=['b'], ddi_dirty=false, restacked=0; const cautions_restack=(s)=>{ restacked++; return s; };
    ${fn} caution_press(); return { lamp:caution_lamp, restacked, dirty:ddi_dirty };`)
  return run(lit) as { lamp: boolean; restacked: number; dirty: boolean }
}

describe('the MASTER CAUTION and silence button clicks', () => {
  it('clear the lit light, and pack the slots when it is out', () => {
    expect(caution_press(true)).toEqual({ lamp: false, restacked: 0, dirty: false })
    expect(caution_press(false)).toEqual({ lamp: false, restacked: 2, dirty: true }) // the cautions and the advisory line both
  })

  it('share the press between the key and the click, and count silence presses', () => {
    expect(source).toMatch(/if\(ch===key_of\("caution\.reset"\)\) caution_press\(\);/)
    expect(source).toMatch(/if\(ch===key_of\("tone\.silence"\)\) tone_silence\(\);/)
    expect(source).toMatch(/function tone_silence\(\)\{ tone_silenced=true; tone_presses\+\+; \}/)
    expect(source).toMatch(/targets=\[l\.caution,u\.silence,l\.fireL,l\.fireR\]\.filter\(Boolean\);/)
    expect(source).toMatch(/if\(on\)\{ if\(on\.object===u\.silence\) tone_silence\(\); else if\(on\.object===l\.fireL\|\|on\.object===l\.fireR\)\{[^\n]*\} else caution_press\(\); return; \}/)
  })

  it('seat the button below the gear unit and bind Shift+G with a settings label', () => {
    const build = /\nfunction build_lamps\(g\)\{[\s\S]*?g\.userData\.lamps=lamps;/.exec(source)?.[0] ?? ''
    expect(build).toMatch(/silence\.position\.set\(0,-0\.036,0\); silence\.name="silencebutton"; gear\.add\(silence\); g\.userData\.silence=silence;/)
    const keys = readFileSync(fileURLToPath(new URL('./keys.ts', import.meta.url)), 'utf8')
    expect(keys).toMatch(/'tone\.silence': 'Shift\+KeyG'/)
    const settings = readFileSync(fileURLToPath(new URL('../components/SettingsDialog.tsx', import.meta.url)), 'utf8')
    expect(settings.match(/id: 'tone\.silence',\s*label: msg`Silence gear tone`,\s*group: 'systems'/g)?.length).toBe(1) // one row, which both tabs draw
    expect(/const BUTTONS = new Set\(\[[^\]]*'tone\.silence',/.test(settings)).toBe(true)
  })
})

// The interior lights panel (NATOPS 2.6.2): MODE, INST PNL, CONSOLES, FLOOD,
// CHART and WARN/CAUT as the game sets them from the time of day, the lights
// key and the generators, driving the model's knobs and dimming the lenses.
describe('the interior lights panel', () => {
  it('sets DAY with a dim instrument wash and everything else off by day', () => {
    expect(lights('day', false, false)).toEqual({ mode: 'day', instrument: 0.22, consoles: 0, flood: 0, chart: 0, warn: 1 })
    expect(lights('day', true, false).flood).toBe(0)
  })

  it('sets NITE at night, dims the lenses, and brings the panel, consoles and floods up, whatever the exterior lights master', () => {
    expect(lights('night', false, false)).toEqual({ mode: 'nite', instrument: 0.62, consoles: 1, flood: 1, chart: 1, warn: 0.55 })
    expect(lights('night', true, false)).toEqual(lights('night', false, false))
    expect(lights('day', true, false)).toEqual(lights('day', false, false))
  })

  it('lights the panel\'s placards and gauge atlases from INST PNL, keeping them out of the formation strips\' glow', () => {
    expect(source).toMatch(/if\(!mm\.emissiveMap\|\|instrument_mats\.includes\(mm\)\) return;/)
    expect(source).toMatch(/for\(const mm of instrument_mats\) mm\.emissiveIntensity=level;/)
  })

  it('loses the integral lighting, the consoles and the floods with both generators', () => {
    const dark = lights('night', true, true)
    expect([dark.instrument, dark.consoles, dark.flood]).toEqual([0, 0, 0])
  })

  it('dims every lens by its material colour and every plain lamp\'s own colour, the legendless lenses too (2.6.2.1, 2.17.2.2)', () => {
    const backlight = /\nfunction instrument_backlight\(\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''
    expect(backlight).not.toBe('')
    const run = (warn: number) => new Function('THREE', `let backlight_state=""; const instrument_mats=[], lighting={ instrument:0.3, warn:1 }, lighting_set=()=>{ lighting.warn=${warn}; };
      const g=new THREE.Group(), named=new THREE.Mesh(new THREE.PlaneGeometry(1,1), new THREE.MeshBasicMaterial()), blank=new THREE.Mesh(new THREE.PlaneGeometry(1,1), new THREE.MeshBasicMaterial()), gear=new THREE.Mesh(new THREE.PlaneGeometry(1,1), new THREE.MeshBasicMaterial({ color:0x2fd24a }));
      named.userData.lens={}; blank.userData.lens={}; gear.userData.lit=0x2fd24a; g.add(named,blank,gear); g.userData.lamps={ lbar:named, nose:gear };
      const ownship={ group:g }; ${backlight} instrument_backlight();
      return [named.material.color.r, blank.material.color.r, gear.material.color.getHex()];`)(THREE) as [number, number, number]
    const [named, blank, gear] = run(0.55)
    expect(named).toBeCloseTo(0.55, 6)
    expect(blank).toBeCloseTo(0.55, 6)
    expect(gear).toBe(new THREE.Color(0x2fd24a).multiplyScalar(0.55).getHex())
    expect(run(1)[2]).toBe(0x2fd24a)
    expect(source).toMatch(/g\.userData\.lamps=lamps; backlight_state="";/) // a rebuilt pit takes the level afresh
    const helper = /\n\tconst lamp=\(c,w,h\)=>\{[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
    const quad = new Function('THREE', `${helper} return lamp(0x2fd24a,0.01,0.008);`)(THREE) as THREE.Mesh
    expect(quad.userData.lit).toBe(0x2fd24a) // the gear and flap lamps carry the colour the dimming scales
  })

  it('drives the panel\'s four knobs from where they are turned, lit or not, and its two switches, and dims the lenses by their material colour', () => {
    const rig = /rig:\[[\s\S]*?\{ name:"flaplever"[^\n]*\n/.exec(source)?.[0] ?? ''
    for (const [name, node] of [['instpnl', 'Knob_INSTPNL_RightPanel_AN'], ['consoles', 'Knob_CONSOLES_RIGHTPANEL_AN'], ['flood', 'Knob_FLOOD_RightPanel_AN'], ['warncaut', 'Knob_WARN_CAUT_RightPanel_AN'], ['lttest', 'PEDESTAL_LIGHT_AN']])
      expect(rig, name).toMatch(new RegExp('name:"' + name + '",\\s+track:/\\^' + node + '/i,\\s+drive:"' + name + '"'))
    expect(source).toMatch(/case "instpnl": f=knob_level\("instrument"\); break; case "consoles": f=knob_level\("consoles"\); break; case "flood": f=knob_level\("flood"\); break;/)
    expect(source).toMatch(/case "warncaut": f=knob_level\("warn"\); break;/)
    // the FLOOD COCKPIT/CHART switch sets what the FLOOD knob lights (2.6.2.5); its clip runs CHART-ward from its drawn COCKPIT, so it rests flipped at its drawn end
    expect(rig).toMatch(/name:"floodswitch", track:\/\^Knob_CHART_RightPanel_AN\/i,\s+drive:"travel", flip:true \}/)
    expect(source).toMatch(/const TRAVEL_REST=\{[^\n]*floodswitch:1 \};/)
    expect(source).not.toMatch(/track:\/\^MODE_C_AN[^\n]*drive:"(?!travel)/)
    expect(source).toMatch(/const FLOOD=\{ chart:0, cockpit:1 \};/)
    expect(source).toMatch(/\tchart_light\.intensity=pit\?0\.05\*lighting\.chart:0;/)
    expect(source).toMatch(/if\(\/\^EMISSIVE_LIGHTS\$\/\.test\(mm\.name\|\|""\)\) instrument_mats\.push\(mm\);/)
    expect(source).toMatch(/for\(const l of console_lights\) l\.intensity=pit\?0\.06\*Math\.max\(lighting\.consoles,lighting\.flood\):0;/)
    expect(source).toMatch(/cockpit_flood\.intensity=pit\?0\.12\*lighting\.flood:0;/)
  })
})

// The FIRE warning/extinguisher lights as pushbuttons (NATOPS 2.14.4): a click
// on one, or its key, shuts off that engine's fuel at the feed tank, and the light
// stays in with a barber pole in its guard until it is pushed again.
describe('the FIRE lights as pushbuttons', () => {
  it('shut off and restore an engine\'s fuel, each light its own engine, as the keys do', () => {
    const fn = /\nfunction fire_press\(side\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(fn).not.toBe('')
    const pushes = (sides: number[]) => new Function('sides', `const secured=[false,false]; ${fn} const seen=[]; for(const s of sides){ fire_press(s); seen.push([...secured]); } return seen;`)(sides) as boolean[][]
    expect(pushes([0, 1, 0])).toEqual([[true, false], [true, true], [false, true]])
    expect(source).toMatch(/if\(ch===key_of\("secure\.port"\)\) fire_press\(0\);/)
    expect(source).toMatch(/if\(ch===key_of\("secure\.starboard"\)\) fire_press\(1\);/)
  })

  it('take a click on either FIRE light, but not in a replay', () => {
    expect(source).toMatch(/targets=\[l\.caution,u\.silence,l\.fireL,l\.fireR\]\.filter\(Boolean\);/)
    expect(source).toMatch(/else if\(on\.object===l\.fireL\|\|on\.object===l\.fireR\)\{ if\(!playback\) fire_press\(on\.object===l\.fireL\?0:1\); \}/)
  })

  it('show each light\'s barber pole while it is in, kept out of the lights test and the dimming', () => {
    const line = /\n\t\{ const p=ownship\.group\.userData\.poles; [^\n]*\n/.exec(source)?.[0] ?? ''
    expect(line).not.toBe('')
    const shown = (secured: boolean[]) => new Function('secured', `const poles=[{ visible:false },{ visible:false }], ownship={ group:{ userData:{ poles } } }; ${line} return poles.map((p)=>p.visible);`)(secured) as boolean[]
    expect([shown([true, false]), shown([false, true]), shown([false, false])]).toEqual([[true, false], [false, true], [false, false]])
    // their own group beside the glareshield's, so neither brow.children (the lights test) nor a lens or lamp colour (the dimming) reaches them
    expect(source).toMatch(/guard\.position\.copy\(brow\.position\); g\.add\(guard\); g\.userData\.poles=poles; \}/)
    expect(source).toMatch(/for\(const name of \["fireL","fireR"\]\)\{ const \[y,z,w,h\]=BROW\[name\], m=new THREE\.Mesh\(new THREE\.PlaneGeometry\(w,0\.004\)/) // under the left and right FIRE lenses
    expect(source).toMatch(/m\.position\.set\(-LENS,y-h\/2-0\.0028,z\);/) // inside the guard, between the light and its lower wall
  })
})

// The lights test (NATOPS 2.6.2.11): the LT TEST switch, spring-loaded off,
// lights every warning, caution and advisory light while it is held, and only
// with AC power on the aircraft. lamps_update is run whole against stand-ins,
// one frame per call, with the real lamp_set and lights_test.
describe('the lights test', () => {
  const update = /\nfunction lamps_update\(out\)\{[\s\S]*?\n(?=\/\/ Radar altimeter)/.exec(source)?.[0] ?? ''
  const test = /\nfunction lights_switch\(\)\{[^\n]*\nfunction lights_test\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const set = /\nfunction lamp_set\(m,on\)\{[^\n]*\n[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
  const down = /\nfunction handle_down\(st\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const alarm = /\nfunction rwr_alarm\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const disp = /\nfunction dispenser_lit\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const jam = /\nfunction jammer_lamps\(\)\{[^\n]*\n[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
  interface Light { on: boolean; swaps: number }
  interface Rig { frame(held: boolean): Record<string, Light> }
  const rig = (c: { unpowered?: boolean; playback?: boolean; caution?: boolean; clicked?: number; fire?: boolean; essential?: boolean; batt?: boolean; seat?: boolean; spin?: string; ready?: boolean } = {}): Rig => {
    for (const [name, text] of [['lamps_update', update], ['lights_test', test], ['lamp_set', set], ['handle_down', down], ['rwr_alarm', alarm], ['dispenser_lit', disp], ['jammer_lamps', jam]]) if (!text) throw new Error(name + ' not found in engine.ts')
    return new Function('c', 'countermeasures', `let lamps_testing=false, unpowered=!!c.unpowered, handle_lit=-1, lights_clicked=c.clicked??-Infinity; const playback=c.playback?{}:null, playback_alarm=null, playback_dispensing=false, playback_radiating=null;
      const keys=new Set(), key_of=(a)=>a==="lights.test"?"Shift+KeyL":"None", held=(a)=>keys.has(key_of(a));
      ${test}${set}${down}${alarm}${disp}${jam}
      const lens=()=>{ const m={ userData:{ lens:{ on:"on", off:"off" }, on:false }, swaps:0 }; let map="off"; m.material={ get map(){ return map; }, set map(v){ map=v; m.swaps++; } }; return m; };
      const plain=()=>({ userData:{ lit:0x2fd24a }, material:{ opacity:0 }, swaps:0 });
      const l={}; for(const n of ["fireL","fireR","caution","apufire","go","nogo","stby","disp","rcdr","spdbrk","lbar","aspj","xmit","rec","ai","hook","fuello","genL","genR","fces","lock","shoot","bleedL","bleedR","battsw","ckseat","apuacc","gentie","spin","ready"]) l[n]=lens();
      for(const n of ["transit","nose","left","right","half","full","flaps"]) l[n]=plain();
      const blank=lens(), tested=[...Object.values(l),blank];
      const STATE={extension:0,speedbrake:1,cas:2,jam:3,gear_harm:12}, out=[], own_burn=[0,0], own_burning=false, caution_lamp=!!c.caution, suite=countermeasures.fresh(false), ASPJ_TEST=20, recording=()=>false, accumulator_low=()=>false, electrics={ tie:true }, faces_update=()=>{}, apu_ready=()=>!!c.ready, ground_power=()=>false;
      const RWR={contacts:[], time:0, locked:()=>false, warned:()=>false, engaging:()=>false}, rwr_ai=()=>0, rwr_flash=()=>true, fuel_low=()=>false, fcs_jammed=()=>false, generators=()=>unpowered?[false,false]:[true,true], EMERGENCY_LIGHT=1, cfg={view:"cockpit",tod:"day"}, RADAR={stt:null}, hud_shoot=false;
      const buses={ ac:!unpowered, essential:c.essential??true }, fed=()=>true, battery_switch=()=>!!c.batt, check_seat=()=>!!c.seat, fire_testing=()=>!!c.fire, cabin_feet=null, clock_elapsed=()=>0;
      const wheels_warning=()=>false, sim_time=0, glance=0, GEAR_COLLAPSE=0.7, flap_select=0, spin_switch=c.spin||"norm";
      const bar_switch="retract", ownship={ group:{ userData:{ lamps:l, tested } }, gearTarget:1, barTarget:0, hook:0, hookTarget:0, grounded:false, gauges:{ hyd1:2.83, hyd2:2.83 } };
      ${update}
      return { frame(down){ if(down) keys.add("Shift+KeyL"); else keys.clear(); lamps_update(out);
        const seen={ blank }; Object.assign(seen,l); const r={};
        for(const [n,m] of Object.entries(seen)) r[n]={ on:m.userData.lens?m.userData.on:m.material.opacity>0.5, swaps:m.swaps };
        return r; } };`)(c, countermeasures) as Rig
  }
  const lit = (r: Record<string, Light>) => Object.keys(r).filter((n) => r[n].on).sort()

  it('lights every light while held, those no condition drives and the lens with no legend too', () => {
    const r = rig().frame(true)
    expect(lit(r)).toEqual(Object.keys(r).sort())
    expect(Object.keys(r).length).toBe(38)
  })

  it('lights the three FIRE lights and both BLEEDs through a fire and bleed air test, and BATT SW, CK SEAT and SPN RCVY on their conditions (2.14.5, 2.5.3.3)', () => {
    expect(lit(rig({ fire: true }).frame(false))).toEqual(['apufire', 'bleedL', 'bleedR', 'fireL', 'fireR'])
    expect(lit(rig({ batt: true }).frame(false))).toEqual(['battsw'])
    expect(lit(rig({ seat: true }).frame(false))).toEqual(['ckseat'])
    expect(lit(rig({ spin: 'rcvy' }).frame(false))).toEqual(['spin']) // SPN RCVY with the SPIN switch at RCVY (#141, 2.8.5.6)
    expect(lit(rig({ ready: true }).frame(false))).toEqual(['ready']) // the APU's READY with it up to speed (#133, 2.4.2)
  })

  it('lights nothing with the essential bus dead, the test and the latched MASTER CAUTION included (#116)', () => {
    expect(lit(rig({ essential: false, caution: true, fire: true }).frame(true))).toEqual([])
  })

  it('holds a driven light on through the test rather than putting it out and back each frame', () => {
    const r = rig()
    r.frame(true)
    r.frame(true)
    expect(r.frame(true).fuello.swaps).toBe(1)
  })

  it('puts out what no condition drives on release, and leaves the rest to their conditions', () => {
    const r = rig({ caution: true })
    r.frame(true)
    expect(lit(r.frame(false))).toEqual(['caution'])
  })

  it('does nothing without AC power, or in a replay', () => {
    expect(lit(rig({ unpowered: true }).frame(true))).toEqual([])
    expect(lit(rig({ playback: true }).frame(true))).toEqual([])
    expect(lit(rig().frame(false))).toEqual([])
    expect(lit(rig({ unpowered: true, clicked: -1 }).frame(false))).toEqual([])
  })

  it('runs two seconds from a click on the switch, which a click cannot hold', () => {
    const r = rig({ clicked: -1.9 }).frame(false) // sim_time 0: clicked 1.9 s ago
    expect(lit(r)).toEqual(Object.keys(r).sort())
    expect(lit(rig({ clicked: -2 }).frame(false))).toEqual([])
    expect(lit(rig({ playback: true, clicked: -1 }).frame(false))).toEqual([])
  })

  it('shows TEST on the model\'s LT TEST switch while the test runs, on the ownship only, and starts a fresh jet at OFF', () => {
    const line = /\n\t\tcase "lttest": [^\n]*\n/.exec(source)?.[0] ?? ''
    expect(line).not.toBe('')
    const drive = (on: boolean, own: boolean) => new Function('on', 'own', `const ownship={}, st=own?ownship:{}, lights_switch=()=>on; let f; switch("lttest"){ ${line} } return f;`)(on, own) as number
    expect([drive(true, true), drive(false, true), drive(true, false)]).toEqual([1, 0, 0])
    expect(source).toMatch(/\{ name:"lttest",\s+track:\/\^PEDESTAL_LIGHT_AN\/i,\s+drive:"lttest" \}/)
    expect(source).toMatch(/\n\tlights_clicked=-Infinity;[^\n]*\n\texterior\.landing=/)
  })

  it('tests each lens on the glareshield and the caution panel, those with no legend too, and every other lamp once', () => {
    const line = /\n\tg\.userData\.tested=[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(line).not.toBe('')
    const [a, b, c, d] = ['a', 'b', 'c', 'd'].map((name) => ({ name }))
    const tested = new Function('a', 'b', 'c', 'd', `const g={ userData:{} }, brow={ children:[a,b] }, cautions={ children:[c] }, lamps={ one:a, two:d }; ${line} return g.userData.tested;`)(a, b, c, d) as { name: string }[]
    expect(tested.map((m) => m.name)).toEqual(['a', 'b', 'c', 'd'])
  })

  it('is held on Shift+L, beside the lights key, and offered in the Keys and Buttons tabs', () => {
    const keys = readFileSync(fileURLToPath(new URL('./keys.ts', import.meta.url)), 'utf8')
    expect(keys).toMatch(/'lights\.test': 'Shift\+KeyL'/)
    const settings = readFileSync(fileURLToPath(new URL('../components/SettingsDialog.tsx', import.meta.url)), 'utf8')
    expect(settings.match(/id: 'lights\.test',\s*label: msg`Lights test`,\s*group: 'systems'/g)?.length).toBe(1) // one row, which both tabs draw
    expect(/const BUTTONS = new Set\(\[[^\]]*'lights\.test',/.test(settings)).toBe(true)
  })
})

// The hydraulic pressure indicator (FO-5 item 47, NATOPS 2.7.1): HYD 1 and HYD 2
// on their own pointers, each from its own engine's pump (#150). The model draws
// one needle; the second is that needle copied onto the same pivot at load.
describe('the hydraulic pressure indicator', () => {
  it('reads HYD 1 off the left engine and HYD 2 off the right, each on its own', () => {
    const expression = /\n\t\thyd1:(gL>0\.03\?2\.83:0), hyd2:(gR>0\.03\?2\.83:0),/.exec(source)
    expect(expression).not.toBeNull()
    const read = (gL: number, gR: number) => new Function('gL', 'gR', `return [${expression![1]}, ${expression![2]}];`)(gL, gR) as number[]
    expect([read(0.6, 0.6), read(0, 0.6), read(0.6, 0), read(0, 0)]).toEqual([[2.83, 2.83], [0, 2.83], [2.83, 0], [0, 0]])
  })
  it('draws a second pointer: the model\'s needle copied in place under its own name, which the rig turns for HYD 2', async () => {
    const THREE = await import('three')
    const twins = /\n\t\t\t\tfor\(const twin of spec\.twins\|\|\[\]\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(twins).not.toBe('')
    const scene = new THREE.Group(), dial = new THREE.Group(), needle = new THREE.Group()
    needle.name = 'INSTRUMENT_Needle_HydPressure_AN_HydPressure_529'
    needle.add(new THREE.Mesh(new THREE.BufferGeometry()))
    needle.rotation.z = 0.4
    dial.add(needle); scene.add(dial)
    const spec = { twins: [{ node: 'INSTRUMENT_Needle_HydPressure_AN_HydPressure_529', name: 'INSTRUMENT_Needle_HydPressure_HYD2' }] }
    new Function('gltf', 'spec', twins)({ scene }, spec)
    const twin = scene.getObjectByName('INSTRUMENT_Needle_HydPressure_HYD2')
    expect(twin?.parent).toBe(dial)
    expect(twin?.rotation.z).toBeCloseTo(0.4)
    expect(twin?.children).toHaveLength(1)
    expect(source).toMatch(/twins:\[\{ node:"INSTRUMENT_Needle_HydPressure_AN_HydPressure_529", name:"INSTRUMENT_Needle_HydPressure_HYD2" \}\]/)
    expect(source).toMatch(/\{ name:"hyd1", +node:"INSTRUMENT_Needle_HydPressure_AN_HydPressure_529", axis:"z", gauge:"hyd1" \}/)
    expect(source).toMatch(/\{ name:"hyd2", +node:"INSTRUMENT_Needle_HydPressure_HYD2", +axis:"z", gauge:"hyd2" \}/)
  })
})

// build_brow (#140): the glareshield's faces over their paint - each light panel's plate and its grid's frame, the
// push-button lights' bodies and the FIRE lights' guards - and the face of the HUD's body over the UFC. Run on three.js
// with the layout as engine.ts declares it, and two stand-in FIRE lenses.
describe('the glareshield\'s faces (#140)', () => {
  const decl = (name: string) => { const m = new RegExp(`\\nconst ${name}=[\\s\\S]*?\\n(?=\\S)`).exec(source); if (!m) throw new Error(`${name} not found in engine.ts`); return m[0] }
  const lift = (name: string) => { const start = source.indexOf(`function ${name}(`); const rest = source.slice(start); const end = /\n(?=\S)/.exec(rest.slice(1)); return end ? rest.slice(0, end.index + 1) : rest }
  const tables = ['BROW', 'BROW_EDGE', 'BROW_BUTTON', 'HUD_FACE', 'BEZEL', 'CENTRE_LEVER', 'CENTRE_COLOURS'].map(decl).join('')
  const run = () => new Function('THREE', 'RoundedBoxGeometry', 'mergeGeometries', `const D2R=Math.PI/180, LAYER_OWN=1; ${tables} ${lift('centre_lever')} ${lift('build_brow')}
    const lens=()=>{ const m=new THREE.Mesh(new THREE.PlaneGeometry(0.01,0.01)); m.userData.rest=-0.005; m.position.x=-0.005; return m; };
    const lamps={ fireL:lens(), fireR:lens() }, g=new THREE.Group(); build_brow(g,lamps); g.updateMatrixWorld(true);
    return { g, lamps, fires:g.userData.fires, layout:{ BROW, BROW_EDGE, BROW_BUTTON, BROW_GUARD, HUD_FACE, BEZEL } };`)(THREE, RoundedBoxGeometry, mergeGeometries) as {
    g: THREE.Group; lamps: Record<string, THREE.Mesh>; fires: { lens: THREE.Mesh; body: THREE.Mesh }[]
    layout: { BROW: typeof B; BROW_EDGE: { inner: { left: number; right: number }; bottom: number; outline: number[][] }; BROW_BUTTON: number; BROW_GUARD: { wall: number; height: number }; HUD_FACE: { x: number; y: number[]; z: number[]; toggle: number[]; knob: number[] }; BEZEL: { lift: number } } }
  const b = run(), { BROW, BROW_EDGE, BROW_BUTTON, BROW_GUARD, HUD_FACE } = b.layout
  // what a sightline square to the panel, from in front of it, meets first at [y, z]
  const hit = (y: number, z: number) => {
    const ray = new THREE.Raycaster(new THREE.Vector3(6.0, y, z), new THREE.Vector3(1, 0, 0)); ray.layers.enableAll()
    const h = ray.intersectObject(b.g, true)[0]
    return h ? { name: h.object.name, x: Math.round(h.point.x * 1e5) / 1e5 } : null
  }
  const at = (depth: number, x = BROW.x) => Math.round((x - depth) * 1e5) / 1e5
  const rows = [0, 1, 2, 3, 4, 5].map((r) => BROW.top - r * BROW.pitch)
  // the face's outline on one side, [z, y], and whether a point lies inside it
  const outline = (side: 'left' | 'right') => { const s = side === 'left' ? -1 : 1, inner = BROW_EDGE.inner[side]
    return [[s * inner, BROW_EDGE.bottom], [s * inner, BROW_EDGE.outline[0][1]], ...BROW_EDGE.outline.map(([z, y]) => [s * z, y])] }
  const inside = (poly: number[][], [z, y]: number[]) => { let n = false
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) { const [zi, yi] = poly[i], [zj, yj] = poly[j]; if (yi > y !== yj > y && z < ((zj - zi) * (y - yi)) / (yj - yi) + zi) n = !n }
    return n }

  it('frames each grid\'s lenses on the plate, and covers each panel\'s paint to its outline and no further', () => {
    for (const side of ['left', 'right'] as const) for (const y of rows) for (const z of BROW[side]) expect(hit(y, z), `${side} ${y} ${z}`).toEqual({ name: 'brow.frames', x: at(0.0005) }) // the frame a tenth of a millimetre over the plate
    for (const [y, z] of [[0.53, -0.12], [0.47, -0.235], [0.48, -0.20], [0.53, 0.12], [0.47, 0.235], [0.48, 0.20]]) expect(hit(y, z), `${y} ${z}`).toEqual({ name: 'brow.plates', x: at(0.0004) })
    for (const [y, z] of [[0.545, -0.13], [0.515, -0.235], [0.48, -0.25], [0.545, 0.13], [0.515, 0.235], [0.48, 0.25]]) expect(hit(y, z), `${y} ${z}`).toBeNull() // past the chamfer's edge, or beyond the panel
    for (const side of ['left', 'right'] as const) for (const y of rows) for (const z of BROW[side]) {
      const [w, h] = BROW.lens
      for (const [dy, dz] of [[-1, -1], [-1, 1], [1, -1], [1, 1]]) expect(inside(outline(side), [z + (dz * w) / 2, y + (dy * h) / 2]), `${side} lens ${y} ${z}`).toBe(true)
    }
  })

  it('stands MASTER CAUTION, APU FIRE and the FIRE lights on bodies, the FIRE lights inside guards, all on the face', () => {
    for (const name of ['caution', 'apufire', 'fireL', 'fireR'] as const) {
      const [y, z, w, h] = BROW[name], side = z < 0 ? 'left' : 'right'
      expect(hit(y, z), name).toEqual({ name: name.startsWith('fire') ? 'brow.fire' : 'brow.buttons', x: at(0.0004 + BROW_BUTTON) })
      for (const [dy, dz] of [[-1, -1], [-1, 1], [1, -1], [1, 1]]) expect(inside(outline(side), [z + (dz * w) / 2, y + (dy * h) / 2]), `${name} corner`).toBe(true)
    }
    for (const name of ['fireL', 'fireR'] as const) {
      const [y, z, w, h] = BROW[name], wall = z + w / 2 + 0.001 + BROW_GUARD.wall / 2
      expect(hit(y, wall), `${name} guard`).toEqual({ name: 'brow.guards', x: at(0.0004 + BROW_GUARD.height) }) // its side wall, standing past the light
      expect(hit(y - h / 2 - 0.0028, z), `${name} pole`).toEqual({ name: 'brow.plates', x: at(0.0004) }) // the barber pole's place, open between the light and the wall below it
      expect(hit(y - h / 2 - 0.0055 - BROW_GUARD.wall / 2, z), `${name} lower wall`).toEqual({ name: 'brow.guards', x: at(0.0004 + BROW_GUARD.height) })
    }
  })

  it('sinks a pushed FIRE light into its guard, lens and body, and lifts it back out', () => {
    const line = /\n\t\{ const f=ownship\.group\.userData\.fires; [^\n]*\n/.exec(source)?.[0] ?? ''
    expect(line).not.toBe('')
    const press = (secured: boolean[]) => { new Function('ownship', 'secured', 'BROW_TRAVEL', line)({ group: { userData: { fires: b.fires } } }, secured, 0.002)
      return b.fires.map((f) => [Math.round(f.lens.position.x * 1e4) / 1e4 + 0, Math.round(f.body.position.z * 1e4) / 1e4 + 0]) }   // + 0: no negative zero
    expect(press([true, false])).toEqual([[-0.003, -0.002], [-0.005, 0]]) // the left in by 2 mm, the right out
    expect(press([false, false])).toEqual([[-0.005, 0], [-0.005, 0]])
    expect(b.fires.map((f) => f.lens)).toEqual([b.lamps.fireL, b.lamps.fireR])
    expect(source).toMatch(/\nconst BROW_TRAVEL=0\.002;/)
  })

  it('lays the face of the HUD\'s body over its paint, with its toggle down and its knob', () => {
    const [y0, y1] = HUD_FACE.y, [z0, z1] = HUD_FACE.z
    for (const [y, z] of [[(y0 + y1) / 2, 0], [y0 + 0.002, z0 + 0.002], [y1 - 0.002, z1 - 0.002]]) expect(hit(y, z), `${y} ${z}`).toEqual({ name: 'brow.plates', x: at(0.0004, HUD_FACE.x) })
    const [ky, kz] = HUD_FACE.knob, [ty, tz] = HUD_FACE.toggle
    expect(hit(ky - 0.003, kz)).toEqual({ name: 'brow.knobs', x: at(0.0004 + 0.006, HUD_FACE.x) })
    expect(hit(ty + 0.0035, tz)?.name).toBe('brow.nuts')
    const lever = b.g.getObjectByName('brow.lever') as THREE.Mesh, tip = lever.localToWorld(new THREE.Vector3(0, 0, 0.012))
    expect(tip.y).toBeLessThan(ty - 0.004) // thrown down
  })

  it('draws on the ownship\'s cockpit layer, out of the pit\'s raycasts, and is built with the lenses', () => {
    let count = 0
    b.g.traverse((o) => { if ((o as THREE.Mesh).isMesh) { count++; expect(o.userData.overlay, o.name).toBe(true); expect(o.layers.mask, o.name).toBe(1 << 1) } })
    expect(count).toBe(6 + 2 + 2) // plates, frames, button bodies, guards, nuts and knobs; the two FIRE bodies; the lever and the pointer
    expect(source).toMatch(/\tg\.add\(brow\); build_brow\(g,lamps\);/)
  })
})
