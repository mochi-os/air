// The speeds reference: each aircraft's measured speeds, and their reading for
// the jet as it flies. The figures come from flying the flight model (the world
// repository's games/air/flight/vspeeds_test.go, run with tools/vspeeds.sh and
// the aircraft's name, which ends with this table) at
// two weights and three altitudes, as KCAS, what the HUD reads. A refresh
// replaces an aircraft's table here, its weights with its cells. The one
// exception is the never-exceed speed, which is not flown: it is the flight
// model's own limit, the same at either weight.

import { LIMITS } from './h125-profile'

// A cell: the speed at the light and the heavy weight, KCAS; a climb that goes
// vertical at any speed above the stall; or nothing, where the survey could not
// fly it (the landing configuration high up)
export type Cell = readonly [number, number] | 'vertical' | null

export type Table = {
  weights: readonly [number, number] // kg: the light jet and the heavy one the survey flew
  altitudes: readonly [number, number, number] // m above the sea: sea level, 15,000 ft and 30,000 ft
  rows: readonly { id: string; cells: readonly [Cell, Cell, Cell] }[]
  // what follows them, worked out for a mass in kg and an altitude in m: a speed in KCAS, or a height in feet
  worked?: readonly { id: string; unit?: 'ft'; figure: (mass: number, altitude: number) => number }[]
}

// The F/A-18C, light at minimum fuel and heavy at the most it may be launched
// at, 48,000 lb, both clean with AIM-9s
const fa18c: Table = {
  weights: [11372, 21770],
  altitudes: [30, 4572, 9144],
  rows: [
    { id: 'vx-mil', cells: [[190, 303], [218, 345], [252, 315]] },
    { id: 'vx-ab', cells: [[414, 408], [457, 462], [344, 350]] },
    { id: 'vy-mil', cells: [[415, 414], [439, 444], [330, 333]] },
    { id: 'vy-ab', cells: [[549, 550], [485, 486], [363, 365]] },
    { id: 'vyse', cells: [[415, 421], [446, 449], [333, 337]] },
    { id: 'glide', cells: [[197, 272], [199, 277], [202, 280]] },
    { id: 'corner', cells: [[317, 383], [335, 391], [332, 359]] },
    { id: 'sustained', cells: [[326, 377], [410, 470], [351, 351]] },
    { id: 'tightest', cells: [[141, 150], [115, 181], [134, 202]] },
    { id: 'vs1', cells: [[94, 133], [96, 156], [109, 180]] },
    { id: 'vs0', cells: [[98, 136], [101, 160], null] },
    { id: 'vapp', cells: [[121, 167], [122, 167], null] },
    // past 380 m/s equivalent airspeed the airframe accrues overstress
    // (world games/air/flight/fcs.go), read here as the HUD's KCAS in ISA
    { id: 'vne', cells: [[739, 739], [777, 777], [804, 804]] },
  ],
}

// The Typhoon, light at minimum fuel and heavy at its greatest take-off weight,
// both clean with two ASRAAMs
const typhoon: Table = {
  weights: [11986, 23500],
  altitudes: [30, 4572, 9144],
  rows: [
    { id: 'vx-mil', cells: [[514, 512], [424, 424], [315, 322]] },
    { id: 'vx-ab', cells: [[522, 513], [445, 445], [331, 334]] },
    { id: 'vy-mil', cells: [[535, 532], [449, 448], [333, 332]] },
    { id: 'vy-ab', cells: [[559, 558], [468, 466], [348, 348]] },
    { id: 'vyse', cells: [[512, 511], [430, 429], [320, 319]] },
    { id: 'glide', cells: [[194, 273], [196, 277], [199, 276]] },
    { id: 'corner', cells: [[293, 409], [312, 418], [321, 432]] },
    { id: 'sustained', cells: [[363, 505], [403, 403], [314, 319]] },
    { id: 'tightest', cells: [[196, 196], [148, 196], [138, 259]] },
    { id: 'vs1', cells: [[102, 138], [103, 139], [104, 152]] },
    { id: 'vs0', cells: [[97, 138], [98, 139], null] },
    { id: 'vapp', cells: [[137, 192], [137, 193], null] },
    { id: 'vne', cells: [[758, 758], [796, 796], [823, 823]] },
  ],
}

