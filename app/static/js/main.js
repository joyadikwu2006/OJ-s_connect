const menuToggle = document.querySelector('.menu-toggle');
const navLinks = document.querySelector('.nav-links');
const searchToggle = document.querySelector('.search-toggle');
const searchForm = document.querySelector('.search-bar');
const searchInput = document.querySelector('#marketplace-search');

function closeMenu() {
    if (!menuToggle || !navLinks) return;
    navLinks.classList.remove('open');
    menuToggle.setAttribute('aria-expanded', 'false');
}

function closeSearch() {
    if (!searchToggle || !searchForm) return;
    searchForm.classList.remove('open');
    searchToggle.setAttribute('aria-expanded', 'false');
    searchToggle.setAttribute('aria-label', 'Open search');
}

if (menuToggle && navLinks) {
    menuToggle.addEventListener('click', () => {
        const isOpen = navLinks.classList.toggle('open');
        menuToggle.setAttribute('aria-expanded', String(isOpen));

        if (isOpen) {
            closeSearch();
        }
    });

    navLinks.addEventListener('click', (event) => {
        if (event.target.closest('a')) {
            closeMenu();
        }
    });
}

if (searchToggle && searchForm) {
    searchToggle.addEventListener('click', () => {
        const isOpen = searchForm.classList.toggle('open');
        searchToggle.setAttribute('aria-expanded', String(isOpen));
        searchToggle.setAttribute('aria-label', isOpen ? 'Close search' : 'Open search');

        if (isOpen) {
            closeMenu();
            searchInput?.focus();
        }
    });
}

window.addEventListener('resize', () => {
    if (window.innerWidth > 900) {
        closeMenu();
        closeSearch();
    }
});

const API = {
  token: () => localStorage.getItem("oj_token"),
  headers(extra = {}) {
    const token = this.token();
    return { ...extra, ...(token ? { Authorization: `Bearer ${token}` } : {}) };
  },
  async request(url, options = {}) {
    const response = await fetch(url, { ...options, headers: this.headers(options.headers || {}) });
    let data = null;
    try { data = await response.json(); } catch (_) {}
    if (!response.ok) throw new Error(data?.detail || "The request could not be completed");
    return data;
  }
};

function notify(message, type = "success") {
  let node = document.querySelector(".toast");
  if (!node) { node = document.createElement("div"); node.className = "toast"; document.body.appendChild(node); }
  node.textContent = message;
  node.className = `toast ${type} show`;
  setTimeout(() => node.classList.remove("show"), 3500);
}

