// THEME TEMPLATE — swap only the design tokens while keeping the default
// components. Lighter-weight than a full UI-kit adapter: every default
// component reads its colors from '@theme', so pointing UI_THEME at a file
// like this restyles the entire console.
//
//   1. Copy to src/theme.internal.js and map your design system's tokens
//      (import them from your Artifactory package if it exports tokens).
//   2. Run:  UI_THEME=./src/theme.internal.js npm run dev
//
// import { tokens } from '@yourco/design-tokens';

export const colors = {
  bg: '#f5f6fa', //          tokens.color.background.page
  panel: '#ffffff', //       tokens.color.background.surface
  panelAlt: '#eef0f6',
  border: '#d8dce8',
  text: '#1a2233', //        tokens.color.text.primary
  textDim: '#5c6784',
  accent: '#2f5fd0', //      tokens.color.brand.primary
  accentSoft: '#dde7fb',
  human: '#2f5fd0',
  critic: '#b98a1f',
  criticBg: '#fbf3dd',
  tool: '#e7f5ee',
  toolBorder: '#9fd4ba',
  error: '#c0392b',
  ok: '#1f9d66',
};
