// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import * as THREE from 'three'
import { declutter_load, overlay_load, overlay_shows, ring } from './views'
import cockpit from '../assets/fa18c-cockpit.json'

// The recording's View channel (#70): "the view zoomed in with no input" could
// not be checked against anything, because nothing recorded the view, its zoom
// or what moved them. Every change is now noted with its source and drained
// into the ownship's samples. engine.ts cannot be imported (WebGL at module
// scope), so the functions are lifted as text and run with stand-ins.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = source.indexOf(`function ${name}(`)
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  if (!end) return rest
  const cut = end.index + 1
  return rest.startsWith('\n}', cut) ? rest.slice(0, cut + 2) : rest.slice(0, cut) // a closing brace on its own line is the function's
}
// line returns the one source line holding a fragment
function line(fragment: string): string {
  const lines = source.split('\n').filter((l) => l.includes(fragment))
  expect(lines, fragment).toHaveLength(1)
  return lines[0]
}

type Rig = { events: string[]; zoom: number; view: string; padlocked: boolean; head: number[]; dist: number; overlay: string; declutter: number; watch: unknown; flyby: unknown; rewatch: boolean; map: unknown[]; pan: number[] }
// rig runs a body in the HUD view at 1x, the HUD view's saved zoom 1.38 and
// the chase view's 1, with the clock at 12.34 s and the wall clock (clock, ms)
// at 0
function rig(body: string): Rig {
  return new Function('THREE', 'overlay_load', 'declutter_load', `let sim_time=12.34, running=true, padlocked=false, look_home=false, head_az=0, head_el=0, overlay="full", declutter=2, watch=null;
    let zoom_target=1, view_zoom=1, zoom_save=0, zoom_pending=null, view_events=[], zoom_wheel=0, game_paused=false, dt=1/60;
    const cfg={ view:"hud", zoom_hud:1.38, zoom_chase:1, ddi:"left" }, HUD_FIELD=60, on_config=null, window={ setTimeout:()=>1 }, clearTimeout=()=>{};
    let ddi_view_last=0, cam_psi=0, cam_az=0, cam_el=0, cam_dist=0, flyby_pos=null, hist_valid=true;
    let clock=0, crash_t=0, target={}, rewatch=false;
    let look_deck=false; const performance={ now:()=>clock }, look_target=()=>target, look_landing=()=>null;
    const pit_station=null, ownship={ fwd:{x:0,z:1} }, cockpit_hidden=()=>{}, cockpit_fitted=()=>true, ddi_open=()=>{}, ddi_range=()=>{}, DDI_ORDER=["left","right","center"], ddi_focus=()=>cfg.ddi, ddi_next=(d)=>({ left:"right", right:"center", center:"left" })[d], ddi_state={}, DDI_PAGES={};
    ${line('const looks=')}
    ${line('const zoom_held=')}
    ${line('const CHASE_NEAR=')}
    ${line('let chase_from=')}
    ${line('const PEEK=')}
    ${line('let peek=null;')}
    let map_px=0, map_pz=0, map_open=false; const map_el={ style:{} }, map_resize=()=>{}, globe_show=(on)=>{ map_open=on; };
    ${line('let map_from=null;')}
    ${['view_note', 'view_field', 'zoom_floor', 'zoom_recall', 'zoom_persist', 'zoom_to', 'zoom_step', 'chase_zoom', 'latch', 'set_view', 'view_reset', 'views_fresh', 'peek_press', 'peek_release', 'view_leave', 'view_return', 'map_show', 'map_toggle', 'look_acquire'].map(lift).join('\n')}
    ${body}
    return { events:view_events, zoom:zoom_target, view:cfg.view, padlocked, head:[head_az, head_el], dist:cam_dist, overlay, declutter, watch, flyby:flyby_pos, rewatch, map:[map_open, map_el.style.display], pan:[map_px, map_pz] };`)(THREE, overlay_load, declutter_load) as Rig
}

