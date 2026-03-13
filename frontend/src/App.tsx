import { useState, useEffect, useRef } from 'react'
import { Routes, Route, Link } from 'react-router-dom'
import { Login } from './components/Login'
import { ProtectedRoute } from './components/ProtectedRoute'
import { Settings } from './components/Settings'
import { OAuthCallback } from './components/OAuthCallback'
import { EmailsPage } from './pages/EmailsPage'
import { CalendarPage } from './pages/CalendarPage'
import { NewsPage } from './pages/NewsPage'
import { useAuth } from './contexts/AuthContext'
import './App.css'

interface WeatherData {
  location: string
  temperature: number
  feels_like: number
  condition: string
  humidity: number
  wind_speed: number
  forecast: Array<{
    time: string
    temperature: number
    condition: string
    description: string
  }> | null
}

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
  priority_score?: number
  urgency_score?: number
  relevance_score?: number
  reasoning?: string
}

interface NewsArticle {
  title: string
  description: string
  url: string
  urlToImage: string | null
  publishedAt: string
  source: string
  sources?: string[]
}

interface Suggestions {
  summary: string
  suggestions: string[]
  timestamp: string
}

// Lyla's SVG Avatar component with different emotions
const LylaAvatar = ({ emotion = 'happy', size = 56 }: { emotion?: 'happy' | 'thinking' | 'curious', size?: number }) => {
  const getEyebrows = () => {
    switch (emotion) {
      case 'thinking':
        return (
          <>
            <path d="M33 43 Q40 40 46 44" stroke="#a08060" strokeWidth="1.5" fill="none" strokeLinecap="round"/>
            <path d="M54 44 Q60 42 67 45" stroke="#a08060" strokeWidth="1.5" fill="none" strokeLinecap="round"/>
          </>
        )
      case 'curious':
        return (
          <>
            <path d="M33 44 Q40 42 46 46" stroke="#a08060" strokeWidth="1.5" fill="none" strokeLinecap="round"/>
            <path d="M54 43 Q60 40 67 44" stroke="#a08060" strokeWidth="1.5" fill="none" strokeLinecap="round"/>
          </>
        )
      default: // happy
        return (
          <>
            <path d="M33 45 Q40 43 46 45" stroke="#a08060" strokeWidth="1.5" fill="none" strokeLinecap="round"/>
            <path d="M54 45 Q60 43 67 45" stroke="#a08060" strokeWidth="1.5" fill="none" strokeLinecap="round"/>
          </>
        )
    }
  }

  const getMouth = () => {
    switch (emotion) {
      case 'thinking':
        return <path d="M44 68 Q52 72 58 67" stroke="#c08070" strokeWidth="2" fill="none" strokeLinecap="round"/>
      case 'curious':
        return <ellipse cx="50" cy="68" rx="4" ry="3" fill="#c08070"/>
      default: // happy
        return <path d="M42 68 Q50 74 58 68" stroke="#c08070" strokeWidth="2" fill="none" strokeLinecap="round"/>
    }
  }

  return (
    <svg viewBox="0 0 100 100" fill="none" xmlns="http://www.w3.org/2000/svg" style={{ width: size, height: size }}>
      <defs>
        <radialGradient id="glow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#fbbf24" stopOpacity="0.3"/>
          <stop offset="100%" stopColor="#fbbf24" stopOpacity="0"/>
        </radialGradient>
        <linearGradient id="hairGrad" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#f5d485"/>
          <stop offset="100%" stopColor="#d4a853"/>
        </linearGradient>
        <linearGradient id="skinGrad" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="#fcd9b8"/>
          <stop offset="100%" stopColor="#e8c4a0"/>
        </linearGradient>
      </defs>

      {/* Glow effect */}
      <circle cx="50" cy="50" r="48" fill="url(#glow)"/>

      {/* Hair back */}
      <ellipse cx="50" cy="38" rx="32" ry="28" fill="url(#hairGrad)"/>

      {/* Face */}
      <ellipse cx="50" cy="52" rx="24" ry="28" fill="url(#skinGrad)"/>

      {/* Hair front/bangs */}
      <path d="M26 38 Q30 25 50 22 Q70 25 74 38 Q70 32 50 30 Q30 32 26 38" fill="url(#hairGrad)"/>
      <path d="M30 40 Q35 32 45 35 L40 42 Z" fill="url(#hairGrad)"/>
      <path d="M70 40 Q65 32 55 35 L60 42 Z" fill="url(#hairGrad)"/>

      {/* Eyes */}
      <ellipse cx="40" cy="52" rx="6" ry="7" fill="#fff"/>
      <ellipse cx="60" cy="52" rx="6" ry="7" fill="#fff"/>
      <ellipse cx="40" cy="52" rx="4" ry="5" fill="#fbbf24"/>
      <ellipse cx="60" cy="52" rx="4" ry="5" fill="#fbbf24"/>
      <circle cx="40" cy="51" r="2" fill="#000"/>
      <circle cx="60" cy="51" r="2" fill="#000"/>
      <circle cx="41" cy="50" r="1" fill="#fff"/>
      <circle cx="61" cy="50" r="1" fill="#fff"/>

      {/* Eyebrows */}
      {getEyebrows()}

      {/* Nose */}
      <path d="M50 56 L48 62 Q50 64 52 62 L50 56" fill="#e8b090"/>

      {/* Mouth */}
      {getMouth()}

      {/* Blush */}
      <ellipse cx="34" cy="62" rx="4" ry="2" fill="#ffb0a0" opacity="0.4"/>
      <ellipse cx="66" cy="62" rx="4" ry="2" fill="#ffb0a0" opacity="0.4"/>

      {/* Holographic lines */}
      <line x1="20" y1="30" x2="20" y2="70" stroke="#fbbf24" strokeWidth="0.5" opacity="0.3"/>
      <line x1="80" y1="30" x2="80" y2="70" stroke="#fbbf24" strokeWidth="0.5" opacity="0.3"/>
    </svg>
  )
}

