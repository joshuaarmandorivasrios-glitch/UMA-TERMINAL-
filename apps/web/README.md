# UMA Web Console

Vite + React + TypeScript responsive dashboard.

## Local development
```bash
npm install
npm run dev
```

## Production build
```bash
npm run build
npm run preview
```

## Data status
The current UI is a **demonstration preview**. It contains clearly labelled sample project and system data. It does not connect to Android/Termux, does not run shell commands, and does not claim to show live telemetry.

The real transport will be added through a versioned UMA API/relay. Local nodes will initiate authenticated outbound connections; Vercel will host the dashboard and lightweight control-plane endpoints, not a persistent user terminal.
