// The default UI kit — the contract every kit must satisfy.
//
// The app only ever imports these names from '@ui-kit', so an internal
// design-system package (e.g. pulled from JFrog Artifactory) replaces the
// look of the console by exporting the same names. See
// src/ui-kit/internal.example.js for an adapter template and docs/UI_KIT.md
// for the full walkthrough.
//
// Contract (all React components, RN-web compatible):
//   HumanBubble({ content })
//   AiBubble({ content, node, toolCalls, streaming, critic })
//   ToolCard({ name, args, output, running })
//   ErrorBubble({ message })
//   PatternPicker({ patterns, value, onChange, disabled })
//   Composer({ onSend, busy })

export {
  HumanBubble,
  AiBubble,
  ToolCard,
  ErrorBubble,
} from '../components/MessageBubble';
export { default as PatternPicker } from '../components/PatternPicker';
export { default as Composer } from '../components/Composer';
