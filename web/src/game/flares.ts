// Mochi Air: illumination flares' light
// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The light that parachute flares (the A-10C's LUU-2s) throw on the ground, the
// sea and the jets. The scene has a few lamps to spare for them, so the flares
// nearest the eye have them, and one that gives its lamp up fades before another
// takes it.

export interface Place {
  x: number
  y: number
  z: number
}

// LAMPS is how many of the scene's lamps the flares may hold at once.
export const LAMPS = 2

// POWER is a flare's light by night, in the scene's own measure, whose moon lights
// the ground with 0.32 and whose sun with 2.4: 1.2 on the ground 300 m under it, a
// third of the moon's a kilometre off. A LUU-2's two million candles would be some
// eighty moons at 300 m, which an eye used to the moon does not see as such.
export const POWER = 108000

// FADE is how long a lamp takes to come up or go down, s.
export const FADE = 0.6

export interface Lamp<Flare> {
  flare: Flare | null // the one it stands at
  level: number // how far up it is, 0 to 1
}

export const fresh = <Flare>(): Lamp<Flare>[] => Array.from({ length: LAMPS }, () => ({ flare: null, level: 0 }))

// share gives the lamps to the flares burning nearest the eye, dt seconds on. A
// lamp whose flare is out goes dark at once with it; one whose flare is no longer
// among the nearest fades first.
export function share<Flare extends { position: Place }>(lamps: Lamp<Flare>[], burning: readonly Flare[], eye: Place, dt: number): void {
  const away = (flare: Flare) => (flare.position.x - eye.x) ** 2 + (flare.position.y - eye.y) ** 2 + (flare.position.z - eye.z) ** 2
  const nearest = [...burning].sort((a, b) => away(a) - away(b)).slice(0, lamps.length)
  for (const lamp of lamps) {
    if (lamp.flare && !burning.includes(lamp.flare)) Object.assign(lamp, { flare: null, level: 0 })
    if (lamp.flare && !nearest.includes(lamp.flare)) {
      lamp.level = Math.max(0, lamp.level - dt / FADE)
      if (lamp.level === 0) lamp.flare = null
    }
  }
  for (const lamp of lamps) {
    lamp.flare ??= nearest.find((flare) => !lamps.some((other) => other.flare === flare)) ?? null
    if (lamp.flare && nearest.includes(lamp.flare)) lamp.level = Math.min(1, lamp.level + dt / FADE)
  }
}

// hangs is the way a flare's lit end points: along its fall until its parachute
// opens, then straight down.
export function hangs(velocity: Place, open: number): Place {
  const speed = Math.hypot(velocity.x, velocity.y, velocity.z) || 1
  const to = { x: (velocity.x / speed) * (1 - open), y: (velocity.y / speed) * (1 - open) - open, z: (velocity.z / speed) * (1 - open) }
  const long = Math.hypot(to.x, to.y, to.z)
  return long > 1e-6 ? { x: to.x / long, y: to.y / long, z: to.z / long } : { x: 0, y: -1, z: 0 }
}
