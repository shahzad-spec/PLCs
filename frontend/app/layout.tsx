import type { Metadata } from 'next'
import './globals.css'

export const metadata: Metadata = {
  title: 'PLC Monitoring Dashboard',
  description: 'Real-time Modbus TCP monitoring for Thermal Boiler and Chiller Systems',
  icons: {
    icon: '/favicon.ico',
  },
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  )
}