// The F-35A, B and C, light on 500 kg of fuel and heavy with full tanks, clean,
// a missile in each of the four places in their bays
const f35a: Table = {
  weights: [13790, 21568],
  altitudes: [30, 4572, 9144],
  rows: [
    { id: 'vx-mil', cells: [[187, 270], [222, 311], [277, 299]] },
    { id: 'vx-ab', cells: [[159, 257], [205, 409], [313, 319]] },
    { id: 'vy-mil', cells: [[534, 532], [423, 423], [322, 321]] },
    { id: 'vy-ab', cells: [[571, 571], [450, 450], [339, 338]] },
    { id: 'glide', cells: [[224, 281], [227, 285], [231, 283]] },
    { id: 'corner', cells: [[406, 554], [440, 390], [333, 362]] },
    { id: 'sustained', cells: [[206, 210], [173, 310], [251, 317]] },
    { id: 'tightest', cells: [[144, 155], [126, 174], [137, 177]] },
    { id: 'vs1', cells: [[101, 127], [103, 142], [117, 167]] },
    { id: 'vs0', cells: [[119, 150], [120, 151], null] },
    { id: 'vapp', cells: [[142, 177], [142, 178], null] },
    { id: 'vne', cells: [[739, 739], [777, 777], [804, 804]] },
  ],
}

const f35b: Table = {
  weights: [15151, 20775],
  altitudes: [30, 4572, 9144],
  rows: [
    { id: 'vx-mil', cells: [[199, 257], [237, 303], [284, 299]] },
    { id: 'vx-ab', cells: [[232, 231], [238, 404], [312, 318]] },
    { id: 'vy-mil', cells: [[530, 528], [422, 421], [320, 321]] },
    { id: 'vy-ab', cells: [[569, 569], [449, 448], [338, 338]] },
    { id: 'glide', cells: [[235, 276], [238, 280], [242, 280]] },
    { id: 'corner', cells: [[371, 447], [396, 448], [289, 351]] },
    { id: 'sustained', cells: [[203, 366], [298, 304], [251, 309]] },
    { id: 'tightest', cells: [[131, 157], [135, 170], [140, 175]] },
    { id: 'vs1', cells: [[106, 125], [109, 137], [126, 162]] },
    { id: 'vs0', cells: [[125, 147], [126, 148], null] },
    { id: 'vapp', cells: [[149, 174], [149, 174], null] },
    { id: 'vne', cells: [[739, 739], [777, 777], [804, 804]] },
  ],
}

const f35c: Table = {
  weights: [16285, 24743],
  altitudes: [30, 4572, 9144],
  rows: [
    { id: 'vx-mil', cells: [[179, 253], [210, 284], [259, 294]] },
    { id: 'vx-ab', cells: [[193, 236], [201, 399], [308, 316]] },
    { id: 'vy-mil', cells: [[523, 521], [417, 417], [317, 319]] },
    { id: 'vy-ab', cells: [[567, 567], [447, 448], [338, 337]] },
    { id: 'glide', cells: [[214, 264], [217, 266], [218, 268]] },
    { id: 'corner', cells: [[342, 432], [359, 451], [343, 328]] },
    { id: 'sustained', cells: [[337, 334], [280, 283], [314, 312]] },
    { id: 'tightest', cells: [[142, 146], [123, 150], [115, 212]] },
    { id: 'vs1', cells: [[95, 118], [96, 122], [101, 140]] },
    { id: 'vs0', cells: [[109, 135], [110, 136], null] },
    { id: 'vapp', cells: [[130, 160], [130, 160], null] },
    { id: 'vne', cells: [[739, 739], [777, 777], [804, 804]] },
  ],
}

// The SR22 and SR22T, light with a tenth of their fuel and heavy with all of it, to
// the highest each is allowed (17,500 and 25,000 ft). Printed by the
// world repository's games/air/aircraft/sr22/survey_test.go: the stalls are flown,
// and the rest are the manuals', as the marks on the cockpit's airspeed tape are.
const sr22: Table = {
  weights: [1195, 1421],
  altitudes: [30, 2667, 5334],
  rows: [
    { id: 'vx', cells: [[88, 88], [88, 88], [88, 88]] },
    { id: 'vy', cells: [[108, 108], [100, 100], [92, 92]] },
    { id: 'glide-one', cells: [[92, 92], [92, 92], [92, 92]] },
    { id: 'vo', cells: [[118, 128], [118, 128], [118, 128]] },
    { id: 'vs1', cells: [[61, 67], [61, 67], [61, 67]] },
    { id: 'vs-half', cells: [[57, 62], [57, 62], [57, 62]] },
    { id: 'vs0', cells: [[52, 57], [52, 57], [52, 57]] },
    { id: 'approach', cells: [[68, 74], [68, 74], [68, 74]] },
    { id: 'vno', cells: [[176, 176], [176, 176], [176, 176]] },
    { id: 'vne', cells: [[205, 205], [205, 205], [205, 205]] },
  ],
}

