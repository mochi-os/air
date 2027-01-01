// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { useEffect, useRef, useState } from 'react'
import { type MessageDescriptor } from '@lingui/core'
import { msg } from '@lingui/core/macro'
import { useLingui } from '@lingui/react'
import { Plural, Trans, useLingui as useLinguiMacro } from '@lingui/react/macro'
import { useFormat } from '@mochi/web'
import { Button } from '@mochi/web/components/ui/button'
import { Slider } from '@mochi/web/components/ui/slider'
import {
  Compass,
  FastForward,
  LogOut,
  Gauge,
  Pause,
  Play,
  Rewind,
  RotateCcw,
  Send,
  Settings as SettingsIcon,
  X,
} from 'lucide-react'
import { advance, wire, type Scope } from '../game/chat'
import { startGame, type GameHandle, type Load } from '../game/engine'
import '../game/game.css'
import { type Join as NetJoin } from '../game/net'
import { clock } from '../lib/clock'
import { type MissionConfig } from '../lib/config'
import { Loading } from './Loading'
import { referable, ReferenceDialog, type Flown } from './Reference'
import { SettingsDialog } from './SettingsDialog'

// HUD strings the engine draws on the 2D canvas, declared in a React module so
// Lingui extracts them; the engine receives a `translate`. Aviation tokens
// (KCAS, FT, NM, kt, IR, G, M, α, THR, CV) stay untranslated. Each key is the
// engine's name for its string, which the message beside it words: in capitals
// for the legends the jet's lights and panels print (the HUD view's stack, the
// cautions), in sentence case for the banners, radio calls and grades.
const HUD_MESSAGES: Record<string, MessageDescriptor> = {
  GUN: msg`GUN`,
  // The frame rate readout's 99th percentile, after its figure; "fps" beside it is a unit
  '1% low': msg`1% low`,
  // The warning under the time compression readout when the machine cannot run
  // the world as fast as the pilot asked: {rate} is the rate it reached, as 41×
  'Slowed to {rate}': msg({ message: 'Slowed to {rate}' }),
  FLARES: msg`FLARES`,
  CHAFF: msg`CHAFF`,
  GEAR: msg`GEAR`,
  HOOK: msg`HOOK`,
  'LIFT FAN': msg`LIFT FAN`,
  // The rest of the configuration stack, which sat untranslated beside GEAR and
  // HOOK while going through the same translate() call (#109). Settled
  // 2026-09-08: what the pilot SETS is localised; deck code words are not (see
  // the note further down).
  PARK: msg`PARK`,
  PROBE: msg`PROBE`,
  CANOPY: msg`CANOPY`,
  'CANOPY LOCKED': msg`Canopy locked`,
  'SEAT SAFE': msg`Seat safe`,
  WINGS: msg`WINGS`,
  'WINGS LOCKED': msg`Wings locked`,
  'SPREAD WINGS': msg`Spread wings`,
  // The braking parachute, called out and not yet let go
  PARACHUTE: msg`PARACHUTE`,
  'SPD BK': msg`SPD BK`,
  'FUEL DUMP': msg`FUEL DUMP`,
  'L ENG SECURED': msg`L ENG SECURED`,
  'R ENG SECURED': msg`R ENG SECURED`,
  // The trim row of the same stack: {pitch} is the pitch trim, a figure in
  // degrees followed by NU or ND, and {roll} the roll trim, a figure followed
  // by RWD or LWD; either may be empty, and the row closes the gap it leaves
  'TRIM {pitch} {roll}': msg({ message: 'TRIM {pitch} {roll}' }),
  // Nose up, after the pitch trim's figure in the trim row
  NU: msg`NU`,
  // Nose down, after the pitch trim's figure in the trim row
  ND: msg`ND`,
  // Right wing down, after the roll trim's figure in the trim row
  RWD: msg`RWD`,
  // Left wing down, after the roll trim's figure in the trim row
  LWD: msg`LWD`,
  // A teams match's running score, on the map and in the HUD view: {score}
  // is the side's total
  'RED {score}': msg({ message: 'Red {score}' }),
  'BLUE {score}': msg({ message: 'Blue {score}' }),
  'WAITING FOR OPPONENT': msg`Waiting for opponent`,
  "FIGHT'S ON": msg`Fight's on`,
  FUEL: msg`FUEL`,
  'BINGO FUEL': msg`BINGO FUEL`,
  'FUEL LO': msg`FUEL LO`,
  INVULNERABLE: msg`INVULNERABLE`,
  REARMED: msg`Rearmed`,
  // The match does not allow the aircraft the pilot chose, so the server gave
  // another
  'AIRCRAFT NOT ALLOWED': msg`Aircraft not allowed in this match`,
  FLAMEOUT: msg`FLAMEOUT`,
  'FUEL FIRE': msg`FUEL FIRE`,
  'ENG FIRE': msg`ENG FIRE`,
  ENG: msg`ENG`,
  'L ENG FIRE': msg`L ENG FIRE`,
  'R ENG FIRE': msg`R ENG FIRE`,
  'L ENG': msg`L ENG`,
  'R ENG': msg`R ENG`,
  'NOSE GEAR': msg`NOSE GEAR`,
  'L GEAR': msg`L GEAR`,
  'R GEAR': msg`R GEAR`,
  'FUEL LEAK': msg`FUEL LEAK`,
  'WING UNLK': msg`WING UNLK`,
  'PARK BRK': msg`PARK BRK`,
  'PROBE UNLK': msg`PROBE UNLK`,
  FCS: msg`FCS`,
  STRUCTURE: msg`STRUCTURE`,
  CRASHED: msg`Crashed`,
  // The death banner (#149). One whole sentence per outcome, with the callsign
  // interpolated rather than concatenated, so a translator can put the name
  // where their language needs it. The bare forms are for a multiplayer death
  // nobody is credited with.
  DESTROYED: msg`Destroyed`,
  'DESTROYED BY {callsign}': msg({ message: 'Destroyed by {callsign}' }),
  COLLIDED: msg`Collided`,
  'COLLIDED WITH {callsign}': msg({ message: 'Collided with {callsign}' }),
  // Flown into the pilotless airframe of a jet whose pilot was killed or
  // ejected, which nobody flies and nobody is credited with
  'COLLIDED WITH A WRECK': msg`Collided with a wreck`,
  // Killed by its own rounds or missile, in a match or mission open to
  // air-to-ground: nobody's kill
  'DESTROYED BY YOUR OWN WEAPON': msg`Destroyed by your own weapon`,
  // The same events in the third person, for the comms log: the banner
  // is gone in three seconds and tells only the pilot who died, so the log
  // carries who did what to whom for everyone still flying. Lower case because
  // the names interpolated into these are people's callsigns, which keep the
  // case their owner chose.
  '{killer} destroyed {victim}': msg({
    message: '{killer} destroyed {victim}',
  }),
  '{victim} collided with {other}': msg({
    message: '{victim} collided with {other}',
  }),
  '{victim} collided with a wreck': msg({
    message: '{victim} collided with a wreck',
  }),
  '{victim} crashed': msg({ message: '{victim} crashed' }),
  // A ship, by her name, put out of action or sunk; by nobody when it came of
  // no player's hit
  '{killer} sank {victim}': msg({ message: '{killer} sank {victim}' }),
  '{killer} put {victim} out of action': msg({
    message: '{killer} put {victim} out of action',
  }),
  '{victim} sank': msg({ message: '{victim} sank' }),
  '{victim} is out of action': msg({ message: '{victim} is out of action' }),
  '{victim} was destroyed by their own weapon': msg({
    message: '{victim} was destroyed by their own weapon',
  }),
  // The launch prompt on the catapult: {key} is the key the player has bound
  // to the launch, as its cap is labelled (ENTER by default)
  'PRESS {key} TO LAUNCH': msg({ message: 'Press {key} to launch' }),
  LIGHTS: msg`LIGHTS`,
  'RUN UP ENGINE': msg`Run up engine`,
  '1 WIRE': msg`1 wire`,
  '2 WIRE': msg`2 wire`,
  '3 WIRE': msg`3 wire`,
  OK: msg({ message: 'OK', context: 'landing grade' }),
  FAIR: msg`Fair`,
  'NO-GRADE': msg`No grade`,
  CUT: msg`Cut`,
  BOLTER: msg`Bolter`,
  'WAVE OFF': msg`Wave off`,
  'DECK POSITION SAVED': msg`Deck position saved`,
  'TACTICAL MAP': msg`Tactical map`,
  'NO TARGET': msg`No target`,
  'NO WEAPON IN FLIGHT': msg`No weapon in flight`,
  // The weapon view's caption (#310), after the missile's designation and its
  // time of flight: the round has flown its whole battery, its guidance and
  // fuse dead, and falls on harmless.
  SPENT: msg({ message: 'Spent', context: 'missile' }),
  // The tactical map's close prompt: {key} is the key the player has bound to
  // the map, as its cap is labelled (M by default)
  '{key} to close': msg({ message: '{key} to close' }),
  'CONNECTION FAILED': msg`Connection failed`,
  'FLIGHT CORE FAILED': msg`Flight core failed`,
  // Head tracking that did not start: the camera declined, the tracker's own
  // failure, or the browser's message, which stays in the browser's words
  'Head tracking cancelled': msg`Head tracking cancelled`,
  'Head tracking failed': msg`Head tracking failed`,
  'Head tracking failed: {error}': msg({ message: 'Head tracking failed: {error}' }),
  'SESSION ENDED': msg`Session ended`,
  // The match server dropped this player, having heard nothing from the game
  'NO RESPONSE': msg`Disconnected: no response from your game`,
  'MUTUAL KILL': msg`Mutual kill`,
  KILL: msg`Kill`,
  EJECTED: msg`Ejected`,
  // An aircraft's own parachute, which lets the whole aircraft down with its
  // pilot aboard: the notice as it is pulled, the refusal while the handle's
  // safety pin is in, and how the flight ended
  'PARACHUTE OUT': msg`Parachute`,
  'PARACHUTE PINNED': msg`Parachute safety pin in`,
  'DOWN BY PARACHUTE': msg`Down by parachute`,
  '{victim} came down by parachute': msg({ message: '{victim} came down by parachute' }),
  'JETTISON: GEAR': msg`Jettison: gear`,
  'NO TANKS': msg`No tanks`,
  'EMERG JETT': msg`Emergency jettison`,
  'MASTER ARM SAFE': msg`Master arm safe`,
  'DISPENSER OFF': msg`Dispenser off`,
  'PILOT DOWN': msg`Pilot down`,
  WINS: msg`wins`,
  JOINED: msg`joined`,
  LEFT: msg`left`,
  // Wingman brevity calls (#139) — the caller's name stays verbatim, the call
  // words localise (unlike the annunciators above, these are radio speech).
  ENGAGED: msg`Engaged`,
  'BREAK RIGHT': msg`Break right`,
  'BREAK LEFT': msg`Break left`,
  MISSILE: msg`Missile`,
  // The comms log's team-chat prefix (#84) and its server-wide chat prefix.
  TEAM: msg`Team`,
  EVERYONE: msg`Everyone`,
  // The flavour radio tier (#146) — log-only calls.
  TALLY: msg`Tally`,
  REJOINING: msg`Rejoining`,
  // The controller's picture at a BVR start (#196): AWACS stays verbatim as a
  // callsign does, BRAA as brevity's own acronym; the words and the aspect
  // localise.
  'SINGLE GROUP BRAA {bearing}/{range}, {altitude} THOUSAND, {aspect}': msg({
    message: 'Single group BRAA {bearing}/{range}, {altitude} thousand, {aspect}',
  }),
  HOT: msg({ message: 'hot', context: 'aspect' }),
  FLANK: msg({ message: 'flank', context: 'aspect' }),
  BEAM: msg({ message: 'beam', context: 'aspect' }),
  DRAG: msg({ message: 'drag', context: 'aspect' }),
  // The radio menu (#323): its title and its one call, which the pilot's own
  // line to AWACS says too.
  RADIO: msg`Radio`,
  'BOGEY DOPE': msg`Bogey dope`,
  // The carrier recovery's calls (#205, CV NATOPS and CNATRA P-816): Marshal's
  // answer to the check-in, then Case III's exchange to the ball. Controller
  // callsigns (Marshal, Approach, Paddles) stay verbatim like player callsigns,
  // as do BRC and CV-1, and Marshal as the pilot's check-in addresses him; the
  // call words localise, same rule as the wingman brevity calls above. A call
  // that follows the addressee's callsign and a comma begins in lower case.
  'MARSHAL, {radial} FOR {range}, ANGELS {angels}, STATE {state}': msg({
    message: 'Marshal, {radial} for {range}, angels {angels}, state {state}',
  }),
  'CASE I, BRC {brc}, ALTIMETER {altimeter}': msg({
    message: 'Case I, BRC {brc}, altimeter {altimeter}',
  }),
  'CASE II, BRC {brc}, ALTIMETER {altimeter}': msg({
    message: 'Case II, BRC {brc}, altimeter {altimeter}',
  }),
  'CASE III RECOVERY, CV-1 APPROACH': msg`Case III recovery, CV-1 approach`,
  'MARSHAL ON THE {radial}, {range}, ANGELS {angels}': msg({
    message: 'Marshal on the {radial}, {range}, angels {angels}',
  }),
  'EXPECTED APPROACH TIME {time}': msg({
    message: 'Expected approach time {time}',
  }),
  'EXPECTED FINAL BEARING {bearing}, EXPECTED APPROACH TIME {time}': msg({
    message: 'Expected final bearing {bearing}, expected approach time {time}',
  }),
  'APPROACH BUTTON {button}, ALTIMETER {altimeter}': msg({
    message: 'Approach button {button}, altimeter {altimeter}',
  }),
  'COMMENCING, {altimeter}, STATE {state}': msg({
    message: 'Commencing, {altimeter}, state {state}',
  }),
  EARLY: msg`early`,
  LATE: msg`late`,
  'SWITCH APPROACH, BUTTON {button}': msg({
    message: 'switch approach, button {button}',
  }),
  'CHECKING IN, STATE {state}': msg({ message: 'Checking in, state {state}' }),
  'FINAL BEARING {bearing}': msg({ message: 'final bearing {bearing}' }),
  PLATFORM: msg`Platform`,
  'SAY NEEDLES': msg`say needles`,
  'FLY UP': msg`Fly up`,
  'FLY DOWN': msg`Fly down`,
  'FLY LEFT': msg`fly left`,
  'FLY RIGHT': msg`fly right`,
  ON: msg({ message: 'On', context: 'needle' }),
  // The localiser's needle centred, after the glideslope's in the readback
  on: msg({ message: 'on', context: 'needle' }),
  'FLY YOUR NEEDLES': msg`fly your needles`,
  '¾ MILE, CALL THE BALL': msg`¾ mile, call the ball`,
  // An air tanker's crew, over the radio, to a jet that comes to take fuel in
  // flight. Each follows the crew's callsign and a colon, so it begins in lower
  // case. A hose is one of the two that trail from the tanker's wings, each with
  // a basket the jet flies its probe into; the boom is the rigid pipe under its
  // tail, which the crew fly into the jet. Contact is the two joined.
  // Where the tanker is, to a jet far away that is looking for it: its altitude
  // (20,000 ft) and speed (275 kt), then the compass bearing (040°) the pilot
  // finds it on, as seen from the jet, and how far off it is (30 NM)
  'AT {altitude}, {speed}, BEARING {bearing} FROM YOU, {distance}': msg({
    message: 'at {altitude}, {speed}, bearing {bearing} from you, {distance}',
  }),
  // Come up beside the tanker
  'CLEARED TO JOIN': msg`cleared to join`,
  // Wait beside the tanker's left wing
  'HOLD ON THE LEFT WING': msg`hold on the left wing`,
  // Move to just behind the hose, or the boom, named
  'CLEARED ASTERN, LEFT HOSE': msg`cleared astern, left hose`,
  'CLEARED ASTERN, RIGHT HOSE': msg`cleared astern, right hose`,
  'CLEARED ASTERN, BOOM': msg`cleared astern, boom`,
  // Stay just behind it: the tanker is in a turn, or about to begin one
  'HOLD ASTERN, TANKER TURNING': msg`hold astern, tanker turning`,
  // You may now join
  'CLEARED CONTACT': msg`cleared contact`,
  // The jet and the hose, or the boom, have joined
  CONTACT: msg({ message: 'contact', context: 'tanker crew' }),
  // The jet is full: draw back out of the basket, or off the boom
  DISCONNECT: msg({ message: 'disconnect', context: 'tanker crew' }),
  // Cross to the tanker's right wing; {fuel} is how much fuel the jet has been given, with its unit: 8,400 lb
  'MOVE TO THE RIGHT WING, {fuel} PASSED': msg({ message: 'move to the right wing, {fuel} passed' }),
  'CLEARED TO LEAVE': msg`cleared to leave`,
  // An emergency: get away from the tanker at once
  'BREAKAWAY, BREAKAWAY, BREAKAWAY': msg`breakaway, breakaway, breakaway`,
  // The tanker itself is damaged and flies home, so it gives no more fuel
  'WE ARE HIT, LEAVING STATION': msg`we are hit, leaving station`,
  // Which way the jet must move, from the crewman who flies the boom; {feet}
  // is how many feet
  'FORWARD {feet}': msg({ message: 'forward {feet}', context: 'tanker crew' }),
  'BACK {feet}': msg({ message: 'back {feet}', context: 'tanker crew' }),
  'UP {feet}': msg({ message: 'up {feet}', context: 'tanker crew' }),
  'DOWN {feet}': msg({ message: 'down {feet}', context: 'tanker crew' }),
  'LEFT {feet}': msg({ message: 'left {feet}', context: 'tanker crew' }),
  'RIGHT {feet}': msg({ message: 'right {feet}', context: 'tanker crew' }),
  // Stay exactly there
  STEADY: msg({ message: 'steady', context: 'tanker crew' }),
  // You are closing on the hose, or the boom, too fast
  'SLOW YOUR CLOSURE': msg`slow your closure`,
  // Go back to just behind the hose, or the boom, and try again
  'RETURN ASTERN': msg`return astern`,
  // It can give no more fuel, or is broken
  'UNABLE, LEFT HOSE': msg`unable, left hose`,
  'UNABLE, RIGHT HOSE': msg`unable, right hose`,
  'UNABLE, BOOM': msg`unable, boom`,
  // The jet's own probe has snapped off, so it can take no more fuel
  // from a tanker
  'PROBE BROKEN': msg`Probe broken`,
  // ball / Clara / auto are deliberately absent, and are the ONLY deliberate
  // absences: the ball-call code words are spoken verbatim on every deck, and it
  // is the surrounding call that localises. The type name (aircraft.ts spoken)
  // and Roger are never passed to translate(): they are spoken verbatim too.
  // Everything else the HUD passes to translate() belongs in this catalog --
  // cautions and configuration included (#109/#110). A comment here used to
  // claim the annunciators were deliberately absent while all four sat eleven
  // lines above, translated; if a string is meant to read English, leave it out
  // of translate() rather than out of the catalog, where a miss is silent.
}

