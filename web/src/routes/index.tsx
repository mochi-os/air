// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { createFileRoute } from '@tanstack/react-router'
import { useLingui } from '@lingui/react/macro'
import {
  cn,
  LazyBoundary,
  shellSetTitle,
  toast,
  useShellImmersive,
} from '@mochi/web'
import { MissionSetup } from '../components/MissionSetup'
import { audio_gesture } from '../game/audio'
import { warm } from '../game/library'
import { type Join as NetJoin } from '../game/net'
import { preload } from '../game/preload'
import { useMissionConfig } from '../lib/config-store'

// The engine and three.js are by far the largest chunk air ships (1,094 kB
// raw). Keep it lazy: imported statically it lands in the MENU's chunk. It is
// warmed in the same effect that starts the asset downloads.
//
// engine records whether the chunk itself arrived. The boundary further down
// catches any render error in the canvas subtree, not only a missing module,
// and the two want different words: one never started, the other stopped.
let engine: 'pending' | 'ready' | 'failed' = 'pending'

const GameCanvas = lazy(() =>
  import('../components/GameCanvas').then(
    (m) => {
      engine = 'ready'
      return { default: m.GameCanvas }
    },
    (error) => {
      engine = 'failed'
      throw error
    }
  )
)

// Holding is the screen while the game's code loads: the pointer hidden unless the mouse moved within the last two
// seconds, as on the game's own loading screen (engine.ts pointer_hidden, POINTER_IDLE).
const IDLE = 2000 // ms of stillness before the pointer hides again
function Holding() {
  const [moving, setMoving] = useState(false)
  const timer = useRef(0)
  useEffect(() => () => window.clearTimeout(timer.current), [])
  const moved = () => {
    setMoving(true)
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => setMoving(false), IDLE)
  }
  return (
    <div
      className={cn('fixed inset-0 z-20 bg-[#0a1412]', !moving && 'cursor-none')}
      onPointerMove={moved}
    />
  )
}

// The Settings tabs are COMPONENT state, not a route: inside the shell iframe
// every URL change relays a navigation to the parent, stacking a history entry
// per click (#77).
type SetupTab =
  | 'general'
  | 'graphics'
  | 'sound'
  | 'controls'
  | 'keys' /* #57 parked: | 'head' */ // the Settings dialog's tabs (#77): mission, weather and the log became their own surfaces

// Inside the menu shell the top window owns the browser tab; without this it
// stays titled "Mochi" no matter what the app's own index.html says.
function useTabTitle() {
  useEffect(() => {
    shellSetTitle('Air')
    // Start the big asset downloads (models + flight core) while the player is
    // still in the menu: by the time they start a mission the loading screen
    // usually costs nothing, and the engine joins these same in-flight fetches.
    preload()
    void warm() // and parse them in the background as they land: the loadout dialog and the flight take their models from the library instead of parsing on open
    // The same idea for the engine's own chunk, now that it is lazy: fetched
    // AFTER the menu has painted rather than before, so it costs the first
    // render nothing and is warm by the time Fly is pressed.
    // Caught, not bare: a warm-up nobody is waiting on still reports an
    // unhandled rejection when the fetch drops, and the lazy() above records
    // the same failure for the boundary that does act on it.
    void import('../components/GameCanvas').catch(() => {})
  }, [])
}

function enterFullscreen() {
  // Requires the shell to grant the iframe allow="fullscreen"; a no-op (caught)
  // if the browser declines. Must be called from a user gesture.
  document.documentElement.requestFullscreen?.().catch(() => {})
}
function exitFullscreen() {
  if (document.fullscreenElement) document.exitFullscreen?.().catch(() => {})
}

