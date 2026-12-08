'use client'

import { FlaskConical, Radio } from 'lucide-react'
import { fmtAgoSeconds } from '@/lib/format'
import type { FeedHealth } from '@/lib/types'
import { cn } from '@/lib/utils'
import { Wordmark } from '../app-header'
import { Text } from '../primitives/text'
import { NAV_ITEMS } from '../tab-bar'
import type { Tab } from '../use-nav'

/** Desktop navigation (lg and up). Phones keep the bottom tab bar. */
export function DesktopSidebar({
  active,
  unread,
  onSelect,
  demo,
  simulated,
  feed,
}: {
  active: Tab
  unread: number
  onSelect: (t: Tab) => void
  demo: boolean
  simulated: boolean
  feed: FeedHealth | undefined
}) {
  return (
    <aside className="sticky top-0 hidden h-dvh flex-col gap-8 border-r border-px-border px-5 py-7 lg:flex">
      <div className="px-3">
        <Wordmark size={26} />
        <Text variant="footnote" tone="secondary" className="mt-2">
          Know before you go.
        </Text>
      </div>

      <nav aria-label="Main">
        <ul className="flex flex-col gap-1">
          {NAV_ITEMS.map(({ tab, label, icon: Icon }) => {
            const selected = tab === active
            const badge = tab === 'alerts' && unread > 0
            return (
              <li key={tab}>
                <button
                  type="button"
                  onClick={() => onSelect(tab)}
                  aria-current={selected ? 'page' : undefined}
                  className={cn(
                    'flex w-full items-center gap-3 rounded-px-md px-3 py-2.5 text-left transition-colors',
                    selected
                      ? 'bg-px-brand-soft text-px-on-brand-soft'
                      : 'text-px-text-secondary hover:bg-px-surface-sunken hover:text-px-text',
                  )}
                  style={{ fontSize: 15, fontWeight: selected ? 650 : 500 }}
                >
                  <Icon className="size-5" strokeWidth={selected ? 2.25 : 1.75} aria-hidden />
                  <span className="flex-1">{label}</span>
                  {badge && (
                    <span
                      className="flex h-5 min-w-5 items-center justify-center rounded-full bg-px-attention px-1.5 text-px-on-attention tabular"
                      style={{ fontSize: 11, fontWeight: 700, lineHeight: 1 }}
                    >
                      {unread > 9 ? '9+' : unread}
                      <span className="sr-only"> unread</span>
                    </span>
                  )}
                </button>
              </li>
            )
          })}
        </ul>
      </nav>

      <div className="mt-auto flex flex-col gap-3 rounded-px-lg bg-px-surface p-4 shadow-px-card">
        <div className="flex items-center gap-2">
          {demo ? (
            <FlaskConical className="size-4 text-px-text-secondary" aria-hidden />
          ) : (
            <span className="relative flex size-2.5">
              <span
                className={cn(
                  'px-live-dot absolute inline-flex size-full rounded-full',
                  feed?.fresh === false ? 'bg-px-watch' : 'bg-px-success',
                )}
              />
            </span>
          )}
          <Text variant="subhead" style={{ fontWeight: 650 }}>
            {demo ? 'Demo data' : simulated ? 'Simulated network' : 'Live London data'}
          </Text>
        </div>
        <Text variant="footnote" tone="secondary" className="text-pretty">
          {demo
            ? 'Running on bundled sample data.'
            : simulated
              ? 'A built-in model of the London network, for testing.'
              : feed?.age_s != null
                ? `TfL and National Rail feeds, updated ${fmtAgoSeconds(feed.age_s)}.`
                : 'Live TfL and National Rail feeds.'}
        </Text>
        {simulated && !demo && (
          <span className="flex items-center gap-1.5 text-px-brand">
            <Radio className="size-3.5" aria-hidden />
            <Text variant="caption" tone="brand">
              Simulator on
            </Text>
          </span>
        )}
      </div>
    </aside>
  )
}
