import { useState, useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import { Settings } from '../components/Settings'

interface CalendarEvent {
  id: string
  summary: string
  description: string
  start: string
  end: string
  location: string
  attendees: string[]
  account?: string
  calendars?: string[]
}

export function CalendarPage() {
  const { getIdToken } = useAuth()
  const location = useLocation()
  const [events, setEvents] = useState<CalendarEvent[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [expandedEvent, setExpandedEvent] = useState<string | null>(null)
  const [showSettings, setShowSettings] = useState(false)
  const [zipCode, setZipCode] = useState(() => localStorage.getItem('zipCode') || '97236')
  const currentTime = new Date()

  const isActive = (path: string) => location.pathname === path

  const authFetch = async (url: string, options: RequestInit = {}) => {
    const token = await getIdToken()
    return fetch(url, {
      ...options,
      headers: {
        ...options.headers,
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    })
  }

  useEffect(() => {
    fetchCalendar()
  }, [])

  const fetchCalendar = async () => {
    setLoading(true)
    setError(null)
    try {
      const response = await authFetch('http://localhost:8001/api/calendar?days_ahead=14')
      if (response.ok) {
        const data = await response.json()
        console.log('Calendar response:', data)

        if (!data.accounts || data.accounts.length === 0) {
          setEvents([])
          if (!data.connected) {
            setError('No calendar accounts connected. Go to Settings to connect your Google account.')
          }
          return
        }

        const allEvents = data.accounts.flatMap((account: { account_email: string; events: CalendarEvent[] }) =>
          account.events.map((e: CalendarEvent) => ({
            ...e,
            account: account.account_email
          }))
        ).sort((a: CalendarEvent, b: CalendarEvent) =>
          new Date(a.start).getTime() - new Date(b.start).getTime()
        )

        setEvents(allEvents)
      } else {
        const errData = await response.json()
        setError(errData.detail || 'Failed to fetch calendar')
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unknown error')
    } finally {
      setLoading(false)
    }
  }

  const formatEventTime = (start: string, end: string) => {
    const startDate = new Date(start)
    const endDate = new Date(end)

    const timeStr = `${startDate.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })} - ${endDate.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })}`

    return timeStr
  }

  const groupEventsByDate = (events: CalendarEvent[]) => {
    const groups: { [key: string]: CalendarEvent[] } = {}
    events.forEach(event => {
      const date = new Date(event.start).toDateString()
      if (!groups[date]) groups[date] = []
      groups[date].push(event)
    })
    return groups
  }

  const handleZipChange = (zip: string) => {
    setZipCode(zip)
    localStorage.setItem('zipCode', zip)
  }

  const eventGroups = groupEventsByDate(events)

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
              <strong>Calendar</strong>
            </div>

            <div className="top-right">
              <button onClick={fetchCalendar} className="refresh-btn-small" disabled={loading}>
                {loading ? '...' : '↻'}
              </button>
              <span>{currentTime.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })}</span>
            </div>
          </div>

          <div className="page-content-inner">
            {error && <div className="error-message">{error}</div>}

            {loading && events.length === 0 ? (
              <div className="loading">Loading calendar...</div>
            ) : events.length === 0 && !error ? (
              <div className="empty-state">
                <p>No upcoming events</p>
              </div>
            ) : (
              <div className="calendar-list">
                {Object.entries(eventGroups).map(([date, dayEvents]) => (
                  <div key={date} className="calendar-day">
                    <h3 className="day-header">
                      {new Date(date).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })}
                    </h3>
                    {dayEvents.map((event) => {
                      const timeStr = formatEventTime(event.start, event.end)
                      return (
                        <div
                          key={event.id}
                          className={`event-item ${expandedEvent === event.id ? 'expanded' : ''}`}
                          onClick={() => setExpandedEvent(expandedEvent === event.id ? null : event.id)}
                        >
                          <div className="event-header">
                            <span className="event-time">{timeStr}</span>
                            <span className="event-account">{event.account}</span>
                          </div>
                          <div className="event-summary">{event.summary}</div>
                          {expandedEvent === event.id && (
                            <div className="event-details">
                              {event.location && (
                                <div className="event-location">Location: {event.location}</div>
                              )}
                              {event.description && (
                                <div className="event-description">{event.description}</div>
                              )}
                              {event.attendees && event.attendees.length > 0 && (
                                <div className="event-attendees">
                                  Attendees: {event.attendees.join(', ')}
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      )
                    })}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {showSettings && (
        <Settings
          onClose={() => setShowSettings(false)}
          zipCode={zipCode}
          onZipChange={handleZipChange}
        />
      )}
    </div>
  )
}
