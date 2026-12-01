// Staff admin: login, dashboard, products, inventory, orders.
// Token lives in sessionStorage: gone when the tab closes.
const TOKEN_KEY = "gadgetmy_token";
let token = sessionStorage.getItem(TOKEN_KEY);
const $ = (id) => document.getElementById(id);
const msg = $("msg");

// Every staff call goes through here so an expired token sends the user back to login.
async function staffApi(path, opts = {}) {
  try {
    return await api(path, { ...opts, token });
  } catch (e) {
    if (e.status === 401) {
      logout("Session expired, please log in again.");
    }
    throw e;
  }
}

function fail(e) {
  showMessage(msg, e.message, "error");
}

// ---------- login ----------
function showLogin(text) {
  $("login-view").classList.remove("hidden");
  $("app-view").classList.add("hidden");
  $("logout-btn").classList.add("hidden");
  $("who").textContent = "";
  showMessage(msg, text || "", "error");
}

async function showApp() {
  const me = await staffApi("/api/auth/me");
  $("who").textContent = me.email;
  $("login-view").classList.add("hidden");
  $("app-view").classList.remove("hidden");
  $("logout-btn").classList.remove("hidden");
  showTab("dashboard");
}

$("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await api("/api/auth/login", {
      method: "POST",
      body: { email: $("login-email").value.trim(), password: $("login-password").value },
    });
    token = res.access_token;
    sessionStorage.setItem(TOKEN_KEY, token);
    $("login-password").value = "";
    showMessage(msg, "");
    await showApp();
  } catch (err) {
    fail(err);
  }
});

function logout(text) {
  if (token) api("/api/auth/logout", { method: "POST", token }).catch(() => {});
  token = null;
  sessionStorage.removeItem(TOKEN_KEY);
  showLogin(text);
}
$("logout-btn").addEventListener("click", () => logout());

// ---------- tabs ----------
function showTab(name) {
  for (const btn of document.querySelectorAll("nav.tabs button")) {
    btn.classList.toggle("active", btn.dataset.tab === name);
  }
  for (const t of ["dashboard", "products", "orders"]) {
    $("tab-" + t).classList.toggle("hidden", t !== name);
  }
  ({ dashboard: loadDashboard, products: loadProducts, orders: loadOrders })[name]().catch(fail);
}
for (const btn of document.querySelectorAll("nav.tabs button")) {
  btn.addEventListener("click", () => showTab(btn.dataset.tab));
}

// ---------- dashboard ----------
async function loadDashboard() {
  const d = await staffApi("/api/dashboard");
  $("stat-orders").textContent = d.orders_today;
  $("stat-revenue").textContent = formatRM(d.revenue_today_sen);
  $("stat-low").textContent = d.low_stock_count;
}

// ---------- products ----------
async function loadProducts() {
  const q = $("product-search").value.trim();
  const list = await staffApi("/api/admin/products" + (q ? "?q=" + encodeURIComponent(q) : ""));
  $("product-rows").replaceChildren(
    ...list.map((p) =>
      el(
        "tr",
        {},
        el("td", {}, p.sku),
        el("td", {}, p.name),
        el("td", {}, formatRM(p.price_sen)),
        el("td", {}, p.stock + " ", p.is_low_stock ? el("span", { class: "badge low" }, "low") : null),
        el("td", {}, p.low_stock_threshold),
        el("td", {}, el("span", { class: "badge" }, p.is_active ? "active" : "inactive")),
        el(
          "td",
          {},
          el("button", { onclick: () => editProduct(p) }, "Edit"), " ",
          el("button", { onclick: () => adjustStock(p) }, "Adjust stock"), " ",
          el("button", { onclick: () => showHistory(p) }, "History"), " ",
          p.is_active ? el("button", { class: "danger", onclick: () => deactivate(p) }, "Deactivate") : null
        )
      )
    )
  );
}

let productSearchTimer;
$("product-search").addEventListener("input", () => {
  clearTimeout(productSearchTimer);
  productSearchTimer = setTimeout(() => loadProducts().catch(fail), 250);
});

$("create-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target.elements; // .elements avoids clashing with form.name
  const price = parseRMToSen(f.price.value);
  if (price === null || price <= 0) {
    showMessage(msg, "Price must be a positive amount like 1299.00", "error");
    return;
  }
  const stock = parseWholeNumber(f.stock.value);
  const threshold = parseWholeNumber(f.threshold.value);
  if (stock === null || stock < 0 || threshold === null || threshold < 0) {
    showMessage(msg, "Stock and low-stock threshold must be whole numbers ≥ 0", "error");
    return;
  }
  try {
    const p = await staffApi("/api/products", {
      method: "POST",
      body: {
        sku: f.sku.value,
        name: f.name.value,
        price_sen: price,
        stock,
        low_stock_threshold: threshold,
      },
    });
    e.target.reset();
    showMessage(msg, "Created " + p.name, "ok");
    await loadProducts();
  } catch (err) {
    fail(err);
  }
});

