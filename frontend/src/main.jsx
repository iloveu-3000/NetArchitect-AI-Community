import { createRoot } from 'react-dom/client'
import '@fontsource-variable/manrope'
import '@fontsource/ibm-plex-mono/latin-500.css'
import './base.css'
import Enterprise from './Enterprise.jsx'

createRoot(document.getElementById('root')).render(<Enterprise />)
