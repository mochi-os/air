// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The model viewer (/air/models): every model the game ships, one at a time,
// to orbit, pan and zoom around. A developer page, English only by decision.
// Models come from the same parse library as the flight, so what shows here is
// what the game draws.
import { useEffect, useRef, useState } from 'react'
import {
  naturalCompare,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  useFormat,
} from '@mochi/web'
import { Loader2 } from 'lucide-react'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { clone as skinned } from 'three/examples/jsm/utils/SkeletonUtils.js'
import { Button } from '@mochi/web/components/ui/button'
import type { GLTF } from 'three/examples/jsm/loaders/GLTFLoader.js'
import amraam_model_url from '../assets/aim120c.glb?url'
import fa18c_model_url from '../assets/fa18c.glb?url'
import fa18c_cockpit_url from '../assets/fa18c-cockpit.glb?url'
import fa18c_cockpit_points from '../assets/fa18c-cockpit.json'
import fa18c_far_url from '../assets/fa18c-far.glb?url'
import rounds_far_url from '../assets/rounds-far.glb?url'
import ford_model_url from '../assets/ford.glb?url'
import ford_ship from '../assets/ford.json'
import aim9m_model_url from '../assets/aim9m.glb?url'
import aim9m_points from '../assets/aim9m.json'
import aim120c_points from '../assets/aim120c.json'
import fa18c_points from '../assets/fa18c.json'
import { fit, point, press, release, wheel, type Points as CockpitPoints, type Ring } from '../game/cockpit'
import * as cycle from '../game/cycle'
import * as falcon from '../game/falcon'
import * as ford from '../game/ford'
import * as fujian from '../game/fujian'
import * as h125 from '../game/h125'
import { built, outfit, pose as hang_pose, type Fittings, type Kind, type Seat } from '../game/hang'
import * as j15t from '../game/j15t'
import * as j20 from '../game/j20'
import * as j35 from '../game/j35'
import { bays, pose, rig, stow, type Bay, type Joint, type Posed } from '../game/joints'
import { model } from '../game/library'
import * as lightning from '../game/lightning'
import * as maverick from '../game/maverick'
import * as munitions from '../game/a10c-stores'
import * as warthog from '../game/a10c'
import { dome, glazed } from '../game/model'
import * as parked from '../game/parked'
import * as rafale from '../game/rafale'
import * as raptor from '../game/raptor'
import { letter } from '../game/lettering'
import { registered } from '../game/registration'
import { deflectors, layout, meatball, raising, stations } from '../game/ship'
import { normalize, PRESETS, SHOWCASE, type Loadout } from '../game/stores'
import * as sr22 from '../game/sr22'
import * as burke from '../game/burke'
import * as su57 from '../game/su57'
import * as tanker from '../game/tanker'
import * as typhoon from '../game/typhoon'
import * as type45 from '../game/type45'
import * as wales from '../game/wales'
import { useMissionConfig } from '../lib/config-store'
import { present } from '../lib/held'
import { turning, type Turning } from './turning'
import * as type055 from '../game/type055'

// The viewer's depth (logarithmicDepthBuffer, below) read inside each triangle:
// at a pixel's middle, past the edge of one that covers only its corner, a wall
// ending just under a skin's edge came out nearer than the skin and drew
// through it as dots
for (const chunk of ['logdepthbuf_pars_vertex', 'logdepthbuf_pars_fragment'] as const)
  THREE.ShaderChunk[chunk] = THREE.ShaderChunk[chunk].replace(/(?<!centroid )varying float vFragDepth/, 'centroid varying float vFragDepth')

// A finish that lies just off another asks to be drawn over it by its polygon
// offset, which counts for nothing once the shader writes the depth itself.
// raise brings such a finish nearer by as much as its depth changes across a
// pixel: read inside each triangle, two depths can come from the opposite sides
// of one, and a registration 1 mm off its skin was speckled with it.
const raised = new WeakSet<THREE.Material>()
function raise(root: THREE.Object3D) {
  root.traverse((object) => {
    for (const material of [(object as THREE.Mesh).material ?? []].flat()) {
      if (!material.polygonOffset || material.polygonOffsetFactor >= 0 || raised.has(material)) continue
      raised.add(material)
      const before = material.onBeforeCompile, key = material.customProgramCacheKey()
      material.onBeforeCompile = function (this: THREE.Material, shader, renderer) {
        before.call(this, shader, renderer)
        shader.fragmentShader = shader.fragmentShader.replace(
          '#include <logdepthbuf_fragment>',
          THREE.ShaderChunk.logdepthbuf_fragment.replace('log2( vFragDepth )', 'log2( max( vFragDepth - fwidth( 1.0 / gl_FragCoord.w ), 1.0 ) )')
        )
      }
      material.customProgramCacheKey = () => `raised ${key}`
    }
  })
}

interface Entry {
  name: string // the asset's file name: the bundle serves it under a content-hashed one
  url: string
  prepare: (gltf: GLTF, renderer: THREE.WebGLRenderer) => THREE.Object3D | Promise<THREE.Object3D> // a clone: the library's stock is shared and never changed in place
  along?: [number, number, number] // where the camera first looks from, about the model's centre: three-quarters from ahead and above unless given
}

// The jet's points for hanging its loadout (hang.ts), and the loadouts its
// button steps through: the setup's presets, and one of each kind of store.
const FITTINGS: Fittings = {
  ...(fa18c_points as unknown as { points: { stores: string[]; hardpoints: Record<string, { rounds: Record<string, Seat> }> } }).points,
  mounts: {
    aim9m: (aim9m_points as unknown as { points: { mount: number[] } }).points.mount,
    aim120c: (aim120c_points as unknown as { points: { mount: number[] } }).points.mount,
    ...Object.fromEntries(Object.entries(built).map(([kind, model]) => [kind, model.points.points.mount])),
  },
}
const LOADOUTS: { name: string; stores: Loadout }[] = [
  { name: 'clean', stores: PRESETS.gun },
  { name: 'Fox 2', stores: PRESETS.fox2 },
  { name: 'Fox 3', stores: PRESETS.fox3 },
  { name: 'showcase', stores: SHOWCASE },
  // the pylons bare, their BRU-32s below them
  { name: 'bare pylons', stores: normalize(Object.fromEntries([2, 3, 5, 7, 8].map((station) => [station, { fixture: 'pylon', stores: [''] }]))) },
  { name: 'strike', stores: normalize(Object.fromEntries([2, 3, 5, 7, 8].map((station) => [station, { fixture: 'pylon', stores: [station === 3 || station === 7 ? 'blu110' : 'blu111'] }]))) },
  { name: 'heavy strike', stores: normalize(Object.fromEntries([2, 3, 5, 7, 8].map((station) => [station, { fixture: 'pylon', stores: [[3, 5, 7].includes(station) ? 'blu117' : 'blu110'] }]))) },
  // pairs on their BRU-33s, and on BRU-55s
  { name: 'pairs', stores: normalize(Object.fromEntries([2, 3, 5, 7, 8].map((station) => [station, { fixture: 'bru33', stores: Array(2).fill(station === 3 || station === 7 ? 'gbu12' : 'blu111') }]))) },
  { name: 'smart pairs', stores: normalize(Object.fromEntries([2, 3, 7, 8].map((station) => [station, { fixture: 'bru55', stores: ['gbu38', 'gbu38'] }]))) },
  { name: 'rockets', stores: normalize(Object.fromEntries([2, 3, 7, 8].map((station) => [station, { fixture: 'bru33', stores: station === 3 || station === 7 ? ['lau10', 'lau61'] : ['lau61', 'lau61'] }]))) },
  { name: 'APKWS', stores: normalize(Object.fromEntries([2, 3, 7, 8].map((station) => [station, { fixture: 'bru33', stores: ['lau68', 'lau68'] }]))) },
  { name: 'Mavericks', stores: normalize(Object.fromEntries([2, 3, 7, 8].map((station) => [station, { fixture: 'lau117', stores: ['agm65e'] }]))) },
  { name: 'HARMs', stores: normalize(Object.fromEntries([2, 3, 7, 8].map((station) => [station, { fixture: 'lau118', stores: ['agm88'] }]))) },
  { name: 'Harpoons', stores: normalize(Object.fromEntries([2, 3, 7, 8].map((station) => [station, { fixture: 'pylon', stores: ['agm84d'] }]))) },
  // the targeting pod, on the left cheek's own pylon and on the centreline's
  { name: 'cheek pod', stores: normalize({ 4: { fixture: 'litening', stores: [] } }) },
  { name: 'centreline pod', stores: normalize({ 5: { fixture: 'litening', stores: [] } }) },
]

