import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ScrollView, StyleSheet, Text, Pressable, View } from 'react-native';
import { createChatClient, fetchHealth, fetchPatterns, fetchThread } from './api';
import Composer from './components/Composer';
import PatternPicker from './components/PatternPicker';
import {
  AiBubble,
  ErrorBubble,
  HumanBubble,
  ToolCard,
} from './components/MessageBubble';
import { colors } from './theme';

const newThreadId = () => `thread-${Math.random().toString(36).slice(2, 10)}`;

export default function App() {
  const [patterns, setPatterns] = useState([]);
  const [pattern, setPattern] = useState('react');
  const [threadId, setThreadId] = useState(newThreadId);
  const [health, setHealth] = useState(null);
  const [status, setStatus] = useState('connecting');
  const [messages, setMessages] = useState([]); // canonical thread history
  const [live, setLive] = useState([]); // in-flight turn events
  const [busy, setBusy] = useState(false);
  const scrollRef = useRef(null);
  const clientRef = useRef(null);

  // ---- websocket event reducer ----------------------------------------
  const onEvent = useCallback((ev) => {
    switch (ev.type) {
      case 'token':
        setLive((prev) => {
          const next = [...prev];
          const i = next.findIndex((x) => x.kind === 'run' && x.id === ev.run_id);
          if (i >= 0) next[i] = { ...next[i], content: next[i].content + ev.content };
          else next.push({ kind: 'run', id: ev.run_id, node: ev.node, content: ev.content, done: false });
          return next;
        });
        break;
      case 'ai_message': {
        const msg = ev.message;
        if (!msg) break;
        setLive((prev) => {
          const next = [...prev];
          const i = next.findIndex((x) => x.kind === 'run' && x.id === ev.run_id);
          const item = {
            kind: 'run',
            id: ev.run_id,
            node: ev.node,
            content: msg.content || '',
            toolCalls: msg.tool_calls || [],
            critic: msg.type === 'critic',
            done: true,
          };
          if (i >= 0) next[i] = item;
          else next.push(item);
          return next;
        });
        break;
      }
      case 'tool_start':
        setLive((prev) => [
          ...prev,
          { kind: 'tool', id: ev.run_id, name: ev.name, args: ev.args, running: true },
        ]);
        break;
      case 'tool_end':
        setLive((prev) =>
          prev.map((x) =>
            x.kind === 'tool' && x.id === ev.run_id
              ? { ...x, output: ev.output, running: false }
              : x,
          ),
        );
        break;
      case 'done':
        setMessages(ev.messages || []);
        setLive([]);
        setBusy(false);
        break;
      case 'error':
        setLive((prev) => [...prev, { kind: 'error', id: `err-${prev.length}`, message: ev.message }]);
        setBusy(false);
        break;
      default:
        break;
    }
  }, []);

  useEffect(() => {
    clientRef.current = createChatClient(onEvent, setStatus);
    fetchPatterns().then((d) => setPatterns(d.patterns || [])).catch(() => {});
    fetchHealth().then(setHealth).catch(() => {});
    return () => clientRef.current?.close();
  }, [onEvent]);

  useEffect(() => {
    scrollRef.current?.scrollToEnd({ animated: true });
  }, [messages, live]);

  const send = useCallback(
    (text) => {
      setMessages((prev) => [...prev, { type: 'human', content: text }]);
      setBusy(true);
      const ok = clientRef.current?.send({ thread_id: threadId, pattern, message: text });
      if (!ok) {
        setBusy(false);
        setLive((prev) => [
          ...prev,
          { kind: 'error', id: `err-${prev.length}`, message: 'Not connected — retrying…' },
        ]);
      }
    },
    [threadId, pattern],
  );

  const resetThread = useCallback(() => {
    const id = newThreadId();
    setThreadId(id);
    setMessages([]);
    setLive([]);
    setBusy(false);
  }, []);

  const switchPattern = useCallback(
    async (p) => {
      setPattern(p);
      // Threads are shared across patterns (same checkpointer) — reload history.
      try {
        const d = await fetchThread(threadId, p);
        setMessages(d.messages || []);
      } catch {
        /* keep current view */
      }
    },
    [threadId],
  );

  const backendLabel = useMemo(() => {
    if (!health) return '…';
    return health.live_models ? 'frontier models (OpenAI iface)' : 'mock model (no key)';
  }, [health]);

  return (
    <View style={styles.root}>
      <View style={styles.header}>
        <View style={styles.headerTop}>
          <Text style={styles.title}>LangGraph Agent Console</Text>
          <View style={styles.headerRight}>
            <View style={[styles.dot, { backgroundColor: status === 'connected' ? colors.ok : colors.error }]} />
            <Text style={styles.meta}>{status} · {backendLabel}</Text>
            <Pressable style={styles.newThread} onPress={resetThread}>
              <Text style={styles.newThreadText}>＋ New thread</Text>
            </Pressable>
          </View>
        </View>
        <PatternPicker patterns={patterns} value={pattern} onChange={switchPattern} disabled={busy} />
        <Text style={styles.meta}>
          thread: {threadId}
          {health ? ` · RAG: ${(health.rag_categories || []).join(', ')}` : ''}
        </Text>
      </View>

      <ScrollView ref={scrollRef} style={styles.scroll} contentContainerStyle={styles.scrollInner}>
        {messages.length === 0 && live.length === 0 ? <Welcome /> : null}
        {messages.map((m, i) => renderMessage(m, i))}
        {live.map((item) => renderLive(item))}
      </ScrollView>

      <Composer onSend={send} busy={busy} />
    </View>
  );
}

