// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The words the J-15T's displays use (claude/plans/air-j15t.md, Decided 3): each in
// Chinese and in English. No photo shows a J-15T's displays lit; a J-11B's attitude
// page is lettered in Chinese (tools/j15t/references/cockpit, j11b-new-panel), and what
// the others say is guessed.
import file from '../assets/j15t-strokes.json'
import { SHARE } from './chinese'
import type { Caution, Flight, Kind, Language, Scan } from './station'

export type Words = readonly [chinese: string, english: string]
export const say = (words: Words, language: Language): string => words[language === 'english' ? 1 : 0]

// STORES are its weapons by their store codes, as a display has room for them.
export const STORES: Record<string, Words> = { gun: ['航炮', 'GUN'], pl10: ['霹雳10', 'PL-10'], pl15: ['霹雳15', 'PL-15'], yj83k: ['鹰击83', 'YJ-83K'] }
export const named = (store: string, language: Language): string => (STORES[store] ? say(STORES[store], language) : store.toUpperCase())

// SHIP is the missile for ships, and launch what its launch waits for: the master arm, a
// ship on the radar, or nothing. Guessed, as every cue here is.
export const SHIP = 'yj83k'
export const launch = (f: Flight): Words => (!f.armed ? ['保险', 'SAFE'] : !f.target?.ship ? ['无目标', 'NO SHIP'] : f.weapon?.ready ? ['允许发射', 'LAUNCH'] : ['未允许', 'HOLD'])

export const MODES: Record<Flight['mode'], Words> = { navigation: ['导航', 'NAV'], missile: ['空空', 'A/A'], gun: ['航炮', 'GUN'], ground: ['对海', 'A/S'] }
export const SCANS: Record<Scan, Words> = { search: ['搜索', 'SRCH'], track: ['边扫边跟', 'TWS'], single: ['单目标', 'STT'], close: ['近距', 'ACM'], ground: ['对海', 'SEA'] }
export const ALARMS: Record<Exclude<Flight['alarm'], ''>, Words> = { terrain: ['拉起', 'PULL UP'], missile: ['导弹', 'MISSILE'], gear: ['起落架', 'GEAR'], stall: ['失速', 'STALL'] }
export const KINDS: Record<Kind, Words> = { friend: ['友', 'F'], unknown: ['不明', 'U'], hostile: ['敌', 'H'] }

// CAUTIONS is what each of the game's says on the list of faults.
export const CAUTIONS: Record<Caution, Words> = {
  engine_fire_left: ['左发火警', 'L ENG FIRE'], engine_fire_right: ['右发火警', 'R ENG FIRE'], fuel_fire: ['燃油火警', 'FUEL FIRE'],
  flameout_left: ['左发停车', 'L FLAMEOUT'], flameout_right: ['右发停车', 'R FLAMEOUT'], engine_left: ['左发故障', 'L ENGINE'], engine_right: ['右发故障', 'R ENGINE'],
  generator_left: ['左发电机', 'L GEN'], generator_right: ['右发电机', 'R GEN'], generators: ['双发电机', 'BOTH GEN'], battery: ['蓄电池', 'BATTERY'],
  bleed_left: ['左引气', 'L BLEED'], bleed_right: ['右引气', 'R BLEED'], accumulator_auxiliary: ['辅助动力蓄压', 'APU ACCUM'], accumulator_brake: ['刹车蓄压', 'BRK ACCUM'],
  fuel_low: ['油量低', 'FUEL LOW'], fuel_bingo: ['返航油量', 'BINGO'], fuel_home: ['返航油量不足', 'FUEL HOME'], fuel_leak: ['燃油泄漏', 'FUEL LEAK'],
  flight_controls: ['飞控故障', 'FLT CTRL'], mechanical: ['飞控备份', 'FCS BACKUP'], structure: ['过载超限', 'OVER G'],
  gear_nose: ['前起落架', 'NOSE GEAR'], gear_left: ['左起落架', 'L GEAR'], gear_right: ['右起落架', 'R GEAR'], wing_unlocked: ['机翼未锁', 'WING UNLK'],
  canopy: ['座舱盖', 'CANOPY'], probe: ['受油杆', 'PROBE'], brake_parking: ['停机刹车', 'PARK BRK'], antiskid: ['防滑', 'SKID'], seat: ['座椅保险', 'SEAT SAFE'],
  autopilot: ['自驾断开', 'AUTOPILOT'], computer_one: ['任务机一', 'COMPUTER 1'], computer_two: ['任务机二', 'COMPUTER 2'],
  inertial: ['惯导', 'INS'], position: ['位置', 'POSITION'], satellite: ['卫导', 'SAT NAV'], identification: ['敌我识别', 'IFF'], helmet: ['头盔', 'HELMET'],
  countermeasures: ['干扰弹', 'DISPENSER'], lift: ['升力风扇', 'LIFT FAN'],
}

// ---- writing on the head-up display ----

// STROKES are the characters the glass can write, each a few lines along the middle of
// its strokes (tools/j15t/strokes.py): the outlines the screens fill would be two lines a
// pixel apart. x and y in turn, thousandths of its square, y up from its foot.
export const STROKES = file as unknown as Record<string, number[][]>
const PLACED = new Map<string, number[][]>()

// Run is a stretch of one line of words: letters the glass's font has, or one Chinese
// character as lines, x and y in turn; left is where it starts, all in letters'
// heights.
export type Run = { left: number; letters: string } | { left: number; lines: number[][] }

export const LETTER = 0.6 // a letter's width, of its height, in the displays' font

// runs lays a line of words out and answers how wide it is.
export function runs(words: string): { wide: number; runs: Run[] } {
  const all: Run[] = []
  let at = 0
  for (const part of words.match(/[\u4e00-\u9fff]|[^\u4e00-\u9fff]+/g) ?? []) {
    if (part in STROKES) {
      let made = PLACED.get(part)
      if (!made) PLACED.set(part, (made = STROKES[part].map((line) => line.map((v, k) => (v / 1000 - (k % 2 ? 0.5 : 0)) * SHARE))))
      all.push({ left: at, lines: made })
      at += SHARE
    } else {
      all.push({ left: at, letters: part })
      at += part.length * LETTER
    }
  }
  return { wide: at, runs: all }
}
