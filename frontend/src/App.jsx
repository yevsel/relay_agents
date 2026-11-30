import { useEffect, useRef, useState } from 'react'
import { addWebpage, createTenant, deleteDoc, getTenant, listMyTenants, reingestDoc, rotateApiKey, uploadDoc } from './api'

const SETUP_GUIDE = 'https://core.telegram.org/bots#botfather'

function Icon({ name, className }) {
  const common = {
    width: 20,
    height: 20,
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.7,
    strokeLinecap: 'round',
    strokeLinejoin: 'round',
    'aria-hidden': true,
    className,
  }
  if (name === 'relay') return <svg {...common}><path d="M3.5 8.5 9 12l-5.5 3.5" /><path d="M10.5 8.5 16 12l-5.5 3.5" /></svg>
  if (name === 'grid') return <svg {...common}><rect x="4" y="4" width="7" height="7" rx="1.5" /><rect x="13" y="4" width="7" height="7" rx="1.5" /><rect x="4" y="13" width="7" height="7" rx="1.5" /><rect x="13" y="13" width="7" height="7" rx="1.5" /></svg>
  if (name === 'book') return <svg {...common}><path d="M5 5.5A1.5 1.5 0 0 1 6.5 4H19v16H6.5A1.5 1.5 0 0 1 5 18.5z" /><path d="M5 17.5h14" /></svg>
  if (name === 'menu') return <svg {...common}><path d="M4 7h16M4 12h16M4 17h16" /></svg>
  if (name === 'close') return <svg {...common}><path d="m6 6 12 12M18 6 6 18" /></svg>
  if (name === 'upload') return <svg {...common}><path d="M12 16V4m0 0L7.5 8.5M12 4l4.5 4.5" /><path d="M5 14v4a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-4" /></svg>
  if (name === 'check') return <svg {...common}><path d="m5 12 4 4L19 6" /></svg>
  if (name === 'refresh') return <svg {...common}><path d="M20 7v5h-5M4 17v-5h5" /><path d="M5.5 9A7 7 0 0 1 18 6l2 2M4 16l2 2a7 7 0 0 0 12.5-3" /></svg>
  if (name === 'external') return <svg {...common}><path d="M14 5h5v5" /><path d="M19 5l-8 8" /><path d="M18 14v4a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h4" /></svg>
  if (name === 'lock') return <svg {...common}><rect x="5" y="10" width="14" height="10" rx="2" /><path d="M8 10V7a4 4 0 0 1 8 0v3" /></svg>
  return <svg {...common}><path d="M12 5v14M5 12h14" /></svg>
}

function initialOf(value) {
  return (value || '?').trim().slice(0, 1).toUpperCase()
}

function SidebarContent({
  idPrefix,
  username,
  workspaces,
  tenant,
  loading,
  onSelectWorkspace,
  onLogout,
  onNavigate,
}) {
  return (
    <div className="sidebar-inner">
      <a className="brand" href="#overview" aria-label="Relay Agents home" onClick={onNavigate}>
        <span className="brand-mark"><Icon name="relay" /></span>
        <span>relay<span className="brand-dot">.</span></span>
      </a>

      <div className="side-group">
        <label className="side-label" htmlFor={`${idPrefix}-workspace`}>Workspace</label>
        <select
          id={`${idPrefix}-workspace`}
          className="workspace-select"
          value={tenant?.tenant_id || ''}
          disabled={loading}
          onChange={(event) => onSelectWorkspace(event.target.value)}
        >
          <option value="">{loading ? 'Loading workspaces…' : '+ New workspace'}</option>
          {workspaces.map((workspace) => (
            <option key={workspace.tenant_id} value={workspace.tenant_id}>
              {workspace.name}{workspace.bots?.[0]?.username ? ` (@${workspace.bots[0].username})` : ''}
            </option>
          ))}
        </select>
      </div>

      <nav className="nav" aria-label="Main">
        <span className="side-label">Manage</span>
        <a className="nav-link" href="#overview" aria-current="page" onClick={onNavigate}>
          <Icon name="grid" />Overview
        </a>
        <a className="nav-link" href="#knowledge" onClick={onNavigate}>
          <Icon name="book" />Knowledge base
        </a>
      </nav>

      <div className="side-bottom">
        <a className="help-link" href={SETUP_GUIDE} target="_blank" rel="noreferrer">
          Setup guide<Icon name="external" />
        </a>
        <div className="profile">
          <span className="avatar" aria-hidden="true">{initialOf(username)}</span>
          <span className="profile-text">
            <strong>{username}</strong>
            <small>Signed in</small>
          </span>
          <button type="button" className="logout" onClick={onLogout}>Log out</button>
        </div>
      </div>
    </div>
  )
}

