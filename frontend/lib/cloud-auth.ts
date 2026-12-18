import type { Session, ShelterId } from './api'

export const cloud = Boolean(process.env.NEXT_PUBLIC_GATE3_API)
const domain = process.env.NEXT_PUBLIC_GATE3_COGNITO_DOMAIN
const client = process.env.NEXT_PUBLIC_GATE3_COGNITO_CLIENT
const loginState = 'gate3-login'
const loginToken = 'gate3-aws-session'

function base64(bytes: Uint8Array) {
  return btoa(Array.from(bytes, byte => String.fromCharCode(byte)).join(''))
    .replaceAll('+', '-').replaceAll('/', '_').replaceAll('=', '')
}

export async function signIn(returnTo: string) {
  if (!domain || !client) throw new Error('Cognito sign-in is missing its app configuration.')
  const state = base64(crypto.getRandomValues(new Uint8Array(24)))
  const verifier = base64(crypto.getRandomValues(new Uint8Array(48)))
  const challenge = base64(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier))))
  sessionStorage.setItem(loginState, JSON.stringify({ state, verifier, returnTo }))
  const path = new URL('/oauth2/authorize', domain)
  path.search = new URLSearchParams({
    client_id: client, response_type: 'code', scope: 'openid', state, code_challenge: challenge,
    code_challenge_method: 'S256', redirect_uri: `${location.origin}/auth/callback`,
  }).toString()
  location.assign(path)
}

export function cloudSession(): Session | undefined {
  const token = sessionStorage.getItem(loginToken)
  if (!token) return
  try {
    const claim = JSON.parse(atob(token.split('.')[1].replaceAll('-', '+').replaceAll('_', '/'))) as {
      'cognito:groups': string[]; gate3_shelter?: ShelterId; exp: number
    }
    const role = claim['cognito:groups'].find(item => ['volunteer', 'caretaker', 'dispatcher'].includes(item)) as Session['role'] | undefined
    if (role && claim.exp > Date.now() / 1000) {
      return { token, role, shelter_id: claim.gate3_shelter, expires_at: new Date(claim.exp * 1000).toISOString() }
    }
  } catch {
    sessionStorage.removeItem(loginToken)
  }
}

export function clearCloudSession() {
  sessionStorage.removeItem(loginToken)
}

export function signOut() {
  clearCloudSession()
  sessionStorage.removeItem(loginState)
  if (!domain || !client) {
    location.assign('/')
    return
  }
  const path = new URL('/logout', domain)
  path.search = new URLSearchParams({ client_id: client, logout_uri: location.origin }).toString()
  location.assign(path)
}

export async function finishSignIn() {
  const saved = JSON.parse(sessionStorage.getItem(loginState) ?? 'null') as {state: string; verifier: string; returnTo: string} | null
  const params = new URLSearchParams(location.search)
  const code = params.get('code')
  if (!code || !saved || params.get('state') !== saved.state || !domain || !client) {
    throw new Error('This sign-in link is missing or expired. Start again from Gate 3.')
  }
  sessionStorage.removeItem(loginState)
  const response = await fetch(new URL('/oauth2/token', domain), {
    method: 'POST',
    body: new URLSearchParams({
      grant_type: 'authorization_code', client_id: client, code, code_verifier: saved.verifier,
      redirect_uri: `${location.origin}/auth/callback`,
    }),
  })
  const data: {access_token?: string} = await response.json()
  if (!data.access_token || !response.ok) throw new Error('Cognito could not complete sign-in. Please try again.')
  sessionStorage.setItem(loginToken, data.access_token)
  const current = cloudSession()
  if (!current) throw new Error('Your Cognito account has no Gate 3 role.')
  const rolePath = { volunteer: '/volunteer', caretaker: '/shelter', dispatcher: '/operations' }[current.role]
  location.replace(saved.returnTo === '/replay' ? '/replay' : rolePath)
}
