'use client'

import { useEffect, useState } from 'react'
import { cloudSession, signOut } from '@/lib/cloud-auth'

export function CloudAccount() {
  const [signedIn, setSignedIn] = useState(false)
  useEffect(() => setSignedIn(Boolean(cloudSession())), [])

  return signedIn && <button className="account-signout" type="button" onClick={signOut}>Sign out</button>
}
