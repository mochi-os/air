// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// A turning rotor as each frame catches it. Its model carries a disc in its
// blades' place, and at each point of it the share of the circle the blades
// cover there: a few hundredths, which drawn as it stands cannot be seen. The
// eye sees them pass, some twenty times a second on a main rotor, so each blade
// is drawn over the arc it turns through while the frame is gathered. Over a whole
// turn that comes to the same cover.
import { type Mesh, type MeshStandardMaterial, type Object3D, Vector3 } from 'three'

// Turning is a rotor in its disc's own axes, about the hub: how many blades it
// has, the axis they turn about, right-handed, and where the first stands before
// they have turned.
export interface Turning { blades: number; axis: readonly number[]; first: readonly number[] }

// EXPOSURE is the least time, s, a frame gathers the blades over: a faster screen
// shows them as smooth as one of 60 frames a second, and flickers no more.
export const EXPOSURE = 1 / 60
// SHUTTER is the most: a slower game shows the blades as a film camera does, whose
// shutter closes between one picture and the next. Gathered over a slow frame's whole
// length they would run together into a haze too thin to see.
export const SHUTTER = 1 / 48

// cover is how much of a point the blades cover while they turn by swept, rad:
// whole is the share of its circle they cover, and behind how far it lies behind
// the middle of the blade that has last passed it, rad. The shader below says the same.
export function cover(whole: number, behind: number, swept: number, blades: number): number {
  const period = (2 * Math.PI) / blades, half = (whole * period) / 2, arc = Math.min(swept, period)
  const back = behind - period * Math.floor(behind / period)
  const under = (from: number) => Math.max(Math.min(from + half, arc) - Math.max(from - half, 0), 0)
  return (under(back - period) + under(back) + under(back + period)) / arc // the blade about to reach it, the last past it, and the one before
}
const SHADER = `
uniform vec3 rotor_turn; // how far they have turned, how far in the frame, how far from one blade to the next
uniform vec3 rotor_first, rotor_side;
varying vec3 rotor_place;
float rotor_under( float from, float half_wide, float arc ) { return max( min( from + half_wide, arc ) - max( from - half_wide, 0.0 ), 0.0 ); }
float rotor_cover( float whole ) {
	float period = rotor_turn.z, half_wide = 0.5 * whole * period, arc = min( rotor_turn.y, period );
	float back = mod( rotor_turn.x - atan( dot( rotor_place, rotor_side ), dot( rotor_place, rotor_first ) ), period );
	return ( rotor_under( back - period, half_wide, arc ) + rotor_under( back, half_wide, arc ) + rotor_under( back + period, half_wide, arc ) ) / arc;
}`

// Disc is one drawn: turn sets how far its blades have turned, rad, and how fast
// they turn, rad/s, for a frame of dt, s. A frame that stands still keeps the last.
export interface Disc { turn: (at: number, speed: number, dt: number) => void; behind: (place: Vector3) => number; swept: () => number }

// turning readies the disc of that name under an aircraft, null where it has none. Its
// material becomes its own, marked for the engine to dispose of with the aircraft.
export function turning(aircraft: Object3D, name: string, rotor: Turning): Disc | null {
  const mesh = aircraft.getObjectByName(name) as Mesh | undefined
  if (!mesh?.isMesh || Array.isArray(mesh.material)) return null
  const axis = new Vector3().fromArray(rotor.axis).normalize(), first = new Vector3().fromArray(rotor.first)
  first.addScaledVector(axis, -first.dot(axis)).normalize()
  const side = new Vector3().crossVectors(axis, first), state = new Vector3(0, 0, (2 * Math.PI) / rotor.blades)
  const material = (mesh.material as MeshStandardMaterial).clone()
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, { rotor_turn: { value: state }, rotor_first: { value: first }, rotor_side: { value: side } })
    shader.vertexShader = shader.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 rotor_place;').replace('#include <begin_vertex>', '#include <begin_vertex>\n\trotor_place = position;')
    shader.fragmentShader = shader.fragmentShader.replace('#include <common>', `#include <common>${SHADER}`)
      .replace('#include <color_fragment>', '\tdiffuseColor.rgb *= vColor.rgb;\n\tdiffuseColor.a *= rotor_cover( vColor.a );')
  }
  material.customProgramCacheKey = () => 'rotor'
  mesh.material = material
  mesh.userData.turning = true
  return {
    turn: (at, speed, dt) => {
      state.x = at
      if (dt > 0 || !state.y) state.y = Math.max(speed * Math.min(Math.max(dt, EXPOSURE), SHUTTER), 1e-3)
    },
    behind: (place) => state.x - Math.atan2(place.dot(side), place.dot(first)),
    swept: () => state.y,
  }
}