const sr22t: Table = {
  weights: [1241, 1466],
  altitudes: [30, 5334, 7620],
  rows: [
    { id: 'vx', cells: [[88, 88], [88, 88], [88, 88]] },
    { id: 'vy', cells: [[103, 103], [101, 101], [101, 101]] },
    { id: 'glide-one', cells: [[92, 92], [92, 92], [92, 92]] },
    { id: 'vo', cells: [[120, 130], [120, 130], [120, 130]] },
    { id: 'vs1', cells: [[62, 67], [62, 67], [62, 67]] },
    { id: 'vs-half', cells: [[57, 62], [57, 62], [57, 62]] },
    { id: 'vs0', cells: [[53, 58], [53, 58], [53, 58]] },
    { id: 'approach', cells: [[69, 75], [69, 75], [69, 75]] },
    { id: 'vno', cells: [[176, 176], [176, 176], [150, 150]] },
    { id: 'vne', cells: [[205, 205], [205, 205], [175, 175]] },
  ],
}

// The Rafale EH, light at minimum fuel and heavy at its greatest takeoff
// weight, both with a MICA on each wingtip: the weight over full internal fuel
// is weight alone, without the drag of tanks and bombs
const rafale: Table = {
  weights: [10224, 24500],
  altitudes: [30, 4572, 9144],
  rows: [
    { id: 'vx-mil', cells: [[332, 337], [454, 460], [341, 357]] },
    { id: 'vx-ab', cells: [[341, 337], [473, 471], [356, 367]] },
    { id: 'vy-mil', cells: [[498, 504], [475, 473], [359, 365]] },
    { id: 'vy-ab', cells: [[550, 548], [482, 479], [380, 378]] },
    { id: 'vyse', cells: [[404, 409], [458, 458], [343, 350]] },
    { id: 'glide', cells: [[197, 305], [198, 310], [203, 312]] },
    { id: 'corner', cells: [[280, 459], [298, 468], [308, 439]] },
    { id: 'sustained', cells: [[334, 352], [464, 473], [346, 367]] },
    { id: 'tightest', cells: [[181, 180], [135, 245], [157, 341]] },
    { id: 'vs1', cells: [[98, 154], [99, 161], [99, 177]] },
    { id: 'vs0', cells: [[96, 151], [97, 161], null] },
    { id: 'vapp', cells: [[119, 184], [119, 185], null] },
    // its law accrues overstress past 390 m/s equivalent (flight/carefree.go)
    { id: 'vne', cells: [[758, 758], [796, 796], [823, 823]] },
  ],
}

// The F-16C Block 52 and 52+, light at minimum fuel and heavy at the 42,300 lb an
// F-16C may take off at, both with an AIM-120C on each wingtip and nothing else
// hung: the 52+'s conformal tanks count as weight alone
const f16c52: Table = {
  weights: [9792, 19187],
  altitudes: [30, 4572, 9144],
  rows: [
    { id: 'vx-mil', cells: [[419, 420], [446, 448], [333, 339]] },
    { id: 'vx-ab', cells: [[426, 422], [459, 461], [344, 348]] },
    { id: 'vy-mil', cells: [[529, 531], [460, 463], [345, 345]] },
    { id: 'vy-ab', cells: [[566, 568], [484, 484], [361, 363]] },
    { id: 'glide', cells: [[187, 260], [187, 261], [188, 261]] },
    { id: 'corner', cells: [[379, 471], [363, 479], [370, 550]] },
    { id: 'sustained', cells: [[447, 570], [486, 492], [362, 364]] },
    { id: 'tightest', cells: [[253, 247], [189, 194], [141, 353]] },
    { id: 'vs1', cells: [[114, 161], [113, 181], [125, 208]] },
    { id: 'vs0', cells: [[117, 165], [118, 183], null] },
    { id: 'vapp', cells: [[147, 208], [148, 210], null] },
    { id: 'vne', cells: [[739, 739], [777, 777], [804, 804]] },
  ],
}

