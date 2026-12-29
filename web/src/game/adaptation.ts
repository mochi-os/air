// The eye's adaptation to the cockpit. A pilot reads the panels in the shade
// under the canopy while the sky outside is a hundred times brighter, and sees
// both: the eye adapts to the cockpit, as a camera exposes for the cockpit
// in a photo of it, where the sky through the canopy burns out. The
// screen has no such range, so the cockpit's panels and legends take a gain
// of their own (model.ts ADAPTATION), the light the eye adds over the time of
// day's exposure, and the world outside keeps that exposure. The engine
// meters the cockpit alone in its shade, lit by all but the sun, before any
// gain or tone curve (the log-average of its pixels' luminance), through one
// wide view of the whole cockpit fixed to the airframe (engine.ts eye_place),
// so neither where the head looks nor where the sun falls moves it, and
// adapt() moves the gain toward what brings it to TARGET as the screen shows
// it. Metered with the sun, the panel in the shade went 2.6 times darker as the
// sun came onto the pilot's lap (the F/A-18C under seven suns, 2026-12-29).
//
// TARGET is what the cockpit in its shade comes to over that view where its
// panel shows as the photos of it do. The panel from the seat reads 18, 35 and
// 53 of 255 at its quartiles and 173 at its brightest twentieth, and the median
// of six photos cropped to the cockpit (c30798309, c30798307, c122256439,
// c11609691, c15678052 and c129590) 18, 36, 68 and 174.
export const TARGET = 0.063
// The sun is far brighter than the shade beside it, and the screen can't show
// both: a camera burns the one out or loses the other, where the eye adapts to
// each as it looks. So by day the cockpit takes SUNLIGHT of the sun, which
// keeps what it falls on from burning out at the gain the shade asks, and its
// occlusion to the power of SHADE, which holds the deepest corners off black as
// the light thrown about in them does.
export const SUNLIGHT = 0.25
export const SHADE = 0.7
// What is pale takes the same gain as the black beside it, and in the sun, or in
// a light cabin's shade, came out flat white: 14% of the view of the SR22's
// panel and seat, 5% of the F-16C's (2026-12-29). The eye sees both, so by day
// the light a cockpit's face throws back is softened: past what the screen shows
// as SHOULDER only ROLL of each further stop is shown. Fitted to the brightest
// twentieth of the view at the panel, which reads 174 of 255 in the F/A-18C's
// six photos, 180 to 212 in three of F-16s, 210 in one of an A-10C and 221 in
// one of an H125 with pale leather. What a face sends out of itself, a lit
// legend, is left whole.
export const SHOULDER = 0.4
export const ROLL = 0.4
// soften is the share left of a light of `light` where the shoulder stands at
// `knee`, both at the gain: 1 well below it, falling smoothly. SOFTEN is the
// same for the cockpit's shader.
export function soften(light: number, knee: number): number {
  return Math.pow(1 + Math.pow(light / knee, 4), (ROLL - 1) / 4)
}
export const SOFTEN = `float soften( float light, float knee ) { float over = light / knee; over *= over; return pow( 1.0 + over * over, ${((ROLL - 1) / 4).toExponential()} ); }`
// The gain never falls below 1, so the cockpit is never darker than the time
// of day's exposure shows it, and rises at most 64 times, a guard against a
// cockpit that meters nothing: the darkest of the cockpits asks 43.
export const LOWEST = 1
export const HIGHEST = 64
// Seconds: the eye opens to a darker view more slowly than it closes to a
// brighter one.
export const OPENING = 1.5
export const CLOSING = 0.5
// The darkest luminance metered, so a black view asks a finite gain.
export const FLOOR = 1e-5

// curve is the screen's light for a grey of light `x` under the tone curve the
// renderer draws with (three's ACES filmic, which keeps a grey grey), at
// `exposure`; uncurve is its inverse.
export function curve(x: number, exposure: number): number {
  const v = (x * exposure) / 0.6
  return Math.min(1, Math.max(0, (v * (v + 0.0245786) - 0.000090537) / (v * (0.983729 * v + 0.432951) + 0.238081)))
}
export function uncurve(y: number, exposure: number): number {
  const a = 1 - 0.983729 * y, b = 0.0245786 - 0.432951 * y, c = -(0.000090537 + 0.238081 * y)
  return ((-b + Math.sqrt(b * b - 4 * a * c)) / (2 * a)) * (0.6 / exposure)
}

// asked is the gain that brings a cockpit metering `measured` (its log-average
// luminance, ungained) to TARGET on the screen at `exposure`, held between
// LOWEST and `ceiling` (HIGHEST by day; the engine gives 1 by night, whose
// panels the time of day's exposure and their own lights show).
export function asked(measured: number, exposure: number, ceiling = HIGHEST): number {
  const top = Math.max(LOWEST, Math.min(HIGHEST, ceiling))
  return Math.min(top, Math.max(LOWEST, uncurve(TARGET, exposure) / Math.max(FLOOR, measured)))
}

// ease answers a positive value after `seconds` from `from`, moving toward `to`
// on its logarithm, the share of the way left (1 - e^(-seconds / tau)) each step.
export function ease(from: number, to: number, seconds: number, tau: number): number {
  if (!(seconds > 0)) return from
  const a = Math.log2(from), b = Math.log2(to)
  return Math.pow(2, a + (b - a) * (1 - Math.exp(-seconds / tau)))
}

// adapt answers the gain after `seconds` from `gain`, moving toward `want`
// (asked's) in steps that ease with OPENING or CLOSING.
export function adapt(gain: number, want: number, seconds: number): number {
  const from = Math.max(LOWEST, gain), to = Math.max(LOWEST, want)
  return ease(from, to, seconds, to > from ? OPENING : CLOSING)
}

