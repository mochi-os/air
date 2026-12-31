// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { adapt, asked, balance, curve, ease, uncurve } from './adaptation'
import type { Points } from './cockpit'
import { Frame } from './merge'
import { lay, type Laid } from './seat'

// The cockpit's text when the view is zoomed in (#121). The faces the game draws over the model follow their size
// on screen, as the DDIs do. engine.ts cannot be imported (WebGL at module scope), so its functions are lifted as
// text and run against stand-ins.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = source.indexOf(`function ${name}(`)
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}
function line(name: string): string {
  const m = new RegExp(`\\n(?:const|let) ${name}=[^\\n]*\\n`).exec(source)
  if (!m) throw new Error(`${name} not found in engine.ts`)
  return m[0]
}

// A canvas stand-in whose context records what is drawn on it.
const canvases = `const document={ createElement:()=>{ const c={ width:0, height:0, calls:[] };
  c.getContext=()=>new Proxy({}, { get:(t,k)=>(...a)=>{ c.calls.push([k,...a]); }, set:()=>true }); return c; } };`

interface Face { canvas: { width: number; height: number; calls: unknown[][] }; tex: THREE.CanvasTexture; pixels: number[]; scale: number; mesh?: THREE.Mesh }
interface Kit {
  camera: THREE.PerspectiveCamera
  face_canvas: (w: number, h: number) => Face
  face_context: (f: Face) => unknown
  face_extent: (mesh: THREE.Mesh, dpr: number) => number[] | null
  face_step: (scale: number, need: number, most: number) => number
  face_sharpen: (f: Face, dpr: number) => boolean
}
// The pit's eye on a 1280 x 760 screen, looking down -z, with the helpers that size a face to it.
function kit(): Kit {
  return new Function('THREE', `const HW=1280, HH=760, cockpit_cam=new THREE.PerspectiveCamera(60,HW/HH,0.01,10); ${canvases}
    const renderer={ capabilities:{ getMaxAnisotropy:()=>16 } };
    ${line('FACE_STEPS')} ${line('FACE_FINE')} ${line('DDI_GRAIN')} ${line('_face_corners')} ${lift('face_canvas')} ${lift('face_texture')} ${lift('face_context')} ${lift('face_extent')} ${lift('ddi_size')} ${lift('face_need')} ${lift('face_scale')} ${lift('face_step')} ${lift('face_sharpen')}
    return { camera:cockpit_cam, face_canvas, face_context, face_extent, face_step, face_sharpen };`)(THREE) as Kit
}
// the eye zoomed: the field narrowed as view_zoom narrows it, and the matrices brought up to date
function look(k: Kit, zoom: number, at = new THREE.Vector3(0, 0, -1)) {
  k.camera.fov = 2 * Math.atan(Math.tan(30 * Math.PI / 180) / zoom) * 180 / Math.PI
  k.camera.updateProjectionMatrix(); k.camera.lookAt(at); k.camera.updateMatrixWorld(true)
}
// the UFC's face: 536 x 356 of its own pixels over 0.191 x 0.127 m, 0.6 m in front of the eye
function ufc(k: Kit, x = 0): Face {
  const f = k.face_canvas(536, 356), mesh = new THREE.Mesh(new THREE.PlaneGeometry(0.191, 0.127))
  mesh.position.set(x, 0, -0.6); mesh.updateMatrixWorld(true); f.mesh = mesh; return f
}

