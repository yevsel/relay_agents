import { useEffect, useState } from 'react'
import { Icon } from './icons'

const BOTFATHER = 'https://core.telegram.org/bots#botfather'
const APP_PATH = '/app'

function Wordmark({ className = '' }) {
  return (
    <span className={`brand landing-brand ${className}`.trim()}>
      <span className="brand-mark"><Icon name="relay" /></span>
      <span>relay<span className="brand-dot">.</span></span>
    </span>
  )
}

function RelayDemo() {
  return (
    <figure className="example relay-demo">
      <figcaption className="example-label">
        <span aria-hidden="true" />
        From your menu to Telegram
      </figcaption>
      <div className="relay-scene">
        <article className="source-sheet" aria-label="Example source: Sunday opening hours">
          <div className="source-sheet-head">
            <span className="source-file-mark" aria-hidden="true"><Icon name="book" /></span>
            <span>
              <strong>Opening hours</strong>
              <small>menu.pdf</small>
            </span>
          </div>
          <div className="source-detail">
            <small>Sunday</small>
            <strong>10 am – 4 pm</strong>
          </div>
          <div className="source-detail">
            <small>Last food orders</small>
            <strong>3:30 pm</strong>
          </div>
        </article>

        <span className="relay-handoff" aria-hidden="true"><Icon name="relay" /></span>

        <div className="chat-card">
          <div className="chat-head">
            <span className="chat-avatar" aria-hidden="true">GG</span>
            <span className="chat-who">
              <strong>Good Ground Coffee</strong>
              <small>Telegram bot</small>
            </span>
          </div>
          <div className="chat-body">
            <p className="msg in">What time do you close on Sunday?</p>
            <p className="msg out">We close at 4 pm on Sunday. Last food orders are at 3:30 pm.</p>
          </div>
        </div>
      </div>
      <p className="example-note">A customer asks. Relay answers from the hours in your menu.</p>
    </figure>
  )
}

