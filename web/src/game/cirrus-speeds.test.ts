// The SR22's and SR22T's speeds against each other, against their manuals and
// against the marks on their own airspeed tape.
import { describe, expect, it } from 'vitest'
import { airframe } from './airframes'
import { SR22, SR22T } from './cirrus'
import { reading, SPEEDS } from './speeds'

const POUND = 0.45359237
const FOOT = 0.3048

describe.each(['sr22', 'sr22t'])("the %s's speeds", (kind) => {
  const table = SPEEDS[kind]
  const at = (id: string, altitude: number, pounds = 3600) => {
    const read = reading(table, table.rows.find((r) => r.id === id)!.cells, pounds * POUND, altitude * FOOT)
    if (read === null || read === 'vertical') throw new Error(`${id} has no speed`)
    return read.figure
  }

  it('fills every row at every height', () => {
    expect(table.rows.map((r) => r.id)).toEqual(['vx', 'vy', 'glide-one', 'vo', 'vs1', 'vs-half', 'vs0', 'approach', 'vno', 'vne'])
    for (const r of table.rows) for (const cell of r.cells) expect(Array.isArray(cell), r.id).toBe(true)
    expect(table.weights[1] - table.weights[0]).toBeCloseTo(0.9 * airframe(kind).fuel, -1)
  })

  it('puts them in the order they come in, light and heavy', () => {
    for (const altitude of table.altitudes) for (const mass of table.weights) {
      const speed = (id: string) => (reading(table, table.rows.find((r) => r.id === id)!.cells, mass, altitude) as { figure: number }).figure
      const order = ['vs0', 'vs-half', 'vs1', 'vx', 'vy', 'vo', 'vne'].map(speed)
      expect(order, `${mass} kg at ${altitude} m`).toEqual([...order].sort((a, b) => a - b))
      expect(speed('approach')).toBeGreaterThan(speed('vs-half'))
      expect(speed('vno')).toBeLessThan(speed('vne'))
    }
  })

  it("reads near the manuals' figures for 3,600 lb, at its own weights", () => {
    for (const mass of table.weights) {
      const lighter = Math.sqrt(mass / (3600 * POUND)) // a stall goes with the square root of the weight
      for (const [id, manual] of [['vs1', 72], ['vs-half', 67], ['vs0', 61], ['approach', 79]] as const)
        expect(Math.abs(at(id, 0, mass / POUND) - manual * lighter), id).toBeLessThanOrEqual(2)
    }
    // the type certificate's, for 2,400, 2,900 and 3,400 lb
    expect(at('vo', 0, 2900)).toBeGreaterThanOrEqual(123)
    expect(at('vo', 0, 2900)).toBeLessThanOrEqual(125)
    expect(Math.abs(at('vy', 10000) - (kind === 'sr22t' ? 102 : 99))).toBeLessThanOrEqual(1)
  })

  it('agrees with the marks on the airspeed tape, at every height', () => {
    const profile = kind === 'sr22t' ? SR22T : SR22
    const mark = (name: string) => profile.speeds.find((s) => s.name === name)!.speed
    expect(at('vx', 0)).toBe(mark('Vx'))
    expect(at('vy', 0)).toBe(mark('Vy'))
    expect(at('glide-one', 0)).toBe(mark('Vglide'))
    expect(at('vo', 0)).toBeLessThan(mark('Vo')) // the mark is for 3,600 lb, more than a flight here weighs
    for (const altitude of table.altitudes) {
      const limits = profile.limits(altitude)
      expect(at('vno', altitude / FOOT)).toBe(limits.normal)
      expect(at('vne', altitude / FOOT)).toBe(limits.never)
    }
  })

  it('holds the limits, which fall above 17,500 ft for the SR22T', () => {
    for (const altitude of [0, 9000, 17500]) {
      expect(at('vne', altitude)).toBe(205)
      expect(at('vno', altitude)).toBe(176)
    }
    expect(at('vne', 25000)).toBe(kind === 'sr22t' ? 175 : 205)
    expect(at('vno', 25000)).toBe(kind === 'sr22t' ? 150 : 176)
  })
})