// The detailed cockpit (tools/fa18c/cockpit.py), the pilot's in first person,
// with its points file.
const PIT = { file: 'fa18c-cockpit.glb', url: fa18c_cockpit_url, points: fa18c_cockpit_points as unknown as CockpitPoints }

// A distant stage's parts coloured by their vertices, lit as the engine lights them
// (init_far_model), so the viewer shows what a distant jet or round looks like.
const STAGE = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.7, metalness: 0.1 })
function staged(gltf: GLTF): THREE.Object3D {
  const root = gltf.scene.clone(true)
  root.traverse((o) => {
    if ((o as THREE.Mesh).isMesh) (o as THREE.Mesh).material = STAGE
  })
  return root
}

// The distant rounds (rounds-far.glb), each held in a group of its own so it can
// be placed without losing its packed mesh's own transform, as the engine holds them.
function held(gltf: GLTF): Partial<Record<Kind, THREE.Object3D>> {
  const out: Partial<Record<Kind, THREE.Object3D>> = {}
  for (const name of ['aim9m', 'aim120c'] as Kind[]) {
    const part = staged(gltf).getObjectByName(name)
    const group = new THREE.Group()
    if (part) group.add(part)
    out[name] = group
  }
  return out
}

const MODELS: Entry[] = [
  // The F/A-18C's distant stages (tools/fa18c stages.py and decimate.py), in
  // its own frame: the medium stage gear up, wearing the loadout its button
  // hangs, and beside it to port the far silhouette.
  {
    name: 'fa18c-far.glb',
    url: fa18c_far_url,
    prepare: (gltf: GLTF) => {
      const stage = staged(gltf)
      for (const name of (fa18c_points as unknown as { points: { stores: string[] } }).points.stores) {
        const part = stage.getObjectByName(name)
        if (part) part.visible = false
      }
      const down = stage.getObjectByName('down')
      if (down) down.visible = false
      const far = stage.getObjectByName('far')
      if (far) far.position.z -= 14
      return stage
    },
  },
  // The rounds' distant stage, one part per missile in its own frame, laid side by side.
  {
    name: 'rounds-far.glb',
    url: rounds_far_url,
    prepare: (gltf: GLTF) => {
      const rounds = held(gltf)
      const group = new THREE.Group()
      Object.values(rounds).forEach((round, i) => {
        round.position.z = i * 0.8
        group.add(round)
      })
      return group
    },
  },
  // The cockpit's controls are bones of its skinned meshes: a clone needs its
  // own skeleton (SkeletonUtils), or it would pose the library's stock.
  // Its bones need their world matrices before its bounds are read, and it is
  // seen as the pilot sees it, from aft and above.
  {
    name: PIT.file,
    url: PIT.url,
    prepare: (gltf: GLTF) => {
      const pit = skinned(gltf.scene)
      pit.updateMatrixWorld(true)
      return pit
    },
    along: [-1, 0.45, 0.15] as [number, number, number],
  },
  // Our own missiles as tools/missiles/build.py builds them, at rest.
  { name: 'aim120c.glb', url: amraam_model_url, prepare: (gltf: GLTF) => gltf.scene.clone(true) },
  { name: 'aim9m.glb', url: aim9m_model_url, prepare: (gltf: GLTF) => gltf.scene.clone(true) },
  // Our own bombs, rockets, rocket pods and bomb rack as tools/bombs, tools/rockets
  // and tools/racks build them, hung, while each sits beside the game as
  // <kind>-new.glb, or under its own name once shipped (hang.ts built).
  ...Object.entries(built).map(([kind, model]) => ({ name: model.file ?? `${kind}-new.glb`, url: model.url, prepare: (gltf: GLTF) => gltf.scene.clone(true) })),
  // Our own A-10C as tools/a10 builds it, and its cockpit, seen as the pilot sees
  // it.
  ...Object.entries(warthog.built).map(([name, url]) => ({
    name,
    url,
    prepare: (gltf: GLTF) => {
      const model = name.includes('cockpit') ? skinned(gltf.scene) : gltf.scene.clone(true)
      model.updateMatrixWorld(true)
      return model
    },
    along: name.includes('cockpit') ? ([-1, 0.45, 0.15] as [number, number, number]) : undefined,
  })),
  // Our own Mavericks and their launcher as tools/maverick builds them.
  ...Object.entries(maverick.built).map(([name, url]) => ({ name, url, prepare: (gltf: GLTF) => gltf.scene.clone(true) })),
  // The Air Force stores of tools/stores and tools/bombs.
  ...Object.entries(munitions.built).map(([name, url]) => ({ name, url, prepare: (gltf: GLTF) => gltf.scene.clone(true) })),
  // Our own KC-30A and its drogue as tools/kc30a builds them.
  ...Object.entries(tanker.built).map(([name, url]) => ({ name, url, prepare: (gltf: GLTF) => gltf.scene.clone(true) })),
  // Our own F-35s as tools/f35 builds them, nothing hung under their wings, and
  // the cockpit, seen as the pilot sees it.
  ...Object.entries(lightning.built).map(([name, url]) => {
    if (!name.includes('cockpit')) return { name, url, prepare: (gltf: GLTF) => lightning.clean(gltf.scene) }
    const prepare = (gltf: GLTF) => {
      const pit = skinned(gltf.scene)
      pit.updateMatrixWorld(true)
      return pit
    }
    return { name, url, prepare, along: [-1, 0.45, 0.15] as [number, number, number] }
  }),
  // Our own F-22A as tools/f22 builds it, nothing hung under its wings, and its
  // cockpit, seen as the pilot sees it.
  ...Object.entries(raptor.built).map(([name, url]) => {
    if (!name.includes('cockpit')) return { name, url, prepare: (gltf: GLTF) => raptor.clean(gltf.scene) }
    const prepare = (gltf: GLTF) => {
      const pit = skinned(gltf.scene)
      pit.updateMatrixWorld(true)
      return pit
    }
    return { name, url, prepare, along: [-1, 0.45, 0.15] as [number, number, number] }
  }),
  // Our own F-16Cs, their cockpit and their HARM as tools/f16 builds them.
  ...falcon.views.map(({ prepare, ...view }) => ({ ...view, prepare: (gltf: GLTF) => prepare(gltf.scene) })),
  // The Rafale (game/rafale.ts), its missiles and its cockpit, the
  // cockpit seen as the pilot sees it.
  ...Object.entries(rafale.built).map(([name, url]) => ({
    name,
    url,
    prepare: (gltf: GLTF) => {
      const model = name.includes('cockpit') ? skinned(gltf.scene) : gltf.scene.clone(true)
      model.updateMatrixWorld(true)
      return model
    },
    along: name.includes('cockpit') ? ([-1, 0.45, 0.15] as [number, number, number]) : undefined,
  })),
  // Our own Su-57, its cockpit and its missiles as tools/su57 builds them, the
  // cockpit seen from above its seat, over the headrest.
  ...Object.entries(su57.built).map(([name, url]) => ({
    name,
    url,
    prepare: (gltf: GLTF) => {
      const model = skinned(gltf.scene)
      model.updateMatrixWorld(true)
      return model
    },
    along: name.includes('cockpit') ? ([-0.6, 0.8, -0.35] as [number, number, number]) : undefined,
  })),
  // Our own J-15T and its missiles as tools/j15t builds them, nothing hung
  // under its wings, and its cockpit, seen over the headrest.
  ...Object.entries(j15t.built).map(([name, url]) => {
    if (!name.includes('cockpit')) return { name, url, prepare: (gltf: GLTF) => j15t.clean(gltf.scene) }
    const prepare = (gltf: GLTF) => {
      const pit = skinned(gltf.scene)
      pit.updateMatrixWorld(true)
      return pit
    }
    return { name, url, prepare, along: [-0.8, 0.6, -0.2] as [number, number, number] }
  }),
  // Our own J-20 as tools/j20 builds it, nothing hung under its wings, and its
  // cockpit, seen as the pilot sees it.
  ...Object.entries(j20.built).map(([name, url]) => {
    if (!name.includes('cockpit')) return { name, url, prepare: (gltf: GLTF) => j20.clean(gltf.scene) }
    const prepare = (gltf: GLTF) => {
      const pit = skinned(gltf.scene)
      pit.updateMatrixWorld(true)
      return pit
    }
    return { name, url, prepare, along: [-1, 0.45, 0.15] as [number, number, number] }
  }),
  // Our own J-35 as tools/j35 builds it, nothing hung under its wings, and its
  // cockpit, seen over the headrest.
  ...Object.entries(j35.built).map(([name, url]) => {
    if (!name.includes('cockpit')) return { name, url, prepare: (gltf: GLTF) => j35.clean(gltf.scene) }
    const prepare = (gltf: GLTF) => {
      const pit = skinned(gltf.scene)
      pit.updateMatrixWorld(true)
      return pit
    }
    return { name, url, prepare, along: [-0.8, 0.6, -0.2] as [number, number, number] }
  }),
  // Our own Cirrus SR22 and SR22T as tools/sr22 builds them, their parachute,
  // and the cockpit both share, with the SR22's own markings.
  ...Object.entries(sr22.built).map(([name, url]) => {
    if (!name.includes('cockpit')) return { name, url, prepare: (gltf: GLTF) => sr22.shown(name, gltf.scene) }
    const prepare = (gltf: GLTF) => {
      const pit = skinned(gltf.scene)
      pit.getObjectByName('variant_sr22t')?.scale.setScalar(0)
      pit.updateMatrixWorld(true)
      return pit
    }
    return { name, url, prepare, along: [-1, 0.45, 0.15] as [number, number, number] }
  }),
  // Our own H125 as tools/h125 builds it, as it comes and with its optional
  // sling hook, and its cockpit, seen from behind and above, over the seats,
  // toward its panel.
  ...Object.entries(h125.built)
    .filter(([name]) => !name.includes('cockpit'))
    .map(([name, url]) => ({ name: `${name} (sling hook)`, url, prepare: (gltf: GLTF) => h125.shown(gltf.scene, true) })),
  ...Object.entries(h125.built).map(([name, url]) => ({
    name,
    url,
    prepare: (gltf: GLTF) => {
      const model = name.includes('cockpit') ? skinned(gltf.scene) : h125.shown(gltf.scene)
      model.updateMatrixWorld(true)
      return model
    },
    along: name.includes('cockpit') ? ([-1, 0.45, 0.15] as [number, number, number]) : undefined,
  })),
  // Our own Typhoon, its missiles and its cockpit as tools/typhoon builds them,
  // the cockpit seen as the pilot sees it, and of its distant stages the medium
  // one gear up with every store's fittings, the far silhouette beside it.
  ...Object.entries(typhoon.built).map(([name, url]) => ({
    name,
    url,
    prepare: (gltf: GLTF) => {
      if (name.includes('-far')) {
        const stage = staged(gltf)
        const down = stage.getObjectByName('down')
        if (down) down.visible = false
        const far = stage.getObjectByName('far')
        if (far) far.position.z -= 14
        return stage
      }
      const model = skinned(gltf.scene) // the jet's moving parts are bones too
      model.updateMatrixWorld(true)
      return model
    },
    along: name.includes('cockpit') ? ([-1, 0.45, 0.15] as [number, number, number]) : undefined,
  })),
  // Our own Arleigh Burke as tools/burke builds her, in USS Ted Stevens' marks.
  ...Object.entries(burke.built).map(([name, url]) => ({ name, url, prepare: (gltf: GLTF) => gltf.scene.clone(true) })),
  // The same model as another ship of her class, by the marks she wears.
  ...Object.entries(burke.marks)
    .filter(() => 'burke.glb' in burke.built)
    .map(([name, url]) => ({ name, url: burke.built['burke.glb'], prepare: (gltf: GLTF, renderer: THREE.WebGLRenderer) => burke.wear(gltf.scene.clone(true), url, renderer) })),
  // Their long-range missiles, the Standard Missiles 2 and 6, as tools/burke/missiles builds them.
  ...Object.entries(burke.missiles).map(([name, url]) => ({ name, url, prepare: (gltf: GLTF) => gltf.scene.clone(true) })),
  // Our own HMS Defender and her missiles as tools/type45 builds them.
  ...Object.entries(type45.built).map(([name, url]) => ({ name, url, prepare: (gltf: GLTF) => gltf.scene.clone(true) })),
  // The Gerald R. Ford's missiles as tools/ford/missiles builds them.
  ...Object.entries(ford.missiles).map(([name, url]) => ({ name, url, prepare: (gltf: GLTF) => gltf.scene.clone(true) })),
  // Our own HMS Prince of Wales as tools/wales builds her.
  ...Object.entries(wales.built).map(([name, url]) => ({ name, url, prepare: (gltf: GLTF) => gltf.scene.clone(true) })),
  // Our own Type 055 destroyer as tools/type055 builds her, in Zhuhai's marks.
  ...Object.entries(type055.built).map(([name, url]) => ({ name, url, prepare: (gltf: GLTF) => gltf.scene.clone(true) })),
  // The same model as Anqing, by the marks she wears.
  ...Object.entries(type055.marks)
    .filter(() => type055.hull !== undefined)
    .map(([name, url]) => ({ name, url: type055.hull!, prepare: (gltf: GLTF, renderer: THREE.WebGLRenderer) => burke.wear(gltf.scene.clone(true), url, renderer) })),
  // Their missile, the HHQ-9, as tools/type055/missiles builds it.
  ...Object.entries(type055.missiles).map(([name, url]) => ({ name, url, prepare: (gltf: GLTF) => gltf.scene.clone(true) })),
  // Our own Fujian as tools/fujian builds her.
  ...Object.entries(fujian.built).map(([name, url]) => ({ name, url, prepare: (gltf: GLTF) => gltf.scene.clone(true) })),
  // Her missile, the HQ-10, as tools/fujian/missiles builds it.
  ...Object.entries(fujian.missiles).map(([name, url]) => ({ name, url, prepare: (gltf: GLTF) => gltf.scene.clone(true) })),
  // Our own F/A-18C as tools/fa18c/build.py builds it, at rest: gear up, every
  // surface neutral, clean (its stores hidden but the wingtip rails) until its
  // button hangs a loadout.
  {
    name: 'fa18c.glb',
    url: fa18c_model_url,
    prepare: (gltf: GLTF) => {
      const jet = gltf.scene.clone(true)
      for (const name of (fa18c_points as unknown as { points: { stores: string[] } }).points.stores) {
        const part = jet.getObjectByName(name)
        if (part) part.visible = false
      }
      // its gear and wells undrawn behind their shut doors, as in the game: the wheels stand up into the intakes' ducts
      stow(bays(jet, rig(jet, MOTION.joints)), () => 0)
      return jet
    },
  },
  // Our own Gerald R. Ford, the carrier the game flies from, as
  // tools/ford/build.py builds it, at rest: elevators up, deflectors flush,
  // the port whips upright; but its catapult control stations raised, which
  // at rest lie hidden under the deck. The rebuilt one beside it, until it
  // takes over.
  ...[{ name: 'ford.glb', url: ford_model_url }, ...Object.entries(ford.built).map(([name, { url }]) => ({ name, url }))].map(({ name, url }) => ({
    name,
    url,
    prepare: (gltf: GLTF) => {
      const ship = gltf.scene.clone(true)
      for (const [part, offset] of Object.entries(stations(FORDS[name].joints)))
        ship.getObjectByName(part)?.position.add(new THREE.Vector3(...offset))
      return ship
    },
  })),
  // The light models parked on the decks and the airfield (tools/parked).
  ...Object.entries(parked.built).map(([name, url]) => ({ name, url, prepare: (gltf: GLTF) => parked.near(gltf.scene) })),
]
  .filter((entry, k, all) => all.findIndex((other) => other.name === entry.name) === k) // a store that hangs comes from hang.ts and again from its aircraft's own list
  .sort((a, b) => naturalCompare(a.name, b.name))