describe('the View channel', () => {
  it('opens each match on the view and zoom it began with, and drops what came before', () => {
    const start = line('view_events.length=0; view_note("view",cfg.view,"start")')
    const s = rig(`view_note("view","chase","key"); zoom_target=zoom_recall(cfg.view); view_zoom=zoom_target; ${start}`)
    expect(s.events).toEqual(['12.3|view|hud|start', '12.3|zoom|1.38|start'])
  })

  it('notes a zoom notch with its source', () => {
    expect(rig('zoom_step(1,"key");').events).toEqual(['12.3|zoom|1.18|key'])
    expect(rig('zoom_step(-1,"stick");').events).toEqual(['12.3|zoom|0.85|stick'])
  })

  it('folds a zoom that keeps moving from one source into its pending entry', () => {
    const s = rig('zoom_step(1,"stick"); sim_time=12.4; zoom_step(1,"stick");')
    expect(s.events).toEqual(['12.4|zoom|1.39|stick'])
  })

  it('keeps zooms from different sources apart, and a zoom drained to a sample', () => {
    expect(rig('zoom_step(1,"key"); zoom_step(1,"stick");').events).toHaveLength(2)
    expect(rig('zoom_step(1,"key"); view_events.splice(0); zoom_step(1,"key");').events).toEqual(['12.3|zoom|1.39|key'])
  })

  it('notes nothing when the zoom cannot move: at its limit, or outside a match', () => {
    expect(rig('zoom_target=4; zoom_step(1,"key");').events).toEqual([])
    expect(rig('running=false; zoom_step(1,"key");').events).toEqual([])
  })

  it('names the wheel, the held keys and a zoom axis as the sources of their zooms', () => {
    expect(line('zoom_to(zoom_target*Math.pow(1.5,notch),')).toContain('zoom_to(zoom_target*Math.pow(1.5,notch),"wheel")')
    expect(line('zoom_to(zoom_target*Math.pow(2.4,sweep),')).toContain('zoom_to(zoom_target*Math.pow(2.4,sweep),"key")')
    const axis = line('zoom_to(zoom_target*Math.pow(3,zoom_wheel*4*dt),')
    const s = rig(`zoom_wheel=0.5; for(let i=0;i<30;i++){ sim_time+=1/60; ${axis}\n}`) // the line ends in a comment
    expect(s.events).toHaveLength(1)
    expect(s.events[0]).toBe('12.8|zoom|3.00|axis') // half the axis for half a second: 3 to the power 0.5 x 4 x 0.5
  })

  it('notes a view switch and the zoom the new view recalls', () => {
    expect(rig('set_view("chase","key"); set_view("hud","stick");').events).toEqual([
      '12.3|view|chase|key',
      '12.3|view|hud|stick',
      '12.3|zoom|1.38|view',
    ])
  })

  it('notes nothing for a press of the view already shown, and the display a DDI re-press picks', () => {
    expect(rig('set_view("hud","key");').events).toEqual(['12.3|zoom|1.38|view'])
    expect(rig('zoom_target=1.38; set_view("hud","key");').events).toEqual([])
    expect(rig('set_view("ddi","key"); view_events.splice(0); set_view("ddi","key");').events).toEqual(['12.3|display|right|key'])
  })

  it('notes a reset, the padlock it lets go and the zoom it restores', () => {
    expect(rig('zoom_target=1.38; padlocked=true; view_reset("stick");').events).toEqual([
      '12.3|padlock|off|stick',
      '12.3|reset|hud|stick',
      '12.3|zoom|1.00|reset',
    ])
  })

  it('takes its sources from the key handler: the keyboard, or a stick button replayed as a key', () => {
    expect(line('source=e.isTrusted?"key":"stick"')).toContain('const ch=(e.shiftKey?"Shift+":"")+k, source=e.isTrusted?"key":"stick";')
    for (const call of [
      'set_view("cockpit",source)',
      'else set_view("hud",source)',
      'set_view("ddi",source)',
      'set_view("chase",source)',
      'set_view("flypast",source)',
      'weapon_press(source)',
      'overlay_press(source)',
      'set_view(cfg.view==="cockpit"?"hud":"cockpit",source)',
      'view_reset(source)',
      'look_press(source)',
      'zoom_step(1,source)',
      'zoom_step(-1,source)',
      'map_toggle(source)',
    ])
      expect(source, call).toContain(call)
    expect(source).toContain('if(down) zoom_step(action==="zoom.in"?1:-1,"stick")')
    expect(source).toContain('if(action==="view") set_view(cfg.view==="cockpit"?"hud":"cockpit","stick")')
    expect(source).toContain('set_view("hud","start");   // every mission starts in HUD view')
  })

  it('drains into the ownship sample on a frame the recorder keeps', () => {
    expect(source).toContain('...(due&&view_events.length?{view:view_events.splice(0).join(";")}:{}),')
  })
})

