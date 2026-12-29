// ShopLite 前端 API 客户端。
//
// API 基址在构建时由 VITE_API_BASE 注入（见 .env.production）；未配置时走同源 /api。
export const API_BASE = import.meta.env.VITE_API_BASE || '/api'

async function request(url, options) {
  const resp = await fetch(url, options)
  let data = null
  try {
    data = await resp.json()
  } catch (err) {
    data = null
  }
  if (!resp.ok) {
    const message = (data && (data.message || (data.detail && data.detail.message))) || `HTTP ${resp.status}`
    throw new Error(message)
  }
  return data
}

export function fetchProducts({ q = '', category = '' } = {}) {
  const params = new URLSearchParams()
  if (q.trim()) params.set('q', q.trim())
  if (category) params.set('category', category)
  const qs = params.toString()
  return request(`${API_BASE}/products${qs ? `?${qs}` : ''}`)
}

export function fetchCategories() {
  return request(`${API_BASE}/categories`)
}

export function fetchStats() {
  return request(`${API_BASE}/stats/summary`)
}

export function createOrder(payload) {
  return request(`${API_BASE}/orders`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}