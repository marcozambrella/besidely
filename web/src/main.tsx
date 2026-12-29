import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './Scuro.css'
import App from './App.tsx'
import { preparaRitorno } from './ritorno.ts'

preparaRitorno()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