export default function App({ keycloak }) {
  const username = keycloak?.tokenParsed?.preferred_username || keycloak?.tokenParsed?.name || 'User'
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [token, setToken] = useState('')
  const [tenant, setTenant] = useState(null)
  const [workspaces, setWorkspaces] = useState([])
  const [workspacesLoading, setWorkspacesLoading] = useState(true)
  const [workspaceError, setWorkspaceError] = useState('')
  const [details, setDetails] = useState(null)
  const [file, setFile] = useState(null)
  const [webpageUrl, setWebpageUrl] = useState('')
  const [status, setStatus] = useState({ text: '', isError: false })
  const [busy, setBusy] = useState(false)
  const [docMenuId, setDocMenuId] = useState(null)
  const [navOpen, setNavOpen] = useState(false)
  const fileRef = useRef(null)
  const replaceFileRef = useRef(null)
  const replaceDocIdRef = useRef(null)
  const menuButtonRef = useRef(null)
  const sheetCloseRef = useRef(null)
  const bootRef = useRef(false)

  const documents = details?.documents || []
  const connected = Boolean(tenant)
  const doneSteps = (connected ? 1 : 0) + (documents.length ? 1 : 0)
  const nextStep = !connected ? 'Connect your bot' : documents.length ? 'All set' : 'Add knowledge'

  async function refreshTenant(targetTenant = tenant) {
    if (!targetTenant) return null
    const info = await getTenant(targetTenant.tenant_id, targetTenant.api_key)
    setDetails(info)
    if (info?.name) setName(info.name)
    return info
  }

  async function activateWorkspace(workspace, { scroll = false, announce = true } = {}) {
    const rotated = await rotateApiKey(workspace.tenant_id, keycloak?.token)
    const shaped = {
      tenant_id: workspace.tenant_id,
      api_key: rotated.api_key,
      bot_username: workspace.bots?.[0]?.username,
      name: workspace.name,
    }
    setTenant(shaped)
    setName(workspace.name || '')
    setDetails(null)
    setDocMenuId(null)
    await refreshTenant(shaped)
    if (announce) {
      setStatus({ text: `Editing ${workspace.name}.`, isError: false })
    }
    if (scroll) {
      requestAnimationFrame(() => document.getElementById('knowledge')?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
    }
    return shaped
  }

  async function loadWorkspaces() {
    if (!keycloak?.token) return
    setWorkspacesLoading(true)
    setWorkspaceError('')

    let list
    try {
      const result = await listMyTenants(keycloak.token)
      list = result.tenants || []
      setWorkspaces(list)
    } catch (error) {
      setWorkspaceError(error?.message || 'Failed to load workspaces')
      setWorkspacesLoading(false)
      return
    }

    try {
      if (list.length) {
        await activateWorkspace(list[0], { scroll: false, announce: false })
      }
    } catch (error) {
      setStatus({ text: `Couldn’t open ${list[0].name}. ${error.message}`, isError: true })
    } finally {
      setWorkspacesLoading(false)
    }
  }

  useEffect(() => {
    // Guard the initial load so React StrictMode does not rotate the key twice.
    if (bootRef.current) return
    bootRef.current = true
    loadWorkspaces()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [keycloak?.token])

  useEffect(() => {
    function onPointerDown(event) {
      if (!event.target.closest?.('.doc-actions')) setDocMenuId(null)
    }
    function onKeyDown(event) {
      if (event.key === 'Escape') setDocMenuId(null)
    }
    window.addEventListener('pointerdown', onPointerDown)
    window.addEventListener('keydown', onKeyDown)
    return () => {
      window.removeEventListener('pointerdown', onPointerDown)
      window.removeEventListener('keydown', onKeyDown)
    }
  }, [])

  useEffect(() => {
    if (!status.text) return undefined
    const timer = setTimeout(() => setStatus({ text: '', isError: false }), 6000)
    return () => clearTimeout(timer)
  }, [status.text])

  useEffect(() => {
    if (!navOpen) return undefined
    const trigger = document.activeElement
    document.body.style.overflow = 'hidden'
    sheetCloseRef.current?.focus()

    function onKeyDown(event) {
      if (event.key === 'Escape') setNavOpen(false)
    }
    document.addEventListener('keydown', onKeyDown)

    return () => {
      document.removeEventListener('keydown', onKeyDown)
      document.body.style.overflow = ''
      if (trigger instanceof HTMLElement) trigger.focus()
    }
  }, [navOpen])

  async function onSelectWorkspace(tenantId) {
    const workspace = workspaces.find((item) => item.tenant_id === tenantId)
    if (!workspace) {
      setTenant(null)
      setDetails(null)
      setName('')
      setEmail('')
      setToken('')
      setFile(null)
      setWebpageUrl('')
      return
    }
    setBusy(true)
    setStatus({ text: '', isError: false })
    try {
      await activateWorkspace(workspace)
    } catch (error) {
      setStatus({ text: error.message, isError: true })
    } finally {
      setBusy(false)
    }
  }

  async function onCreate(event) {
    event.preventDefault()
    setBusy(true)
    setStatus({ text: '', isError: false })
    try {
      const created = await createTenant({ name: name.trim(), email: email.trim() || null, telegram_token: token.trim() }, keycloak?.token)
      const shaped = { ...created, name: name.trim() }
      setTenant(shaped)
      await refreshTenant(shaped)
      if (keycloak?.token) {
        try {
          const result = await listMyTenants(keycloak.token)
          setWorkspaces(result.tenants || [])
        } catch {
          // The workspace is connected either way; the list refreshes on reload.
        }
      }
      setStatus({ text: `@${created.bot_username} is connected. Next: add knowledge.`, isError: false })
    } catch (error) {
      setStatus({ text: error.message, isError: true })
    } finally {
      setBusy(false)
    }
  }

  function onAddAnother() {
    setTenant(null)
    setDetails(null)
    setName('')
    setEmail('')
    setToken('')
    setFile(null)
    setWebpageUrl('')
    setStatus({ text: '', isError: false })
  }

  async function onReingest(doc) {
    if (!tenant) return
    setBusy(true)
    setDocMenuId(null)
    setStatus({ text: '', isError: false })
    try {
      const result = await reingestDoc(tenant.tenant_id, doc.id, tenant.api_key)
      await refreshTenant(tenant)
      setStatus({
        text: doc.source_type === 'webpage'
          ? `Re-scraped the page · ${result.chunks_ingested} chunks indexed.`
          : `Re-indexed ${result.filename} · ${result.chunks_ingested} chunks indexed.`,
        isError: false,
      })
    } catch (error) {
      setStatus({ text: error.message, isError: true })
    } finally {
      setBusy(false)
    }
  }

  function onReplaceClick(doc) {
    replaceDocIdRef.current = doc.id
    setDocMenuId(null)
    replaceFileRef.current?.click()
  }

  async function onReplaceFile(event) {
    const nextFile = event.target.files?.[0]
    const documentId = replaceDocIdRef.current
    event.target.value = ''
    if (!nextFile || !tenant || !documentId) return
    setBusy(true)
    setStatus({ text: '', isError: false })
    try {
      const result = await reingestDoc(tenant.tenant_id, documentId, tenant.api_key, nextFile)
      await refreshTenant(tenant)
      setStatus({ text: `Replaced ${result.filename} · ${result.chunks_ingested} chunks indexed.`, isError: false })
    } catch (error) {
      setStatus({ text: error.message, isError: true })
    } finally {
      setBusy(false)
    }
  }

  async function onDeleteDoc(doc) {
    if (!tenant) return
    if (!window.confirm(`Remove “${doc.filename}” from the knowledge base?`)) return
    setBusy(true)
    setDocMenuId(null)
    setStatus({ text: '', isError: false })
    try {
      await deleteDoc(tenant.tenant_id, doc.id, tenant.api_key)
      await refreshTenant(tenant)
      setStatus({ text: `Removed ${doc.filename} from the knowledge base.`, isError: false })
    } catch (error) {
      setStatus({ text: error.message, isError: true })
    } finally {
      setBusy(false)
    }
  }

  async function onUpload(event) {
    event.preventDefault()
    if (!file || !tenant) return
    setBusy(true)
    setStatus({ text: '', isError: false })
    try {
      const result = await uploadDoc(tenant.tenant_id, file, tenant.api_key)
      await refreshTenant(tenant)
      setStatus({ text: `Added ${result.filename} · ${result.chunks_ingested} chunks indexed.`, isError: false })
      setFile(null)
      if (fileRef.current) fileRef.current.value = ''
    } catch (error) {
      setStatus({ text: error.message, isError: true })
    } finally {
      setBusy(false)
    }
  }

  async function onAddWebpage(event) {
    event.preventDefault()
    if (!tenant || !webpageUrl.trim()) return
    setBusy(true)
    setStatus({ text: '', isError: false })
    try {
      const result = await addWebpage(tenant.tenant_id, tenant.api_key, webpageUrl.trim())
      await refreshTenant(tenant)
      setWebpageUrl('')
      setStatus({ text: `Added the page · ${result.chunks_ingested} chunks indexed.`, isError: false })
    } catch (error) {
      setStatus({ text: error.message, isError: true })
    } finally {
      setBusy(false)
    }
  }

  async function onRefresh() {
    if (!tenant) return
    setBusy(true)
    setStatus({ text: '', isError: false })
    try {
      const result = await refreshTenant()
      setStatus({ text: `Updated · ${result.bots.length} bot(s), ${result.documents.length} document(s).`, isError: false })
    } catch (error) {
      setStatus({ text: error.message, isError: true })
    } finally {
      setBusy(false)
    }
  }

  function closeSheet() {
    setNavOpen(false)
  }

  return (
    <div className="shell">
      <a className="skip-link" href="#main">Skip to content</a>

      <aside className="sidebar">
        <SidebarContent
          idPrefix="sidebar"
          username={username}
          workspaces={workspaces}
          tenant={tenant}
          loading={workspacesLoading}
          onSelectWorkspace={onSelectWorkspace}
          onLogout={() => keycloak?.logout()}
          onNavigate={() => {}}
        />
      </aside>

      <div className="main" id="main">
        <header className="topbar">
          <button
            ref={menuButtonRef}
            type="button"
            className="menu-button"
            aria-expanded={navOpen}
            aria-controls="mobile-nav"
            aria-label="Open menu"
            onClick={() => setNavOpen(true)}
          >
            <Icon name="menu" />
          </button>
          <a className="mobile-brand" href="#overview" aria-label="Relay Agents home">
            <span className="brand-mark small"><Icon name="relay" /></span>
            <span>relay<span className="brand-dot">.</span></span>
          </a>
          <div className="breadcrumb">
            <span>Workspace</span>
            <span aria-hidden="true">/</span>
            <strong>{tenant?.name || name || 'Overview'}</strong>
          </div>
        </header>

        <div className="page" id="overview">
          {workspaceError && (
            <div className="alert" role="alert">
              <div>
                <strong>Couldn’t load your workspaces.</strong>
                <span>{workspaceError}</span>
              </div>
              <button type="button" className="button secondary small" onClick={loadWorkspaces}>Try again</button>
            </div>
          )}

          <div className="page-head">
            <h1>{connected ? (details?.name || name || 'Your assistant') : 'Set up your Telegram assistant'}</h1>
            <p>
              {connected
                ? `@${tenant.bot_username} is connected. Add knowledge so it can answer real questions.`
                : 'Two steps: connect your Telegram bot, then add the knowledge it should answer from.'}
            </p>
          </div>

          <div className="progress" aria-label={`${doneSteps} of 2 setup steps complete`}>
            <span className="progress-text"><strong>{doneSteps} of 2</strong> steps complete</span>
            <span className="track" aria-hidden="true"><i style={{ width: `${doneSteps * 50}%` }} /></span>
            <span className="progress-next">{doneSteps === 2 ? 'All set' : `Next: ${nextStep}`}</span>
          </div>

          <div className="stack">
            <section className="card step-card" id="step-1" aria-labelledby="step-1-title">
              <div className="step-head">
                <span className={`step-index${connected ? ' done' : ''}`} aria-hidden="true">
                  {connected ? <Icon name="check" /> : '1'}
                </span>
                <div className="step-title">
                  <h2 id="step-1-title">Connect your Telegram bot</h2>
                  <p>Relay answers the messages sent to your bot. Paste the token BotFather gives you.</p>
                </div>
                <span className={`step-tag${connected ? ' done' : ' required'}`}>{connected ? 'Connected' : 'Required'}</span>
              </div>

              {connected ? (
                <div className="connected">
                  <span className="connected-icon" aria-hidden="true"><Icon name="check" /></span>
                  <span className="connected-copy">
                    <strong>@{tenant.bot_username}</strong>
                    <span>{details?.name || name || 'This bot'} is linked to Relay.</span>
                  </span>
                  <span className="connected-actions">
                    <button type="button" className="button secondary small" onClick={onRefresh} disabled={busy}>
                      {busy ? 'Refreshing…' : 'Refresh status'}
                    </button>
                    <button type="button" className="button ghost small" onClick={onAddAnother}>
                      Connect another bot
                    </button>
                  </span>
                </div>
              ) : (
                <form className="form" onSubmit={onCreate}>
                  <div className="field">
                    <label htmlFor="business-name">Business name</label>
                    <input
                      id="business-name"
                      className="input"
                      value={name}
                      onChange={(event) => setName(event.target.value)}
                      placeholder="Your business name"
                      required
                    />
                  </div>
                  <div className="field">
                    <label htmlFor="email">Email <span className="optional">optional</span></label>
                    <input
                      id="email"
                      type="email"
                      className="input"
                      value={email}
                      onChange={(event) => setEmail(event.target.value)}
                      placeholder="you@yourbusiness.com"
                    />
                  </div>
                  <div className="field full">
                    <label htmlFor="bot-token">Bot token</label>
                    <input
                      id="bot-token"
                      className="input"
                      value={token}
                      onChange={(event) => setToken(event.target.value)}
                      placeholder="123456789:ABC…"
                      required
                      autoComplete="off"
                    />
                    <details className="inline-help">
                      <summary>Where do I find the token?</summary>
                      <div className="help-body">
                        <ol>
                          <li>Open <a href="https://t.me/BotFather" target="_blank" rel="noreferrer">@BotFather in Telegram</a>.</li>
                          <li>Send <code>/newbot</code> and follow the prompts.</li>
                          <li>Copy the token it gives you and paste it above.</li>
                        </ol>
                      </div>
                    </details>
                  </div>
                  <button className="button primary" type="submit" disabled={busy}>
                    {busy ? 'Connecting…' : 'Connect bot'}
                  </button>
                </form>
              )}
            </section>

            <section className="card step-card" id="knowledge" aria-labelledby="step-2-title">
              <div className="step-head">
                <span className={`step-index${documents.length ? ' done' : ''}`} aria-hidden="true">
                  {documents.length ? <Icon name="check" /> : '2'}
                </span>
                <div className="step-title">
                  <h2 id="step-2-title">Add what your assistant should know</h2>
                  <p>Upload FAQs or policies, or point Relay at a page on your site.</p>
                </div>
                <span className={`step-tag${!connected ? '' : documents.length ? ' done' : ' next'}`}>
                  {!connected ? 'Locked' : documents.length ? 'Added' : 'Next'}
                </span>
              </div>

              {connected ? (
                <>
                  <form className="upload-form" onSubmit={onUpload}>
                    <input
                      ref={fileRef}
                      className="file-input"
                      type="file"
                      accept=".txt,.md,.markdown,.pdf"
                      onChange={(event) => setFile(event.target.files[0] || null)}
                      disabled={busy}
                    />
                    <button
                      type="button"
                      className="dropzone"
                      onClick={() => fileRef.current?.click()}
                      onDragOver={(event) => event.preventDefault()}
                      onDrop={(event) => {
                        event.preventDefault()
                        if (event.dataTransfer.files[0]) setFile(event.dataTransfer.files[0])
                      }}
                      disabled={busy}
                    >
                      <span className="drop-icon" aria-hidden="true"><Icon name="upload" /></span>
                      <strong>{file ? file.name : 'Choose a file'}</strong>
                      <span>{file ? 'Ready to add to your knowledge base' : 'or drag and drop it here'}</span>
                    </button>
                    <div className="upload-actions">
                      <span className="formats">PDF, TXT or Markdown · 5 MB max</span>
                      <button className="button primary small" type="submit" disabled={!file || busy}>
                        {busy ? 'Adding…' : 'Add to knowledge base'}
                      </button>
                    </div>
                  </form>

                  <div className="divider"><span>or add a webpage</span></div>

                  <form className="url-form" onSubmit={onAddWebpage}>
                    <label className="sr-only" htmlFor="webpage-url">Webpage URL</label>
                    <input
                      id="webpage-url"
                      className="input"
                      type="url"
                      value={webpageUrl}
                      onChange={(event) => setWebpageUrl(event.target.value)}
                      placeholder="https://yourbusiness.com/faq"
                      disabled={busy}
                      required
                    />
                    <button className="button secondary" type="submit" disabled={!webpageUrl.trim() || busy}>
                      {busy ? 'Adding…' : 'Add page'}
                    </button>
                  </form>
                  <p className="field-note">Public pages only. Pages that need JavaScript may not import correctly.</p>
                </>
              ) : (
                <p className="locked-note">
                  <span aria-hidden="true"><Icon name="lock" /></span>
                  Available after your bot is connected. <a href="#step-1">Go to step 1</a>
                </p>
              )}
            </section>

            {documents.length > 0 && (
              <section className="card library" aria-labelledby="library-title">
                <div className="library-head">
                  <h2 id="library-title">Knowledge base <span className="count">{documents.length}</span></h2>
                  <button type="button" className="button secondary small" onClick={onRefresh} disabled={busy}>
                    <Icon name="refresh" />{busy ? 'Refreshing…' : 'Refresh'}
                  </button>
                </div>
                <div className="doc-list" role="list">
                  {documents.map((doc) => (
                    <div className="doc-row" role="listitem" key={doc.id}>
                      <span className="doc-type" aria-hidden="true">
                        {doc.source_type === 'webpage' ? 'WEB' : doc.filename.toLowerCase().endsWith('.pdf') ? 'PDF' : 'TXT'}
                      </span>
                      <span className="doc-name">
                        <strong>{doc.filename}</strong>
                        <small>{doc.source_url || `${doc.chunks_count} chunks`}</small>
                      </span>
                      <span className={`doc-status${doc.status === 'ingested' || doc.status === 'ready' ? ' ready' : ''}`}>
                        <i aria-hidden="true" />{doc.status}
                      </span>
                      <div className="doc-actions">
                        <button
                          type="button"
                          className="row-more"
                          aria-label={`More options for ${doc.filename}`}
                          aria-haspopup="menu"
                          aria-expanded={docMenuId === doc.id}
                          disabled={busy}
                          onClick={() => setDocMenuId((current) => (current === doc.id ? null : doc.id))}
                        >
                          ···
                        </button>
                        {docMenuId === doc.id && (
                          <div className="doc-menu" role="menu">
                            <button type="button" role="menuitem" onClick={() => onReingest(doc)} disabled={busy}>
                              {doc.source_type === 'webpage' ? 'Re-scrape page' : 'Re-index document'}
                            </button>
                            {doc.source_type !== 'webpage' && (
                              <button type="button" role="menuitem" onClick={() => onReplaceClick(doc)} disabled={busy}>
                                Replace file
                              </button>
                            )}
                            <button type="button" role="menuitem" className="danger" onClick={() => onDeleteDoc(doc)} disabled={busy}>
                              Remove
                            </button>
                          </div>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {connected && documents.length > 0 && tenant.bot_username && (
              <section className="ready-panel" aria-labelledby="ready-title">
                <div>
                  <h2 id="ready-title">Ready to test</h2>
                  <p>Your assistant answers from {documents.length} {documents.length === 1 ? 'source' : 'sources'}. Open it in Telegram and ask a real question.</p>
                </div>
                <a className="button primary" href={`https://t.me/${tenant.bot_username}`} target="_blank" rel="noreferrer">
                  Open @{tenant.bot_username}<Icon name="external" />
                </a>
              </section>
            )}
          </div>

          {status.text && (
            <div className={`toast${status.isError ? ' toast-error' : ''}`} role="status" aria-live="polite">
              <span aria-hidden="true">{status.isError ? '!' : <Icon name="check" />}</span>
              {status.text}
              <button type="button" onClick={() => setStatus({ text: '', isError: false })} aria-label="Dismiss">×</button>
            </div>
          )}
        </div>
      </div>

      <input ref={replaceFileRef} className="file-input" type="file" accept=".txt,.md,.markdown,.pdf" onChange={onReplaceFile} />

      {navOpen && (
        <div className="sheet-backdrop" onClick={closeSheet}>
          <div
            className="sheet"
            id="mobile-nav"
            role="dialog"
            aria-modal="true"
            aria-label="Navigation"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="sheet-head">
              <span className="sheet-title">Menu</span>
              <button ref={sheetCloseRef} type="button" className="icon-button" aria-label="Close menu" onClick={closeSheet}>
                <Icon name="close" />
              </button>
            </div>
            <SidebarContent
              idPrefix="sheet"
              username={username}
              workspaces={workspaces}
              tenant={tenant}
              loading={workspacesLoading}
              onSelectWorkspace={onSelectWorkspace}
              onLogout={() => keycloak?.logout()}
              onNavigate={closeSheet}
            />
          </div>
        </div>
      )}
    </div>
  )
}
