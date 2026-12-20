'use client'

import { LocateFixed } from 'lucide-react'
import type { Map as MapInstance, Marker as MapMarker } from 'maplibre-gl'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { Shelter, ShelterId } from '@/lib/api'
import 'maplibre-gl/dist/maplibre-gl.css'

const style = process.env.NEXT_PUBLIC_GATE3_MAP_STYLE ?? 'https://tiles.openfreemap.org/styles/positron'

export type ShelterPin = Pick<Shelter, 'id' | 'name' | 'latitude' | 'longitude'> & {
  label: string
  marker: string
  current: boolean
}

export function ShelterMap({ pins, selected, choose, label, resetLabel, loadingLabel, unavailableLabel }: {
  pins: ShelterPin[]
  selected: ShelterId | null
  choose: (id: ShelterId) => void
  label: string
  resetLabel: string
  loadingLabel: string
  unavailableLabel: string
}) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<MapInstance>(null)
  const markers = useRef(new Map<ShelterId, MapMarker>())
  const fitted = useRef('')
  const fitRef = useRef<() => void>(() => {})
  const [library, setLibrary] = useState<typeof import('maplibre-gl')>()
  const [mapStatus, setMapStatus] = useState<'loading' | 'ready' | 'unavailable'>('loading')

  useEffect(() => {
    let live = true
    let instance: MapInstance | undefined
    const placeMarkers = markers.current
    void import('maplibre-gl').then(module => {
      if (!live || !container.current) return
      module.setWorkerUrl(new URL('maplibre-gl/dist/maplibre-gl-worker.mjs', import.meta.url).href)
      instance = new module.Map({
        container: container.current, style, center: [77.209, 28.5665], zoom: 15,
        attributionControl: { compact: true }, cooperativeGestures: true,
      })
      instance.on('error', () => { if (live) setMapStatus('unavailable') })
      instance.on('load', () => {
        if (!live) return
        setMapStatus('ready')
        instance?.resize()
        fitRef.current()
      })
      instance.addControl(new module.NavigationControl({ showCompass: false }), 'top-right')
      map.current = instance
      setLibrary(module)
    }).catch(() => { if (live) setMapStatus('unavailable') })
    return () => {
      live = false
      placeMarkers.forEach(marker => marker.remove())
      placeMarkers.clear()
      instance?.remove()
      map.current = null
      fitted.current = ''
    }
  }, [])

  const fit = useCallback(() => {
    if (!map.current || !library || !pins.length) return
    map.current.resize()
    const bounds = new library.LngLatBounds()
    pins.forEach(pin => bounds.extend([pin.longitude, pin.latitude]))
    map.current.fitBounds(bounds, { padding: { top: 50, right: 50, bottom: 82, left: 50 }, maxZoom: 16, duration: 0 })
  }, [library, pins])

  useEffect(() => {
    fitRef.current = fit
  }, [fit])

  useEffect(() => {
    if (!map.current || !library) return
    const liveMap = map.current
    const placeMarkers = markers.current
    placeMarkers.forEach((marker, id) => {
      if (pins.some(pin => pin.id === id)) return
      marker.remove()
      placeMarkers.delete(id)
    })
    for (const pin of pins) {
      let marker = placeMarkers.get(pin.id)
      if (!marker) {
        const element = document.createElement('button')
        element.type = 'button'
        element.className = 'map-pin'
        element.addEventListener('click', () => choose(pin.id))
        marker = new library.Marker({ element }).setLngLat([pin.longitude, pin.latitude]).addTo(liveMap)
        placeMarkers.set(pin.id, marker)
      }
      marker.setLngLat([pin.longitude, pin.latitude])
      const element = marker.getElement()
      element.classList.toggle('map-pin-active', pin.id === selected)
      element.classList.toggle('map-pin-unavailable', !pin.current)
      element.textContent = pin.marker
      element.setAttribute('aria-label', `${pin.name}, ${pin.label}`)
      element.setAttribute('aria-pressed', String(pin.id === selected))
    }
    const locations = pins.map(pin => `${pin.id}:${pin.longitude},${pin.latitude}`).join('|')
    if (locations !== fitted.current) {
      fitted.current = locations
      fit()
    }
  }, [pins, library, selected, choose, fit])

  return <div className="map-area">
    <div className="shelter-map" role="region" ref={container} aria-label={label} aria-busy={mapStatus === 'loading'} data-map-status={mapStatus} />
    {library && pins.length > 0 && <button className="map-reset" type="button" onClick={fit} aria-label={resetLabel} title={resetLabel}><LocateFixed size={18} aria-hidden /></button>}
    {mapStatus !== 'ready' && <p className="map-unavailable" role="status">{mapStatus === 'loading' ? loadingLabel : unavailableLabel}</p>}
  </div>
}
