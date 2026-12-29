// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
//
// How the setup pages' picture of an aircraft turns under a drag, and where its
// camera stands so that the whole aircraft shows from every side. The nose is
// along +x and the right wing along +z.
import * as THREE from 'three'

// View is the direction an aircraft is pictured from: degrees round from its
// tail towards its right side, and degrees above level.
export interface View {
  azimuth: number
  elevation: number
}

// turned is a view after a drag of so many pixels across and down a box of a
// width. What is nearest follows the pointer, once round for the box's width, and
// it tilts at the same rate as far as STEEPEST: the box is low and the aircraft
// one size in it from every side, so the further it could tilt the smaller it
// would be from all of them.
const STEEPEST = 30
export function turned({ azimuth, elevation }: View, across: number, down: number, width: number): View {
  const rate = 360 / width
  return { azimuth: azimuth - across * rate, elevation: THREE.MathUtils.clamp(elevation + down * rate, -STEEPEST, STEEPEST) }
}

// outline is those of a shape's points (x, y and z in turn) that its silhouette
// can reach from any side: the furthest out in each of many directions spread
// evenly over a sphere. A camera that sees them all sees the whole shape, for the
// cost of a few hundred points.
const DIRECTIONS = 200
export function outline(points: ArrayLike<number>): THREE.Vector3[] {
  const reached = new Set<number>()
  for (let k = 0; k < DIRECTIONS; k++) {
    const y = 1 - (2 * k + 1) / DIRECTIONS
    const level = Math.sqrt(1 - y * y)
    const round = k * Math.PI * (3 - Math.sqrt(5)) // the golden angle
    const x = level * Math.cos(round)
    const z = level * Math.sin(round)
    let most = -Infinity
    let furthest = -1
    for (let i = 0; i + 2 < points.length; i += 3) {
      const out = points[i] * x + points[i + 1] * y + points[i + 2] * z
      if (out > most) {
        most = out
        furthest = i
      }
    }
    if (furthest >= 0) reached.add(furthest)
  }
  return [...reached].map((i) => new THREE.Vector3(points[i], points[i + 1], points[i + 2]))
}

// Pivot is how a camera turns about a shape: the shape's middle, and how far off.
export interface Pivot {
  centre: THREE.Vector3
  distance: number
}

// axes are the ways a view has towards the camera, to its right and up.
function axes({ azimuth, elevation }: View): [THREE.Vector3, THREE.Vector3, THREE.Vector3] {
  const [round, above] = [azimuth, elevation].map(THREE.MathUtils.degToRad)
  const toward = new THREE.Vector3(-Math.cos(above) * Math.cos(round), Math.sin(above), Math.cos(above) * Math.sin(round))
  const right = new THREE.Vector3(Math.sin(round), 0, Math.cos(round))
  return [toward, right, new THREE.Vector3().crossVectors(toward, right)]
}

// pivot is as near as a camera can turn about an outline and show all of it, with a
// little room round it, from every side a drag reaches: one distance for them all,
// so that the shape keeps its size as it turns and tilts.
const FILL = 0.93
const STEP = 10 // degrees between the sides tried
export function pivot(camera: THREE.PerspectiveCamera, points: THREE.Vector3[]): Pivot {
  const centre = new THREE.Box3().setFromPoints(points).getCenter(new THREE.Vector3())
  const reaches = points.map((point) => point.clone().sub(centre))
  const vertical = FILL * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2))
  let distance = 0
  for (let azimuth = 0; azimuth < 360; azimuth += STEP)
    for (let elevation = -STEEPEST; elevation <= STEEPEST; elevation += STEP) {
      const [toward, right, up] = axes({ azimuth, elevation })
      // a point shows where it lies no further aside than the picture's slope
      // times its distance in front of the camera
      for (const reach of reaches) distance = Math.max(distance, reach.dot(toward) + Math.max(Math.abs(reach.dot(right)) / camera.aspect, Math.abs(reach.dot(up))) / vertical)
    }
  return { centre, distance }
}

// aim puts a camera on a view's side of what it turns about, looking at its middle.
export function aim(camera: THREE.PerspectiveCamera, { centre, distance }: Pivot, view: View) {
  camera.position.copy(centre).addScaledVector(axes(view)[0], distance)
  camera.lookAt(centre)
}
