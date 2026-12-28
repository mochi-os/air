// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Reading the navigation files apps/air/tools/navigation/build.py writes from
// the FAA's published data: degrees and metres in the file, radians in the
// database.

import { DEGREE, type Place } from '../earth'
import { memory, type Airport, type Beacon, type Fix, type Limit, type Part, type Path, type Procedure, type Source } from './database'

interface Spot { latitude: number; longitude: number; elevation?: number }
type Written<T, K extends keyof T> = Omit<T, K> & Spot
interface Piece extends Partial<Spot> {
  path: string
  name: string
  course?: number
  distance?: number
  time?: number
  turn?: string
  role?: string
  overfly?: boolean
  limit?: { rule: string; altitude: number; floor?: number }
}
// Written forms, as the JSON holds them: its strings are wider than ours, so they are checked as they are read.
export interface File {
  origin: string
  effective: string
  airports: (Omit<Written<Airport, 'place'>, 'kind' | 'runways' | 'pads' | 'procedures'> & {
    kind: string
    runways: { length: number; width: number; surface: string; lit: boolean; ends: (Spot & { name: string; bearing: number; displaced: number; crossing: number | null; slope: number | null })[] }[]
    pads: (Spot & { name: string; length: number; width: number; surface: string; approaches: number[] })[]
    procedures: { kind: string; name: string; runway: string; guidance: string; slope: number | null; crossing: number | null; vertical: boolean; minimum: number | null; transitions: { name: string; parts: Piece[] }[]; parts: Piece[]; missed: Piece[] }[]
  })[]
  beacons: (Omit<Written<Beacon, 'place'>, 'kind'> & { kind: string })[]
  fixes: (Spot & { identifier: string; region: string })[]
}

const place = (s: Spot): Place => ({ latitude: s.latitude * DEGREE, longitude: s.longitude * DEGREE, altitude: s.elevation ?? 0 })

function part(p: Piece): Part {
  const out: Part = { path: p.path as Path, name: p.name }
  if (p.latitude !== undefined && p.longitude !== undefined) out.place = place(p as Spot)
  if (p.course !== undefined) out.course = p.course * DEGREE
  if (p.distance !== undefined) out.distance = p.distance
  if (p.time !== undefined) out.time = p.time
  if (p.turn !== undefined) out.turn = p.turn as Part['turn']
  if (p.role !== undefined) out.role = p.role as Part['role']
  if (p.overfly) out.overfly = true
  if (p.limit) out.limit = p.limit as Limit
  return out
}

const CYCLE = 28 * 86400000 // every navigation database in the world changes on the same day, 28 days apart
// read is a file as a source of records.
export function read(file: File): Source {
  const airports: Airport[] = file.airports.map((a) => ({
    kind: a.kind as Airport['kind'],
    identifier: a.identifier,
    region: a.region,
    name: a.name,
    city: a.city,
    place: place(a),
    variation: a.variation * DEGREE,
    private: a.private,
    runways: a.runways.map((r) => {
      const ends = r.ends.map((e) => ({ name: e.name, place: place(e), bearing: e.bearing * DEGREE, displaced: e.displaced, crossing: e.crossing, slope: e.slope === null ? null : e.slope * DEGREE }))
      return { length: r.length, width: r.width, surface: r.surface, lit: r.lit, ends: [ends[0], ends[1]] }
    }),
    pads: a.pads.map((p) => ({ name: p.name, place: place(p), length: p.length, width: p.width, surface: p.surface, approaches: p.approaches.map((d) => d * DEGREE) })),
    frequencies: a.frequencies,
    procedures: a.procedures.map((p) => ({
      ...p,
      kind: p.kind as Procedure['kind'],
      guidance: p.guidance as Procedure['guidance'],
      slope: p.slope === null ? null : p.slope * DEGREE,
      transitions: p.transitions.map((t) => ({ name: t.name, parts: t.parts.map(part) })),
      parts: p.parts.map(part),
      missed: p.missed.map(part),
    })),
  }))
  const beacons: Beacon[] = file.beacons.map((b) => ({ kind: b.kind as Beacon['kind'], identifier: b.identifier, region: b.region, name: b.name, place: place(b), frequency: b.frequency, variation: b.variation * DEGREE, ranging: b.ranging }))
  const fixes: Fix[] = file.fixes.map((f) => ({ kind: 'fix', identifier: f.identifier, region: f.region, name: '', place: place(f) }))
  const expires = new Date(Date.parse(`${file.effective}T00:00:00Z`) + CYCLE).toISOString().slice(0, 10)
  return memory({ airports, beacons, fixes }, { origin: file.origin, effective: file.effective, expires })
}
