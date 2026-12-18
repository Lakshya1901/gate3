import type { Metadata } from 'next'
import '@fontsource-variable/manrope'
import '@fontsource-variable/noto-sans-devanagari'
import './globals.css'

export const metadata: Metadata = {
  title: 'Gate 3 · Winter shelter handoff',
  description: 'A local simulation of a volunteer-to-caretaker shelter handoff near AIIMS Delhi.',
}

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>
}
