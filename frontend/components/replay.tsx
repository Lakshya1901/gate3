'use client'

import { ChevronDown, Pause, Play, RotateCcw, SkipBack, SkipForward } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { api, fetchWithDeadline, headers, message, result } from '@/lib/api'
import { cloud, cloudSession, signIn } from '@/lib/cloud-auth'
import { DatasetBadge, Frame, HistoricalEvidence, Notice } from './frame'

const scenarios = {
  historical: '11 December occupancy', family: 'Family packing', surge: 'Demand surge', closure: 'Shelter closure',
  access: 'Access bottleneck', race: '20 requests, 3 places', retry: 'Lost-response retry', expiry: '15-second expiry',
} as const
type Scenario = keyof typeof scenarios
type Static = 'family' | 'surge' | 'closure' | 'access'
type Live = 'race' | 'retry' | 'expiry'
type Stock = { id: string; name: string; free: number; occupied: number; held: number; paused: boolean }
type Beat = { event: string; detail: string; wave: number; decision: number; people_placed: number; people_waiting: number; travel_m: number; families: number; held: number; violations: number; stock: Stock[] }
type Trace = { frames: Beat[]; timings_ms: number[]; solver_statuses: string[]; fallbacks: number }
type ScenarioData = { description: string; policies: [string, string]; traces: Record<string, Trace>; trace_environment: string }
type LiveData = { adapter: string; steps: string[]; free: number; held: number; elapsed_ms: number }

function isLive(scenario: Scenario): scenario is Live {
  return scenario === 'race' || scenario === 'retry' || scenario === 'expiry'
}

function ticks(data?: ScenarioData) {
  if (!data) return []
  const [one, two] = data.policies.map(key => data.traces[key].frames)
  const slot = (frame: Beat) => frame.wave * 100 + frame.decision
  const windows = Array.from(new Set([...one, ...two].map(slot))).sort((a, b) => a - b)
  let lastOne = one[0], lastTwo = two[0]
  return windows.flatMap(window => {
    const a = one.filter(frame => slot(frame) === window)
    const b = two.filter(frame => slot(frame) === window)
    return Array.from({ length: Math.max(a.length, b.length) }, (_, index) => {
      lastOne = a[index] ?? lastOne
      lastTwo = b[index] ?? lastTwo
      return [lastOne, lastTwo] as const
    })
  })
}

function Plan({ title, beat, trace, environment }: { title: string; beat: Beat; trace: Trace; environment: string }) {
  return <article className="plan-panel">
    <header><h2>{title}</h2><p>{beat.detail}</p></header>
    <ul className="plan-stock">
      {beat.stock.map(site => <li key={site.id}><strong>{site.name}</strong>
        <span>{site.paused ? 'Intake paused' : `${site.free} free`} · {site.occupied} occupied</span>
        {site.free + site.occupied + site.held <= 5 && <div className="replay-beds" aria-hidden>
          {Array.from({ length: site.free + site.occupied + site.held }, (_, index) => <i key={index} data-bed={index < site.occupied ? 'occupied' : index < site.occupied + site.held ? 'held' : 'free'} />)}
        </div>}
      </li>)}
    </ul>
    <details className="rank-details"><summary>Placement details</summary><p>
      {beat.families} families together · {beat.travel_m} person-metres (straight-line) · {beat.violations} violations
    </p><p>{environment} trace decision runtime {trace.timings_ms.reduce((sum, value) => sum + value, 0).toFixed(2)} ms
      {trace.solver_statuses.length > 0 && ` · ${[...new Set(trace.solver_statuses)].join(', ')} · ${trace.fallbacks} fallbacks`}</p></details>
  </article>
}

function Outcomes({ beats, policy }: { beats: readonly [Beat, Beat]; policy: string }) {
  return <div className="outcome-comparison">
    <table id="replay-outcomes">
      <caption>People at this step</caption>
      <thead><tr><th scope="col"><span className="sr-only">Status</span></th><th scope="col">Nearest first</th><th scope="col">{policy}</th></tr></thead>
      <tbody>
        <tr className="outcome-placed"><th scope="row">Checked in</th>{beats.map((beat, index) => <td key={index}>{beat.people_placed}</td>)}</tr>
        <tr><th scope="row">Waiting</th>{beats.map((beat, index) => <td key={index} className={beat.people_waiting ? 'wait-number' : undefined}>{beat.people_waiting}</td>)}</tr>
        <tr><th scope="row">Places held</th>{beats.map((beat, index) => <td key={index}>{beat.held}</td>)}</tr>
      </tbody>
    </table>
  </div>
}

