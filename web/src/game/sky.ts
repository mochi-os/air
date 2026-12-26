// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The real sky: catalogue stars placed for an observer at a latitude and
// longitude on a given date, and the sun and moon of the game's moments over
// any frame. World axes follow the engine: +x east, +y up, -z north.

import { between, point, tangent, vector, type Frame, type Vec } from './earth'
import { OBSERVER, type Moment } from './moon'

const DEGREE = Math.PI / 180

// The moments' sun and moon over a frame. moon.ts holds them as the chart's
// observer saw them at the game's two moments, in the level frame there. At
// that one instant the sun lies the same way from everywhere on the earth, and
// the moon, 384,000 km off, up to a degree another way from across the earth,
// so a frame far from the chart sees them where they really stood.
const observed = tangent(OBSERVER.latitude * DEGREE, OBSERVER.longitude * DEGREE)
const LUNAR = 1737400 // the moon's mean radius, m

// seen carries a direction on the moment's sky, as the observer saw it, into a
// frame: the sun's, or an axis of the moon's image.
export function seen(v: readonly [number, number, number], frame: Frame): Vec {
  return vector(between(observed, frame), { x: v[0], y: v[1], z: v[2] })
}

// moon is the direction to the moon's centre from a frame's anchor at a
// moment, with the parallax of the place.
export function moon(m: Moment, frame: Frame): Vec {
  const distance = LUNAR / Math.sin(m.radius)
  const at = point(between(observed, frame), { x: m.direction[0] * distance, y: m.direction[1] * distance, z: m.direction[2] * distance })
  const length = Math.hypot(at.x, at.y, at.z)
  return { x: at.x / length, y: at.y / length, z: at.z / length }
}

export interface Star {
  ascension: number // right ascension, radians (J2000)
  declination: number // radians (J2000)
  magnitude: number // visual
  colour: number // B-V index
}

// Decode the packed catalogue (tools/stars.py): 6 bytes a star, little-endian.
export function decode(data: string, count: number): Star[] {
  const binary = atob(data)
  if (binary.length !== count * 6) throw new Error(`star catalogue is ${binary.length} bytes, expected ${count * 6}`)
  const view = new DataView(new Uint8Array([...binary].map((c) => c.charCodeAt(0))).buffer)
  const stars: Star[] = []
  for (let i = 0; i < count; i++) {
    const o = i * 6
    stars.push({
      ascension: (view.getUint16(o, true) / 65536) * 2 * Math.PI,
      declination: (view.getInt16(o + 2, true) / 32767) * (Math.PI / 2),
      magnitude: view.getUint8(o + 4) / 20 - 2,
      colour: view.getInt8(o + 5) / 50,
    })
  }
  return stars
}

// Greenwich mean sidereal time, radians, for an instant (IAU 1982, to well under a second of time).
export function sidereal(date: Date): number {
  const days = date.getTime() / 86400000 + 2440587.5 - 2451545.0
  const centuries = days / 36525
  const degrees = 280.46061837 + 360.98564736629 * days + 0.000387933 * centuries * centuries
  return ((((degrees % 360) + 360) % 360) * DEGREE)
}