const f16c52plus: Table = {
  weights: [10142, 19187],
  altitudes: [30, 4572, 9144],
  rows: [
    { id: 'vx-mil', cells: [[419, 420], [446, 448], [334, 339]] },
    { id: 'vx-ab', cells: [[426, 422], [460, 461], [344, 348]] },
    { id: 'vy-mil', cells: [[529, 531], [462, 463], [345, 345]] },
    { id: 'vy-ab', cells: [[567, 568], [483, 484], [361, 363]] },
    { id: 'glide', cells: [[190, 260], [191, 261], [191, 261]] },
    { id: 'corner', cells: [[382, 471], [368, 479], [381, 550]] },
    { id: 'sustained', cells: [[465, 570], [486, 492], [367, 364]] },
    { id: 'tightest', cells: [[255, 247], [187, 194], [138, 353]] },
    { id: 'vs1', cells: [[116, 161], [116, 181], [129, 208]] },
    { id: 'vs0', cells: [[119, 165], [120, 183], null] },
    { id: 'vapp', cells: [[150, 208], [151, 210], null] },
    { id: 'vne', cells: [[739, 739], [777, 777], [804, 804]] },
  ],
}

// The Su-57, light at minimum fuel and heavy with full tanks, both with four
// R-77Ms and two R-74M2s in its bays and nothing outside
const su57: Table = {
  weights: [20324, 29524],
  altitudes: [30, 4572, 9144],
  rows: [
    { id: 'vx-mil', cells: [[214, 510], [447, 451], [336, 343]] },
    { id: 'vx-ab', cells: [[523, 519], [497, 496], [370, 369]] },
    { id: 'vy-mil', cells: [[523, 520], [474, 475], [355, 358]] },
    { id: 'vy-ab', cells: [[601, 602], [540, 511], [381, 381]] },
    { id: 'vyse', cells: [[402, 399], [473, 424], [363, 364]] },
    { id: 'glide', cells: [[212, 257], [215, 260], [218, 268]] },
    { id: 'corner', cells: [[276, 277], [303, 294], [262, 306]] },
    { id: 'sustained', cells: [[286, 392], [384, 489], [351, 364]] },
    { id: 'tightest', cells: [[108, 121], [167, 167], [133, 177]] },
    { id: 'vs1', cells: [[92, 110], [95, 114], [97, 121]] },
    { id: 'vs0', cells: [[90, 108], [93, 112], null] },
    { id: 'vapp', cells: [[146, 173], [146, 173], null] },
    // its law accrues overstress past 390 m/s equivalent (flight/carefree.go)
    { id: 'vne', cells: [[758, 758], [796, 796], [823, 823]] },
  ],
}

// The J-15T, light at minimum fuel and heavy at 33,000 kg, the most the Su-33 it
// was developed from may take off at, both clean with two PL-10s
const j15t: Table = {
  weights: [18710, 33000],
  altitudes: [30, 4572, 9144],
  rows: [
    { id: 'vx-mil', cells: [[523, 523], [406, 406], [301, 302]] },
    { id: 'vx-ab', cells: [[544, 545], [425, 433], [314, 315]] },
    { id: 'vy-mil', cells: [[556, 554], [433, 441], [319, 316]] },
    { id: 'vy-ab', cells: [[575, 574], [449, 449], [334, 332]] },
    { id: 'vyse', cells: [[532, 530], [411, 409], [304, 302]] },
    { id: 'glide', cells: [[190, 254], [192, 255], [195, 260]] },
    { id: 'corner', cells: [[339, 358], [339, 365], [336, 343]] },
    { id: 'sustained', cells: [[264, 425], [438, 441], [294, 312]] },
    { id: 'tightest', cells: [[198, 199], [151, 161], [123, 179]] },
    { id: 'vs1', cells: [[94, 124], [94, 134], [101, 156]] },
    { id: 'vs0', cells: [[93, 125], [96, 137], null] },
    { id: 'vapp', cells: [[121, 159], [121, 160], null] },
    // past 380 m/s equivalent airspeed the airframe accrues overstress
    // (world games/air/flight/fcs.go), as the F/A-18C's does
    { id: 'vne', cells: [[739, 739], [777, 777], [804, 804]] },
  ],
}

