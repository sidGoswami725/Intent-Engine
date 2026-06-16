/* Intent Engine — Orders page (P5b) — dark redesign */

const { useState, useEffect } = React;

function OrdersPage({ activeUser, accent, orderVersion }) {
  const [ordersData, setOrdersData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const userId = activeUser ? activeUser.user_id : null;

  useEffect(() => {
    if (!userId) { setOrdersData(null); setError(""); return; }
    setLoading(true);
    setError("");
    window.INTENT_API.getOrders()
      .then(data => { setOrdersData(data); setLoading(false); })
      .catch(e => { setError(e.message || "Could not load order history."); setLoading(false); });
  }, [userId, orderVersion]);

  if (loading) return (
    <div className="w-full max-w-[700px] mx-auto px-6 pt-8"><OrdersSkeleton /></div>
  );

  if (!userId) return (
    <div className="w-full max-w-[700px] mx-auto px-6 pt-8"><GuestOrdersState /></div>
  );

  if (error) return (
    <div className="w-full max-w-[700px] mx-auto px-6 pt-8">
      <div className="rounded-2xl p-6 text-center" style={{ background: "rgba(255,255,255,0.04)", border: "1px solid rgba(255,255,255,0.08)" }}>
        <p className="text-[14px] text-red-400">{error}</p>
      </div>
    </div>
  );

  const orders = (ordersData && ordersData.orders) || [];

  return (
    <div className="w-full max-w-[700px] mx-auto px-6 pt-8 pb-16 space-y-4">
      <div>
        <h1 className="text-[26px] font-bold tracking-[-0.02em] text-white">Order History</h1>
        <p className="mt-1 text-[13.5px] text-white/40">
          {orders.length > 0 ? `${orders.length} order${orders.length !== 1 ? "s" : ""} found` : "No orders yet"}
        </p>
      </div>

      {orders.length === 0 ? (
        <EmptyOrdersState />
      ) : (
        <div className="space-y-3">
          {orders.map(order => <OrderCard key={order.order_id} order={order} accent={accent} />)}
        </div>
      )}
    </div>
  );
}

function OrderCard({ order, accent }) {
  const date = order.timestamp
    ? new Date(order.timestamp).toLocaleDateString("en-US", { weekday: "short", year: "numeric", month: "short", day: "numeric" })
    : "Unknown date";
  const orderTotal = (order.items || []).reduce((sum, item) => sum + (item.price || 0), 0);

  return (
    <div className="rounded-2xl overflow-hidden" style={{ background: "rgba(255,255,255,0.04)", border: "1px solid rgba(255,255,255,0.08)", boxShadow: "0 8px 32px rgba(0,0,0,0.20)" }}>
      <div className="px-5 pt-4 pb-3 flex items-center justify-between gap-3" style={{ borderBottom: "1px solid rgba(255,255,255,0.07)" }}>
        <div>
          <span className="text-[10.5px] font-bold uppercase tracking-[0.08em] text-white/30">Order</span>
          <div className="font-mono text-[13px] font-bold text-white/80 mt-0.5">{order.order_id}</div>
        </div>
        <div className="text-right">
          <div className="text-[11px] font-semibold uppercase tracking-[0.06em] text-white/30">{date}</div>
          <div className="text-[15px] font-bold text-white mt-0.5">{money(orderTotal)}</div>
        </div>
      </div>
      <div>
        {(order.items || []).map((item, i) => <OrderItem key={item.product_id || i} item={item} />)}
      </div>
    </div>
  );
}

function OrderItem({ item }) {
  return (
    <div className="flex items-start gap-3.5 px-5 py-3.5" style={{ borderBottom: "1px solid rgba(255,255,255,0.05)" }}>
      <ProductThumb category={item.category} subcategory={item.subcategory} size={48} />
      <div className="flex-1 min-w-0">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="text-[13.5px] font-semibold text-white leading-snug truncate">{item.title}</div>
            <div className="mt-1 flex items-center gap-2 flex-wrap">
              <Chip tone="neutral" className="!py-0.5 !text-[11px] capitalize">{item.subcategory || item.category}</Chip>
              {item.rating != null && (
                <span className="flex items-center gap-1">
                  <Stars value={item.rating} size={11} />
                  <span className="text-[11.5px] font-semibold text-white/50">{item.rating.toFixed(1)}</span>
                </span>
              )}
              {item.brand && <span className="text-[11.5px] text-white/30 font-medium">{item.brand}</span>}
            </div>
          </div>
          <div className="text-[14px] font-bold text-white shrink-0">{money(item.price)}</div>
        </div>
      </div>
    </div>
  );
}

function GuestOrdersState() {
  return (
    <div className="rounded-2xl p-10 text-center" style={{ background: "rgba(255,255,255,0.04)", border: "1px solid rgba(255,255,255,0.08)" }}>
      <div className="mx-auto flex items-center justify-center w-12 h-12 rounded-full mb-4" style={{ background: "rgba(255,255,255,0.07)" }}>
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.35)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M6 2 3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4Z"/>
          <line x1="3" y1="6" x2="21" y2="6"/><path d="M16 10a4 4 0 0 1-8 0"/>
        </svg>
      </div>
      <h2 className="text-[17px] font-bold text-white">No order history</h2>
      <p className="mt-2 text-[13.5px] text-white/40 max-w-[320px] mx-auto">
        Sign in to view your purchase history.
      </p>
    </div>
  );
}

function EmptyOrdersState() {
  return (
    <div className="rounded-2xl p-8 text-center" style={{ background: "rgba(255,255,255,0.04)", border: "1px solid rgba(255,255,255,0.08)" }}>
      <h2 className="text-[15.5px] font-bold text-white">No orders yet</h2>
      <p className="mt-2 text-[13px] text-white/40">Resolve an intent and confirm it to see your order history here.</p>
    </div>
  );
}

function OrdersSkeleton() {
  return (
    <div className="space-y-3">
      {[1,2].map(i => (
        <div key={i} className="rounded-2xl h-40 shimmer" style={{ border: "1px solid rgba(255,255,255,0.06)" }} />
      ))}
    </div>
  );
}

Object.assign(window, { OrdersPage });