// Each first-person view keeps its own look direction for the flight (#115): looking round the cockpit and
// switching to the HUD view finds the HUD view's head where it was left, and switching back finds the
// cockpit's. A new flight starts both ahead; the reset key recentres only the view it is pressed in.
describe('the look direction', () => {
  it('is kept per first-person view across a switch', () => {
    const s = rig(`head_az=0.5; head_el=0.1;   // looking left and up in the HUD view
      set_view("cockpit","key"); const entered=[head_az, head_el];
      head_az=-0.3; head_el=-0.2;   // down and right in the cockpit
      set_view("hud","key"); const back=[head_az, head_el];
      set_view("cockpit","key"); view_events.splice(0, view_events.length, entered.join("|"), back.join("|"));`)
    expect(s.events).toEqual(['0|0', '0.5|0.1']) // the cockpit starts ahead; the HUD view comes back where it was left
    expect(s.head).toEqual([-0.3, -0.2]) // and the cockpit where it was left
  })
  it('stays where it was through a view that is not first person', () => {
    expect(rig('set_view("cockpit","key"); head_az=0.4; set_view("ddi","key"); set_view("cockpit","key");').head).toEqual([0.4, 0])
    expect(rig('set_view("cockpit","key"); head_az=0.4; set_view("chase","key"); head_az=2; set_view("cockpit","key");').head).toEqual([0.4, 0])
  })
  it('recentres only the view the reset key is pressed in', () => {
    const s = rig(`head_az=0.5; set_view("cockpit","key"); head_az=-0.3; view_reset("key"); set_view("hud","key");`)
    expect(s.head).toEqual([0.5, 0])
  })
  it('keeps a head that was easing home as home', () => {
    expect(rig('set_view("cockpit","key"); head_az=0.2; look_home=true; set_view("hud","key"); set_view("cockpit","key");').head).toEqual([0, 0])
  })
  it('starts each flight ahead in both views', () => {
    expect(line('const looks=')).toMatch(/^const looks=\{ hud:\{ az:0, el:0 \}, cockpit:\{ az:0, el:0 \} \};/)
    expect(source.indexOf('const looks=')).toBeGreaterThan(source.indexOf('export function startGame(')) // built afresh with each flight
  })
})

