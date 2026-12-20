'use client'

import { ArrowUpRight, Building2, Check, ChevronDown, CircleHelp, HeartHandshake, Map, Play, ShieldCheck } from 'lucide-react'
import Link from 'next/link'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { cloud } from '@/lib/cloud-auth'
import evidence from '@/lib/historical.json'
import { CloudAccount } from './cloud-account'

const liveUrl = process.env.NEXT_PUBLIC_GATE3_AWS_URL ?? ''

function EnvironmentSwitcher({ environment }: { environment: string }) {
  const [open, setOpen] = useState(false)
  const [customUrl, setCustomUrl] = useState(liveUrl)
  const [urlError, setUrlError] = useState('')
  const root = useRef<HTMLDivElement>(null)
  const isLocal = environment === 'Local'

  useEffect(() => {
    if (!open) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false)
    }
    const onClick = (event: MouseEvent) => {
      if (root.current && !root.current.contains(event.target as Node)) setOpen(false)
    }
    window.addEventListener('keydown', onKey)
    document.addEventListener('mousedown', onClick)
    return () => {
      window.removeEventListener('keydown', onKey)
      document.removeEventListener('mousedown', onClick)
    }
  }, [open])

  function openLive(event: React.FormEvent) {
    event.preventDefault()
    const target = customUrl.trim()
    try {
      const parsed = new URL(target)
      if (parsed.protocol !== 'https:') throw new Error('HTTPS required')
      setUrlError('')
      window.location.assign(parsed.href)
    } catch {
      setUrlError('Enter a valid https:// Amplify deployment URL.')
    }
  }

  return <div className="environment-wrap" ref={root}>
    <button type="button" className="environment" aria-expanded={open} aria-haspopup="dialog" aria-controls="mode-menu" onClick={() => setOpen(value => !value)}>
      <span className="environment-dot" />
      <span>{isLocal ? 'Local demo' : 'AWS live'}</span>
      <ChevronDown size={13} aria-hidden />
    </button>
    {cloud && <CloudAccount />}
    {open && <div id="mode-menu" className="mode-menu" role="dialog" aria-label="Switch environment mode">
      <div className={`mode-option${isLocal ? ' mode-option-active' : ''}`}>
        <div><strong>Local demo</strong><small>Boto3 · DynamoDB Local (synthetic data)</small></div>
        {isLocal && <Check size={15} aria-hidden />}
      </div>
      <div className={`mode-option${!isLocal ? ' mode-option-active' : ''}`}>
        <div><strong>Live AWS mode</strong><small>{!isLocal ? 'Connected via Cognito & DynamoDB' : liveUrl ? 'Amplify · Cognito · DynamoDB' : 'Not deployed yet — account activation pending'}</small></div>
        {!isLocal && <Check size={15} aria-hidden />}
      </div>
      {isLocal && (liveUrl
        ? <a className="primary mode-action" href={liveUrl}>Switch to live mode <ArrowUpRight size={15} aria-hidden /></a>
        : <form className="mode-form" onSubmit={openLive}>
          <label htmlFor="live-aws-url">Deployed AWS URL</label>
          <input id="live-aws-url" type="url" placeholder="https://demo.<app>.amplifyapp.com" value={customUrl} onChange={event => { setCustomUrl(event.target.value); setUrlError('') }} />
          {urlError && <small className="danger-text" role="alert">{urlError}</small>}
          <button type="submit" className="primary mode-action" disabled={!customUrl.trim()}>Switch to live mode <ArrowUpRight size={15} aria-hidden /></button>
          <Link href="/replay" className="mode-link" onClick={() => setOpen(false)}>Run local DynamoDB race test instead →</Link>
        </form>)}
    </div>}
  </div>
}

export function Gate3Logo({ size = 22 }: { size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 64 64" fill="none" aria-hidden>
    <path fill="currentColor" d="M5 8h54v9H5zM7 17h10v39H7zM27 17h10v39H27zM47 17h10v39H47z" />
  </svg>
}

export function Frame({
  role, adapter, dataset = 'Simulation', environment = cloud ? 'AWS' : 'Local', children,
}: { role: 'home' | 'volunteer' | 'caretaker' | 'operations' | 'replay'; adapter?: string; dataset?: string; environment?: string; children: ReactNode }) {
  useEffect(() => {
    const embedded = new URLSearchParams(window.location.search).get('embed') === '1'
    document.documentElement.classList.toggle('embedded', embedded)
    return () => document.documentElement.classList.remove('embedded')
  }, [])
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
        <EnvironmentSwitcher environment={environment} />
      </div>
    </header>
    <main className="shell main-shell" id="main">{children}</main>
    <footer className="shell footer">
      <span><ShieldCheck size={15} aria-hidden /> {dataset} · {environment}{adapter ? ` · ${adapter}` : ''}</span>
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
