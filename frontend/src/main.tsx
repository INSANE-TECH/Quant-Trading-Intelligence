import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { useAppStore } from './store/appStore'
import { connection } from './api/client'

// Initialize connection status sync with Zustand store
connection.initStore(useAppStore.getState().setConnectionStatus);

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
