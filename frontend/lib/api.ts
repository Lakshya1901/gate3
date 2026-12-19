import createClient from 'openapi-fetch'
import { cloud, cloudSession, clearCloudSession } from './cloud-auth'
import type { components, paths } from './schema'

export const api = createClient<paths>({
  baseUrl: process.env.NEXT_PUBLIC_GATE3_API ?? '',
  fetch: request => fetchWithDeadline(request, 8_000),
})

export function fetchWithDeadline(request: Request, milliseconds: number) {
  return fetch(request, { signal: AbortSignal.any([request.signal, AbortSignal.timeout(milliseconds)]) })
}
type Schemas = components['schemas']
export type Criteria = Required<Schemas['MatchRequest']>
export type Shelter = Schemas['Shelter']
export type ShelterId = Shelter['id']
export type Session = Schemas['Session']
export type Transition = Schemas['Transition']
export type Reservation = Schemas['Reservation']
export type Inventory = Schemas['Inventory']
export type Result = Schemas['Recommendations']
export type Hold = Schemas['HoldRequest']

export const shelterNames: Record<ShelterId, string> = {
  lotus: 'Lotus Night Shelter',
  cedar: 'Cedar Family Shelter',
  peepal: 'Peepal Night Shelter',
  birch: 'Birch Night Shelter',
}
export const accessNames = { step_free: 'Step-free entry', wheelchair: 'Wheelchair access' }
export const profileNames = { general: 'General', family: 'Family', women: 'Women', men: 'Men' }
export const reasonNames = {
  intake_paused: 'Intake paused',
  stale_inventory: 'Verification overdue',
  policy_incompatible: 'Intake policy does not match',
  access_unverified: 'Required access is unverified',
  insufficient_capacity: 'Too few places together',
}

export class ApiError extends Error {
  constructor(readonly status: number, readonly code: string, message: string) {
    super(message)
  }
}

export function result<T>({ data, error, response }: {
  data?: T
  error?: { code: string; message: string }
  response: Response
}) {
  if (data !== undefined && response.ok) return data
  throw new ApiError(response.status, error?.code ?? 'request_failed', error?.message ?? 'The server could not complete that request.')
}

export function message(error: unknown) {
  return error instanceof ApiError ? error.message : 'Connection interrupted. Check your connection and retry.'
}

export function headers(session: Session) {
  return { Authorization: `Bearer ${session.token}` }
}

export function operationKey() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, '0')).join('')
}

const issuing = new Map<string, Promise<Session>>()

function storageKey(role: Session['role'], shelterId?: ShelterId) {
  return `gate3-session:${role}:${shelterId ?? ''}`
}

export function forgetSession(role: Session['role'], shelterId?: ShelterId) {
  if (cloud) clearCloudSession()
  else sessionStorage.removeItem(storageKey(role, shelterId))
}

export async function getSession(role: Session['role'], shelterId?: ShelterId) {
  if (cloud) {
    const scoped = cloudSession()
    if (!scoped) throw new ApiError(401, 'session_required', 'Sign in with your Gate 3 account.')
    if (scoped.role !== role || (role === 'caretaker' && scoped.shelter_id !== shelterId)) {
      throw new ApiError(403, 'forbidden', 'Your Gate 3 role does not grant access to this view.')
    }
    return scoped
  }
  const key = storageKey(role, shelterId)
  const stored = sessionStorage.getItem(key)
  if (stored) {
    const session = JSON.parse(stored) as Session
    if (Date.parse(session.expires_at) > Date.now()) return session
  }
  const pending = issuing.get(key)
  if (pending) return pending
  const request = api.POST('/api/demo/session', { body: { role, shelter_id: shelterId } })
    .then(result)
    .then(session => {
      sessionStorage.setItem(key, JSON.stringify(session))
      return session
    })
    .finally(() => issuing.delete(key))
  issuing.set(key, request)
  return request
}

export function ageLabel(verified: string, now: string) {
  const mins = Math.max(0, Math.floor((Date.parse(now) - Date.parse(verified)) / 60_000))
  if (mins >= 60) return `${Math.floor(mins / 60)}h ${mins % 60}m ago`
  return mins === 0 ? 'just now' : `${mins} min ago`
}

export function verificationOverdue(verified: string, now: string) {
  // Match FRESHNESS_MINUTES in the server's eligibility check.
  return Date.parse(now) - Date.parse(verified) >= 90 * 60_000
}