// The part a model is centred on and turned about, where its middle is in the
// air beside it: the LUU-2's flare, its open parachute far behind.
const about = (name: string) => (name.startsWith('luu2') ? 'body' : undefined)

// Each Ford's ship file read, by its model's name, for posing its blast
// deflectors (the JSON's points are number[], the contract's tuples)
type Ford = ReturnType<typeof layout>
const FORDS: Record<string, Ford> = Object.fromEntries(
  Object.entries({ 'ford.glb': ford_ship as unknown, ...Object.fromEntries(Object.entries(ford.built).map(([name, { ship }]) => [name, ship])) }).map(
    ([name, ship]) => [name, layout(ship as Parameters<typeof layout>[0])]
  )
)
const RESTS = new WeakMap<THREE.Object3D, THREE.Quaternion>()

// lift poses the Ford's blast deflectors a number of seconds into their raise
// and their struts with them, each joint turned about its axis from where it
// rests, as the engine turns them.
function lift(ship: THREE.Object3D, ford: Ford, seconds: number): void {
  for (const [name, value] of Object.entries(deflectors(ford, seconds))) {
    const part = ship.getObjectByName(name)
    const joint = ford.joints[name]
    if (!part || !joint) continue
    let rest = RESTS.get(part)
    if (!rest) RESTS.set(part, (rest = part.quaternion.clone()))
    part.quaternion
      .copy(rest)
      .multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(...joint.axis).normalize(), value))
  }
}