function money(value) {
  return `₦${Number(value || 0).toLocaleString("en-NG", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

document.querySelectorAll(".add-cart-button, #detail-add-cart").forEach(button => {
  button.addEventListener("click", async () => {
    if (!API.token()) { window.location.href = "/auth"; return; }
    const quantity = document.querySelector("#detail-quantity")?.value || 1;
    button.disabled = true;
    try {
      await API.request("/api/cart/items", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ product_id: Number(button.dataset.productId), quantity: Number(quantity) }) });
      notify("Added to your cart");
    } catch (error) { notify(error.message, "error"); }
    finally { button.disabled = false; }
  });
});

const authTabs = document.querySelectorAll("[data-auth-tab]");
if (authTabs.length) {
  authTabs.forEach(tab => tab.addEventListener("click", () => {
    authTabs.forEach(item => item.classList.remove("active"));
    tab.classList.add("active");
    document.querySelector("#login-form").hidden = tab.dataset.authTab !== "login";
    document.querySelector("#register-form").hidden = tab.dataset.authTab !== "register";
  }));

  document.querySelector("#login-form")?.addEventListener("submit", async event => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      const data = await API.request("/api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(Object.fromEntries(form)) });
      localStorage.setItem("oj_token", data.access_token);
      window.location.href = "/account";
    } catch (error) { document.querySelector("#auth-message").textContent = error.message; }
  });

  document.querySelector("#register-form")?.addEventListener("submit", async event => {
    event.preventEvent?.();
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const accountType = form.get("account_type");
    form.delete("account_type");
    try {
      await API.request(accountType === "vendor" ? "/api/auth/register/vendor" : "/api/auth/register", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(Object.fromEntries(form)) });
      document.querySelector("#auth-message").textContent = "Account created. You can now sign in.";
      document.querySelector('[data-auth-tab="login"]')?.click();
    } catch (error) { document.querySelector("#auth-message").textContent = error.message; }
  });
}

async function renderCart() {
  const container = document.querySelector("#cart-items");
  if (!container) return;
  if (!API.token()) { container.innerHTML = '<div class="empty-state large"><h2>Sign in to use your cart</h2><a class="button button-primary" href="/auth">Sign in</a></div>'; return; }
  try {
    const cart = await API.request("/api/cart");
    if (!cart.items.length) { container.innerHTML = '<div class="empty-state large"><h2>Your cart is empty</h2><p>Explore the marketplace to find something you will love.</p><a class="button button-primary" href="/shop">Start shopping</a></div>'; document.querySelector("#checkout-button").disabled = true; return; }
    let subtotal = 0;
    container.innerHTML = cart.items.map(item => { subtotal += Number(item.product.price) * item.quantity; return `<article class="cart-item"><div class="cart-item-image">${item.product.images?.length ? `<img src="${item.product.images[0].image_url}" alt="${item.product.name}">` : `<span>${item.product.name[0]}</span>`}</div><div class="cart-item-info"><p>${item.product.vendor.business_name}</p><h3>${item.product.name}</h3><strong>${money(item.product.price)}</strong></div><div class="cart-controls"><button type="button" data-cart-action="decrease" data-item-id="${item.id}" aria-label="Decrease quantity">−</button><span>${item.quantity}</span><button type="button" data-cart-action="increase" data-item-id="${item.id}" aria-label="Increase quantity">+</button><button type="button" class="remove-cart" data-cart-action="remove" data-item-id="${item.id}">Remove</button></div></article>`; }).join("");
    document.querySelector("#cart-subtotal").textContent = money(subtotal);
    document.querySelector("#cart-total").textContent = money(subtotal);
    document.querySelector("#checkout-button").disabled = false;
  } catch (error) { container.innerHTML = `<div class="empty-state large"><p>${error.message}</p></div>`; }
}

async function updateCartItem(itemId, quantity) {
  await API.request(`/api/cart/items/${itemId}?quantity=${quantity}`, { method: "PUT" });
  renderCart();
}

document.querySelector("#cart-items")?.addEventListener("click", event => {
  const button = event.target.closest("[data-cart-action]");
  if (!button) return;
  const row = button.closest(".cart-item");
  const quantityNode = row.querySelector(".cart-controls span");
  const quantity = Number(quantityNode.textContent);
  if (button.dataset.cartAction === "remove") updateCartItem(button.dataset.itemId, 0).catch(error => notify(error.message, "error"));
  if (button.dataset.cartAction === "increase") updateCartItem(button.dataset.itemId, quantity + 1).catch(error => notify(error.message, "error"));
  if (button.dataset.cartAction === "decrease") updateCartItem(button.dataset.itemId, Math.max(0, quantity - 1)).catch(error => notify(error.message, "error"));
});
renderCart();

const checkoutModal = document.querySelector("#checkout-modal");
document.querySelector("#checkout-button")?.addEventListener("click", async () => {
  if (!checkoutModal) return;
  try {
    const addresses = await API.request("/api/addresses");
    const select = document.querySelector("#checkout-address");
    if (!addresses.length) { notify("Add a delivery address to your account first", "error"); window.location.href = "/account"; return; }
    select.innerHTML = addresses.map(address => `<option value="${address.id}">${address.label}: ${address.line1}, ${address.city}</option>`).join("");
    checkoutModal.classList.add("open"); checkoutModal.setAttribute("aria-hidden", "false");
  } catch (error) { notify(error.message, "error"); }
});
document.querySelector(".modal-close")?.addEventListener("click", () => checkoutModal?.classList.remove("open"));
document.querySelector("#checkout-form")?.addEventListener("submit", async event => {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  try {
    const order = await API.request("/api/checkout", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ address_id: Number(form.get("address_id")), payment_method: form.get("payment_method") }) });
    if (order.payment_authorization_url) window.location.href = order.payment_authorization_url;
  } catch (error) { notify(error.message, "error"); }
});

async function renderAccount() {
  if (!document.querySelector(".account-page")) return;
  if (!API.token()) { window.location.href = "/auth"; return; }
  try {
    const user = await API.request("/api/auth/me");
    document.querySelector("#profile-details").innerHTML = `<strong>${user.full_name}</strong><span>${user.email}</span><span>${user.role}</span>`;
    const addresses = await API.request("/api/addresses");
    document.querySelector("#address-list").innerHTML = addresses.length ? addresses.map(address => `<article><strong>${address.label}</strong><p>${address.recipient_name}<br>${address.line1}<br>${address.city}, ${address.state}</p></article>`).join("") : '<div class="empty-state"><p>No addresses yet.</p></div>';
    const orders = await API.request("/api/orders");
    document.querySelector("#order-list").innerHTML = orders.length ? orders.map(order => `<article class="order-card"><div><strong>${order.order_number}</strong><span>${new Date(order.created_at).toLocaleDateString()}</span></div><span class="status ${order.status}">${order.status}</span><strong>${money(order.total)}</strong></article>`).join("") : '<div class="empty-state"><p>No orders yet.</p></div>';
  } catch (error) { notify(error.message, "error"); }
}
renderAccount();

document.querySelectorAll("[data-account-tab]").forEach(button => button.addEventListener("click", () => {
  document.querySelectorAll("[data-account-tab]").forEach(item => item.classList.remove("active"));
  button.classList.add("active");
  ["profile", "addresses", "orders"].forEach(name => document.querySelector(`#account-${name}`).hidden = name !== button.dataset.accountTab);
}));

document.querySelector("#address-form")?.addEventListener("submit", async event => {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  const payload = Object.fromEntries(form);
  payload.is_default = form.get("is_default") === "on";
  try { await API.request("/api/addresses", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }); event.currentTarget.reset(); renderAccount(); notify("Address added"); } catch (error) { notify(error.message, "error"); }
});

document.querySelector("#logout-button")?.addEventListener("click", () => { localStorage.removeItem("oj_token"); window.location.href = "/"; });