describe('the faces the game draws over the model', () => {
  it('step with the DDIs\' hysteresis: up past 1.15 times the scale, down below 0.45 of it, to the smallest step that holds', () => {
    const { face_step } = kit()
    expect(face_step(1, 1.1, 4)).toBe(1)
    expect(face_step(1, 1.2, 4)).toBe(2)
    expect(face_step(2, 2.2, 4)).toBe(2)
    expect(face_step(2, 2.4, 4)).toBe(4)
    expect(face_step(4, 1.9, 4)).toBe(4)
    expect(face_step(4, 1.7, 4)).toBe(2)
    expect(face_step(2, 0, 4)).toBe(1) // off screen: the face's own pixels
    expect(face_step(1, 9, 4)).toBe(4) // the largest step
  })

  it('draw at their own pixels from the default head, at the step zoom wants, and at their own again once off screen', () => {
    const k = kit(), f = ufc(k)
    look(k, 1)
    expect(k.face_sharpen(f, 1)).toBe(false)
    expect([f.scale, f.canvas.width, f.canvas.height]).toEqual([1, 536, 356])
    look(k, 4)
    const old = f.canvas; let disposed = 0; f.tex.addEventListener('dispose', () => { disposed++ })
    expect(k.face_sharpen(f, 1)).toBe(true)
    expect([f.scale, f.canvas.width, f.canvas.height]).toEqual([2, 1072, 712])
    expect(f.tex.image).toBe(f.canvas) // the texture shows the new canvas
    expect(disposed).toBe(1) // and is allocated afresh at its new size
    expect(f.canvas.calls.find((c) => c[0] === 'drawImage')?.slice(1)).toEqual([old, 0, 0, 1072, 712]) // the old picture until the owner redraws
    expect(k.face_sharpen(f, 1)).toBe(false) // held at the step
    look(k, 4, new THREE.Vector3(0, 0, 1)) // the head turned round
    expect(k.face_sharpen(f, 1)).toBe(true)
    expect([f.scale, f.canvas.width, f.canvas.height]).toEqual([1, 536, 356])
  })

  it('count device pixels, so a screen twice as dense steps twice as far', () => {
    const k = kit(), f = k.face_canvas(256, 256), mesh = new THREE.Mesh(new THREE.CircleGeometry(0.043, 48)) // the standby attitude indicator
    mesh.position.set(0, 0, -0.6); mesh.updateMatrixWorld(true); f.mesh = mesh
    look(k, 4)
    k.face_sharpen(f, 1)
    expect(f.scale).toBe(2)
    k.face_sharpen(f, 2)
    expect(f.scale).toBe(4)
  })

  it('keep a canvas to 2048 pixels a side', () => {
    const k = kit(), f = ufc(k)
    look(k, 16)
    k.face_sharpen(f, 2)
    expect(f.canvas.width).toBeLessThanOrEqual(2048)
    expect(f.canvas.width).toBeGreaterThan(2000)
  })

  it('are on screen when any of the quad is, and never behind the eye', () => {
    const k = kit()
    look(k, 4)
    expect(k.face_extent(ufc(k).mesh!, 1)).not.toBeNull()
    expect(k.face_extent(ufc(k, 0.12).mesh!, 1)).not.toBeNull() // the centre off the edge, a corner on
    expect(k.face_extent(ufc(k, 0.4).mesh!, 1)).toBeNull()
    look(k, 1, new THREE.Vector3(0, 0, 1))
    expect(k.face_extent(ufc(k).mesh!, 1)).toBeNull()
  })

  it("are measured at their own corners when laid where the points file puts them, as the cockpit's glass is", () => {
    // A DDI's glass (cockpit.ts glass): its corners in the cockpit's frame, not a plane turned into place. Laid 0.2 m
    // to the side, 0.6 m ahead, square across the view, it spans what the same plane turned into place spans.
    const k = kit()
    look(k, 1)
    const half = 0.065, x = 0.2, z = -0.6
    const glass = new THREE.BufferGeometry()
    glass.setAttribute('position', new THREE.Float32BufferAttribute([x - half, half, z, x + half, half, z, x + half, -half, z, x - half, -half, z], 3)) // tl, tr, br, bl, as glass lays them
    glass.setAttribute('uv', new THREE.Float32BufferAttribute([0, 1, 1, 1, 1, 0, 0, 0], 2))
    const laid = new THREE.Mesh(glass), plane = new THREE.Mesh(new THREE.PlaneGeometry(2 * half, 2 * half))
    plane.position.set(x, 0, z)
    for (const m of [laid, plane]) m.updateMatrixWorld(true)
    const a = k.face_extent(laid, 1)!, b = k.face_extent(plane, 1)!
    expect(a[0]).toBeCloseTo(b[0], 3)
    expect(a[1]).toBeCloseTo(b[1], 3)
    expect(a[0]).toBeGreaterThan(100) // 0.13 m at 0.6 m on a 760-pixel, 60-degree view: some 143 pixels
    // and edgeways: the glass turned 60 degrees about its upright spans half as far across, as far up
    const turned = new THREE.Mesh(glass.clone()), quaternion = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), Math.PI / 3)
    turned.geometry.translate(-x, 0, -z); turned.geometry.applyQuaternion(quaternion); turned.geometry.translate(0, 0, z); turned.updateMatrixWorld(true)
    const c = k.face_extent(turned, 1)!
    expect(c[0] / c[1]).toBeGreaterThan(0.4)
    expect(c[0] / c[1]).toBeLessThan(0.6)
  })

  it('are mipmapped and filtered across their slope, so a minified stroke stays whole', () => {
    const f = kit().face_canvas(160, 160)
    expect(f.tex.generateMipmaps).toBe(true)
    expect(f.tex.minFilter).toBe(THREE.LinearMipmapLinearFilter)
    expect(f.tex.anisotropy).toBe(4)
  })

  it('draw in their own pixels whatever the canvas, the context scaled to it', () => {
    const k = kit(), f = k.face_canvas(160, 160)
    f.scale = 2; k.face_context(f)
    expect(f.canvas.calls[0]).toEqual(['setTransform', 2, 0, 0, 2, 0, 0])
  })

  // pit_faces lays them on the detailed cockpit (#308): each IFEI and UFC window and each dial on a canvas of its own;
  // the displays' pages keep theirs, sized with ddi_size (below).
  it('are every face laid on the cockpit: made by face_canvas, drawn through face_context, and listed to sharpen', () => {
    const laid = lift('pit_faces')
    expect(laid.match(/face_canvas\(/g)?.length).toBe(2)
    expect(laid).toMatch(/const p=pit_pane\(q\), f=face_canvas\(/) // the IFEI's and the UFC's windows
    expect(laid).toMatch(/const dial=\(name,size,material\)=>\{ const d=dials\[name\]; if\(!d\) return null; const f=face_canvas\(size,size\)/) // and every dial
    expect(laid.match(/createElement\("canvas"\)/g)?.length).toBe(1) // the displays' pages alone
    for (const name of ['face_start', 'rwr_draw', 'radalt_draw', 'brake_draw', 'cabin_draw', 'ifei_update', 'ufc_update']) {
      expect(lift(name), name).toMatch(/face_context\(/)
      expect(lift(name), name).not.toMatch(/getContext\(/)
    }
    for (const name of ['clock_draw', 'hyd_face', 'volt_face', 'asi_face', 'alt_face', 'vsi_face', 'adi_face']) { // through face_start
      expect(lift(name), name).toMatch(/face_start\(/)
      expect(lift(name), name).not.toMatch(/getContext\(/)
    }
    // every face pit_faces keeps for its owner is one sharp_faces steps, and the windows with them
    const kept = [...laid.matchAll(/\bu\.(\w+)=/g)].map((m) => m[1]).filter((k) => k !== 'screens' && k !== 'emergency')
    expect(kept.sort()).toEqual(['battery', 'brake', 'cabin', 'clock', 'hydraulic', 'radalt', 'rwr', 'standby'])
    for (const k of kept) expect(lift('sharp_faces'), k).toMatch(new RegExp(`u\\.${k}\\b`))
    expect(lift('sharp_faces')).toMatch(/\.\.\.pit_new\.windows\.map\(w=>\["window\."\+w\.name,w,/)
  })

  it('are redrawn by their owners once they step', () => {
    const run = (windows: { name: string; kind: string }[], given = true) => new Function('windows', 'given', `let ufc_dirty=false, ifei_dirty=false, clocked=0; const clock_draw=()=>{ clocked++; }, face_sharpen=()=>true;
      const u=given?{ radalt:{ last:9 }, rwr:{ last:9 }, brake:{ psi:3000 }, cabin:{ feet:8000 }, clock:{ shown:"1|2|3" }, hydraulic:{ one:2.83, two:2.83 }, battery:{ e:28, u:28 },
        standby:{ asi:{}, alt:{}, vsi:{}, adi:{}, last:9 } }:{}, ownship={ group:{ userData:u } }, pit_new={ windows }, pit_laid=[];
      ${lift('sharp_faces')} ${lift('faces_sharpen')}
      const names=sharp_faces(u).map(([name])=>name); faces_sharpen(1);
      return { names, ufc_dirty, ifei_dirty, clocked, shown:u.clock?.shown, radalt:u.radalt?.last, rwr:u.rwr?.last, psi:u.brake?.psi, feet:u.cabin?.feet, one:u.hydraulic?.one, volts:u.battery?.e, standby:u.standby?.last };`)(windows, given)
    expect(run([{ name: 'indicator_fuel', kind: 'ifei' }, { name: 'upfront_scratchpad', kind: 'ufc' }])).toEqual({
      names: ['radalt', 'rwr', 'brake', 'cabin', 'clock', 'hydraulic', 'battery', 'asi', 'alt', 'vsi', 'adi', 'window.indicator_fuel', 'window.upfront_scratchpad'],
      ufc_dirty: true, ifei_dirty: true, clocked: 1, shown: '', radalt: 0, rwr: 0, psi: null, feet: null, one: null, volts: null, standby: 0,
    })
    expect(run([{ name: 'indicator_time', kind: 'ifei' }])).toMatchObject({ ifei_dirty: true, ufc_dirty: false }) // a window's own unit
    expect(run([], false).names).toEqual([]) // nothing laid, nothing to step
  })
})

describe('the DDIs', () => {
  const size = new Function(`${line('DDI_GRAIN')} ${lift('ddi_size')} return ddi_size;`)() as (px: number, current: number) => number
  it('draw at the frame\'s pixels, in steps of 64, held against flutter, to 2048 on a large screen and the smallest off screen', () => {
    expect(size(350, 512)).toBe(384) // the user's DDI at 350 pixels: never 512 squeezed into it
    expect(size(180, 512)).toBe(192) // under a halved render scale
    expect(size(500, 512)).toBe(512) // held within 0.8 to 1.1 of its size
    expect(size(420, 512)).toBe(512)
    expect(size(560, 512)).toBe(512)
    expect(size(570, 512)).toBe(576) // grown past it
    expect(size(9000, 1024)).toBe(2048) // the largest
    expect(size(0, 512)).toBe(128) // off screen: the smallest
    for (let px = 1; px < 2048; px += 7) {
      const s = size(px, 2048 * 4)
      expect(s % 64).toBe(0)
      expect(s).toBeGreaterThanOrEqual(Math.min(px, 2048)) // never coarser than the frame shows it
      expect(s).toBeLessThan(Math.max(px * 1.6, 129)) // nor much finer
    }
  })
  it('measure the frame\'s own pixels, under the render scale, and resize to the step', () => {
    const update = lift('screens_update')
    expect(update).toMatch(/const dpr=face_dpr\(\);/)
    expect(lift('face_dpr')).toMatch(/return \(frame_target&&!sharp\.faces\?frame_target:renderer\.domElement\)\.width\/Math\.max\(1,innerWidth\);/) // the canvas's, only where the faces are drawn at them
    expect(update).toMatch(/const e=face_extent\(sc\.mesh,dpr\), px=e\?Math\.max\(e\[0\],e\[1\]\):0;/)
    expect(update).toMatch(/const cur=sc\.canvas\.width, want=ddi_size\(px,cur\);/)
    expect(source).toMatch(/const tex=face_texture\(canvas\);\n\t\tconst mesh=lay\(new THREE\.Mesh\(pit_glass\(q\)/) // the displays' canvases mipmapped as the faces'
  })
})

// The faces at the screen's pixels (#18, sharp_pass): the frame rendered at the governor's scale into frame_target and
// drawn up onto a canvas kept at the screen's pixels, the cockpit then drawn again at those pixels inside the faces.
function between(from: string, to: string): string {
  const start = source.indexOf(from), end = source.indexOf(to, start)
  if (start < 0 || end < 0) throw new Error(`${from} not found in engine.ts`)
  return source.slice(start, end)
}
interface Call { scene: THREE.Object3D; camera: THREE.Camera; target: unknown; clear: boolean; exterior: boolean; stencil: [boolean, number, number][] }
interface Sharp {
  sharp: { wanted: boolean; faces: boolean; once: boolean; lift: THREE.Scene; copy: THREE.Scene; mask: THREE.Scene; proxies: Map<THREE.Object3D, THREE.Mesh>; info: { calls: number; ms: number } | null }
  sharp_copy: THREE.ShaderMaterial
  sharp_marker: THREE.MeshBasicMaterial
  apply_size: () => void
  sharp_stand: () => number
  sharp_pass: () => void
  frame_raise: () => void
  sharp_lift: (covered: boolean) => void
  frame_size: (v: THREE.Vector2) => THREE.Vector2
  done: () => void
  state: { style: { width: string; height: string }; glare: boolean; effects: number; log: string[]; frame_target: THREE.WebGLRenderTarget | null; picture: THREE.WebGLRenderTarget; canvas: number[]; made: number; governed: boolean; scale: number; antialias: boolean; off: boolean; calls: Call[]; autoClear: () => boolean }
  pit_new: { root: THREE.Object3D | null }
  ownship: { group: THREE.Group }
  renderer: { setRenderTarget: (t: unknown) => void }
  scene: THREE.Scene
  cockpit_cam: THREE.PerspectiveCamera
}
function sharp_kit(): Sharp {
  return new Function('THREE', 'Frame', `const LAYER_OWN=1, innerWidth=1600, innerHeight=900, devicePixelRatio=1, rt=null;
    const log=[], cover={ lay:(r,view)=>log.push('cover '+(view===cockpit_cam)+' '+(target===frame_target)+' '+r.autoClear) };
    const cfg={ render_scale:0.5 }, pit_new={ root:null }, ownship={ group:new THREE.Group() }, scene=new THREE.Scene();
    const camera=new THREE.PerspectiveCamera(60,1,0.1,10), cockpit_cam=new THREE.PerspectiveCamera(60,1,0.01,10), glare_view=new THREE.Camera(), canvas={ width:0, height:0, style:{} }, pacing={ reset(){} };
    const state={ frame_target:null, get canvas(){ return [canvas.width,canvas.height]; }, get style(){ return { ...canvas.style }; }, glare:true, made:0, antialias:true, off:false, calls:[] };
    let frame_target=null, target=null; const kept=new Map();
    const materials=()=>{ const out=[]; for(const c of ownship.group.children) c.traverse(o=>{ if(o.material) out.push(o.material); }); return out; };
    const renderer={ autoClear:true, info:{ render:{ calls:0 } }, setSize(w,h){ Object.assign(canvas,{ width:w, height:h }); state.made++; }, getDrawingBufferSize:(v)=>v.set(canvas.width,canvas.height), domElement:canvas, state:{ buffers:{ color:{ setMask:(on)=>log.push('mask '+on) } }, bindFramebuffer(){} },
      properties:{ get:(o)=>kept.get(o)??kept.set(o,{}).get(o), remove:(o)=>kept.delete(o) }, getRenderTarget:()=>target,
      getContext:()=>({ COLOR:1, getContextAttributes:()=>({ antialias:state.antialias }), colorMask:(...on)=>log.push('mask '+on.map(Number).join('')), clearBufferfv:(what,which,value)=>log.push('clear '+(target===frame_target)+' '+value.join(' ')), blitFramebuffer:()=>log.push('merge') }),
      setRenderTarget(t){ target=t; if(t&&t.samples) renderer.properties.get(t).__webglMultisampledFramebuffer??={}; },
      render(s,c){ renderer.info.render.calls=7; const x=ownship.group.userData.exterior?.object; state.calls.push({ scene:s, camera:c, target, clear:renderer.autoClear, exterior:x?x.visible:false, stencil:materials().map(m=>[m.stencilWrite,m.stencilFunc,m.stencilRef]) }); } };
    const glare_off=false, glare_render=(frame)=>{ if(state.glare) log.push('glare '+(frame===frame_drawn.picture.texture)+' '+target); return state.glare; };
    const supersample=()=>1.5, screen_points_resize=()=>log.push('points'), hud_resize=()=>{}, cloud_active=()=>false, size_rt=()=>{};
    Object.defineProperty(state,'scale',{ set(v){ cfg.render_scale=v; } }); Object.defineProperty(state,'governed',{ set(v){ cfg.dyn_res=v; } });
    Object.defineProperty(state,'frame_target',{ get(){ return frame_target; } });
    Object.defineProperty(state,'effects',{ set(v){ cfg.effects_quality=v; } }); state.log=log;
    state.autoClear=()=>renderer.autoClear;
    ${between('let lifted=false;', 'function frame_height(')}
    ${between('const SHARP_ONCE=', 'function sharp_frame(')}
    ${lift('sharp_frame')} ${lift('sharp_stand')} ${lift('frame_raise')} ${lift('frame_copy')} ${lift('sharp_pass')}
    let SHARP_OFF=false; Object.defineProperty(state,'off',{ set(v){ SHARP_OFF=v; } });
    ${lift('apply_size')}
    Object.defineProperty(state,'picture',{ get(){ return frame_drawn?.picture; } });
    return { sharp_lift, frame_raise, frame_size, done:()=>{ lifted=false; }, sharp, sharp_copy, sharp_marker, apply_size, sharp_stand, sharp_pass, state, pit_new, ownship, scene, cockpit_cam, renderer };`)(THREE, Frame) as Sharp
}
// the detailed cockpit: two displays' faces, a window, a dial, the panels' mesh and a lamp, on a root in the jet beside its airframe
function cockpit(k: Sharp) {
  const root = new THREE.Group(), faces = ['screen_left', 'screen_right', 'window_ifei_left', 'dial_clock'].map((name, i) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(0.1, 0.1), new THREE.MeshBasicMaterial()); m.name = name; m.position.set(i * 0.2, 0, -0.6); root.add(m); return m
  })
  const panels = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshStandardMaterial()); panels.name = 'panels'; root.add(panels)
  const lamp = new THREE.Mesh(new THREE.PlaneGeometry(0.01, 0.01), new THREE.MeshBasicMaterial()); lamp.name = 'lamp_master'; root.add(lamp)
  const airframe = new THREE.Mesh(new THREE.BoxGeometry(10, 1, 1), new THREE.MeshStandardMaterial()); airframe.name = 'airframe'
  k.ownship.group.add(airframe, root); k.ownship.group.userData.exterior = { object: airframe }; k.ownship.group.updateMatrixWorld(true)
  k.pit_new.root = root
  return { root, faces, panels, airframe }
}

describe("the faces at the screen's pixels", () => {
  it('keep the canvas at the screen\'s pixels and render the frame at the scale only in the detailed cockpit, the frame coarser than the screen', () => {
    const k = sharp_kit(), s = k.state
    k.apply_size() // not in the detailed cockpit: the canvas at the frame's scale (0.5 x 1.5 supersampled)
    expect(s.canvas).toEqual([1200, 675]); expect(s.frame_target).toBeNull()
    k.sharp.wanted = true; k.apply_size()
    expect(s.canvas).toEqual([1600, 900]) // the screen's
    expect([s.frame_target!.width, s.frame_target!.height]).toEqual([1200, 675]) // the frame's
    expect((s.frame_target as unknown as { isXRRenderTarget: boolean }).isXRRenderTarget).toBe(true) // three tone maps and encodes into it as into the canvas
    expect(s.frame_target!.texture.colorSpace).toBe(THREE.SRGBColorSpace)
    expect(s.frame_target!.texture.internalFormat).toBe('RGBA8') // the encoded bytes kept as they are
    expect(s.picture.samples).toBe(4) // multisampled as the canvas is
    const kept = s.frame_target
    s.scale = 0.6; k.apply_size()
    expect(s.frame_target).toBe(kept); expect([kept!.width, kept!.height]).toEqual([1440, 810]) // resized in place
    s.scale = 1; k.apply_size() // 1.5 supersampled: finer than the screen
    expect(s.canvas).toEqual([2400, 1350]); expect(s.frame_target).toBeNull()
    s.scale = 0.5; s.off = true; k.apply_size() // &sharp=0
    expect(s.canvas).toEqual([1200, 675]); expect(s.frame_target).toBeNull()
    s.off = false; s.antialias = false; k.apply_size() // a canvas without multisampling: nor the frame
    expect(s.picture.samples).toBe(0)
  })

  // A browser may show what the page lays out a frame or more before the picture drawn for it, so a canvas made again or
  // scaled by the page as the governor moved flashed the old picture at the wrong scale.
  it('leave the canvas and its place in the page alone whatever the governor does, the frame alone changing size', () => {
    const k = sharp_kit(), s = k.state, laid = () => [s.made, s.canvas, s.style], frame = () => (s.frame_target ? [s.frame_target.width, s.frame_target.height] : null)
    s.governed = true
    const seen = [0.9, 1, 0.6, 0.45, 0.95].map((scale) => { s.scale = scale; k.apply_size(); expect(laid(), `${scale}`).toEqual([1, [2400, 1350], { width: '1600px', height: '900px' }]); return frame() })
    expect(seen).toEqual([[2160, 1215], null, [1440, 810], [1080, 608], [2280, 1282]]) // at the whole scale the frame is the canvas
    k.sharp.wanted = true; s.effects = 0; s.scale = 0.5; k.apply_size() // the cockpit under the lowest Effects setting: drawn once, at the frame's pixels
    expect([laid()[0], frame(), k.sharp.faces, k.sharp.once]).toEqual([1, [1200, 675], false, false])
    s.governed = false; k.apply_size() // a scale that stays: the canvas at it, and no frame to draw up
    expect([s.canvas, frame()]).toEqual([[1200, 675], null])
    k.apply_size()
    expect(s.made).toBe(2) // not made again at the size it is
  })

  it('are drawn up onto the canvas in one pass, the glare\'s own where there is any', () => {
    const k = sharp_kit(), s = k.state
    s.governed = true; k.apply_size()
    k.renderer.setRenderTarget(s.frame_target); s.log.length = 0
    k.frame_raise()
    expect([s.log, s.calls]).toEqual([['merge', 'glare true null'], []])
    s.glare = false; k.renderer.setRenderTarget(s.frame_target); s.log.length = 0
    k.frame_raise()
    expect(s.log).toEqual(['merge'])
    expect(s.calls.map((c) => [c.scene === k.sharp.copy, c.target, c.clear])).toEqual([[true, null, true]])
    expect(k.sharp_copy.uniforms.u_frame.value).toBe(s.picture.texture)
    // after everything drawn into the frame, in every view but the cockpit, whose own pass has drawn it up
    expect(source).toMatch(/\n\tif\(frame_target&&!pit\) frame_raise\(\); else if\(!glare_off\) glare_render\(\);\n\}/)
    // and a cockpit with no faces to draw again takes the copy alone
    cockpit(k); k.sharp.wanted = true; s.effects = 0; k.apply_size(); s.calls.length = 0
    k.sharp_pass()
    expect(s.calls.map((c) => c.scene === k.sharp.copy)).toEqual([true])
  })

  it('draw the cockpit once, at the frame\'s pixels under the lowest Effects setting, and at the screen\'s where the frame is nearly as fine', () => {
    const k = sharp_kit(), s = k.state
    k.sharp.wanted = true
    s.effects = 0; k.apply_size()
    expect(s.canvas).toEqual([1200, 675]); expect(s.frame_target).toBeNull(); expect(k.sharp.once).toBe(false)
    s.effects = 1; k.apply_size() // 0.75 of the screen's
    expect(s.frame_target).toBeTruthy(); expect(k.sharp.once).toBe(true)
    s.scale = 0.45; k.apply_size() // 0.675
    expect(s.frame_target).toBeTruthy(); expect(k.sharp.once).toBe(false)
    s.scale = 1; k.apply_size() // finer than the screen: no frame of its own
    expect(k.sharp.once).toBe(false)
  })

  it('take the world up onto the canvas without what the cockpit hides, before the cockpit is drawn there', () => {
    const k = sharp_kit(), s = k.state, size = () => k.frame_size(new THREE.Vector2()).toArray()
    k.sharp.wanted = true; k.apply_size()
    expect(size()).toEqual([1200, 675])
    s.log.length = 0
    k.sharp_lift(true)
    // the frame's alpha alone made whole, three told the mask is as it holds it, and the stand-ins laid over with nothing cleared
    expect(s.log).toEqual(['mask 0001', 'clear true 0 0 0 1', 'mask 1111', 'mask true', 'cover true true false', 'merge', 'points']) // and its samples merged once, for the copy up
    expect(s.calls.map((c) => [c.scene === k.sharp.lift, c.target, c.clear])).toEqual([[true, null, true]])
    const raise = (k.sharp.lift.children[0] as THREE.Mesh).material as THREE.ShaderMaterial
    expect(raise.uniforms.u_frame.value).toBe(s.picture.texture)
    expect(raise.fragmentShader).toContain('gl_FragColor=vec4(sum.rgb/max(sum.a,1.0/512.0),1.0);')
    expect([size(), s.autoClear()]).toEqual([[1600, 900], true]) // what follows is drawn at the canvas's size
    k.done()
    expect(size()).toEqual([1200, 675])
    // nothing hidden: the frame's samples are merged all the same
    s.calls.length = s.log.length = 0
    k.sharp_lift(false)
    expect(s.log).toEqual(['mask 0001', 'clear true 0 0 0 1', 'mask 1111', 'mask true', 'merge', 'points'])
    expect(s.calls.map((c) => [c.scene === k.sharp.lift, c.target, c.clear])).toEqual([[true, null, true]])
    const frame = lift('render_frame')
    expect(frame).toMatch(/if\(pit\)\{[^\n]*\n\t\tif\(frame_target&&sharp\.once\) sharp_lift\(covered\);\n\t\tcockpit_cam\.position\.copy/)
    expect(frame).toMatch(/if\(lifted\)\{ lifted=false; screen_points_resize\(\); \}\n\t\}/)
    expect(frame.indexOf('frame_drawn?.link();')).toBeGreaterThan(0) // its samples found before the first pass into it, should the graphics card's memory have been lost
    expect(frame.indexOf('frame_drawn?.link();')).toBeLessThan(frame.indexOf('renderer.setRenderTarget(frame_target)'))
    expect(frame).toContain('_buf.x,_buf.y,frame_drawn);') // and the hot air over a ship's funnels reads them merged
  })

  it('are wanted in the detailed cockpit alone, the head-down view letting them go', () => {
    const head = /\nfunction render_frame\(\)\{\n[^\n]*\n\teye_step\([^\n]*\);\n\tear_place\(\);\n\tif\(cfg\.view==="ddi"\) pod_apart\(\);[^\n]*\n\tif\(cfg\.view==="ddi"\|\|cfg\.view==="map"\)\{ mirror\.clock\.reset\(\); return; \}/.exec(source)?.[0]
    expect(head, 'render_frame\'s head').toBeTruthy()
    const frame = (view: string, wanted: boolean) => new Function('cfg', 'pit_new', 'ownship', 'sharp', `let sized=0, seen; const apply_size=()=>{ sized++; }, eye_step=(s)=>{ seen=s; }, ear_place=()=>{}, pod_apart=()=>{}, mirror={ clock:{ reset(){} } };${head} return 'world'; }\nconst drawn=render_frame(); return { wanted:sharp.wanted, sized, drawn, seen };`)(
      { view }, { fitted: {} }, { group: { userData: { pitnew: [{}] } } }, { wanted })
    // seen: what the eye's adaptation (adaptation.ts, eye_step) is told every frame, the head-down one's too: whether the detailed cockpit is drawn
    expect(frame('cockpit', false)).toEqual({ wanted: true, sized: 1, drawn: 'world', seen: true })
    expect(frame('cockpit', true)).toEqual({ wanted: true, sized: 0, drawn: 'world', seen: true }) // held: no resize each frame
    expect(frame('ddi', true)).toEqual({ wanted: false, sized: 1, drawn: undefined, seen: false }) // head-down: let go, no world drawn
    expect(frame('hud', true)).toEqual({ wanted: false, sized: 1, drawn: 'world', seen: false })
    expect(frame('map', true)).toEqual({ wanted: false, sized: 1, drawn: undefined, seen: false }) // the map, which covers the screen as well
  })

  // frame_target stands only while the frame is coarser than the screen; the eye's meter (adaptation.ts) reads the
  // cockpit whenever it is in view, at every render scale, or at full scale the cockpit keeps the adaptation it last had.
  it('meter the cockpit for the eye whenever it is in view, with or without a frame of its own', () => {
    const close = /\n\t\tif\(pit_new\.fitted\)\{ const ms=[^\n]*\n([\s\S]*?)\n\t\tif\(through\) ownship\.group\.visible=shown; else pit_glazing_frame\(\);/.exec(source)?.[1]
    expect(close, "the cockpit pass's close").toBeTruthy()
    const run = (wanted: boolean, target: boolean, lifted = false) => new Function('sharp', 'frame_target', 'lifted', `const calls=[], through=false, eye_meter=()=>calls.push('meter'), sharp_pass=()=>calls.push('sharp'), _buf={ x:2, y:1 }, frame_size=()=>{}, cockpit_cam={}, air_pass=(view,w,h,what)=>calls.push(...(view===cockpit_cam&&what.own?['air']:[]));${close}\nreturn calls;`)({ wanted }, target ? {} : null, lifted)
    expect(run(true, true, true)).toEqual(['air', 'meter']) // drawn once at the screen's pixels already (sharp_lift)
    expect(run(true, false)).toEqual(['air', 'meter']) // full scale: no frame of its own, metered all the same, with the pilot's own vapour over the jet
    expect(run(true, true)).toEqual(['air', 'meter', 'sharp'])
    expect(run(false, true)).toEqual(['air', 'sharp'])
    expect(run(false, false)).toEqual(['air'])
  })

  // Entering the cockpit view is a cut: the pilot's eye was adapted to the cockpit all along, so the frame it comes
  // into view meters it at once and takes its gain and light outright, where easing in from what they last were
  // showed it dark for seconds on the first entry. What changes while the view stays eases.
  it('cut to the eye adapted to the cockpit on entering its view, and ease only while the view stays', () => {
    const kit = new Function('adapt', 'asked', 'ease', 'balance', 'THREE', `
      const tod_preset={ exp:1.05 }, TOD={ day:tod_preset, night:{} }, EYE_OFF=false, EYE_HIGHEST=32, EYE_OPENING=1.5;
      const eye_adapt=adapt, eye_asked=asked, eye_ease=ease, eye_balance=balance, PIT_ADAPTATION={ value:new THREE.Vector3(1,1,1) };
      const state={ able:true, read:null, waits:0, draws:[], deleted:[] };
      const eye={ gain:1, light:[1,1], measured:null, clock:0, started:0, seen:false, cut:false, settling:false, sync:null, floats:new Float32Array(4) };
      const gl={ TIMEOUT_EXPIRED:1, WAIT_FAILED:2, clientWaitSync:()=>state.waits, deleteSync:(s)=>state.deleted.push(s), bindBuffer(){}, getBufferSubData(){} };
      const eye_gl=()=>state.able?gl:null, eye_draw=(context,now)=>{ state.draws.push(context===gl&&now); if(!now) eye.sync='queued'; }, eye_decode=()=>state.read;
      ${lift('eye_step')} ${lift('eye_cut')} ${lift('eye_settle')} ${lift('eye_read')}
      return { eye, state, PIT_ADAPTATION, eye_step, eye_cut, eye_read:()=>eye_read(gl), tod_preset, TOD };`)(adapt, asked, ease, balance, THREE)
    const { eye, state, PIT_ADAPTATION, eye_step, eye_cut, eye_read } = kit
    const shade = { luminance: 0.00139, light: [0.65, 1.55] }, gain = asked(shade.luminance, 1.05, 32)
    eye_step(false)
    expect(eye.cut).toBe(false)
    eye_step(true)
    expect(eye.cut).toBe(true) // the frame the view comes in
    state.read = shade
    eye.sync = 'in flight'
    eye_cut()
    expect(state.draws).toEqual([true]) // never metered before: at once, not queued
    expect(state.deleted).toEqual(['in flight']) // a read from before the view left is stale
    expect(eye.sync).toBe(null)
    expect(eye.cut).toBe(false)
    expect(eye.gain).toBeCloseTo(gain, 9)
    expect(eye.light).toEqual(shade.light)
    const [r, g, b] = balance(shade.light as [number, number])
    expect(PIT_ADAPTATION.value.toArray().map((v: number) => v / gain)).toEqual([r, g, b].map((v) => expect.closeTo(v, 9)))
    // staying in view marks no cut: the next read eases toward a brighter view as the eye closes, not outright
    eye_step(true)
    expect(eye.cut).toBe(false)
    eye.clock = performance.now() / 1000 - 0.05
    eye.measured = { luminance: 0.004, light: [0.85, 1.1] }
    eye_step(true)
    expect(eye.gain).toBeLessThan(gain)
    expect(eye.gain).toBeGreaterThan(asked(0.004, 1.05, 32))
    // leaving and coming back is another cut
    eye_step(false)
    expect(eye.cut).toBe(false)
    eye_step(true)
    expect(eye.cut).toBe(true)
    // metered before, the frame does not wait: it keeps what the eye had until the read has come, then takes it outright
    const kept = eye.gain, bright = { luminance: 0.02, light: [0.9, 1.05] }
    state.read = bright
    state.waits = 1
    eye_cut()
    expect([state.draws, eye.gain, eye.sync]).toEqual([[true, false], kept, 'queued'])
    expect([eye_read(), eye.gain]).toEqual([false, kept])
    state.waits = 0
    expect([eye_read(), eye.sync]).toEqual([true, null])
    expect(eye.gain).toBeCloseTo(asked(0.02, 1.05, 32), 9)
    expect([eye.light, eye.measured]).toEqual([bright.light, bright])
    const [red] = balance(bright.light as [number, number])
    expect(PIT_ADAPTATION.value.x / eye.gain).toBeCloseTo(red, 9)
    // and what is read after it is eased toward, as the view stays
    state.read = shade
    eye.sync = 'next'
    eye_read()
    expect([eye.gain, eye.measured]).toEqual([expect.closeTo(asked(0.02, 1.05, 32), 9), shade])
    // a renderer that cannot meter leaves the eye as it was, the cut spent
    eye_step(false)
    eye_step(true)
    state.able = false
    const held = eye.gain
    eye_cut()
    expect([eye.cut, eye.gain, state.draws.length]).toEqual([false, held, 2])
  })

  it('cut in the cockpit pass of the frame the view is entered, its camera and sun placed, before the cockpit is drawn', () => {
    expect(source).toMatch(
      /\n\t\tcockpit_cam\.position\.copy\(camera\.position\); cockpit_cam\.quaternion\.copy\(camera\.quaternion\);\n\t\tconst shaded=pit_new_light\(\); if\(shaded\) eye_light\(\);[^\n]*\n\t\tif\(eye\.cut&&sharp\.wanted\) eye_cut\(\);[^\n]*\n\t\tplace\(pit_sun\); place\(pit_sun\.target\);[^\n]*\n\t\tconst began=performance\.now\(\);\n\t\tconst shown=ownship\.group\.visible; if\(through\) ownship\.group\.visible=false;\n\t\trenderer\.autoClear=false; renderer\.clearDepth\(\); renderer\.render\(scene,cockpit_cam\);/
    )
  })

  // The meter reads the cockpit's shade: the sun on the lap, metered with it, turned the panel down as the jet turned,
  // and the sky in the J-15T's large mirrors held its whole cockpit dark.
  // It hides the airframe to see the cockpit alone, so a shadow map still to draw, as it is when the cut meters ahead
  // of the cockpit pass, is left to that pass, which draws it with the airframe casting.
  it('meter the cockpit alone with its sun put out and its mirrors left out, and leave them, and a shadow map still to draw, as they were', () => {
    const run = (needed: boolean, now: boolean, breaks = false) => new Function('THREE', `
      const calls=[], exterior={ visible:true }, EYE_CELLS=[16,9], PIT_ADAPTATION={ value:new THREE.Vector3(5,4,3) };
      const ownship={ group:{ userData:{ exterior:{ object:exterior } } } }, scene={}, cockpit_cam={}, glare_view={}, meter={}, pit_sun={ intensity:1.5 }, glass={ visible:true }, gone={ visible:false }, mirror={ faces:[{ mesh:glass }, { mesh:glass }, { mesh:gone }] };
      const eye={ camera:meter, target:null, buffer:null, sync:null, floats:new Float32Array(EYE_CELLS[0]*2*EYE_CELLS[1]*4), clear:new THREE.Color(), held:new THREE.Vector3(), view:{ texture:'view' }, scene:'cells', material:{ uniforms:{ u_view:{ value:null } } } };
      const eye_view=()=>eye.view, eye_sums=()=>'sums', eye_place=()=>calls.push(['place']);
      const gl={ PIXEL_PACK_BUFFER:1, RGBA:2, FLOAT:3, SYNC_GPU_COMMANDS_COMPLETE:4, createBuffer:()=>'buffer', bindBuffer:()=>{}, bufferData:()=>{},
        readPixels:(...a)=>calls.push(['read', a[6]===eye.floats?'floats':a[6]]), fenceSync:()=>'fence' };
      const renderer={ shadowMap:{ enabled:true, needsUpdate:${needed} }, getRenderTarget:()=>'canvas', getClearAlpha:()=>1, getClearColor:()=>{}, setClearColor:()=>{}, clear:()=>{},
        setRenderTarget:()=>{}, render:(what,camera)=>{ calls.push(['render', what===scene?(exterior.visible?'with airframe':'alone'):what, what===scene?(camera===meter?'meter':camera===cockpit_cam?'head':'?'):'-', renderer.shadowMap.needsUpdate, PIT_ADAPTATION.value.x, pit_sun.intensity, glass.visible||gone.visible]); if(${breaks}) throw new Error('lost'); renderer.shadowMap.needsUpdate=false; } };
      ${lift('eye_draw')}
      try{ eye_draw(gl,${now}); }catch(e){ if(!${breaks}) throw e; }
      return { calls, exterior:exterior.visible, held:PIT_ADAPTATION.value.toArray(), sync:eye.sync, sun:pit_sun.intensity, due:renderer.shadowMap.needsUpdate, mirrors:[glass.visible, gone.visible] };`)(THREE)
    const cut = run(true, true)
    expect(cut.calls).toEqual([['place'], ['render', 'alone', 'meter', false, 1, 0, false], ['render', 'cells', '-', false, 1, 0, false], ['read', 'floats']])
    expect([cut.exterior, cut.held, cut.sync, cut.sun, cut.due, cut.mirrors]).toEqual([true, [5, 4, 3], null, 1.5, true, [true, false]])
    const metered = run(false, false)
    expect(metered.calls).toEqual([['place'], ['render', 'alone', 'meter', false, 1, 0, false], ['render', 'cells', '-', false, 1, 0, false], ['read', 0]])
    expect([metered.exterior, metered.held, metered.sync, metered.sun, metered.due, metered.mirrors]).toEqual([true, [5, 4, 3], 'fence', 1.5, false, [true, false]])
    const lost = run(true, true, true) // a draw that throws leaves the cockpit pass its sun and its map all the same
    expect([lost.exterior, lost.held, lost.sun, lost.due, lost.mirrors]).toEqual([true, [5, 4, 3], 1.5, true, [true, false]])
  })

  // The screen cannot show the sun and the shade beside it both: by day, where the eye adapts, the cockpit takes a
  // share of the sun, its deepest corners are opened and its brightest faces softened. By night, and where nothing meters, the light stays as it is.
  it('give the cockpit as much of the sun as the eye takes beside its shade, by day and where the eye adapts alone', () => {
    const run = (day: boolean, able: boolean) => new Function('eye_uncurve', `
      const TOD={ day:{ exp:0.9 }, night:{ exp:1.2 } }, tod_preset=${day}?TOD.day:TOD.night, eye_gl=()=>${able}?{}:null, pit_sun={ intensity:4 }, PIT_OPENNESS={ value:0.5 }, PIT_KNEE={ value:7 }, EYE_SUNLIGHT=0.25, EYE_SHADE=0.7, EYE_SHOULDER=0.4;
      ${lift('eye_light')}
      eye_light(); return [pit_sun.intensity, PIT_OPENNESS.value, PIT_KNEE.value];`)(uncurve)
    expect(run(true, true)).toEqual([1, 0.7, expect.any(Number)])
    expect(curve(run(true, true)[2], 0.9)).toBeCloseTo(0.4, 9) // where the day's exposure shows it at the shoulder
    expect(run(false, true)).toEqual([4, 1, 1e6])
    expect(run(true, false)).toEqual([4, 1, 1e6])
    expect(source).toMatch(/\n\t\tconst shaded=pit_new_light\(\); if\(shaded\) eye_light\(\);/) // after pit_new_light has set the sun's strength for the frame, once
    expect(source).toMatch(/pit_new_pose\(\); if\(pit_new_light\(\)\)\{ eye_light\(\); eye_draw\(gl,false\); \}/) // and where the cockpit is metered ahead of its view (eye_ahead)
    expect(source.match(/eye_light\(\)/g)).toHaveLength(3)
  })

  // The meter sees the cockpit whole from the eye, fixed to the airframe: where the head looks never moves the
  // adaptation, only the light on the cockpit does.
  it('meter the cockpit through a wide view fixed to the airframe, whatever the head looks at', () => {
    const run = (q: THREE.Quaternion) => new Function('THREE', 'q', `
      const EYE_VIEW=[160,90], D2R=Math.PI/180, head_az=0.9, head_el=-0.6, gaze=1, view_zoom=1;
      const EYE_FIELD=${/const EYE_FIELD=([^,]+),/.exec(source)?.[1]}, EYE_PITCH=${/EYE_PITCH=([^;]+);/.exec(source)?.[1]};
      const _zaxis=new THREE.Vector3(0,0,1), CAMFIX=new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0,1,0),-Math.PI/2), DESIGN_EYE={ x:5, y:1.2 };
      const cockpit_cam={ layers:{ mask:6 } }, eye={ camera:new THREE.PerspectiveCamera(EYE_FIELD,EYE_VIEW[0]/EYE_VIEW[1],0.05,60), pitch:new THREE.Quaternion() };
      const ownship={ q, group:{ userData:{ eye:{ x:5.2, y:1.25 } } } }, body_offset=(st,x,y,z,out)=>out.set(x,y,z);
      ${lift('eye_place')}
      eye_place(); return eye.camera;`)(THREE, q) as THREE.PerspectiveCamera
    const level = run(new THREE.Quaternion())
    const ahead = new THREE.Vector3(0, 0, -1).applyQuaternion(level.quaternion)
    expect(ahead.x).toBeCloseTo(Math.cos(25 * Math.PI / 180), 6) // along the nose, 25 degrees below its level, not where the head looks
    expect(ahead.y).toBeCloseTo(-Math.sin(25 * Math.PI / 180), 6)
    expect(ahead.z).toBeCloseTo(0, 6)
    expect(level.position.toArray()).toEqual([5.2, 1.25, 0]) // at the eye on the seat
    expect([level.fov, level.aspect, level.layers.mask]).toEqual([120, 16 / 9, 6])
    const roll = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), 0.7), banked = run(roll) // it turns with the airframe
    expect(banked.quaternion.angleTo(roll.clone().multiply(level.quaternion))).toBeCloseTo(0, 6)
    expect(lift('eye_place')).not.toMatch(/head_|glance|gaze|zoom|cockpit_cam\.(position|quaternion)/)
  })

  it('mark every face of the detailed cockpit and nothing else, where each is, afresh when the cockpit is fitted again', () => {
    const k = sharp_kit(), { faces } = cockpit(k)
    expect(k.sharp_stand()).toBe(4)
    const proxies = [...k.sharp.proxies.entries()]
    expect(proxies.map(([face]) => face)).toEqual(faces)
    for (const [face, proxy] of proxies) {
      expect(proxy.geometry).toBe((face as THREE.Mesh).geometry)
      expect(proxy.material).toBe(k.sharp_marker)
      expect(proxy.matrixWorld.equals(face.matrixWorld)).toBe(true)
      expect(proxy.layers.mask).toBe(2) // on the jet's own layer, which the cockpit pass's camera draws
    }
    expect(k.sharp.mask.children.length).toBe(4)
    expect([k.sharp_marker.colorWrite, k.sharp_marker.depthTest, k.sharp_marker.depthWrite, k.sharp_marker.stencilWrite, k.sharp_marker.stencilRef, k.sharp_marker.stencilFunc, k.sharp_marker.stencilZPass])
      .toEqual([false, false, false, true, 1, THREE.AlwaysStencilFunc, THREE.ReplaceStencilOp]) // marks a face's pixels whatever covers them
    faces[0].position.x = 5; faces[0].updateMatrixWorld(true); k.sharp_stand()
    expect(k.sharp.proxies.get(faces[0])!.matrixWorld.elements[12]).toBeCloseTo(5) // followed
    cockpit(k) // fitted again: new faces
    expect(k.sharp_stand()).toBe(4)
    expect(k.sharp.mask.children.length).toBe(4) // the old stand-ins gone
    expect(k.sharp.proxies.has(faces[0])).toBe(false)
  })

  it('draw the frame up, then the cockpit again inside the faces alone, the airframe left out, each material testing the mark for the pass alone', () => {
    const k = sharp_kit(), s = k.state, { panels, airframe } = cockpit(k)
    k.sharp.wanted = true; k.apply_size(); k.cockpit_cam.layers.set(1)
    k.renderer.setRenderTarget(s.frame_target) // the cockpit pass's target
    s.log.length = 0
    k.sharp_pass()
    expect(s.log).toEqual(['merge']) // the frame's samples, before it is read
    const [copy, mask, again] = s.calls
    expect(s.calls.length).toBe(3)
    expect([copy.scene, copy.target, copy.clear]).toEqual([k.sharp.copy, null, true]) // onto the canvas, its colour, depth and stencil cleared first
    expect(k.sharp_copy.uniforms.u_frame.value).toBe(s.picture.texture)
    expect(k.sharp_copy.fragmentShader).not.toMatch(/colorspace_fragment|tonemapping_fragment/) // the frame's bytes passed through as they are
    expect([mask.scene, mask.camera, mask.target, mask.clear]).toEqual([k.sharp.mask, k.cockpit_cam, null, false])
    expect([again.scene, again.camera, again.target, again.clear, again.exterior]).toEqual([k.scene, k.cockpit_cam, null, false, false])
    const cockpit_only = again.stencil.slice(1) // the airframe's material first (ownship.group's children in order), then the cockpit's
    expect(again.stencil[0]).toEqual([false, THREE.AlwaysStencilFunc, 0]) // the airframe's untouched
    for (const st of cockpit_only) expect(st).toEqual([true, THREE.EqualStencilFunc, 1])
    expect([airframe.visible, s.autoClear()]).toEqual([true, true]) // all put back
    expect([(panels.material as THREE.Material).stencilWrite, (panels.material as THREE.Material).stencilFunc, (panels.material as THREE.Material).stencilRef]).toEqual([false, THREE.AlwaysStencilFunc, 0])
    expect(k.sharp.info!.calls).toBe(21) // its cost: every render call's draws
    // no faces laid yet: the copy alone
    const bare = sharp_kit(); bare.sharp.wanted = true; bare.apply_size(); bare.pit_new.root = new THREE.Group()
    bare.sharp_pass()
    expect(bare.state.calls.map((c) => c.scene)).toEqual([bare.sharp.copy])
    expect(bare.sharp.info!.calls).toBe(7)
    expect(bare.state.autoClear()).toBe(true)
  })
})

// The displays of an aircraft with its own cockpit (station.ts), each laid on its glass by seat.ts.
describe("an aircraft's own displays", () => {
  // a pane so wide and high about a place, square to the eye
  const square = (x: number, y: number, z: number, width: number, height: number) => [[x - width / 2, y + height / 2, z], [x + width / 2, y + height / 2, z], [x + width / 2, y - height / 2, z], [x - width / 2, y - height / 2, z]]
  function lain(k: Kit, screens: Record<string, number[][]>, ...faces: Laid['face'][]): Laid[] {
    const list = lay(faces, { joints: {}, cockpit: { screens } } as unknown as Points, k.face_canvas as unknown as Parameters<typeof lay>[2], () => new THREE.MeshBasicMaterial())
    for (const f of list) f.mesh.updateMatrixWorld(true)
    return list
  }
  const sharpen = (k: Kit, f: Laid, dpr = 1) => k.face_sharpen(f as unknown as Face, dpr)
  const draw = () => {}

  it('are drawn at half their own dots at the least, not at all of them', () => {
    // the Typhoon's: 1024 dots over 159 mm, 0.72 m from the eye, 145 pixels of the screen
    const k = kit(), [f] = lain(k, { middle: square(0, 0, -0.72, 0.159, 0.159) }, { glass: 'middle', width: 1024, height: 1024, draw })
    look(k, 1)
    const across = k.face_extent(f.mesh, 1)![0]
    expect(across).toBeCloseTo(145, 0)
    expect(sharpen(k, f)).toBe(true)
    expect([f.canvas.width, f.canvas.height, f.scale]).toEqual([512, 512, 0.5])
    expect(sharpen(k, f)).toBe(false) // and stays there
  })

  it('are drawn twice as fine as they show, left so while the head moves a little, sharpened as it zooms, and smallest off screen', () => {
    const k = kit(), [f] = lain(k, { middle: square(0, 0, -0.72, 0.159, 0.159) }, { glass: 'middle', width: 1024, height: 1024, draw })
    look(k, 1); sharpen(k, f, 2)
    expect(f.canvas.width).toBe(640) // 291 pixels
    look(k, 1.05)
    expect(sharpen(k, f, 2)).toBe(false)
    look(k, 0.93)
    expect(sharpen(k, f, 2)).toBe(false)
    look(k, 2.5)
    expect(sharpen(k, f, 2)).toBe(true)
    expect(f.canvas.width).toBe(1024) // 727 pixels: every dot of its own, whose lines are a dot wide, and no more
    look(k, 4)
    expect(sharpen(k, f, 2)).toBe(true)
    expect(f.canvas.width).toBe(1216) // 1162 pixels, past its own dots
    look(k, 1, new THREE.Vector3(0, 0, 1))
    sharpen(k, f, 2)
    expect(f.canvas.width).toBe(128)
    const thousand = kit(), [g] = lain(thousand, { middle: square(0, 0, -0.72, 0.159, 0.159) }, { glass: 'middle', width: 1000, height: 1000, draw })
    look(thousand, 1); sharpen(thousand, g, 2)
    expect(g.canvas.width).toBe(640)
    look(thousand, 2.5); sharpen(thousand, g, 2)
    expect(g.scale).toBe(1) // its own dots, not 1024: what it lays out to the dot stays on the dots
  })

  it('keep the shape of one wider than it is high, and every dot of one with more than the DDIs may have', () => {
    const k = kit(), [f] = lain(k, { wide: square(0, 0, -0.72, 0.52, 0.215) }, { glass: 'wide', width: 2600, height: 1075, draw })
    look(k, 1); sharpen(k, f)
    expect([f.canvas.width, f.canvas.height]).toEqual([1344, 556]) // 475 pixels across: half its own
    look(k, 6); sharpen(k, f)
    expect([f.canvas.width, f.canvas.height]).toEqual([2600, 1075])
  })

  it('are sized on a sheet by the largest any of its pieces shows', () => {
    const parts = [{ glass: 'far', x: 0, y: 0, width: 100, height: 100 }, { glass: 'near', x: 104, y: 0, width: 200, height: 100 }, { glass: 'behind', x: 308, y: 0, width: 92, height: 100 }, { glass: 'low', x: 404, y: 0, width: 100, height: 100 }]
    const screens = { far: square(-0.1, 0, -1.4, 0.02, 0.02), near: square(0.1, 0.05, -0.9, 0.08, 0.04), behind: square(0, 0, 1, 0.3, 0.3), low: square(0, -0.3, -1.4, 0.02, 0.02) }
    const k = kit(), [f] = lain(k, screens, { glass: 'keys', width: 800, height: 104, parts, draw })
    look(k, 1)
    const near = 0.08 / 0.9 * 760 / 2 / Math.tan(Math.PI / 6) / 200 // pixels to each of its dots
    expect(near).toBeCloseTo(0.2925, 3)
    sharpen(k, f)
    expect(f.canvas.width).toBe(512) // 234 pixels, were the whole sheet as near
    expect(f.canvas.width).toBe(Math.ceil(800 * near * 2 / 64) * 64)
  })

  it('are measured in the pixels the frame has, sheets and all, and drawn again at once when they are resized', () => {
    expect(lift('pit_new_light')).toMatch(/faces_sharpen\(face_dpr\(\)\); \} seat_show\(pit_laid,/)
    expect(lift('station_view')).toMatch(/station_scale\(f,face_scale\(f,at\.width\*dpr\/f\.pixels\[0\]\)\);/)
    const due = new Function(`const laid=[["face_wide",undefined],["face_keys",[{}]]].map(([name,parts])=>({ mesh:{ name }, face:{ parts }, due:9 }));
      const ownship={ group:{ userData:{} } }, pit_new={ windows:[] }, pit_laid=laid, face_sharpen=(f)=>f.mesh.name!=="face_wide";
      ${lift('sharp_faces')} ${lift('faces_sharpen')} faces_sharpen(1); return laid.map(f=>f.due);`)()
    expect(due).toEqual([9, -Infinity])
    const dpr = (frame: unknown, faces: boolean) => new Function('frame_target', 'faces', `const sharp={ faces }, renderer={ domElement:{ width:2880 } }, innerWidth=1440; ${lift('face_dpr')} return face_dpr();`)(frame, faces)
    expect([dpr(null, false), dpr({ width: 1296 }, false), dpr({ width: 1296 }, true)]).toEqual([2, 0.9, 2])
  })
})
