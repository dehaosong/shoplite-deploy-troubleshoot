import React, { useCallback, useEffect, useState } from 'react'
import { createOrder, fetchCategories, fetchProducts, fetchStats } from './api.js'

const yuan = (cents) => `¥${(cents / 100).toFixed(2)}`

export default function App() {
  const [products, setProducts] = useState([])
  const [categories, setCategories] = useState([])
  const [stats, setStats] = useState(null)
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('')
  const [customer, setCustomer] = useState('')
  const [qtyMap, setQtyMap] = useState({})
  const [error, setError] = useState('')
  const [result, setResult] = useState('')
  const [loading, setLoading] = useState(true)

  const loadProducts = useCallback(async () => {
    setLoading(true)
    try {
      const data = await fetchProducts({ q: query, category })
      setProducts(data.results)
      setError('')
    } catch (err) {
      setError(`商品加载失败：${err.message}`)
      setProducts([])
    } finally {
      setLoading(false)
    }
  }, [query, category])

  const loadMeta = useCallback(async () => {
    try {
      const [cats, st] = await Promise.all([fetchCategories(), fetchStats()])
      setCategories(cats.results)
      setStats(st)
    } catch (err) {
      setError(`初始化失败：${err.message}`)
    }
  }, [])

  useEffect(() => {
    loadMeta()
  }, [loadMeta])

  useEffect(() => {
    loadProducts()
  }, [loadProducts])

  async function buy(product) {
    setResult('')
    if (!customer.trim()) {
      setError('请先填写买家姓名再下单')
      return
    }
    const qty = qtyMap[product.id] ?? 1
    try {
      const order = await createOrder({
        customer_name: customer.trim(),
        items: [{ product_id: product.id, qty }],
      })
      setResult(`下单成功：订单号 ${order.order_no}，合计 ${yuan(order.total_cents)}`)
      setError('')
      await Promise.all([loadProducts(), loadMeta()])
    } catch (err) {
      setError(`下单失败：${err.message}`)
    }
  }

  return (
    <div className="app">
      <header className="hero">
        <h1>ShopLite 商品目录</h1>
        <p>FastAPI + React 全栈演示 · v2.3.0</p>
      </header>

      {stats && (
        <section className="stats" data-testid="stats">
          <span>在售商品 {stats.active_product_count}</span>
          <span>低库存 {stats.low_stock_count}</span>
          <span>订单 {stats.order_count}</span>
          <span>销售额 {yuan(stats.revenue_cents)}</span>
        </section>
      )}

      <section className="toolbar">
        <input
          data-testid="search-input"
          className="search"
          placeholder="搜索商品名称…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <div className="chips">
          <button
            data-testid="category-chip"
            className={category === '' ? 'chip chip-active' : 'chip'}
            onClick={() => setCategory('')}
          >
            全部
          </button>
          {categories.map((c) => (
            <button
              key={c.slug}
              data-testid="category-chip"
              className={category === c.slug ? 'chip chip-active' : 'chip'}
              onClick={() => setCategory(c.slug)}
            >
              {c.name} <em>{c.product_count}</em>
            </button>
          ))}
        </div>
      </section>

      <section className="customer-row">
        <label htmlFor="customer">买家姓名</label>
        <input
          id="customer"
          data-testid="customer-name"
          value={customer}
          onChange={(e) => setCustomer(e.target.value)}
          placeholder="请输入买家姓名"
        />
      </section>

      {error && (
        <div className="banner banner-error" data-testid="error-banner">
          {error}
        </div>
      )}
      {result && (
        <div className="banner banner-ok" data-testid="order-result">
          {result}
        </div>
      )}

      {loading ? (
        <p className="hint" data-testid="loading">
          加载中…
        </p>
      ) : products.length === 0 ? (
        <p className="hint" data-testid="empty">
          没有找到符合条件的商品
        </p>
      ) : (
        <section className="grid">
          {products.map((p) => (
            <article key={p.id} className="card" data-testid="product-card">
              <div className="card-head">
                <h3>{p.name}</h3>
                <span className="sku">{p.sku}</span>
              </div>
              <p className="cat">{p.category}</p>
              <div className="price">{yuan(p.price_cents)}</div>
              <div className="stock">库存 {p.stock}</div>
              <div className="buy-row">
                <input
                  data-testid="qty-input"
                  type="number"
                  min="1"
                  max="99"
                  value={qtyMap[p.id] ?? 1}
                  onChange={(e) => setQtyMap({ ...qtyMap, [p.id]: Number(e.target.value) || 1 })}
                />
                <button data-testid="buy-button" onClick={() => buy(p)} disabled={p.stock <= 0}>
                  下单
                </button>
              </div>
            </article>
          ))}
        </section>
      )}
    </div>
  )
}