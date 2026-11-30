import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.jsx'
import keycloak, { initKeycloak } from './keycloak.js'
import './styles.css'

initKeycloak()
  .then((authenticated) => {
    if (!authenticated) {
      keycloak.login()
      return
    }
    ReactDOM.createRoot(document.getElementById('root')).render(
      <React.StrictMode>
        <App keycloak={keycloak} />
      </React.StrictMode>,
    )
  })
  .catch((err) => {
    console.error('Keycloak init failed', err)
    document.getElementById('root').innerHTML = '<p style="padding:2rem;font-family:sans-serif">Authentication failed to initialize. Check Keycloak configuration.</p>'
  })