// The J-20, light at minimum fuel and heavy with its tanks full, both clean with
// nothing in its bays
const j20: Table = {
  weights: [18610, 30110],
  altitudes: [30, 4572, 9144],
  rows: [
    { id: 'vx-mil', cells: [[515, 512], [419, 421], [313, 314]] },
    { id: 'vx-ab', cells: [[522, 517], [435, 436], [325, 328]] },
    { id: 'vy-mil', cells: [[536, 536], [441, 442], [329, 326]] },
    { id: 'vy-ab', cells: [[553, 554], [457, 457], [341, 341]] },
    { id: 'vyse', cells: [[515, 514], [429, 430], [320, 319]] },
    { id: 'glide', cells: [[224, 282], [225, 286], [237, 279]] },
    { id: 'corner', cells: [[300, 365], [320, 377], [344, 448]] },
    { id: 'sustained', cells: [[366, 483], [384, 375], [288, 294]] },
    { id: 'tightest', cells: [[234, 230], [178, 178], [134, 193]] },
    { id: 'vs1', cells: [[103, 122], [98, 123], [98, 127]] },
    { id: 'vs0', cells: [[95, 122], [96, 123], null] },
    { id: 'vapp', cells: [[162, 216], [163, 216], null] },
    // its law accrues overstress past 390 m/s equivalent (flight/carefree.go)
    { id: 'vne', cells: [[758, 758], [796, 796], [823, 823]] },
  ],
}

// The J-35, light at minimum fuel and heavy with its tanks full, both clean with
// nothing in its bays
const j35: Table = {
  weights: [18100, 24800],
  altitudes: [30, 4572, 9144],
  rows: [
    { id: 'vx-mil', cells: [[206, 222], [200, 204], [272, 290]] },
    { id: 'vx-ab', cells: [[191, 255], [417, 418], [318, 321]] },
    { id: 'vy-mil', cells: [[523, 523], [415, 415], [316, 315]] },
    { id: 'vy-ab', cells: [[574, 574], [452, 452], [341, 341]] },
    { id: 'vyse', cells: [[434, 441], [388, 388], [301, 303]] },
    { id: 'glide', cells: [[206, 241], [207, 244], [210, 248]] },
    { id: 'corner', cells: [[353, 381], [394, 430], [478, 498]] },
    { id: 'sustained', cells: [[283, 279], [397, 384], [309, 314]] },
    { id: 'tightest', cells: [[190, 183], [148, 143], [125, 203]] },
    { id: 'vs1', cells: [[95, 113], [95, 119], [103, 134]] },
    { id: 'vs0', cells: [[105, 122], [106, 123], null] },
    { id: 'vapp', cells: [[129, 148], [129, 149], null] },
    // past 380 m/s equivalent airspeed the airframe accrues overstress
    // (world games/air/flight/fcs.go), as the F/A-18C's does
    { id: 'vne', cells: [[739, 739], [777, 777], [804, 804]] },
  ],
}

// The F-22A, light on 500 kg of fuel and heavy with full tanks, its missiles in
// its bays. Its stall with the wheels down is flown to the stick's stop
const f22: Table = {
  weights: [21298, 28963],
  altitudes: [30, 4572, 9144],
  rows: [
    { id: 'vx-mil', cells: [[525, 523], [414, 417], [312, 316]] },
    { id: 'vx-ab', cells: ['vertical', [447, 448], [335, 336]] },
    { id: 'vy-mil', cells: [[536, 532], [446, 447], [333, 333]] },
    { id: 'vy-ab', cells: [[563, 564], [468, 468], [350, 351]] },
    { id: 'vyse', cells: [[524, 524], [437, 438], [329, 330]] },
    { id: 'glide', cells: [[218, 254], [220, 258], [225, 262]] },
    { id: 'corner', cells: [[270, 293], [285, 332], [297, 344]] },
    { id: 'sustained', cells: [[308, 308], [235, 238], [181, 195]] },
    { id: 'tightest', cells: [[163, 162], [130, 121], [159, 173]] },
    { id: 'vs1', cells: [[89, 104], [91, 107], [95, 127]] },
    { id: 'vs0', cells: [[86, 101], [88, 103], null] },
    { id: 'vapp', cells: [[134, 157], [135, 157], null] },
    // its law accrues overstress past 390 m/s equivalent (flight/carefree.go)
    { id: 'vne', cells: [[758, 758], [796, 796], [823, 823]] },
  ],
}

