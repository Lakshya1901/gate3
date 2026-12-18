'use client'

import {
  BedDouble, Building2, Check, ChevronDown, ClipboardCheck, Clock3, DoorOpen, KeyRound,
  Pause, Play, RefreshCw, ShieldCheck, UsersRound, X,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import {
  accessNames, ageLabel, api, ApiError, forgetSession, getSession, headers,
  message, operationKey, profileNames, result, shelterNames,
} from '@/lib/api'
import type { Inventory, Reservation, Session, ShelterId } from '@/lib/api'
import { cloud, cloudSession, signIn } from '@/lib/cloud-auth'
import { ConnectionNotice, DatasetBadge, Frame, Notice } from './frame'

const actions = {
  confirm: '/api/reservations/{reservation_id}/confirm',
  reject: '/api/reservations/{reservation_id}/reject',
  checkout: '/api/reservations/{reservation_id}/checkout',
} as const
type Action = keyof typeof actions
type CountDraft = { capacity: string; occupied: string; version: number }

export default function Caretaker() {
  const [shelterId, setShelterId] = useState<ShelterId>('lotus')
  const [session, setSession] = useState<Session>()
  const [inventory, setInventory] = useState<Inventory>()
  const [queue, setQueue] = useState<Reservation[]>([])
  const [code, setCode] = useState('')
  const [codeError, setCodeError] = useState('')
  const [declining, setDeclining] = useState<string>()
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [connectionIssue, setConnectionIssue] = useState('')
  const [checkingConnection, setCheckingConnection] = useState(false)
  const [feedback, setFeedback] = useState('')
  const [checkedInReceipt, setCheckedInReceipt] = useState<Reservation>()
  const [countDraft, setCountDraft] = useState<CountDraft>()
  const [revision, setRevision] = useState(0)
  const retryKeys = useRef(new Map<string, string>())
  const codeInput = useRef<HTMLInputElement>(null)

  useEffect(() => {
    const site = cloud ? cloudSession()?.shelter_id : new URLSearchParams(location.search).get('site')
    if (site && site in shelterNames) setShelterId(site as ShelterId)
  }, [])

  useEffect(() => {
    if (cloud && cloudSession()?.shelter_id && cloudSession()?.shelter_id !== shelterId) return
    let alive = true
    let updating = false
    async function refresh() {
      if (updating) return
      updating = true
      try {
        let current = await getSession('caretaker', shelterId)
        let stock = await api.GET('/api/shelters', { headers: headers(current) })
        if (stock.response.status === 401) {
          forgetSession('caretaker', shelterId)
          current = await getSession('caretaker', shelterId)
          stock = await api.GET('/api/shelters', { headers: headers(current) })
        }
        const inventoryData = result(stock)
        const queueData = result(await api.GET('/api/shelters/{shelter_id}/queue', {
          params: { path: { shelter_id: shelterId } }, headers: headers(current),
        }))
        if (alive) {
          setSession(current)
          setInventory(inventoryData)
          setQueue(queueData.reservations)
          setConnectionIssue('')
        }
      } catch (err) {
        if (alive) setConnectionIssue(message(err))
      } finally {
        if (alive) setCheckingConnection(false)
        updating = false
      }
    }
    void refresh()
    const timer = setInterval(refresh, 1700)
    const disconnected = () => setConnectionIssue('Connection interrupted.')
    window.addEventListener('offline', disconnected)
    window.addEventListener('online', refresh)
    return () => {
      alive = false
      clearInterval(timer)
      window.removeEventListener('offline', disconnected)
      window.removeEventListener('online', refresh)
    }
  }, [shelterId, revision])

  const scopedSession = session?.shelter_id === shelterId ? session : undefined
  const shelter = inventory?.shelters.find(row => row.id === shelterId)
  const disabled = !scopedSession || !shelter || !!busy || !!connectionIssue
  const byDeadline = (a: Reservation, b: Reservation) => Date.parse(a.expires_at) - Date.parse(b.expires_at)
  const pending = queue.filter(row => row.status === 'held' && row.shelter_id === shelterId).sort(byDeadline)
  const confirmed = queue.filter(row => row.status === 'confirmed' && row.shelter_id === shelterId).sort(byDeadline)
  const checkedIn = queue.filter(row => row.status === 'checked_in' && row.shelter_id === shelterId)
  const counts = countDraft ?? (shelter && { capacity: String(shelter.capacity), occupied: String(shelter.occupied), version: shelter.version })
  const outdatedCounts = !!countDraft && countDraft.version !== shelter?.version

  function choose(id: ShelterId) {
    setShelterId(id)
    setCode('')
    setCodeError('')
    setCheckedInReceipt(undefined)
    setCountDraft(undefined)
    setDeclining(undefined)
    setFeedback('')
    setError('')
    setConnectionIssue('')
  }

  async function command<T>(label: string, identity: string, run: (session: Session, key: string) => Promise<T>, done: (data: T) => void) {
    if (!scopedSession || disabled) return
    const key = retryKeys.current.get(identity) ?? operationKey()
    retryKeys.current.set(identity, key)
    setError('')
    setCodeError('')
    setFeedback('')
    setCheckedInReceipt(undefined)
    setBusy(label)
    try {
      const data = await run(scopedSession, key)
      retryKeys.current.delete(identity)
      done(data)
    } catch (err) {
      if (err instanceof ApiError && err.status < 500) retryKeys.current.delete(identity)
      if (label === 'check-in') setCodeError(message(err))
      else setError(message(err))
    } finally {
      setBusy('')
      setRevision(value => value + 1)
    }
  }

  function decide(row: Reservation, action: Action) {
    void command(action, `${action}:${row.id}`, async (current, key) => result(await api.POST(actions[action], {
      params: { path: { reservation_id: row.id }, header: { 'Idempotency-Key': key } },
      headers: headers(current),
    })), () => {
      setDeclining(undefined)
      setFeedback(action === 'confirm' ? 'Hold confirmed. The volunteer can now see the check-in code.'
        : action === 'reject' ? 'Hold declined. Places returned to inventory.' : 'Group checked out. Places released.')
    })
  }

  function checkIn(event: React.FormEvent) {
    event.preventDefault()
    if (code.length !== 6) return
    void command('check-in', `check-in:${shelterId}:${code}`, async (current, key) => result(await api.POST(
      '/api/shelters/{shelter_id}/check-in', {
        params: { path: { shelter_id: shelterId }, header: { 'Idempotency-Key': key } },
        headers: headers(current), body: { code },
      },
    )), data => {
      setCode('')
      setCheckedInReceipt(data.reservation)
      setFeedback(`${data.reservation.requirements.size} checked in together.`)
      requestAnimationFrame(() => codeInput.current?.focus())
    })
  }

  function verify(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (outdatedCounts) return
    const fields = new FormData(event.currentTarget)
    const body = { capacity: Number(fields.get('capacity')), occupied: Number(fields.get('occupied')) }
    void command('verify', `verify:${shelterId}:${body.capacity}:${body.occupied}`, async (current, key) => result(await api.POST(
      '/api/shelters/{shelter_id}/verify', {
        params: { path: { shelter_id: shelterId }, header: { 'Idempotency-Key': key } },
        headers: headers(current), body,
      },
    )), () => {
      setCountDraft(undefined)
      setFeedback('Inventory verified.')
    })
  }

  function walkIn(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const size = Number(new FormData(event.currentTarget).get('size'))
    void command('walk-in', `walk-in:${shelterId}:${size}`, async (current, key) => result(await api.POST(
      '/api/shelters/{shelter_id}/walk-ins', {
        params: { path: { shelter_id: shelterId }, header: { 'Idempotency-Key': key } },
        headers: headers(current), body: { size },
      },
    )), () => setFeedback('Walk-in recorded.'))
  }

  function toggleIntake() {
    const paused = shelter?.intake === 'open'
    void command('intake', `intake:${shelterId}:${paused}`, async (current, key) => result(await api.POST(
      '/api/shelters/{shelter_id}/intake', {
        params: { path: { shelter_id: shelterId }, header: { 'Idempotency-Key': key } },
        headers: headers(current), body: { paused },
      },
    )), () => setFeedback(paused ? 'Intake paused.' : 'Intake resumed.'))
  }

  function deadline(row: Reservation) {
    if (!inventory) return ''
    const minutes = Math.ceil((Date.parse(row.expires_at) - Date.parse(inventory.server_time)) / 60_000)
    return minutes > 1 ? `Hold expires in ${minutes} min` : minutes === 1 ? 'Hold expires in under a minute' : 'Hold deadline reached'
  }

  return <Frame role="caretaker" adapter={inventory?.adapter} dataset={inventory?.dataset} environment={inventory?.environment}>
    <div className="page-intro caretaker-intro">
      <div>
        <h1>Welcome groups in.</h1>
        <p>Confirm holds, verify check-in codes and keep your shelter inventory current.</p>
      </div>
      {!cloud && <div className="field shelter-picker">
        <label htmlFor="assigned-shelter">Demo shelter</label>
        <div className="input-icon"><Building2 size={17} aria-hidden /><select id="assigned-shelter" disabled={!!busy} value={shelterId} onChange={event => choose(event.target.value as ShelterId)}>
          {Object.entries(shelterNames).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select><ChevronDown className="select-chevron" size={16} aria-hidden /></div>
      </div>}
      {cloud && !scopedSession && <button className="primary" onClick={() => void signIn("/shelter").catch(err => setError(err.message))}>Sign in</button>}
    </div>

    {connectionIssue && (scopedSession || !cloud ? <ConnectionNotice retrying={checkingConnection} retry={() => {
      setCheckingConnection(true)
      setRevision(value => value + 1)
    }}>{inventory ? 'Updates paused. The counts and queue are from the last refresh.' : connectionIssue}</ConnectionNotice> : <Notice alert>{connectionIssue}</Notice>)}

    <div className="workspace-grid caretaker-grid">
      <section className="panel checkin-panel" aria-labelledby="check-in-title">
        <div className="panel-heading">
          <div className="heading-icon green-icon"><KeyRound size={20} aria-hidden /></div>
          <div><h2 id="check-in-title">Check in a group</h2><p>Enter the six-character code from the volunteer.</p></div>
        </div>
        <form className="check-in-form" onSubmit={checkIn}>
          <label htmlFor="code">Check-in code</label>
          <input id="code" ref={codeInput} className="code-input" value={code} aria-invalid={!!codeError} aria-describedby={codeError ? "code-error" : undefined} autoComplete="off" spellCheck={false} autoCapitalize="characters"
            placeholder="ABC234" onChange={event => {
              setCode(event.target.value.toUpperCase().replace(/[^A-HJ-NP-Z2-9]/g, '').slice(0, 6))
              setCodeError('')
            }} />
          {codeError && <p id="code-error" className="notice" role="alert"><span>{codeError}</span></p>}
          <button className="primary" type="submit" disabled={disabled || code.length !== 6}><DoorOpen size={17} aria-hidden /> {busy === 'check-in' ? 'Verifying…' : 'Verify and check in'}</button>
        </form>
        {checkedInReceipt && <div className="success-feedback checkin-receipt" role="status">
          <Check size={18} aria-hidden />
          <div><strong>{feedback}</strong><p>{checkedInReceipt.alias} · {checkedInReceipt.shelter_name}</p></div>
        </div>}
        <div className="panel-note"><ShieldCheck size={16} aria-hidden /> This demo session is scoped to one shelter.</div>
      </section>
      <section className="panel" aria-labelledby="queue-title">
        <div className="panel-heading">
          <div className="heading-icon"><UsersRound size={20} aria-hidden /></div>
          <div><h2 id="queue-title">Incoming groups</h2><p>{shelterNames[shelterId]}</p></div>
          <DatasetBadge dataset={inventory?.dataset} />
        </div>
        {error && <Notice alert>{error}</Notice>}
        {!!feedback && !checkedInReceipt && <p className="success-feedback" role="status"><Check size={18} aria-hidden /> {feedback}</p>}
        <div className="stats">
          <div><small>Available</small><b className="availability">{shelter?.available ?? '—'}</b></div>
          <div><small>Held</small><b>{shelter?.held ?? '—'}</b></div>
          <div><small>Occupied</small><b>{shelter?.occupied ?? '—'}</b></div>
          <div><small>Capacity</small><b>{shelter?.capacity ?? '—'}</b></div>
        </div>
        <div className="list-caption"><span>Awaiting caretaker</span><span role="status">{pending.length} {pending.length === 1 ? 'hold' : 'holds'}</span></div>
        {pending.length === 0 && <div className="empty"><ClipboardCheck size={23} aria-hidden /><p>{shelter ? 'No holds awaiting a decision.' : 'Loading shelter inventory…'}</p></div>}
        <div className="options-list">
          {pending.map(row => <article className="option-card" key={row.id}>
            <div className="option-top"><h3>{row.requirements.size} {row.requirements.size === 1 ? 'person' : 'people'} · {profileNames[row.requirements.profile ?? 'general']}</h3><span className="alias">{row.alias}</span></div>
            <p className="option-reasons">{(row.requirements.access ?? []).map(value => accessNames[value]).join(' · ') || 'No access requirements stated'}</p>
            <p className="queue-deadline"><Clock3 size={14} aria-hidden /> {deadline(row)}</p>
            {declining === row.id ? <div className="decline-confirm">
              <p>Decline {row.alias} and release {row.requirements.size} places?</p>
              <div className="action-row">
                <button className="secondary danger-text" disabled={disabled} onClick={() => decide(row, 'reject')}>Decline hold</button>
                <button className="quiet" disabled={disabled} onClick={() => setDeclining(undefined)}>Keep hold</button>
              </div>
            </div> : <div className="action-row">
              <button className="primary" disabled={disabled} onClick={() => decide(row, 'confirm')}><Check size={16} aria-hidden /> Confirm hold</button>
              <button className="quiet" disabled={disabled} onClick={() => setDeclining(row.id)}><X size={16} aria-hidden /> Decline</button>
            </div>}
          </article>)}
        </div>
        {confirmed.length > 0 && <>
          <h3 className="list-caption">Expected arrivals</h3>
          <ul className="inventory-list">
            {confirmed.map(row => <li className="inventory-row" key={row.id}>
              <span className="inventory-icon"><KeyRound size={17} aria-hidden /></span>
              <div><strong>{row.alias} · {row.requirements.size} {row.requirements.size === 1 ? 'person' : 'people'}</strong><small>{deadline(row)}</small></div>
            </li>)}
          </ul>
        </>}
        {checkedIn.length > 0 && <>
          <h3 className="list-caption">Checked in</h3>
          <ul className="inventory-list">
            {checkedIn.map(row => <li className="inventory-row" key={row.id}>
              <span className="inventory-icon"><BedDouble size={17} aria-hidden /></span>
              <strong>{row.alias} · {row.requirements.size} {row.requirements.size === 1 ? 'person' : 'people'}</strong>
              <button className="quiet" disabled={disabled} aria-label={`Check out ${row.alias}`} onClick={() => decide(row, 'checkout')}>Check out</button>
            </li>)}
          </ul>
        </>}
        {shelter && counts && <details className="inventory-controls">
          <summary>Manage inventory</summary>
          <form className="control-form" onSubmit={verify}>
            <div className="field-pair">
              <div className="field"><label htmlFor="capacity">Capacity</label><input id="capacity" name="capacity" type="number" min={0} max={1000} required value={counts.capacity} onChange={event => setCountDraft({ ...counts, capacity: event.target.value })} /></div>
              <div className="field"><label htmlFor="occupied">Occupied</label><input id="occupied" name="occupied" type="number" min={0} max={1000} required value={counts.occupied} onChange={event => setCountDraft({ ...counts, occupied: event.target.value })} /></div>
            </div>
            {outdatedCounts && <div className="count-conflict">
              <Notice>Inventory changed while you were editing. Load the latest counts before verifying.</Notice>
              <button className="secondary" type="button" onClick={() => setCountDraft(undefined)}>Load latest counts</button>
            </div>}
            <button className="secondary" disabled={disabled || outdatedCounts}><RefreshCw size={15} aria-hidden /> Verify counts</button>
          </form>
          <form className="control-form walk-in-form" onSubmit={walkIn}>
            <div className="field"><label htmlFor="walk-in-size">Walk-in size</label><input id="walk-in-size" type="number" name="size" min={1} max={25} required defaultValue={1} /></div>
            <button className="secondary" disabled={disabled || shelter.intake === 'paused'}>Record walk-in</button>
          </form>
          <button className="quiet" type="button" disabled={disabled} onClick={toggleIntake}>
            {shelter.intake === 'open' ? <><Pause size={16} aria-hidden /> Pause intake</> : <><Play size={16} aria-hidden /> Resume intake</>}
          </button>
        </details>}
        <div className="panel-note"><Clock3 size={16} aria-hidden /> {shelter && inventory ? `Verified ${ageLabel(shelter.last_verified, inventory.server_time)} · Intake ${shelter.intake}` : 'Inventory refreshes automatically.'}</div>
      </section>

    </div>
  </Frame>
}
