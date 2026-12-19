import { ArrowUpRight, Building2, CircleHelp, HeartHandshake, Map, Play, ShieldCheck } from 'lucide-react'
import Link from 'next/link'
import type { ReactNode } from 'react'
import { cloud } from '@/lib/cloud-auth'
import evidence from '@/lib/historical.json'
import { CloudAccount } from './cloud-account'

export function Gate3Logo({ size = 22 }: { size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 64 64" fill="none" aria-hidden>
    <path d="M14 52V28C14 18.059 22.059 10 32 10C41.941 10 50 18.059 50 28V52" stroke="currentColor" strokeWidth="6.5" strokeLinecap="round" />
    <path d="M23 52V31C23 26.029 27.029 22 32 22C36.971 22 41 26.029 41 31V52" stroke="currentColor" strokeWidth="5.5" strokeLinecap="round" />
    <circle cx="32" cy="36" r="4.5" fill="currentColor" />
    <path d="M9 52H55" stroke="currentColor" strokeWidth="5.5" strokeLinecap="round" />
  </svg>
}

export function Frame({
  role, adapter, dataset = 'Simulation', environment = cloud ? 'AWS' : 'Local', children,
}: { role: 'home' | 'volunteer' | 'caretaker' | 'operations' | 'replay'; adapter?: string; dataset?: string; environment?: string; children: ReactNode }) {
  return <>
    <a className="skip-link" href="#main">Skip to content</a>
    <header className="site-header">
      <div className="shell header-inner">
        <Link href="/" className="brand" aria-label="Gate 3 home">
          <span className="brand-mark"><Gate3Logo size={22} /></span>
          <span>Gate<span className="brand-number">3</span></span>
        </Link>
        <nav className="role-nav" aria-label="Workspace">
          <Link href="/volunteer" aria-current={role === 'volunteer' ? 'page' : undefined}><HeartHandshake size={17} aria-hidden /> Volunteer</Link>
          <Link href="/shelter" aria-current={role === 'caretaker' ? 'page' : undefined}><Building2 size={17} aria-hidden /> Caretaker</Link>
          <Link href="/operations" aria-current={role === 'operations' ? 'page' : undefined}><Map size={17} aria-hidden /> Operations</Link>
          <Link href="/replay" aria-current={role === 'replay' ? 'page' : undefined}><Play size={17} aria-hidden /> Replay</Link>
        </nav>
        <div className="environment"><span className="environment-dot" />{environment === "Local" ? "Local demo" : "AWS"}{cloud && <CloudAccount />}</div>
      </div>
    </header>
    <main className="shell main-shell" id="main">{children}</main>
    <footer className="shell footer">
      <span><ShieldCheck size={15} aria-hidden /> {dataset} · {environment}{adapter ? ` · ${adapter}` : ''}</span>
      {dataset === 'Simulation' && <span>Operator-verified inventory unavailable</span>}
    </footer>
  </>
}

export function HistoricalEvidence() {
  return <section className="evidence" aria-labelledby="history-title">
    <div className="evidence-copy">
      <div className="evidence-label">Historical <span /> 11 Dec 2026 · AIIMS Gate 3, Delhi</div>
      <h2 id="history-title">60 people. 60 places. <strong>One shelter reported 26.</strong></h2>
      <p>The report shows uneven occupancy. It cannot establish vacancies at the same time.</p>
    </div>
    <div className="evidence-data">
      <div className="evidence-rows" aria-label="Reported nighttime occupancy and listed capacity">
        {evidence.rows.map(row => <div key={row.code} className={row.reported_occupancy > row.listed_capacity ? 'evidence-over' : ''}>
          <small>Code {row.code}</small>
          <b>{row.reported_occupancy}<span> / {row.listed_capacity}</span></b>
        </div>)}
      </div>
      <a className="source" href={evidence.source} target="_blank" rel="noreferrer">DUSIB occupancy report <ArrowUpRight size={13} aria-hidden /></a>
    </div>
  </section>
}

export function Notice({ children, alert = false }: { children: ReactNode; alert?: boolean }) {
  return <p className="notice" role={alert ? 'alert' : 'status'}><CircleHelp size={17} aria-hidden /> <span>{children}</span></p>
}

export function ConnectionNotice({ children, retry, retrying = false }: { children: ReactNode; retry: () => void; retrying?: boolean }) {
  return <div className="connection-notice">
    <Notice>{children}</Notice>
    <button type="button" className="secondary" onClick={retry} disabled={retrying}>{retrying ? 'Checking connection…' : 'Retry connection'}</button>
  </div>
}

export function DatasetBadge({ dataset = "Simulation" }: { dataset?: string }) {
  return <span className="dataset"><span />{dataset}</span>
}