// The model whose parts the Motion button moves, the F/A-18C: its joints, and
// its motion (cycle.ts)
const MOTION = {
  file: 'fa18c.glb',
  joints: (fa18c_points as unknown as { joints: Record<string, Joint> }).joints,
  motion: () => cycle.fa18c(),
}

// The built store whose parts the Motion button moves when it is shown: a
// bomb with a retarding tail or folding wings, opened and shut on its drive
// as the engine opens a released one (hang.ts pose)
function opening(name: string) {
  const model = built[name.replace(/(-new)?\.glb$/, '') as Kind]
  return model && Object.values(model.points.joints ?? {}).some((j) => j.drive === 'open') ? model : undefined
}

// A ship's points file, loaded when her Motion button is first pressed: copied
// beside her model as <ship>.json, or <ship>-new.json until she ships,
// whichever ship of her class is shown.
// The Ford's comes with her, less the parts her own button or the viewer has
// already moved. A distant model has no moving parts.
const SHIPS = import.meta.glob<cycle.Ship>('../assets/{burke,fujian,type055,type45,wales}{,-new}.json', { import: 'default' })
type Moving = { joints: Record<string, Joint>; motion: cycle.Motion }
function vessel(name: string): (() => Promise<Moving>) | undefined {
  if (name.includes('-far')) return undefined
  const moving = (ship: cycle.Ship) => ({ joints: ship.joints, motion: cycle.ship(ship) })
  if (!(name in FORDS)) {
    const model = name.split(/[-.]/)[0]
    const points = SHIPS[`../assets/${model}.json`] ?? SHIPS[`../assets/${model}-new.json`]
    return points && (() => points().then(moving))
  }
  const still = new Set([...Object.keys(stations(FORDS[name].joints)), ...Object.keys(deflectors(FORDS[name], 0))])
  const ship = (name === 'ford.glb' ? ford_ship : ford.built[name].ship) as unknown as cycle.Ship
  return () => Promise.resolve(moving({ ...ship, joints: Object.fromEntries(Object.entries(ship.joints).filter(([part]) => !still.has(part))) }))
}