// Menu ↔ game state machine. Once a mission starts the game stays mounted and
// alive; Escape pauses it and overlays the menu (Resume / Exit). "In flight"
// (game running, menu hidden) hides the Mochi shell chrome and goes fullscreen.
function Index() {
  const { t } = useLingui()
  const [config, setConfig, settled] = useMissionConfig()
  const [join, setJoin] = useState<NetJoin | null>(null)
  const developer =
    typeof window !== 'undefined' &&
    new URLSearchParams(window.location.search).get('developer') === '1'
  const fly =
    developer && new URLSearchParams(window.location.search).has('fly') // dev/screenshot hook: ?developer=1&fly=1 skips the menu straight into a mission with saved config (#105: all hooks live behind developer mode)
  const [started, setStarted] = useState(fly)
  const [menuOpen, setMenuOpen] = useState(!fly)
  const [gameKey, setGameKey] = useState(0)

  const [tab, setTab] = useState<SetupTab>('general')

  const inFlight = started && !menuOpen

  // Hide the shell chrome while in flight; the hook's heartbeat lets the shell
  // restore it automatically if air crashes or is closed.
  useShellImmersive(inFlight)
  useTabTitle()

  const enterFlight = () => {
    // Arm the audio context HERE, synchronously inside the click dispatch
    // (#55): a resume in a genuine event handler always satisfies the autoplay
    // policy, and a HOTAS-only pilot fires no DOM events at all once flying.
    audio_gesture()
    setMenuOpen(false)
    enterFullscreen()
  }
  const leaveFlight = () => {
    setMenuOpen(true)
    exitFullscreen()
  }
  // Runs inside the click or key press on Fly, which enterFlight's audio and
  // fullscreen need.
  const launch = () => {
    setJoin(null)
    setGameKey((k) => k + 1)
    setStarted(true)
    enterFlight()
  }

  return (
    <>
      {started && (
        // The engine arrives over the network, so a dropped connection throws
        // where the Suspense fallback below cannot help. Unguarded that reaches
        // the router's error component, which replaces the whole app and takes
        // the menu with it.
        <LazyBoundary
          onFailure={() => {
            // Either way there is nothing to fly and nothing to show, so hand
            // the player back to the menu rather than a blank screen. Only the
            // chunk that never arrived is unrecoverable: lazy() keeps a
            // rejected payload for the life of the page, so pressing Fly again
            // cannot fetch it and a reload is the one way back. A canvas that
            // threw after loading remounts on the next Fly, so that one is told
            // what happened and nothing more.
            setStarted(false)
            leaveFlight()
            toast.error(
              engine === 'failed'
                ? t`The game could not be loaded. Reload the page to try again.`
                : t`The mission stopped.`
            )
          }}
        >
          <Suspense fallback={<Holding />}>
            <GameCanvas
              key={gameKey}
              config={config}
              join={join}
              onExit={() => {
                // The mission is OVER, not suspended: exit_match has written the
                // flight to the log and closed any transport, so leaving
                // `started` true offers Resume on a torn-down session and
                // collides the next sortie's record. The crash path ends through
                // onOver.
                setStarted(false)
                leaveFlight()
              }}
              onConfigChange={setConfig}
              onConfig={(partial) => {
                // Engine-side setting changes (per-view zoom, the HUD view's
                // repeater) merge into the same persisted config the menu owns —
                // one store, one save path.
                setConfig({ ...config, ...partial })
              }}
              onAgain={() => {
                // Fly again after the mission ended at a crash (#240): a fresh
                // mount, same setup.
                setGameKey((k) => k + 1)
                enterFlight()
              }}
            />
          </Suspense>
        </LazyBoundary>
      )}
      {menuOpen && (
        <MissionSetup
          config={config}
          settled={settled}
          onChange={setConfig}
          tab={tab}
          onTabChange={(t) => setTab(t as SetupTab)}
          onStart={launch}
          onJoin={(info) => {
            setJoin(info)
            setGameKey((k) => k + 1)
            setStarted(true)
            enterFlight()
          }}
        />
      )}
    </>
  )
}

export const Route = createFileRoute('/')({
  component: Index,
  // Pass search through UNCHANGED: validateSearch strips anything it does not
  // return, and the engine reads ?developer / ?fly / ?start / ?view straight
  // off location.search. The log is its own route, so a legacy ?tab= or
  // ?page=history is accepted and ignored.
  validateSearch: (search: Record<string, unknown>) => search,
})
