// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the model viewer's view turns about. The orbit controls turn it about
// their target, which zooming to the cursor leaves as deep as it was: zoomed
// onto the tail of a long store, the view swung about a point metres behind
// it. Here it turns about the part zoomed in on, the part in the middle of the
// screen once the view is moved sideways, and the model's own middle while the
// whole of it is in view.

import * as THREE from 'three'
import type { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'

export interface Turning {
  // about has the view turn about the middle of a model just framed, whenever
  // the whole of it is on the screen.
  about: (model: THREE.Object3D, middle: THREE.Vector3) => void
  dispose: () => void
}

const STILL = 1e-6 // a move smaller than this share of the target's distance is rounding

const clear = (m?: THREE.Material) => !!m && !!(m.userData.glass || m.userData.pane)

// part is the point of a model seen from a place along a direction: on what
// stands behind the glass where it looks through some, and where it passes
// the model by, on the vertex nearest to it. Null with nothing ahead.
export function part(model: THREE.Object3D, from: THREE.Vector3, along: THREE.Vector3): THREE.Vector3 | null {
  const meshes: THREE.Mesh[] = []
  model.traverseVisible((o) => {
    if ((o as THREE.Mesh).isMesh) meshes.push(o as THREE.Mesh)
  })
  const hits = new THREE.Raycaster(from, along).intersectObjects(meshes, false)
  const solid = hits.find(({ object, face }) => {
    const { material } = object as THREE.Mesh
    return !clear(Array.isArray(material) ? material[face?.materialIndex ?? 0] : material)
  })
  if (hits.length) return (solid ?? hits[0]).point
  let best = Infinity // the tangent of the angle off the direction
  let nearest: THREE.Vector3 | null = null
  const vertex = new THREE.Vector3()
  const sphere = new THREE.Sphere()
  const off = new THREE.Vector3()
  for (const mesh of meshes) {
    const total = mesh.geometry.attributes.position?.count ?? 0
    if (!total) continue
    if (!(mesh as THREE.SkinnedMesh).isSkinnedMesh) {
      if (!mesh.geometry.boundingSphere) mesh.geometry.computeBoundingSphere()
      sphere.copy(mesh.geometry.boundingSphere!).applyMatrix4(mesh.matrixWorld)
      off.copy(sphere.center).sub(from)
      const deep = off.dot(along)
      const aside = off.addScaledVector(along, -deep).length()
      if (deep + sphere.radius <= 0 || (aside - sphere.radius) / (deep + sphere.radius) >= best) continue // none of it can be nearer
    }
    for (let i = 0; i < total; i++) {
      mesh.getVertexPosition(i, vertex).applyMatrix4(mesh.matrixWorld)
      off.copy(vertex).sub(from)
      const deep = off.dot(along)
      if (deep <= 0) continue
      const angle = off.addScaledVector(along, -deep).length() / deep
      if (angle >= best) continue
      best = angle
      nearest = (nearest ?? new THREE.Vector3()).copy(vertex)
    }
  }
  return nearest
}

// whole is whether everything a model shows is on the screen.
export function whole(model: THREE.Object3D, camera: THREE.PerspectiveCamera): boolean {
  camera.updateMatrixWorld()
  const view = new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse)
  const sides = new THREE.Frustum().setFromProjectionMatrix(view).planes.slice(0, 4) // the last two are how near and how far it is drawn
  const inside = (p: THREE.Vector3) => Math.min(...sides.map((side) => side.distanceToPoint(p)))
  const vertex = new THREE.Vector3()
  const sphere = new THREE.Sphere()
  const shown = (mesh: THREE.Mesh) => {
    const total = mesh.geometry.attributes.position?.count ?? 0
    if (!total) return true
    if (!(mesh as THREE.SkinnedMesh).isSkinnedMesh) {
      if (!mesh.geometry.boundingSphere) mesh.geometry.computeBoundingSphere()
      sphere.copy(mesh.geometry.boundingSphere!).applyMatrix4(mesh.matrixWorld)
      const depth = inside(sphere.center)
      if (depth >= sphere.radius) return true
      if (depth < -sphere.radius) return false
    }
    for (let i = 0; i < total; i++) if (inside(mesh.getVertexPosition(i, vertex).applyMatrix4(mesh.matrixWorld)) < 0) return false
    return true
  }
  let all = true
  model.traverseVisible((o) => {
    if (all && (o as THREE.Mesh).isMesh) all = shown(o as THREE.Mesh)
  })
  return all
}

// turning watches the controls' changes. Make it before anything that draws on
// one, which is then given the corrected view.
export function turning(camera: THREE.PerspectiveCamera, controls: OrbitControls): Turning {
  const pivot = new THREE.Vector3()
  const middle = new THREE.Vector3()
  let model: THREE.Object3D | null = null
  let towards: THREE.Vector3 | null = null // where the part to turn about lies from the camera, until a press asks for it
  const before = { position: new THREE.Vector3(), target: new THREE.Vector3(), quaternion: new THREE.Quaternion() }
  const keep = () => {
    before.position.copy(camera.position)
    before.target.copy(controls.target)
    before.quaternion.copy(camera.quaternion)
  }
  const ahead = () => new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion)

  const change = () => {
    const turn = camera.quaternion.clone().multiply(before.quaternion.clone().invert())
    const was = before.position.distanceTo(before.target)
    const closer = was - camera.position.distanceTo(controls.target)
    // what moved the camera besides the turn about the target
    const moved = before.position.clone().sub(before.target).applyQuaternion(turn).add(before.target).sub(camera.position).negate()
    if (Math.abs(closer) > was * STILL) {
      // zoomed: along the line under the cursor, which stays under it
      const line = moved.multiplyScalar(Math.sign(closer)).normalize()
      const up = Math.tan((camera.fov * Math.PI) / 360)
      const corner = Math.atan(Math.hypot(up, up * camera.aspect))
      towards = line.lengthSq() > 0 && line.angleTo(ahead()) <= corner ? line : ahead()
    } else if (moved.length() > was * STILL) towards = ahead() // moved sideways
    // the same turn about the pivot in place of the target
    const arm = pivot.clone().sub(before.target)
    const shift = arm.clone().sub(arm.clone().applyQuaternion(turn))
    camera.position.add(shift)
    controls.target.add(shift)
    keep()
  }

  // The part is looked for as a drag begins, not at each step of the wheel: a
  // ship has millions of polygons to look through.
  const press = () => {
    if (!model || !towards) return
    pivot.copy((whole(model, camera) ? null : part(model, camera.position, towards)) ?? middle)
    towards = null
  }

  controls.addEventListener('change', change)
  const element = controls.domElement as HTMLElement
  element.addEventListener('pointerdown', press)
  return {
    about: (shown, centre) => {
      model = shown
      middle.copy(centre)
      pivot.copy(centre)
      towards = null
      keep()
    },
    dispose: () => {
      controls.removeEventListener('change', change)
      element.removeEventListener('pointerdown', press)
    },
  }
}
