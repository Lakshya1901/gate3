'use client'

import { useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { finishSignIn } from '@/lib/cloud-auth'
import { Frame, Notice } from '@/components/frame'

export default function AuthCallback() {
  const [error, setError] = useState('')
  const started = useRef(false)
  useEffect(() => {
    if (started.current) return
    started.current = true
    void finishSignIn().catch(error => setError(error instanceof Error ? error.message : 'Sign-in failed.'))
  }, [])
  return <Frame role="home" environment="AWS"><section className="page-intro">
    <h1>Gate 3 sign-in</h1>
    {error ? <><Notice alert>{error}</Notice><Link className="secondary" href="/">Return to Gate 3</Link></> : <p>Completing sign-in…</p>}
  </section></Frame>
}
