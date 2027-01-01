// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { lazy, Suspense, useEffect, useState } from 'react'
import {
  createFileRoute,
  useMatch,
  useNavigate,
  useRouter,
} from '@tanstack/react-router'
import { useLingui } from '@lingui/react/macro'
import {
  isInShell,
  LazyBoundary,
  shellNavigateBack,
  shellSetTitle,
  toast,
  useShellImmersive,
} from '@mochi/web'
import { Loading } from '../components/Loading'
import { fetch_preview, MissionSetup } from '../components/MissionSetup'
import { suited } from '../game/aircraft'
import { audio_gesture } from '../game/audio'
import { flight_load } from '../game/flight'
import { keep, warm } from '../game/library'
import { type Join as NetJoin } from '../game/net'
import { preload } from '../game/preload'
import { weapons_of, type MissionConfig } from '../lib/config'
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
    // The engine's own chunk, which is lazy: fetched AFTER the menu has painted
    // rather than before, so it costs the first render nothing and is warm by
    // the time Fly is pressed.
    // Caught, not bare: a warm-up nobody is waiting on still reports an
    // unhandled rejection when the fetch drops, and the lazy() above records
    // the same failure for the boundary that does act on it.
    void import('../components/GameCanvas').catch(() => {})
  }, [])
}

// While the player is in the menu, what a flight with the settings in hand needs
// is fetched and parsed ahead, the first needed first (needs.ts), so that the
// loading page has little left to wait for: the engine joins the same downloads,
// and it and the loadout preview take their models from the library. Another
// aircraft, start or ship is planned for afresh, and what the last plan had not
// begun is dropped, as it all is when a flight starts, which asks for its own.
function useAhead(config: MissionConfig, settled: boolean, flying: boolean) {
  const { aircraft, opponent, task, duel, start, ship, stores, developer, effects_quality, tod } = config
  const setting = JSON.stringify({ aircraft, opponent, task, duel, start, ship, stores, developer })
  // The setup pages' studio (studio.ts) is held while no flight runs, before
  // anything is asked of it, and let go of as one starts.
  useEffect(() => {
    if (!settled || flying) return
    let over = false
    let letgo = () => {}
    import('../game/studio').then(({ hold }) => {
      if (!over) letgo = hold()
    }).catch(() => {})
    return () => {
      over = true
      letgo()
    }
  }, [settled, flying])
  useEffect(() => {
    if (!settled || flying) return
    let stale = false
    const plan = async () => {
      const { needs } = await import('../game/needs')
      const list = await needs(JSON.parse(setting))
      if (stale) return
      keep(list.map(({ url }) => url))
      preload(list.map(({ url }) => url))
      void warm(list.filter(({ raw }) => !raw))
    }
    // the pictures the setup pages open on, the player's own first
    const picture = async () => {
      const [{ rehearse }] = await Promise.all([import('../game/studio'), fetch_preview()])
      const weapons = weapons_of({ task, duel })
      await rehearse([aircraft, ...(task === 'joust' ? [opponent] : [])].map((kind) => suited(kind, weapons)), () => stale)
    }
    const failed = () => {} // a dropped chunk: the flight asks for its own files again
    // and again once the flight core is in, which says what stands beside the start
    plan().then(() => void picture().catch(failed)).catch(failed).then(flight_load).then(() => (stale ? undefined : plan())).then(async () => {
      const { muster } = await import('../game/ahead')
      muster(task, () => stale)
    }).catch(failed)
    return () => {
      stale = true
      preload([])
      void warm([])
    }
  }, [setting, settled, flying])
  // What its start works out is begun as well (ahead.ts), in a worker.
  useEffect(() => {
    if (!settled || flying) return
    import('../game/ahead').then(({ ahead }) => ahead({ aircraft, effects_quality, tod })).catch(() => {})
  }, [aircraft, effects_quality, tod, settled, flying])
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
  const [started, setStarted] = useState(false)
  const [menuOpen, setMenuOpen] = useState(true)
  const [gameKey, setGameKey] = useState(0)

  const [tab, setTab] = useState<SetupTab>('general')

  // The fly page is the menu at its task's own address, /free or /joust, so
  // all stay this layout's and moving between them never remounts the game.
  // Its Fly starts the flight inside the click and leaves the address where
  // it is: a step back would reload the shell's frame, and the flight with it.
  // So the page is there again when the flight ends.
  const free = useMatch({ from: '/_game/free', shouldThrow: false })
  const joust = useMatch({ from: '/_game/joust', shouldThrow: false })
  const page = joust ? 'joust' : free ? 'free' : null
  const navigate = useNavigate()
  const router = useRouter()
  // Back from the page as the log's Back goes: a step back where the page was
  // reached from the menu, otherwise the menu in its place.
  const back = () => {
    const menu = () =>
      void navigate({ to: '/', search: (prev) => prev, replace: true })
    if (!router.history.canGoBack()) menu()
    else if (isInShell()) shellNavigateBack(menu)
    else router.history.back()
  }

  const inFlight = started && !menuOpen

  // With Development features on, ?fly=1 goes straight into a mission with the
  // saved config, for a probe or a screenshot: once, when the saved settings
  // have answered, since they say whether it may.
  const [arrived, setArrived] = useState(false)
  if (settled && !arrived) {
    setArrived(true)
    if (
      config.developer &&
      new URLSearchParams(window.location.search).has('fly')
    ) {
      setStarted(true)
      setMenuOpen(false)
    }
  }

  // Hide the shell chrome while in flight; the hook's heartbeat lets the shell
  // restore it automatically if air crashes or is closed.
  useShellImmersive(inFlight)
  useTabTitle()
  useAhead(config, settled, started)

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
          <Suspense
            fallback={
              // the loading page while the game's code downloads, its bar
              // empty until the engine reports
              <Loading mode={join ? 'match' : 'flight'} />
            }
          >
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
                // Engine-side setting changes merge into the same persisted
                // config the menu owns — one store, one save path.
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
          page={page}
          onPage={(task) =>
            void navigate({
              to: task === 'joust' ? '/joust' : '/free',
              search: (prev) => prev,
            })
          }
          onBack={back}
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

// The menu and the game, under /, /free and /joust alike (_game.index.tsx,
// _game.free.tsx and _game.joust.tsx).
export const Route = createFileRoute('/_game')({
  component: Index,
  // Pass search through UNCHANGED: validateSearch strips anything it does not
  // return, and the engine reads ?start / ?view and the rest straight off
  // location.search. The log is its own route, so a legacy ?tab= or
  // ?page=history is accepted and ignored.
  validateSearch: (search: Record<string, unknown>) => search,
})
