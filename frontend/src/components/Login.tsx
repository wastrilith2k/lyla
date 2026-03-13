import { useState } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'

// Lyla Avatar for login page
const LylaLoginAvatar = () => (
  <svg viewBox="0 0 100 100" fill="none" xmlns="http://www.w3.org/2000/svg" style={{ width: 80, height: 80 }}>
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
    <circle cx="50" cy="50" r="48" fill="url(#glow)"/>
    <ellipse cx="50" cy="38" rx="32" ry="28" fill="url(#hairGrad)"/>
    <ellipse cx="50" cy="52" rx="24" ry="28" fill="url(#skinGrad)"/>
    <path d="M26 38 Q30 25 50 22 Q70 25 74 38 Q70 32 50 30 Q30 32 26 38" fill="url(#hairGrad)"/>
    <path d="M30 40 Q35 32 45 35 L40 42 Z" fill="url(#hairGrad)"/>
    <path d="M70 40 Q65 32 55 35 L60 42 Z" fill="url(#hairGrad)"/>
    <ellipse cx="40" cy="52" rx="6" ry="7" fill="#fff"/>
    <ellipse cx="60" cy="52" rx="6" ry="7" fill="#fff"/>
    <ellipse cx="40" cy="52" rx="4" ry="5" fill="#fbbf24"/>
    <ellipse cx="60" cy="52" rx="4" ry="5" fill="#fbbf24"/>
    <circle cx="40" cy="51" r="2" fill="#000"/>
    <circle cx="60" cy="51" r="2" fill="#000"/>
    <circle cx="41" cy="50" r="1" fill="#fff"/>
    <circle cx="61" cy="50" r="1" fill="#fff"/>
    <path d="M33 45 Q40 43 46 45" stroke="#a08060" strokeWidth="1.5" fill="none" strokeLinecap="round"/>
    <path d="M54 45 Q60 43 67 45" stroke="#a08060" strokeWidth="1.5" fill="none" strokeLinecap="round"/>
    <path d="M50 56 L48 62 Q50 64 52 62 L50 56" fill="#e8b090"/>
    <path d="M42 68 Q50 74 58 68" stroke="#c08070" strokeWidth="2" fill="none" strokeLinecap="round"/>
    <circle cx="30" cy="60" r="4" fill="#ffb6b6" opacity="0.4"/>
    <circle cx="70" cy="60" r="4" fill="#ffb6b6" opacity="0.4"/>
  </svg>
)

export function Login() {
  const [isSignUp, setIsSignUp] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [isLoading, setIsLoading] = useState(false)

  const { signInWithGoogle, signInWithEmail, signUp, error, clearError } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const from = location.state?.from?.pathname || '/'

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setIsLoading(true)
    clearError()

    try {
      if (isSignUp) {
        await signUp(email, password)
      } else {
        await signInWithEmail(email, password)
      }
      navigate(from, { replace: true })
    } catch {
      // Error is handled in context
    } finally {
      setIsLoading(false)
    }
  }

  const handleGoogleSignIn = async () => {
    setIsLoading(true)
    clearError()

    try {
      await signInWithGoogle()
      navigate(from, { replace: true })
    } catch {
      // Error is handled in context
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <div className="login-container">
      <div className="login-card">
        <div className="login-header">
          <LylaLoginAvatar />
          <h1>Welcome to Lyla</h1>
          <p>Your personal AI assistant</p>
        </div>

        {error && (
          <div className="login-error">
            {error}
          </div>
        )}

        <button
          className="google-signin-btn"
          onClick={handleGoogleSignIn}
          disabled={isLoading}
        >
          <svg viewBox="0 0 24 24" width="20" height="20">
            <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
            <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
            <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"/>
            <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/>
          </svg>
          Continue with Google
        </button>

        <div className="login-divider">
          <span>or</span>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label htmlFor="email">Email</label>
            <input
              type="email"
              id="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              required
              disabled={isLoading}
            />
          </div>

          <div className="form-group">
            <label htmlFor="password">Password</label>
            <input
              type="password"
              id="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
              required
              minLength={6}
              disabled={isLoading}
            />
          </div>

          <button type="submit" className="submit-btn" disabled={isLoading}>
            {isLoading ? 'Loading...' : isSignUp ? 'Create Account' : 'Sign In'}
          </button>
        </form>

        <div className="login-footer">
          <button
            className="toggle-mode-btn"
            onClick={() => {
              setIsSignUp(!isSignUp)
              clearError()
            }}
            disabled={isLoading}
          >
            {isSignUp ? 'Already have an account? Sign in' : "Don't have an account? Sign up"}
          </button>
        </div>
      </div>
    </div>
  )
}
