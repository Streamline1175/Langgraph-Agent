// ADAPTER TEMPLATE for an internal design system from JFrog Artifactory.
//
// 1. Copy this file to src/ui-kit/internal.js (gitignored-friendly name is
//    fine too) and replace the placeholder package/component names with the
//    real exports of your internal React UI module.
// 2. Configure registry auth (frontend/.npmrc — see .npmrc.example) and
//    `npm install @yourco/react-ui`.
// 3. Run with the kit selected:
//        UI_KIT=./src/ui-kit/internal.js npm run dev
//
// Only map what your kit provides — re-export the defaults for the rest,
// so a partial design system still yields a fully working console.

/* eslint-disable import/no-unresolved */
// import { ChatBubble, ChipGroup, MessageInput } from '@yourco/react-ui';

export {
  // Keep the default implementations for anything your kit doesn't cover:
  HumanBubble,
  AiBubble,
  ToolCard,
  ErrorBubble,
  PatternPicker,
  Composer,
} from './default';

// ---------------------------------------------------------------------------
// Example mappings — uncomment and adapt once the package is installed.
// Each adapter translates the app's props (see the contract in default.js)
// into your kit's component API.
// ---------------------------------------------------------------------------

// export function HumanBubble({ content }) {
//   return <ChatBubble align="right" variant="user">{content}</ChatBubble>;
// }

// export function AiBubble({ content, node, toolCalls = [], streaming, critic }) {
//   return (
//     <ChatBubble
//       align="left"
//       variant={critic ? 'warning' : 'assistant'}
//       badge={node}
//       loading={streaming}
//     >
//       {toolCalls.map((tc, i) => (
//         <code key={i}>{tc.name}({JSON.stringify(tc.args)})</code>
//       ))}
//       {content}
//     </ChatBubble>
//   );
// }

// export function PatternPicker({ patterns, value, onChange, disabled }) {
//   return (
//     <ChipGroup
//       items={patterns.map((p) => ({ id: p.id, label: p.label }))}
//       selected={value}
//       onSelect={onChange}
//       disabled={disabled}
//     />
//   );
// }

// export function Composer({ onSend, busy }) {
//   return <MessageInput onSubmit={onSend} disabled={busy} />;
// }
