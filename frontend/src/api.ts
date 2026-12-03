export interface MenuItem {
  id: number
  name: string
  description: string
  price: number
  category: string
  tags: string[]
  ingredients: string[]
  image_url: string
  available: boolean
}

export interface Restaurant {
  id: number
  slug: string
  name: string
  tagline: string
  review_link: string
  offer_text: string
  menu: MenuItem[]
}

export interface Customer {
  id: number
  name: string
  phone: string
  email: string
  birthday: string | null
  loyalty_points: number
  referral_code: string
  referred_by_id: number | null
  created_at: string
}

export interface RewardCode {
  code: string
  kind: string
  issued_at: string
  expires_at: string
  redeemed: boolean
  redeemed_at: string | null
  customer_name?: string | null
}

export interface OrderItem {
  menu_item_id: number
  name: string
  price: number
  quantity: number
}

export interface Order {
  id: number
  customer_id: number | null
  table_number: string
  status: string
  total: number
  created_at: string
  items: OrderItem[]
}

export interface OutboxMessage {
  id: number
  customer_id: number | null
  customer_name: string | null
  channel: string
  kind: string
  body: string
  scheduled_for: string
  sent_at: string | null
  status: string
}

export interface Stats {
  total_customers: number
  codes_issued: number
  codes_redeemed: number
  total_orders: number
  total_revenue: number
  repeat_visits: number
  referrals: number
  pending_messages: number
  avg_rating: number | null
  repeat_visit_rate: number
  redemption_rate: number
}

export interface LapsedCustomer {
  id: number
  name: string
  phone: string
  email: string
  last_visit: string | null
  days_since_last_visit: number
}

export interface Insights {
  repeat_visit_rate: number
  redemption_rate: number
  customers_with_orders: number
  repeat_customers: number
  lapsed_customers: LapsedCustomer[]
}

export interface Settings {
  messaging_channel: string
  birthday_template: string
  reminder_template: string
  review_link: string
  offer_text: string
}

async function request<T>(path: string, options: RequestInit = {}, token?: string): Promise<T> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (token) headers['Authorization'] = `Bearer ${token}`
  const res = await fetch(path, { ...options, headers })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(body.detail || `Request failed (${res.status})`)
  }
  return res.json() as Promise<T>
}

export const api = {
  getRestaurant: (slug: string) => request<Restaurant>(`/api/restaurants/${slug}`),
  optIn: (slug: string, body: Record<string, unknown>) =>
    request<{ customer: Customer; reward_code: RewardCode; message: string }>(
      `/api/restaurants/${slug}/optin`,
      { method: 'POST', body: JSON.stringify(body) },
    ),
  chat: (slug: string, message: string, customerId?: number) =>
    request<{ reply: string; dishes: MenuItem[]; intent: string }>(
      `/api/restaurants/${slug}/chat`,
      { method: 'POST', body: JSON.stringify({ message, customer_id: customerId }) },
    ),
  placeOrder: (slug: string, body: Record<string, unknown>) =>
    request<Order>(`/api/restaurants/${slug}/orders`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  getOrder: (slug: string, orderId: number) =>
    request<Order>(`/api/restaurants/${slug}/orders/${orderId}`),
  redeem: (slug: string, code: string, customerId?: number) =>
    request<{
      code: string
      redeemed: boolean
      points_earned: number
      loyalty_points: number
      referral_code: string
      referral_message: string
      whatsapp_share_url: string
    }>(`/api/restaurants/${slug}/redeem`, {
      method: 'POST',
      body: JSON.stringify({ code, customer_id: customerId }),
    }),
  feedback: (slug: string, body: Record<string, unknown>) =>
    request<{ id: number; rating: number; comment: string; review_link: string }>(
      `/api/restaurants/${slug}/feedback`,
      { method: 'POST', body: JSON.stringify(body) },
    ),
  getCustomerCodes: (slug: string, customerId: number) =>
    request<RewardCode[]>(`/api/restaurants/${slug}/customer/${customerId}/codes`),
  adminLogin: (username: string, password: string) =>
    request<{ token: string; username: string }>('/api/admin/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),
  adminStats: (token: string) => request<Stats>('/api/admin/stats', {}, token),
  adminMenu: (token: string) => request<MenuItem[]>('/api/admin/menu', {}, token),
  adminCreateMenu: (token: string, body: Record<string, unknown>) =>
    request<MenuItem>('/api/admin/menu', {
      method: 'POST',
      body: JSON.stringify(body),
    }, token),
  adminUpdateMenu: (token: string, id: number, body: Record<string, unknown>) =>
    request<MenuItem>(`/api/admin/menu/${id}`, {
      method: 'PUT',
      body: JSON.stringify(body),
    }, token),
  adminDeleteMenu: (token: string, id: number) =>
    request<{ deleted: boolean }>(`/api/admin/menu/${id}`, { method: 'DELETE' }, token),
  adminCustomers: (token: string) => request<Customer[]>('/api/admin/customers', {}, token),
  adminCodes: (token: string) => request<RewardCode[]>('/api/admin/codes', {}, token),
  adminOrders: (token: string) => request<Order[]>('/api/admin/orders', {}, token),
  adminAdvanceOrder: (token: string, orderId: number) =>
    request<Order>(`/api/admin/orders/${orderId}/advance`, { method: 'POST', body: JSON.stringify({}) }, token),
  adminSetOrderStatus: (token: string, orderId: number, status: string) =>
    request<Order>(`/api/admin/orders/${orderId}`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    }, token),
  adminInsights: (token: string) => request<Insights>('/api/admin/insights', {}, token),
  adminWinBack: (token: string, customerId: number) =>
    request<OutboxMessage>(`/api/admin/customers/${customerId}/win-back`, {
      method: 'POST',
      body: JSON.stringify({}),
    }, token),
  adminSettings: (token: string) => request<Settings>('/api/admin/settings', {}, token),
  adminUpdateSettings: (token: string, body: Record<string, unknown>) =>
    request<Settings>('/api/admin/settings', {
      method: 'PUT',
      body: JSON.stringify(body),
    }, token),
  adminExportCustomers: async (token: string): Promise<Blob> => {
    const res = await fetch('/api/admin/customers/export', {
      headers: { Authorization: `Bearer ${token}` },
    })
    if (!res.ok) throw new Error(`Export failed (${res.status})`)
    return res.blob()
  },
  adminUploadDishPhoto: async (token: string, itemId: number, file: File): Promise<MenuItem> => {
    const form = new FormData()
    form.append('file', file)
    const res = await fetch(`/api/admin/menu/${itemId}/photo`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
      body: form,
    })
    if (!res.ok) {
      const body = await res.json().catch(() => ({}))
      throw new Error(body.detail || `Upload failed (${res.status})`)
    }
    return res.json() as Promise<MenuItem>
  },
  adminOutbox: (token: string) => request<OutboxMessage[]>('/api/admin/outbox', {}, token),
  runDue: (token: string) =>
    request<{ processed: number; messages: OutboxMessage[] }>(
      '/api/automation/run-due',
      { method: 'POST', body: JSON.stringify({}) },
      token,
    ),
}
