// Transport layer for the agent runtime.
//
// In the browser the Vite dev server proxies /api and /ws to the FastAPI
// backend. In a native React Native app, point BASE/WS_BASE at the host
// machine (e.g. http://10.0.2.2:8000) — everything else is identical.

const BASE = '';
const WS_BASE = () => {
  const proto = window.location.protocol === 'https:' ? 'wss' : 'ws';
  return `${proto}://${window.location.host}`;
};

export async function fetchHealth() {
  const r = await fetch(`${BASE}/api/health`);
  return r.json();
}

export async function fetchPatterns() {
  const r = await fetch(`${BASE}/api/patterns`);
  return r.json();
}

export async function fetchThread(threadId, pattern) {
  const r = await fetch(
    `${BASE}/api/threads/${encodeURIComponent(threadId)}/messages?pattern=${pattern}`,
  );
  return r.json();
}

/**
 * Persistent WebSocket chat client with auto-reconnect.
 * Usage:
 *   const client = createChatClient(onEvent, onStatus);
 *   client.send({ thread_id, pattern, message });
 */
export function createChatClient(onEvent, onStatus) {
  let ws = null;
  let closedByUser = false;
  let retry = 0;

  const connect = () => {
    ws = new WebSocket(`${WS_BASE()}/ws/chat`);
    ws.onopen = () => {
      retry = 0;
      onStatus('connected');
    };
    ws.onmessage = (e) => {
      try {
        onEvent(JSON.parse(e.data));
      } catch {
        /* ignore malformed frames */
      }
    };
    ws.onclose = () => {
      onStatus('disconnected');
      if (!closedByUser) {
        const delay = Math.min(1000 * 2 ** retry, 10000);
        retry += 1;
        setTimeout(connect, delay);
      }
    };
    ws.onerror = () => ws.close();
  };
  connect();

  return {
    send(payload) {
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: 'chat', ...payload }));
        return true;
      }
      return false;
    },
    close() {
      closedByUser = true;
      ws?.close();
    },
  };
}
