// Shared helpers for the store and admin pages.
// Security rule: never insert data as HTML. el() only creates text nodes, so a product
// named "<img src=x onerror=alert(1)>" is shown as plain text.

function formatRM(sen) {
  return "RM " + (sen / 100).toLocaleString("en-MY", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

// "1299" / "1299.5" / "1,299.50" -> 129950 (integer sen), or null if invalid. No float math.
function parseRMToSen(text) {
  const s = String(text).trim().replace(/,/g, "");
  const m = /^(\d+)(?:\.(\d{1,2}))?$/.exec(s);
  if (!m) return null;
  return Number(m[1]) * 100 + Number((m[2] || "").padEnd(2, "0"));
}

// "5" / "-2" -> integer; "1.5", "abc", "" -> null (parseInt would silently give 1 / NaN).
function parseWholeNumber(text) {
  const s = String(text).trim();
  return /^-?\d+$/.test(s) ? Number(s) : null;
}

function formatDate(iso) {
  return new Date(iso).toLocaleString("en-MY", { timeZone: "Asia/Kuala_Lumpur" });
}

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "innerHTML") throw new Error("innerHTML is not allowed");
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  for (const child of children) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : String(child));
  }
  return node;
}

function errorMessage(data, status) {
  const detail = data && data.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((e) => {
        const field = (e.loc || []).filter((x) => x !== "body").join(".");
        return (field ? field + ": " : "") + e.msg;
      })
      .join("; ");
  }
  return "Request failed (" + status + ")";
}

async function api(path, { method = "GET", body, token } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers["Authorization"] = "Bearer " + token;
  const res = await fetch(path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  let data = null;
  if (res.status !== 204) {
    try {
      data = await res.json();
    } catch {
      data = null;
    }
  }
  if (!res.ok) {
    const err = new Error(errorMessage(data, res.status));
    err.status = res.status;
    throw err;
  }
  return data;
}

function showMessage(target, text, kind = "info") {
  target.replaceChildren(text ? el("div", { class: "msg " + kind }, text) : "");
}
