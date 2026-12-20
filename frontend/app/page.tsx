import { ArrowRight, ArrowUpRight, HeartHandshake, MapPin } from 'lucide-react'
import Link from 'next/link'
import { Frame } from '@/components/frame'
import { cloud } from '@/lib/cloud-auth'
import evidence from '@/lib/historical.json'

export default function Home() {
  return <Frame role="home">
    <section className="home-opening" aria-labelledby="home-title">
      <div className="home-copy">
        <p className="home-location"><MapPin size={15} aria-hidden /> AIIMS Gate 3 · Delhi</p>
        <h1 id="home-title">Hold verified shelter for the <em>whole group.</em></h1>
        <p>Find verified places for a group on a winter night. A caretaker confirms the hold before anyone sets out.</p>
        <div className="home-actions">
          <Link href="/demo" className="primary"><HeartHandshake size={18} aria-hidden /> {cloud ? 'Launch handoff demo' : 'Launch split-screen demo'} <ArrowRight size={18} aria-hidden /></Link>
          <Link href="/volunteer" className="primary home-mobile-action">Find shelter <ArrowRight size={18} aria-hidden /></Link>
          <Link href="/replay" className="secondary">Watch CP-SAT replay</Link>
        </div>
      </div>
      <figure className="occupancy-figure">
        <figcaption><span>Historical</span><h2>Night shelter occupancy</h2><p>11 December 2026 · AIIMS Gate 3, Delhi</p></figcaption>
        <div className="occupancy-legend"><span><i /> Reported occupants</span><span><i /> Listed capacity</span></div>
        <div className="occupancy-bars">
          {evidence.rows.map(row => <div className="occupancy-line" key={row.code}>
            <div><span>Shelter {row.code}</span><strong>{row.reported_occupancy} <small>/ {row.listed_capacity}</small></strong></div>
            <div className="occupancy-track" role="img" aria-label={`Shelter ${row.code} reported ${row.reported_occupancy} occupants against a listed capacity of ${row.listed_capacity}`}>
              <span style={{width: `${row.reported_occupancy / 30 * 100}%`}} />
              {row.reported_occupancy > 20 && <span className="occupancy-over" style={{width: `${(row.reported_occupancy - 20) / 30 * 100}%`}} />}
              <i />
            </div>
          </div>)}
        </div>
        <p>The aggregate of 60 occupants for 60 places cannot confirm whether any one shelter can take a specific group together.</p>
        <a className="source" href={evidence.source} target="_blank" rel="noreferrer">DUSIB occupancy report <ArrowUpRight size={14} aria-hidden /></a>
      </figure>
    </section>
  </Frame>
}
