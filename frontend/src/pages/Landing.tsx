import { useEffect, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, type Restaurant, type RewardCode } from '../api'

export default function Landing() {
  const { slug = 'bella-casa' } = useParams()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [restaurant, setRestaurant] = useState<Restaurant | null>(null)
  const [name, setName] = useState('')
  const [phone, setPhone] = useState('')
  const [email, setEmail] = useState('')
  const [birthday, setBirthday] = useState('')
  const [code, setCode] = useState<RewardCode | null>(null)
  const [customerId, setCustomerId] = useState<number | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const table = params.get('table') || ''
  const ref = params.get('ref') || ''

  useEffect(() => {
    api.getRestaurant(slug).then(setRestaurant).catch((e) => setError(e.message))
  }, [slug])

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      const res = await api.optIn(slug, {
        name,
        phone,
        email,
        birthday: birthday || null,
        table_number: table,
        referral_code: ref || null,
      })
      setCode(res.reward_code)
      setCustomerId(res.customer.id)
      sessionStorage.setItem('customerId', String(res.customer.id))
      sessionStorage.setItem('tableNumber', table)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong')
    } finally {
      setBusy(false)
    }
  }

  if (!restaurant) {
    return (
      <div className="container narrow">
        <p>Loading the menu...</p>
        {error && <p className="error">{error}</p>}
      </div>
    )
  }

  if (code && customerId) {
    return (
      <div className="container narrow">
        <div className="card center">
          <span className="badge">REWARD UNLOCKED</span>
          <h1>Your free appetizer is ready</h1>
          <p>
            Show this code on your next visit. It is valid for 14 days, until{' '}
            {new Date(code.expires_at).toLocaleDateString()}.
          </p>
          <div className="code-box">{code.code}</div>
          <p className="small">
            We will also text you before your birthday, and remind you while
            your reward is still waiting.
          </p>
          <button
            onClick={() =>
              navigate(`/menu/${slug}?table=${table}&customer=${customerId}`)
            }
          >
            Open the chat menu and order now
          </button>
          <div style={{ marginTop: 12 }}>
            <button
              className="ghost"
              onClick={() => navigate(`/menu/${slug}?table=${table}`)}
            >
              Just browse the menu
            </button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="container narrow">
      <div className="center">
        <span className="badge">SCAN TO VIEW THE MENU</span>
        <h1>{restaurant.name}</h1>
        <p>{restaurant.tagline}</p>
        {table && <p>Table {table}</p>}
      </div>
      <div className="card">
        <h2>{restaurant.offer_text}</h2>
        <p>
          Join in 20 seconds and we will give you a unique reward code for a
          free appetizer on your next visit, valid for 14 days.
        </p>
        <form onSubmit={submit}>
          <label>
            Your name
            <input value={name} onChange={(e) => setName(e.target.value)} required />
          </label>
          <label>
            Phone number
            <input
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+1 555 010 1234"
              required
            />
          </label>
          <label>
            Email
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </label>
          <label>
            Birthday (so we can surprise you)
            <input
              type="date"
              value={birthday}
              onChange={(e) => setBirthday(e.target.value)}
            />
          </label>
          {error && <p className="error">{error}</p>}
          <div style={{ marginTop: 20 }}>
            <button type="submit" disabled={busy} style={{ width: '100%' }}>
              {busy ? 'Please wait...' : 'Yes, give me my free appetizer'}
            </button>
          </div>
        </form>
        <p className="small center" style={{ marginTop: 16 }}>
          <a href={`/menu/${slug}?table=${table}`}>Skip for now, just show me the menu</a>
        </p>
      </div>
    </div>
  )
}
