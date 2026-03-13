import { createContext, useContext, useState, useEffect, ReactNode } from 'react'
import {
  auth,
  signInWithGoogle,
  signInWithEmail,
  signUpWithEmail,
  signOut as firebaseSignOut,
  onAuthStateChanged,
  handleRedirectResult,
} from '../lib/firebase'
import type { User } from '../lib/firebase'

interface AuthContextType {
  user: User | null
  loading: boolean
  error: string | null
  signInWithGoogle: () => Promise<void>
  signInWithEmail: (email: string, password: string) => Promise<void>
  signUp: (email: string, password: string) => Promise<void>
  signOut: () => Promise<void>
  getIdToken: () => Promise<string | null>
  clearError: () => void
}

const AuthContext = createContext<AuthContextType | undefined>(undefined)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    // Handle redirect result from Google sign-in
    handleRedirectResult().catch((err) => {
      console.error('Redirect result error:', err)
      setError(err instanceof Error ? err.message : 'Failed to complete sign in')
    })

    const unsubscribe = onAuthStateChanged(auth, (user) => {
      setUser(user)
      setLoading(false)
    })

    return () => unsubscribe()
  }, [])

  const handleSignInWithGoogle = async () => {
    try {
      setError(null)
      await signInWithGoogle()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to sign in with Google')
      throw err
    }
  }

  const handleSignInWithEmail = async (email: string, password: string) => {
    try {
      setError(null)
      await signInWithEmail(email, password)
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to sign in'
      // Make Firebase errors more user-friendly
      if (message.includes('wrong-password') || message.includes('user-not-found')) {
        setError('Invalid email or password')
      } else if (message.includes('too-many-requests')) {
        setError('Too many failed attempts. Please try again later.')
      } else {
        setError(message)
      }
      throw err
    }
  }

  const handleSignUp = async (email: string, password: string) => {
    try {
      setError(null)
      await signUpWithEmail(email, password)
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to create account'
      if (message.includes('email-already-in-use')) {
        setError('An account with this email already exists')
      } else if (message.includes('weak-password')) {
        setError('Password should be at least 6 characters')
      } else if (message.includes('invalid-email')) {
        setError('Please enter a valid email address')
      } else {
        setError(message)
      }
      throw err
    }
  }

  const handleSignOut = async () => {
    try {
      setError(null)
      await firebaseSignOut()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to sign out')
      throw err
    }
  }

  const getIdToken = async (): Promise<string | null> => {
    if (!user) return null
    try {
      return await user.getIdToken()
    } catch {
      return null
    }
  }

  const clearError = () => setError(null)

  const value: AuthContextType = {
    user,
    loading,
    error,
    signInWithGoogle: handleSignInWithGoogle,
    signInWithEmail: handleSignInWithEmail,
    signUp: handleSignUp,
    signOut: handleSignOut,
    getIdToken,
    clearError,
  }

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}