function renderMessage(m, i) {
  const key = m.id || `m-${i}`;
  if (m.type === 'human') return <HumanBubble key={key} content={m.content} />;
  if (m.type === 'tool')
    return <ToolCard key={key} name={m.name || 'tool'} output={m.content} running={false} />;
  return (
    <AiBubble
      key={key}
      content={m.content}
      toolCalls={m.tool_calls}
      critic={m.type === 'critic'}
    />
  );
}

function renderLive(item) {
  if (item.kind === 'run')
    return (
      <AiBubble
        key={item.id}
        content={item.content}
        node={item.node}
        toolCalls={item.toolCalls || []}
        streaming={!item.done}
        critic={item.critic}
      />
    );
  if (item.kind === 'tool')
    return (
      <ToolCard
        key={item.id}
        name={item.name}
        args={item.args}
        output={item.output}
        running={item.running}
      />
    );
  return <ErrorBubble key={item.id} message={item.message} />;
}

function Welcome() {
  return (
    <View style={styles.welcome}>
      <Text style={styles.welcomeTitle}>Ask the agent something</Text>
      <Text style={styles.welcomeBody}>
        Try: “Which customer renewal is at risk and why?” · “What’s the status of the
        checkout latency ticket, and what is 15% of Acme’s ARR?” · Switch patterns above to
        compare a single ReAct agent, a supervisor delegating to specialists (A2A), or a
        reflection loop that critiques and refines its own answer.
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, height: '100%', backgroundColor: colors.bg },
  header: {
    padding: 14,
    gap: 10,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    backgroundColor: colors.panel,
  },
  headerTop: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 8,
  },
  headerRight: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { color: colors.text, fontSize: 17, fontWeight: '800' },
  meta: { color: colors.textDim, fontSize: 11 },
  dot: { width: 8, height: 8, borderRadius: 4 },
  newThread: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  newThreadText: { color: colors.textDim, fontSize: 12 },
  scroll: { flex: 1 },
  scrollInner: { padding: 16, maxWidth: 900, width: '100%', alignSelf: 'center' },
  welcome: {
    backgroundColor: colors.panelAlt,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: colors.border,
    padding: 18,
    marginTop: 24,
    gap: 8,
  },
  welcomeTitle: { color: colors.text, fontSize: 15, fontWeight: '700' },
  welcomeBody: { color: colors.textDim, fontSize: 13, lineHeight: 20 },
});
