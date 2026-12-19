'use client'

import { ArrowUpRight, BedDouble, ChevronRight, Map as MapIcon, MapPin } from 'lucide-react'
import type { Map as MapInstance, Marker as MapMarker } from 'maplibre-gl'
import Link from 'next/link'
import { useCallback, useEffect, useRef, useState } from 'react'
import { ageLabel, api, getSession, headers, message, profileNames, result, verificationOverdue } from '@/lib/api'
import type { Inventory, Reservation, Shelter, ShelterId } from '@/lib/api'
import { cloud, signIn } from '@/lib/cloud-auth'
import { ConnectionNotice, DatasetBadge, Frame, Notice } from './frame'
import 'maplibre-gl/dist/maplibre-gl.css'

const style = process.env.NEXT_PUBLIC_GATE3_MAP_STYLE ?? 'https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json'

function availability(site: Shelter, checkedAt: string, disconnected: boolean) {
  if (disconnected) return { label: 'Last reported', marker: '?', current: false }
  if (site.intake === 'paused') return { label: 'Paused', marker: '×', current: false }
  if (verificationOverdue(site.last_verified, checkedAt)) {
    return { label: 'Verification overdue', marker: '?', current: false }
  }
  return { label: `${site.available} free`, marker: String(site.available), current: true }
}