async function editProduct(p) {
  const name = prompt("Name", p.name);
  if (name === null) return;
  const priceText = prompt("Price (RM)", (p.price_sen / 100).toFixed(2));
  if (priceText === null) return;
  const price = parseRMToSen(priceText);
  if (price === null || price <= 0) return showMessage(msg, "Invalid price", "error");
  const thresholdText = prompt("Low-stock threshold", p.low_stock_threshold);
  if (thresholdText === null) return;
  const threshold = parseWholeNumber(thresholdText);
  if (threshold === null || threshold < 0) {
    return showMessage(msg, "Threshold must be a whole number ≥ 0", "error");
  }
  try {
    await staffApi("/api/products/" + p.id, {
      method: "PATCH",
      body: { name, price_sen: price, low_stock_threshold: threshold },
    });
    showMessage(msg, "Saved " + name, "ok");
    await loadProducts();
  } catch (err) {
    fail(err);
  }
}

async function adjustStock(p) {
  const deltaText = prompt("Change stock of " + p.name + " by (e.g. 5 or -2). Current: " + p.stock);
  if (deltaText === null) return;
  const delta = parseWholeNumber(deltaText);
  if (delta === null || delta === 0) {
    return showMessage(msg, "Change must be a whole number like 5 or -2", "error");
  }
  const reason = prompt("Reason (required)");
  if (reason === null) return;
  try {
    const r = await staffApi("/api/products/" + p.id + "/adjust", {
      method: "POST",
      body: { delta, reason },
    });
    showMessage(msg, p.name + " stock is now " + r.stock, "ok");
    await loadProducts();
  } catch (err) {
    fail(err);
  }
}

async function deactivate(p) {
  if (!confirm("Deactivate " + p.name + "? Customers will no longer see it.")) return;
  try {
    await staffApi("/api/products/" + p.id + "/deactivate", { method: "POST" });
    await loadProducts();
  } catch (err) {
    fail(err);
  }
}

async function showHistory(p) {
  try {
    const rows = await staffApi("/api/products/" + p.id + "/movements");
    const box = $("history");
    box.classList.remove("hidden");
    box.replaceChildren(
      el("h3", {}, "Stock history: " + p.name),
      el(
        "table",
        {},
        el("thead", {}, el("tr", {}, ...["When", "Change", "Reason", "By"].map((h) => el("th", {}, h)))),
        el(
          "tbody",
          {},
          ...rows.map((m) =>
            el(
              "tr",
              {},
              el("td", {}, formatDate(m.created_at)),
              el("td", {}, (m.delta > 0 ? "+" : "") + m.delta),
              el("td", {}, m.reason),
              el("td", {}, m.staff_email || "customer")
            )
          )
        )
      )
    );
    box.scrollIntoView({ behavior: "smooth" });
  } catch (err) {
    fail(err);
  }
}

// ---------- orders ----------
async function loadOrders() {
  const s = $("order-filter").value;
  const list = await staffApi("/api/orders" + (s ? "?status=" + s : ""));
  $("order-rows").replaceChildren(
    ...list.map((o) =>
      el(
        "tr",
        {},
        el("td", {}, o.id),
        el("td", {}, formatDate(o.created_at)),
        el("td", {}, o.email),
        el("td", {}, o.items.map((i) => i.quantity + " × " + i.product_name).join(", ")),
        el("td", {}, formatRM(o.total_sen)),
        el("td", {}, el("span", { class: "badge " + o.status }, o.status)),
        el(
          "td",
          {},
          o.status === "pending" ? el("button", { onclick: () => setStatus(o, "paid") }, "Mark paid") : null,
          o.status === "paid" ? el("button", { onclick: () => setStatus(o, "shipped") }, "Mark shipped") : null,
          " ",
          ["pending", "paid"].includes(o.status)
            ? el("button", { class: "danger", onclick: () => cancelOrder(o) }, "Cancel")
            : null
        )
      )
    )
  );
}
$("order-filter").addEventListener("change", () => loadOrders().catch(fail));

async function setStatus(o, status) {
  try {
    await staffApi("/api/orders/" + o.id + "/status", { method: "POST", body: { status } });
    showMessage(msg, "Order #" + o.id + " is now " + status, "ok");
    await loadOrders();
  } catch (err) {
    fail(err);
  }
}

async function cancelOrder(o) {
  if (!confirm("Cancel order #" + o.id + "? Stock will be returned.")) return;
  try {
    await staffApi("/api/orders/" + o.id + "/cancel", { method: "POST" });
    showMessage(msg, "Order #" + o.id + " cancelled, stock returned", "ok");
    await loadOrders();
  } catch (err) {
    fail(err);
  }
}

// ---------- start ----------
if (token) showApp().catch(() => showLogin());
else showLogin();
