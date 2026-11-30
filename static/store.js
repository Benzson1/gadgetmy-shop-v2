// Customer store: product list, cart (localStorage), checkout.
const MAX_QTY = 10;
const MAX_ITEMS = 20;
const CART_KEY = "gadgetmy_cart";

let products = []; // search results shown in the grid
let allProducts = []; // every active product: the cart must not depend on the search (#19)
let cart = loadCart(); // { productId: quantity }

function loadCart() {
  try {
    const raw = JSON.parse(localStorage.getItem(CART_KEY)) || {};
    const clean = {};
    for (const [id, qty] of Object.entries(raw)) {
      if (Number.isInteger(qty) && qty >= 1 && qty <= MAX_QTY) clean[id] = qty;
    }
    return clean;
  } catch {
    return {};
  }
}

function saveCart() {
  localStorage.setItem(CART_KEY, JSON.stringify(cart));
}

function totalItems() {
  return Object.values(cart).reduce((a, b) => a + b, 0);
}

function findProduct(id) {
  return allProducts.find((p) => p.id === Number(id));
}

async function loadProducts() {
  const q = document.getElementById("search").value.trim();
  const msg = document.getElementById("products-msg");
  try {
    allProducts = await api("/api/products");
    products = q ? await api("/api/products?q=" + encodeURIComponent(q)) : allProducts;
    showMessage(msg, products.length ? "" : "No products found.", "info");
  } catch (e) {
    showMessage(msg, e.message, "error");
  }
  renderProducts();
  renderCart();
}

function renderProducts() {
  const grid = document.getElementById("products");
  grid.replaceChildren(
    ...products.map((p) => {
      const inCart = cart[p.id] || 0;
      const soldOut = p.stock === 0;
      return el(
        "div",
        { class: "card" },
        el("h3", {}, p.name),
        el("div", { class: "muted" }, p.sku),
        el("div", { class: "price" }, formatRM(p.price_sen)),
        el("div", { class: "muted" }, soldOut ? "Sold out" : p.stock + " left"),
        el(
          "button",
          {
            class: "primary",
            disabled: soldOut || inCart >= Math.min(MAX_QTY, p.stock),
            onclick: () => addToCart(p.id),
          },
          "Add to cart"
        )
      );
    })
  );
}

function addToCart(id) {
  const msg = document.getElementById("checkout-msg");
  if (totalItems() >= MAX_ITEMS) {
    showMessage(msg, "Maximum " + MAX_ITEMS + " items per order.", "error");
    return;
  }
  cart[id] = (cart[id] || 0) + 1;
  saveCart();
  showMessage(msg, "");
  renderProducts();
  renderCart();
}

function setQty(id, qty) {
  if (qty <= 0) delete cart[id];
  else cart[id] = Math.min(qty, MAX_QTY);
  saveCart();
  renderProducts();
  renderCart();
}

function renderCart() {
  const lines = document.getElementById("cart-lines");
  const ids = Object.keys(cart);
  if (!ids.length) {
    lines.replaceChildren(el("p", { class: "muted" }, "Your cart is empty."));
    document.getElementById("cart-total").textContent = "";
    document.getElementById("checkout-btn").disabled = true;
    return;
  }
  let total = 0;
  lines.replaceChildren(
    ...ids.map((id) => {
      const p = findProduct(id);
      const qty = cart[id];
      if (p) total += p.price_sen * qty;
      return el(
        "div",
        { class: "cart-line" },
        el("div", {}, p ? p.name : "Product #" + id + " (unavailable)",
          el("div", { class: "muted" }, p ? formatRM(p.price_sen) : "")),
        el("input", {
          type: "number", min: 1, max: MAX_QTY, value: qty,
          "aria-label": "Quantity",
          onchange: (e) => setQty(id, parseInt(e.target.value, 10) || 0),
        }),
        el("button", { class: "danger", onclick: () => setQty(id, 0) }, "Remove")
      );
    })
  );
  document.getElementById("cart-total").textContent =
    "Total: " + formatRM(total) + " (" + totalItems() + " items)";
  document.getElementById("checkout-btn").disabled = false;
}

async function checkout(event) {
  event.preventDefault();
  const msg = document.getElementById("checkout-msg");
  const btn = document.getElementById("checkout-btn");
  const email = document.getElementById("email").value.trim();
  const items = Object.entries(cart).map(([id, qty]) => ({ product_id: Number(id), quantity: qty }));

  btn.disabled = true; // prevent double submit
  try {
    const order = await api("/api/orders", { method: "POST", body: { email, items } });
    cart = {};
    saveCart();
    showMessage(msg, "Order #" + order.id + " placed! Total " + formatRM(order.total_sen) +
      ". Status: " + order.status + ".", "ok");
  } catch (e) {
    // Keep the cart so the customer can fix the quantity and retry.
    showMessage(msg, e.message, "error");
  } finally {
    await loadProducts(); // refresh stock numbers
  }
}

let searchTimer;
document.getElementById("search").addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadProducts, 250);
});
document.getElementById("checkout-form").addEventListener("submit", checkout);
loadProducts();
