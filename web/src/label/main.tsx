import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { LabelPage } from './LabelPage'
import './label.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <LabelPage />
  </StrictMode>,
)
