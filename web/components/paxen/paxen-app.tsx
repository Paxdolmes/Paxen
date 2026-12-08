'use client'

import { useEffect, useRef, useState } from 'react'
import { IS_DEMO } from '@/lib/api'
import { revalidateAll, useActiveTrip, useDashboard, useToken } from '@/lib/hooks'
import { initNativePush, registerWorker } from '@/lib/push'
import { AppHeader, Wordmark } from './app-header'
import { ContextRail } from './desktop/context-rail'
import { DesktopSidebar } from './desktop/sidebar'
import { AlertsScreen } from './screens/alerts-screen'
import { NetworkScreen } from './screens/network-screen'
import { OnboardingScreen } from './screens/onboarding-screen'
import { RoutesScreen } from './screens/routes-screen'
import { TodayScreen } from './screens/today-screen'
import { YouScreen } from './screens/you-screen'
import { TabBar } from './tab-bar'
import { LiveTripScreen } from './trip/live-trip-screen'
import { useNav } from './use-nav'

function Splash() {
  return (
    <main className="flex min-h-dvh items-center justify-center bg-px-canvas" aria-busy="true">
      <Wordmark size={32} />
      <span className="sr-only">Loading Paxen</span>
    </main>
  )
}

export function PaxenApp() {
  const token = useToken()
  const [onboarding, setOnboarding] = useState(false)
  const nav = useNav()
  const signedIn = !!token && !onboarding
  const { data: dashboard, error, mutate } = useDashboard(signedIn)
  const mainRef = useRef<HTMLElement>(null)
  const activeTrip = useActiveTrip()

  useEffect(() => {
    // keep the notification worker current once someone has allowed notifications
    if (typeof Notification !== 'undefined' && Notification.permission === 'granted') registerWorker().catch(() => {})
    // iPhone app: tapping an alert notification opens the screen it points to
    initNativePush((url) => window.location.assign(url)).catch(() => {})
  }, [])

  useEffect(() => {
    window.scrollTo({ top: 0 })
    mainRef.current?.focus({ preventScroll: true })
  }, [nav.tab])

  if (token === undefined) return <Splash />

  const needsOnboarding = token === null || onboarding || (dashboard && dashboard.commutes.length === 0)
  if (needsOnboarding)
    return (
      <OnboardingScreen
        onStart={() => setOnboarding(true)}
        onDone={async () => {
          setOnboarding(false)
          await revalidateAll()
          nav.go('today', {}, { replace: true })
        }}
      />
    )

  if (nav.live && activeTrip)
    return <LiveTripScreen active={activeTrip} onClose={() => nav.go(nav.tab, { live: null })} />

  return (
    // Phones: one column with a bottom tab bar. Desktop (lg+): sidebar navigation and a wider content column;
    // wide screens (xl+) add a live-network panel on the right.
    <div className="mx-auto min-h-dvh w-full max-w-[430px] bg-px-canvas lg:grid lg:max-w-[1440px] lg:grid-cols-[248px_minmax(0,1fr)] xl:grid-cols-[264px_minmax(0,1fr)_360px]">
      <DesktopSidebar
        active={nav.tab}
        unread={dashboard?.unread_alerts ?? 0}
        onSelect={(t) => nav.go(t)}
        demo={IS_DEMO}
        simulated={!!dashboard?.simulated}
        feed={dashboard?.feed}
      />
      <div className="flex min-h-dvh min-w-0 flex-col">
        <AppHeader demo={IS_DEMO} simulated={!!dashboard?.simulated} className="lg:hidden" />
        <main
          ref={mainRef}
          tabIndex={-1}
          className="mx-auto flex w-full flex-1 flex-col px-5 pb-28 pt-2 outline-none lg:max-w-[720px] lg:px-10 lg:pb-16 lg:pt-10"
          aria-label={nav.tab}
        >
          {nav.tab === 'today' && (
            <TodayScreen dashboard={dashboard} error={error} onRetry={() => mutate()} nav={nav} />
          )}
          {nav.tab === 'routes' && <RoutesScreen dashboard={dashboard} nav={nav} />}
          {nav.tab === 'network' && <NetworkScreen />}
          {nav.tab === 'alerts' && <AlertsScreen />}
          {nav.tab === 'you' && <YouScreen />}
        </main>
      </div>
      <ContextRail dashboard={dashboard} tab={nav.tab} onSelect={(t) => nav.go(t)} />
      <TabBar active={nav.tab} unread={dashboard?.unread_alerts ?? 0} onSelect={(t) => nav.go(t)} />
    </div>
  )
}