// An aircraft moves by its points file and a file of its own, by its model's
// name: game/motion/<name>.ts for <name>-new.glb, or <name>.glb once it has
// shipped, exporting motion(points)
// (cycle.ts aircraft). One without that file has no Motion button yet.
const AIRCRAFT = import.meta.glob<(points: cycle.Aircraft) => cycle.Motion>(['../game/motion/*.ts', '!../game/motion/*.test.ts'], { import: 'motion' })
const POINTS = import.meta.glob<cycle.Aircraft>(['../assets/*-new.json', '../assets/{aim9x,aster30,ceptor,hhq9,f22,f35a,f35b,f35c,hq10,rim116,rim162,rafale,at730,hammer,paveway4,mica-infrared,mica-radar,typhoon,meteor,asraam,scalp,j15t,pl10,pl15,yj83k,j20,su57,r77m,r74m2,kh58,kh69,lau10,lau68,zuni,j35,h125,f16c52,f16c52plus,kc30a,sr22,sr22t,pl15e,a10c,lau131,apkws,sm2,sm6,agm84d,agm88,lau61,hydra70,lau118,litening-left,litening-right,litening-british,litening-pylon,agm65d,agm65e,agm65g,agm65h,agm65l,cbu87,cbu97,cbu103,cbu105,ter9a,lau105,suu25,luu2,alq184,tank600,blu111,blu110,blu117,bsu86,mk82,mk84,gbu38,gbu32,gbu31,gbu12,gbu16,gbu10,gbu54,bru33,bru55,bsu49,gbu10_plain,gbu12_plain,gbu31_plain,gbu38_plain,gbu54_plain,lau117,lau88}.json'], { import: 'default' })
function flying(name: string): (() => Promise<Moving>) | undefined {
  const model = name.match(/^(.+?)(?:-new)?\.glb/)?.[1]
  const own = AIRCRAFT[`../game/motion/${model}.ts`]
  const file = POINTS[`../assets/${model}.json`] ?? POINTS[`../assets/${model}-new.json`]
  return own && file && (() => Promise.all([own(), file()]).then(([motion, points]) => ({ joints: points.joints, motion: motion(points) })))
}

// run moves a shown model's parts, redrawn each frame, until the function it
// answers stops them and puts each back where it stood. `hidden` finds what
// lies behind shut doors (joints.ts bays), drawn only while they are open.
function run(shown: THREE.Object3D, joints: Record<string, Joint>, motion: cycle.Motion, draw: () => void, hidden?: (posed: Posed[]) => Bay[]): () => void {
  // a model shown already posed gives its joints as they rest
  const posed: Posed[] = shown.userData.posed?.() ?? rig(shown, joints)
  const list = hidden?.(posed) ?? []
  const stood = posed.map((p) => ({
    position: p.object.position.clone(),
    quaternion: p.object.quaternion.clone(),
    scale: p.object.scale.clone(),
    visible: p.object.visible,
    influences: p.morphs.map((m) => m.mesh.morphTargetInfluences?.[m.index] ?? 0),
  }))
  let frame = 0
  let last = performance.now()
  const step = (now: number) => {
    motion.step(Math.min((now - last) / 1000, 0.1))
    last = now
    pose(posed, motion.value)
    stow(list, (drive) => motion.value(drive, '')) // a bay's drives, the doors' and the legs', take no joint's name
    draw()
    frame = requestAnimationFrame(step)
  }
  frame = requestAnimationFrame(step)
  return () => {
    cancelAnimationFrame(frame)
    stow(list, () => 0)
    posed.forEach((p, i) => {
      p.object.position.copy(stood[i].position)
      p.object.quaternion.copy(stood[i].quaternion)
      p.object.scale.copy(stood[i].scale)
      p.object.visible = stood[i].visible
      p.morphs.forEach((m, k) => {
        if (m.mesh.morphTargetInfluences) m.mesh.morphTargetInfluences[m.index] = stood[i].influences[k]
      })
    })
    draw()
  }
}

// The Ford's lens lights as the game draws them (engine.ts,
// build_carrier_deck_aids and update_ols): dots a fixed size on the screen in
// the game's colours, what they show (ship.ts meatball) for the camera as the
// pilot's eye; the wave-off lights flashing when asked.
type Lighting = 'off' | 'on' | 'waveoff'
const LIGHTINGS: Lighting[] = ['off', 'on', 'waveoff']
const POINT_HEIGHT = 1620 // the drawing height at which a dot is its size in pixels

interface Lens {
  group: THREE.Group
  waveoff: THREE.Points
  update: (eye: THREE.Vector3, height: number) => void
}

function lens(ford: Ford): Lens | null {
  const l = ford.lens
  if (!l) return null
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 64
  const context = canvas.getContext('2d')!
  const gradient = context.createRadialGradient(32, 32, 0, 32, 32, 32)
  gradient.addColorStop(0, 'rgba(255,255,255,1)')
  gradient.addColorStop(0.36, 'rgba(255,255,255,1)')
  gradient.addColorStop(0.6, 'rgba(255,255,255,0.3)')
  gradient.addColorStop(1, 'rgba(255,255,255,0)')
  context.fillStyle = gradient
  context.fillRect(0, 0, 64, 64)
  const dot = new THREE.CanvasTexture(canvas)
  const dots: { material: THREE.PointsMaterial; size: number }[] = [] // each dot's material, its size at POINT_HEIGHT
  const points = (
    positions: number[][],
    size: number,
    color: number | null,
    blending: THREE.Blending
  ) => {
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute(
      'position',
      new THREE.BufferAttribute(new Float32Array(positions.flat()), 3)
    )
    const material = new THREE.PointsMaterial({
      map: dot,
      transparent: true,
      blending,
      depthWrite: false,
      sizeAttenuation: false,
    })
    if (color === null) {
      material.vertexColors = true
      geometry.setAttribute(
        'color',
        new THREE.BufferAttribute(new Float32Array([1, 0.62, 0]), 3)
      )
    } else material.color.set(color)
    dots.push({ material, size })
    const shown = new THREE.Points(geometry, material)
    shown.frustumCulled = false
    return shown
  }
  const group = new THREE.Group()
  const datum = points(l.lights.datum, 7, 0x35e06a, THREE.AdditiveBlending) // the cut lights stay dark (ship.ts meatball)
  const waveoff = points(l.lights.waveoff, 7, 0xff2a1e, THREE.AdditiveBlending)
  const ball = points([l.position], 11, null, THREE.NormalBlending)
  group.add(datum, waveoff, ball)
  const update = (eye: THREE.Vector3, height: number) => {
    for (const d of dots) d.material.size = (d.size * height) / POINT_HEIGHT
    const seen = meatball(ford, [eye.x, eye.y, eye.z])
    datum.visible = seen.lit
    ball.visible = !!seen.ball
    if (!seen.ball) return
    const position = ball.geometry.attributes.position as THREE.BufferAttribute
    position.setY(0, seen.ball.height)
    position.needsUpdate = true
    const color = ball.geometry.attributes.color as THREE.BufferAttribute
    color.setXYZ(0, 1, seen.ball.low ? 0.1 : 0.62, 0)
    color.needsUpdate = true
  }
  return { group, waveoff, update }
}