export default function WinterReplay() {
  const [scenario, setScenario] = useState<Scenario>('family')
  const [seedInput, setSeedInput] = useState('3')
  const [seed, setSeed] = useState(3)
  const [run, setRun] = useState<ScenarioData>()
  const [live, setLive] = useState<LiveData>()
  const [error, setError] = useState('')
  const [signInRequired, setSignInRequired] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [position, setPosition] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [busy, setBusy] = useState(false)
  const frames = useMemo(() => ticks(run), [run])
  const ended = frames.length > 0 && position === frames.length - 1

  useEffect(() => {
    if (scenario === 'historical' || isLive(scenario)) return
    const controller = new AbortController()
    const session = cloud ? cloudSession() : undefined
    if (cloud && !session) {
      setError('Sign in to open the interactive replay.')
      setSignInRequired(true)
      return
    }
    setSignInRequired(false)
    void api.GET('/api/replay/{scenario}', {
      params: { path: { scenario: scenario as Static }, query: { seed } }, signal: controller.signal, headers: session ? headers(session) : undefined,
    }).then(result).then(value => setRun(value as ScenarioData)).catch(err => {
      if (!controller.signal.aborted) setError(message(err))
    })
    return () => controller.abort()
  }, [scenario, seed, attempt])

  useEffect(() => {
    if (!playing || ended) return
    const interval = setInterval(() => {
      setPosition(previous => Math.min(previous + 1, frames.length - 1))
    }, 650 / speed)
    return () => clearInterval(interval)
  }, [playing, frames.length, speed, ended])

  const beat = frames[position]
  const policy = scenario === 'family' ? 'Gate 3 joint plan' : 'Gate 3 online'

  function seek(index: number) {
    setPlaying(false)
    setPosition(index)
  }

  async function startLive() {
    if (!isLive(scenario) || cloud) return
    setBusy(true)
    setError('')
    setLive(undefined)
    try {
      const response = await api.POST('/api/replay-live/{scenario}', {
        params: { path: { scenario } },
        // The expiry test waits out a 15-second server lease.
        fetch: request => fetchWithDeadline(request, 25_000),
      })
      setLive(result(response) as LiveData)
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }

  return <Frame role="replay" adapter={live?.adapter} environment={cloud ? 'AWS' : 'Local'}>
    <div className="page-intro"><h1>Winter replay</h1><p>Volunteers match one group at a time. This replay also compares planning for several groups arriving in the same five-minute window.</p></div>
    <div className="replay-toolbar">
      <div className="field scenario-field"><label htmlFor="scenario">Scenario</label><div className="input-icon"><select id="scenario" disabled={busy} value={scenario} onChange={event => {
        setScenario(event.target.value as Scenario); setPosition(0); setPlaying(false); setError(''); setRun(undefined); setLive(undefined)
      }}>{Object.entries(scenarios).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select><ChevronDown className="select-chevron" size={16} aria-hidden /></div></div>
      {scenario !== 'historical' && <DatasetBadge />}
    </div>
    {error && <Notice alert>{error}</Notice>}
    {signInRequired && error && scenario !== 'historical' && !isLive(scenario) &&
      <button className="primary sign-in-action" onClick={() => void signIn('/replay').catch(err => setError(err.message))}>Sign in</button>}
    {scenario === 'historical' ? <HistoricalEvidence /> : isLive(scenario) ? <section className="plan-panel live-scenario">
      <h2>{scenarios[scenario]}</h2>
      <p>{cloud ? 'Live tests are available in the isolated local sandbox.' : 'Runs once on disposable synthetic data using the active local storage adapter.'}</p>
      <button className="primary" disabled={cloud || busy} onClick={() => void startLive()}>
        <Play size={17} aria-hidden />{busy ? 'Running live test…' : 'Run live test'}
      </button>
      {live && <div role="status" className="live-result"><strong>{live.adapter} · {Math.round(live.elapsed_ms)} ms</strong>
        {live.adapter === 'DynamoDB Local' && <p>AWS SDK for Python (Boto3) · TransactWriteItems · local emulator</p>}
        <ol>{live.steps.map(step => <li key={step}>{step}</li>)}</ol>
        <p>{live.free} free · {live.held} held</p>
      </div>}
    </section> : run && beat ? <>
      <p className="replay-description">{scenario === 'family' ? 'Nearest first places four people. The joint plan keeps two places together for the last pair and checks in all six.' : run.description} Check-ins are simulated.</p>
      <div className="replay-controls" aria-label="Playback controls" role="group">
        <button className="primary" onClick={() => {
          if (playing && !ended) setPlaying(false)
          else { if (ended) setPosition(0); setPlaying(true) }
        }}>{playing && !ended ? <Pause size={16} aria-hidden /> : <Play size={16} aria-hidden />}{playing && !ended ? 'Pause' : 'Play'}</button>
        <button className="secondary" aria-label="Previous step" disabled={position === 0} onClick={() => seek(position - 1)}><SkipBack size={16} aria-hidden /></button>
        <button className="secondary" aria-label="Next step" disabled={ended} onClick={() => seek(position + 1)}><SkipForward size={16} aria-hidden /></button>
        <button className="secondary" aria-label="Reset playback" disabled={position === 0 && !playing} onClick={() => seek(0)}><RotateCcw size={16} aria-hidden /></button>
        <div className="input-icon play-speed"><select aria-label="Playback speed" value={speed} onChange={event => setSpeed(Number(event.target.value))}>
          <option value={0.5}>0.5×</option><option value={1}>1×</option><option value={2}>2×</option>
        </select><ChevronDown className="select-chevron" size={14} aria-hidden /></div>
        <label className="scrubber"><span>{beat[0].wave ? `Wave ${beat[0].wave}` : 'Start'} · Step {position + 1} of {frames.length}</span><input type="range" value={position} min={0} max={frames.length - 1} onChange={event => seek(Number(event.target.value))} aria-label="Replay position" aria-controls="replay-outcomes" /></label>
      </div>
      <Outcomes beats={beat} policy={policy} />
      {scenario === 'family' && ended && beat[0].people_waiting > 0 && beat[1].people_waiting === 0 &&
        <p className="replay-takeaway">Nearest first leaves one place at each shelter in this run. The waiting pair needs two places together.</p>}
      {scenario === 'family' && <details className="rank-details"><summary>Results across 1,000 synthetic nights</summary>
        <p>Across the same five-minute waves, CP-SAT placed 12,016 people vs 11,708 for nearest first (+308 people, +7.53 m average straight-line distance per placed person).</p>
        <p>Nearest first placed more people on 36 nights. Largest first kept 2,808 families together and CP-SAT kept 2,792 together.</p>
      </details>}
      <div className="replay-settings">
        <details className="seed-settings"><summary>Simulation seed <b>{seed}</b></summary>
          <form className="seed-control" onSubmit={event => {
            event.preventDefault(); setPosition(0); setPlaying(false)
            if (seed !== Number(seedInput)) { setError(''); setRun(undefined); setSeed(Number(seedInput)) }
          }}>
            <div className="field"><label htmlFor="replay-seed">Seed</label>
              <input id="replay-seed" type="number" min={0} max={2147483647} value={seedInput} onChange={event => setSeedInput(event.target.value)} required /></div>
            <button className="secondary">Apply seed</button>
          </form>
        </details>
      </div>
      <div className="replay-plans">
        <Plan title="Nearest first" beat={beat[0]} trace={run.traces[run.policies[0]]} environment={run.trace_environment} />
        <Plan title={policy} beat={beat[1]} trace={run.traces[run.policies[1]]} environment={run.trace_environment} />
      </div>
    </> : error ? (!signInRequired && <button className="secondary" onClick={() => { setError(''); setAttempt(value => value + 1) }}>Retry replay</button>) : <Notice>Loading the replay…</Notice>}
  </Frame>
}