// The H125, light with 50 kg of fuel and heavy with full tanks, its glides with
// the engine off and the rotor held at 410 rpm: world games/air/aircraft/h125/speeds_test.go
const h125: Table = {
  weights: [1470, 1844],
  altitudes: [30, 3048, 6096],
  rows: [
    { id: 'vy', cells: [[37, 49], [42, 49], [43, 47]] },
    { id: 'glide-one', cells: [[84, 92], [82, 87], [76, 80]] },
    { id: 'descent-off', cells: [[46, 51], [45, 50], [45, 50]] },
  ],
  worked: [
    { id: 'vne', figure: (_, altitude) => LIMITS.on(altitude) },
    { id: 'vne-off', figure: (_, altitude) => LIMITS.off(altitude) },
    // out of ground effect at takeoff power, to the hundred feet
    { id: 'hover', unit: 'ft', figure: (mass) => Math.round(between(255.69, 199.2, (mass - 1470) / (1844 - 1470))) * 100 },
  ],
}

// The A-10C, light on 500 kg of fuel and heavy at its greatest take-off weight,
// 51,000 lb. Heavy it holds no turn at 30,000 ft, so the top is 25,000 ft. It has
// no reheat, and nothing in its controls stops at a limit: its corner speed is
// the fastest turn within its placard's g. Its never-exceed speed is a guess, the
// highest flown in service (ASD-TR-81-5004)
const a10c: Table = {
  weights: [14584, 23133],
  altitudes: [30, 4572, 7620],
  rows: [
    { id: 'vx', cells: [[137, 173], [136, 175], [132, 176]] },
    { id: 'vy', cells: [[209, 223], [182, 175], [152, 176]] },
    { id: 'vyse-mil', cells: [[175, 173], [162, 175], [132, 176]] },
    { id: 'glide', cells: [[126, 159], [127, 162], [129, 168]] },
    { id: 'corner', cells: [[310, 303], [326, 331], [271, 271]] },
    { id: 'sustained', cells: [[228, 232], [193, 199], [174, 177]] },
    { id: 'tightest', cells: [[227, 229], [193, 197], [172, 176]] },
    { id: 'vs1', cells: [[119, 151], [119, 152], [115, 153]] },
    { id: 'vs0', cells: [[105, 133], [105, 135], null] },
    { id: 'vapp', cells: [[137, 173], [138, 173], null] },
    { id: 'vne', cells: [[450, 450], [468, 468], [488, 488]] },
  ],
}

export const SPEEDS: Readonly<Record<string, Table>> = { f35a, f35b, f35c, fa18c, typhoon, sr22, sr22t, rafale, f16c52, f16c52plus, su57, j15t, j20, j35, f22, h125, a10c }
// A row's reading: the speed at the jet's weight, and the light and heavy
// speeds around it, all at its altitude, in a unit a knot is `knot` of; or the
// cell as it stands
export type Reading = { figure: number; light: number; heavy: number } | 'vertical' | null

const between = (a: number, b: number, t: number) => a + (b - a) * t

// reading answers a row for a jet of mass kg at altitude m. Between two of the
// survey's altitudes both of its speeds are interpolated, and between its
// weights the jet's own, by the weight's square root, which a stall and an
// approach go with; a jet past either end reads that end, as one above
// 30,000 ft reads 30,000 ft. A cell the next altitude cannot be interpolated
// with (a vertical climb, or none) gives way to the nearer of the two.
export function reading(
  table: Table,
  cells: readonly [Cell, Cell, Cell],
  mass: number,
  altitude: number,
  knot = 1
): Reading {
  const [sea, middle, top] = table.altitudes
  const height = Math.min(Math.max(altitude, sea), top)
  const low = height <= middle ? 0 : 1
  const along =
    (height - table.altitudes[low]) /
    (table.altitudes[low + 1] - table.altitudes[low])
  const below = cells[low]
  const above = cells[low + 1]
  const pair =
    Array.isArray(below) && Array.isArray(above)
      ? ([between(below[0], above[0], along), between(below[1], above[1], along)] as const)
      : along < 0.5
        ? below
        : above
  if (!Array.isArray(pair)) return pair as 'vertical' | null
  const [light, heavy] = pair as readonly [number, number]
  const [least, most, own] = [...table.weights, mass].map(Math.sqrt)
  const share = Math.min(Math.max((own - least) / (most - least), 0), 1)
  return {
    figure: Math.round(between(light, heavy, share) * knot),
    light: Math.round(light * knot),
    heavy: Math.round(heavy * knot),
  }
}
