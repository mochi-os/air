import { describe, expect, it } from 'vitest'
import { adapt, asked, balance, CLOSING, curve, decode, DEGREE, ease, FLOOR, HIGHEST, LOWEST, METER, OPENING, PAINT, SHADE, SHOULDER, soften, SOFTEN, SUNLIGHT, TAPS, TARGET, uncurve } from './adaptation'

describe('curve', () => {
  it("is three's ACES filmic for a grey", () => {
    // three 0.160's ACESFilmicToneMapping, whose input and output matrices keep a grey grey, at exposure 1.05 for a grey of 0.18
    const v = (0.18 * 1.05) / 0.6
    const fit = (v * (v + 0.0245786) - 0.000090537) / (v * (0.983729 * v + 0.432951) + 0.238081)
    expect(curve(0.18, 1.05)).toBeCloseTo(fit, 10)
    expect(curve(1000, 1.05)).toBe(1)
    expect(curve(0, 1.05)).toBe(0)
  })
  it('uncurve undoes it', () => {
    // above the toe, where the fit goes below zero and the curve holds black
    for (const x of [0.005, 0.01, 0.05, 0.2, 1, 3]) expect(uncurve(curve(x, 1.05), 1.05) / x).toBeCloseTo(1, 6)
  })
})

describe('asked', () => {
  it('asks the gain that shows the cockpit at the target', () => {
    for (const m of [0.006, 0.01, 0.02]) {
      const g = asked(m, 1.05)
      expect(g).toBeGreaterThan(LOWEST)
      expect(g).toBeLessThan(HIGHEST)
      expect(curve(g * m, 1.05)).toBeCloseTo(TARGET, 6)
    }
  })
  it("reaches the darkest of the cockpits' shades below its ceiling", () => {
    // every cockpit's shade as metered in the game by day (2026-12-29), at the day's exposure
    const darkest = 0.00199
    expect(asked(darkest, 0.9)).toBeLessThan(HIGHEST)
    expect(curve(asked(darkest, 0.9) * darkest, 0.9)).toBeCloseTo(TARGET, 6)
  })
  it("shows the sunlit side below white at the gain the shade asks, and still well above the shade", () => {
    // the F/A-18C's shade as metered, and a grey console in the sun: the day's beam on it, 4.5 by the air's 0.87 at
    // 60 degrees up, over the finish's linear 0.23, as three shades it
    const shade = 0.00256, gain = asked(shade, 0.9), console = 0.23 * 4.5 * 0.87 * Math.sin(Math.PI / 3) / Math.PI
    expect(curve(gain * console, 0.9)).toBeGreaterThan(0.97)
    const shown = curve(gain * SUNLIGHT * console, 0.9)
    expect(shown).toBeLessThan(0.95)
    expect(shown).toBeGreaterThan(8 * TARGET)
  })
  it('opens the deepest corners most and leaves what the whole sky lights as it is', () => {
    expect(SHADE).toBeGreaterThan(0)
    expect(SHADE).toBeLessThan(1)
    const opened = (occlusion: number) => Math.pow(occlusion, SHADE) / occlusion
    expect(opened(1)).toBe(1)
    expect(opened(0.1)).toBeGreaterThan(opened(0.34))
    expect(opened(0.34)).toBeGreaterThan(1.3) // the panels' median
  })
  it('holds between its bounds, and at night at 1', () => {
    expect(asked(1e-6, 1.05)).toBe(HIGHEST)
    expect(asked(0, 1.05)).toBe(HIGHEST)
    expect(asked(1, 1.05)).toBe(LOWEST)
    expect(asked(0.002, 1.05, 1)).toBe(1)
    expect(asked(1e-6, 1.05, 99)).toBe(HIGHEST)
  })
  it('asks less at a higher exposure', () => {
    expect(asked(0.005, 1.5)).toBeLessThan(asked(0.005, 1.05))
  })
})

