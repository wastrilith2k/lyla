/**
 * Custom chat hook for Lyla with Firebase auth integration
 * Uses Vercel AI SDK for streaming chat responses
 */
import { useChat as useAIChat } from 'ai/react'
import type { Message } from 'ai/react'
import { useAuth } from '../contexts/AuthContext'
import { useCallback, useState } from 'react'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8001'

export interface UseChatOptions {
  sessionId?: string
  onError?: (error: Error) => void
  onFinish?: (message: Message) => void
}

export function useChat(options: UseChatOptions = {}) {
  const { getIdToken, user } = useAuth()
  const [isConnecting, setIsConnecting] = useState(false)

  const {
    messages,
    input,
    handleInputChange,
    handleSubmit: aiHandleSubmit,
    isLoading,
    error,
    setMessages,
    append,
    reload,
    stop,
  } = useAIChat({
    api: `${API_URL}/api/chat/stream`,
    headers: async () => {
      const token = await getIdToken()
      return {
        Authorization: `Bearer ${token}`,
        'Content-Type': 'application/json',
      }
    },
    body: {
      session_id: options.sessionId || 'default',
    },
    onError: (error) => {
      console.error('Chat error:', error)
      options.onError?.(error)
    },
    onFinish: (message) => {
      options.onFinish?.(message)
    },
  })

  // Custom submit handler that ensures auth
  const handleSubmit = useCallback(
    async (e?: React.FormEvent) => {
      e?.preventDefault()
      if (!user) {
        options.onError?.(new Error('Not authenticated'))
        return
      }
      setIsConnecting(true)
      try {
        await aiHandleSubmit(e)
      } finally {
        setIsConnecting(false)
      }
    },
    [user, aiHandleSubmit, options]
  )

  // Send a message programmatically
  const sendMessage = useCallback(
    async (content: string) => {
      if (!user) {
        options.onError?.(new Error('Not authenticated'))
        return
      }
      const token = await getIdToken()
      await append(
        { role: 'user', content },
        {
          headers: {
            Authorization: `Bearer ${token}`,
            'Content-Type': 'application/json',
          },
          body: {
            session_id: options.sessionId || 'default',
          },
        }
      )
    },
    [user, getIdToken, append, options.sessionId]
  )

  // Clear chat history
  const clearHistory = useCallback(async () => {
    if (!user) return

    try {
      const token = await getIdToken()
      await fetch(`${API_URL}/api/chat/history?session_id=${options.sessionId || 'default'}`, {
        method: 'DELETE',
        headers: {
          Authorization: `Bearer ${token}`,
        },
      })
      setMessages([])
    } catch (error) {
      console.error('Failed to clear history:', error)
    }
  }, [user, getIdToken, options.sessionId, setMessages])

  // Load chat history from backend
  const loadHistory = useCallback(async () => {
    if (!user) return

    try {
      const token = await getIdToken()
      const response = await fetch(
        `${API_URL}/api/chat/history?session_id=${options.sessionId || 'default'}&limit=50`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      )
      const data = await response.json()

      if (data.messages) {
        const formattedMessages: Message[] = data.messages.map(
          (msg: { role: string; content: string; timestamp: string }, index: number) => ({
            id: `history-${index}`,
            role: msg.role === 'lyla' ? 'assistant' : 'user',
            content: msg.content,
            createdAt: new Date(msg.timestamp),
          })
        )
        setMessages(formattedMessages)
      }
    } catch (error) {
      console.error('Failed to load history:', error)
    }
  }, [user, getIdToken, options.sessionId, setMessages])

  return {
    messages,
    input,
    handleInputChange,
    handleSubmit,
    sendMessage,
    isLoading: isLoading || isConnecting,
    error,
    clearHistory,
    loadHistory,
    setMessages,
    reload,
    stop,
  }
}

export default useChat
