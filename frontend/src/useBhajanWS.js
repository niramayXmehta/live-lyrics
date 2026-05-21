import { useState, useEffect, useRef, useCallback } from 'react'

const WS_URL = `ws://${window.location.host}/ws`

export function useBhajanWS() {
  const [state, setState] = useState({
    bhajan_title: '',
    current_idx:  0,
    total_lines:  0,
    last_score:   0,
    last_heard:   '',
    is_paused:    false,
    lines:        [],
  })
  const [connected, setConnected] = useState(false)
  const wsRef = useRef(null)
  const reconnectTimer = useRef(null)

  const connect = useCallback(() => {
    const ws = new WebSocket(WS_URL)
    wsRef.current = ws

    ws.onopen = () => {
      setConnected(true)
      clearTimeout(reconnectTimer.current)
    }

    ws.onmessage = (e) => {
      const msg = JSON.parse(e.data)
      if (msg.type === 'state') {
        setState({
          bhajan_title: msg.bhajan_title,
          current_idx:  msg.current_idx,
          total_lines:  msg.total_lines,
          last_score:   msg.last_score,
          last_heard:   msg.last_heard,
          is_paused:    msg.is_paused,
          lines:        msg.lines || [],
        })
      }
    }

    ws.onclose = () => {
      setConnected(false)
      reconnectTimer.current = setTimeout(connect, 2000)
    }

    ws.onerror = () => {
      ws.close()
    }
  }, [])

  useEffect(() => {
    connect()
    return () => {
      clearTimeout(reconnectTimer.current)
      wsRef.current?.close()
    }
  }, [connect])

  return { state, connected }
}