// The eye adapts to the colour of the light as well. The cockpit in the shade
// is lit by the blue sky; its caps take a light of red 0.66 and blue 1.73
// against green in linear light (the sun ahead, 2026-12-19), where the photos'
// greys read 0.90 to 1.09 and 0.63 to 1.05, as a camera balances its white and
// the eye adapts.
//
// PAINT is the colour of the cockpit's paint, red and blue against green in
// linear light: the mean of the logs of the black and the grey of facts.json's
// finishes (sRGB 48, 51, 53 and 131, 135, 141, measured in c30798309's light).
// The meter divides it out of the colour it reads, leaving the light's.
export const PAINT: [number, number] = [0.915, 1.087]

// balance answers the eye's colour adaptation to a light of colour `light`
// (red and blue against green): a gain for each channel that shows a grey under
// that light as a grey of the same luminance, taken `degree` of the way from
// none (1, 1, 1). The eye adapts most of the way: CIECAM02's degree for an
// average surround, 1 - e^((-L_A - 42) / 92) / 3.6, is 0.88 to 0.93 at the 20 to
// 60 cd/m2 a shaded cockpit gives, so DEGREE is 0.9.
export const DEGREE = 0.9
export function balance(light: [number, number], degree = DEGREE): [number, number, number] {
  const [red, blue] = light, y = 0.2126 * red + 0.7152 + 0.0722 * blue
  return [Math.pow(y / red, degree), Math.pow(y, degree), Math.pow(y / blue, degree)]
}

// Metered is what the meter read: the cockpit's log-average luminance, and the
// colour of the light on it, red and blue against green, the paint's colour
// divided out.
export type Metered = { luminance: number; light: [number, number] }

// decode answers what the meter read from its floats (RGBA, two texels a cell
// of the view, as METER writes them), or null where the cockpit filled none of
// it: the first texel of each cell holds the sum of log2 luminance over the
// cockpit's samples in it and their count; the second the sums of log2 of red
// and of blue against green over those samples, each weighted by how grey the
// sample is (1 less its saturation, nothing for a lit display's or a stripe's
// colour), and the sum of the weights. The cockpit's paint is greys and blacks,
// so the colour a cell's grey samples average is the light's on the paint's
// there. The light is the cells' median colour, each cell counted by the
// samples it covers: the light on most of what is seen. A view holds more than
// one light, and a mean over the whole of it took the shaded panel for greyer
// than it is (red 0.65, blue 1.41 where its cells read 0.61, 1.58 at their
// median, the sun ahead, 2026-12-19): the lap lit past the glareshield, whose
// greys outweighed the panel's, and the displays' green pulled it.
export function decode(floats: Float32Array): Metered | null {
  let sum = 0, count = 0
  const cells: { red: number; blue: number; samples: number }[] = []
  for (let i = 0; i + 7 < floats.length; i += 8) {
    sum += floats[i]
    count += floats[i + 1]
    if (floats[i + 6] > 0) cells.push({ red: floats[i + 4] / floats[i + 6], blue: floats[i + 5] / floats[i + 6], samples: floats[i + 1] })
  }
  if (!count) return null
  return {
    luminance: Math.pow(2, sum / count),
    light: cells.length ? [Math.pow(2, median(cells, 'red')) / PAINT[0], Math.pow(2, median(cells, 'blue')) / PAINT[1]] : [1, 1],
  }
}

// median answers the cells' median of one colour, each cell counted by its
// samples: the value at which half of them lie either side.
function median(cells: { red: number; blue: number; samples: number }[], key: 'red' | 'blue'): number {
  const sorted = [...cells].sort((a, b) => a[key] - b[key])
  const half = sorted.reduce((t, c) => t + c.samples, 0) / 2
  let seen = 0
  for (const c of sorted) {
    seen += c.samples
    if (seen >= half) return c[key]
  }
  return sorted[sorted.length - 1][key]
}

// METER is the meter's fragment shader, drawn into a float target twice as wide
// as its cells: each cell's texels read a grid of TAPS by TAPS samples over its
// cell of the cockpit drawn alone (u_view, linear light, transparent where the
// cockpit is not, in u_cells cells), the even one writing the luminance sums
// and the odd one the colour sums, as decode reads them. A sample darker than
// FLOOR counts toward the luminance at FLOOR and gives no colour.
export const TAPS = 10
export const METER = `uniform sampler2D u_view; uniform vec2 u_cells; varying vec2 v_uv;
	void main(){
		vec2 cell=floor(vec2(floor(gl_FragCoord.x/2.0),floor(gl_FragCoord.y))), size=1.0/u_cells; bool colour=mod(floor(gl_FragCoord.x),2.0)>0.5;
		float sum=0.0, count=0.0, red=0.0, blue=0.0, weight=0.0;
		for(int i=0;i<${TAPS};i++) for(int j=0;j<${TAPS};j++){
			vec4 c=texture2D(u_view,(cell+(vec2(float(i),float(j))+0.5)/${TAPS}.0)*size);
			if(c.a<0.5) continue;
			float l=dot(c.rgb,vec3(0.2126,0.7152,0.0722));
			sum+=log2(max(l,${FLOOR.toExponential()})); count+=1.0;
			if(l<${FLOOR.toExponential()}||min(c.r,min(c.g,c.b))<=0.0) continue;
			float top=max(c.r,max(c.g,c.b)), w=min(c.r,min(c.g,c.b))/top;
			red+=w*log2(c.r/c.g); blue+=w*log2(c.b/c.g); weight+=w; }
		gl_FragColor=colour?vec4(red,blue,weight,1.0):vec4(sum,count,0.0,1.0); }`
