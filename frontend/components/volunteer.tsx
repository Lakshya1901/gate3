'use client'

import {
  Accessibility, ArrowRight, ArrowUpRight, Check, ChevronDown, Clipboard,
  Clock3, HeartHandshake, LocateFixed, Map, MapPin, Minus, Pencil, Plus, Route, ShieldCheck, UsersRound,
} from 'lucide-react'
import Link from 'next/link'
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  api, ApiError, forgetSession, getSession, headers, message, operationKey, result, verificationOverdue,
} from '@/lib/api'
import type { Criteria, Hold, Inventory, Result, Session, ShelterId, Transition } from '@/lib/api'
import { cloud, signIn } from '@/lib/cloud-auth'
import { devanagariFont, volunteerCopy } from '@/lib/volunteer-copy'
import type { VolunteerLocale } from '@/lib/volunteer-copy'
import { DatasetBadge, Frame, Notice } from './frame'
import { ShelterMap } from './shelter-map'

const initial: Criteria = { landmark: 'gate3', size: 3, stay_together: true, profile: 'family', access: [] }
const activeKey = 'gate3-volunteer-active'
const pendingKey = 'gate3-volunteer-pending'
const localeKey = 'gate3-volunteer-language'
type Pending = { key: string; body: Hold }
type Copy = typeof volunteerCopy.en
type Problem = { raw: string; translation?: keyof Copy['errors'] }
const activeStatuses = ['held', 'confirmed', 'checked_in']

function volunteerProblem(error: unknown): Problem {
  if (!(error instanceof ApiError)) return { raw: message(error), translation: 'network' }
  const translation = error.code === 'placement_unavailable' ? error.code : undefined
  return { raw: error.message, translation }
}

function HoldDetails({ placement, elapsed, offline, locale, inventory }: {
  placement: Transition; elapsed: number; offline: boolean; locale: VolunteerLocale; inventory?: Inventory
}) {
  const [copyFeedback, setCopyFeedback] = useState<'copied' | 'copyUnavailable'>()
  const copy = volunteerCopy[locale]
  const row = placement.reservation
  const [title, description] = copy.status[row.status]
  const leased = row.status === 'held' || row.status === 'confirmed'
  const seconds = Math.max(0, Math.ceil((Date.parse(row.expires_at) - Date.parse(placement.server_time)) / 1000 - elapsed))
  const remaining = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
  const code = !offline && row.status === 'confirmed' && seconds > 0 ? placement.code : undefined
  const destination = code && inventory?.shelters.find(site => site.id === row.shelter_id)
  const walkingRoute = destination
    ? `https://www.google.com/maps/dir/?api=1&destination=${destination.latitude},${destination.longitude}&travelmode=walking`
    : undefined

  async function copyCode() {
    if (!code) return
    try {
      await navigator.clipboard.writeText(code)
      setCopyFeedback('copied')
    } catch {
      setCopyFeedback('copyUnavailable')
    }
  }

  return <div className="handoff current-handoff">
    <div className="handoff-top"><span className={`status status-${row.status}`} role="status"><span />{offline ? copy.lastKnown(title) : title}</span><span className="alias" lang="en">{row.alias}</span></div>
    <h3 lang="en">{row.shelter_name}</h3>
    <p>{offline && leased ? copy.reconnectBeforeTravel : leased && seconds === 0 ? copy.checkDeadline : description}</p>
    {code && <div className="check-in-code">
      <div><span>{copy.checkInCode}</span><strong lang="en">{code}</strong></div>
      <button className="secondary" type="button" onClick={() => void copyCode()}><Clipboard size={16} aria-hidden /> {copy.copy}</button>
      {walkingRoute && <div className="walking-route">
        <a className="secondary" href={walkingRoute} target="_blank" rel="noopener noreferrer"><Route size={16} aria-hidden /> {copy.walkingRoute} <ArrowUpRight size={14} aria-hidden /></a>
        {inventory?.dataset === 'Simulation' && <small>{copy.simulationRoute}</small>}
      </div>}
      <small className={copyFeedback ? undefined : 'sr-only'} role="status">{copyFeedback && copy[copyFeedback]}</small>
    </div>}
    {leased && <p className="remaining" style={locale === 'hi' ? { fontFamily: devanagariFont } : undefined}><Clock3 size={16} aria-hidden /> {seconds > 0 ? copy.timeLeft(remaining) : copy.deadlineReached}</p>}
  </div>
}

