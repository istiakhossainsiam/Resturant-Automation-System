import { useEffect, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, type Restaurant } from '../api'

export default function FeedbackPage() {
  const { slug = 'bella-casa' } = useParams()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [restaurant, setRestaurant] = useState<Restaurant | null>(null)
  const [rating, setRating] = useState(5)
  const [comment, setComment] = useState('')
  const [code, setCode] = useState('')
  const [done, setDone] = useState(false)
  const [redeemResult, setRedeemResult] = useState<{
    loyalty_points: number
    referral_code: string
    referral_message: string
    whatsapp_share_url: string
  } | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const orderId = Number(params.get('order') || 0) || undefined
  const customerId = Number(params.get('customer') || sessionStorage.getItem('customerId') || 0) || undefined

  useEffect(() => {
    api.getRestaurant(slug).then(setRestaurant).catch((e) => setError(e.message))
  }, [slug])

  async function submitFeedback(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api.feedback(slug, { customer_id: customerId, order_id: orderId, rating, comment })
      setDone(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong')
    } finally {
      setBusy(false)
    }
  }

  async function redeemCode(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const res = await api.redeem(slug, code, customerId)
      setRedeemResult({
        loyalty_points: res.loyalty_points,
        referral_code: res.referral_code,
        referral_message: res.referral_message,
        whatsapp_share_url: res.whatsapp_share_url,
      })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="container narrow">
      <div className="card center">
        <span className="badge">HOW WAS IT?</span>
        <h1>How was your experience?</h1>
        {!done ? (
          <form onSubmit={submitFeedback}>
            <div style={{ fontSize: 32, margin: '12px 0' }}>
              {[1, 2, 3, 4, 5].map((n) => (
                <span
                  key={n}
                  onClick={() => setRating(n)}
                  style={{
                    cursor: 'pointer',
                    color: n <= rating ? '#f5c542' : '#4a3a75',
                    marginRight: 4,
                  }}
                >
                  ★
                </span>
              ))}
            </div>
            <label>
              Tell us more (optional)
              <textarea
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                rows={3}
                placeholder="What did you love? What could be better?"
              />
            </label>
            {error && <p className="error">{error}</p>}
            <div style={{ marginTop: 20 }}>
              <button type="submit" disabled={busy} style={{ width: '100%' }}>
                Send feedback
              </button>
            </div>
          </form>
        ) : (
          <div>
            <p className="success">Thank you for your feedback.</p>
            {restaurant?.review_link && (
              <p>
                If you have a moment, please leave us a Google review. It helps
                other guests find us.
              </p>
            )}
            {restaurant?.review_link && (
              <a href={restaurant.review_link} target="_blank" rel="noreferrer">
                <button style={{ width: '100%' }}>Leave a Google review</button>
              </a>
            )}
            <div className="card" style={{ marginTop: 20 }}>
              <h3>Have a reward code to redeem?</h3>
              {!redeemResult ? (
                <form onSubmit={redeemCode}>
                  <label>
                    Reward code
                    <input
                      value={code}
                      onChange={(e) => setCode(e.target.value.toUpperCase())}
                      placeholder="MJ-7SY4"
                      required
                    />
                  </label>
                  {error && <p className="error">{error}</p>}
                  <div style={{ marginTop: 16 }}>
                    <button type="submit" disabled={busy} style={{ width: '100%' }}>
                      Redeem my free appetizer
                    </button>
                  </div>
                </form>
              ) : (
                <div>
                  <p className="success">
                    Reward redeemed. You now have {redeemResult.loyalty_points} loyalty points.
                  </p>
                  <p>{redeemResult.referral_message}</p>
                  <div className="code-box">{redeemResult.referral_code}</div>
                  {redeemResult.whatsapp_share_url && (
                    <a
                      href={redeemResult.whatsapp_share_url}
                      target="_blank"
                      rel="noreferrer"
                    >
                      <button style={{ width: '100%', marginTop: 8 }}>
                        Share the offer on WhatsApp
                      </button>
                    </a>
                  )}
                  <p className="small">
                    Share this code with a friend. When they join, they get their
                    own free appetizer journey.
                  </p>
                </div>
              )}
            </div>
            <div style={{ marginTop: 20 }}>
              <button className="ghost" onClick={() => navigate(`/r/${slug}`)}>
                Back to the start
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
