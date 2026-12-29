// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The bending of light by the air. Air thins with height, so a ray bends down
// toward the earth: far things stand a little higher than they are, the sea's
// horizon lies further off (230 nm from 40,000 ft, where a straight line has
// 213) and higher, and the sun and the moon are lifted by about their own
// width as they set, their lower edge the more, which flattens them.
//
// The formulas are fitted to rays traced through the standard atmosphere
// (bending.test.ts traces them again), whose index at sea level is 1.000277
// in visible light. Everything is drawn where it is and only its place on the
// screen moved (LIFTED), so what it is lit by and lost in is untouched.
import type { Vec } from './earth'

const EARTH = 6371000 // m
// A ray's curve as a share of the earth's own. Over a path it is that of the air SAMPLE of the rise along it,
// over a sea that has risen between the two by SAG of its fall at that distance.
const LIFT = { share: 0.17, height: 12640, sample: 0.344, sag: 0.185 }
// The sea's horizon is as high as a larger earth's, by the square of 1 + WIDER, and as far off as a straight line's by 1 + FURTHER:
// each a share that lessens with the eye's height.
const WIDER = { share: 0.0976, scale: 23839 }
const FURTHER = { share: 0.0977, scale: 68000 }
// The whole bending of a ray from beyond the air: its height of thinning, and the earth it curves over.
const SPACE = { index: 2.85e-4, scale: 9600, earth: 7.1e6 }

const literal = (n: number) => n.toExponential(6) // i18n-format-ok: a GLSL literal, never shown to a user

// lift is how much higher than it is a point is seen, in metres, by an eye at a height: rise is its height over the eye's level and distance how far off it is.
export const lift = (height: number, rise: number, distance: number) =>
  ((LIFT.share * distance * distance) / (2 * EARTH)) * Math.exp(-(height + LIFT.sample * rise + (LIFT.sag * distance * distance) / (2 * EARTH)) / LIFT.height)

// RAISED is lift in GLSL, of a place before the camera (viewMatrix[1] is the world's up there).
export const RAISED = (view: string) =>
  `(${literal(LIFT.share / (2 * EARTH))}*dot(${view}.xyz,${view}.xyz)*exp(-${literal(1 / LIFT.height)}*(cameraPosition.y+${literal(LIFT.sample)}*dot(${view}.xyz,viewMatrix[1].xyz)+${literal(LIFT.sag / (2 * EARTH))}*dot(${view}.xyz,${view}.xyz))))`

// LIFTED moves what has just been given its gl_Position to where it is seen, from its place before the camera. A camera
// with parallel rays, which draws a shadow or a picture, sees it where it is.
export const LIFTED = (view: string) => `if(projectionMatrix[3][3]==0.0) gl_Position+=projectionMatrix*vec4(viewMatrix[1].xyz*${RAISED(view)},0.0);`

// flattened is the share by which the earth's curve is lessened, to an eye at a height, as far as a distance over a level
// (all in metres): for what is drawn along straight rays, the clouds.
export const flattened = (height: number, level: number, distance: number) => {
  const fall = (distance * distance) / (2 * EARTH)
  return LIFT.share * Math.exp(-(height + LIFT.sample * (level - height - fall) + LIFT.sag * fall) / LIFT.height)
}

// horizon is how far off the sea's horizon is seen from a height, in metres.
export const horizon = (height: number) => Math.sqrt(2 * height * EARTH) * (1 + FURTHER.share * Math.exp(-height / FURTHER.scale))

const tail = (x: number) => 2.9111 / (1.9111 * 1.77245 * x + Math.sqrt(3.14159 * x * x + 8.4745)) // atmosphere.ts at_tail
const FULL = SPACE.index * Math.sqrt((Math.PI * SPACE.earth) / (2 * SPACE.scale))
const STEEP = Math.sqrt(SPACE.earth / (2 * SPACE.scale))

