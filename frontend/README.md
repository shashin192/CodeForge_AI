# CodeForge AI frontend

React (JavaScript) workspace for CodeForge AI, the Repository-Aware Persistent Multi-Agent Software Engineering Assistant (RAPMM).

## Setup

Requires Node.js 20 or later.

```bash
npm install
cp .env.example .env.local   # set VITE_API_BASE_URL
npm run dev                  # http://localhost:5173
```

Other commands:

```bash
npm run build      # production build into dist/
npm run preview    # serve the build
npm test           # unit tests (Node's test runner)
npm run contract -- http://localhost:8000   # print the real API contract
```

### Connecting to FastAPI

Use one of these:

- **CORS:** set `VITE_API_BASE_URL=http://localhost:8000` and allow `http://localhost:5173` in FastAPI's `CORSMiddleware`, including the `Authorization` header.
- **Dev proxy:** set `VITE_API_BASE_URL=/` and `DEV_PROXY_TARGET=http://localhost:8000`. No CORS change is needed.

A production host must serve `index.html` for unknown paths (single-page app fallback).

## Endpoints integrated

| Method | Path | Used for |
| --- | --- | --- |
| GET | `/api/repositories` | Repository list, on load and after sync |
| POST | `/api/repositories/sync` | Synchronization |

No other request is sent.

## Contract status: NOT VERIFIED

The FastAPI source and `openapi.json` were not available when this was written. These are assumptions to confirm:

| Item | Current behaviour | Where to change |
| --- | --- | --- |
| Authentication | `Authorization: Bearer <token>` on both calls when a token is entered. Sync requires a token in the UI; listing is attempted without one and the server decides. | `services/api/client.js` |
| Sync request body | None sent | `services/api/repositories.api.js` |
| Sync response | Any 2xx is success; body is ignored; the list is then reloaded | same |
| List response | A JSON array of objects, or an array under a property you name | `services/api/repositories.adapter.js` or Settings |
| Response field names | None assumed. Keys are shown as returned until mapped | same |
| Errors | FastAPI's default `detail` (string or validation list) is shown if present | `services/api/apiErrors.js` |
| Pagination | Not handled | `services/api/repositories.api.js` |

To finish the contract:

1. Run `npm run contract -- <server URL>`.
2. Put the verified key names in `REPOSITORY_CONTRACT` in `repositories.adapter.js`.
3. Update the request code if the schema shows a body, query parameters or pagination.

Until then, **Settings → Repository field mapping** maps keys for one browser. A saved browser mapping overrides the source defaults. Mapping an identifier keeps repository detail links stable.

## Awaiting backend endpoints

| Feature | UI prepared | Service boundary (`pending.api.js`) |
| --- | --- | --- |
| Agent execution and status | Agents, Analysis | `agentExecutionService` |
| Chat, sessions, conversation retrieval | No screen yet | `chatService` |
| Analysis reports, scan progress | Analysis | `analysisService` |
| Findings retrieval | Findings list, filters, detail, evidence | `findingsService`, `hooks/useFindings.js` |
| Historical comparison | History | `historyService` |
| Language distribution, latest commit, file tree, repository memory | Repository details | Not defined |
| Repository activity, user profile | Overview, account menu | Not defined |

`FindingView` in `services/api/types.js` is a frontend display model, not a backend schema.

## Structure

```
src/
  app/          App, routes, providers
  components/   layout, common, repositories, agents, findings
  contexts/     AppContext
  hooks/        repository store and data hooks
  pages/        one file per page
  services/api/ client, errors, adapter, endpoint modules
  utils/        configuration, formatting, pure query logic
  styles/       Tailwind theme
```

## Security notes

- The token is held in memory only. It is not written to storage, URLs, logs or error text, and a reload removes it.
- Local storage holds display preferences and field-key names.
- Response properties whose names look like credentials are removed before display.
- Never put a token in a `VITE_` variable.

## Verification

Run while writing this version, without access to the real backend:

| Check | Result |
| --- | --- |
| `npm test` | 8 passed |
| Browser scenarios (headless Chrome, mocked API) | 11 passed |
| `npm install`, `npm run dev`, `npm run build` | **Not run:** package registry blocked |
| Real backend integration | **Not run** |

The browser scenarios used an esbuild bundle with real React, Axios and Tailwind, but with temporary stand-ins for React Router, React Hook Form and Lucide (icons from the Lucide set in `react-icons`). Behaviour with those three real libraries, and the Vite configuration, still needs checking. The test stand-ins are not part of this project. No lockfile is included; `npm install` creates one.

### Checklist after `npm install`

1. `npm run build` completes without errors.
2. Every sidebar link opens its page, including on a narrow window.
3. The token dialog rejects an empty value; Settings saves a field mapping.
4. With the backend running, enter a token, synchronize, and confirm the list loads.