describe('soften', () => {
  const knee = uncurve(SHOULDER, 0.9)
  const shown = (light: number) => curve(light * soften(light, knee), 0.9)
  it('leaves the shade as it was, and what is past the shoulder a share of its stops', () => {
    for (const x of [0, 0.05, 0.1]) expect(soften(x, knee)).toBeGreaterThan(0.998)
    expect(soften(0.5 * knee, knee)).toBeGreaterThan(0.99)
    // two stops further, far past it, shows as 0.8 of one
    expect(Math.log2((64 * soften(64, knee)) / (16 * soften(16, knee)))).toBeCloseTo(0.8, 2)
  })
  it('never shows more light as less', () => {
    let last = 0
    for (let x = 0.01; x < 40; x *= 1.1) {
      const now = x * soften(x, knee)
      expect(now).toBeGreaterThan(last)
      last = now
    }
  })
  it('keeps the brightest a cockpit holds below white', () => {
    // the SR22's pale leather, which showed as 235 of 255 in the shade and 249 in the sun (2026-12-29)
    const srgb = (l: number) => 255 * (1.055 * Math.pow(l, 1 / 2.4) - 0.055), light = (v: number) => uncurve(Math.pow((v / 255 + 0.055) / 1.055, 2.4), 0.9)
    const [shade, sun] = [235, 249].map((v) => srgb(shown(light(v))))
    expect(shade).toBeLessThan(212)
    expect(sun).toBeLessThan(226)
    expect(sun).toBeGreaterThan(shade + 10) // and the one still tells from the other
    expect(srgb(shown(light(170)))).toBeGreaterThan(155) // what is at the shoulder is hardly touched
  })
  it('is what the shader works out', () => {
    const body = /^float soften\( float light, float knee \) \{(.*)\}$/.exec(SOFTEN)![1].replace(/float /g, 'let ').replace(/pow\(/g, 'Math.pow(')
    const drawn = new Function('light', 'knee', body) as typeof soften
    for (const x of [0, 0.1, 0.4, 1, 10]) expect(drawn(x, knee)).toBeCloseTo(soften(x, knee), 6)
  })
})

describe('adapt', () => {
  const halfway = (from: number, to: number) => {
    let g = from, t = 0
    const goal = Math.sqrt(from * to)
    while ((to > from ? g < goal : g > goal) && t < 30) {
      g = adapt(g, to, 1 / 60)
      t += 1 / 60
    }
    return t
  }
  it('opens to the dark more slowly than it closes to the light', () => {
    expect(halfway(1, 8)).toBeCloseTo(OPENING * Math.LN2, 1)
    expect(halfway(8, 1)).toBeCloseTo(CLOSING * Math.LN2, 1)
  })
  it('settles on what is asked and takes no step in no time', () => {
    let g = 1
    for (let i = 0; i < 60 * 20; i++) g = adapt(g, 5, 1 / 60)
    expect(g).toBeCloseTo(5, 4)
    expect(adapt(2, 8, 0)).toBe(2)
  })
})

describe('balance', () => {
  const luminance = ([r, g, b]: number[]) => 0.2126 * r + 0.7152 * g + 0.0722 * b
  it('shows a grey under the light as a grey of its luminance, when fully adapted', () => {
    const light: [number, number] = [0.56, 1.5]
    const [r, g, b] = balance(light, 1)
    const seen = [0.56 * r, 1 * g, 1.5 * b]
    expect(seen[0]).toBeCloseTo(seen[1], 10)
    expect(seen[2]).toBeCloseTo(seen[1], 10)
    expect(seen[1]).toBeCloseTo(luminance([0.56, 1, 1.5]), 10)
  })
  it('adapts DEGREE of the way, and not at all to a white light', () => {
    const light: [number, number] = [0.56, 1.5]
    const full = balance(light, 1), part = balance(light)
    for (let i = 0; i < 3; i++) expect(Math.log(part[i])).toBeCloseTo(DEGREE * Math.log(full[i]), 10)
    expect(balance([1, 1])).toEqual([1, 1, 1])
  })
})

describe('ease', () => {
  it('takes the share of the way left each step, on the log', () => {
    expect(ease(1, 4, 1.5, 1.5)).toBeCloseTo(Math.pow(2, 2 * (1 - Math.exp(-1))), 10)
    expect(ease(4, 1, 0, 1)).toBe(4)
  })
})

describe('decode', () => {
  // one cell as METER writes it: its luminance texel (sum of log2, count) and its colour texel (weighted sums of
  // log2 red and blue against green, and the weights)
  const cell = (logs: number[], colours: [number, number, number][]) => {
    const red = colours.reduce((t, [r, , w]) => t + w * Math.log2(r), 0)
    const blue = colours.reduce((t, [, b, w]) => t + w * Math.log2(b), 0)
    const weight = colours.reduce((t, [, , w]) => t + w, 0)
    return [logs.reduce((t, l) => t + l, 0), logs.length, 0, 1, red, blue, weight, 1]
  }
  it('answers the log-average luminance of every covered sample, across cells', () => {
    const floats = new Float32Array([...cell([-9, -8], []), ...cell([-4], []), ...cell([], [])])
    expect(Math.log2(decode(floats)!.luminance)).toBeCloseTo(-7, 6)
  })
  it("answers the light's colour: the grey samples' weighted mean, the paint's colour divided out", () => {
    const floats = new Float32Array([
      ...cell([-6], [[0.56 * PAINT[0], 1.5 * PAINT[1], 0.8]]),
      ...cell([-6], [[0.56 * PAINT[0], 1.5 * PAINT[1], 0.2], [0.9, 0.2, 0]]),   // a colour weighted nothing counts for nothing
    ])
    const light = decode(floats)!.light
    expect(light[0]).toBeCloseTo(0.56, 5)
    expect(light[1]).toBeCloseTo(1.5, 5)
  })
  it("answers the light on most of what is seen: the cells' median, each counted by its samples, however grey or bright the rest", () => {
    const shade: [number, number, number] = [0.6 * PAINT[0], 1.7 * PAINT[1], 0.3], sun: [number, number, number] = [0.95 * PAINT[0], PAINT[1], 0.9]
    const many = <T,>(n: number, v: T) => Array.from({ length: n }, () => v)
    const floats = [
      ...cell(many(10, -8), many(10, shade)),
      ...cell(many(10, -8), many(10, shade)),
      ...cell(many(15, -5), many(15, sun)), // the lap lit past the glareshield: greyer and brighter, but under half the samples
    ]
    const light = decode(new Float32Array(floats))!.light
    expect(light[0]).toBeCloseTo(0.6, 5)
    expect(light[1]).toBeCloseTo(1.7, 5)
    const lit = decode(new Float32Array([...floats, ...cell(many(10, -5), many(10, sun))]))!.light // now the sun lights most of it
    expect(lit[0]).toBeCloseTo(0.95, 5)
    expect(lit[1]).toBeCloseTo(1, 5)
  })
  it('answers a white light where no sample was grey, and nothing where the cockpit covered nothing', () => {
    expect(decode(new Float32Array(cell([-6], [])))!.light).toEqual([1, 1])
    expect(decode(new Float32Array(cell([], [])))).toBeNull()
    expect(decode(new Float32Array(0))).toBeNull()
  })
  it('reads what the shader writes', () => {
    expect(METER).toContain('gl_FragColor=colour?vec4(red,blue,weight,1.0):vec4(sum,count,0.0,1.0);')
    expect(METER).toContain('floor(gl_FragCoord.x/2.0)')
    expect(METER).toContain('if(c.a<0.5) continue;')
    expect(METER).toContain(FLOOR.toExponential())
    expect(METER).toContain(`i<${TAPS}`)
  })
})

describe('PAINT', () => {
  it("is the mean of the logs of facts.json's black and grey finishes, in linear light", async () => {
    const fs = await import('node:fs')
    const facts = JSON.parse(fs.readFileSync(new URL('../../../tools/fa18c/facts.json', import.meta.url), 'utf8'))
    const colours = facts.layout.panel.finishes.colours
    const linear = (c: number) => (c / 255 <= 0.04045 ? c / 255 / 12.92 : Math.pow((c / 255 + 0.055) / 1.055, 2.4))
    const ratio = (rgb: number[], i: number) => linear(rgb[i]) / linear(rgb[1])
    const { black, grey } = colours
    expect(PAINT[0]).toBeCloseTo(Math.sqrt(ratio(black, 0) * ratio(grey, 0)), 3)
    expect(PAINT[1]).toBeCloseTo(Math.sqrt(ratio(black, 2) * ratio(grey, 2)), 3)
  })
})
