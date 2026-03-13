import { ReactNode, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Settings } from './Settings'

interface LayoutProps {
  children: ReactNode
  zipCode: string
  onZipChange: (zip: string) => void
}

export function Layout({ children, zipCode, onZipChange }: LayoutProps) {
  const location = useLocation()
  const [showSettings, setShowSettings] = useState(false)
  const currentTime = new Date()

  const isActive = (path: string) => location.pathname === path

  return (
    <div className="app">
      <div className="layout">
        {/* Left Icon Nav */}
        <nav className="icon-nav">
          <Link to="/" className="logo-icon">L</Link>

          <Link to="/" className={`nav-icon ${isActive('/') ? 'active' : ''}`}>
            🏠
            <span className="tooltip">Overview</span>
          </Link>
          <Link to="/emails" className={`nav-icon ${isActive('/emails') ? 'active' : ''}`}>
            📧
            <span className="tooltip">Email</span>
          </Link>
          <Link to="/calendar" className={`nav-icon ${isActive('/calendar') ? 'active' : ''}`}>
            📅
            <span className="tooltip">Calendar</span>
          </Link>
          <Link to="/news" className={`nav-icon ${isActive('/news') ? 'active' : ''}`}>
            📰
            <span className="tooltip">News</span>
          </Link>

          <div className="nav-spacer"></div>

          <button className="nav-icon" onClick={() => setShowSettings(true)}>
            ⚙️
            <span className="tooltip">Settings</span>
          </button>
        </nav>

        {/* Main Content */}
        <div className="main-content">
          <div className="top-bar">
            <div className="breadcrumb">
              <span>Lyla</span>
              <span>/</span>
              <strong>{getPageTitle(location.pathname)}</strong>
            </div>

            <div className="top-right">
              <span>{currentTime.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })}</span>
            </div>
          </div>

          {children}
        </div>
      </div>

      {showSettings && (
        <Settings
          onClose={() => setShowSettings(false)}
          zipCode={zipCode}
          onZipChange={onZipChange}
        />
      )}
    </div>
  )
}

function getPageTitle(pathname: string): string {
  switch (pathname) {
    case '/': return 'Overview'
    case '/emails': return 'Emails'
    case '/calendar': return 'Calendar'
    case '/news': return 'News'
    default: return 'Dashboard'
  }
}
