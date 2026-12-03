import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, type MenuItem, type Restaurant } from '../api'

interface ChatMsg {
  from: 'ai' | 'user'
  text: string
  dishes?: MenuItem[]
}

export default function ChatMenu() {
  const { slug = 'bella-casa' } = useParams()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [restaurant, setRestaurant] = useState<Restaurant | null>(null)
  const [messages, setMessages] = useState<ChatMsg[]>([])
  const [input, setInput] = useState('')
  const [cart, setCart] = useState<Record<number, number>>({})
  const [error, setError] = useState('')
  const [placedOrderId, setPlacedOrderId] = useState<number | null>(null)
  const [orderStatus, setOrderStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const bottomRef = useRef<HTMLDivElement>(null)
  const table = params.get('table') || sessionStorage.getItem('tableNumber') || ''
  const customerId = Number(params.get('customer') || sessionStorage.getItem('customerId') || 0) || undefined

  // Poll the live kitchen status while the order is still open.
  useEffect(() => {
    if (!placedOrderId) return
    let stopped = false
    async function poll() {
      try {
        const order = await api.getOrder(slug, placedOrderId as number)
        if (stopped) return
        setOrderStatus(order.status === 'placed' ? 'new' : order.status)
      } catch {
        // Keep the last known status if a poll fails.
      }
    }
    poll()
    const timer = window.setInterval(() => {
      if (orderStatus === 'served') return
      poll()
    }, 5000)
    return () => {
      stopped = true
      window.clearInterval(timer)
    }
  }, [placedOrderId, slug, orderStatus])

  useEffect(() => {
    api
      .getRestaurant(slug)
      .then((r) => {
        setRestaurant(r)
        setMessages([
          {
            from: 'ai',
            text: `Hello, and welcome to ${r.name}. Ask me anything about the menu. Try "Do you have any chicken dishes?" or "is the chicken gluten-free?"`,
            dishes: r.menu.filter((m) => m.category === 'main').slice(0, 3),
          },
        ])
      })
      .catch((e) => setError(e.message))
  }, [slug])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  async function send(messageText?: string) {
    const text = (messageText ?? input).trim()
    if (!text) return
    setInput('')
    setMessages((m) => [...m, { from: 'user', text }])
    try {
      const res = await api.chat(slug, text, customerId)
      setMessages((m) => [...m, { from: 'ai', text: res.reply, dishes: res.dishes }])
    } catch (err) {
      setMessages((m) => [
        ...m,
        { from: 'ai', text: 'Sorry, something went wrong. Please try again.' },
      ])
      setError(err instanceof Error ? err.message : '')
    }
  }

  function addToCart(item: MenuItem) {
    setCart((c) => ({ ...c, [item.id]: (c[item.id] || 0) + 1 }))
  }

  function cartTotal() {
    if (!restaurant) return 0
    return Object.entries(cart).reduce((sum, [id, qty]) => {
      const item = restaurant.menu.find((m) => m.id === Number(id))
      return sum + (item ? item.price * qty : 0)
    }, 0)
  }

  function cartCount() {
    return Object.values(cart).reduce((a, b) => a + b, 0)
  }

  async function placeOrder() {
    setBusy(true)
    setError('')
    try {
      const items = Object.entries(cart).map(([id, qty]) => ({
        menu_item_id: Number(id),
        quantity: qty,
      }))
      const order = await api.placeOrder(slug, {
        customer_id: customerId,
        table_number: table,
        items,
      })
      setPlacedOrderId(order.id)
      setCart({})
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Order failed')
    } finally {
      setBusy(false)
    }
  }

  if (!restaurant) {
    return (
      <div className="container">
        <p>Loading the menu...</p>
        {error && <p className="error">{error}</p>}
      </div>
    )
  }

  if (placedOrderId) {
    const steps = ['new', 'preparing', 'ready', 'served']
    const labels: Record<string, string> = {
      new: 'Order received',
      preparing: 'Preparing',
      ready: 'Ready',
      served: 'Served',
    }
    const current = steps.indexOf(orderStatus || 'new')
    return (
      <div className="container narrow">
        <div className="card center">
          <span className="badge">ORDER PLACED</span>
          <h1>Thank you, your order is on its way</h1>
          <p>
            Order #{placedOrderId}
            {table ? ` for table ${table}` : ''}. Your food will arrive shortly.
          </p>
          <div className="status-steps">
            {steps.map((step, i) => (
              <div key={step} className={`step ${i <= current ? 'done' : ''} ${i === current ? 'current' : ''}`}>
                <span className="dot">{i < current ? '✓' : i + 1}</span>
                <span>{labels[step]}</span>
              </div>
            ))}
          </div>
          <p className="small">
            {orderStatus === 'served'
              ? 'Your food was served. Enjoy your meal.'
              : 'The kitchen updates this page live as your order moves along.'}
          </p>
          <button onClick={() => navigate(`/feedback/${slug}?order=${placedOrderId}&customer=${customerId || ''}`)}>
            How was your experience?
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="container">
      <div className="center">
        <span className="badge">AI CHAT MENU</span>
        <h1>{restaurant.name}</h1>
        <p>{table ? `Table ${table} - ` : ''}Ask for what you fancy, instead of scrolling a long menu.</p>
      </div>

      <div className="card">
        <div className="chat-log">
          {messages.map((m, i) => (
            <div key={i}>
              <div className={`msg ${m.from}`}>{m.text}</div>
              {m.dishes && m.dishes.length > 0 && (
                <div className="grid" style={{ marginTop: 12 }}>
                  {m.dishes.map((d) => (
                    <DishCard key={d.id} dish={d} onAdd={() => addToCart(d)} />
                  ))}
                </div>
              )}
            </div>
          ))}
          <div ref={bottomRef} />
        </div>
        <div className="chat-row">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && send()}
            placeholder="Do you have any chicken dishes?"
          />
          <button onClick={() => send()}>Send</button>
        </div>
        <div style={{ marginTop: 12, display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button className="ghost" onClick={() => send('Do you have any chicken dishes?')}>
            Chicken dishes
          </button>
          <button className="ghost" onClick={() => send('What starters do you have?')}>
            Starters
          </button>
          <button className="ghost" onClick={() => send('Show me gluten-free dishes')}>
            Gluten-free
          </button>
          <button className="ghost" onClick={() => send('Show me desserts')}>
            Desserts
          </button>
        </div>
        {error && <p className="error">{error}</p>}
      </div>

      {cartCount() > 0 && (
        <div className="cart-bar">
          <div>
            <b>{cartCount()} items</b> - ${cartTotal().toFixed(2)}
          </div>
          <button onClick={placeOrder} disabled={busy}>
            {busy ? 'Placing...' : 'Place order'}
          </button>
        </div>
      )}
    </div>
  )
}

function DishCard({ dish, onAdd }: { dish: MenuItem; onAdd: () => void }) {
  return (
    <div className="card dish" style={{ marginTop: 0 }}>
      {dish.image_url && (
        <img className="dish-img" src={dish.image_url} alt={dish.name} />
      )}
      <h3>{dish.name}</h3>
      <p className="small">{dish.description}</p>
      <div className="tags">
        <span className="badge">{dish.category}</span>
        {dish.tags.map((t) => (
          <span key={t} className="badge">
            {t}
          </span>
        ))}
      </div>
      <span className="price">${dish.price.toFixed(2)}</span>
      <button onClick={onAdd}>Add to order</button>
    </div>
  )
}