// bent is how far the ray seen at an elevation from a height has bent since it met the air, in radians. One seen below
// the level has come down to its lowest and up again.
export function bent(elevation: number, height: number): number {
  const up = FULL * Math.exp(-height / SPACE.scale) * Math.cos(elevation) * tail(Math.abs(Math.sin(elevation)) * STEEP)
  if (elevation >= 0) return up
  return 2 * FULL * Math.exp(-Math.max(height - SPACE.earth * (1 / Math.cos(elevation) - 1), 0) / SPACE.scale) - up
}

// seen is where a body beyond the air is seen from a height, both unit vectors with y up. One that has set keeps the lift it set with.
export function seen(place: Vec, height: number): Vec {
  const true_ = Math.asin(Math.min(1, Math.max(-1, place.y))), level = Math.hypot(place.x, place.z)
  if (level < 1e-9) return { x: place.x, y: place.y, z: place.z }
  const lowest = -Math.sqrt((2 * Math.max(height, 0)) / EARTH) / (1 + WIDER.share * Math.exp(-height / WIDER.scale)) // the sea's horizon
  let low = lowest, high = Math.PI / 2
  if (true_ <= lowest - bent(lowest, height)) low = high = true_ + bent(lowest, height)
  for (let i = 0; high - low > 1e-9 && i < 40; i++) {
    const middle = (low + high) / 2
    if (middle - bent(middle, height) < true_) low = middle
    else high = middle
  }
  const k = Math.cos(low) / level
  return { x: place.x * k, y: Math.sin(low), z: place.z * k }
}

// The same in GLSL, after atmosphere.ts's AIR, from the camera's height u_altitude. The air's own tables know only
// straight lines, so what is seen along a bent ray is read from them along the straight one that shows the same sea, or
// the same sky over it.
export const BENDING = `
	// at_straight: the way in the tables of what is seen along d, and how far off the sea is there, in km (0 in the sky).
	vec3 at_straight(vec3 d, out float far){
		float h=max(u_altitude,0.001), wide=1.0+${literal(WIDER.share)}*exp(-h/${literal(WIDER.scale / 1000)}), earth=${literal(EARTH / 1000)}*wide*wide;
		float seen=h*(2.0*earth+h), straight=h*(2.0*AT_GROUND+h), down=-(earth+h)*d.y, y; far=0.0;
		if(down*down<seen||down<0.0) y=d.y*mix(1.0,sqrt(straight/seen)*(earth+h)/(AT_GROUND+h),clamp(down/sqrt(seen),0.0,1.0));
		else { far=seen/(down+sqrt(down*down-seen)); float share=far*far/seen, along=far*(1.0-(1.0-sqrt(straight/seen))*share*share); far*=mix(1.0,(1.0+${literal(FURTHER.share)}*exp(-h/${literal(FURTHER.scale / 1000)}))/wide,share*share); y=-(straight+along*along)/(2.0*(AT_GROUND+h)*along); }
		return vec3(d.xz*sqrt(max(1.0-y*y,0.0)/max(1.0-d.y*d.y,1.0e-9)),y).xzy; }
	float at_bent(float y){   // how far the ray seen at the sine y of an elevation has bent since it met the air
		float level=sqrt(max(1.0-y*y,1.0e-9)), up=${literal(FULL)}*exp(-u_altitude/${literal(SPACE.scale / 1000)})*level*at_tail(abs(y)*${literal(STEEP)});
		return y>=0.0?up:2.0*${literal(FULL)}*exp(-max(u_altitude-${literal(SPACE.earth / 1000)}*(1.0/level-1.0),0.0)/${literal(SPACE.scale / 1000)})-up; }
	vec3 at_raised(vec3 d, float angle){ float level=length(d.xz); if(level<1.0e-6) return d; vec2 turn=vec2(cos(angle),sin(angle)); return vec3(d.xz*(level*turn.x-d.y*turn.y)/level,d.y*turn.x+level*turn.y).xzy; }
	vec3 at_beyond(vec3 d){ return at_raised(d,-at_bent(d.y)); }   // where in space the ray seen along d comes from
	vec3 at_seen(vec3 d){ vec3 to=d; for(int i=0;i<6;i++) to=at_raised(d,at_bent(to.y)); return to; }   // and along what it is seen, for what stands clear of the horizon`
