import { useEffect, useState } from 'react'
import {
  api,
  type Customer,
  type Insights,
  type MenuItem,
  type Order,
  type OutboxMessage,
  type RewardCode,
  type Settings,
  type Stats,
} from '../api'

type Tab = 'stats' | 'menu' | 'customers' | 'codes' | 'orders' | 'outbox' | 'qr' | 'insights' | 'settings' | 'printqr'

const ORDER_STEPS = ['new', 'preparing', 'ready', 'served']

function displayStatus(status: string) {
  return status === 'placed' ? 'new' : status
}

export default function Admin() {
  const [token, setToken] = useState<string | null>(sessionStorage.getItem('adminToken'))
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [tab, setTab] = useState<Tab>('stats')
  const [stats, setStats] = useState<Stats | null>(null)
  const [menu, setMenu] = useState<MenuItem[]>([])
  const [customers, setCustomers] = useState<Customer[]>([])
  const [codes, setCodes] = useState<RewardCode[]>([])
  const [orders, setOrders] = useState<Order[]>([])
  const [outbox, setOutbox] = useState<OutboxMessage[]>([])
  const [insights, setInsights] = useState<Insights | null>(null)
  const [settings, setSettings] = useState<Settings | null>(null)
  const [printCount, setPrintCount] = useState('20')
  const [photoFiles, setPhotoFiles] = useState<Record<number, File | null>>({})
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [qrTable, setQrTable] = useState('12')
  const [qrUrl, setQrUrl] = useState('')
  const [newItem, setNewItem] = useState({
    name: '',
    description: '',
    price: '',
    category: 'main',
    tags: '',
    ingredients: '',
  })

  function auth() {
    return token || ''
  }

  async function loadAll() {
    if (!token) return
    try {
      const [s, m, c, cd, o, ob, ins, st] = await Promise.all([
        api.adminStats(token),
        api.adminMenu(token),
        api.adminCustomers(token),
        api.adminCodes(token),
        api.adminOrders(token),
        api.adminOutbox(token),
        api.adminInsights(token),
        api.adminSettings(token),
      ])
      setStats(s)
      setMenu(m)
      setCustomers(c)
      setCodes(cd)
      setOrders(o)
      setOutbox(ob)
      setInsights(ins)
      setSettings(st)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load admin data')
    }
  }

  useEffect(() => {
    loadAll()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token])

  async function login(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    try {
      const res = await api.adminLogin(username, password)
      setToken(res.token)
      sessionStorage.setItem('adminToken', res.token)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed')
    }
  }

  async function runDue() {
    setBusy(true)
    setNotice('')
    try {
      const res = await api.runDue(auth())
      setNotice(
        res.processed === 0
          ? 'No messages were due right now.'
          : `${res.processed} message${res.processed > 1 ? 's' : ''} created in the outbox.`,
      )
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Run failed')
    } finally {
      setBusy(false)
    }
  }

  async function deleteItem(id: number) {
    if (!window.confirm('Delete this dish from the menu?')) return
    await api.adminDeleteMenu(auth(), id)
    await loadAll()
  }

  async function createItem(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    try {
      await api.adminCreateMenu(auth(), {
        name: newItem.name,
        description: newItem.description,
        price: parseFloat(newItem.price),
        category: newItem.category,
        tags: newItem.tags.split(',').map((t) => t.trim()).filter(Boolean),
        ingredients: newItem.ingredients.split(',').map((t) => t.trim()).filter(Boolean),
      })
      setNewItem({ name: '', description: '', price: '', category: 'main', tags: '', ingredients: '' })
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not add the dish')
    }
  }

  async function advanceOrder(id: number) {
    setBusy(true)
    setError('')
    try {
      await api.adminAdvanceOrder(auth(), id)
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not advance the order')
    } finally {
      setBusy(false)
    }
  }

  async function sendWinBack(customerId: number) {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await api.adminWinBack(auth(), customerId)
      setNotice('Win-back message queued in the outbox.')
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not send the win-back')
    } finally {
      setBusy(false)
    }
  }

  async function saveSettings(e: React.FormEvent) {
    e.preventDefault()
    if (!settings) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const saved = await api.adminUpdateSettings(auth(), {
        messaging_channel: settings.messaging_channel,
        birthday_template: settings.birthday_template,
        reminder_template: settings.reminder_template,
        review_link: settings.review_link,
        offer_text: settings.offer_text,
      })
      setSettings(saved)
      setNotice('Settings saved. New messages will use these templates and channel.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save settings')
    } finally {
      setBusy(false)
    }
  }

  async function exportCsv() {
    setError('')
    try {
      const blob = await api.adminExportCustomers(auth())
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'customers.csv'
      a.click()
      URL.revokeObjectURL(url)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed')
    }
  }

  async function uploadPhoto(id: number) {
    const file = photoFiles[id]
    if (!file) return
    setBusy(true)
    setError('')
    try {
      await api.adminUploadDishPhoto(auth(), id, file)
      setPhotoFiles((p) => ({ ...p, [id]: null }))
      await loadAll()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Photo upload failed')
    } finally {
      setBusy(false)
    }
  }

  function showQr() {
    setQrUrl(`/api/admin/restaurants/bella-casa/qr?table=${encodeURIComponent(qrTable)}`)
  }

  if (!token) {
    return (
      <div className="container narrow">
        <div className="card">
          <h1>Admin login</h1>
          <p>Sign in to manage the menu, customers, rewards and automation.</p>
          <form onSubmit={login}>
            <label>
              Username
              <input value={username} onChange={(e) => setUsername(e.target.value)} required />
            </label>
            <label>
              Password
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </label>
            {error && <p className="error">{error}</p>}
            <div style={{ marginTop: 20 }}>
              <button type="submit" style={{ width: '100%' }}>
                Log in
              </button>
            </div>
          </form>
          <p className="small" style={{ marginTop: 16 }}>
            Demo account: admin / admin123 (change it in backend/.env).
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="container">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h1>Bella Casa admin</h1>
        <button
          className="ghost"
          onClick={() => {
            sessionStorage.removeItem('adminToken')
            setToken(null)
          }}
        >
          Log out
        </button>
      </div>

      <div className="tabs">
        {(
          [
            ['stats', 'Dashboard'],
            ['menu', 'Menu'],
            ['customers', 'Customers'],
            ['codes', 'Reward codes'],
            ['orders', 'Orders'],
            ['outbox', 'Automation log'],
            ['qr', 'Table QR codes'],
            ['insights', 'Insights'],
            ['settings', 'Settings'],
            ['printqr', 'Print QR cards'],
          ] as [Tab, string][]
        ).map(([key, label]) => (
          <button key={key} className={tab === key ? 'active' : ''} onClick={() => setTab(key)}>
            {label}
          </button>
        ))}
      </div>

      {error && <p className="error">{error}</p>}
      {notice && <p className="success">{notice}</p>}

      {tab === 'stats' && stats && (
        <div style={{ marginTop: 20 }}>
          <div className="stat-grid">
            <div className="stat"><b>{stats.total_customers}</b><span>Total customers</span></div>
            <div className="stat"><b>{stats.codes_issued}</b><span>Codes issued</span></div>
            <div className="stat"><b>{stats.codes_redeemed}</b><span>Codes redeemed</span></div>
            <div className="stat"><b>{stats.total_orders}</b><span>Orders</span></div>
            <div className="stat"><b>${stats.total_revenue.toFixed(2)}</b><span>Revenue</span></div>
            <div className="stat"><b>{stats.repeat_visits}</b><span>Repeat visits</span></div>
            <div className="stat"><b>{stats.referrals}</b><span>Referrals</span></div>
            <div className="stat">
              <b>{stats.avg_rating ? `${stats.avg_rating} / 5` : '-'}</b>
              <span>Average rating</span>
            </div>
            <div className="stat">
              <b>{Math.round(stats.repeat_visit_rate * 100)}%</b>
              <span>Repeat-visit rate</span>
            </div>
            <div className="stat">
              <b>{Math.round(stats.redemption_rate * 100)}%</b>
              <span>Reward redemption rate</span>
            </div>
          </div>
          <div className="card">
            <h2>Retention automation</h2>
            <p>
              The scheduler checks every 30 minutes. Birthday texts go out 7 days
              before a birthday, and reward reminders go out 7 days after a code
              is issued if it is still unredeemed. Messages are simulated in this
              demo build and appear in the outbox log.
            </p>
            <button onClick={runDue} disabled={busy}>
              {busy ? 'Running...' : 'Run due messages now'}
            </button>
          </div>
        </div>
      )}

      {tab === 'menu' && (
        <div className="card">
          <h2>Menu</h2>
          <table>
            <thead>
              <tr><th>Photo</th><th>Dish</th><th>Category</th><th>Tags</th><th>Price</th><th></th></tr>
            </thead>
            <tbody>
              {menu.map((m) => (
                <tr key={m.id}>
                  <td>
                    {m.image_url ? (
                      <img src={m.image_url} alt={m.name} width={64} height={48} style={{ objectFit: 'cover', borderRadius: 8 }} />
                    ) : (
                      <span className="small">No photo</span>
                    )}
                    <div style={{ marginTop: 6, display: 'flex', gap: 6 }}>
                      <input
                        type="file"
                        accept="image/*"
                        onChange={(e) =>
                          setPhotoFiles((p) => ({ ...p, [m.id]: e.target.files?.[0] || null }))
                        }
                        style={{ width: 180 }}
                      />
                      <button
                        className="ghost"
                        disabled={!photoFiles[m.id] || busy}
                        onClick={() => uploadPhoto(m.id)}
                      >
                        Upload
                      </button>
                    </div>
                  </td>
                  <td>{m.name}</td>
                  <td>{m.category}</td>
                  <td>{m.tags.join(', ')}</td>
                  <td>${m.price.toFixed(2)}</td>
                  <td>
                    <button className="ghost" onClick={() => deleteItem(m.id)}>
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <h3 style={{ marginTop: 24 }}>Add a dish</h3>
          <form onSubmit={createItem}>
            <label>
              Name
              <input value={newItem.name} onChange={(e) => setNewItem({ ...newItem, name: e.target.value })} required />
            </label>
            <label>
              Description
              <input value={newItem.description} onChange={(e) => setNewItem({ ...newItem, description: e.target.value })} />
            </label>
            <label>
              Price
              <input type="number" step="0.01" value={newItem.price} onChange={(e) => setNewItem({ ...newItem, price: e.target.value })} required />
            </label>
            <label>
              Category
              <select value={newItem.category} onChange={(e) => setNewItem({ ...newItem, category: e.target.value })}>
                <option value="starter">Starter</option>
                <option value="main">Main</option>
                <option value="dessert">Dessert</option>
                <option value="drink">Drink</option>
              </select>
            </label>
            <label>
              Tags (comma separated, e.g. gluten-free, vegetarian, spicy)
              <input value={newItem.tags} onChange={(e) => setNewItem({ ...newItem, tags: e.target.value })} />
            </label>
            <label>
              Ingredients (comma separated)
              <input value={newItem.ingredients} onChange={(e) => setNewItem({ ...newItem, ingredients: e.target.value })} />
            </label>
            <div style={{ marginTop: 16 }}>
              <button type="submit">Add dish</button>
            </div>
          </form>
        </div>
      )}

      {tab === 'customers' && (
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <h2>Customers</h2>
            <button className="ghost" onClick={exportCsv}>
              Export CSV
            </button>
          </div>
          <table>
            <thead>
              <tr><th>Name</th><th>Phone</th><th>Email</th><th>Birthday</th><th>Points</th><th>Referral code</th><th>Referred by</th></tr>
            </thead>
            <tbody>
              {customers.map((c) => (
                <tr key={c.id}>
                  <td>{c.name}</td>
                  <td>{c.phone}</td>
                  <td>{c.email}</td>
                  <td>{c.birthday || '-'}</td>
                  <td>{c.loyalty_points}</td>
                  <td>{c.referral_code}</td>
                  <td>{c.referred_by_id ? `#${c.referred_by_id}` : '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'codes' && (
        <div className="card">
          <h2>Reward codes</h2>
          <table>
            <thead>
              <tr><th>Code</th><th>Customer</th><th>Type</th><th>Issued</th><th>Expires</th><th>Status</th></tr>
            </thead>
            <tbody>
              {codes.map((c) => (
                <tr key={c.code}>
                  <td><b>{c.code}</b></td>
                  <td>{c.customer_name || '-'}</td>
                  <td>{c.kind}</td>
                  <td>{new Date(c.issued_at).toLocaleDateString()}</td>
                  <td>{new Date(c.expires_at).toLocaleDateString()}</td>
                  <td>{c.redeemed ? 'Redeemed' : 'Active'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'orders' && (
        <div className="card">
          <h2>Orders</h2>
          <p className="small">
            Kitchen flow: new, preparing, ready, served. Advance an order when
            the kitchen moves it to the next step. Guests see the live status
            on their order page.
          </p>
          <table>
            <thead>
              <tr><th>ID</th><th>Table</th><th>Items</th><th>Total</th><th>Status</th><th>Placed</th><th></th></tr>
            </thead>
            <tbody>
              {orders.map((o) => (
                <tr key={o.id}>
                  <td>#{o.id}</td>
                  <td>{o.table_number || '-'}</td>
                  <td>{o.items.map((i) => `${i.quantity}x ${i.name}`).join(', ')}</td>
                  <td>${o.total.toFixed(2)}</td>
                  <td>{displayStatus(o.status)}</td>
                  <td>{new Date(o.created_at).toLocaleString()}</td>
                  <td>
                    {displayStatus(o.status) !== 'served' && (
                      <button
                        className="ghost"
                        disabled={busy}
                        onClick={() => advanceOrder(o.id)}
                      >
                        Advance to {ORDER_STEPS[ORDER_STEPS.indexOf(displayStatus(o.status)) + 1] || ''}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'outbox' && (
        <div className="card">
          <h2>Automation log (simulated outbox)</h2>
          <p>
            No SMS or email provider is connected in this demo build, so messages
            are recorded here instead of being sent. Connect Twilio or SendGrid to
            send them for real.
          </p>
          <table>
            <thead>
              <tr><th>Customer</th><th>Channel</th><th>Type</th><th>Message</th><th>Status</th><th>Sent</th></tr>
            </thead>
            <tbody>
              {outbox.map((m) => (
                <tr key={m.id}>
                  <td>{m.customer_name || '-'}</td>
                  <td>{m.channel}</td>
                  <td>{m.kind}</td>
                  <td>{m.body}</td>
                  <td>{m.status}</td>
                  <td>{m.sent_at ? new Date(m.sent_at).toLocaleString() : '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'qr' && (
        <div className="card center">
          <h2>Table QR codes</h2>
          <p>
            Print one per table. Scanning opens the landing page for that table
            with the free appetizer offer.
          </p>
          <label style={{ maxWidth: 200, margin: '0 auto' }}>
            Table number
            <input value={qrTable} onChange={(e) => setQrTable(e.target.value)} />
          </label>
          <div style={{ marginTop: 16 }}>
            <button onClick={showQr}>Generate QR code</button>
          </div>
          {qrUrl && (
            <div style={{ marginTop: 20 }}>
              <div className="qr-img">
                <img src={qrUrl} alt={`QR code for table ${qrTable}`} width={240} height={240} />
              </div>
              <p className="small">Table {qrTable} - Bella Casa</p>
            </div>
          )}
        </div>
      )}

      {tab === 'insights' && (
        <div className="card">
          <h2>Customer insights</h2>
          {insights && (
            <div className="stat-grid" style={{ marginBottom: 20 }}>
              <div className="stat">
                <b>{Math.round(insights.repeat_visit_rate * 100)}%</b>
                <span>Repeat-visit rate ({insights.repeat_customers} of {insights.customers_with_orders} ordering customers)</span>
              </div>
              <div className="stat">
                <b>{Math.round(insights.redemption_rate * 100)}%</b>
                <span>Reward redemption rate</span>
              </div>
              <div className="stat">
                <b>{insights.lapsed_customers.length}</b>
                <span>Lapsed customers (no visit in 30 days)</span>
              </div>
            </div>
          )}
          <h3>Lapsed customers</h3>
          {insights && insights.lapsed_customers.length === 0 ? (
            <p>No lapsed customers right now. Everyone visited in the last 30 days.</p>
          ) : (
            <table>
              <thead>
                <tr><th>Name</th><th>Phone</th><th>Email</th><th>Last visit</th><th>Days away</th><th></th></tr>
              </thead>
              <tbody>
                {insights?.lapsed_customers.map((c) => (
                  <tr key={c.id}>
                    <td>{c.name}</td>
                    <td>{c.phone}</td>
                    <td>{c.email}</td>
                    <td>{c.last_visit ? new Date(c.last_visit).toLocaleDateString() : '-'}</td>
                    <td>{c.days_since_last_visit}</td>
                    <td>
                      <button
                        className="ghost"
                        disabled={busy}
                        onClick={() => sendWinBack(c.id)}
                      >
                        Send win-back
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p className="small">
            A win-back message goes into the outbox on the restaurant's
            messaging channel. Nothing is actually sent in this demo build.
          </p>
        </div>
      )}

      {tab === 'settings' && settings && (
        <div className="card">
          <h2>Settings</h2>
          <form onSubmit={saveSettings}>
            <label>
              Messaging channel for automation texts
              <select
                value={settings.messaging_channel}
                onChange={(e) => setSettings({ ...settings, messaging_channel: e.target.value })}
              >
                <option value="sms">SMS</option>
                <option value="whatsapp">WhatsApp</option>
                <option value="email">Email</option>
              </select>
            </label>
            <label>
              Birthday message template
              <textarea
                rows={3}
                value={settings.birthday_template}
                onChange={(e) => setSettings({ ...settings, birthday_template: e.target.value })}
              />
            </label>
            <label>
              Reward reminder message template
              <textarea
                rows={3}
                value={settings.reminder_template}
                onChange={(e) => setSettings({ ...settings, reminder_template: e.target.value })}
              />
            </label>
            <p className="small">
              Placeholders you can use: {'{name}'}, {'{restaurant}'}, {'{code}'},
              {'{days_left}'}.
            </p>
            <label>
              Google review link
              <input
                value={settings.review_link}
                onChange={(e) => setSettings({ ...settings, review_link: e.target.value })}
              />
            </label>
            <label>
              Opt-in offer text
              <input
                value={settings.offer_text}
                onChange={(e) => setSettings({ ...settings, offer_text: e.target.value })}
              />
            </label>
            <div style={{ marginTop: 16 }}>
              <button type="submit" disabled={busy}>
                {busy ? 'Saving...' : 'Save settings'}
              </button>
            </div>
          </form>
        </div>
      )}

      {tab === 'printqr' && (
        <div className="card">
          <h2>Printable table QR cards</h2>
          <p>
            One card per table. Print them and put one on every table. Scanning
            opens the landing page for that table.
          </p>
          <label style={{ maxWidth: 200 }}>
            Number of tables
            <input
              type="number"
              min={1}
              max={100}
              value={printCount}
              onChange={(e) => setPrintCount(e.target.value)}
            />
          </label>
          <div style={{ marginTop: 16 }}>
            <button onClick={() => window.print()}>Print cards</button>
          </div>
          <div className="print-area qr-print-grid">
            {Array.from({ length: Math.min(100, Math.max(1, Number(printCount) || 0)) }, (_, i) => (
              <div key={i + 1} className="qr-print-card">
                <div className="qr-print-name">Bella Casa</div>
                <div className="qr-img">
                  <img
                    src={`/api/admin/restaurants/bella-casa/qr?table=${i + 1}`}
                    alt={`QR code for table ${i + 1}`}
                    width={160}
                    height={160}
                  />
                </div>
                <div className="qr-print-table">Table {i + 1}</div>
                <div className="qr-print-hint">Scan to view the menu</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