describe('each match start (#138)', () => {
  // a match flown: the cockpit turned and zoomed to 2.5x, the HUD view turned and zoomed to 2x, ending in the cockpit
  const flown = 'set_view("cockpit","key"); head_az=0.4; head_el=0.1; zoom_to(2.5,"key"); set_view("hud","key"); head_az=-0.2; zoom_to(2,"key"); cfg.zoom_hud=2; set_view("cockpit","key");'

  it('turns both first-person views ahead again', () => {
    const s = rig(`${flown} views_fresh(); const cockpit=[head_az, head_el]; set_view("hud","key"); view_events.splice(0, view_events.length, cockpit.join("|"));`)
    expect(s.events).toEqual(['0|0'])
    expect(s.head).toEqual([0, 0])
  })

  it('starts the cockpit at 1x and keeps the HUD view\'s zoom', () => {
    expect(rig(`${flown} views_fresh();`).zoom).toBe(1)
    expect(rig(`${flown} views_fresh(); set_view("hud","key");`).zoom).toBe(2)
    expect(rig(`${flown} set_view("hud","key"); views_fresh();`).zoom).toBe(2) // a match starting in the HUD view
  })

  it("opens on the HUD view's overlay and the HUD's reject switch as saved, a bare overlay as the clean HUD (#260)", () => {
    expect(rig('views_fresh();')).toMatchObject({ overlay: 'edge', declutter: 0 }) // nothing saved: without the panel, at NORM
    expect(rig('cfg.overlay="bare"; cfg.declutter=1; views_fresh();')).toMatchObject({ overlay: 'clean', declutter: 1 })
  })

  it('keeps the cockpit\'s zoom through the match without saving it', () => {
    const s = rig('window.setTimeout=(f)=>{ f(); return 1; }; set_view("cockpit","key"); zoom_to(2.5,"key"); set_view("hud","key"); set_view("cockpit","key"); view_events.splice(0, view_events.length, String(cfg.zoom_cockpit));')
    expect(s.zoom).toBe(2.5)
    expect(s.events).toEqual(['undefined'])
    expect(rig('window.setTimeout=(f)=>{ f(); return 1; }; zoom_to(1.6,"key"); view_events.splice(0, view_events.length, String(cfg.zoom_hud));').events).toEqual(['1.6']) // where the HUD view's is saved
  })

  it('runs at every match start: a new flight, and a joust\'s match-starting respawn in the flight already running', () => {
    expect(source).toMatch(/on_config=onConfig\|\|null; on_over=onOver\|\|null; views_fresh\(\);/)
    expect(source).toMatch(/case "respawn": fallen\.delete\(slot\);\n\t\tif\(net&&slot===net\.slot\)\{ if\(net_waiting\) views_fresh\(\);/)
  })

})

// A glance at the displays (#332): the displays key switches head-down at
// once; held past PEEK and let go, it returns to the view it came from as that
// view was; a tap stays head-down. clock is the wall clock, in ms.
describe('a glance at the displays', () => {
  const hold = (code = 'Digit3', source = 'key', ms = 500) => `peek_press("${code}","${source}"); clock+=${ms}; peek_release("${code}","${source}");`
  it('returns from a hold to the HUD view, its look, zoom and overlay as they were', () => {
    const s = rig(`head_az=0.3; head_el=-0.1; overlay="clean"; zoom_to(2,"key"); view_events.splice(0); ${hold()}`)
    expect(s).toMatchObject({ view: 'hud', head: [0.3, -0.1], zoom: 2, overlay: 'clean' }) // the zoom made just before it, inside the save's debounce
    expect(s.events).toEqual(['12.3|view|ddi|key', '12.3|zoom|1.00|view', '12.3|view|hud|key', '12.3|zoom|2.00|view'])
  })
  it('stays head-down on a tap, as the key always has', () => {
    expect(rig(hold('Digit3', 'key', 399)).view).toBe('ddi')
    expect(rig(hold('Digit3', 'key', 400)).view).toBe('hud')
  })
  it('returns to the cockpit view from a hold there, its head where it was', () => {
    const s = rig(`set_view("cockpit","key"); head_az=0.4; head_el=0.1; ${hold()}`)
    expect(s).toMatchObject({ view: 'cockpit', head: [0.4, 0.1] })
  })
  it('returns nowhere once another view is chosen during the hold', () => {
    expect(rig(`peek_press("Digit3","key"); set_view("chase","key"); clock+=500; peek_release("Digit3","key");`).view).toBe('chase')
    expect(rig(`set_view("cockpit","key"); peek_press("Digit3","key"); set_view("hud","key"); clock+=500; peek_release("Digit3","key");`).view).toBe('hud') // 2 pressed while 3 is held
    expect(rig(`peek_press("Digit3","key"); set_view("ddi","key"); clock+=500; peek_release("Digit3","key");`).view).toBe('ddi') // the display stepped
  })
  it('steps the display when pressed head-down, and holds nothing', () => {
    const s = rig(`set_view("ddi","key"); view_events.splice(0); ${hold()}`)
    expect(s.view).toBe('ddi')
    expect(s.events).toEqual(['12.3|display|right|key'])
  })
  it('returns only on the release of the key that was pressed', () => {
    expect(rig(`peek_press("Digit3","key"); clock+=500; peek_release("Digit4","key");`).view).toBe('ddi')
  })
  it('works the same from a stick button, which arrives as its key, and records the stick', () => {
    const s = rig(hold('KeyQ', 'stick'))
    expect(s.view).toBe('hud')
    expect(s.events.filter((e) => e.includes('|view|'))).toEqual(['12.3|view|ddi|stick', '12.3|view|hud|stick'])
  })
  it('takes the padlock up again, the target still there', () => {
    const away = `padlocked=true; peek_press("Digit3","key"); latch(false,"auto"); look_home=true; clock+=500;`   // head-down, the frame lets the padlock go
    const s = rig(`${away} peek_release("Digit3","key");`)
    expect(s.padlocked).toBe(true)
    expect(s.events.slice(-1)).toEqual(['12.3|padlock|on|key'])
    expect(rig(`${away} target=null; peek_release("Digit3","key");`).padlocked).toBe(false)
    expect(rig(`${away} crash_t=1; peek_release("Digit3","key");`).padlocked).toBe(false)
  })
  it('returns the weapon view to its weapon and the flypast to its point', () => {
    expect(rig(`cfg.view="weapon"; watch={ key:"m0" }; ${hold()}`)).toMatchObject({ view: 'weapon', watch: { key: 'm0' }, rewatch: true }) // taken up as after a seek: the weapon if it still flies, else the foremost
    expect(rig(`set_view("flypast","key"); flyby_pos={ x:1, y:2, z:3 }; ${hold()}`)).toMatchObject({ view: 'flypast', flyby: { x: 1, y: 2, z: 3 } })
  })
  it('is wired to the displays key, its release whatever its source, a replay included, and forgotten out of focus', () => {
    expect(line('if(ch===key_of("view.displays"))')).toContain('if(ch===key_of("view.displays")) peek_press(k,source);')
    const start = source.indexOf('addEventListener("keyup",'), end = source.indexOf('addEventListener("pagehide",')
    expect(start).toBeGreaterThan(0)
    const listeners = source.slice(start, end)
    const heard = new Function(`const keys=new Set(["Digit3","Shift+Digit3","Space"]), radio_held=new Set(["KeyQ"]), chord_first=new Set(["Space"]), signal=null, released=[], handlers={};
      let peek={ code:"Digit3" };
      const peek_release=(code,source)=>released.push([code,source]), addEventListener=(type,f)=>{ handlers[type]=f; };
      ${lift('chord_up')}
      ${listeners}
      handlers.keyup({ code:"Digit3", isTrusted:false }); const after=[...keys]; handlers.keyup({ code:"Digit3", isTrusted:true });
      handlers.blur(); return { released, after, peek, left:[...keys, ...radio_held, ...chord_first] };`)() as { released: string[][]; after: string[]; peek: unknown; left: string[] }
    expect(heard.released).toEqual([['Digit3', 'stick'], ['Digit3', 'key']])
    expect(heard.after).toEqual(['Space'])
    expect(heard.left).toEqual([]) // out of focus every key is let go: a trigger pressed with Shift reads as the trigger on its next press
    expect(heard.peek).toBeNull()
    expect(listeners).not.toContain('playback') // a replay's release as a flight's: its press is one of the keys a replay answers (watching)
    expect(source).toMatch(/return \["view\.cockpit","view\.hud","view\.displays",/)
  })
})

// The map is a view as the others are: any view's key leaves it, and its own,
// pressed again, goes back to the view it was opened from.
describe('the map view', () => {
  // keys presses keys in turn, from the view given, through the key handler's own lines for the views and the map
  const handler = () => source.slice(source.indexOf('\t\tif(!scenario){\n'), source.indexOf('\t\tif(ch===key_of("view.reset"))'))
  const keys = (view: string, pressed: string[], before = '') => rig(`const scenario=false, playback=null, key_of=(a)=>a, pit_press=(a)=>view_events.push(a), overlay_press=()=>view_events.push("overlay"), page_press=()=>view_events.push("page"), weapon_press=(s)=>set_view("weapon",s);
    cfg.view="${view}"; ${before}
    for(const ch of ${JSON.stringify(pressed)}){ const k=ch, source="key"; ${handler()}\n ${line('if(ch===key_of("map"))')}\n }`)
  it('opens on the map key from any view, and records it as a view', () => {
    for (const view of ['cockpit', 'hud', 'ddi', 'chase', 'flypast', 'weapon']) {
      const s = keys(view, ['map'])
      expect(s, view).toMatchObject({ view: 'map', map: [true, 'block'] })
      expect(s.events[0], view).toBe('12.3|view|map|key')
    }
  })
  it("changes to a view on that view's key, whichever it was opened from, working none of that view's options", () => {
    for (const from of ['cockpit', 'hud', 'ddi', 'chase'])
      for (const [key, view] of [['view.cockpit', 'cockpit'], ['option.cockpit', 'cockpit'], ['view.hud', 'hud'], ['option.hud', 'hud'], ['view.displays', 'ddi'], ['option.displays', 'ddi'], ['view.chase', 'chase'], ['view.flypast', 'flypast'], ['view.weapon', 'weapon'], ['view', 'cockpit']]) {
        const s = keys(from, ['map', key])
        expect(s, `${from} ${key}`).toMatchObject({ view, map: [false, 'none'] })
        expect(s.events.filter((e) => !e.includes('|zoom|')), `${from} ${key}`).toEqual(['12.3|view|map|key', `12.3|view|${view}|key`])
      }
  })
  it('goes back on its own key to the view it was opened from, as that view was', () => {
    expect(keys('cockpit', ['map', 'map'], 'head_az=0.4; head_el=0.1; padlocked=true;')).toMatchObject({ view: 'cockpit', head: [0.4, 0.1], padlocked: true, map: [false, 'none'] })
    expect(keys('chase', ['map', 'map'], 'cam_dist=300; cam_az=1;')).toMatchObject({ view: 'chase', dist: 300 }) // not recentred, as its own key would
    expect(keys('flypast', ['map', 'map'], 'flyby_pos={ x:1 };').flyby).toEqual({ x: 1 })
    expect(keys('weapon', ['map', 'map'], 'watch={ key:"m0", back:"hud" };')).toMatchObject({ view: 'weapon', watch: { key: 'm0' }, rewatch: true })
    expect(rig('set_view("map","start"); map_toggle("key");').view).toBe('hud') // opened on by the address
  })
  it('goes back past a weapon watched from the map, which itself comes back to the map', () => {
    const s = keys('cockpit', ['map', 'view.weapon'], '')
    expect(s.view).toBe('weapon')
    expect(rig('set_view("cockpit","key"); map_toggle("key"); set_view("weapon","key"); watch={ key:"m0", back:"map" }; map_toggle("key"); map_toggle("key");').view).toBe('cockpit')
  })
  it('opens on own aircraft, but comes back from a glance at the displays where it was panned to', () => {
    expect(rig('map_px=500; map_toggle("key");').pan).toEqual([0, 0])
    expect(rig('map_toggle("key"); map_px=500; map_pz=-200; peek_press("Digit3","key"); clock+=500; peek_release("Digit3","key");')).toMatchObject({ view: 'map', pan: [500, -200], map: [true, 'block'] })
  })
  it('is left by a new flight, which opens on the HUD', () => {
    expect(rig('map_toggle("key"); set_view("hud","start");')).toMatchObject({ view: 'hud', map: [false, 'none'] })
  })
})

describe('the chase camera zooming out', () => {
  // The chase view at the shoulder (24 m), its lens at the zoom given.
  const chase = (body: string, lens = 1) => rig(`cfg.view="chase"; cam_dist=24; zoom_target=${lens}; ${body}`)
  const out = (n: number) => `for(let i=0;i<${n};i++) zoom_step(-1,"stick");`
  const back = (n: number) => `for(let i=0;i<${n};i++) zoom_step(1,"stick");`
  it('takes a zoomed lens out to 1x first, where the camera is', () => {
    const s = chase(out(1), 2)
    expect(s.zoom).toBeCloseTo(2 / 1.18, 6)
    expect(s.dist).toBe(24)
    expect(chase(out(1), 1.1).zoom).toBe(1) // and no further: the next notch backs off
  })
  it('then backs the camera off at 1x, out to a whole ship and her wake, and only there widens the lens', () => {
    const s = chase(out(1))
    expect(s.dist).toBeCloseTo(24 * 1.18, 6)
    expect(s.zoom).toBe(1)
    const far = chase(out(33)) // 24 m x 1.18^33 passes 5 km
    expect(far.dist).toBe(5000)
    expect(far.zoom).toBe(1)
    expect(chase(out(60)).zoom).toBe(0.5)
    expect(line('chase_zoom(Math.pow(1.5,notch),"wheel")')).toContain('if(cfg.view==="chase") chase_zoom(Math.pow(1.5,notch),"wheel");') // the wheel goes the same way
  })
  it('retraces it zooming in: the lens back to 1x, the camera back to where it began backing off, then the lens in', () => {
    const s = chase(out(60) + back(5))
    expect(s.zoom).toBe(1)
    expect(s.dist).toBe(5000)
    const t = chase(out(8) + back(8))
    expect(t.dist).toBeCloseTo(24, 6)
    expect(t.zoom).toBe(1)
    const u = chase(out(8) + back(9))
    expect(u.dist).toBeCloseTo(24, 6)
    expect(u.zoom).toBeCloseTo(1.18, 6)
  })
  it('starts backing off from where the camera is, not where an earlier zoom left it', () => {
    // backed off from 24 m, then brought in to 20 m on the keys
    const s = chase(out(8) + 'cam_dist=20;' + out(1) + back(3))
    expect(s.dist).toBeCloseTo(20, 6)
    expect(s.zoom).toBeCloseTo(1.18 * 1.18, 6)
  })
  it('dollies on the held keys from the airframe out to a whole ship and her wake, as far again in the same time wherever it is', () => {
    const keys = [line('const ar=dt*0.9, zr='), line('if(zooming(-1)) cam_dist='), line('if(zooming(1)) cam_dist=')].join('\n')
    const run = (held: string, seconds: number, from = 24) =>
      new Function('THREE', `const CHASE_NEAR=14, CHASE_FAR=5000, dt=1/60, zooming=(d)=>(d>0?"zoom.in":"zoom.out")===${JSON.stringify(held)}, pad_looks={}; let cam_az=0, cam_el=0, cam_dist=${from};
        for(let i=0;i<Math.round(${seconds}*60);i++){ ${keys}
}
        return cam_dist;`)(THREE) as number
    expect(source).toContain('const CHASE_NEAR=14, CHASE_FAR=5000;')
    expect(run('zoom.out', 1 / 60) - 24).toBeGreaterThan(30 / 60) // about the 40 m/s it always had at the shoulder
    expect(run('zoom.out', 1 / 60) - 24).toBeLessThan(45 / 60)
    expect(run('zoom.out', 4)).toBe(5000)
    expect(run('zoom.in', 4, 5000)).toBe(14)
  })
})

// The views' options (#260): what the HUD view's overlay leaves on the screen,
// the display view's page step, and the HUD's reject switch kept for the next
// flight whatever moved it.
describe("the views' options", () => {
  it('draws the passing messages everywhere but the HUD view at its bare overlay', () => {
    const shown = (view: string, overlay: string) =>
      new Function('overlay_shows', 'view', 'overlay', `const cfg={ view }; ${lift('messages_shown')}
      return messages_shown();`)(overlay_shows, view, overlay) as boolean
    expect(['full', 'edge', 'clean', 'bare'].map((o) => shown('hud', o))).toEqual([true, true, true, false])
    expect(['cockpit', 'chase', 'weapon'].map((v) => shown(v, 'bare'))).toEqual([true, true, true])
  })
  it('leaves the edge display, the radio and the banners as the overlay says', () => {
    const draw = lift('draw_hud')
    expect(draw).toContain('const furnished=!authentic&&overlay_shows(overlay,"edge");')
    for (const gate of ['if(furnished){ hctx.save(); const tgx=30', 'if(furnished){   // hud-view furniture', 'if(furnished){   // the beacons', 'if(!furnished) hud_stack.left=[];', 'if(furnished){   // stores furniture', 'if(!authentic&&messages_shown()&&comms.length)', 'net_notice_t<=0 && messages_shown() && ', 'if(net_notice_t<=0&&messages_shown())'])
      expect(draw, gate).toContain(gate)
    expect(draw).toContain('(cfg.view!=="hud"||(boresight<0.44&&overlay_shows(overlay,"symbology")))') // the HUD itself
    expect(source).toContain('if(net_notice_t>0){ net_notice_t-=dt; if(messages_shown()) hud_message(net_notice); }') // the notices, their time running on
    expect(draw).not.toMatch(/if\(!authentic\)\{/) // no furniture left on the old gate
  })
  it("steps the display shown through its pages, TAC's then SUPT's, as its menu would, skipping what it cannot pick", () => {
    const step = (page: string, o: { one?: boolean; caution?: boolean; menu?: string; pod?: boolean; display?: string } = {}) =>
      new Function('ring', 'page', 'o', `const shown=[], exits=[], m={ one:o.one!==false, two:true }, cfg={ ddi:o.display||"right" };
        const ddi_state={ [cfg.ddi]:{ page, menu:o.menu||"" } }, pod_aboard=()=>o.pod?{}:null, ddi_focus=()=>cfg.ddi, mc=()=>m, caution_page=()=>o.caution?"right":null;
        const avionics={ standby:()=>false, offered:(menu,p,mc)=>${'(!mc.one&&(menu==="supt"?p!=="hsi":p==="sa"))?false:(mc.two||p!=="sms")'} };
        const helmet={ exit:()=>exits.push("exit") }, hmd={ setup:true }, pit_station=null; let ddi_view_last=5;
        const ddi_show=(d,p)=>{ ddi_state[d]={ page:p, menu:"" }; shown.push(p); };
        ${line('const DDI_MENUS={')}
        ${line('\ttac:[ [5,"STORES","sms"]')}
        ${line('\tsupt:[ [2,"HSI","hsi"]')}
        ${lift('ddi_offers')}
        ${lift('page_press')}
        page_press(); return { shown, exits, redraw:ddi_view_last };`)(ring, page, o) as { shown: string[]; exits: string[]; redraw: number }
    expect(step('rdr')).toEqual({ shown: ['hud'], exits: [], redraw: 0 })
    expect(step('ew').shown).toEqual(['hsi']) // from TAC on to SUPT
    expect(step('bit').shown).toEqual(['sms']) // and round
    expect(step('adi').shown).toEqual(['chklst']) // the helmet's format and GPS are not pages to step to
    expect(step('hmd')).toMatchObject({ shown: ['sms'], exits: ['exit'] }) // left, the helmet leaves its setup
    expect(step('hsi', { one: false }).shown).toEqual(['sms']) // MC 1 down: SUPT offers the HSI alone and TAC no SA, so the HSI goes round to STORES
    expect(step('ew', { pod: true }).shown).toEqual(['flir']) // a targeting pod's page, last of TAC's
    expect([step('flir', { pod: true }).shown, step('ew', { pod: true, display: 'center' }).shown]).toEqual([['hsi'], ['hsi']]) // which the centre display has not
    expect(step('rdr', { caution: true }).shown).toEqual([]) // the dedicated caution display has no options
  })
  it("keeps the HUD's reject switch for the next flight whatever moved it, but not a replay's", () => {
    const keep = (declutter: number, saved: unknown, playback = false) =>
      new Function('declutter', 'saved', 'playback', `const cfg={ declutter:saved }, out=[], on_config=(p)=>out.push(p); ${lift('declutter_keep')}
      declutter_keep(); declutter_keep(); return out;`)(declutter, saved, playback) as unknown[]
    expect(keep(2, 0)).toEqual([{ declutter: 2 }]) // once
    expect(keep(1, 1)).toEqual([])
    expect(keep(2, 0, true)).toEqual([])
    expect(source).toContain('own_park(); declutter_keep();') // every frame
  })
})

// The cockpit view's field: 58° with the eyes PIT_GLANCE below a head resting PIT_REST down. From the eye a flight
// starts at (the cockpit's points file's design eye, the seat's bucket SEAT_START up its travel) that frames the
// HUD's glass whole above and both DDIs whole below, their
// bottom pushbutton rows some 3.5° under the glass too, across a window from 16:10 to 21:9, while the head
// looks through the glass, where the helmet blanks. Every first-person view zooms out to the same 75°.
describe("the cockpit view's field", () => {
  const pit = cockpit.cockpit as { eye: number[]; screens: Record<string, number[][]>; combiner: number[][][] }
  // the eye a flight starts at: the design eye, raised with the seat's bucket SEAT_START of the way up its travel (seat_rise)
  const [numerator, denominator = '1'] = (/\nconst SEAT_RATE=[^\n]*?SEAT_START=([\d.]+(?:\/[\d.]+)?);/.exec(source)?.[1] ?? '').split('/')
  const start = Number(numerator) / Number(denominator)
  const bucket = cockpit.joints.seat_bucket.keys
  const eye = [pit.eye[0], pit.eye[1] + start * bucket[bucket.length - 1][1], pit.eye[2]]
  const angles = ([x, y, z]: number[]) => {
    const [dx, dy, dz] = [x - eye[0], y - eye[1], z - eye[2]]
    return [Math.atan2(dz, dx) / D, Math.atan2(dy, Math.hypot(dx, dz)) / D] // azimuth + right, elevation + up
  }
  const D = Math.PI / 180
  const constant = (name: string) => Number(new RegExp(`const ${name}=(-?[\\d.]+)\\*D2R`).exec(source)?.[1])
  const field = Number(/function view_field\(view=cfg\.view\)\{ return view==="cockpit"\?(\d+):/.exec(source)?.[1])

  it('frames the HUD and both DDIs whole, the head resting on the HUD', () => {
    const rest = constant('PIT_REST'), glance = constant('PIT_GLANCE')
    expect(Number.isFinite(start), 'SEAT_START in engine.ts').toBe(true)
    expect([rest, glance, field]).toEqual([-7, -11, 58])
    const centre = rest + glance, top = centre + field / 2, bottom = centre - field / 2
    const glass = pit.combiner.flat().map(angles), displays = ['display_left', 'display_right'].flatMap((d) => pit.screens[d].map(angles))
    const glassTop = Math.max(...glass.map(([, e]) => e)), glassBottom = Math.min(...glass.map(([, e]) => e))
    expect(top).toBeGreaterThan(glassTop + 2) // the HUD's glass whole, with sky over it
    expect(bottom).toBeLessThan(Math.min(...displays.map(([, e]) => e)) - 3.5) // the DDIs' bottom pushbuttons
    const across = Math.atan(Math.tan((field / 2) * D) * 1.6) / D // half the width of a 16:10 window
    expect(across).toBeGreaterThan(Math.max(...displays.map(([a]) => Math.abs(a))) + 3.5) // their outer pushbuttons
    expect(rest).toBeGreaterThan(glassBottom + 3) // the head's line well inside the glass: the helmet blanks at rest
    expect(rest).toBeLessThan(glassTop - 3)
  })

  it('zooms out to 75° in every first-person view', () => {
    const r = rig(`return ['cockpit', 'hud', 'flypast', 'padlock'].map((v)=>Math.round(view_field(v)/zoom_floor(v)*100)/100).concat(zoom_floor('chase'));`) as unknown as number[]
    expect(r).toEqual([75, 75, 75, 75, 0.5])
  })
})