// A J2000 place turned to the equator and equinox of a date (IAU 1976 precession, Lieske 1977), where the sidereal
// clock and a moon or sun of that date stand: the earth's axis carries the stars 50 arcseconds a year against them,
// the moon's own radius in nineteen years, so without it the moon would hide the wrong stars.
export function precess(star: Star, date: Date): Star {
  const t = (date.getTime() / 86400000 + 2440587.5 - 2451545.0) / 36525, second = DEGREE / 3600
  const zeta = (2306.2181 * t + 0.30188 * t * t + 0.017998 * t * t * t) * second
  const z = (2306.2181 * t + 1.09468 * t * t + 0.018203 * t * t * t) * second
  const theta = (2004.3109 * t - 0.42665 * t * t - 0.041833 * t * t * t) * second
  const a = star.ascension + zeta, d = star.declination
  const x = Math.cos(theta) * Math.cos(d) * Math.cos(a) - Math.sin(theta) * Math.sin(d)
  const y = Math.cos(d) * Math.sin(a)
  const height = Math.sin(theta) * Math.cos(d) * Math.cos(a) + Math.cos(theta) * Math.sin(d)
  return { ...star, ascension: (((Math.atan2(y, x) + z) % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI), declination: Math.atan2(height, Math.hypot(x, y)) }
}

// A star's direction in the world for an observer at `latitude` (degrees) under local sidereal time `local` (radians).
export function direction(star: Star, latitude: number, local: number): [number, number, number] {
  const phi = latitude * DEGREE, hour = local - star.ascension, dec = star.declination
  const east = -Math.cos(dec) * Math.sin(hour)
  const north = Math.cos(phi) * Math.sin(dec) - Math.sin(phi) * Math.cos(dec) * Math.cos(hour)
  const up = Math.sin(phi) * Math.sin(dec) + Math.cos(phi) * Math.cos(dec) * Math.cos(hour)
  return [east, up, -north]
}

const SIRIUS = -1.46 // the brightest star's magnitude

// Brightness 0..1 and screen size in pixels at a 1080-line buffer, from magnitude. Flux is compressed
// so a 5th-magnitude star stays a visible point while Sirius, 250x brighter, is the brightest rather than a
// flare: by the power 0.3, which puts the faint stars at about a quarter of white and nothing new at white,
// where a clipped core would read as a larger star. The size keeps the power 0.45 it was set by, so a star
// is brighter, not bigger. The size is the sprite's full width: its Gaussian core is about 0.6 of it, so the
// 3.5 px floor keeps every star's core two pixels wide - a point narrower than a pixel lands between pixel
// centres and flickers on and off as the view moves, which is the twinkle.
// A planet that outshines Sirius goes on past 1 by the same power: a screen has nothing past white, so the
// engine spreads that over a wider point, and Venus and Jupiter stand out while every star keeps its size.
export function light(magnitude: number): { brightness: number; size: number } {
  const flux = Math.min(Math.max(Math.pow(10, -0.4 * (magnitude - 6.0)), 1), 400) / 400
  const beyond = Math.max(Math.pow(10, -0.4 * (magnitude - SIRIUS)), 1)
  return { brightness: Math.pow(flux * beyond, 0.3), size: 3.5 + 3.5 * Math.pow(flux, 0.45) }
}

// Linear-ish display tint from B-V: hot blue-white through sun-white to cool orange, kept pale as the
// eye sees starlight.
export function tint(colour: number): [number, number, number] {
  const t = Math.min(Math.max((colour + 0.3) / 2.0, 0), 1)
  const blue: [number, number, number] = [0.78, 0.86, 1.0], white: [number, number, number] = [1.0, 0.97, 0.92], orange: [number, number, number] = [1.0, 0.78, 0.55]
  const [a, b, s] = t < 0.45 ? [blue, white, t / 0.45] : [white, orange, (t - 0.45) / 0.55]
  return [a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s, a[2] + (b[2] - a[2]) * s]
}

export type Planet = 'mercury' | 'venus' | 'mars' | 'jupiter' | 'saturn'

// The planets' orbits by JPL's approximate elements for 1800-2050 (Standish, "Keplerian Elements for
// Approximate Positions of the Major Planets"): the J2000 values and their rates per Julian century of
// a (au), e, I, L, the longitude of perihelion and the longitude of the node (degrees).
const ORBITS: Record<'earth' | Planet, [number[], number[]]> = {
  mercury: [
    [0.38709927, 0.20563593, 7.00497902, 252.2503235, 77.45779628, 48.33076593],
    [0.00000037, 0.00001906, -0.00594749, 149472.67411175, 0.16047689, -0.12534081],
  ],
  venus: [
    [0.72333566, 0.00677672, 3.39467605, 181.9790995, 131.60246718, 76.67984255],
    [0.0000039, -0.00004107, -0.0007889, 58517.81538729, 0.00268329, -0.27769418],
  ],
  earth: [
    [1.00000261, 0.01671123, -0.00001531, 100.46457166, 102.93768193, 0.0],
    [0.00000562, -0.00004392, -0.01294668, 35999.37244981, 0.32327364, 0.0],
  ], // the Earth-Moon barycentre: the Earth to within the moon's 4,700 km
  mars: [
    [1.52371034, 0.0933941, 1.84969142, -4.55343205, -23.94362959, 49.55953891],
    [0.00001847, 0.00007882, -0.00813131, 19140.30268499, 0.44441088, -0.29257343],
  ],
  jupiter: [
    [5.202887, 0.04838624, 1.30439695, 34.39644051, 14.72847983, 100.47390909],
    [-0.00011607, -0.00013253, -0.00183714, 3034.74612775, 0.21252668, 0.20469106],
  ],
  saturn: [
    [9.53667594, 0.05386179, 2.48599187, 49.95424423, 92.59887831, 113.66242448],
    [-0.0012506, -0.00050991, 0.00193609, 1222.49362201, -0.41897216, -0.28867794],
  ],
}

// Jupiter and Saturn pull each other up to a quarter of a degree along their orbits, the moon's own radius, which
// the elements leave out: a constant, then for each pair of multiples of the two mean longitudes the sine's and the
// cosine's size, degrees of heliocentric longitude, fitted to JPL Horizons over 1850-2060. With them every planet
// stands within 3 arcminutes of Horizons' place over 1990-2049, and all but Mars within 1.2.
const PULLS: Partial<Record<Planet, [number, [number, number, number, number][]]>> = {
  jupiter: [-0.0902, [
    [2, -5, -0.083, -0.0914], [2, -2, 0.055, -0.0019], [1, -2, 0.0387, -0.0075], [2, -3, 0.0137, -0.0185], [1, -1, -0.0219, 0.0008],
    [3, -3, 0.0049, -0.0012], [1, -3, -0.0044, 0.0013], [3, -4, -0.0026, 0.0038], [3, -5, -0.0031, 0.0017],
  ]],
  saturn: [0.2295, [
    [2, -5, 0.2247, 0.2143], [0, 1, 0.0488, -0.1618], [1, -2, -0.1188, 0.0251], [2, -4, -0.0299, -0.0892], [2, -6, -0.0623, -0.05],
    [1, -3, 0.0096, -0.0088], [2, -2, -0.0093, 0.0001], [2, -3, 0.0065, -0.0063], [1, -1, 0.0033, 0.0075],
  ]],
}

// A body's heliocentric place, au, in J2000 equatorial axes, Julian centuries from J2000.
function heliocentric(name: 'earth' | Planet, centuries: number): [number, number, number] {
  const orbit = ORBITS[name], mean_longitude = (of: Planet) => (ORBITS[of][0][3] + ORBITS[of][1][3] * centuries) * DEGREE
  const [a, e, inclination, longitude, perihelion, node] = orbit[0].map((value, i) => value + orbit[1][i] * centuries)
  const mean = (((((longitude - perihelion + 180) % 360) + 360) % 360) - 180) * DEGREE
  let eccentric = mean + e * Math.sin(mean)
  for (let i = 0; i < 8; i++) eccentric -= (eccentric - e * Math.sin(eccentric) - mean) / (1 - e * Math.cos(eccentric))
  const x = a * (Math.cos(eccentric) - e), y = a * Math.sqrt(1 - e * e) * Math.sin(eccentric)
  const w = (perihelion - node) * DEGREE, n = node * DEGREE, i = inclination * DEGREE
  const cw = Math.cos(w), sw = Math.sin(w), cn = Math.cos(n), sn = Math.sin(n), ci = Math.cos(i), si = Math.sin(i)
  const ax = (cw * cn - sw * sn * ci) * x + (-sw * cn - cw * sn * ci) * y
  const ay = (cw * sn + sw * cn * ci) * x + (-sw * sn + cw * cn * ci) * y
  const ez = sw * si * x + cw * si * y
  const pull = name === 'earth' ? undefined : PULLS[name]
  let turn = 0
  if (pull) {
    const jupiter = mean_longitude('jupiter'), saturn = mean_longitude('saturn')
    turn = pull[1].reduce((sum, [j, s, sine, cosine]) => sum + sine * Math.sin(j * jupiter + s * saturn) + cosine * Math.cos(j * jupiter + s * saturn), pull[0]) * DEGREE
  }
  const ex = Math.cos(turn) * ax - Math.sin(turn) * ay, ey = Math.sin(turn) * ax + Math.cos(turn) * ay
  const tilt = 23.43928 * DEGREE   // the ecliptic's obliquity at J2000
  return [ex, Math.cos(tilt) * ey - Math.sin(tilt) * ez, Math.sin(tilt) * ey + Math.cos(tilt) * ez]
}

// Each planet's visual magnitude at one au from the sun and the eye, by its phase angle (degrees), Mallama & Hilton
// 2018, and its B-V colour (Allen's Astrophysical Quantities). Saturn's rings add to it by the tilt they show the
// sun and the eye (the sine of it, nothing while the sun lights the face turned away).
const SHINE: Record<Planet, { colour: number; magnitude: (phase: number, tilt: number) => number }> = {
  mercury: { colour: 0.93, magnitude: (p) => -0.613 + p * (6.328e-2 + p * (-1.6336e-3 + p * (3.3644e-5 + p * (-3.4265e-7 + p * (1.6893e-9 - p * 3.0334e-12))))) },
  venus: { colour: 0.82, magnitude: (p) => p < 163.7 ? -4.384 + p * (-1.044e-3 + p * (3.687e-4 + p * (-2.814e-6 + p * 8.938e-9))) : 236.05828 + p * (-2.81914 + p * 8.39034e-3) },
  mars: { colour: 1.36, magnitude: (p) => -1.601 + p * (0.02267 - p * 0.0001302) },
  jupiter: { colour: 0.83, magnitude: (p) => -9.395 + p * (-3.7e-4 + p * 6.16e-4) },
  saturn: { colour: 1.04, magnitude: (p, tilt) => -8.914 - 1.825 * tilt + 0.026 * p - 0.378 * tilt * Math.exp(-2.25 * p) },
}
export const PLANETS = Object.keys(SHINE) as Planet[] // the five the eye sees
const RING_POLE = [Math.cos(83.537 * DEGREE) * Math.cos(40.589 * DEGREE), Math.cos(83.537 * DEGREE) * Math.sin(40.589 * DEGREE), Math.sin(83.537 * DEGREE)]
const LIGHT_AU = 0.0057755183 / 36525 // the light's travel over one au, Julian centuries

// A planet as the sky shows it at an instant: its geocentric J2000 place, so the stars' own direction()
// stands it in the local sky, its visual magnitude and its colour. It is seen where it was when its light
// left it. The observer's place on the Earth moves it by under half an arcminute, and is left out.
export function planet(name: Planet, date: Date): Star {
  const centuries = (date.getTime() / 86400000 + 2440587.5 - 2451545.0) / 36525, earth = heliocentric('earth', centuries)
  let body = earth, seen = earth, distance = 0
  for (let i = 0; i < 3; i++) {
    body = heliocentric(name, centuries - distance * LIGHT_AU)
    seen = [body[0] - earth[0], body[1] - earth[1], body[2] - earth[2]]
    distance = Math.hypot(...seen)
  }
  const sun = Math.hypot(...body), home = Math.hypot(...earth)
  const phase = Math.acos((sun * sun + distance * distance - home * home) / (2 * sun * distance)) / DEGREE
  const pole = (v: number[]) => v[0] * RING_POLE[0] + v[1] * RING_POLE[1] + v[2] * RING_POLE[2]
  const tilt = Math.sqrt(Math.max((pole(seen) / distance) * (pole(body) / sun), 0))
  return {
    ascension: (Math.atan2(seen[1], seen[0]) + 2 * Math.PI) % (2 * Math.PI),
    declination: Math.asin(seen[2] / distance),
    magnitude: SHINE[name].magnitude(phase, tilt) + 5 * Math.log10(sun * distance),
    colour: SHINE[name].colour,
  }
}