export function GameCanvas({
  config,
  join = null,
  onExit,
  onConfigChange,
  onConfig,
  onAgain,
  replay = null,
}: {
  config?: MissionConfig
  join?: NetJoin | null
  replay?: string | null // a stored recording to watch flown back, instead of a mission
  onExit?: () => void
  onConfigChange?: (config: MissionConfig) => void
  onConfig?: (partial: Record<string, number | string>) => void
  onAgain?: () => void // remount a fresh mission after this one ended at a crash (#240)
}) {
  const stageRef = useRef<HTMLCanvasElement>(null)
  const handleRef = useRef<GameHandle | null>(null)
  const configRef = useRef(config)
  configRef.current = config
  const onConfigChangeRef = useRef(onConfigChange)
  onConfigChangeRef.current = onConfigChange
  // the engine captures its callbacks once at startGame; the ref keeps the
  // latest closure live across re-renders (config identity changes per render)
  const onConfigRef = useRef(onConfig)
  onConfigRef.current = onConfig
  const chatRef = useRef<HTMLInputElement>(null)
  const [menu, setMenu] = useState(false)
  const [settings, setSettings] = useState(false)
  const [settingsTab, setSettingsTab] = useState('general')
  // The speeds reference: the jet the menu opened over, which says whether the
  // menu offers it, and the jet it was opened for, read afresh (a match flies on)
  const [flown, setFlown] = useState<Flown | null>(null)
  const [reference, setReference] = useState<Flown | null>(null)
  // Unmount is not the pilot leaving. stop() ends through the engine's own
  // exit_match, which logs the flight and its recording and THEN reports
  // onExit — so the keyed remount behind Fly again had the
  // OUTGOING mission tell the route to leave the game, and the fresh mission
  // was torn down the frame after it began loading its map. Only the
  // cleanup-borne call is swallowed; the menu's Exit mission runs
  // handle.exit() itself and still reports.
  const closingRef = useRef(false)
  const menuRef = useRef<HTMLDivElement>(null)
  // The mission ended at a crash (#240): the engine reports how, and the menu
  // becomes the end-of-mission surface — outcome line, Fly again, no Resume.
  // A replay's clock, read from the engine a few times a second for the
  // controls: seconds in, seconds long, and whether it is paused.
  const [timeline, setTimeline] = useState<{
    clock: number
    duration: number
    held: boolean
    compressed: boolean
    following: boolean
  } | null>(null)
  useEffect(() => {
    if (!replay) return
    const read = () => setTimeline(handleRef.current?.timeline() ?? null)
    const timer = setInterval(read, 200)
    return () => clearInterval(timer)
  }, [replay])
  // seek moves the replay and shows the new moment at once, not a tick later.
  const seek = (seconds: number) => {
    handleRef.current?.seek(seconds)
    setTimeline(handleRef.current?.timeline() ?? null)
  }
  const [over, setOver] = useState<{
    fate: string
    struck: number
    seconds: number
  } | null>(null)
  const [chat, setChat] = useState<Scope | null>(null) // the open chat prompt's scope, null when closed
  const { t } = useLinguiMacro()
  const hudRef = useRef<HTMLCanvasElement>(null)
  const mapRef = useRef<HTMLCanvasElement>(null)
  const framerateRef = useRef<HTMLDivElement>(null)
  // The loading page, shown from mount until the engine reports the flight
  // open (onLoading's null); its bar empty until the engine's first report
  const [load, setLoad] = useState<Load>({ progress: 0 })

  // Keep the active i18n in a ref so the (mount-once) engine always resolves HUD
  // text against the current locale without remounting.
  const { i18n } = useLingui()
  const i18nRef = useRef(i18n)
  i18nRef.current = i18n
  const { formatNumber } = useFormat()
  const formatRef = useRef(formatNumber)
  formatRef.current = formatNumber

  useEffect(() => {
    // A message of the engine's own by its English, or one an aircraft's cockpit
    // gives by its descriptor (station.ts names)
    const translate = (
      text: string | MessageDescriptor,
      values?: Record<string, unknown>
    ) => {
      const descriptor = typeof text === 'string' ? HUD_MESSAGES[text] : text
      return descriptor
        ? i18nRef.current._(values ? { ...descriptor, values } : descriptor)
        : String(text)
    }
    let game: GameHandle
    try {
      game = startGame({
        stage: stageRef.current!,
        hud: hudRef.current!,
        map: mapRef.current!,
        framerate: framerateRef.current!,
        config,
        join,
        onExit: () => {
          if (!closingRef.current) onExit?.()
        },
        onConfig: (partial: Record<string, number | string>) =>
          onConfigRef.current?.(partial),
        onMenu: () => setMenu((open) => !open), // Esc toggles the popup (#84)
        onOver: (result: { fate: string; struck: number; seconds: number }) => {
          setOver(result)
          setMenu(true)
        },
        onChat: (scope) => setChat(scope as Scope),
        onLoading: setLoad,
        replay,
        translate,
        figure: (value, decimals) => formatRef.current(value, decimals),
      })
    } catch (error) {
      // The engine constructor throws where WebGL 2 is missing (#55): return
      // to the menu, whose graphics banner names the culprit, instead of
      // crashing into the route's generic error page.
      console.error('engine failed to start', error)
      onExit?.()
      return
    }
    handleRef.current = game
    return () => {
      closingRef.current = true
      game.stop()
    }
    // Mount once; config is captured at launch (a new mission remounts via key).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Once the mission has ended the menu is MODAL: there is nothing behind it
  // but the frozen fireball, so any dismissal (Esc, the settings detour's
  // return) reopens it rather than stranding the player in a held world.
  useEffect(() => {
    if (over && !menu) setMenu(true)
  }, [over, menu])

  // The popup pauses single player; a multiplayer server flies on regardless.
  useEffect(() => {
    if (!join) handleRef.current?.pause(menu)
  }, [menu, join])

  // Close the chat prompt, dropping any unsent words: the X and Send end here.
  // Escape is not the prompt's: it means the menu, here as everywhere, so the
  // browser's own use of it in fullscreen has nothing to collide with.
  const dismiss = () => {
    if (chatRef.current) chatRef.current.value = ''
    setChat(null)
  }

  // Escape in browser fullscreen is the browser's as well as the page's: it
  // leaves fullscreen AND delivers the key. Losing fullscreen therefore OPENS
  // the menu popup — set, not toggled, so it converges with the key's own
  // arrival whichever of the two fires first. An open chat prompt is left as
  // it is under the menu and gets the keyboard back on Resume. An Escape that
  // closed the game's radio menu opens nothing (#335).
  useEffect(() => {
    const fell = () => {
      if (!document.fullscreenElement && !handleRef.current?.escape()) setMenu(true)
    }
    document.addEventListener('fullscreenchange', fell)
    return () => document.removeEventListener('fullscreenchange', fell)
  }, [])

  // The prompt takes the keyboard when it opens, and again when a menu that
  // covered it closes.
  useEffect(() => {
    if (chat != null && !menu) chatRef.current?.focus()
  }, [chat, menu])

  // The pause menu is a modal surface, so it takes focus when it opens: without
  // this the keyboard stayed on the canvas and the menu could only be worked
  // with the mouse.
  useEffect(() => {
    if (menu) menuRef.current?.focus()
    setFlown(menu ? (handleRef.current?.reference() ?? null) : null)
  }, [menu])

  // A dialog is open over the paused mission: keep the keyboard away from the
  // engine without taking it away from the dialog. The engine listens on
  // window in the BUBBLE phase, which is the last hop of every real key event,
  // so stopping at document-bubble fences the jet while Escape (Radix listens
  // at document-capture), the tab strip's arrow keys and the sliders all still
  // see their event. Stopping at window-capture instead, as this first did,
  // fenced the dialog too. The pad path replays its binds by dispatching
  // straight AT window (engine.ts), which never travels through document —
  // that one needs the window listener, and only for events window itself is
  // the target of.
  //
  // The fence comes down only once the key that closed the dialog has finished
  // its journey: Radix closes it at document-capture, React commits that and
  // runs this cleanup before the key reaches document-bubble, and the Escape
  // went on to the engine, which closed the pause menu under the dialog too.
  const dialog = settings || reference !== null
  useEffect(() => {
    if (!dialog) return
    const fence = (e: KeyboardEvent) => e.stopPropagation()
    const padFence = (e: KeyboardEvent) => {
      if (e.target === window) e.stopPropagation()
    }
    document.addEventListener('keydown', fence)
    document.addEventListener('keyup', fence)
    window.addEventListener('keydown', padFence, { capture: true })
    window.addEventListener('keyup', padFence, { capture: true })
    return () => {
      window.setTimeout(() => {
        document.removeEventListener('keydown', fence)
        document.removeEventListener('keyup', fence)
        window.removeEventListener('keydown', padFence, { capture: true })
        window.removeEventListener('keyup', padFence, { capture: true })
      })
    }
  }, [dialog])

  const send = () => {
    const words = chatRef.current?.value.trim()
    if (words && chat != null) {
      const carried = wire(chat)
      if (carried) handleRef.current?.chat(words, carried)
      else handleRef.current?.say(words)
    }
    dismiss()
  }

  return (
    <div className='air-game'>
      <canvas id='stage' ref={stageRef} tabIndex={0} />
      <canvas id='hud' ref={hudRef} />
      <canvas id='map' ref={mapRef} />
      <div id='framerate' ref={framerateRef}>
        <div />
        <div className='warning' />
      </div>
      {replay && timeline && !menu && (
        <div className='fixed bottom-6 left-1/2 z-30 flex w-[min(46rem,calc(100vw-2rem))] -translate-x-1/2 items-center gap-1 rounded border border-white/30 bg-black/70 px-2 py-1 text-white'>
          <button
            type='button'
            aria-label={t`Back 5 seconds`}
            title={t`Back 5 seconds`}
            className='rounded p-1.5 text-white/80 hover:text-white'
            onClick={() => seek(timeline.clock - 5)}
          >
            <Rewind className='size-4' />
          </button>
          <button
            type='button'
            aria-label={
              timeline.held
                ? t({ message: 'Play', context: 'recording' })
                : t({ message: 'Pause', context: 'recording' })
            }
            title={
              timeline.held
                ? t({ message: 'Play', context: 'recording' })
                : t({ message: 'Pause', context: 'recording' })
            }
            className='rounded p-1.5 text-white/80 hover:text-white'
            onClick={() => {
              handleRef.current?.hold(!timeline.held)
              setTimeline(handleRef.current?.timeline() ?? null)
            }}
          >
            {timeline.held ? (
              <Play className='size-4' />
            ) : (
              <Pause className='size-4' />
            )}
          </button>
          <button
            type='button'
            aria-label={t`Forward 5 seconds`}
            title={t`Forward 5 seconds`}
            className='rounded p-1.5 text-white/80 hover:text-white'
            onClick={() => seek(timeline.clock + 5)}
          >
            <FastForward className='size-4' />
          </button>
          {timeline.compressed && (
            // the pilot compressed time on this flight: play it back at their rate, or in real time
            <button
              type='button'
              aria-label={t`Follow time compression`}
              aria-pressed={timeline.following}
              title={t`Follow time compression`}
              className={
                timeline.following
                  ? 'rounded p-1.5 text-white'
                  : 'rounded p-1.5 text-white/50 hover:text-white'
              }
              onClick={() => {
                handleRef.current?.follow(!timeline.following)
                setTimeline(handleRef.current?.timeline() ?? null)
              }}
            >
              <Gauge className='size-4' />
            </button>
          )}
          <span className='px-2 font-mono text-xs whitespace-nowrap tabular-nums'>
            {clock(timeline.clock)} / {clock(timeline.duration)}
          </span>
          <Slider
            aria-label={t`Playback position`}
            className='mx-2 flex-1'
            min={0}
            // Rounded up to a whole step, so the slider's end is the
            // recording's end (the seek clamps to it) and not a step short.
            max={Math.max(Math.ceil(timeline.duration * 10) / 10, 0.1)}
            step={0.1}
            value={[timeline.clock]}
            onValueChange={([seconds]) => seek(seconds)}
          />
          <button
            type='button'
            aria-label={t`Exit play`}
            title={t`Exit play`}
            className='rounded p-1.5 text-white/80 hover:text-white'
            onClick={() => handleRef.current?.exit()}
          >
            <X className='size-4' />
          </button>
        </div>
      )}
      {chat != null && (
        <div className='fixed top-56 left-10 z-30 flex items-center rounded border border-white/30 bg-black/70 font-mono'>
          <span className='border-r border-white/20 px-2 py-1 text-xs text-amber-200'>
            {chat === 'team' ? (
              <Trans>Team</Trans>
            ) : chat === 'match' ? (
              <Trans>Match</Trans>
            ) : (
              <Trans>Everyone</Trans>
            )}
          </span>
          <input
            ref={chatRef}
            maxLength={200}
            placeholder={
              chat === 'team'
                ? t`Message your team`
                : chat === 'match'
                  ? t`Message the match`
                  : t`Message everyone on the server`
            }
            className='w-96 bg-transparent px-2 py-1 text-sm text-white outline-none placeholder:text-white/40'
            onKeyDown={(e) => {
              e.stopPropagation()
              const chord = (e.shiftKey ? 'Shift+' : '') + e.code // the engine's own chord, so a remapped chat key still steers the prompt
              if (
                handleRef.current &&
                (chord === handleRef.current.key('chat') ||
                  chord === handleRef.current.key('shout'))
              ) {
                e.preventDefault() // the key steers the scope, it types nothing
                setChat(
                  advance(
                    chat,
                    handleRef.current.scope() === 'team',
                    chord === handleRef.current.key('shout')
                  )
                )
                return
              }
              if (e.key === 'Enter') send() // words or none, the prompt closes
              if (e.key === 'Escape') setMenu(true) // the menu over the prompt, set not toggled, as losing fullscreen opens it
            }}
          />
          <button
            type='button'
            aria-label={t`Close`}
            className='px-2 py-1 text-white/70 hover:text-white'
            onClick={dismiss}
          >
            <X className='size-4' />
          </button>
        </div>
      )}
      {load && (
        <Loading
          mode={replay ? 'replay' : join ? 'match' : 'flight'}
          progress={'progress' in load ? load.progress : undefined}
          failure={'failure' in load ? load.failure : null}
          onExit={onExit}
        />
      )}
      {/* A failed load is the page's alone: nothing behind it to resume */}
      {menu && !(load && 'failure' in load) && (
        <div className='fixed inset-0 z-40 flex items-center justify-center bg-black/40'>
          {/* Same visual language as the front page: card surface, solid primary,
              outline secondaries, leading icons. */}
          <div
            ref={menuRef}
            tabIndex={-1}
            role='dialog'
            aria-modal='true'
            aria-label={over ? t`Mission over` : t`Paused`}
            // Tab is bound to weapon select, Space to the trigger: tabbing
            // through this menu fired the jet in a match that flies on behind
            // it. Every key but Escape stops here, and Escape is the one the
            // engine needs — it is what closes this menu.
            //
            // KEYUP is deliberately NOT stopped. The engine holds a set of
            // pressed keys and clears each one on its keyup; a key held when
            // the menu opened releases into this menu, so swallowing that
            // keyup left the engine believing it was still down and resumed
            // flight with a stuck control. Nothing is lost by letting it
            // through: the keydown never reached the engine, so there is
            // nothing there to delete.
            onKeyDown={(e) => {
              if (e.key === 'Escape') return
              if (e.key === 'Tab') {
                e.preventDefault()
                const stops = Array.from(
                  menuRef.current?.querySelectorAll<HTMLElement>(
                    'button:not([disabled])'
                  ) ?? []
                )
                if (stops.length) {
                  // Focus sits on the container itself until the first Tab, and
                  // indexOf returns -1 for it: forward starts at the first
                  // button, back at the LAST one, which the plain modulo turned
                  // into the second to last.
                  const at = stops.indexOf(
                    document.activeElement as HTMLElement
                  )
                  const next =
                    at < 0
                      ? e.shiftKey
                        ? stops.length - 1
                        : 0
                      : (at + (e.shiftKey ? -1 : 1) + stops.length) %
                        stops.length
                  stops[next].focus()
                }
              }
              e.stopPropagation()
            }}
            className='bg-background flex w-72 flex-col gap-2 rounded-lg border p-4 shadow-lg outline-none'
          >
            {over && (
              <div className='mb-1 text-center'>
                <p className='text-base font-medium'>
                  {over.fate === 'pilot' ? (
                    <Trans>Pilot killed</Trans>
                  ) : over.fate === 'eject' ? (
                    <Trans>Ejected</Trans>
                  ) : over.fate === 'parachute' ? (
                    <Trans>Down by parachute</Trans>
                  ) : over.fate === 'fire' ? (
                    <Trans>Destroyed by fire</Trans>
                  ) : over.fate === 'sea' ? (
                    <Trans>Flew into the sea</Trans>
                  ) : over.fate === 'midair' ? (
                    <Trans>Midair collision</Trans>
                  ) : over.fate === 'battle' || over.fate === 'missile' ? (
                    <Trans>Shot down</Trans>
                  ) : over.fate === 'self' ? (
                    <Trans>Destroyed by your own weapon</Trans>
                  ) : (
                    <Trans>Crashed</Trans>
                  )}
                </p>
                <p className='text-muted-foreground text-sm'>
                  {over.struck > 0 && (
                    <>
                      <Plural
                        value={over.struck}
                        one='# round taken'
                        other='# rounds taken'
                      />
                      {' · '}
                    </>
                  )}
                  {clock(over.seconds)}
                </p>
              </div>
            )}
            {over ? (
              <Button
                className='h-12 justify-start text-base'
                onClick={() => {
                  setOver(null)
                  onAgain?.()
                }}
              >
                <RotateCcw className='size-4' />
                <Trans>Fly again</Trans>
              </Button>
            ) : (
              <Button
                className='h-12 justify-start text-base'
                onClick={() => {
                  setMenu(false)
                  document.documentElement.requestFullscreen?.().catch(() => {}) // back to fullscreen flight; the click is the gesture
                }}
              >
                <Play className='size-4' />
                <Trans>Resume</Trans>
              </Button>
            )}
            {join && (
              <Button
                type='button'
                variant='outline'
                className='h-12 justify-start text-base'
                onClick={() => {
                  setMenu(false)
                  setChat((handleRef.current?.scope() ?? 'match') as Scope)
                }}
              >
                <Send className='size-4' />
                <Trans>Send chat</Trans>
              </Button>
            )}
            <Button
              type='button'
              variant='outline'
              className='h-12 justify-start text-base'
              onClick={() => setSettings(true)}
            >
              {/* Tuning over the PAUSED, visible scene is the best place to do
                  it — the graphics knobs apply against the frame you are
                  looking at. The dialog fences input while open so a rebind
                  cannot reach the jet (in a match it keeps flying). */}
              <SettingsIcon className='size-4' />
              <Trans>Settings</Trans>
            </Button>
            {referable(flown) && (
              <Button
                type='button'
                variant='outline'
                className='h-12 justify-start text-base'
                onClick={() => setReference(handleRef.current?.reference() ?? flown)}
              >
                <Compass className='size-4' />
                <Trans>Reference</Trans>
              </Button>
            )}
            <Button
              type='button'
              variant='outline'
              className='h-12 justify-start text-base'
              onClick={() => {
                // No confirmation: exiting SAVES the flight to the log, so there
                // is nothing to lose.
                setMenu(false)
                handleRef.current?.exit()
              }}
            >
              <LogOut className='size-4' />
              {/* A MISSION is yours to leave; a MATCH continues without you. */}
              {join ? (
                <Trans>Exit match</Trans>
              ) : replay ? (
                <Trans>Exit play</Trans>
              ) : (
                <Trans>Exit mission</Trans>
              )}
            </Button>
          </div>
        </div>
      )}
      {referable(reference) && (
        <ReferenceDialog
          flown={reference}
          onClose={() => {
            setReference(null)
            requestAnimationFrame(() => menuRef.current?.focus())
          }}
        />
      )}
      {settings && (
        <SettingsDialog
          open={settings}
          onClose={() => {
            setSettings(false)
            // Apply graphics changes to the frozen frame behind the menu.
            // resume() ends by focusing the canvas, which would hand the
            // keyboard to the jet while the pause menu is still the thing on
            // screen — take it straight back.
            handleRef.current?.resume(configRef.current)
            requestAnimationFrame(() => menuRef.current?.focus())
          }}
          config={configRef.current!}
          onChange={onConfigChangeRef.current!}
          tab={settingsTab}
          onTabChange={setSettingsTab}
        />
      )}
    </div>
  )
}