interface View {
  renderer: THREE.WebGLRenderer
  scene: THREE.Scene
  camera: THREE.PerspectiveCamera
  controls: OrbitControls
  turning: Turning
  shown: THREE.Object3D | null
  radius: number
  lens: Lens | null // the Ford's lens lights while they are shown
  sky: THREE.Texture // what the glass reflects: a clear day sky (dome())
  draw: () => void
}

// polygons counts the triangles the model draws.
function polygons(object: THREE.Object3D): number {
  let count = 0
  object.traverseVisible((o) => {
    const mesh = o as THREE.Mesh
    if (!mesh.isMesh || !mesh.geometry) return
    const index = mesh.geometry.index
    const position = mesh.geometry.attributes.position
    count += Math.floor(
      (index ? index.count : position ? position.count : 0) / 3
    )
  })
  return count
}

const LOADING = 'Loading…' // the status while a model downloads and is read

// The light sky blue behind the model, and how much of the screen the model
// reaches across when it is first shown.
const BACKGROUND = '#87cefa'
const FILL = 0.7

// frame puts the camera on a three-quarter view from above, at the nearest
// distance where everything the model shows is on the screen, centred there. It
// is measured on the vertices drawn: a box round an aircraft has empty corners
// that reach well past it, and hidden parts would count. The view then turns
// about the model's middle, or about the part named, which it is centred on.
function frame(view: View, object: THREE.Object3D, from: [number, number, number] = [1, 0.6, 1], named?: string): void {
  const { camera, controls } = view
  const along = new THREE.Vector3(...from).normalize()
  camera.position.copy(along)
  camera.lookAt(0, 0, 0)
  const turned = camera.quaternion.clone().invert() // into the camera's axes: x right, y up, z towards it
  const high = Math.tan((camera.fov * Math.PI) / 360) * FILL
  const wide = high * camera.aspect
  const box = new THREE.Box3()
  const vertex = new THREE.Vector3()
  let [right, left, top, bottom] = [-Infinity, -Infinity, -Infinity, -Infinity]
  object.updateMatrixWorld(true)
  object.traverseVisible((o) => {
    const mesh = o as THREE.Mesh
    if (!mesh.isMesh) return
    const total = mesh.geometry.attributes.position?.count ?? 0
    for (let i = 0; i < total; i++) {
      mesh.getVertexPosition(i, vertex).applyMatrix4(mesh.matrixWorld)
      box.expandByPoint(vertex)
      vertex.applyQuaternion(turned)
      right = Math.max(right, vertex.x + wide * vertex.z)
      left = Math.max(left, -vertex.x + wide * vertex.z)
      top = Math.max(top, vertex.y + high * vertex.z)
      bottom = Math.max(bottom, -vertex.y + high * vertex.z)
    }
  })
  if (box.isEmpty()) return
  const sphere = box.getBoundingSphere(new THREE.Sphere())
  const part = named ? object.getObjectByName(named) : undefined
  const centre = part ? new THREE.Box3().setFromObject(part).getCenter(new THREE.Vector3()) : sphere.center.clone()
  const seen = centre.clone().applyQuaternion(turned)
  const across = part ? [seen.x, seen.y] : [(right - left) / 2, (top - bottom) / 2]
  const distance = Math.max(Math.max(right - across[0], left + across[0]) / wide, Math.max(top - across[1], bottom + across[1]) / high) - seen.z
  view.radius = sphere.radius || 1
  controls.target.set(across[0], across[1], seen.z).applyQuaternion(camera.quaternion)
  camera.position.copy(controls.target).addScaledVector(along, distance)
  controls.minDistance = view.radius / 1000
  controls.maxDistance = distance * 10
  view.turning.about(object, centre)
  controls.update()
}