// Small Lyla avatar for chat messages
const LylaAvatarSmall = () => (
  <svg viewBox="0 0 100 100" fill="none" xmlns="http://www.w3.org/2000/svg">
    <defs>
      <linearGradient id="hairGradSmall" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stopColor="#f5d485"/>
        <stop offset="100%" stopColor="#d4a853"/>
      </linearGradient>
      <linearGradient id="skinGradSmall" x1="0%" y1="0%" x2="0%" y2="100%">
        <stop offset="0%" stopColor="#fcd9b8"/>
        <stop offset="100%" stopColor="#e8c4a0"/>
      </linearGradient>
    </defs>
    <ellipse cx="50" cy="38" rx="32" ry="28" fill="url(#hairGradSmall)"/>
    <ellipse cx="50" cy="52" rx="24" ry="28" fill="url(#skinGradSmall)"/>
    <path d="M26 38 Q30 25 50 22 Q70 25 74 38 Q70 32 50 30 Q30 32 26 38" fill="url(#hairGradSmall)"/>
    <ellipse cx="40" cy="52" rx="4" ry="5" fill="#fbbf24"/>
    <ellipse cx="60" cy="52" rx="4" ry="5" fill="#fbbf24"/>
    <circle cx="40" cy="51" r="2" fill="#000"/>
    <circle cx="60" cy="51" r="2" fill="#000"/>
    <path d="M42 68 Q50 74 58 68" stroke="#c08070" strokeWidth="2" fill="none" strokeLinecap="round"/>
  </svg>
)

