import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { colors } from '@theme';

const NODE_LABELS = {
  agent: 'agent',
  supervisor: 'supervisor',
  research: 'research agent',
  analyst: 'analyst agent',
  generate: 'generator',
  critique: 'critic',
  refine: 'refiner',
  delegate: 'delegation',
  tools: 'tools',
};

export function NodeBadge({ node }) {
  if (!node) return null;
  return (
    <View style={styles.badge}>
      <Text style={styles.badgeText}>{NODE_LABELS[node] || node}</Text>
    </View>
  );
}

export function HumanBubble({ content }) {
  return (
    <View style={[styles.row, styles.rowRight]}>
      <View style={[styles.bubble, styles.human]}>
        <Text style={[styles.text, styles.humanText]}>{content}</Text>
      </View>
    </View>
  );
}

export function AiBubble({ content, node, toolCalls = [], streaming = false, critic = false }) {
  const hasBody = content && content.trim().length > 0;
  if (!hasBody && !toolCalls.length && !streaming) return null;
  return (
    <View style={styles.row}>
      <View style={[styles.bubble, styles.ai, critic && styles.critic]}>
        <View style={styles.bubbleHeader}>
          <NodeBadge node={critic ? 'critique' : node} />
          {streaming ? <Text style={styles.streamingDot}>●</Text> : null}
        </View>
        {toolCalls.map((tc, i) => (
          <Text key={i} style={styles.toolCall}>
            → {tc.name}({JSON.stringify(tc.args)})
          </Text>
        ))}
        {hasBody ? <Text style={styles.text}>{content}</Text> : null}
      </View>
    </View>
  );
}

export function ToolCard({ name, args, output, running }) {
  const [open, setOpen] = useState(false);
  const preview =
    output && output.length > 160 && !open ? `${output.slice(0, 160)}…` : output;
  return (
    <View style={styles.row}>
      <Pressable style={[styles.bubble, styles.toolCard]} onPress={() => setOpen(!open)}>
        <Text style={styles.toolTitle}>
          🔧 {name}
          {running ? '  · running…' : ''}
        </Text>
        {args ? <Text style={styles.toolMeta}>{JSON.stringify(args)}</Text> : null}
        {preview ? <Text style={styles.toolOutput}>{preview}</Text> : null}
      </Pressable>
    </View>
  );
}

export function ErrorBubble({ message }) {
  return (
    <View style={styles.row}>
      <View style={[styles.bubble, styles.errorBubble]}>
        <Text style={styles.text}>⚠️ {message}</Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { width: '100%', marginVertical: 4, alignItems: 'flex-start' },
  rowRight: { alignItems: 'flex-end' },
  bubble: {
    maxWidth: '82%',
    borderRadius: 14,
    paddingHorizontal: 14,
    paddingVertical: 10,
    backgroundColor: colors.panel,
    borderWidth: 1,
    borderColor: colors.border,
  },
  human: { backgroundColor: colors.human, borderColor: colors.human },
  humanText: { color: '#ffffff' },
  ai: {},
  critic: { backgroundColor: colors.criticBg, borderColor: colors.critic },
  bubbleHeader: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  text: { color: colors.text, fontSize: 14, lineHeight: 21 },
  badge: {
    alignSelf: 'flex-start',
    backgroundColor: colors.accentSoft,
    borderRadius: 6,
    paddingHorizontal: 6,
    paddingVertical: 2,
    marginBottom: 4,
  },
  badgeText: { color: colors.accent, fontSize: 10, fontWeight: '700', textTransform: 'uppercase' },
  streamingDot: { color: colors.ok, fontSize: 10, marginBottom: 4 },
  toolCall: { color: colors.textDim, fontSize: 12, fontFamily: 'monospace', marginBottom: 2 },
  toolCard: { backgroundColor: colors.tool, borderColor: colors.toolBorder },
  toolTitle: { color: colors.ok, fontSize: 12, fontWeight: '700' },
  toolMeta: { color: colors.textDim, fontSize: 11, fontFamily: 'monospace', marginTop: 2 },
  toolOutput: { color: colors.text, fontSize: 12, fontFamily: 'monospace', marginTop: 6 },
  errorBubble: { backgroundColor: colors.error, borderColor: colors.error },
});
