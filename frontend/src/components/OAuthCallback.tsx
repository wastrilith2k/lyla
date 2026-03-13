import { useEffect, useState, useRef } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'

export function OAuthCallback() {
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const { getIdToken } = useAuth()
  const [status, setStatus] = useState<'processing' | 'success' | 'error'>('processing')
  const [message, setMessage] = useState('Processing authentication...')
  const processedRef = useRef(false)

  useEffect(() => {
    // Prevent double-submission (React strict mode can trigger this twice)
    if (processedRef.current) return
    processedRef.current = true

    const handleCallback = async () => {
      const code = searchParams.get('code')
      const error = searchParams.get('error')
      const service = sessionStorage.getItem('oauth_service') || 'gmail'

      if (error) {
        setStatus('error')
        setMessage(`Authentication failed: ${error}`)
        return
      }

      if (!code) {
        setStatus('error')
        setMessage('No authorization code received')
        return
      }

      try {
        const token = await getIdToken()
        const response = await fetch('http://localhost:8001/api/oauth/callback', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
          },
          body: JSON.stringify({ code, service }),
        })

        if (response.ok) {
          const data = await response.json()
          setStatus('success')
          setMessage(data.message || `${service} connected successfully!`)
          sessionStorage.removeItem('oauth_service')
          // Redirect to home after a brief delay
          setTimeout(() => navigate('/'), 2000)
        } else {
          const errorData = await response.json()
          throw new Error(errorData.detail || 'Failed to complete authentication')
        }
      } catch (err) {
        setStatus('error')
        setMessage(err instanceof Error ? err.message : 'Authentication failed')
      }
    }

    handleCallback()
  }, [searchParams, getIdToken, navigate])

  return (
    <div className="oauth-callback-container">
      <div className="oauth-callback-card">
        <div className={`oauth-status-icon ${status}`}>
          {status === 'processing' && <div className="spinner"></div>}
          {status === 'success' && <span>ok</span>}
          {status === 'error' && <span>X</span>}
        </div>
        <h2>
          {status === 'processing' && 'Connecting...'}
          {status === 'success' && 'Connected!'}
          {status === 'error' && 'Connection Failed'}
        </h2>
        <p>{message}</p>
        {status === 'error' && (
          <button className="oauth-retry-btn" onClick={() => navigate('/')}>
            Return to Dashboard
          </button>
        )}
        {status === 'success' && (
          <p className="oauth-redirect-msg">Redirecting to dashboard...</p>
        )}
      </div>
    </div>
  )
}
