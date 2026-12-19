'use client'

import { ArrowUpRight, Building2, HeartHandshake, Map, Play } from 'lucide-react'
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
      <li><strong>1. Request</strong><span>Pick a group on the phone (try toggling हिंदी) and request Lotus Night Shelter.</span></li>
      <li><strong>2. Confirm</strong><span>Approve the incoming hold on the caretaker desk to issue the 6-character code.</span></li>
      <li><strong>3. Check in</strong><span>Enter that code on the caretaker desk and watch both sides update together.</span></li>
      <li><strong>4. Verify</strong><span>Open Operations or Replay to see cluster stock and CP-SAT joint allocation.</span></li>
    </ol>

    <div className="demo-stage-grid">
      <section className="demo-pane demo-phone-pane" aria-label="Volunteer phone view">
        <header className="demo-pane-header">
          <span><HeartHandshake size={16} aria-hidden /> {cloud ? 'Volunteer' : 'Volunteer · 390px phone'}</span>
          <Link href="/volunteer" target="_blank" rel="noopener noreferrer">Open volunteer view <ArrowUpRight size={14} aria-hidden /></Link>
        </header>
        {!cloud && <iframe title="Volunteer phone demo" src="/volunteer" className="demo-frame demo-frame-phone" />}
      </section>

      <section className="demo-pane demo-desk-pane" aria-label="Caretaker desk view">
        <header className="demo-pane-header">
          <span><Building2 size={16} aria-hidden /> Caretaker · Lotus Night Shelter</span>
          <Link href="/shelter?site=lotus" target="_blank" rel="noopener noreferrer">Open caretaker view <ArrowUpRight size={14} aria-hidden /></Link>
        </header>
        {!cloud && <iframe title="Caretaker shelter demo" src="/shelter?site=lotus" className="demo-frame demo-frame-desk" />}
      </section>
    </div>

    <div className="action-row demo-footer-links">
      <Link href="/operations" className="secondary"><Map size={16} aria-hidden /> Open Operations map</Link>
      <Link href="/replay" className="primary"><Play size={16} aria-hidden /> Open CP-SAT Replay</Link>
    </div>
  </Frame>
}