function Dashboard() {
  const { user, signOut, getIdToken } = useAuth()

  // Helper for authenticated API calls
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
  const [weather, setWeather] = useState<WeatherData | null>(null)
  const [zipCode, setZipCode] = useState('97236')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [emails, setEmails] = useState<Email[]>([])
  const [emailsLoading, setEmailsLoading] = useState(false)
  const [emailsError, setEmailsError] = useState<string | null>(null)

  const [calendarEvents, setCalendarEvents] = useState<CalendarEvent[]>([])
  const [calendarLoading, setCalendarLoading] = useState(false)
  const [calendarError, setCalendarError] = useState<string | null>(null)

  const [news, setNews] = useState<NewsArticle[]>([])
  const [newsLoading, setNewsLoading] = useState(false)
  const [newsError, setNewsError] = useState<string | null>(null)

  const [recommendedArticles, setRecommendedArticles] = useState<any[]>([])
  const [recommendedLoading, setRecommendedLoading] = useState(false)

  const [suggestions, setSuggestions] = useState<Suggestions | null>(null)
  const [suggestionsLoading, setSuggestionsLoading] = useState(false)

  const [showSettings, setShowSettings] = useState(false)
  const [showCommandPalette, setShowCommandPalette] = useState(false)
  const [currentTime, setCurrentTime] = useState(new Date())
  const [activeTab, setActiveTab] = useState('overview')
  const [chatMessages, setChatMessages] = useState<Array<{role: 'user' | 'lyla', message: string}>>([
    { role: 'lyla', message: "Hey! I've got your back. What can I help you with today?" }
  ])
  const [chatInput, setChatInput] = useState('')
  const [chatLoading, setChatLoading] = useState(false)
  const [lylaEmotion, setLylaEmotion] = useState<'happy' | 'thinking' | 'curious'>('happy')
  const [emotionText, setEmotionText] = useState('Feeling helpful today')
  const [expandedEmailId, setExpandedEmailId] = useState<string | null>(null)

  const commandInputRef = useRef<HTMLInputElement>(null)

  // Update time every minute
  useEffect(() => {
    const timer = setInterval(() => setCurrentTime(new Date()), 60000)
    return () => clearInterval(timer)
  }, [])

  // Keyboard shortcut for command palette
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault()
        setShowCommandPalette(true)
      }
      if (e.key === 'Escape') {
        setShowCommandPalette(false)
      }
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [])

  // Focus command input when opened
  useEffect(() => {
    if (showCommandPalette && commandInputRef.current) {
      commandInputRef.current.focus()
    }
  }, [showCommandPalette])

  // Load chat history from SQLite on mount
  const fetchChatHistory = async () => {
    try {
      const response = await authFetch('http://localhost:8001/api/chat/history?limit=5')
      if (response.ok) {
        const data = await response.json()
        if (data.messages && data.messages.length > 0) {
          setChatMessages(data.messages.map((m: {role: string, message: string}) => ({
            role: m.role as 'user' | 'lyla',
            message: m.message
          })))
        }
      }
    } catch (err) {
      console.error('Failed to load chat history:', err)
    }
  }

  useEffect(() => {
    fetchChatHistory()
  }, [])

  const handleSendMessage = async () => {
    if (!chatInput.trim() || chatLoading) return

    const userMessage = chatInput
    setChatMessages([...chatMessages, { role: 'user', message: userMessage }])
    setChatInput('')
    setChatLoading(true)
    setLylaEmotion('thinking')
    setEmotionText('Thinking...')

    try {
      const response = await authFetch('http://localhost:8001/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: userMessage })
      })

      if (!response.ok) throw new Error('Failed to get response')

      const data = await response.json()
      setChatMessages(prev => [...prev, {
        role: 'lyla',
        message: data.response
      }])
      setLylaEmotion('happy')
      setEmotionText('Happy to help!')
    } catch (err) {
      setChatMessages(prev => [...prev, {
        role: 'lyla',
        message: "Oops! I'm having trouble connecting right now. Please try again."
      }])
      setLylaEmotion('curious')
      setEmotionText('Connection issue...')
    } finally {
      setChatLoading(false)
    }
  }

  const fetchNews = async () => {
    setNewsLoading(true)
    setNewsError(null)

    try {
      const response = await fetch('http://localhost:8001/api/news')
      if (!response.ok) throw new Error('Failed to fetch news')

      const data = await response.json()
      setNews(data.articles)
    } catch (err) {
      setNewsError(err instanceof Error ? err.message : 'Unknown error')
    } finally {
      setNewsLoading(false)
    }
  }

  const fetchRecommendedArticles = async () => {
    setRecommendedLoading(true)
    try {
      const response = await authFetch('http://localhost:8001/api/articles/suggestions/unread?limit=5')
      if (response.ok) {
        const data = await response.json()
        setRecommendedArticles(data.suggestions || [])
      }
    } catch (err) {
      console.error('Failed to fetch recommendations:', err)
    } finally {
      setRecommendedLoading(false)
    }
  }

  const markArticleRead = async (articleId: number) => {
    try {
      await authFetch(`http://localhost:8001/api/articles/${articleId}/read`, { method: 'POST' })
      fetchRecommendedArticles()
    } catch (err) {
      console.error('Failed to mark article read:', err)
    }
  }

  const fetchWeather = async (zip: string) => {
    setLoading(true)
    setError(null)

    try {
      const response = await fetch(`http://localhost:8001/api/weather/${zip}`)
      if (!response.ok) {
        throw new Error('Failed to fetch weather data')
      }
      const data = await response.json()
      setWeather(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unknown error')
    } finally {
      setLoading(false)
    }
  }

  const fetchEmails = async () => {
    setEmailsLoading(true)
    setEmailsError(null)

    try {
      // Use prioritized endpoint for overview
      const response = await authFetch('http://localhost:8001/api/emails/prioritized?max_results=10')

      if (response.ok) {
        const data = await response.json()
        // Prioritized endpoint returns flat list with priority scores
        const allEmails = (data.emails || []).map((e: Email) => ({
          ...e,
          account: e.account?.split('@')[0] || '' // Use username part as short label
        }))

        setEmails(allEmails)
      } else {
        setEmails([])
      }
    } catch (err) {
      setEmailsError(err instanceof Error ? err.message : 'Unknown error')
    } finally {
      setEmailsLoading(false)
    }
  }

  const fetchCalendar = async () => {
    setCalendarLoading(true)
    setCalendarError(null)

    try {
      // Use prioritized endpoint for overview
      const response = await authFetch('http://localhost:8001/api/calendar/prioritized?days_ahead=7')

      if (response.ok) {
        const data = await response.json()
        // Prioritized endpoint returns flat list with priority scores
        const allEvents = (data.events || []).map((e: CalendarEvent) => ({
          ...e,
          calendars: [e.account?.split('@')[0] || '']
        }))

        setCalendarEvents(allEvents)
      } else {
        setCalendarEvents([])
      }
    } catch (err) {
      setCalendarError(err instanceof Error ? err.message : 'Unknown error')
    } finally {
      setCalendarLoading(false)
    }
  }

  const fetchSuggestions = async () => {
    setSuggestionsLoading(true)
    try {
      const response = await authFetch('http://localhost:8001/api/suggestions')
      if (response.ok) {
        const data = await response.json()
        setSuggestions(data)
      }
    } catch (err) {
      console.error('Failed to fetch suggestions:', err)
    } finally {
      setSuggestionsLoading(false)
    }
  }

  useEffect(() => {
    fetchWeather(zipCode)
    fetchEmails()
    fetchCalendar()
    fetchNews()
    fetchSuggestions()
    fetchRecommendedArticles()
  }, [])

  const handleZipChange = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const formData = new FormData(e.currentTarget)
    const newZip = formData.get('zipCode') as string
    if (newZip && newZip.length === 5) {
      setZipCode(newZip)
      fetchWeather(newZip)
    }
  }

  // Email action handlers
  const handleEmailStar = (emailId: string) => {
    setEmails(emails.map(e =>
      e.id === emailId ? { ...e, starred: !e.starred } : e
    ))
  }

  const handleEmailImportant = (emailId: string) => {
    setEmails(emails.map(e =>
      e.id === emailId ? { ...e, important: !e.important } : e
    ))
  }

  const handleEmailArchive = (emailId: string) => {
    setEmails(emails.filter(e => e.id !== emailId))
  }

  const handleEmailDelete = (emailId: string) => {
    setEmails(emails.filter(e => e.id !== emailId))
  }

  // Get email icon based on content
  const getEmailIcon = (email: Email) => {
    const subject = email.subject.toLowerCase()
    if (subject.includes('security') || subject.includes('alert')) return '🔒'
    if (subject.includes('invoice') || subject.includes('payment')) return '💳'
    if (subject.includes('digest') || subject.includes('weekly')) return '📊'
    if (subject.includes('meeting') || subject.includes('calendar')) return '📅'
    return '📧'
  }

  // Get priority badge for emails/events
  const getPriorityBadge = (score?: number) => {
    if (score === undefined) return null
    if (score >= 0.8) return <span className="priority-badge high" title={`Priority: ${(score * 100).toFixed(0)}%`}>!</span>
    if (score >= 0.6) return <span className="priority-badge medium" title={`Priority: ${(score * 100).toFixed(0)}%`}>*</span>
    return null
  }

  // Get tab title for breadcrumb
  const getTabTitle = () => {
    switch (activeTab) {
      case 'overview': return 'Overview'
      case 'email': return 'Email'
      case 'calendar': return 'Calendar'
      case 'news': return 'News'
      default: return 'Overview'
    }
  }

  // Render main content based on active tab
  const renderContent = () => {
    switch (activeTab) {
      case 'email':
        const personalEmails = emails.filter(e => e.account === 'Personal')
        const workEmails = emails.filter(e => e.account === 'Work')

        const renderEmailItem = (email: Email) => {
          const isExpanded = expandedEmailId === email.id
          return (
            <div key={email.id} className="email-item-wrapper">
              <div
                className={`email-item ${isExpanded ? 'expanded' : ''}`}
                onClick={() => setExpandedEmailId(isExpanded ? null : email.id)}
              >
                <span className={`email-expand-icon ${isExpanded ? 'expanded' : ''}`}>▶</span>
                <div className="email-icon">{getEmailIcon(email)}</div>
                <div className="email-content">
                  <div className="email-subject">{email.subject}</div>
                  <div className="email-from">{email.from}</div>
                </div>
                <div className="email-actions">
                  <button
                    className={`email-action star ${email.starred ? 'active' : ''}`}
                    onClick={(e) => { e.stopPropagation(); handleEmailStar(email.id) }}
                    title="Star"
                  >
                    {email.starred ? '★' : '☆'}
                  </button>
                  <button
                    className={`email-action important ${email.important ? 'active' : ''}`}
                    onClick={(e) => { e.stopPropagation(); handleEmailImportant(email.id) }}
                    title="Important"
                  >
                    !
                  </button>
                  <button
                    className="email-action archive"
                    onClick={(e) => { e.stopPropagation(); handleEmailArchive(email.id) }}
                    title="Archive"
                  >
                    📥
                  </button>
                  <button
                    className="email-action delete"
                    onClick={(e) => { e.stopPropagation(); handleEmailDelete(email.id) }}
                    title="Delete"
                  >
                    🗑
                  </button>
                  {email.url && (
                    <button
                      className="email-action open-external"
                      onClick={(e) => { e.stopPropagation(); window.open(email.url, '_blank') }}
                      title="Open in Gmail"
                    >
                      ↗
                    </button>
                  )}
                </div>
              </div>
              {isExpanded && (
                <div className="email-body">
                  {email.body || email.snippet || 'No content available'}
                </div>
              )}
            </div>
          )
        }

        return (
          <div className="dual-column">
            {/* Personal Emails */}
            <div className="column-card">
              <div className="column-header">
                <div className="column-title">
                  <span className="icon">👤</span>
                  Personal
                </div>
                <span className="column-badge personal">{personalEmails.length}</span>
              </div>
              {emailsLoading && <div className="loading">Loading...</div>}
              {emailsError && <div className="error">Error: {emailsError}</div>}
              {!emailsLoading && personalEmails.length === 0 && <div className="no-data">No personal emails</div>}
              {!emailsLoading && personalEmails.map(renderEmailItem)}
            </div>

            {/* Work Emails */}
            <div className="column-card">
              <div className="column-header">
                <div className="column-title">
                  <span className="icon">💼</span>
                  Work
                </div>
                <span className="column-badge work">{workEmails.length}</span>
              </div>
              {emailsLoading && <div className="loading">Loading...</div>}
              {!emailsLoading && workEmails.length === 0 && <div className="no-data">No work emails</div>}
              {!emailsLoading && workEmails.map(renderEmailItem)}
            </div>
          </div>
        )

      case 'calendar':
        const personalEvents = calendarEvents.filter(e => e.calendars?.includes('Personal'))
        const workEvents = calendarEvents.filter(e => e.calendars?.includes('Work'))

        const renderEventItem = (event: CalendarEvent) => (
          <div key={event.id} className="item-row">
            <div className="item-icon">
              {event.summary.toLowerCase().includes('standup') ? '👥' :
               event.summary.toLowerCase().includes('call') ? '📞' :
               event.summary.toLowerCase().includes('meeting') ? '🤝' :
               event.summary.toLowerCase().includes('lunch') ? '🍽️' : '📋'}
            </div>
            <div className="item-content">
              <div className="item-title">{event.summary}</div>
              <div className="item-sub">
                {new Date(event.start).toLocaleDateString('en-US', {
                  weekday: 'short',
                  month: 'short',
                  day: 'numeric'
                })} at {new Date(event.start).toLocaleTimeString('en-US', {
                  hour: 'numeric',
                  minute: '2-digit'
                })}
                {event.location && ` • ${event.location}`}
              </div>
            </div>
          </div>
        )

        return (
          <div className="dual-column">
            {/* Personal Calendar */}
            <div className="column-card">
              <div className="column-header">
                <div className="column-title">
                  <span className="icon">👤</span>
                  Personal
                </div>
                <span className="column-badge personal">{personalEvents.length}</span>
              </div>
              {calendarLoading && <div className="loading">Loading...</div>}
              {calendarError && <div className="error">Error: {calendarError}</div>}
              {!calendarLoading && personalEvents.length === 0 && <div className="no-data">No personal events</div>}
              {!calendarLoading && personalEvents.map(renderEventItem)}
            </div>

            {/* Work Calendar */}
            <div className="column-card">
              <div className="column-header">
                <div className="column-title">
                  <span className="icon">💼</span>
                  Work
                </div>
                <span className="column-badge work">{workEvents.length}</span>
              </div>
              {calendarLoading && <div className="loading">Loading...</div>}
              {!calendarLoading && workEvents.length === 0 && <div className="no-data">No work events</div>}
              {!calendarLoading && workEvents.map(renderEventItem)}
            </div>
          </div>
        )

      case 'news':
        return (
          <div className="content-grid">
            <div className="card card-full">
              <div className="card-header">
                <span className="card-title">Latest News</span>
                <span className="card-badge">{news.length} articles</span>
              </div>
              {newsLoading && <div className="loading">Loading news...</div>}
              {newsError && <div className="error">Error: {newsError}</div>}
              {!newsLoading && news.length === 0 && <div className="no-data">No news available</div>}
              <div className="article-list">
                {!newsLoading && news.map((article, idx) => (
                  <div
                    key={idx}
                    className="article-row"
                    onClick={() => window.open(article.url, '_blank')}
                  >
                    <div className="article-info">
                      <div className="article-title">{article.title}</div>
                      <div className="article-source">{article.source}</div>
                      {article.description && (
                        <div className="article-summary">{article.description}</div>
                      )}
                    </div>
                    <div className="article-time">
                      {new Date(article.publishedAt).toLocaleDateString()}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )

      default: // overview
        return (
          <div className="content-grid">
            {/* Insights */}
            <div className="card card-full">
              <div className="card-header">
                <span className="card-title">Today's Insights</span>
                <span className="card-badge">AI Generated</span>
              </div>
              {suggestionsLoading ? (
                <p className="insight-text">Loading insights...</p>
              ) : (
                <p className="insight-text">
                  {suggestions?.summary || 'No insights available yet. Check back soon!'}
                </p>
              )}
            </div>

            {/* Suggestions */}
            <div className="card">
              <div className="card-header">
                <span className="card-title">Suggestions</span>
              </div>
              <div className="suggestion-list">
                {suggestions?.suggestions.slice(0, 3).map((suggestion, idx) => (
                  <div key={idx} className="suggestion-row">
                    <div className="suggestion-dot"></div>
                    <span>{suggestion}</span>
                  </div>
                )) || (
                  <div className="no-data">No suggestions yet</div>
                )}
              </div>
            </div>

            {/* Recommended Articles */}
            <div className="card">
              <div className="card-header">
                <span className="card-title">Recommended</span>
              </div>
              {recommendedLoading ? (
                <div className="no-data">Finding articles...</div>
              ) : (
                <div className="article-list">
                  {recommendedArticles.slice(0, 3).map((article) => (
                    <div
                      key={article.id}
                      className="article-row"
                      onClick={() => {
                        markArticleRead(article.id)
                        window.open(article.url, '_blank')
                      }}
                    >
                      <div className="article-info">
                        <div className="article-title">{article.title}</div>
                        <div className="article-source">{article.source}</div>
                        {(article.summary || article.description) && (
                          <div className="article-summary">{article.summary || article.description}</div>
                        )}
                      </div>
                    </div>
                  ))}
                  {recommendedArticles.length === 0 && (
                    <div className="no-data">No recommendations - all caught up!</div>
                  )}
                </div>
              )}
            </div>

            {/* Priority Emails */}
            <div className="card">
              <div className="card-header">
                <span className="card-title">Priority Emails</span>
              </div>
              {emails.slice(0, 3).map((email) => (
                <div key={email.id} className="email-item" onClick={() => email.url && window.open(email.url, '_blank')}>
                  {getPriorityBadge(email.priority_score)}
                  <div className="email-icon">{getEmailIcon(email)}</div>
                  <div className="email-content">
                    <div className="email-subject">{email.subject}</div>
                    <div className="email-from">{email.from}</div>
                  </div>
                  <div className="email-actions">
                    <button
                      className={`email-action star ${email.starred ? 'active' : ''}`}
                      onClick={(e) => { e.stopPropagation(); handleEmailStar(email.id) }}
                      title="Star"
                    >
                      {email.starred ? '★' : '☆'}
                    </button>
                    <button
                      className="email-action archive"
                      onClick={(e) => { e.stopPropagation(); handleEmailArchive(email.id) }}
                      title="Archive"
                    >
                      📥
                    </button>
                    <button
                      className="email-action delete"
                      onClick={(e) => { e.stopPropagation(); handleEmailDelete(email.id) }}
                      title="Delete"
                    >
                      🗑
                    </button>
                  </div>
                </div>
              ))}
              {emails.length === 0 && <div className="no-data">No emails</div>}
            </div>

            {/* Important Events */}
            <div className="card">
              <div className="card-header">
                <span className="card-title">Important Events</span>
              </div>
              {calendarEvents.slice(0, 3).map((event) => (
                <div key={event.id} className="item-row">
                  {getPriorityBadge(event.priority_score)}
                  <div className="item-icon">
                    {event.summary.toLowerCase().includes('standup') ? '👥' :
                     event.summary.toLowerCase().includes('call') ? '📞' : '📋'}
                  </div>
                  <div className="item-content">
                    <div className="item-title">{event.summary}</div>
                    <div className="item-sub">
                      {new Date(event.start).toLocaleDateString('en-US', {
                        weekday: 'short',
                        month: 'short',
                        day: 'numeric'
                      })}, {new Date(event.start).toLocaleTimeString('en-US', {
                        hour: 'numeric',
                        minute: '2-digit'
                      })}
                    </div>
                  </div>
                </div>
              ))}
              {calendarEvents.length === 0 && <div className="no-data">No upcoming events</div>}
            </div>
          </div>
        )
    }
  }

  return (
    <div className="app">
      <div className="layout">
        {/* Left Icon Nav */}
        <nav className="icon-nav">
          <div className="logo-icon">L</div>

          <button
            className={`nav-icon ${activeTab === 'overview' ? 'active' : ''}`}
            onClick={() => setActiveTab('overview')}
          >
            🏠
            <span className="tooltip">Overview</span>
          </button>
          <Link to="/emails" className="nav-icon">
            📧
            <span className="tooltip">Email</span>
          </Link>
          <Link to="/calendar" className="nav-icon">
            📅
            <span className="tooltip">Calendar</span>
          </Link>
          <Link to="/news" className="nav-icon">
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
              <strong>{getTabTitle()}</strong>
            </div>

            <div className="top-center">
              <div className="command-trigger" onClick={() => setShowCommandPalette(true)}>
                <span className="icon">🔍</span>
                <span>Search or ask Lyla...</span>
                <span className="hint">⌘K</span>
              </div>
            </div>

            <div className="top-right">
              {weather && (
                <div className="weather-pill">
                  <span>☁️</span>
                  <span>{Math.round(weather.temperature)}° {weather.location}</span>
                </div>
              )}
              <span>{currentTime.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })}</span>
            </div>
          </div>

          <div className="content-scroll">
            {renderContent()}
          </div>
        </div>

        {/* Right Chat Panel */}
        <div className="chat-panel">
          {/* Lyla Profile */}
          <div className="lyla-profile">
            <div className="lyla-avatar">
              <LylaAvatar emotion={lylaEmotion} size={56} />
            </div>
            <div className="lyla-info">
              <div className="lyla-name">
                Lyla
                <span className="lyla-status">Online</span>
              </div>
              <div className="lyla-tagline">LYrate Lifeform Approximation</div>
              <div className="emotion-indicator">{emotionText}</div>
            </div>
            <button className="expand-btn" title="Expand to main view">⤢</button>
          </div>

          {/* Quick Actions */}
          <div className="quick-actions">
            <button className="quick-btn active">💬 Chat</button>
            <button className="quick-btn" onClick={() => setActiveTab('email')}>📧 Emails</button>
            <button className="quick-btn" onClick={() => setActiveTab('calendar')}>📅 Schedule</button>
            <button className="quick-btn" onClick={() => setActiveTab('news')}>📰 Articles</button>
          </div>

          {/* Chat Messages */}
          <div className="chat-messages">
            {chatMessages.map((msg, idx) => (
              <div key={idx} className={`message ${msg.role}`}>
                <div className="message-avatar">
                  {msg.role === 'lyla' ? <LylaAvatarSmall /> : 'J'}
                </div>
                <div>
                  <div className="message-bubble">{msg.message}</div>
                </div>
              </div>
            ))}
          </div>

          {/* Chat Input */}
          <div className="chat-input-area">
            <div className="chat-input-wrapper">
              <input
                type="text"
                className="chat-input"
                placeholder="Ask Lyla anything..."
                value={chatInput}
                onChange={(e) => setChatInput(e.target.value)}
                onKeyPress={(e) => e.key === 'Enter' && !chatLoading && handleSendMessage()}
                disabled={chatLoading}
              />
              <button
                className="send-btn"
                onClick={handleSendMessage}
                disabled={chatLoading}
              >
                {chatLoading ? '...' : 'Send'}
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Command Palette */}
      <div
        className={`command-overlay ${showCommandPalette ? 'open' : ''}`}
        onClick={(e) => e.target === e.currentTarget && setShowCommandPalette(false)}
      >
        <div className="command-palette">
          <div className="command-input-wrapper">
            <span className="icon">🔍</span>
            <input
              type="text"
              className="command-input"
              placeholder="Search or ask Lyla..."
              ref={commandInputRef}
            />
          </div>
          <div className="command-results">
            <div className="command-section">
              <div className="command-section-title">Quick Actions</div>
              <div className="command-item selected" onClick={() => { setShowCommandPalette(false) }}>
                <div className="icon">💬</div>
                <div className="info">
                  <div className="title">Ask Lyla</div>
                  <div className="desc">Chat with your AI assistant</div>
                </div>
                <div className="shortcut"><kbd>↵</kbd></div>
              </div>
              <div className="command-item" onClick={() => { setActiveTab('email'); setShowCommandPalette(false) }}>
                <div className="icon">📧</div>
                <div className="info">
                  <div className="title">Check Email</div>
                  <div className="desc">View recent messages</div>
                </div>
                <div className="shortcut"><kbd>⌘</kbd><kbd>E</kbd></div>
              </div>
              <div className="command-item" onClick={() => { setActiveTab('calendar'); setShowCommandPalette(false) }}>
                <div className="icon">📅</div>
                <div className="info">
                  <div className="title">Today's Schedule</div>
                  <div className="desc">View calendar events</div>
                </div>
                <div className="shortcut"><kbd>⌘</kbd><kbd>S</kbd></div>
              </div>
            </div>
            <div className="command-section">
              <div className="command-section-title">Recent Articles</div>
              {recommendedArticles.slice(0, 2).map((article) => (
                <div
                  key={article.id}
                  className="command-item"
                  onClick={() => {
                    markArticleRead(article.id)
                    window.open(article.url, '_blank')
                    setShowCommandPalette(false)
                  }}
                >
                  <div className="icon">📄</div>
                  <div className="info">
                    <div className="title">{article.title}</div>
                    <div className="desc">{article.source}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>
          <div className="command-footer">
            <span><kbd>↑</kbd><kbd>↓</kbd> Navigate</span>
            <span><kbd>↵</kbd> Select</span>
            <span><kbd>Esc</kbd> Close</span>
          </div>
        </div>
      </div>

      {/* Settings Modal */}
      {showSettings && (
        <Settings
          onClose={() => setShowSettings(false)}
          zipCode={zipCode}
          onZipChange={(zip) => {
            setZipCode(zip)
            fetchWeather(zip)
          }}
        />
      )}
    </div>
  )
}

function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route
        path="/oauth/callback"
        element={
          <ProtectedRoute>
            <OAuthCallback />
          </ProtectedRoute>
        }
      />
      <Route
        path="/emails"
        element={
          <ProtectedRoute>
            <EmailsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/calendar"
        element={
          <ProtectedRoute>
            <CalendarPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/news"
        element={
          <ProtectedRoute>
            <NewsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/*"
        element={
          <ProtectedRoute>
            <Dashboard />
          </ProtectedRoute>
        }
      />
    </Routes>
  )
}

export default App
