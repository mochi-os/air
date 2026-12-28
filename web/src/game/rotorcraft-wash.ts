// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What a helicopter's rotor blows up from under it: dust off dry land and spray
// off the sea, in a ring that runs outward. The air it sends down turns at the
// surface and flows out in a sheet a tenth of a rotor's diameter thick, whose
// pressure is the disc's loading at one diameter from the middle and falls with
// the square of the distance (T. O'Bryan, NASA TN D-977, 1961, figures 5 and 6),
// so its speed falls with the distance itself. It is fastest 1.7 to 1.8 radii out,
// however high the rotor (P. Tanner and others, NASA Langley, 2015).
import { type Puff, SPRAY } from './fire'

// Disc is a main rotor: its radius, m; how high it stands over the airframe's
// datum, m; and the weight each square metre of it holds up, kg.
export interface Disc { radius: number; above: number; load: number }

const GRAVITY = 9.80665, DENSITY = 1.225

// hovering is the air's speed through a disc that holds its weight up, going so
// fast through the air, m/s (Glauert's momentum theory): for a flight whose own
// is not told.
export function hovering(disc: Disc, across: number): number {
  const still = (disc.load * GRAVITY) / (2 * DENSITY), square = across * across
  return Math.sqrt((Math.sqrt(square * square + 4 * still * still) - square) / 2)
}

// Outflow is the sheet a rotor lays on the surface: its speed one diameter out,
// m/s, and where its middle lies from under the rotor, m.
export interface Outflow { speed: number; x: number; z: number }

// MIXED is how many radii the wash falls before the air round it has taken half of
// its pressure. Guessed: no height measured, some three radii, slowed it much.
const MIXED = 7

// outflow is the sheet of a rotor drawing air through itself at `drawn` m/s from
// `height` metres over the surface, moving so through the air, m/s: the wash comes
// down at twice the speed it was drawn at, left behind as the rotor goes on.
export function outflow(disc: Disc, drawn: number, height: number, across: { x: number; z: number }): Outflow {
  const down = 2 * Math.max(drawn, 0), fallen = Math.max(height, 0) / (MIXED * disc.radius)
  const time = down > 1 ? Math.max(height, 0) / down : 0
  return { speed: down / Math.sqrt(1 + fallen * fallen), x: -across.x * time, z: -across.z * time }
}

// blowing is the sheet's speed `out` metres from its middle.
export function blowing(disc: Disc, speed: number, out: number): number {
  const width = 2 * disc.radius, peak = 0.875 * width
  return out < peak ? (speed * out) / peak : speed * Math.min(1, width / out)
}

// LIFTED is the air's speed over a surface that first raises something from it,
// and that raises all there is to raise, m/s. Sand and loose dirt start to go where
// the air's pressure is 1 to 3 pounds on a square foot, by the US Army's tests of
// downwash: 8.8 to 15 m/s. The water's two are guessed.
const LIFTED = { ground: [8.8, 15], water: [9, 17] } as const

export type Surface = keyof typeof LIFTED

// raised is how much of what a surface can give the air takes off it, 0 to 1.
export function raised(surface: Surface, speed: number): number {
  const [first, all] = LIFTED[surface]
  return Math.min(1, Math.max(0, (speed - first) / (all - first)))
}

// LOOK is what each surface gives: puffs a second at the most, how much higher they
// are thrown than they grow, how long they last, how wide they are and grow, and how
// solid they are, all ours by eye: many, wide and thin, so that they run together into
// a low veil.
// DUST is dry and fine, and so paler than the ground it leaves.
const DUST = [0.72, 0.64, 0.5] as const
const LOOK = {
  ground: { rate: 200, high: [0, 1], life: [2, 4], wide: [4, 8], creep: 1.6, hides: [0.16, 0.28], tint: DUST },
  water: { rate: 160, high: [0, 0.8], life: [0.9, 1.8], wide: [2.5, 5], creep: 2, hides: [0.05, 0.1], tint: SPRAY },
} as const

// STANDS is how high a puff's middle stands, of its width: it lies on the surface, and
// little of it is cut off there. SLOWS is how much of its speed through the air it loses
// each second.
const STANDS = 0.35, SLOWS = 1.5

// Raised is one puff of it for fire.ts, placed from the sheet's middle and up from the
// surface, and moving so through the air.
export type Raised = Puff & Required<Pick<Puff, 'vx' | 'vy' | 'vz' | 'creep' | 'hides'>>

