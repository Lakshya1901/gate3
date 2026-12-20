'use client'

import { ArrowUpRight, BedDouble, ChevronRight, Map as MapIcon } from 'lucide-react'
import Link from 'next/link'
import { useCallback, useEffect, useRef, useState } from 'react'
import { ageLabel, api, getSession, headers, message, profileNames, result, verificationOverdue } from '@/lib/api'
import type { Inventory, Reservation, Shelter, ShelterId } from '@/lib/api'
import { cloud, signIn } from '@/lib/cloud-auth'
import { ConnectionNotice, DatasetBadge, Frame, Notice } from './frame'
import { ShelterMap } from './shelter-map'

function availability(site: Shelter, checkedAt: string, disconnected: boolean) {
  if (disconnected) return { label: 'Last reported', marker: '?', current: false }
  if (site.intake === 'paused') return { label: 'Paused', marker: '×', current: false }
  if (verificationOverdue(site.last_verified, checkedAt)) {
    return { label: 'Verification overdue', marker: '?', current: false }
  }
  return { label: `${site.available} free`, marker: String(site.available), current: true }
}

export default function Operations() {
  const [data, setData] = useState<{ inventory: Inventory; reservations: Reservation[] }>()
  const [error, setError] = useState('')
  const [selection, setSelection] = useState<ShelterId | null>(null)
  const [showMap, setShowMap] = useState(true)
  const [refreshAttempt, setRefreshAttempt] = useState(0)
  const [checkingConnection, setCheckingConnection] = useState(false)
  const siteHeading = useRef<HTMLHeadingElement>(null)
  const choose = useCallback((id: ShelterId) => {
    setSelection(id)
    if (window.matchMedia('(max-width: 760px)').matches) {
      requestAnimationFrame(() => siteHeading.current?.focus())
    }
  }, [])
  useEffect(() => {
    let live = true
    let busy = false
    async function load() {
      if (busy) return
      busy = true
      try {
        const session = await getSession('dispatcher')
        const snapshot = result(await api.GET('/api/operations', { headers: headers(session) }))
        if (live) {
          setData(snapshot)
          setError('')
          const { shelters, server_time } = snapshot.inventory
          setSelection(current => shelters.some(site => site.id === current) ? current :
            (shelters.find(site => site.available > 0 && availability(site, server_time, false).current) ?? shelters[0])?.id ?? null)
        }
      } catch (err) {
        if (live) setError(message(err))
      } finally {
        if (live) setCheckingConnection(false)
        busy = false
      }
    }
    void load()
    const timer = setInterval(load, 3500)
    const disconnected = () => setError('Connection interrupted.')
    window.addEventListener('offline', disconnected)
    window.addEventListener('online', load)
    return () => {
      live = false
      clearInterval(timer)
      window.removeEventListener('offline', disconnected)
      window.removeEventListener('online', load)
    }
  }, [refreshAttempt])
  const inventory = data?.inventory
  const shelters = inventory?.shelters ?? []
  const verifiedFree = inventory?.shelters.reduce((sum, row) =>
    sum + (availability(row, inventory.server_time, false).current ? row.available : 0), 0) ?? 0
  const totalHeld = shelters.reduce((sum, row) => sum + row.held, 0)
  const totalOccupied = shelters.reduce((sum, row) => sum + row.occupied, 0)
  const openSites = shelters.filter(row => row.intake === 'open').length
  const site = shelters.find(row => row.id === selection)
  const selectedStatus = site && inventory && availability(site, inventory.server_time, !!error)
  const active = data?.reservations.filter(row => row.shelter_id === selection) ?? []
  const pins = inventory ? shelters.map(row => ({
    ...row, ...availability(row, inventory.server_time, !!error),
  })) : []
  return <Frame role="operations" adapter={inventory?.adapter} environment={inventory?.environment} dataset={inventory?.dataset}>
    <div className="page-intro operations-intro"><h1>Shelter operations</h1><p>Choose a shelter to see where there’s room and who is expected.</p></div>
    {inventory && <div className="stats cluster-stats" role="group" aria-label="Cluster summary">
      <div><small>{error ? 'Last reported free' : 'Verified free'}</small><b className={error ? 'muted' : 'availability'}>{verifiedFree}</b></div>
      <div><small>Places held</small><b>{totalHeld}</b></div>
      <div><small>Places occupied</small><b>{totalOccupied}</b></div>
      <div><small>Open shelters</small><b>{openSites} / {shelters.length}</b></div>
    </div>}
    {error && (inventory || !cloud ? <ConnectionNotice retrying={checkingConnection} retry={() => {
      setCheckingConnection(true)
      setRefreshAttempt(value => value + 1)
    }}>{inventory ? 'Updates paused. The inventory and placements are from the last refresh.' : error}</ConnectionNotice> : <Notice alert>{error}</Notice>)}
    {cloud && !data && <button className="primary" onClick={() => void signIn('/operations').catch(err => setError(err.message))}>Sign in</button>}
    <div className="operations-grid">
      <section className="panel operations-atlas" aria-labelledby="cluster-title">
        <div className="panel-heading atlas-heading">
          <div><h2 id="cluster-title">AIIMS shelter cluster</h2><p>{inventory?.dataset === 'Operator-verified' ? 'Staff-reported inventory' : 'Synthetic shelter locations'}</p></div>
          {inventory && <DatasetBadge dataset={inventory.dataset} />}
        </div>
        {!inventory && !error && <p className="muted" role="status">Loading shelter inventory…</p>}
        {inventory && <>
          <div id="operations-map" hidden={!showMap}>
            {showMap && <ShelterMap pins={pins} selected={selection} choose={choose}
              label={inventory.dataset === 'Operator-verified' ? 'Map of shelters' : 'Map of synthetic shelter coordinates'}
              resetLabel="Fit all shelters on map" loadingLabel="Loading streets…" unavailableLabel="The base map is unavailable. Use the shelter list to inspect inventory." />}
          </div>
          <div className="atlas-foot">
            <div className="map-legend" role="group" aria-label="Map key"><span><i aria-hidden>6</i> Verified places</span><span><i aria-hidden>?</i> Needs verification</span><span><i aria-hidden>×</i> Paused</span></div>
            <button className="secondary map-toggle" aria-expanded={showMap} aria-controls="operations-map" onClick={() => setShowMap(value => !value)}><MapIcon size={16} aria-hidden /> {showMap ? 'Hide map' : 'Show map'}</button>
          </div>
        </>}
      </section>
      <div className="operations-sidebar">
        <section className="panel" id="selected-shelter" aria-labelledby="site-title">
          <div className="panel-heading selected-heading"><div><h2 id="site-title" tabIndex={-1} ref={siteHeading}>{site?.name ?? 'Shelter details'}</h2>
            <p>{site && inventory ? `${profileNames[site.policy]} · Intake ${site.intake} · Verified ${ageLabel(site.last_verified, inventory.server_time)}` : 'Choose a shelter on the map or in the list.'}</p></div></div>
          {site && <>
            {selectedStatus && !selectedStatus.current && <Notice>{selectedStatus.label}. These are the last reported counts.</Notice>}
            <div className="capacity-visual" aria-hidden="true">
              <span className="capacity-free" style={{ flexGrow: site.available }} />
              <span className="capacity-held" style={{ flexGrow: site.held }} />
              <span className="capacity-occupied" style={{ flexGrow: site.occupied }} />
            </div>
            <div className="site-capacity" role="group" aria-label="Shelter capacity">
              <div><b>{site.available}</b><small><i className="capacity-free" /> Free</small></div>
              <div><b>{site.held}</b><small><i className="capacity-held" /> Held</small></div>
              <div><b>{site.occupied}</b><small><i className="capacity-occupied" /> Occupied</small></div>
              <div><b>{site.capacity}</b><small>Total</small></div>
            </div>
            <div className="list-caption">Current placements</div>
            {active.length ? <ul className="plan-stock">{active.map(row => <li key={row.id}><strong>{row.alias} · {row.requirements.size}</strong><span>{row.status.replaceAll('_', ' ')}</span></li>)}</ul> : <p className="muted">No active reservations.</p>}
            {!cloud && <Link className="secondary alternate-action" href={`/shelter?site=${site.id}`}>Open caretaker desk <ArrowUpRight size={16} aria-hidden /></Link>}
          </>}
        </section>
        {inventory && <section className="panel operations-directory" aria-labelledby="shelter-list-title">
          <div className="panel-heading"><h2 id="shelter-list-title">All shelters</h2></div>
          <div className="inventory-list">
            {shelters.map(row => {
              const status = availability(row, inventory.server_time, !!error)
              return <button type="button" key={row.id} className="inventory-row site-choice" aria-pressed={row.id === selection} aria-controls="selected-shelter" onClick={() => choose(row.id)}>
                <span className="inventory-icon"><BedDouble size={17} aria-hidden /></span>
                <span><strong>{row.name}</strong><small>Verified {ageLabel(row.last_verified, inventory.server_time)}</small></span>
                <span className="site-choice-end"><b className={status.current ? 'availability' : 'muted'}>{status.label}</b><ChevronRight size={16} aria-hidden /></span>
              </button>
            })}
          </div>
        </section>}
      </div>
    </div>
  </Frame>
}
