/**
 * Centralized Google Tag (GTM / Google Ads / GA4) e-commerce analytics utility.
 *
 * Production safeguards:
 * - Never fires conversion or funnel events on localhost / non-production builds
 *   unless explicitly opted in via `VITE_ENABLE_ANALYTICS=true`.
 * - Fails silently if ad-blockers block googletagmanager.com scripts.
 * - Deduplicates `purchase` events by transaction ID across page refreshes.
 */

const PURCHASE_STORAGE_PREFIX = 'tronix_ga_purchase_';
const trackedPurchasesInMemory = new Set();

const roundCurrency = (value) => {
  const num = Number(value);
  if (!Number.isFinite(num)) return 0;
  return Math.round(num * 100) / 100;
};

const isLocalHostname = (hostname) => {
  if (!hostname) return true;
  return (
    hostname === 'localhost' ||
    hostname === '127.0.0.1' ||
    hostname === '0.0.0.0' ||
    hostname === '::1' ||
    hostname.endsWith('.local')
  );
};

/**
 * Returns true when analytics events should be dispatched.
 */
export const isAnalyticsEnabled = () => {
  if (typeof window === 'undefined') return false;

  const override = import.meta.env.VITE_ENABLE_ANALYTICS;
  if (override === 'false') return false;
  if (override === 'true') return true;

  return Boolean(import.meta.env.PROD) && !isLocalHostname(window.location.hostname);
};

/**
 * Safely forwards arguments to `window.gtag` / `window.dataLayer`.
 */
function dispatchGtag(...args) {
  if (!isAnalyticsEnabled()) return false;

  try {
    if (typeof window.gtag === 'function') {
      window.gtag(...args);
    } else {
      window.dataLayer = window.dataLayer || [];
      (function pushArgs() {
        window.dataLayer.push(arguments);
      })(...args);
    }
    return true;
  } catch {
    return false;
  }
}

/**
 * Normalizes a storefront product or order item into GA4 / Google Ads item format.
 */
export const formatAnalyticsItem = (item, quantityOverride) => {
  if (!item) return null;

  const itemId = String(item.sku || item.skv || item.product_sku || item.id || item.product_id || '');
  const itemName = String(item.title || item.name || item.product_title || 'Electronic Component');
  const price = roundCurrency(item.price ?? item.sale_price ?? item.price_at_purchase ?? 0);
  const quantity = Math.max(1, parseInt(quantityOverride ?? item.quantity ?? 1, 10) || 1);

  const formatted = {
    item_id: itemId || itemName,
    item_name: itemName,
    item_brand: 'Tronix365',
    price,
    quantity,
  };

  if (item.category) {
    formatted.item_category = String(item.category);
  }
  if (item.bundle?.name) {
    formatted.item_variant = String(item.bundle.name);
  } else if (item.bundle_id) {
    formatted.item_variant = `Bundle #${item.bundle_id}`;
  }

  return formatted;
};

/**
 * Tracks SPA route transitions after initial load.
 */
export const trackPageView = ({ path, title, location } = {}) => {
  return dispatchGtag('event', 'page_view', {
    page_path: path || (typeof window !== 'undefined' ? `${window.location.pathname}${window.location.search}` : '/'),
    page_title: title || (typeof document !== 'undefined' ? document.title : ''),
    page_location: location || (typeof window !== 'undefined' ? window.location.href : ''),
  });
};

/**
 * Tracks product detail page impressions.
 */
export const trackViewItem = (product) => {
  const item = formatAnalyticsItem(product, 1);
  if (!item) return false;

  return dispatchGtag('event', 'view_item', {
    currency: 'INR',
    value: item.price,
    items: [item],
  });
};

/**
 * Tracks adding a product (or bundle item) to the shopping cart.
 */
export const trackAddToCart = (product, quantity = 1) => {
  const item = formatAnalyticsItem(product, quantity);
  if (!item) return false;

  return dispatchGtag('event', 'add_to_cart', {
    currency: 'INR',
    value: roundCurrency(item.price * item.quantity),
    items: [item],
  });
};

/**
 * Tracks removing a product from the shopping cart.
 */
export const trackRemoveFromCart = (product, quantity = 1) => {
  const item = formatAnalyticsItem(product, quantity);
  if (!item) return false;

  return dispatchGtag('event', 'remove_from_cart', {
    currency: 'INR',
    value: roundCurrency(item.price * item.quantity),
    items: [item],
  });
};

/**
 * Tracks viewing the shopping cart page.
 */
export const trackViewCart = (items = [], totalValue = 0) => {
  const formattedItems = (items || []).map((item) => formatAnalyticsItem(item)).filter(Boolean);
  if (formattedItems.length === 0) return false;

  return dispatchGtag('event', 'view_cart', {
    currency: 'INR',
    value: roundCurrency(totalValue),
    items: formattedItems,
  });
};

/**
 * Tracks entering the checkout page with selected items.
 */
export const trackBeginCheckout = ({ items = [], value = 0, coupon = '' } = {}) => {
  const formattedItems = (items || []).map((item) => formatAnalyticsItem(item)).filter(Boolean);
  if (formattedItems.length === 0) return false;

  const payload = {
    currency: 'INR',
    value: roundCurrency(value),
    items: formattedItems,
  };
  if (coupon) {
    payload.coupon = String(coupon);
  }

  return dispatchGtag('event', 'begin_checkout', payload);
};

const hasTrackedPurchase = (txnid) => {
  if (trackedPurchasesInMemory.has(txnid)) return true;
  try {
    return window.localStorage.getItem(`${PURCHASE_STORAGE_PREFIX}${txnid}`) === '1';
  } catch {
    return false;
  }
};

const markPurchaseTracked = (txnid) => {
  trackedPurchasesInMemory.add(txnid);
  try {
    window.localStorage.setItem(`${PURCHASE_STORAGE_PREFIX}${txnid}`, '1');
  } catch {
    // Ignore storage quota or private-mode restrictions
  }
};

/**
 * Tracks a confirmed order purchase exactly once per transaction ID.
 */
export const trackPurchase = (order) => {
  if (!order) return false;

  const txnid = String(order.txnid || order.id || '').trim();
  if (!txnid || hasTrackedPurchase(txnid)) return false;

  const items = Array.isArray(order.items)
    ? order.items
        .map((line) =>
          formatAnalyticsItem(
            {
              id: line.product_id || line.product?.id || line.id,
              sku: line.product_sku || line.product?.sku || line.product?.skv,
              title: line.product?.title || line.product_title || 'Product Item',
              category: line.product?.category,
              price: line.price_at_purchase ?? line.product?.price ?? 0,
              bundle_id: line.bundle_id,
              bundle: line.bundle,
            },
            line.quantity
          )
        )
        .filter(Boolean)
    : [];

  const payload = {
    transaction_id: txnid,
    value: roundCurrency(order.total_amount),
    tax: roundCurrency(order.gst_amount),
    shipping: roundCurrency(order.shipping_cost),
    currency: 'INR',
    items,
  };

  if (order.coupon_code) {
    payload.coupon = String(order.coupon_code);
  }

  const dispatched = dispatchGtag('event', 'purchase', payload);
  if (dispatched) {
    markPurchaseTracked(txnid);
  }
  return dispatched;
};