// puffs is what a sheet raises in dt seconds, and hands on in `rest` the part of a
// puff that is still owed: random answers a number from 0 to 1, and share thins it
// all, for a rotor seen from far off or on a slow machine.
export function puffs(disc: Disc, surface: Surface, speed: number, dt: number, rest: number, random: () => number, share = 1): { puffs: Raised[]; rest: number } {
  const most = raised(surface, speed), look = LOOK[surface], width = 2 * disc.radius
  if (most <= 0) return { puffs: [], rest: 0 }
  const furthest = (width * speed) / LIFTED[surface][0], nearest = 0.5 * width // where it is raised from
  const owed = rest + look.rate * share * dt, count = Math.floor(owed)
  const between = ([low, high]: readonly [number, number]) => low + (high - low) * random()
  const list: Raised[] = []
  for (let i = 0; i < count; i++) {
    const out = nearest + (furthest - nearest) * random(), blown = blowing(disc, speed, out)
    if (random() > raised(surface, blown)) continue
    const at = 2 * Math.PI * random(), x = Math.cos(at), z = Math.sin(at), shade = 0.85 + 0.3 * random()
    // the sheet carries it on for a second, slowing as it spreads
    const run = Math.sqrt(out * out + 2 * blown * out) - out
    const life = between(look.life), wide = between(look.wide)
    list.push({
      x: x * out, y: STANDS * wide, z: z * out,
      vx: x * run * SLOWS, vy: (STANDS * look.creep * life + between(look.high)) * SLOWS, vz: z * run * SLOWS, drag: SLOWS, sway: 0.5,
      life, wide, creep: look.creep, hides: between(look.hides), rise: 0.2, tail: 0.8, tint: [look.tint[0] * shade, look.tint[1] * shade, look.tint[2] * shade],
    })
  }
  return { puffs: list, rest: owed - count }
}

// MOST is how many rotors' washes the sea is drawn with at once, and LEAST the speed
// under which one leaves it as it was, m/s: a light breeze.
export const MOST = 4, LEAST = 4

// running is how far the ring's patterns have run outward at a time, each a share of
// its own length: the ripples of 0.9 and 1.6 m, at the speed gravity gives them, and
// the foam's streaks over 30 and 17 m, at 5 m/s.
export function running(time: number): [number, number, number, number] {
  const share = (speed: number, length: number) => ((time * speed) / length) % 1
  const ripple = (length: number) => share(Math.sqrt((GRAVITY * length) / (2 * Math.PI)), length)
  return [ripple(0.9), ripple(1.6), share(5, 30), share(5, 17)]
}

// SEA is what a wash does to the sea's face, for the sea's own shader (ocean.ts): wash_at
// gives, for a place in the engine's frame and how far a pixel reaches there, the foam
// the wash tears off, the slopes of the ripples it drives outward, and the variance of
// those too fine to draw, which grows with the wind as Cox and Munk (1954) measured, by
// two thirds, the wind being new. u_washes holds each one's middle, its speed one
// diameter out and that diameter; u_foam is the foam's pattern (foam.ts), b its slow
// changes and a its streaks. How strong the foam and the ripples are is ours by eye.
export const SEA = `uniform vec4 u_washes[${MOST}],u_wash_run; uniform int u_wash_count;
		float wash_streak(vec2 at, vec2 span, vec2 a, vec2 b){ return textureGrad(u_foam,at,a*span,b*span).a; }
		void wash_at(vec2 place, vec2 px, vec2 py, out float foam, out float ruffled, out vec2 lean){ foam=0.0; ruffled=0.0; lean=vec2(0.0);
			for(int i=0;i<u_wash_count;i++){ vec4 w=u_washes[i]; vec2 at=place-w.xy; float far=length(at); if(far>3.0*w.w||far<0.05) continue;
				float peak=0.875*w.w, blown=w.z*(far<peak?far/peak:min(1.0,w.w/far))*(1.0-smoothstep(1.8*w.w,3.0*w.w,far)), pixel=max(length(px),length(py));
				vec2 way=at/far, side=vec2(-way.y,way.x)/(6.2831853*far), a=vec2(dot(way,px),dot(side,px)), b=vec2(dot(way,py),dot(side,py)); float turn=atan(at.y,at.x)/6.2831853;   // a, b: how far out, and round, a pixel reaches
				float slow=textureGrad(u_foam,at/38.0,px/38.0,py/38.0).b, torn=textureGrad(u_foam,at/19.0+0.4,px/19.0,py/19.0).a;
				float streaks=0.7*wash_streak(vec2(far/30.0+slow*1.5-u_wash_run.z,turn*4.0),vec2(1.0/30.0,4.0),a,b)+0.3*wash_streak(vec2(far/17.0+torn-u_wash_run.w,turn*7.0),vec2(1.0/17.0,7.0),a,b);
				float share=clamp((wash_streak(vec2(far/12.0-u_wash_run.w,turn*3.0+slow),vec2(1.0/12.0,3.0),a,b)-0.38)/0.3,0.0,1.0), most=clamp((blown-7.0)/8.0,0.0,1.0);   // most: foam comes before spray does
				foam=max(foam,max(0.98*sqrt(most)*clamp((streaks-(0.62-0.2*most))/0.22,0.0,1.0),0.25*most*clamp(1.6*torn-0.08,0.0,1.0))); ruffled+=0.00085*blown;
				lean+=way*0.0256*blown*(cos(6.2831853*(far/0.9+slow*2.5-u_wash_run.x))*share*(1.0-smoothstep(0.18,0.45,pixel))+cos(6.2831853*(far/1.6+torn*1.5-u_wash_run.y))*(1.0-share)*(1.0-smoothstep(0.32,0.8,pixel))); } }`
