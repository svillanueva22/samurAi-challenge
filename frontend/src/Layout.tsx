import { Outlet } from 'react-router'

import { AppNav } from './ui/AppNav'

export function Layout() {
  return (
    <div className="app">
      <div className="app__in">
        <AppNav />
        <main style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
          <Outlet />
        </main>
      </div>
    </div>
  )
}
