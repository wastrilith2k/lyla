import { useState, useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import { Settings } from '../components/Settings'

interface NewsArticle {
  title: string
  description: string
  url: string
  urlToImage: string | null
  publishedAt: string
  source: string
  sources?: string[]
  relevance_score?: number
  interest_level?: 'high' | 'medium' | 'low'
  summary?: string
  recommendation?: string | null
}

interface PrioritizedArticles {
  high_interest: NewsArticle[]
  medium_interest: NewsArticle[]
  other_headlines: { title: string; source: string | string[]; url: string }[]
}

export function NewsPage() {
  const { getIdToken } = useAuth()
  const location = useLocation()
  const [articles, setArticles] = useState<NewsArticle[]>([])
  const [prioritizedData, setPrioritizedData] = useState<PrioritizedArticles | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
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
    fetchNews()
  }, [])

  const fetchNews = async () => {
    setLoading(true)
    setError(null)
    try {
      const endpoint = usePrioritized
        ? 'http://localhost:8001/api/articles/prioritized?limit=20'
        : 'http://localhost:8001/api/news'
      const response = await authFetch(endpoint)
      if (response.ok) {
        const data = await response.json()
        console.log('News response:', data)

        if (usePrioritized) {
          setPrioritizedData({
            high_interest: data.high_interest || [],
            medium_interest: data.medium_interest || [],
            other_headlines: data.other_headlines || []
          })
          setArticles([])
        } else {
          setArticles(data.articles || [])
          setPrioritizedData(null)
        }
      } else {
        const errData = await response.json()
        setError(errData.detail || 'Failed to fetch news')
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
    const diffHours = Math.floor((now.getTime() - date.getTime()) / (1000 * 60 * 60))

    if (diffHours < 1) return 'Just now'
    if (diffHours < 24) return `${diffHours}h ago`
    return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
  }

  const handleZipChange = (zip: string) => {
    setZipCode(zip)
    localStorage.setItem('zipCode', zip)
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
              <strong>News</strong>
            </div>

            <div className="top-right">
              <label className="priority-toggle" title="Show AI-curated articles">
                <input
                  type="checkbox"
                  checked={usePrioritized}
                  onChange={(e) => {
                    setUsePrioritized(e.target.checked)
                    setTimeout(fetchNews, 0)
                  }}
                />
                <span>For You</span>
              </label>
              <button onClick={fetchNews} className="refresh-btn-small" disabled={loading}>
                {loading ? '...' : '↻'}
              </button>
              <span>{currentTime.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })}</span>
            </div>
          </div>

          <div className="page-content-inner">
            {error && <div className="error-message">{error}</div>}

            {loading ? (
              <div className="loading">
                {usePrioritized ? 'Analyzing articles for you...' : 'Loading news...'}
              </div>
            ) : usePrioritized && prioritizedData ? (
              <div className="tiered-articles">
                {/* High Interest Section */}
                {prioritizedData.high_interest.length > 0 && (
                  <div className="article-tier">
                    <h2 className="tier-header tier-high">Recommended for You</h2>
                    <div className="high-interest-grid">
                      {prioritizedData.high_interest.map((article, index) => (
                        <a
                          key={index}
                          href={article.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="article-card high-interest"
                        >
                          {article.urlToImage && (
                            <div className="article-image">
                              <img src={article.urlToImage} alt="" />
                            </div>
                          )}
                          <div className="article-content">
                            <div className="article-meta">
                              <span className="article-source">{article.source || (article.sources && article.sources[0])}</span>
                              <span className="relevance-badge high">Read This</span>
                            </div>
                            <h3 className="article-title">{article.title}</h3>
                            {article.summary && (
                              <p className="article-summary">{article.summary}</p>
                            )}
                            {article.recommendation && (
                              <p className="article-recommendation">{article.recommendation}</p>
                            )}
                          </div>
                        </a>
                      ))}
                    </div>
                  </div>
                )}

                {/* Medium Interest Section */}
                {prioritizedData.medium_interest.length > 0 && (
                  <div className="article-tier">
                    <h2 className="tier-header tier-medium">Also of Interest</h2>
                    <div className="medium-interest-list">
                      {prioritizedData.medium_interest.map((article, index) => (
                        <a
                          key={index}
                          href={article.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="article-row medium-interest"
                        >
                          <div className="article-row-content">
                            <span className="article-source-small">{article.source || (article.sources && article.sources[0])}</span>
                            <h4 className="article-title-small">{article.title}</h4>
                            {article.summary && (
                              <p className="article-summary-small">{article.summary}</p>
                            )}
                          </div>
                        </a>
                      ))}
                    </div>
                  </div>
                )}

                {/* Other Headlines */}
                {prioritizedData.other_headlines.length > 0 && (
                  <div className="article-tier">
                    <h2 className="tier-header tier-other">Other Headlines</h2>
                    <ul className="headlines-list">
                      {prioritizedData.other_headlines.map((article, index) => (
                        <li key={index}>
                          <a href={article.url} target="_blank" rel="noopener noreferrer">
                            {article.title}
                          </a>
                          <span className="headline-source">
                            {Array.isArray(article.source) ? article.source[0] : article.source}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {prioritizedData.high_interest.length === 0 &&
                 prioritizedData.medium_interest.length === 0 &&
                 prioritizedData.other_headlines.length === 0 && (
                  <div className="empty-state">
                    <p>No articles to show. Try adding some interests in Settings.</p>
                  </div>
                )}
              </div>
            ) : articles.length === 0 ? (
              <div className="empty-state">
                <p>No news articles available</p>
              </div>
            ) : (
              <div className="news-grid">
                {articles.map((article, index) => (
                  <a
                    key={index}
                    href={article.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="news-card"
                  >
                    {article.urlToImage && (
                      <div className="news-image">
                        <img src={article.urlToImage} alt="" />
                      </div>
                    )}
                    <div className="news-content">
                      <div className="news-meta">
                        <span className="news-source">{article.source}</span>
                        <span className="news-date">{formatDate(article.publishedAt)}</span>
                      </div>
                      <h3 className="news-title">{article.title}</h3>
                      {article.description && (
                        <p className="news-description">{article.description}</p>
                      )}
                    </div>
                  </a>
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