// file is the model the URL names (?file=ford.glb); an unknown or missing one shows
// the first. onFile puts a switch back in the URL, so a view can be linked to.
export function ModelViewer({
  file,
  onFile,
}: {
  file?: string
  onFile: (file: string) => void
}) {
  const mount = useRef<HTMLDivElement>(null)
  const view = useRef<View | null>(null)
  const [status, setStatus] = useState(LOADING) // empty once the model is drawn
  const [count, setCount] = useState<number | null>(null) // the shown model's polygons
  const [raised, setRaised] = useState(false) // the Ford's blast deflectors asked up
  const [lighting, setLighting] = useState<Lighting>('off') // the Ford's lens lights
  const [worn, setWorn] = useState(0) // the F/A-18C's loadout, from LOADOUTS
  const [moving, setMoving] = useState(false) // every moving part driven back and forth
  const [loaded, setLoaded] = useState<THREE.Object3D | null>(null) // the shown model, once drawn
  const time = useRef(0) // how many seconds into their raise they stand
  const { formatNumber } = useFormat()
  const [config] = useMissionConfig()
  const models = MODELS.filter((m) => present(m.url)) // those this copy has, as the settings' answer says
  const chosen = (models.find((m) => m.name === file) ?? models[0]).name
  const registration = registered(config.registration) // the player's own, on a model that carries one

  useEffect(() => {
    const host = mount.current
    if (!host) return
    let renderer: THREE.WebGLRenderer
    try {
      // Depth kept to a share of the distance, not of the clip planes: zoomed
      // to the cursor, the orbit target can lie a few metres from the camera
      // with the model 80 m off, its near plane then millimetres, and a door
      // 5 cm in front of a wall drew through it in stripes
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        logarithmicDepthBuffer: true,
      })
    } catch {
      setStatus('WebGL is not available in this browser')
      return
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    renderer.setClearColor(BACKGROUND)
    renderer.domElement.style.display = 'block'
    host.appendChild(renderer.domElement)
    const scene = new THREE.Scene()
    const zenith = 0xdfe8f2
    const ground = 0x54595e
    scene.add(new THREE.HemisphereLight(zenith, ground, 2.2))
    // A light carried by the camera, up and to the left of it: whatever side
    // the model is turned to is the lit side.
    const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 1000)
    const lamp = new THREE.DirectionalLight(0xffffff, 2.0)
    lamp.position.set(-1, 1, 0)
    lamp.target.position.set(0, 0, -1)
    camera.add(lamp, lamp.target)
    scene.add(camera)
    const controls = new OrbitControls(camera, renderer.domElement)
    controls.zoomToCursor = true // a carrier is 333 m long: zooming into the middle of it would never reach the part under the pointer
    const current: View = {
      renderer,
      scene,
      camera,
      controls,
      turning: turning(camera, controls),
      shown: null,
      radius: 1,
      lens: null,
      // what the glass reflects: the game's clear day sky (its zenith, horizon
      // and the field below, read off the game's own rendering), not the
      // studio light, whose near-white overhead turned the windscreen's gold
      // reflection a flat cream over the whole pane
      sky: dome(renderer, 0x48669a, 0x8aa2bc, 0x585b5a),
      draw: () => {
        // The clip planes follow the zoom, so a detail a metre away and the
        // far end of the ship both keep their depth precision.
        const distance = camera.position.distanceTo(controls.target)
        camera.near = Math.max(current.radius / 1e5, distance / 1000)
        camera.far = distance + current.radius * 4
        camera.updateProjectionMatrix()
        current.lens?.update(camera.position, renderer.domElement.height)
        renderer.render(scene, camera)
      },
    }
    controls.addEventListener('change', current.draw)
    const fit = () => {
      const width = host.clientWidth
      const height = host.clientHeight
      if (!width || !height) return
      renderer.setSize(width, height)
      camera.aspect = width / height
      current.draw()
    }
    const observer = new ResizeObserver(fit)
    observer.observe(host)
    fit()
    view.current = current
    return () => {
      observer.disconnect()
      current.turning.dispose()
      controls.dispose()
      view.current = null
      // dispose() does not hand the WebGL context back; forceContextLoss
      // first, as the loadout preview does.
      current.sky.dispose()
      renderer.forceContextLoss()
      renderer.dispose()
      renderer.domElement.remove()
    }
  }, [])

  useEffect(() => {
    const current = view.current
    if (!current) return
    const entry = MODELS.find((m) => m.name === chosen)
    if (!entry) return
    let wanted = true
    setStatus(LOADING)
    setCount(null)
    setLoaded(null)
    const abandoned = () => !wanted || view.current !== current
    model(entry.url, current.renderer).then((gltf) => (abandoned() ? null : entry.prepare(gltf, current.renderer))).then(
      (shown) => {
        if (!shown || abandoned()) return
        if (current.shown) current.scene.remove(current.shown)
        current.shown = shown
        glazed(current.shown, current.sky)
        time.current = 0 // a fresh model stands at rest
        current.scene.add(current.shown)
        frame(current, current.shown, entry.along, about(entry.name))
        current.draw()
        setCount(polygons(current.shown))
        setLoaded(current.shown)
        setStatus('')
      },
      (error) => {
        if (wanted)
          setStatus(
            `Could not load ${entry.name}: ${(error as Error)?.message || error}`
          )
      }
    )
    return () => {
      wanted = false
    }
  }, [chosen])

  useEffect(() => {
    if (!loaded || !letter(loaded, registration)) return
    raise(loaded)
    view.current?.draw()
  }, [loaded, registration])

  // The Ford's blast deflectors move toward up or down in real time, along
  // their measured raise (backwards to lower), redrawn each frame until they
  // stand there.
  useEffect(() => {
    const current = view.current
    const ship = FORDS[chosen]
    if (!current?.shown || !ship || count === null) return
    const shown = current.shown
    const up = raising(ship)
    const target = raised ? up : 0
    let frame = 0
    let last = performance.now()
    const step = (now: number) => {
      const dt = Math.min((now - last) / 1000, 0.1)
      last = now
      time.current = THREE.MathUtils.clamp(time.current + THREE.MathUtils.clamp(target - time.current, -dt, dt), 0, up)
      lift(shown, ship, time.current)
      current.draw()
      if (time.current !== target) frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [raised, count, chosen])

  // The Ford's lens lights, shown as asked, the wave-off lights flashing at
  // the game's rate (lit 200 ms in each 400) while they are asked for.
  useEffect(() => {
    const current = view.current
    const ship = FORDS[chosen]
    if (!current || !loaded || !ship || lighting === 'off')
      return
    const shown = lens(ship)
    if (!shown) return
    current.lens = shown
    current.scene.add(shown.group)
    shown.waveoff.visible = false
    current.draw()
    let frame = 0
    if (lighting === 'waveoff') {
      const step = (now: number) => {
        shown.waveoff.visible = now % 400 < 200
        current.draw()
        frame = requestAnimationFrame(step)
      }
      frame = requestAnimationFrame(step)
    }
    return () => {
      cancelAnimationFrame(frame)
      current.scene.remove(shown.group)
      current.lens = null
      shown.group.traverse((o) => {
        const p = o as THREE.Points
        if (p.isPoints) {
          p.geometry.dispose()
          ;(p.material as THREE.PointsMaterial).map?.dispose()
          ;(p.material as THREE.PointsMaterial).dispose()
        }
      })
      current.draw()
    }
  }, [lighting, loaded, chosen])

  // While asked, every moving part of the F/A-18C goes back and forth through
  // its travel at its pace (cycle.ts), redrawn each frame; stopped, each goes
  // back where it stood.
  useEffect(() => {
    const current = view.current
    const tail = opening(chosen)
    if (!current || !loaded || !moving || !tail) return
    const shown = loaded
    const start = performance.now()
    let frame = 0
    const step = (now: number) => {
      hang_pose(shown, tail.points, 'open', (1 - Math.cos((2 * Math.PI * (now - start)) / 4000)) / 2)
      current.draw()
      frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => {
      cancelAnimationFrame(frame)
      hang_pose(shown, tail.points, 'open', 0)
      current.draw()
    }
  }, [moving, loaded, chosen])

  useEffect(() => {
    const current = view.current
    if (!current || !loaded || !moving || chosen !== MOTION.file) return
    return run(loaded, MOTION.joints, MOTION.motion(), current.draw, (posed) => bays(loaded, posed))
  }, [moving, loaded, chosen])

  // The same for a ship or another aircraft, by its points file
  useEffect(() => {
    const current = view.current
    const parts = vessel(chosen) ?? flying(chosen)
    if (!current || !loaded || !moving || !parts) return
    let stop = () => {}
    let left = false
    parts().then(
      ({ joints, motion }) => {
        if (!left) stop = run(loaded, joints, motion, current.draw)
      },
      (error) => {
        if (!left) setStatus(`Could not load its moving parts: ${(error as Error)?.message || error}`)
      }
    )
    return () => {
      left = true
      stop()
    }
  }, [moving, loaded, chosen])

  // The cockpit's controls worked as the pilot works them (claude/plans/air-fa18c.md,
  // decision 6): a ring round the control whose grip holds the pointer, a left
  // click down, aft or anticlockwise and a right click the other way (a
  // two-position control flips on either), the wheel turning the knob under the
  // pointer, a momentary control held while the button is; and its legends,
  // laid by the engine as vector text.
  useEffect(() => {
    const current = view.current
    const host = mount.current
    if (!current || !host || !loaded || chosen !== PIT.file) return
    const ink = new THREE.MeshStandardMaterial({ color: 0xe6e6e0, roughness: 0.8 })
    const pit = fit(loaded, PIT.points, () => ink)
    const overlay = document.createElement('canvas')
    overlay.style.cssText = 'position:absolute;inset:0;pointer-events:none'
    host.appendChild(overlay)
    const context = overlay.getContext('2d')!
    const element = current.renderer.domElement
    let pointer: [number, number] | null = null
    let under: Ring | null = null
    let pressed: [number, number] | null = null
    const look = () => {
      const box = element.getBoundingClientRect()
      under = pointer ? point(pit, current.camera, box.width, box.height, pointer[0] - box.left, pointer[1] - box.top) : null
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      overlay.width = Math.round(box.width * dpr)
      overlay.height = Math.round(box.height * dpr)
      context.setTransform(dpr, 0, 0, dpr, 0, 0)
      context.clearRect(0, 0, box.width, box.height)
      if (!under) return
      context.shadowColor = 'rgba(0,0,0,0.85)'
      context.shadowBlur = 3
      context.strokeStyle = '#ffffff'
      context.lineWidth = 1.5
      context.beginPath()
      context.arc(under.x, under.y, Math.max(under.radius, 6), 0, Math.PI * 2)
      context.stroke()
    }
    const redraw = () => {
      current.draw()
      look()
    }
    const move = (e: PointerEvent) => {
      pointer = [e.clientX, e.clientY]
      look()
    }
    const leave = () => {
      pointer = null
      look()
    }
    const down = (e: PointerEvent) => {
      pressed = [e.clientX, e.clientY]
      if (under && PIT.points.joints[under.name]?.momentary && e.button !== 1 && press(pit, under, 1)) redraw()
    }
    const up = (e: PointerEvent) => {
      const was = pressed
      pressed = null
      if (release(pit)) return redraw()
      if (!was || Math.hypot(e.clientX - was[0], e.clientY - was[1]) > 4) return // a drag turns the view
      if (press(pit, under, e.button === 2 ? 1 : e.button === 0 ? -1 : 0)) redraw()
    }
    const roll = (e: WheelEvent) => {
      if (!wheel(pit, under, -Math.sign(e.deltaY))) return // the wheel away from the pilot turns a knob clockwise
      e.preventDefault()
      e.stopImmediatePropagation() // the knob turns; the view does not zoom
      redraw()
    }
    const menu = (e: Event) => e.preventDefault()
    element.addEventListener('pointermove', move)
    element.addEventListener('pointerleave', leave)
    element.addEventListener('pointerdown', down)
    element.addEventListener('pointerup', up)
    element.addEventListener('wheel', roll, { capture: true, passive: false })
    element.addEventListener('contextmenu', menu)
    current.controls.addEventListener('change', look)
    current.draw()
    return () => {
      element.removeEventListener('pointermove', move)
      element.removeEventListener('pointerleave', leave)
      element.removeEventListener('pointerdown', down)
      element.removeEventListener('pointerup', up)
      element.removeEventListener('wheel', roll, { capture: true })
      element.removeEventListener('contextmenu', menu)
      current.controls.removeEventListener('change', look)
      overlay.remove()
      for (const mesh of pit.legends.values()) {
        mesh.removeFromParent()
        mesh.geometry.dispose()
      }
      ink.dispose()
      pose(pit.posed, () => 0)
      current.draw()
    }
  }, [loaded, chosen])

  // The F/A-18C wears the loadout asked for, its rounds our own missiles and
  // bombs hung as the flight hangs them.
  useEffect(() => {
    const current = view.current
    if (!current || !loaded || (chosen !== 'fa18c.glb' && chosen !== 'fa18c-far.glb')) return
    const jet = loaded
    let wanted = true
    // the distant stage wears the rounds' distant stage, the jet our own missiles and the bombs built
    const bombs = (Object.keys(built) as Kind[]).filter((kind) => present(built[kind]!.url))
    const sources =
      chosen === 'fa18c-far.glb'
        ? [model(rounds_far_url, current.renderer)]
        : [model(aim9m_model_url, current.renderer), model(amraam_model_url, current.renderer), ...bombs.map((kind) => model(built[kind]!.url, current.renderer))]
    Promise.all(sources).then(
      (loads) => {
        if (!wanted || current.shown !== jet) return
        const missiles: Partial<Record<Kind, THREE.Object3D>> =
          chosen === 'fa18c-far.glb' ? held(loads[0]) : { aim9m: loads[0].scene, aim120c: loads[1].scene, ...Object.fromEntries(bombs.map((kind, i) => [kind, loads[2 + i].scene])) }
        outfit(jet, LOADOUTS[worn].stores, missiles, FITTINGS, true)
        current.draw()
        setCount(polygons(jet))
      },
      (error) => {
        if (wanted) setStatus(`Could not load the missiles: ${(error as Error)?.message || error}`)
      }
    )
    return () => {
      wanted = false
    }
  }, [worn, loaded, chosen])

  return (
    <div className='fixed inset-0' style={{ background: BACKGROUND }}>
      <div ref={mount} className='absolute inset-0' />
      {/* Top right: the shell's menu sits over the top-left corner. */}
      <div className='absolute end-4 top-4 flex flex-col items-end gap-1'>
        <Select value={chosen} onValueChange={onFile}>
          <SelectTrigger className='bg-background w-56'>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {models.map((m) => (
              <SelectItem key={m.name} value={m.name}>
                {m.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {(chosen === MOTION.file || opening(chosen) || vessel(chosen) || flying(chosen)) && loaded && (
          <Button variant='outline' size='sm' onClick={() => setMoving((m) => !m)}>
            {/* jsx-text-ok: developer page, English only by decision */}
            Motion: {moving ? 'on' : 'off'}
          </Button>
        )}
        {chosen in FORDS && count !== null && (
          <Button variant='outline' size='sm' onClick={() => setRaised((up) => !up)}>
            {/* jsx-text-ok: developer page, English only by decision */}
            {raised ? 'Lower JBDs' : 'Raise JBDs'}
          </Button>
        )}
        {chosen in FORDS && count !== null && (
          <Button
            variant='outline'
            size='sm'
            onClick={() =>
              setLighting(
                (l) => LIGHTINGS[(LIGHTINGS.indexOf(l) + 1) % LIGHTINGS.length]
              )
            }
          >
            {/* jsx-text-ok: developer page, English only by decision */}
            Lights: {lighting === 'waveoff' ? 'wave-off' : lighting}
          </Button>
        )}
        {(chosen === 'fa18c.glb' || chosen === 'fa18c-far.glb') && loaded && (
          <Button variant='outline' size='sm' onClick={() => setWorn((i) => (i + 1) % LOADOUTS.length)}>
            {/* jsx-text-ok: developer page, English only by decision */}
            Stores: {LOADOUTS[worn].name}
          </Button>
        )}
        {count !== null && (
          <div className='font-mono text-sm text-black'>
            {/* jsx-text-ok: developer page, English only by decision */}
            {formatNumber(count)} polygons
          </div>
        )}
      </div>
      {status && (
        <div className='pointer-events-none absolute inset-0 z-10 flex items-center justify-center p-6'>
          <div role='status' className='bg-background text-foreground flex items-center gap-4 rounded-lg border px-8 py-6 text-2xl font-medium shadow-lg'>
            {status === LOADING && <Loader2 className='size-8 animate-spin' />}
            {status}
          </div>
        </div>
      )}
    </div>
  )
}
