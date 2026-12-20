'use client'

import { ArrowUpRight, Building2, Check, HeartHandshake, KeyRound, Map, Play } from 'lucide-react'
import Link from 'next/link'
import { cloud } from '@/lib/cloud-auth'
import { Frame } from './frame'

export default function DemoStage() {
  return <Frame role="home" environment={cloud ? 'AWS' : 'Local'}>
    <div className="page-intro">
      <h1>Live two-role handoff</h1>
      <p>{cloud
        ? 'Open the volunteer and Lotus caretaker views in separate browser sessions, such as a regular and a private window. Sign in with the sandbox account for each role.'
        : 'Run the volunteer phone flow and the Lotus shelter caretaker desk side by side.'}</p>
    </div>

    <ol className="demo-steps" aria-label="Walkthrough steps">
      <li><HeartHandshake size={18} aria-hidden /><div><strong>Request a hold</strong><span>Find shelter for the default group of three.</span></div></li>
      <li><Building2 size={18} aria-hidden /><div><strong>Confirm at the desk</strong><span>Approve the request to reveal the code.</span></div></li>
      <li><KeyRound size={18} aria-hidden /><div><strong>Share the code</strong><span>Give the code to the caretaker.</span></div></li>
      <li><Check size={18} aria-hidden /><div><strong>Check in together</strong><span>See the group arrive.</span></div></li>
    </ol>

    <div className="demo-stage-grid">
      <section className="demo-pane demo-phone-pane" aria-label="Volunteer phone view">
        <header className="demo-pane-header">
          <span><HeartHandshake size={16} aria-hidden /> {cloud ? 'Volunteer' : 'Volunteer · 390px phone'}</span>
          <Link href="/volunteer" target="_blank" rel="noopener noreferrer">Open volunteer view <ArrowUpRight size={14} aria-hidden /></Link>
        </header>
        {!cloud && <iframe title="Volunteer phone demo" src="/volunteer?embed=1" className="demo-frame demo-frame-phone" />}
      </section>

      <section className="demo-pane demo-desk-pane" aria-label="Caretaker desk view">
        <header className="demo-pane-header">
          <span><Building2 size={16} aria-hidden /> Caretaker · Lotus Night Shelter</span>
          <Link href="/shelter?site=lotus" target="_blank" rel="noopener noreferrer">Open caretaker view <ArrowUpRight size={14} aria-hidden /></Link>
        </header>
        {!cloud && <iframe title="Caretaker shelter demo" src="/shelter?site=lotus&embed=1" className="demo-frame demo-frame-desk" />}
      </section>
    </div>

    <div className="action-row demo-footer-links">
      <Link href="/operations" className="secondary"><Map size={16} aria-hidden /> Open Operations map</Link>
      <Link href="/replay" className="primary"><Play size={16} aria-hidden /> Open CP-SAT Replay</Link>
    </div>
  </Frame>
}
