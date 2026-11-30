import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.jsx'
import Landing from './Landing.jsx'
import keycloak, { initKeycloak } from './keycloak.js'
import './styles.css'

const root = ReactDOM.createRoot(document.getElementById('root'))
const APP_PATH = '/app'

function currentRoute() {
  return window.location.pathname.replace(/\/+$/, '') || '/'
}

function isAppRoute() {
  return currentRoute() === APP_PATH
}

function appRedirect() {
  return `${window.location.origin}${APP_PATH}`
}

function renderError(message) {
  root.render(
    <div className="boot">
      <p>{message}</p>
      <a href="/">Back to homepage</a>
    </div>,
  )
}

function render() {
  if (isAppRoute()) {
    if (!keycloak.authenticated) {
      keycloak.login({ redirectUri: appRedirect() }).catch(() => {
        renderError('We couldn’t reach the sign-in service. Check that Keycloak is running, then reload.')
      })
      return
    }
    root.render(
      <React.StrictMode>
        <App keycloak={keycloak} />
      </React.StrictMode>,
    )
    return
  }

  root.render(
    <React.StrictMode>
      <Landing keycloak={keycloak} />
    </React.StrictMode>,
  )
}

// The public page can render immediately. The auth check only changes the header action.
if (!isAppRoute()) render()

initKeycloak()
  .then(render)
  .catch((error) => {
    console.error('Keycloak init failed', error)
    if (isAppRoute()) {
      renderError('Authentication failed to initialize. Check the Keycloak configuration and reload.')
    } else {
      // Keep the public page usable. Auth buttons surface their own error if clicked.
      render()
    }
  })
