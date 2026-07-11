# Internal UI Kit Integration (JFrog Artifactory)

The console's look is swappable without forking any app code. Two levers,
both selected by env var at build/dev time:

| Lever | Env var | Granularity | Effort |
|---|---|---|---|
| **Theme tokens** | `UI_THEME` | colors only — default components restyle themselves | minutes |
| **Component kit** | `UI_KIT` | replace any/all chat components with your design system's | an adapter file |

Both accept either a local path (`./src/...`) or a **bare package name**
resolved from `node_modules` — which is how an Artifactory-published module
plugs in directly.

---

## Step 1 — Registry auth

```bash
cd frontend
cp .npmrc.example .npmrc     # .npmrc is gitignored
```

Edit `.npmrc` with your scope + registry path:

```ini
@yourco:registry=https://yourco.jfrog.io/artifactory/api/npm/npm-virtual/
//yourco.jfrog.io/artifactory/api/npm/npm-virtual/:_authToken=${ARTIFACTORY_TOKEN}
always-auth=true
```

Export a token (Artifactory profile → identity token) and install:

```bash
export ARTIFACTORY_TOKEN=<token>
npm install @yourco/react-ui        # your internal package
```

## Step 2a — Theme-only swap (fastest aesthetic win)

Copy `src/theme.internal.example.js` → `src/theme.internal.js` and map your
design system's tokens onto the ~15 color names the console uses (`bg`,
`panel`, `text`, `accent`, `human`, `tool`, …). If your package exports
design tokens, import them there:

```js
import { tokens } from '@yourco/design-tokens';
export const colors = { bg: tokens.color.background.page, ... };
```

Run with it:

```bash
UI_THEME=./src/theme.internal.js npm run dev     # or npm run build
```

Every default component reads colors through the `@theme` alias, so this
restyles the entire console with zero component work. (If the package itself
exports a compatible `colors` object, skip the local file entirely:
`UI_THEME=@yourco/agent-theme npm run build`.)

## Step 2b — Full component swap

The app imports its chat components exclusively from the `@ui-kit` alias.
The contract (defined and documented in `src/ui-kit/default.js`):

```
HumanBubble({ content })
AiBubble({ content, node, toolCalls, streaming, critic })
ToolCard({ name, args, output, running })
ErrorBubble({ message })
PatternPicker({ patterns, value, onChange, disabled })
Composer({ onSend, busy })
```

Copy `src/ui-kit/internal.example.js` → `src/ui-kit/internal.js` and adapt
your kit's components to those props — the template shows worked examples.
**Partial adoption is the intended path**: map only what your kit provides
and re-export the defaults for the rest.

```bash
UI_KIT=./src/ui-kit/internal.js npm run dev
```

If your team ships the adapter *inside* the package (recommended once
stable — e.g. an `agent-console` entry point that satisfies the contract),
no local file is needed at all:

```bash
UI_KIT=@yourco/react-ui/agent-console npm run build
```

## Notes

- **React Native compatibility:** the app renders through
  `react-native-web`, but `@ui-kit` components are ordinary React — a
  DOM-based internal design system works fine in the browser. Only keep the
  RN-primitive style if you also want the console portable to native.
- **CI builds:** set `ARTIFACTORY_TOKEN`, `UI_THEME`/`UI_KIT` in the
  pipeline environment; `.npmrc` can be committed if it contains no literal
  secrets (the `${ARTIFACTORY_TOKEN}` form is env-expanded by npm).
- **Verifying the swap took effect:** the dist bundle hash changes between
  default and overridden builds; visually, the header/panel colors are the
  quickest tell.
