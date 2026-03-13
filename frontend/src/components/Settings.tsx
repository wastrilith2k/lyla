import { useState, useEffect, KeyboardEvent } from 'react'
import { useAuth } from '../contexts/AuthContext'

interface SettingsProps {
  onClose: () => void
  zipCode: string
  onZipChange: (zip: string) => void
}

interface OAuthConnection {
  id: number
  service_type: string
  account_email: string
  account_name: string | null
  created_at: string
}

interface Preference {
  id: number
  preference_type: string
  preference_value: string
  confidence: number
  source: string | null
  created_at: string
}

export function Settings({ onClose, zipCode, onZipChange }: SettingsProps) {
  const { getIdToken } = useAuth()
  const [localZip, setLocalZip] = useState(zipCode)
  const [connections, setConnections] = useState<OAuthConnection[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Preference states
  const [preferences, setPreferences] = useState<Preference[]>([])
  const [vipInput, setVipInput] = useState('')
  const [interestInput, setInterestInput] = useState('')
  const [dislikeInput, setDislikeInput] = useState('')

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
    fetchConnections()
    fetchPreferences()
  }, [])

  const fetchConnections = async () => {
    try {
      const response = await authFetch('http://localhost:8001/api/oauth/connections')
      if (response.ok) {
        const data = await response.json()
        setConnections(data.connections || [])
      }
    } catch (err) {
      console.error('Failed to fetch connections:', err)
    }
  }

  const fetchPreferences = async () => {
    try {
      const response = await authFetch('http://localhost:8001/api/preferences')
      if (response.ok) {
        const data = await response.json()
        setPreferences(data.preferences || [])
      }
    } catch (err) {
      console.error('Failed to fetch preferences:', err)
    }
  }

  const addPreference = async (type: string, value: string) => {
    if (!value.trim()) return
    try {
      const response = await authFetch('http://localhost:8001/api/preferences', {
        method: 'POST',
        body: JSON.stringify({
          preference_type: type,
          preference_value: value.trim(),
          confidence: 1.0
        })
      })
      if (response.ok) {
        fetchPreferences()
      }
    } catch (err) {
      console.error('Failed to add preference:', err)
    }
  }

  const deletePreference = async (prefId: number) => {
    try {
      const response = await authFetch(`http://localhost:8001/api/preferences/${prefId}`, {
        method: 'DELETE'
      })
      if (response.ok) {
        setPreferences((prev) => prev.filter((p) => p.id !== prefId))
      }
    } catch (err) {
      console.error('Failed to delete preference:', err)
    }
  }

  const handleKeyDown = (e: KeyboardEvent<HTMLInputElement>, type: string, value: string, setter: (v: string) => void) => {
    if (e.key === 'Enter') {
      e.preventDefault()
      addPreference(type, value)
      setter('')
    }
  }

  // Filter preferences by type
  const vipContacts = preferences.filter(p => p.preference_type === 'vip_contact')
  const interests = preferences.filter(p => p.preference_type === 'topic_interest')
  const dislikes = preferences.filter(p => p.preference_type === 'topic_dislike')

  const handleConnectGoogle = async () => {
    setLoading(true)
    setError(null)
    try {
      const response = await authFetch('http://localhost:8001/api/oauth/google/authorize')
      if (response.ok) {
        const data = await response.json()
        sessionStorage.setItem('oauth_service', 'google')
        window.location.href = data.auth_url
      } else {
        throw new Error('Failed to get authorization URL')
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to connect Google account')
    } finally {
      setLoading(false)
    }
  }

  const handleDisconnect = async (connectionId: number) => {
    setLoading(true)
    setError(null)
    try {
      const response = await authFetch(`http://localhost:8001/api/oauth/connection/${connectionId}`, {
        method: 'DELETE',
      })
      if (response.ok) {
        setConnections((prev) => prev.filter((c) => c.id !== connectionId))
      } else {
        throw new Error('Failed to disconnect account')
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to disconnect')
    } finally {
      setLoading(false)
    }
  }

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault()
    if (localZip && localZip.length === 5) {
      onZipChange(localZip)
      onClose()
    }
  }

  const googleConnections = connections.filter((c) => c.service_type === 'google')

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal-content settings-modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h2>Settings</h2>
          <button className="close-button" onClick={onClose}>x</button>
        </div>
        <div className="modal-body">
          {error && <div className="settings-error">{error}</div>}

          {/* Connected Accounts Section */}
          <div className="settings-section">
            <h3>Google Accounts</h3>
            <p className="settings-description">
              Connect your Google accounts for email and calendar access.
            </p>

            <div className="account-connections">
              <div className="service-section">
                <div className="service-header">
                  <span className="service-label">Connected Accounts</span>
                  <button
                    className="add-account-btn"
                    onClick={handleConnectGoogle}
                    disabled={loading}
                  >
                    + Add Account
                  </button>
                </div>
                {googleConnections.length === 0 ? (
                  <div className="no-accounts">No Google accounts connected</div>
                ) : (
                  googleConnections.map((conn) => (
                    <div className="account-row" key={conn.id}>
                      <div className="account-info">
                        <span className="account-icon">G</span>
                        <span className="account-email">{conn.account_email}</span>
                      </div>
                      <button
                        className="disconnect-btn"
                        onClick={() => handleDisconnect(conn.id)}
                        disabled={loading}
                      >
                        Disconnect
                      </button>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>

          {/* Prioritization Preferences Section */}
          <div className="settings-section">
            <h3>Prioritization Preferences</h3>
            <p className="settings-description">
              Help Lyla understand what's important to you. She'll use these to prioritize your emails, meetings, and articles.
            </p>

            {/* VIP Contacts */}
            <div className="preference-group">
              <label className="preference-label">VIP Contacts</label>
              <p className="preference-hint">Emails from these addresses will be prioritized</p>
              <div className="tag-input-container">
                <input
                  type="email"
                  placeholder="Add email address..."
                  value={vipInput}
                  onChange={(e) => setVipInput(e.target.value)}
                  onKeyDown={(e) => handleKeyDown(e, 'vip_contact', vipInput, setVipInput)}
                  className="tag-input"
                />
                <button
                  type="button"
                  className="tag-add-btn"
                  onClick={() => { addPreference('vip_contact', vipInput); setVipInput('') }}
                >
                  +
                </button>
              </div>
              <div className="tags-list">
                {vipContacts.map((pref) => (
                  <span key={pref.id} className="tag tag-vip">
                    {pref.preference_value}
                    <button className="tag-remove" onClick={() => deletePreference(pref.id)}>x</button>
                  </span>
                ))}
              </div>
            </div>

            {/* Topics I Care About */}
            <div className="preference-group">
              <label className="preference-label">Topics I Care About</label>
              <p className="preference-hint">Articles and emails matching these topics will be prioritized</p>
              <div className="tag-input-container">
                <input
                  type="text"
                  placeholder="Add topic (e.g., AI, Python)..."
                  value={interestInput}
                  onChange={(e) => setInterestInput(e.target.value)}
                  onKeyDown={(e) => handleKeyDown(e, 'topic_interest', interestInput, setInterestInput)}
                  className="tag-input"
                />
                <button
                  type="button"
                  className="tag-add-btn"
                  onClick={() => { addPreference('topic_interest', interestInput); setInterestInput('') }}
                >
                  +
                </button>
              </div>
              <div className="tags-list">
                {interests.map((pref) => (
                  <span key={pref.id} className="tag tag-interest">
                    {pref.preference_value}
                    <button className="tag-remove" onClick={() => deletePreference(pref.id)}>x</button>
                  </span>
                ))}
              </div>
            </div>

            {/* Topics to Deprioritize */}
            <div className="preference-group">
              <label className="preference-label">Topics to Deprioritize</label>
              <p className="preference-hint">Content matching these will be shown less prominently</p>
              <div className="tag-input-container">
                <input
                  type="text"
                  placeholder="Add topic (e.g., newsletters, marketing)..."
                  value={dislikeInput}
                  onChange={(e) => setDislikeInput(e.target.value)}
                  onKeyDown={(e) => handleKeyDown(e, 'topic_dislike', dislikeInput, setDislikeInput)}
                  className="tag-input"
                />
                <button
                  type="button"
                  className="tag-add-btn"
                  onClick={() => { addPreference('topic_dislike', dislikeInput); setDislikeInput('') }}
                >
                  +
                </button>
              </div>
              <div className="tags-list">
                {dislikes.map((pref) => (
                  <span key={pref.id} className="tag tag-dislike">
                    {pref.preference_value}
                    <button className="tag-remove" onClick={() => deletePreference(pref.id)}>x</button>
                  </span>
                ))}
              </div>
            </div>
          </div>

          {/* Weather Settings Section */}
          <div className="settings-section">
            <h3>Weather Location</h3>
            <form onSubmit={handleSave}>
              <label>
                Zip Code
                <input
                  type="text"
                  name="zipCode"
                  placeholder="Enter zip code"
                  value={localZip}
                  onChange={(e) => setLocalZip(e.target.value)}
                  pattern="[0-9]{5}"
                  maxLength={5}
                  className="settings-input"
                />
              </label>
              <button type="submit" className="save-button">Save</button>
            </form>
          </div>
        </div>
      </div>
    </div>
  )
}