export default function Volunteer() {
  const [locale, setLocale] = useState<VolunteerLocale>('en')
  const [criteria, setCriteria] = useState(initial)
  const [sizeDraft, setSizeDraft] = useState<string>()
  const [session, setSession] = useState<Session>()
  const [inventory, setInventory] = useState<Inventory>()
  const [ranked, setRanked] = useState<Result>()
  const [placement, setPlacement] = useState<Transition>()
  const [activeId, setActiveId] = useState<string>()
  const [pending, setPending] = useState<Pending>()
  const [busy, setBusy] = useState('')
  const [error, setError] = useState<Problem>()
  const [offline, setOffline] = useState(false)
  const [clock, setClock] = useState(0)
  const [syncedAt, setSyncedAt] = useState(0)
  const [cancelKey, setCancelKey] = useState<string>()
  const [confirmCancel, setConfirmCancel] = useState(false)
  const [connectionAttempt, setConnectionAttempt] = useState(0)
  const [checkingConnection, setCheckingConnection] = useState(false)
  const optionsHeading = useRef<HTMLHeadingElement>(null)
  const landmarkField = useRef<HTMLSelectElement>(null)
  const matchMapHeading = useRef<HTMLHeadingElement>(null)
  const [showMap, setShowMap] = useState(true)
  const [mapSelection, setMapSelection] = useState<ShelterId | null>(null)
  const copy = volunteerCopy[locale]
  const nextLocale = locale === 'en' ? 'hi' : 'en'
  const localeStyle = locale === 'hi' ? { fontFamily: devanagariFont } : undefined

  useEffect(() => {
    try {
      if (localStorage.getItem(localeKey) === 'hi') setLocale('hi')
    } catch {
      // The language can still be switched when storage is unavailable.
    }
  }, [])

  function changeLanguage() {
    setLocale(nextLocale)
    try {
      localStorage.setItem(localeKey, nextLocale)
    } catch {
      // Keep the language for this visit even when it cannot be saved.
    }
  }

  useEffect(() => {
    const saved = localStorage.getItem('gate3-volunteer-draft')
    if (!saved) return
    try {
      const draft = JSON.parse(saved) as Criteria
      if (draft.size >= 1 && draft.size <= 25 && Array.isArray(draft.access)) setCriteria(draft)
    } catch {
      localStorage.removeItem('gate3-volunteer-draft')
    }
  }, [])

  useEffect(() => {
    if (session) return
    let alive = true
    const savedId = sessionStorage.getItem(activeKey)
    const savedPending = sessionStorage.getItem(pendingKey)
    if (savedId) setActiveId(savedId)
    if (savedPending) {
      try {
        setPending(JSON.parse(savedPending))
      } catch {
        sessionStorage.removeItem(pendingKey)
      }
    }
    async function connect() {
      setCheckingConnection(true)
      try {
        let current = await getSession('volunteer')
        let response = await api.GET('/api/shelters', { headers: headers(current) })
        if (response.response.status === 401) {
          forgetSession('volunteer')
          sessionStorage.removeItem(activeKey)
          sessionStorage.removeItem(pendingKey)
          if (alive) { setActiveId(undefined); setPending(undefined) }
          current = await getSession('volunteer')
          response = await api.GET('/api/shelters', { headers: headers(current) })
        }
        const data = result(response)
        if (alive) { setSession(current); setInventory(data); setOffline(false); setError(undefined) }
      } catch (err) {
        if (alive) {
          const connectionFailed = !(err instanceof ApiError) || err.status >= 500
          setError(connectionFailed ? undefined : volunteerProblem(err))
          setOffline(connectionFailed)
        }
      } finally {
        if (alive) setCheckingConnection(false)
      }
    }
    void connect()
    window.addEventListener('online', connect)
    return () => { alive = false; window.removeEventListener('online', connect) }
  }, [connectionAttempt, session])

  useEffect(() => {
    if (!session) return
    let alive = true
    let updating = false
    async function refresh() {
      if (updating || !session) return
      updating = true
      try {
        const requests = [api.GET('/api/shelters', { headers: headers(session) }),
          activeId ? api.GET('/api/reservations/{reservation_id}', {
            params: { path: { reservation_id: activeId } }, headers: headers(session),
          }) : undefined] as const
        const [stock, status] = await Promise.all(requests)
        if (!alive) return
        if (stock.response.status === 401 || status?.response.status === 401) {
          forgetSession('volunteer')
          if (!cloud) {
            clearHandoff()
            sessionStorage.removeItem(pendingKey)
            setPending(undefined)
          } else {
            setPlacement(undefined)
            setRanked(undefined)
          }
          setOffline(true)
          setSession(undefined)
          return
        }
        setInventory(result(stock))
        if (status) {
          try {
            const latest = result(status)
            const received = Date.now()
            setPlacement(latest)
            setSyncedAt(received)
            setClock(received)
          } catch (err) {
            if (!(err instanceof ApiError) || err.status !== 404) throw err
            sessionStorage.removeItem(activeKey)
            setActiveId(undefined)
            setPlacement(undefined)
          }
        }
        setOffline(false)
      } catch {
        if (alive) setOffline(true)
      } finally {
        if (alive) setCheckingConnection(false)
        updating = false
      }
    }
    void refresh()
    const poll = setInterval(refresh, 1800)
    const tick = activeId ? setInterval(() => setClock(Date.now()), 1000) : undefined
    const disconnected = () => setOffline(true)
    window.addEventListener('offline', disconnected)
    window.addEventListener('online', refresh)
    return () => {
      alive = false
      clearInterval(poll)
      clearInterval(tick)
      window.removeEventListener('offline', disconnected)
      window.removeEventListener('online', refresh)
    }
  }, [session, activeId, connectionAttempt])

  const locked = Boolean(pending || (activeId && (!placement || activeStatuses.includes(placement.reservation.status))))
  const showGroupForm = !locked && !ranked && !placement
  const latestStock = inventory && ranked && Date.parse(inventory.server_time) >= Date.parse(ranked.server_time)
    ? inventory : undefined
  const resultsChanged = ranked && latestStock ? ranked.options.some(({ shelter }) => {
    const current = latestStock.shelters.find(site => site.id === shelter.id)
    return !current || current.version !== shelter.version || verificationOverdue(current.last_verified, latestStock.server_time)
  }) : false
  const lastReported = offline || resultsChanged
  const hasMatchMap = Boolean(ranked?.options.length && !locked && !placement)
  const showOptions = !showGroupForm || busy === 'search' || !!error || offline
  const matchPins = hasMatchMap ? ranked?.options.map(({ shelter }) => ({
    ...shelter, label: copy.free(shelter.available, lastReported),
    marker: lastReported ? '?' : String(shelter.available), current: !lastReported,
  })) ?? [] : []
  const selectedMatch = matchPins.find(pin => pin.id === mapSelection) ?? matchPins[0]
  const chooseMatch = useCallback((id: ShelterId) => {
    setMapSelection(id)
    document.getElementById(`match-${id}`)?.focus()
  }, [])
  const group = pending?.body ?? placement?.reservation.requirements ?? criteria
  const draftSize = sizeDraft === undefined ? criteria.size : Number(sizeDraft)
  const validSize = Number.isInteger(draftSize) && draftSize >= 1 && draftSize <= 25
  const searchCriteria: Criteria = {
    size: group.size,
    landmark: group.landmark ?? initial.landmark,
    profile: group.profile ?? initial.profile,
    stay_together: initial.stay_together,
    access: group.access ?? initial.access,
  }

  function clearHandoff() {
    setRanked(undefined)
    setMapSelection(null)
    setPlacement(undefined)
    setActiveId(undefined)
    setConfirmCancel(false)
    setCancelKey(undefined)
    sessionStorage.removeItem(activeKey)
  }

  function openGroupForm() {
    setCriteria(searchCriteria)
    setError(undefined)
    clearHandoff()
    requestAnimationFrame(() => landmarkField.current?.focus())
  }

  function startNextGroup() {
    setCriteria(initial)
    setSizeDraft(undefined)
    localStorage.removeItem('gate3-volunteer-draft')
    setError(undefined)
    clearHandoff()
    requestAnimationFrame(() => landmarkField.current?.focus())
  }
  function edit(change: Partial<Criteria>) {
    const draft = { ...criteria, ...change }
    setCriteria(draft)
    localStorage.setItem('gate3-volunteer-draft', JSON.stringify(draft))
    setRanked(undefined)
    setError(undefined)
  }

  function stepSize(delta: number) {
    setSizeDraft(undefined)
    edit({ size: criteria.size + delta })
  }

  async function find(event?: React.FormEvent) {
    event?.preventDefault()
    if (!session || locked || busy || offline) return
    setError(undefined)
    setBusy('search')
    try {
      const matches = result(await api.POST('/api/recommendations', { body: searchCriteria, headers: headers(session) }))
      setCriteria(searchCriteria)
      clearHandoff()
      setRanked(matches)
      requestAnimationFrame(() => optionsHeading.current?.focus())
    } catch (err) {
      setError(volunteerProblem(err))
    } finally {
      setBusy('')
    }
  }

  async function submitHold(operation: Pending) {
    if (!session || busy || offline) return
    setError(undefined)
    setBusy('hold')
    setPending(operation)
    sessionStorage.setItem(pendingKey, JSON.stringify(operation))
    try {
      const response = result(await api.POST('/api/holds', {
        body: operation.body, headers: headers(session), params: { header: { 'Idempotency-Key': operation.key } },
      }))
      setRanked(undefined)
      setActiveId(response.reservation.id)
      sessionStorage.setItem(activeKey, response.reservation.id)
      setPending(undefined)
      sessionStorage.removeItem(pendingKey)
      requestAnimationFrame(() => optionsHeading.current?.focus())
    } catch (err) {
      if (err instanceof ApiError && err.status < 500) {
        setPending(undefined)
        sessionStorage.removeItem(pendingKey)
        if (err.code === 'placement_unavailable') {
          try {
            const { rescue_id, shelter_id: _destination, ...body } = operation.body
            const matches = result(await api.POST('/api/recommendations', { body, headers: headers(session) }))
            setRanked({ ...matches, rescue_id })
          } catch {
            setRanked(undefined)
          }
        }
      }
      setError(volunteerProblem(err))
    } finally {
      setBusy('')
    }
  }

  async function cancel() {
    if (!session || !activeId || busy || offline) return
    const key = cancelKey ?? operationKey()
    setCancelKey(key)
    setBusy('cancel')
    setError(undefined)
    try {
      result(await api.POST('/api/reservations/{reservation_id}/cancel', {
        params: { path: { reservation_id: activeId }, header: { 'Idempotency-Key': key } }, headers: headers(session),
      }))
      const latest = result(await api.GET('/api/reservations/{reservation_id}', {
        params: { path: { reservation_id: activeId } }, headers: headers(session),
      }))
      setPlacement(latest)
      setConfirmCancel(false)
      setCancelKey(undefined)
    } catch (err) {
      setError(volunteerProblem(err))
    } finally {
      setBusy('')
    }
  }

  return <Frame role="volunteer" adapter={inventory?.adapter} dataset={inventory?.dataset} environment={inventory?.environment}>
    <div className="page-intro volunteer-intro" lang={locale} style={localeStyle}>
      <div className="volunteer-intro-line">
        <h1 style={locale === 'hi' ? { letterSpacing: 'normal', lineHeight: 1.28 } : undefined}>{copy.title}</h1>
        <button className="secondary" type="button" lang={nextLocale} onClick={changeLanguage}
          style={{ flexShrink: 0, fontFamily: nextLocale === 'hi' ? devanagariFont : undefined }}>
          {nextLocale === 'hi' ? 'हिंदी' : 'English'}
        </button>
      </div>
      <p>{copy.intro}</p>
      {cloud && !session && <button className="primary sign-in-action" onClick={() => void signIn("/volunteer").catch(err => setError({ raw: err.message }))}>{copy.signIn}</button>}
    </div>

    <div className={`workspace-grid volunteer-workspace${showGroupForm ? '' : ' volunteer-matched'}${hasMatchMap ? ' volunteer-with-map' : ''}`} lang={locale} style={localeStyle}>
      <section className={showGroupForm ? 'panel' : 'group-summary'} aria-labelledby="needs-title">
        {showGroupForm ? <>
        <div className="panel-heading">
          <h2 id="needs-title">{copy.groupNeeds}</h2>
        </div>
        <form className="group-form" onSubmit={find}>
          <fieldset disabled={locked || busy !== ''}>
            <div className="field">
              <label htmlFor="landmark">{copy.nearbyLandmark}</label>
              <div className="input-icon"><LocateFixed size={17} aria-hidden /><select id="landmark" ref={landmarkField} value={criteria.landmark} onChange={event => edit({ landmark: event.target.value as Criteria['landmark'] })}>
                {Object.entries(copy.landmarks).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select><ChevronDown className="select-chevron" size={16} aria-hidden /></div>
            </div>
            <div className="field-pair">
              <div className="field">
                <label htmlFor="group-size">{copy.groupSize}</label>
                <div className="stepper">
                  <button type="button" aria-label={copy.decreaseSize} disabled={criteria.size <= 1} onClick={() => stepSize(-1)}><Minus size={17} aria-hidden /></button>
                  <input id="group-size" type="number" min={1} max={25} inputMode="numeric" required value={sizeDraft ?? criteria.size} aria-invalid={!validSize} aria-describedby={validSize ? undefined : 'group-size-error'}
                    onChange={event => {
                      const value = event.target.valueAsNumber
                      setSizeDraft(event.target.value)
                      if (Number.isInteger(value) && value >= 1 && value <= 25) edit({ size: value })
                    }} onBlur={() => { if (validSize) setSizeDraft(undefined) }} />
                  <button type="button" aria-label={copy.increaseSize} disabled={criteria.size >= 25} onClick={() => stepSize(1)}><Plus size={17} aria-hidden /></button>
                </div>
                {!validSize && <small id="group-size-error" className="danger-text">{copy.sizeError}</small>}
              </div>
              <div className="field">
                <label htmlFor="profile">{copy.whoNeedsShelter}</label>
                <div className="input-icon"><select id="profile" value={criteria.profile} onChange={event => edit({ profile: event.target.value as Criteria['profile'] })}>
                  {Object.entries(copy.profiles).map(([value, label]) => <option key={value} value={value}>{value === 'general' ? copy.generalGroup : label}</option>)}
                </select><ChevronDown className="select-chevron" size={16} aria-hidden /></div>
              </div>
            </div>
            <div className="field access-field">
              <label id="access-label"><Accessibility size={16} aria-hidden /> {copy.accessibility}</label>
              <div className="chips" role="group" aria-labelledby="access-label">
                {(Object.keys(copy.access) as Criteria['access']).map(value => {
                  const checked = criteria.access.includes(value)
                  return <button key={value} type="button" aria-pressed={checked} className="chip" onClick={() => edit({
                    access: checked ? criteria.access.filter(item => item !== value) : [...criteria.access, value],
                  })}>{checked ? <Check size={14} aria-hidden /> : <Plus size={14} aria-hidden />}{copy.access[value]}</button>
                })}
              </div>
            </div>
            <button className="primary find-button" disabled={!session || !validSize || offline} type="submit"><Route size={18} aria-hidden /> {busy === 'search' ? copy.findingShelters : copy.findShelters} <ArrowRight size={18} aria-hidden /></button>
          </fieldset>
        </form>
        <div className="privacy"><ShieldCheck size={15} aria-hidden /> {copy.privacy}</div>
        </> : <>
          <UsersRound size={20} aria-hidden />
          <div>
            <h2 id="needs-title">{copy.profiles[searchCriteria.profile]} · {copy.people(group.size)}</h2>
            <p>{copy.landmarks[searchCriteria.landmark]}{searchCriteria.access.length > 0 && ` · ${searchCriteria.access.map(value => copy.access[value]).join(', ')}`}</p>
          </div>
          {!locked && <button className="quiet" disabled={!!busy} type="button" onClick={openGroupForm}><Pencil size={15} aria-hidden /> {copy.editGroup}</button>}
        </>}
      </section>

      {showOptions ? <section className="panel volunteer-options" aria-labelledby="options-title">
        <div className="panel-heading">
          <h2 id="options-title" tabIndex={-1} ref={optionsHeading}>{placement || activeId || pending ? copy.shelterRequest : copy.options}</h2>
          <DatasetBadge dataset={inventory?.dataset === 'Operator-verified' ? copy.verifiedDataset : copy.simulation} />
        </div>
        {error && <Notice alert>{locale === 'hi' && error.translation ? copy.errors[error.translation] : <span lang="en">{error.raw}</span>}</Notice>}
        {offline && <div className="connection-notice">
          <Notice>{locked ? copy.statusInterrupted : copy.connectionInterrupted}</Notice>
          <button type="button" className="secondary" disabled={checkingConnection} onClick={() => {
            setCheckingConnection(true)
            setConnectionAttempt(value => value + 1)
          }}>{checkingConnection ? copy.checkingConnection : copy.retryConnection}</button>
        </div>}
        {pending ? <div className="handoff">
          <h3>{copy.pending}</h3>
          <p>{copy.pendingDetail}</p>
          <button className="secondary" disabled={!session || !!busy || offline} onClick={() => void submitHold(pending)}>{copy.retryHold}</button>
        </div> :
          placement ? <>
            <HoldDetails key={`${placement.reservation.id}:${placement.reservation.status}`} placement={placement} elapsed={Math.max(0, (clock - syncedAt) / 1000)} offline={offline} locale={locale} inventory={inventory} />
            {placement.reservation.status === 'checked_in' && <button className="secondary alternate-action" onClick={startNextGroup}>{copy.nextGroup} <ArrowRight size={16} aria-hidden /></button>}
            {['rejected', 'expired', 'cancelled', 'checked_out'].includes(placement.reservation.status) &&
              <button className="primary alternate-action" disabled={!!busy || offline} onClick={() => void find()}>{copy.findAnother} <ArrowRight size={16} aria-hidden /></button>}
            {(placement.reservation.status === 'held' || placement.reservation.status === 'confirmed') && <>
              {confirmCancel ? <div className="cancel-request">
                <p>{copy.askToCancel}</p>
                <div className="action-row"><button className="secondary danger-text" disabled={!!busy || offline} onClick={() => void cancel()}>{busy === 'cancel' ? copy.cancelling : copy.releasePlaces}</button><button className="quiet" disabled={!!busy} onClick={() => setConfirmCancel(false)}>{copy.keepRequest}</button></div>
              </div> : <div className="action-row">
                {placement.reservation.status === 'held' && !cloud && <Link className="secondary" href={`/shelter?site=${placement.reservation.shelter_id}`} target="_blank" rel="noopener noreferrer">{copy.openCaretaker} <ArrowUpRight size={16} aria-hidden /></Link>}
                <button className="quiet danger-text" disabled={!!busy || offline} onClick={() => setConfirmCancel(true)}>{copy.cancelRequest}</button>
              </div>}
            </>}
          </> : activeId ? <Notice>{copy.refreshingHold}</Notice> : ranked ? <>
            {resultsChanged && !offline && <div className="connection-notice">
              <Notice>{copy.resultsChanged}</Notice>
              <button type="button" className="primary" disabled={!!busy} onClick={() => void find()}>{copy.refreshAvailability}</button>
            </div>}
            <div className="list-caption"><span>{copy.eligible(ranked.options.length)}</span><span>{copy.distanceHeading}</span></div>
            {hasMatchMap && <button type="button" className="secondary matches-map-link" aria-controls="match-map" onClick={() => {
              setShowMap(true)
              requestAnimationFrame(() => matchMapHeading.current?.focus())
            }}><Map size={16} aria-hidden /> {copy.jumpToMap}</button>}
            {ranked.options.length === 0 && <>
              <Notice>{copy.noFit}</Notice>
              <div className="action-row">
                <button className="secondary" onClick={() => void find()} disabled={!!busy || offline}>{copy.refreshAvailability}</button>
                <button className="quiet" onClick={openGroupForm}>{copy.editDetails}</button>
              </div>
            </>}
            <div className="options-list">
              {ranked.options.map((option, index) => <article className={`option-card${index === 0 ? ' option-best' : ''}${mapSelection === option.shelter.id ? ' option-map-selected' : ''}`} key={option.shelter.id}>
                <div className="option-top">
                  <div>
                    {index === 0 && <span className="recommended">{copy.bestMatch}</span>}
                    <h3 id={`match-${option.shelter.id}`} tabIndex={-1} lang="en">{option.shelter.name}</h3>
                    <div className="option-meta"><span><MapPin size={14} aria-hidden /> {copy.distance(option.distance_m)}</span><span><Clock3 size={14} aria-hidden /> {copy.verified(option.shelter.last_verified, latestStock?.server_time ?? ranked.server_time)}</span>{criteria.access.map(access => <span key={access}><Accessibility size={14} aria-hidden /> {copy.access[access]}</span>)}</div>
                  </div>
                  <div className="option-capacity">
                    {lastReported ? <small>{copy.free(option.shelter.available, true)}</small> : <><b>{option.shelter.available}</b><small>{copy.freePlaces}</small></>}
                  </div>
                </div>
                <details className="rank-details"><summary>{copy.rankingDetails}</summary><p className="option-reasons" lang="en">{option.reasons.join(' · ')}</p><small lang="en">Travel {option.score.travel} · Scarcity {option.score.capacity_preservation} · Utilisation {option.score.utilisation} · Age {option.score.verification_age} · Total {option.score.total}</small></details>
                <button className={`${index === 0 ? "primary" : "secondary"} request-button`} disabled={!!busy || !session || lastReported} aria-label={copy.requestAt(option.shelter.name)} onClick={() => void submitHold({
                  key: operationKey(), body: { ...criteria, rescue_id: ranked.rescue_id, shelter_id: option.shelter.id },
                })}>{copy.requestHold} <ArrowRight size={16} aria-hidden /></button>
              </article>)}
            </div>
            {ranked.excluded.length > 0 && <details className="excluded"><summary>{copy.excluded(ranked.excluded.length)}</summary>
              {ranked.excluded.map(row => <p key={row.shelter_id}><strong lang="en">{row.name}</strong> · {row.reasons.map(reason => copy.exclusionReasons[reason]).join(' · ')}</p>)}
            </details>}
          </> : <>
            <div className="match-empty" role="status">
              <strong>{busy === 'search' ? copy.checkingAvailability : copy.matchesHere}</strong>
              <p>{busy === 'search' ? copy.checkingDetail : copy.searchDetail}</p>
            </div>
          </>}
        {ranked && <div className="panel-note"><HeartHandshake size={16} aria-hidden /> {copy.caretakerOnly}</div>}
      </section> : null}
      {hasMatchMap && <aside className="panel volunteer-map" aria-labelledby="match-map-title">
        <div className="panel-heading atlas-heading"><div>
          <h2 id="match-map-title" ref={matchMapHeading} tabIndex={-1}>{copy.mapTitle}</h2>
          <p>{inventory?.dataset === 'Operator-verified' ? copy.distanceHeading : copy.mapSimulation}</p>
        </div>
          <button type="button" className="secondary map-toggle" aria-expanded={showMap} aria-controls="match-map" onClick={() => setShowMap(value => !value)}>
            {showMap ? copy.hideMap : copy.viewMap}
          </button>
        </div>
        <div id="match-map" hidden={!showMap}>
          {showMap && <ShelterMap pins={matchPins} selected={selectedMatch?.id ?? null} choose={chooseMatch}
            label={copy.mapTitle} resetLabel={copy.fitMap} loadingLabel={copy.mapLoading} unavailableLabel={copy.mapUnavailable} />}
          {showMap && selectedMatch && <p className="match-map-selection"><strong lang="en">{selectedMatch.name}</strong><span>{selectedMatch.label}</span></p>}
        </div>
      </aside>}
    </div>
  </Frame>
}
