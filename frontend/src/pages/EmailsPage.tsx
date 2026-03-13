import { useState, useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import { Settings } from '../components/Settings'

interface Email {
  id: string
  subject: string
  from: string
  date: string
  snippet: string
  body: string
  unread: boolean
  account?: string
  url?: string
  starred?: boolean
  important?: boolean
  priority_score?: number
  urgency_score?: number
  relevance_score?: number
  sender_score?: number
  reasoning?: string
}

export function EmailsPage() {
  const { getIdToken } = useAuth()
  const location = useLocation()
  const [emails, setEmails] = useState<Email[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [expandedEmail, setExpandedEmail] = useState<string | null>(null)
  const [showSettings, setShowSettings] = useState(false)
  const [zipCode, setZipCode] = useState(() => localStorage.getItem('zipCode') || '97236')
  const [usePrioritized, setUsePrioritized] = useState(true)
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
    fetchEmails()
  }, [])

  const fetchEmails = async () => {
    setLoading(true)
    setError(null)
    try {
      // Use prioritized endpoint if enabled
      const endpoint = usePrioritized
        ? 'http://localhost:8001/api/emails/prioritized?max_results=20'
        : 'http://localhost:8001/api/emails?max_results=20'
      const response = await authFetch(endpoint)
      if (response.ok) {
        const data = await response.json()
        console.log('Emails response:', data)

        if (usePrioritized) {
          // Prioritized endpoint returns flat list
          if (!data.emails || data.emails.length === 0) {
            setEmails([])
            if (!data.connected) {
              setError('No email accounts connected. Go to Settings to connect your Google account.')
            }
            return
          }
          setEmails(data.emails)
        } else {
          // Regular endpoint returns accounts array
          if (!data.accounts || data.accounts.length === 0) {
            setEmails([])
            if (!data.connected) {
              setError('No email accounts connected. Go to Settings to connect your Google account.')
            }
            return
          }

          const allEmails = data.accounts.flatMap((account: { account_email: string; emails: Email[] }) =>
            account.emails.map((e: Email) => ({
              ...e,
              account: account.account_email
            }))
          ).sort((a: Email, b: Email) => new Date(b.date).getTime() - new Date(a.date).getTime())

          setEmails(allEmails)
        }
      } else {
        const errData = await response.json()
        setError(errData.detail || 'Failed to fetch emails')
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unknown error')
    } finally {
      setLoading(false)
    }
  }

  const formatDate = (dateStr: string) => {
    const date = new Date(dateStr)
    const now = new Date()
    const isToday = date.toDateString() === now.toDateString()

    if (isToday) {
      return date.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })
    }
    return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
  }

  const extractSenderName = (from: string) => {
    const match = from.match(/^([^<]+)/)
    if (match) {
      return match[1].trim().replace(/"/g, '')
    }
    return from.split('@')[0]
  }

  const handleZipChange = (zip: string) => {
    setZipCode(zip)
    localStorage.setItem('zipCode', zip)
  }

  const getPriorityBadge = (score?: number) => {
    if (score === undefined) return null
    if (score >= 0.8) return <span className="priority-badge high" title={`Priority: ${(score * 100).toFixed(0)}%`}>!</span>
    if (score >= 0.6) return <span className="priority-badge medium" title={`Priority: ${(score * 100).toFixed(0)}%`}>*</span>
    return null
  }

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
              <strong>Emails</strong>
            </div>

            <div className="top-right">
              <label className="priority-toggle" title="Sort by AI-detected priority">
                <input
                  type="checkbox"
                  checked={usePrioritized}
                  onChange={(e) => {
                    setUsePrioritized(e.target.checked)
                    setTimeout(fetchEmails, 0)
                  }}
                />
                <span>Prioritized</span>
              </label>
              <button onClick={fetchEmails} className="refresh-btn-small" disabled={loading}>
                {loading ? '...' : '↻'}
              </button>
              <span>{currentTime.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })}</span>
            </div>
          </div>

          <div className="page-content-inner">
            {error && <div className="error-message">{error}</div>}

            {loading && emails.length === 0 ? (
              <div className="loading">Loading emails...</div>
            ) : emails.length === 0 && !error ? (
              <div className="empty-state">
                <p>No emails found</p>
              </div>
            ) : (
              <div className="email-list">
                {emails.map((email) => (
                  <div
                    key={email.id}
                    className={`email-item ${email.unread ? 'unread' : ''} ${expandedEmail === email.id ? 'expanded' : ''}`}
                    onClick={() => setExpandedEmail(expandedEmail === email.id ? null : email.id)}
                  >
                    <div className="email-header">
                      <div className="email-sender">
                        {getPriorityBadge(email.priority_score)}
                        <span className="sender-name">{extractSenderName(email.from)}</span>
                        <span className="email-account">{email.account}</span>
                      </div>
                      <div className="email-meta">
                        {email.priority_score !== undefined && (
                          <span className="priority-score" title={email.reasoning}>
                            {(email.priority_score * 100).toFixed(0)}%
                          </span>
                        )}
                        <span className="email-date">{formatDate(email.date)}</span>
                      </div>
                    </div>
                    <div className="email-subject">{email.subject}</div>
                    {expandedEmail === email.id ? (
                      <div className="email-body">
                        <p>{email.body || email.snippet}</p>
                        {email.url && (
                          <a href={email.url} target="_blank" rel="noopener noreferrer" className="email-link">
                            Open in Gmail →
                          </a>
                        )}
                      </div>
                    ) : (
                      <div className="email-snippet">{email.snippet}</div>
                    )}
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
