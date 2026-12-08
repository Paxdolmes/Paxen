'use client'

import { Brain, Radar, ShieldCheck } from 'lucide-react'
import type { Dashboard } from '@/lib/types'
import { Button } from '../primitives/button'
import { Card, Divider } from '../primitives/card'
import { Text } from '../primitives/text'
import { LineChip } from '../transit/line-chip'
import { LineStatusText, SeverityDot } from '../transit/status'
import type { Tab } from '../use-nav'

const HOW = [
  {
    icon: Radar,
    title: 'Watches the network',
    text: 'Live arrivals, line status and planned works across TfL and National Rail.',
  },
  {
    icon: Brain,
    title: 'Learns your normal',
    text: 'Compares today with your own past trips, and gives every estimate a range and a confidence level.',
  },
  {
    icon: ShieldCheck,
    title: 'Private by design',
    text: 'No account or email. Location is only used during a live trip and never stored.',
  },
]

/** Wide-screen side panel (xl and up): the live network at a glance, and how Paxen works. */
export function ContextRail({
  dashboard,
  tab,
  onSelect,
}: {
  dashboard: Dashboard | undefined
  tab: Tab
  onSelect: (t: Tab) => void
}) {
  const lines = dashboard?.network ?? []
  const shown = lines.slice(0, 10)
  const good = lines.filter((l) => l.category === 'good').length

  return (
    <aside
      aria-label="At a glance"
      className="sticky top-0 hidden h-dvh flex-col gap-6 overflow-y-auto border-l border-px-border px-6 py-7 xl:flex"
    >
      {tab !== 'network' && shown.length > 0 && (
        <section className="flex flex-col gap-3" aria-labelledby="rail-network">
          <div className="flex items-baseline justify-between gap-3 px-1">
            <Text variant="headline" as="h2" id="rail-network">
              Network now
            </Text>
            <Text variant="footnote" tone="secondary" tabular>
              {good} of {lines.length} good service
            </Text>
          </div>
          <Card>
            <ul>
              {shown.map((l, i) => (
                <li key={l.line_id}>
                  {i > 0 && <Divider />}
                  <div className="flex items-center justify-between gap-3 px-4 py-3">
                    <LineChip mode={l.mode} name={l.line_name} />
                    <span className="flex min-w-0 items-center gap-2">
                      <SeverityDot category={l.category} />
                      <LineStatusText category={l.category} description={l.description} />
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          </Card>
          {lines.length > shown.length && (
            <Button variant="ghost" size="sm" onClick={() => onSelect('network')}>
              See all {lines.length} lines
            </Button>
          )}
        </section>
      )}

      <section className="flex flex-col gap-4" aria-labelledby="rail-how">
        <Text variant="headline" as="h2" id="rail-how" className="px-1">
          How Paxen works
        </Text>
        <ul className="flex flex-col gap-4">
          {HOW.map(({ icon: Icon, title, text }) => (
            <li key={title} className="flex gap-3">
              <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-px-brand-soft text-px-on-brand-soft">
                <Icon className="size-[18px]" aria-hidden />
              </span>
              <div className="flex flex-col gap-0.5">
                <Text variant="subhead" style={{ fontWeight: 650 }}>
                  {title}
                </Text>
                <Text variant="footnote" tone="secondary" className="text-pretty">
                  {text}
                </Text>
              </div>
            </li>
          ))}
        </ul>
      </section>

      <Text variant="caption" tone="tertiary" className="mt-auto px-1 text-pretty">
        Powered by TfL Open Data. Contains public sector information licensed under the Open Government Licence.
      </Text>
    </aside>
  )
}