function ShelterMap({ shelters, selected, choose, checkedAt, disconnected }: {
  shelters: Shelter[]; selected: ShelterId | null; choose: (id: ShelterId) => void; checkedAt: string; disconnected: boolean
}) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<MapInstance>(null)
  const placeMarkers = useRef(new Map<ShelterId, MapMarker>())
  const [library, setLibrary] = useState<typeof import('maplibre-gl')>()
  const [mapFailed, setMapFailed] = useState(false)

  useEffect(() => {
    let live = true
    let instance: MapInstance | undefined
    void import('maplibre-gl').then(module => {
      if (!live || !container.current) return
      module.setWorkerUrl(new URL('maplibre-gl/dist/maplibre-gl-worker.mjs', import.meta.url).href)
      instance = new module.Map({
        container: container.current, style, center: [77.209, 28.5665], zoom: 14,
        attributionControl: { compact: true }, cooperativeGestures: true,
      })
      instance.on('error', () => { if (!instance?.isStyleLoaded()) setMapFailed(true) })
      instance.on('load', () => setMapFailed(false))
      instance.addControl(new module.NavigationControl({ showCompass: false }), 'top-right')
      map.current = instance
      setLibrary(module)
    }).catch(() => { if (live) setMapFailed(true) })
    return () => {
      live = false
      placeMarkers.current.forEach(marker => marker.remove())
      placeMarkers.current.clear()
      instance?.remove()
      map.current = null
    }
  }, [])

  useEffect(() => {
    if (!map.current || !library) return
    const liveMap = map.current
    const markers = placeMarkers.current
    markers.forEach((marker, id) => {
      if (shelters.some(site => site.id === id)) return
      marker.remove()
      markers.delete(id)
    })
    for (const site of shelters) {
      let marker = markers.get(site.id)
      if (!marker) {
        const element = document.createElement('button')
        element.type = 'button'
        element.addEventListener('click', () => choose(site.id))
        marker = new library.Marker({ element }).setLngLat([site.longitude, site.latitude]).addTo(liveMap)
        markers.set(site.id, marker)
      }
      const element = marker.getElement()
      const status = availability(site, checkedAt, disconnected)
      element.classList.add('map-pin')
      element.classList.toggle('map-pin-active', site.id === selected)
      element.classList.toggle('map-pin-unavailable', !status.current)
      element.textContent = status.marker
      element.setAttribute('aria-label', `${site.name}, ${status.label}`)
      element.setAttribute('aria-pressed', String(site.id === selected))
    }
  }, [shelters, library, selected, choose, checkedAt, disconnected])

  return <div className="map-area">
    <div className="shelter-map" ref={container} aria-label="Map of synthetic shelter coordinates" />
    {mapFailed && <div className="map-unavailable" role="status">The base map is unavailable. Use the shelter list to inspect inventory.</div>}
  </div>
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
        if (live) { setData(snapshot); setError(''); setSelection(current => current ?? snapshot.inventory.shelters[0]?.id ?? null) }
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
  const paused = shelters.filter(row => row.intake === 'paused')
  return <Frame role="operations" adapter={inventory?.adapter} environment={inventory?.environment} dataset={inventory?.dataset}>
    <div className="page-intro"><h1>Shelter operations</h1><p>See available places, active holds, and when caretakers last verified inventory.</p></div>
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
    {paused.length > 0 && <Notice>{paused.map(site => site.name).join(', ')} paused intake. Existing placements stay in place. <Link className="inline-link" href="/replay">See how new arrivals are replanned in replay.</Link></Notice>}
    <div className="operations-grid">
      <section className="panel" aria-labelledby="cluster-title">
        <div className="panel-heading"><div className="heading-icon"><MapPin size={20} aria-hidden /></div>
          <div><h2 id="cluster-title">AIIMS shelter cluster</h2><p>{inventory?.dataset === 'Operator-verified' ? 'Staff-reported inventory' : 'Synthetic shelter locations'}</p></div><DatasetBadge dataset={inventory?.dataset} /></div>
        <div className="inventory-list">
          {inventory?.shelters.map(row => {
            const status = availability(row, inventory.server_time, !!error)
            return <button type="button" key={row.id} className="inventory-row site-choice" aria-pressed={row.id === selection} aria-controls="selected-shelter" onClick={() => choose(row.id)}>
            <span className="inventory-icon"><BedDouble size={17} aria-hidden /></span>
            <span><strong>{row.name}</strong><small>Verified {ageLabel(row.last_verified, inventory.server_time)}</small></span>
            <span className="site-choice-end"><b className={status.current ? 'availability' : 'muted'}>{status.label}</b><ChevronRight size={16} aria-hidden /></span>
          </button>
          })}
          {!inventory && !error && <p className="muted" role="status">Loading shelter inventory…</p>}
        </div>
        <button className="secondary map-toggle" aria-expanded={showMap} aria-controls="operations-map" onClick={() => setShowMap(value => !value)}><MapIcon size={16} aria-hidden /> {showMap ? 'Hide map' : 'Show map'}</button>
        <div id="operations-map" hidden={!showMap}>{showMap && <ShelterMap shelters={inventory?.shelters ?? []} selected={selection} choose={choose} checkedAt={inventory?.server_time ?? ''} disconnected={!!error} />}</div>
      </section>
      <section className="panel" id="selected-shelter" aria-labelledby="site-title">
        <div className="panel-heading"><div><h2 id="site-title" tabIndex={-1} ref={siteHeading}>{site?.name ?? 'Shelter details'}</h2><p>{site ? `${profileNames[site.policy]} · Intake ${site.intake}` : 'Select a shelter from the list.'}</p></div></div>
        {site && <>
          {selectedStatus && !selectedStatus.current && <Notice>{selectedStatus.label}. The counts below show the last reported inventory.</Notice>}
          <div className="stats"><div><small>Free</small><b>{site.available}</b></div><div><small>Held</small><b>{site.held}</b></div>
            <div><small>Occupied</small><b>{site.occupied}</b></div><div><small>Capacity</small><b>{site.capacity}</b></div></div>
          <div className="list-caption">Current placements</div>
          {active.length ? <ul className="plan-stock">{active.map(row => <li key={row.id}><strong>{row.alias} · {row.requirements.size}</strong><span>{row.status.replaceAll('_', ' ')}</span></li>)}</ul> : <p className="muted">No active reservations.</p>}
          {!cloud && <Link className="secondary alternate-action" href={`/shelter?site=${site.id}`}>Open caretaker desk <ArrowUpRight size={16} aria-hidden /></Link>}
        </>}
      </section>
    </div>
  </Frame>
}