export default function Landing({ keycloak }) {
  const signedIn = Boolean(keycloak?.authenticated)
  const username = keycloak?.tokenParsed?.preferred_username
  const [authError, setAuthError] = useState('')

  useEffect(() => {
    document.title = 'Relay Agents — Telegram answers from your own content'
  }, [])

  function startAuth(action) {
    setAuthError('')
    if (!keycloak) {
      setAuthError('The sign-in service isn’t configured.')
      return
    }
    const options = { redirectUri: `${window.location.origin}${APP_PATH}` }
    const request = action === 'register' ? keycloak.register(options) : keycloak.login(options)
    request?.catch?.(() => {
      setAuthError('We couldn’t reach the sign-in service. Try again in a moment.')
    })
  }

  return (
    <div className="landing">
      <a className="skip-link" href="#main">Skip to content</a>

      <header className="landing-nav">
        <a href="/" aria-label="Relay Agents home">
          <Wordmark />
        </a>
        <nav className="landing-links" aria-label="Page">
          <a href="#sources">What it answers from</a>
          <a href="#how">How it works</a>
        </nav>
        <div className="landing-actions">
          {signedIn ? (
            <>
              {username && <span className="landing-user">Signed in as {username}</span>}
              <a className="button primary small" href={APP_PATH}>Open dashboard</a>
            </>
          ) : (
            <>
              <button type="button" className="landing-signin" onClick={() => startAuth('login')}>Sign in</button>
              <button type="button" className="button primary small" onClick={() => startAuth('register')}>Get started</button>
            </>
          )}
        </div>
      </header>

      <main className="landing-main" id="main">
        <section className="hero" aria-labelledby="hero-title">
          <div className="hero-copy">
            <h1 id="hero-title">Answer customer questions on Telegram, using your own content.</h1>
            <p className="hero-lede">
              Relay connects to the bot your customers already message. Upload a menu, a policy,
              or a few pages from your site. When someone asks, the answer comes from that material.
            </p>
            <div className="hero-actions">
              {signedIn ? (
                <a className="button primary" href={APP_PATH}>Open dashboard</a>
              ) : (
                <button type="button" className="button primary" onClick={() => startAuth('register')}>Start setup</button>
              )}
              <a className="button ghost" href="#how">See how it works</a>
            </div>
            <p className="hero-note">Two steps. Your own bot. No new app for your customers.</p>
            {authError && <p className="auth-error" role="alert">{authError}</p>}
          </div>

          <RelayDemo />
        </section>

        <section className="landing-section" id="sources" aria-labelledby="sources-title">
          <div className="section-split">
            <div>
              <h2 className="section-title" id="sources-title">Answers come from your material, not the open web.</h2>
              <p className="section-lede">
                Every workspace has its own knowledge base. Add what you already give customers,
                and Relay answers from that.
              </p>
            </div>
            <dl className="source-rows">
              <div className="source-row">
                <dt>Documents</dt>
                <dd>PDF, TXT, and Markdown files up to 5 MB — menus, price lists, policies, handbooks.</dd>
              </div>
              <div className="source-row">
                <dt>Public web pages</dt>
                <dd>Point Relay at a page on your site. Re-scrape it whenever the page changes.</dd>
              </div>
            </dl>
          </div>
        </section>

        <section className="landing-section" id="how" aria-labelledby="how-title">
          <div className="how-head">
            <h2 className="section-title" id="how-title">Two steps, then it’s live.</h2>
            <p className="section-lede">
              You don’t need a new inbox or a new app for your customers. The bot sits in Telegram,
              where the conversation already happens.
            </p>
          </div>
          <div className="how-grid">
            <article className="how-step">
              <span className="how-num">01</span>
              <h3>Connect your Telegram bot</h3>
              <p>
                Create a bot with <a href={BOTFATHER} target="_blank" rel="noreferrer">BotFather</a>,
                then paste its token into Relay. The bot keeps its name and photo.
              </p>
            </article>
            <article className="how-step">
              <span className="how-num">02</span>
              <h3>Add what it should know</h3>
              <p>
                Upload files or add a public page. Relay splits the text into passages and indexes
                them for your workspace only.
              </p>
            </article>
          </div>
          <p className="how-note">
            <Icon name="check" />
            <span>
              Then customers message the bot as usual. If your material doesn’t cover something,
              it says it doesn’t know and suggests contacting you.
            </span>
          </p>
        </section>

        <section className="landing-section" aria-labelledby="own-title">
          <div className="ownership-panel">
            <div>
              <h2 id="own-title">Each workspace keeps its own bot and knowledge.</h2>
              <p>Relay runs many businesses on one service. What you add stays scoped to the bot your customers are messaging.</p>
            </div>
            <ul className="own-list">
              <li>
                <strong>A bot belongs to one workspace.</strong>
                <span>Its token is stored against that workspace, not shared.</span>
              </li>
              <li>
                <strong>Answers search only that workspace.</strong>
                <span>Retrieval runs against the collection for the bot being messaged.</span>
              </li>
              <li>
                <strong>Removing a source removes its passages.</strong>
                <span>Delete a document and its vectors are removed with it.</span>
              </li>
            </ul>
          </div>
        </section>

        <section className="landing-cta" aria-labelledby="cta-title">
          <div>
            <h2 id="cta-title">Try it with your own Telegram bot.</h2>
            <p>Two steps. Your content. The chat your customers already use.</p>
          </div>
          <div className="cta-actions">
            {signedIn ? (
              <a className="button primary" href={APP_PATH}>Open dashboard</a>
            ) : (
              <button type="button" className="button primary" onClick={() => startAuth('register')}>Start setup</button>
            )}
            <a className="button secondary" href={BOTFATHER} target="_blank" rel="noreferrer">
              Setup guide<Icon name="external" />
            </a>
          </div>
        </section>
      </main>

      <footer className="landing-footer">
        <a href="/" aria-label="Relay Agents home">
          <Wordmark />
        </a>
        <nav aria-label="Footer">
          {signedIn ? (
            <a href={APP_PATH}>Dashboard</a>
          ) : (
            <button type="button" className="footer-link" onClick={() => startAuth('login')}>Sign in</button>
          )}
          <a href={BOTFATHER} target="_blank" rel="noreferrer">Setup guide</a>
        </nav>
        <span>© {new Date().getFullYear()} Relay Agents</span>
      </footer>
    </div>
  )
}
