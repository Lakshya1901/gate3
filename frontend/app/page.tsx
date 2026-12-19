import { ArrowRight, ArrowUpRight, BedDouble, HeartHandshake, KeyRound, Play } from 'lucide-react'
import Link from 'next/link'
import { Frame } from '@/components/frame'
import { cloud } from '@/lib/cloud-auth'
import evidence from '@/lib/historical.json'

export default function Home() {
  return <Frame role="home">
    <section className="home-opening" aria-labelledby="home-title">
      <div className="home-copy">
        <h1 id="home-title">Find shelter for the <em>whole group.</em></h1>
        <p>On a winter night near AIIMS Gate 3 in Delhi, a volunteer can ask a suitable shelter to hold space. A caretaker confirms before the group sets out.</p>
        <div className="home-actions">
          <Link href="/demo" className="primary"><HeartHandshake size={18} aria-hidden /> {cloud ? 'Launch handoff demo' : 'Launch split-screen demo'} <ArrowRight size={18} aria-hidden /></Link>
          <Link href="/volunteer" className="secondary">Volunteer view</Link>
          <Link href="/replay" className="secondary"><Play size={17} aria-hidden /> Watch the replay</Link>
        </div>
        <p className="home-demo-help">{cloud
          ? 'Try the handoff with separate Cognito sessions for the volunteer and caretaker.'
          : 'Try the volunteer phone and caretaker desk side-by-side in one tab, or open each role separately.'}</p>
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
        <p>Across these three shelters, 60 occupants were reported for 60 listed places. The report cannot establish current vacancies.</p>
        <a className="source" href={evidence.source} target="_blank" rel="noreferrer">DUSIB occupancy report <ArrowUpRight size={14} aria-hidden /></a>
      </figure>
    </section>
    <section className="home-handoff" aria-label="How the handoff works">
      <div><HeartHandshake size={21} aria-hidden /><strong>Volunteer requests</strong><p>Ask one suitable shelter to hold space for the group.</p></div>
      <div><BedDouble size={21} aria-hidden /><strong>Caretaker confirms</strong><p>The shelter decides whether it can take the group.</p></div>
      <div><KeyRound size={21} aria-hidden /><strong>Group checks in</strong><p>Use the same short code for everyone in the group.</p></div>
    </section>
    <section className="home-aws-strip" aria-label="AWS integration">
      <span>{cloud ? 'AWS deployment' : 'Verified locally'}</span>
      <ul>
        <li>{cloud ? 'DynamoDB transactions' : 'Boto3 · DynamoDB Local'}</li>
        {cloud ? <>
          <li>Cognito role scopes</li>
          <li>EventBridge lease sweep</li>
          <li>SNS alerts &amp; CloudWatch metrics</li>
        </> : <li>AWS CDK stack included</li>}
        <li>OR-Tools CP-SAT Allocator</li>
      </ul>
    </section>
  </Frame>
}
