import { useEffect, useRef, useState } from 'react'
import { addWebpage, beginGmailConnection, createTenant, deleteDoc, disconnectGmail, getGmail, getTenant, listMyTenants, reingestDoc, rotateApiKey, updateGmailSettings, uploadDoc } from './api'

function Icon({ name }) {
  const common = { width: 18, height: 18, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true }
  if (name === 'spark') return <svg {...common}><path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3Z"/><path d="m19 16 .8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8L19 16Z"/></svg>
  if (name === 'upload') return <svg {...common}><path d="M12 16V4m0 0L7.5 8.5M12 4l4.5 4.5"/><path d="M5 14v4a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-4"/></svg>
  if (name === 'refresh') return <svg {...common}><path d="M20 7v5h-5M4 17v-5h5"/><path d="M5.5 9A7 7 0 0 1 18 6l2 2M4 16l2 2a7 7 0 0 0 12.5-3"/></svg>
  if (name === 'check') return <svg {...common}><path d="m5 12 4 4L19 6"/></svg>
  return <svg {...common}><path d="M12 3v18M3 12h18"/></svg>
}

export default function App({ keycloak }) {
  const username = keycloak?.tokenParsed?.preferred_username || keycloak?.tokenParsed?.name || 'User'
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [token, setToken] = useState('')
  const [tenant, setTenant] = useState(null)
  const [workspaces, setWorkspaces] = useState([])
  const [workspaceError, setWorkspaceError] = useState('')
  const [details, setDetails] = useState(null)
  const [gmail, setGmail] = useState({ connected: false, events: [] })
  const [file, setFile] = useState(null)
  const [webpageUrl, setWebpageUrl] = useState('')
  const [status, setStatus] = useState({ text: '', isError: false })
  const [busy, setBusy] = useState(false)
  const [showBotHelp, setShowBotHelp] = useState(false)
  const [docMenuId, setDocMenuId] = useState(null)
  const fileRef = useRef(null)
  const replaceFileRef = useRef(null)
  const replaceDocIdRef = useRef(null)

  async function refreshTenant(targetTenant = tenant) {
    if (!targetTenant) return
    const info = await getTenant(targetTenant.tenant_id, targetTenant.api_key)
    setDetails(info)
    if (info?.name) setName(info.name)
    return info
  }

  async function openWorkspace(workspace, { scroll = true, announce = true } = {}) {
    const r = await rotateApiKey(workspace.tenant_id, keycloak.token)
    const shaped = {
      tenant_id: workspace.tenant_id,
      api_key: r.api_key,
      bot_username: workspace.bots?.[0]?.username,
      name: workspace.name,
    }
    setTenant(shaped)
    setName(workspace.name || '')
    setDocMenuId(null)
    localStorage.setItem('relay_tenant', JSON.stringify(shaped))
    await refreshTenant(shaped)
    if (announce) {
      setStatus({ text: `Editing ${workspace.name}. Update knowledge, email, or refresh sources below.`, isError: false })
    }
    if (scroll) {
      requestAnimationFrame(() => document.getElementById('knowledge')?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
    }
    return shaped
  }

  useEffect(() => {
    if (!keycloak?.token) return
    listMyTenants(keycloak.token).then(async (res) => {
      const list = res.tenants || []
      setWorkspaces(list)
      setWorkspaceError('')
      if (!list.length) return
      try {
        const first = list[0]
        const r = await rotateApiKey(first.tenant_id, keycloak.token)
        const shaped = { tenant_id: first.tenant_id, api_key: r.api_key, bot_username: first.bots?.[0]?.username, name: first.name }
        setTenant(shaped)
        setName(first.name || '')
        await refreshTenant(shaped)
        return
        await openWorkspace(list[0], { scroll: false, announce: false })
      } catch {}
    }).catch((e) => setWorkspaceError(e?.message || 'Failed to load workspaces'))
  }, [keycloak?.token])

  useEffect(() => {
    function onPointerDown(event) {
      if (!event.target.closest?.('.doc-actions')) setDocMenuId(null)
    }
    window.addEventListener('pointerdown', onPointerDown)
    return () => window.removeEventListener('pointerdown', onPointerDown)
  }, [])

  useEffect(() => {
    function onGmailMessage(event) {
      if (event.origin !== window.location.origin) return
      if (event.data?.type === 'relay-gmail-connected') {
        refreshTenant()
        setStatus({ text: event.data.message || 'Gmail connected.', isError: false })
      } else if (event.data?.type === 'relay-gmail-error') {
        setStatus({ text: event.data.message || 'Gmail connection failed.', isError: true })
      }
    }
    window.addEventListener('message', onGmailMessage)
    return () => window.removeEventListener('message', onGmailMessage)
  }, [tenant])

  async function onCreate(e) {
    e.preventDefault()
    setBusy(true)
    setStatus({ text: '', isError: false })
    try {
      const t = await createTenant({ name: name.trim(), email: email.trim() || null, telegram_token: token.trim() }, keycloak?.token)
      const shaped = { ...t, name: name.trim() }
      setTenant(shaped)
      // no localStorage persistence
      await refreshTenant(shaped)
      if (keycloak?.token) {
        try {
          const res = await listMyTenants(keycloak.token)
          setWorkspaces(res.tenants || [])
        } catch {}
      }
      setStatus({ text: `@${t.bot_username} is connected and ready for setup.`, isError: false })
    } catch (err) {
      setStatus({ text: err.message, isError: true })
    } finally { setBusy(false) }
  }

  async function onOpenWorkspace(workspace) {
    setBusy(true)
    setStatus({ text: '', isError: false })
    try {
      await openWorkspace(workspace)
    } catch (err) {
      setStatus({ text: err.message, isError: true })
    } finally { setBusy(false) }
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
          ? `Re-scraped webpage · ${result.chunks_ingested} content chunks indexed.`
          : `Re-indexed ${result.filename} · ${result.chunks_ingested} content chunks indexed.`,
        isError: false,
      })
    } catch (err) {
      setStatus({ text: err.message, isError: true })
    } finally { setBusy(false) }
  }

  function onReplaceClick(doc) {
    replaceDocIdRef.current = doc.id
    setDocMenuId(null)
    replaceFileRef.current?.click()
  }

  async function onReplaceFile(e) {
    const file = e.target.files?.[0]
    const documentId = replaceDocIdRef.current
    e.target.value = ''
    if (!file || !tenant || !documentId) return
    setBusy(true)
    setStatus({ text: '', isError: false })
    try {
      const result = await reingestDoc(tenant.tenant_id, documentId, tenant.api_key, file)
      await refreshTenant(tenant)
      setStatus({ text: `Replaced ${result.filename} · ${result.chunks_ingested} content chunks indexed.`, isError: false })
    } catch (err) {
      setStatus({ text: err.message, isError: true })
    } finally { setBusy(false) }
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
    } catch (err) {
      setStatus({ text: err.message, isError: true })
    } finally { setBusy(false) }
  }

  async function onUpload(e) {
    e.preventDefault()
    if (!file || !tenant) return
    setBusy(true)
    setStatus({ text: '', isError: false })
    try {
      const result = await uploadDoc(tenant.tenant_id, file, tenant.api_key)
      await refreshTenant(tenant)
      setStatus({ text: `Added ${result.filename} · ${result.chunks_ingested} content chunks indexed.`, isError: false })
      setFile(null)
      if (fileRef.current) fileRef.current.value = ''
    } catch (err) { setStatus({ text: err.message, isError: true }) }
    finally { setBusy(false) }
  }

  async function onAddWebpage(e) {
    e.preventDefault()
    if (!tenant || !webpageUrl.trim()) return
    setBusy(true)
    setStatus({ text: '', isError: false })
    try {
      const result = await addWebpage(tenant.tenant_id, tenant.api_key, webpageUrl.trim())
      await refreshTenant(tenant)
      setWebpageUrl('')
      setStatus({ text: `Added webpage · ${result.chunks_ingested} content chunks indexed.`, isError: false })
    } catch (err) { setStatus({ text: err.message, isError: true }) }
    finally { setBusy(false) }
  }

  async function onRefresh() {
    setBusy(true)
    setStatus({ text: '', isError: false })
    try {
      const result = await refreshTenant()
      setStatus({ text: `Status updated · ${result.bots.length} bot(s), ${result.documents.length} document(s).`, isError: false })
    } catch (err) { setStatus({ text: err.message, isError: true }) }
    finally { setBusy(false) }
  }

  async function onConnectGmail() {
    if (!tenant) return
    const popup = window.open('about:blank', 'relay-gmail-connect', 'width=560,height=680')
    setBusy(true)
    try {
      const result = await beginGmailConnection(tenant.tenant_id, tenant.api_key)
      if (!popup) throw new Error('Allow pop-ups to connect Gmail.')
      popup.location.href = result.authorization_url
    } catch (err) {
      popup?.close()
      setStatus({ text: err.message, isError: true })
    } finally { setBusy(false) }
  }

  async function onGmailModeChange(mode) {
    if (!tenant) return
    if (mode === 'auto' && !window.confirm('Relay will automatically email replies to new customer messages. Continue?')) return
    setBusy(true)
    try {
      const result = await updateGmailSettings(tenant.tenant_id, tenant.api_key, mode)
      setGmail(current => ({ ...current, reply_mode: result.reply_mode }))
      setStatus({ text: mode === 'auto' ? 'Automatic email replies are enabled.' : mode === 'draft' ? 'New replies will be saved as drafts.' : 'Email monitoring is enabled.', isError: false })
    } catch (err) { setStatus({ text: err.message, isError: true }) }
    finally { setBusy(false) }
  }

  async function onDisconnectGmail() {
    if (!tenant) return
    setBusy(true)
    try {
      await disconnectGmail(tenant.tenant_id, tenant.api_key)
      setGmail({ connected: false, events: [] })
      setStatus({ text: 'Gmail disconnected.', isError: false })
    } catch (err) { setStatus({ text: err.message, isError: true }) }
    finally { setBusy(false) }
  }

  const documents = details?.documents || []
  const connected = Boolean(tenant)

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#top" aria-label="Relay home"><span className="brand-mark"><Icon name="spark" /></span><span>relay<span className="brand-dot">.</span></span></a>
        <div className="workspace-label">WORKSPACE</div>
        <select className="workspace-switch" value={tenant?.tenant_id || ''} onChange={async (e) => {
          const w = workspaces.find(x => x.tenant_id === e.target.value)
          if (!w) { setTenant(null); setName(''); return }
          try {
            const r = await rotateApiKey(w.tenant_id, keycloak.token)
            const shaped = { tenant_id: w.tenant_id, api_key: r.api_key, bot_username: w.bots?.[0]?.username, name: w.name }
            setTenant(shaped); setName(w.name || '')
            await refreshTenant(shaped)
          } catch (err) { setStatus({ text: err.message, isError: true }) }
        }} style={{ width: '100%', padding: '8px 12px', borderRadius: 9, border: '1px solid #e4e8e1', background: '#fff', color: '#292e28', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>
          <option value="">+ New workspace</option>
          {workspaces.map(w => <option key={w.tenant_id} value={w.tenant_id}>{w.name} {w.bots?.[0]?.username ? `(@${w.bots[0].username})` : ''}</option>)}
        </select>
        <nav className="side-nav" aria-label="Main navigation"><a className="nav-item active" href="#overview"><span className="nav-icon">◫</span>Overview</a><a className="nav-item" href="#knowledge"><span className="nav-icon">▤</span>Knowledge base</a><a className="nav-item" href="#email"><span className="nav-icon">✉</span>Email support</a></nav>
        <div className="sidebar-bottom"><div className="help-card"><span className="help-icon">?</span><strong>Need a hand?</strong><p>Get your Telegram bot up and running.</p><a href="https://core.telegram.org/bots#botfather" target="_blank" rel="noreferrer">Read the setup guide <span>↗</span></a></div><div className="profile"><div className="profile-avatar">{username.slice(0,1).toUpperCase()}</div><div><strong>{username}</strong><small>Signed in</small></div><button className="text-button" onClick={() => keycloak?.logout()} style={{marginLeft:'auto'}}>Log out</button></div></div>
      </aside>

      <main className="main-content" id="top">
        <header className="topbar"><div className="breadcrumb">Workspace <span>/</span> <strong>Overview</strong></div><div className="topbar-right"><span className="status-pill"><i /> All systems operational</span><button className="icon-button" aria-label="Help">?</button><div className="top-avatar">R</div></div></header>
        <div className="page-wrap" id="overview">
          <div className="page-heading"><div><div className="eyebrow">YOUR SUPPORT WORKSPACE</div><h1>Good support starts here.</h1><p>Connect your Telegram bot and give it the knowledge to help your customers.</p></div><div className="heading-date"><span className="live-dot" /> SETUP IN PROGRESS</div></div>

          <section className="hero-card"><div className="hero-copy"><div className="hero-kicker"><Icon name="spark" /> YOUR AI SUPPORT ASSISTANT</div><h2>Answers that feel<br />like <em>your business.</em></h2><p>Bring your FAQs and business docs together. Relay turns them into helpful, on-brand answers on Telegram.</p><div className="hero-meta"><span><Icon name="check" /> Always on</span><span><Icon name="check" /> Grounded in your content</span></div></div><div className="hero-art" aria-hidden="true"><div className="orbit orbit-one"/><div className="orbit orbit-two"/><div className="chat-bubble bubble-user">Where can I find your opening hours?</div><div className="chat-bubble bubble-bot"><span className="mini-mark"><Icon name="spark" /></span><span>We’re open Monday to Saturday, 9am–6pm. Hope to see you soon!</span></div><div className="art-spark">✳</div></div></section>

          <div className="section-title"><div><div className="eyebrow">GET STARTED</div><h2>Make it yours</h2></div><span className="progress-label"><span>{connected ? '1' : '0'}</span> of 2 steps complete</span></div>
          <div className="setup-grid">
            <section className={`setup-card ${connected ? 'completed' : ''}`}>
              <div className="step-top"><span className="step-number">{connected ? <Icon name="check" /> : '01'}</span><span className={`step-status ${connected ? 'done' : ''}`}>{connected ? 'CONNECTED' : 'REQUIRED'}</span></div>
              <h3>Connect your Telegram bot</h3><p className="card-description">Paste the token from BotFather to link your support assistant.</p>
              {!connected ? <form className="connect-form" onSubmit={onCreate}><label>Business name<input value={name} onChange={e => setName(e.target.value)} placeholder="e.g. Good Ground Coffee" required /></label><label>Email <span className="optional">OPTIONAL</span><input type="email" value={email} onChange={e => setEmail(e.target.value)} placeholder="you@yourbusiness.com" /></label><label className="token-label">Telegram bot token <button type="button" className="info-button" aria-label="How to create a Telegram bot" aria-expanded={showBotHelp} onClick={() => setShowBotHelp(!showBotHelp)}>i</button>{showBotHelp && <span className="bot-help"><strong>Create a bot in Telegram</strong><span>1. Open <a href="https://t.me/BotFather" target="_blank" rel="noreferrer">@BotFather</a>.</span><span>2. Send <code>/newbot</code> and follow the prompts.</span><span>3. Copy the token it gives you and paste it here.</span></span>}<input value={token} onChange={e => setToken(e.target.value)} placeholder="123456789:ABC…" required autoComplete="off" /></label><button className="primary-button" disabled={busy}>{busy ? 'Connecting…' : 'Connect Telegram bot'}<span>→</span></button></form> : <div className="connected-panel"><div className="connected-icon"><Icon name="check" /></div><div><strong>{tenant?.name || name || 'Your business'} is connected</strong><p>@{tenant.bot_username}</p></div><button className="text-button" onClick={onRefresh} disabled={busy}><Icon name="refresh" /> Refresh</button><button className="text-button" onClick={() => { setTenant(null); setName(''); setEmail(''); setToken('') }}>Add another bot</button></div>}
            </section>

            <section className={`setup-card ${!connected ? 'locked' : ''}`} id="knowledge">
              <div className="step-top"><span className="step-number">{documents.length ? <Icon name="check" /> : '02'}</span><span className={`step-status ${documents.length ? 'done' : ''}`}>{documents.length ? 'IN PROGRESS' : connected ? 'NEXT UP' : 'LOCKED'}</span></div>
              <h3>Teach it your business</h3><p className="card-description">Add FAQs, policies, or product information your customers ask about.</p>
              <form className="upload-form" onSubmit={onUpload}>
                <input ref={fileRef} className="file-input" type="file" accept=".txt,.md,.markdown,.pdf" onChange={e => setFile(e.target.files[0] || null)} disabled={!connected || busy} />
                <button type="button" className="dropzone" onClick={() => fileRef.current?.click()} onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]) }} disabled={!connected || busy}><span className="upload-icon"><Icon name="upload" /></span><strong>{file ? file.name : 'Choose a file to upload'}</strong><span>{file ? 'Ready to add to your knowledge base' : 'or drag and drop it here'}</span></button>
                <div className="upload-foot"><span>PDF, TXT or Markdown</span><button className="secondary-button" type="submit" disabled={!connected || !file || busy}>{busy ? 'Adding…' : 'Add to knowledge base'}<span>→</span></button></div>
              </form>
              <div className="source-divider"><span>OR ADD A WEBPAGE</span></div>
              <form className="webpage-form" onSubmit={onAddWebpage}><input type="url" value={webpageUrl} onChange={e => setWebpageUrl(e.target.value)} placeholder="https://yourbusiness.com/faq" aria-label="Webpage URL" disabled={!connected || busy} required /><button type="submit" disabled={!connected || !webpageUrl.trim() || busy}>{busy ? 'Adding…' : 'Add URL'}<span>→</span></button></form>
              <p className="webpage-hint">Public pages up to 5 MB · JavaScript-only pages may not scrape correctly</p>
            </section>
          </div>

          <section className="library-card"><div className="library-heading"><div><div className="eyebrow">YOUR CONTENT</div><h3>Knowledge base <span className="count">{documents.length}</span></h3></div><button className="quiet-button" onClick={onRefresh} disabled={!connected || busy}><Icon name="refresh" /> Refresh</button></div>
            {documents.length ? <div className="document-list">{documents.map(doc => (
              <div className="document-row" key={doc.id}>
                <div className={`file-type ${doc.source_type === 'webpage' ? 'web-type' : ''}`}>{doc.source_type === 'webpage' ? 'WEB' : doc.filename.toLowerCase().endsWith('.pdf') ? 'PDF' : 'TXT'}</div>
                <div className="document-name">
                  <strong>{doc.filename}</strong>
                  <small>{doc.source_url || `${doc.chunks_count} content chunks`}</small>
                </div>
                <span className={`doc-state ${doc.status === 'ingested' || doc.status === 'ready' ? 'ready' : ''}`}><i />{doc.status}</span>
                <div className="doc-actions">
                  <button
                    className="row-more"
                    aria-label={`More options for ${doc.filename}`}
                    aria-expanded={docMenuId === doc.id}
                    disabled={!connected || busy}
                    onClick={() => setDocMenuId(current => current === doc.id ? null : doc.id)}
                  >···</button>
                  {docMenuId === doc.id && (
                    <div className="doc-menu" role="menu">
                      <button type="button" role="menuitem" onClick={() => onReingest(doc)} disabled={busy}>
                        {doc.source_type === 'webpage' ? 'Re-scrape webpage' : 'Re-ingest document'}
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
            ))}</div> : <div className="empty-library"><div className="empty-icon"><Icon name="upload" /></div><div><strong>Your knowledge base is waiting</strong><p>Upload a document or add a webpage and Relay can start answering questions with it.</p></div><span className="empty-arrow">↗</span></div>}
          </section>
          {status.text && <div className={`toast ${status.isError ? 'toast-error' : ''}`} role="status"><span>{status.isError ? '!' : <Icon name="check" />}</span>{status.text}<button onClick={() => setStatus({ text: '', isError: false })} aria-label="Dismiss">×</button></div>}
          <footer className="page-footer"><span>Built for better conversations.</span><span>Need help? <a href="https://core.telegram.org/bots#botfather" target="_blank" rel="noreferrer">Visit the setup guide ↗</a></span></footer>
        </div>
      </main>
    </div>
  )
}
