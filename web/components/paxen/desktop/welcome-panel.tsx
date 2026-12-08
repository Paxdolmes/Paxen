/* eslint-disable @next/next/no-img-element */
import { Wordmark } from '../app-header'

const SOURCES = [
  { name: 'TfL Unified API', detail: 'Live arrivals, line status, journey planning' },
  { name: 'National Rail', detail: 'Overground, Elizabeth line and rail routes' },
  { name: 'TfL open data', detail: 'Typical train frequencies, crowding, disruption history' },
  { name: 'Your own trips', detail: 'Your usual journey time, learned over the weeks' },
]

/**
 * Desktop-only introduction beside onboarding (lg and up): what Paxen is, what it watches, and how it looks on a
 * phone. Phones go straight to the onboarding card.
 */
export function WelcomePanel() {
  return (
    <section
      aria-label="About Paxen"
      className="relative hidden overflow-hidden bg-px-brand text-px-on-brand lg:flex lg:min-h-dvh lg:flex-col lg:justify-between lg:gap-10 lg:px-14 lg:py-12 xl:px-20"
    >
      <div
        aria-hidden
        className="pointer-events-none absolute -right-40 -top-40 size-[520px] rounded-full opacity-20"
        style={{ background: 'radial-gradient(circle, rgba(255,255,255,0.55), transparent 65%)' }}
      />
      <span className="[&_*]:!text-white">
        <Wordmark size={30} />
      </span>

      <div className="relative flex max-w-[560px] flex-col gap-5">
        <p className="text-sm font-semibold uppercase tracking-[0.14em] text-white/70">London commute assistant</p>
        <h2 className="text-balance text-5xl font-bold leading-[1.05] tracking-tight text-white xl:text-6xl">
          Your commute, watched live.
        </h2>
        <p className="max-w-[46ch] text-pretty text-lg leading-relaxed text-white/85">
          Paxen learns your usual trip to work and back, watches the Tube, buses, Overground, Elizabeth line and
          National Rail, and tells you before you leave when today isn&apos;t normal, with a better route and an honest
          confidence level.
        </p>
      </div>

      <div className="relative grid grid-cols-[minmax(0,1fr)_auto] items-end gap-10">
        <div className="flex flex-col gap-4">
          <p className="text-sm font-semibold uppercase tracking-[0.14em] text-white/70">What it watches</p>
          <ul className="grid grid-cols-2 gap-3">
            {SOURCES.map((s) => (
              <li key={s.name} className="rounded-px-md border border-white/15 bg-white/[0.07] px-4 py-3">
                <p className="text-[15px] font-semibold text-white">{s.name}</p>
                <p className="text-sm text-white/75">{s.detail}</p>
              </li>
            ))}
          </ul>
        </div>
        <div className="relative hidden h-[340px] w-[300px] 2xl:block" aria-hidden>
          <img
            src="/showcase/today-normal.webp"
            alt=""
            width={520}
            height={1125}
            className="absolute bottom-0 left-0 w-[150px] rotate-[-4deg] rounded-[22px] border-4 border-black/80 shadow-2xl"
          />
          <img
            src="/showcase/today-disrupted.webp"
            alt=""
            width={520}
            height={1125}
            className="absolute bottom-4 right-0 w-[160px] rotate-[3deg] rounded-[22px] border-4 border-black/80 shadow-2xl"
          />
        </div>
      </div>
    </section>
  )
}
