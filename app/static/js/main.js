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

function escapeHTML(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);
}

function safeImageURL(value) {
  try {
    const url = new URL(value, window.location.origin);
    return ["http:", "https:"].includes(url.protocol) ? escapeHTML(url.href) : "";
  } catch (_) { return ""; }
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


const authApp = document.querySelector("#auth-app");
if (authApp) {
  document.body.classList.add("auth-mode");
  const loginView = document.querySelector("#login-view");
  const signupView = document.querySelector("#signup-view");
  const loginForm = document.querySelector("#login-form");
  const signupForm = document.querySelector("#signup-form");
  const loginSubmit = document.querySelector("#login-submit");
  const loginId = document.querySelector("#login-identifier");
  const loginPw = document.querySelector("#login-password");
  const loginFeedback = document.querySelector("#login-feedback");
  const loginIdError = document.querySelector("#login-identifier-error");
  const loginPwError = document.querySelector("#login-password-error");
  const signupFeedback = document.querySelector("#signup-feedback");
  const signupSubmit = document.querySelector("#signup-submit");

  const setFeedback = (node, message = "", type = "") => {
    if (!node) return;
    node.textContent = message;
    node.className = `form-feedback${type ? ` ${type}` : ""}`.trim();
  };
  const setFieldError = (input, errorNode, message = "") => {
    if (errorNode) errorNode.textContent = message;
    if (input) input.classList.toggle("has-error", Boolean(message));
  };
  const clearErrors = (form) => {
    form?.querySelectorAll(".field-error").forEach((n) => { n.textContent = ""; });
    form?.querySelectorAll(".field-input").forEach((n) => n.classList.remove("has-error"));
  };

  const showView = (view, opts = {}) => {
    const next = view === "signup" ? "signup" : "login";
    const showLogin = next === "login";
    loginView?.classList.toggle("is-active", showLogin);
    signupView?.classList.toggle("is-active", !showLogin);
    if (loginView) loginView.hidden = !showLogin;
    if (signupView) signupView.hidden = showLogin;
    document.body.classList.add("auth-mode");
    if (opts.updateHash !== false) {
      const hash = showLogin ? "#login" : "#signup";
      if (window.location.hash !== hash) history.replaceState(null, "", hash);
    }
    if (opts.focus !== false) {
      const target = showLogin ? loginId : document.querySelector("#signup-contact");
      window.requestAnimationFrame(() => target?.focus({ preventScroll: true }));
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const initialFromHash = window.location.hash === "#signup" ? "signup" : (window.location.hash === "#login" ? "login" : null);
  const initialView = initialFromHash || authApp.dataset.initialView || "login";
  showView(initialView, { focus: false, updateHash: true });

  document.querySelector("#show-signup-btn")?.addEventListener("click", () => { setFeedback(loginFeedback); clearErrors(loginForm); showView("signup"); });
  document.querySelector("#show-login-btn")?.addEventListener("click", () => { setFeedback(signupFeedback); clearErrors(signupForm); showView("login"); });
  document.querySelector("#back-to-login-btn")?.addEventListener("click", () => { setFeedback(signupFeedback); clearErrors(signupForm); showView("login"); });

  const forgotBtn = document.querySelector("#forgot-password-btn");
  let forgotOpen = false;
  let resetTokenCache = "";
  const renderForgotPanel = () => {
    let panel = document.querySelector("#forgot-panel");
    if (!forgotOpen) { panel?.remove(); return; }
    if (!panel) {
      panel = document.createElement("div");
      panel.id = "forgot-panel";
      panel.className = "reset-panel";
      panel.innerHTML = `
        <p class="reset-panel-title">Reset password</p>
        <p class="reset-panel-sub">Enter your account email, username, or mobile number. If a reset token is issued (preview) or you received one via a reset link, you can set a new password here.</p>
        <div class="field-group">
          <label class="field-label" for="reset-identifier">Mobile number, username or email</label>
          <input class="field-input" id="reset-identifier" type="text" autocomplete="username" placeholder=" " />
          <p class="field-error" id="reset-identifier-error" aria-live="polite"></p>
        </div>
        <div class="reset-actions">
          <button type="button" class="btn-primary-pill" id="reset-request-btn"><span class="btn-label">Get reset token</span></button>
          <button type="button" class="btn-outline-pill" id="forgot-close-btn">Close</button>
        </div>
        <div id="reset-confirm-wrap" class="reset-confirm-wrap" hidden>
          <div class="field-group">
            <label class="field-label" for="reset-token">Reset token</label>
            <input class="field-input" id="reset-token" type="text" autocomplete="one-time-code" placeholder=" " />
            <p class="field-error" id="reset-token-error" aria-live="polite"></p>
          </div>
          <div class="field-group">
            <label class="field-label" for="reset-new-password">New password</label>
            <div class="input-password-wrap">
              <input class="field-input" id="reset-new-password" type="password" autocomplete="new-password" placeholder=" " />
              <button type="button" class="password-toggle" id="reset-password-toggle" aria-label="Show password" aria-pressed="false">
                <svg class="eye-icon eye-show" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M12 5C6.5 5 2.1 8.4 1 12c1.1 3.6 5.5 7 11 7s9.9-3.4 11-7c-1.1-3.6-5.5-7-11-7Zm0 11.5A4.5 4.5 0 1 1 16.5 12 4.5 4.5 0 0 1 12 16.5Zm0-7.2A2.7 2.7 0 1 0 14.7 12 2.7 2.7 0 0 0 12 9.3Z"/></svg>
                <svg class="eye-icon eye-hide" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M3.3 2 2 3.3l2.3 2.3C2.5 6.8 1.3 8.6.8 12c1.1 3.6 5.6 7 11.2 7 2 0 3.8-.4 5.4-1.1l3.3 3.3 1.3-1.3L3.3 2Zm8.7 14c-4.1 0-7.4-2.2-8.7-4 .6-.9 1.8-2 3.4-2.8l1.8 1.8a4.5 4.5 0 0 0 6.2 6.2l1.2 1.2c-1.2.4-2.5.6-3.9.6Zm9.8-4c-.5.8-1.3 1.7-2.4 2.5l-1.4-1.4c.8-.6 1.4-1.3 1.7-1.9-.9-1.8-4.1-4.2-8.5-4.2-.6 0-1.2.1-1.8.2L7.7 5.5c1.3-.3 2.7-.5 4.3-.5 5.6 0 10.1 3.4 11.2 7-.2.7-.7 1.7-1.4 2Z"/><path d="m10 8.4 5.6 5.6A4.5 4.5 0 0 0 10 8.4Z"/></svg>
              </button>
            </div>
            <p class="field-error" id="reset-new-password-error" aria-live="polite"></p>
          </div>
          <div class="reset-actions">
            <button type="button" class="btn-primary-pill" id="reset-confirm-btn"><span class="btn-label">Set new password</span></button>
          </div>
        </div>
        <p class="form-feedback" id="reset-feedback" role="status" aria-live="polite"></p>
      `;
      forgotBtn?.closest(".login-links")?.insertAdjacentElement("afterend", panel);
      panel.querySelector("#forgot-close-btn")?.addEventListener("click", () => { forgotOpen = false; resetTokenCache = ""; renderForgotPanel(); forgotBtn?.focus(); });
      bindPasswordToggle("reset-password-toggle", "reset-new-password");

      const resetId = panel.querySelector("#reset-identifier");
      const resetIdErr = panel.querySelector("#reset-identifier-error");
      const resetToken = panel.querySelector("#reset-token");
      const resetTokenErr = panel.querySelector("#reset-token-error");
      const resetPw = panel.querySelector("#reset-new-password");
      const resetPwErr = panel.querySelector("#reset-new-password-error");
      const resetFeedback = panel.querySelector("#reset-feedback");
      const reqBtn = panel.querySelector("#reset-request-btn");
      const confirmWrap = panel.querySelector("#reset-confirm-wrap");
      const confirmBtn = panel.querySelector("#reset-confirm-btn");

      reqBtn?.addEventListener("click", async () => {
        setFeedback(resetFeedback); setFieldError(resetId, resetIdErr, ""); setFieldError(resetToken, resetTokenErr, "");
        const identifier = resetId?.value.trim() || "";
        if (!identifier) { setFieldError(resetId, resetIdErr, "Enter your email, username, or mobile number."); return; }
        reqBtn.disabled = true; reqBtn.classList.add("is-loading"); reqBtn.querySelector(".btn-label").textContent = "Generating...";
        try {
          const res = await API.request("/api/auth/password-reset/request", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ identifier }) });
          confirmWrap.hidden = false;
          if (res?.reset_token) {
            resetTokenCache = res.reset_token;
            resetToken.value = res.reset_token;
            const link = res.reset_link ? ` Reset link: ${res.reset_link}` : "";
            setFeedback(resetFeedback, "Reset token generated. Set your new password below." + link, "success");
          } else {
            setFeedback(resetFeedback, res?.message || "If the account exists, reset instructions were sent.", "success");
          }
          resetPw?.focus();
        } catch (error) {
          setFeedback(resetFeedback, error.message || "Could not start password reset.", "error");
        } finally {
          reqBtn.disabled = false; reqBtn.classList.remove("is-loading"); reqBtn.querySelector(".btn-label").textContent = "Get reset token";
        }
      });

      confirmBtn?.addEventListener("click", async () => {
        setFeedback(resetFeedback); setFieldError(resetToken, resetTokenErr, ""); setFieldError(resetPw, resetPwErr, "");
        const token = (resetToken?.value || resetTokenCache || "").trim();
        const newPassword = resetPw?.value || "";
        let ok = true;
        if (!token) { setFieldError(resetToken, resetTokenErr, "Enter the reset token."); ok = false; }
        if (!newPassword || newPassword.length < 8) { setFieldError(resetPw, resetPwErr, "Password must be at least 8 characters."); ok = false; }
        if (!ok) return;
        confirmBtn.disabled = true; confirmBtn.classList.add("is-loading"); confirmBtn.querySelector(".btn-label").textContent = "Saving...";
        try {
          await API.request("/api/auth/password-reset/confirm", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ token, new_password: newPassword }) });
          setFeedback(resetFeedback, "Password updated. You can now log in with your new password.", "success");
          if (loginId && resetId?.value) loginId.value = resetId.value.trim();
          if (loginPw) loginPw.value = newPassword;
          syncLoginButton();
        } catch (error) {
          setFeedback(resetFeedback, error.message || "Could not reset password.", "error");
        } finally {
          confirmBtn.disabled = false; confirmBtn.classList.remove("is-loading"); confirmBtn.querySelector(".btn-label").textContent = "Set new password";
        }
      });
    }
  };
  const openForgotPanel = (prefillToken = "") => {
    forgotOpen = true;
    forgotBtn?.setAttribute("aria-expanded", "true");
    renderForgotPanel();
    if (prefillToken) {
      const tokenInput = document.querySelector("#reset-token");
      const confirmWrap = document.querySelector("#reset-confirm-wrap");
      if (confirmWrap) confirmWrap.hidden = false;
      if (tokenInput) tokenInput.value = prefillToken;
      resetTokenCache = prefillToken;
      const rf = document.querySelector("#reset-feedback");
      if (rf) { rf.className = "form-feedback is-success"; rf.textContent = "Reset token detected. Choose a new password."; }
      document.querySelector("#reset-new-password")?.focus();
    } else {
      document.querySelector("#reset-identifier")?.focus();
    }
  };

  forgotBtn?.addEventListener("click", () => {
    if (forgotOpen) {
      forgotOpen = false;
      forgotBtn.setAttribute("aria-expanded", "false");
      renderForgotPanel();
      return;
    }
    openForgotPanel();
  });

  // Support reset links like /login?reset_token=... or /login#reset-token=...
  const params = new URLSearchParams(window.location.search);
  const hashParams = new URLSearchParams(window.location.hash.replace(/^#/, ""));
  const urlResetToken = (params.get("reset_token") || hashParams.get("reset-token") || "").trim();
  if (urlResetToken) {
    showView("login", { focus: false, updateHash: false });
    openForgotPanel(urlResetToken);
  }

  window.addEventListener("hashchange", () => {
    if (window.location.hash === "#signup") showView("signup", { updateHash: false });
    if (window.location.hash === "#login") showView("login", { updateHash: false });
  });

  // Password toggles
  const bindPasswordToggle = (buttonId, inputId) => {
    const btn = document.getElementById(buttonId);
    const input = document.getElementById(inputId);
    if (!btn || !input) return;
    btn.addEventListener("click", () => {
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.setAttribute("aria-pressed", String(show));
      btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
    });
  };
  bindPasswordToggle("login-password-toggle", "login-password");
  bindPasswordToggle("signup-password-toggle", "signup-password");

  // Login button state
  const syncLoginButton = () => {
    const ok = Boolean(loginId?.value.trim()) && Boolean(loginPw?.value);
    if (loginSubmit) {
      loginSubmit.disabled = !ok;
      loginSubmit.setAttribute("aria-disabled", String(!ok));
    }
  };
  ["input", "change"].forEach((evt) => {
    loginId?.addEventListener(evt, syncLoginButton);
    loginPw?.addEventListener(evt, syncLoginButton);
  });
  syncLoginButton();

  // Birthday selects
  const monthSel = document.querySelector("#birth-month");
  const daySel = document.querySelector("#birth-day");
  const yearSel = document.querySelector("#birth-year");
  const months = ["January","February","March","April","May","June","July","August","September","October","November","December"];
  const populateBirthday = () => {
    if (!monthSel || !daySel || !yearSel) return;
    months.forEach((name, i) => {
      const opt = document.createElement("option");
      opt.value = String(i + 1);
      opt.textContent = name;
      monthSel.appendChild(opt);
    });
    const currentYear = new Date().getFullYear();
    for (let y = currentYear; y >= currentYear - 120; y -= 1) {
      const opt = document.createElement("option");
      opt.value = String(y);
      opt.textContent = String(y);
      yearSel.appendChild(opt);
    }
    const updateDays = () => {
      const month = Number(monthSel.value);
      const year = Number(yearSel.value) || 2001;
      const daysInMonth = month ? new Date(year, month, 0).getDate() : 31;
      const prev = daySel.value;
      daySel.innerHTML = '<option value="">Day</option>';
      for (let d = 1; d <= daysInMonth; d += 1) {
        const opt = document.createElement("option");
        opt.value = String(d);
        opt.textContent = String(d);
        daySel.appendChild(opt);
      }
      if (prev && Number(prev) <= daysInMonth) daySel.value = prev;
    };
    monthSel.addEventListener("change", updateDays);
    yearSel.addEventListener("change", updateDays);
    updateDays();
  };
  populateBirthday();

  const birthdayError = document.querySelector("#signup-birthday-error");
  document.querySelector("#birthday-help-btn")?.addEventListener("click", (e) => {
    const btn = e.currentTarget;
    const tip = document.querySelector("#birthday-tooltip");
    const open = btn.getAttribute("aria-expanded") === "true";
    btn.setAttribute("aria-expanded", String(!open));
    tip?.classList.toggle("is-visible", !open);
  });
  document.querySelector("#contact-info-btn")?.addEventListener("click", () => {
    const el = document.querySelector("#signup-contact-error");
    if (el) {
      el.textContent = "We use your contact info to help you sign in, secure your account, and send important account notifications.";
      setTimeout(() => { if (el.textContent && el.textContent.startsWith("We use your contact info")) el.textContent = ""; }, 5000);
    }
  });
  document.querySelectorAll("[data-placeholder-link]").forEach((a) => {
    a.addEventListener("click", (e) => {
      e.preventDefault();
      const key = a.getAttribute("data-placeholder-link");
      const msg = key === "terms" ? "Terms page will be available soon."
        : key === "privacy" ? "Privacy Policy page will be available soon."
        : key === "cookies" ? "Cookies Policy page will be available soon."
        : key === "learn-more" ? "More details about contact information will be available soon."
        : "This link will be available soon.";
      setFeedback(signupFeedback, msg);
    });
  });

  // Username hint + availability check
  const usernameInput = document.querySelector("#signup-username");
  const usernameHint = document.querySelector("#signup-username-hint");
  const usernameError = document.querySelector("#signup-username-error");
  let usernameTimer = null;
  let usernameAvailable = false;
  const validateUsernameFormat = () => {
    if (!usernameInput || !usernameHint) return false;
    const v = usernameInput.value.trim();
    usernameHint.className = "field-hint";
    usernameInput.classList.remove("has-error");
    if (usernameError) usernameError.textContent = "";
    usernameAvailable = false;
    if (!v) { usernameHint.textContent = "Use letters, numbers, periods, or underscores."; return false; }
    if (v.length < 3) { usernameHint.textContent = "Username must be at least 3 characters."; usernameHint.classList.add("error"); return false; }
    if (!/^[A-Za-z0-9._]+$/.test(v)) { usernameHint.textContent = "Use only letters, numbers, periods, or underscores."; usernameHint.classList.add("error"); return false; }
    usernameHint.textContent = "Checking availability...";
    return true;
  };
  const checkUsernameAvailability = async () => {
    if (!usernameInput || !usernameHint) return false;
    const v = usernameInput.value.trim();
    if (!validateUsernameFormat()) return false;
    try {
      const data = await API.request(`/api/auth/username-available?username=${encodeURIComponent(v)}`);
      // Ignore stale response if user typed more
      if (usernameInput.value.trim() !== v) return false;
      if (data.available) {
        usernameHint.textContent = "Username is available.";
        usernameHint.className = "field-hint success";
        usernameAvailable = true;
        return true;
      }
      usernameHint.textContent = data.reason || "That username is already taken.";
      usernameHint.className = "field-hint error";
      usernameAvailable = false;
      return false;
    } catch (err) {
      if (usernameInput.value.trim() !== v) return false;
      usernameHint.textContent = "Could not check username right now. You can still submit.";
      usernameHint.className = "field-hint";
      // Don't hard-block on transient network issue; server will enforce uniqueness.
      usernameAvailable = true;
      return true;
    }
  };
  const validateUsername = () => validateUsernameFormat();
  usernameInput?.addEventListener("input", () => {
    validateUsernameFormat();
    window.clearTimeout(usernameTimer);
    usernameTimer = window.setTimeout(checkUsernameAvailability, 350);
  });
  usernameInput?.addEventListener("blur", () => { window.clearTimeout(usernameTimer); checkUsernameAvailability(); });

  // Login submit
  loginForm?.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(loginForm);
    setFeedback(loginFeedback);
    const identifier = loginId?.value.trim() || "";
    const password = loginPw?.value || "";
    let ok = true;
    if (!identifier) { setFieldError(loginId, loginIdError, "Enter your mobile number, username, or email."); ok = false; }
    if (!password) { setFieldError(loginPw, loginPwError, "Enter your password."); ok = false; }
    if (!ok) { syncLoginButton(); return; }

    if (loginSubmit) { loginSubmit.disabled = true; loginSubmit.classList.add("is-loading"); }
    const label = loginSubmit?.querySelector(".btn-label");
    if (label) label.textContent = "Logging in...";
    try {
      const data = await API.request("/api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ identifier, password }) });
      localStorage.setItem("oj_token", data.access_token);
      const user = await API.request("/api/auth/me");
      window.location.href = user.role === "admin" ? "/admin" : user.role === "vendor" ? "/vendor" : "/account";
    } catch (error) {
      setFeedback(loginFeedback, error.message || "Could not sign in. Please try again.", "error");
      setFieldError(loginPw, loginPwError, " ");
      setFieldError(loginId, loginIdError, "Check your details and try again.");
    } finally {
      if (loginSubmit) { loginSubmit.classList.remove("is-loading"); syncLoginButton(); }
      if (label) label.textContent = "Log in";
    }
  });

  // Signup submit
  const contactInput = document.querySelector("#signup-contact");
  const contactError = document.querySelector("#signup-contact-error");
  const passwordInput = document.querySelector("#signup-password");
  const passwordError = document.querySelector("#signup-password-error");
  const nameInput = document.querySelector("#signup-name");
  const nameError = document.querySelector("#signup-name-error");

  const isEmail = (v) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v);
  const isPhone = (v) => /^\+?[0-9\s\-()]{7,20}$/.test(v);

  signupForm?.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(signupForm);
    setFeedback(signupFeedback);
    if (birthdayError) birthdayError.textContent = "";

    const contact = contactInput?.value.trim() || "";
    const password = passwordInput?.value || "";
    const fullName = nameInput?.value.trim() || "";
    const username = usernameInput?.value.trim() || "";
    const month = monthSel?.value || "";
    const day = daySel?.value || "";
    const year = yearSel?.value || "";

    let ok = true;
    if (!contact) { setFieldError(contactInput, contactError, "Enter a mobile number or email address."); ok = false; }
    else if (!isEmail(contact) && !isPhone(contact)) { setFieldError(contactInput, contactError, "Enter a valid email address or mobile number."); ok = false; }

    if (!password) { setFieldError(passwordInput, passwordError, "Enter a password."); ok = false; }
    else if (password.length < 8) { setFieldError(passwordInput, passwordError, "Password must be at least 8 characters."); ok = false; }

    if (!month || !day || !year) { if (birthdayError) birthdayError.textContent = "Select your full birthday."; ok = false; }
    else {
      const birthDate = new Date(Number(year), Number(month) - 1, Number(day));
      const now = new Date();
      const minAgeDate = new Date(now.getFullYear() - 13, now.getMonth(), now.getDate());
      if (birthDate > now) { if (birthdayError) birthdayError.textContent = "Birthday can't be in the future."; ok = false; }
      else if (birthDate > minAgeDate) { if (birthdayError) birthdayError.textContent = "You must be at least 13 years old to create an account."; ok = false; }
    }

    if (!fullName) { setFieldError(nameInput, nameError, "Enter your full name."); ok = false; }
    else if (fullName.length < 2) { setFieldError(nameInput, nameError, "Enter your full name."); ok = false; }

    if (!username) { setFieldError(usernameInput, usernameError, "Choose a username."); ok = false; }
    else if (!validateUsernameFormat()) { setFieldError(usernameInput, usernameError, "Enter a valid username."); ok = false; }
    else if (!usernameAvailable) {
      // do a last availability check before submit
      const available = await checkUsernameAvailability();
      if (!available) { setFieldError(usernameInput, usernameError, usernameHint?.textContent || "That username is not available."); ok = false; }
    }

    if (!ok) return;

    // Map contact field (email or mobile number)
    const payload = { full_name: fullName, password, username };
    if (month && day && year) {
      const iso = `${year}-${String(month).padStart(2,'0')}-${String(day).padStart(2,'0')}T00:00:00`;
      payload.birthday = iso;
    }
    if (isEmail(contact)) {
      payload.email = contact.toLowerCase();
    } else {
      payload.phone = contact.replace(/[^\d+]/g, "");
    }

    if (signupSubmit) { signupSubmit.disabled = true; signupSubmit.classList.add("is-loading"); }
    const label = signupSubmit?.querySelector(".btn-label");
    if (label) label.textContent = "Submitting...";
    try {
      await API.request("/api/auth/register", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      signupForm.reset();
      if (monthSel) monthSel.value = "";
      if (daySel) daySel.value = "";
      if (yearSel) yearSel.value = "";
      // rebuild days to default 31
      if (daySel) {
        daySel.innerHTML = '<option value="">Day</option>';
        for (let d = 1; d <= 31; d += 1) {
          const opt = document.createElement("option"); opt.value = String(d); opt.textContent = String(d); daySel.appendChild(opt);
        }
      }
      usernameAvailable = false;
      if (usernameHint) { usernameHint.className = "field-hint"; usernameHint.textContent = "Use letters, numbers, periods, or underscores."; }
      setFeedback(signupFeedback, "Account created. You can now log in.", "success");
      showView("login");
      if (loginId) loginId.value = payload.email || payload.phone || payload.username || "";
      syncLoginButton();
      setFeedback(loginFeedback, "Account created successfully. Log in with your email, username, or mobile number.", "success");
    } catch (error) {
      setFeedback(signupFeedback, error.message || "Could not create your account.", "error");
    } finally {
      if (signupSubmit) { signupSubmit.disabled = false; signupSubmit.classList.remove("is-loading"); }
      if (label) label.textContent = "Submit";
    }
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
    container.innerHTML = cart.items.map(item => { subtotal += Number(item.product.price) * item.quantity; const name = escapeHTML(item.product.name); const image = item.product.images?.[0]?.image_url; const imageURL = safeImageURL(image); return `<article class="cart-item"><div class="cart-item-image">${imageURL ? `<img src="${imageURL}" alt="${name}">` : `<span>${name.slice(0, 1)}</span>`}</div><div class="cart-item-info"><p>${escapeHTML(item.product.vendor.business_name)}</p><h3>${name}</h3><strong>${money(item.product.price)}</strong></div><div class="cart-controls"><button type="button" data-cart-action="decrease" data-item-id="${item.id}" aria-label="Decrease quantity">−</button><span>${item.quantity}</span><button type="button" data-cart-action="increase" data-item-id="${item.id}" aria-label="Increase quantity">+</button><button type="button" class="remove-cart" data-cart-action="remove" data-item-id="${item.id}">Remove</button></div></article>`; }).join("");
    document.querySelector("#cart-subtotal").textContent = money(subtotal);
    document.querySelector("#cart-total").textContent = money(subtotal);
    document.querySelector("#checkout-button").disabled = false;
  } catch (error) { container.innerHTML = `<div class="empty-state large"><p>${escapeHTML(error.message)}</p></div>`; }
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
    const paymentSelect = document.querySelector('#checkout-form select[name="payment_method"]');
    const { methods } = await API.request("/api/payments/methods");
    paymentSelect.innerHTML = methods.map(method => `<option value="${escapeHTML(method)}">${method === "paystack" ? "Paystack" : "Flutterwave"}</option>`).join("");
    paymentSelect.disabled = methods.length === 0;
    if (!methods.length) { notify("Online payment is not configured yet", "error"); return; }
    if (!addresses.length) { notify("Add a delivery address to your account first", "error"); window.location.href = "/account"; return; }
    select.innerHTML = addresses.map(address => `<option value="${address.id}">${escapeHTML(address.label)}: ${escapeHTML(address.line1)}, ${escapeHTML(address.city)}</option>`).join("");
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
    const paymentState = new URLSearchParams(window.location.search).get("payment");
    const paymentMessage = paymentState === "verified" ? '<p class="status confirmed">Payment confirmed. Your order is being processed.</p>' : paymentState === "failed" ? '<p class="status cancelled">Payment could not be confirmed. Check your order status or contact support.</p>' : "";
    const contact = user.email || user.phone || user.username || "No contact info";
    document.querySelector("#profile-details").innerHTML = `${paymentMessage}<strong>${escapeHTML(user.full_name)}</strong><span>${escapeHTML(contact)}</span><span>${escapeHTML(user.role)}</span>${user.role === "vendor" ? '<a class="button button-secondary dark-button" href="/vendor">Open vendor dashboard</a>' : user.role === "admin" ? '<a class="button button-secondary dark-button" href="/admin">Open admin dashboard</a>' : ""}`;
    const addresses = await API.request("/api/addresses");
    document.querySelector("#address-list").innerHTML = addresses.length ? addresses.map(address => `<article><strong>${escapeHTML(address.label)}</strong><p>${escapeHTML(address.recipient_name)}<br>${escapeHTML(address.line1)}<br>${escapeHTML(address.city)}, ${escapeHTML(address.state)}</p></article>`).join("") : '<div class="empty-state"><p>No addresses yet.</p></div>';
    const orders = await API.request("/api/orders");
    document.querySelector("#order-list").innerHTML = orders.length ? orders.map(order => `<article class="order-card"><div><strong>${escapeHTML(order.order_number)}</strong><span>${new Date(order.created_at).toLocaleDateString()}</span></div><span class="status ${escapeHTML(order.status)}">${escapeHTML(order.status)}</span><strong>${money(order.total)}</strong></article>`).join("") : '<div class="empty-state"><p>No orders yet.</p></div>';
  } catch (error) { notify(error.message, "error"); }
}
renderAccount();

async function initializeAdminDashboard() {
  if (!document.querySelector(".dashboard-page") || !document.querySelector("[data-admin-tab]")) return;
  const showError = error => notify(error.message, "error");
  const load = async (url, target, render) => {
    const node = document.querySelector(target);
    if (!node) return [];
    try { const data = await API.request(url); node.innerHTML = render(data); return data; }
    catch (error) { node.innerHTML = `<p>${escapeHTML(error.message)}</p>`; throw error; }
  };
  const loadStats = () => load("/api/admin/stats", "#admin-stats", data => Object.entries(data).map(([key, value]) => `<article class="stat-card"><span>${escapeHTML(key.replaceAll("_", " "))}</span><strong>${key === "revenue" ? money(value) : escapeHTML(value)}</strong></article>`).join(""));
  const loadUsers = () => load("/api/admin/users", "#admin-user-list", users => users.map(user => `<article class="dashboard-row"><div><strong>${escapeHTML(user.full_name)}</strong><span>${escapeHTML(user.email || user.phone || user.username || "No contact")} · ${escapeHTML(user.role)}</span></div><button class="button button-secondary" data-user-id="${user.id}" data-active="${user.is_active}">${user.is_active ? "Deactivate" : "Reactivate"}</button></article>`).join("") || "<p>No users yet.</p>");
  const loadVendors = () => load("/api/admin/vendors", "#admin-vendor-list", vendors => vendors.map(vendor => `<article class="dashboard-row"><div><strong>${escapeHTML(vendor.business_name)}</strong><span>${escapeHTML(vendor.slug)} · ${escapeHTML(vendor.status)}</span></div><select data-vendor-id="${vendor.id}" aria-label="Vendor status"><option value="pending" ${vendor.status === "pending" ? "selected" : ""}>Pending</option><option value="approved" ${vendor.status === "approved" ? "selected" : ""}>Approved</option><option value="suspended" ${vendor.status === "suspended" ? "selected" : ""}>Suspended</option></select></article>`).join("") || "<p>No vendor applications yet.</p>");
  const loadProducts = () => load("/api/admin/products", "#admin-product-list", products => products.map(product => `<article class="dashboard-row"><div><strong>${escapeHTML(product.name)}</strong><span>${escapeHTML(product.vendor)} · ${money(product.price)} · ${product.stock_quantity} in stock</span></div><button class="button button-secondary" data-admin-product-id="${product.id}" data-active="${product.is_active}">${product.is_active ? "Deactivate" : "Reactivate"}</button></article>`).join("") || "<p>No products yet.</p>");
  const loadCategories = () => load("/api/categories", "#admin-category-list", categories => categories.map(category => `<article class="dashboard-row"><span>${escapeHTML(category.name)}</span><button class="button button-secondary" data-category-id="${category.id}">Delete</button></article>`).join("") || "<p>No categories yet.</p>");
  const loadOrders = () => load("/api/admin/orders", "#admin-order-list", orders => orders.map(order => `<article class="dashboard-row"><div><strong>${escapeHTML(order.order_number)}</strong><span>${escapeHTML(order.status)}</span></div><strong>${money(order.total)}</strong></article>`).join("") || "<p>No orders yet.</p>");
  const loaders = { overview: loadStats, users: loadUsers, vendors: loadVendors, products: loadProducts, categories: loadCategories, orders: loadOrders };
  document.querySelectorAll("[data-admin-tab]").forEach(button => button.addEventListener("click", () => {
    document.querySelectorAll("[data-admin-tab]").forEach(tab => tab.classList.toggle("active", tab === button));
    ["overview", "users", "vendors", "products", "categories", "orders"].forEach(name => { const section = document.querySelector(`#admin-${name}`); if (section) section.hidden = name !== button.dataset.adminTab; });
    loaders[button.dataset.adminTab]?.().catch(showError);
  }));
  document.querySelector("#admin-vendor-list")?.addEventListener("change", async event => {
    const select = event.target.closest("[data-vendor-id]"); if (!select) return;
    try { await API.request(`/api/admin/vendors/${select.dataset.vendorId}/status?status=${select.value}`, { method: "PATCH" }); notify("Vendor status updated"); await loadStats(); }
    catch (error) { showError(error); await loadVendors(); }
  });
  document.querySelector("#admin-user-list")?.addEventListener("click", async event => {
    const button = event.target.closest("[data-user-id]"); if (!button) return;
    try { await API.request(`/api/admin/users/${button.dataset.userId}/active?is_active=${button.dataset.active !== "true"}`, { method: "PATCH" }); await loadUsers(); }
    catch (error) { showError(error); }
  });
  document.querySelector("#admin-category-list")?.addEventListener("click", async event => {
    const button = event.target.closest("[data-category-id]"); if (!button) return;
    try { await API.request(`/api/admin/categories/${button.dataset.categoryId}`, { method: "DELETE" }); await loadCategories(); }
    catch (error) { showError(error); }
  });
  document.querySelector("#admin-product-list")?.addEventListener("click", async event => {
    const button = event.target.closest("[data-admin-product-id]"); if (!button) return;
    try { await API.request(`/api/admin/products/${button.dataset.adminProductId}/active?is_active=${button.dataset.active !== "true"}`, { method: "PATCH" }); await loadProducts(); }
    catch (error) { showError(error); }
  });
  document.querySelector("#admin-category-form")?.addEventListener("submit", async event => {
    event.preventDefault(); const name = new FormData(event.currentTarget).get("name");
    try { await API.request(`/api/categories?name=${encodeURIComponent(name)}`, { method: "POST" }); event.currentTarget.reset(); await loadCategories(); }
    catch (error) { showError(error); }
  });
  const requestedTab = window.location.hash.slice(1);
  if (["products", "vendors", "categories"].includes(requestedTab)) {
    document.querySelector(`[data-admin-tab="${requestedTab}"]`)?.click();
  }
  try { await loadStats(); } catch (error) { showError(error); }
}

async function initializeVendorDashboard() {
  if (!document.querySelector(".dashboard-page")) return;
  const run = async action => { try { await action(); } catch (error) { notify(error.message, "error"); } };
  document.querySelector("#vendor-create-form")?.addEventListener("submit", event => run(async () => {
    event.preventDefault(); const payload = Object.fromEntries(new FormData(event.currentTarget));
    await API.request("/api/vendors", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    window.location.reload();
  }));
  if (document.querySelector("#vendor-create-form")) return;
  if (!document.querySelector("[data-vendor-tab]")) return;
  const vendor = await API.request("/api/vendors/me");
  const title = document.querySelector("#vendor-dashboard-title");
  title.textContent = vendor.business_name;
  const loadProducts = async () => {
    const products = await API.request(`/api/products?vendor_id=${vendor.id}`);
    document.querySelector("#vendor-product-list").innerHTML = products.map(product => `<article class="dashboard-row"><div><strong>${escapeHTML(product.name)}</strong><span>${money(product.price)} · ${product.stock_quantity} in stock</span></div><button class="button button-secondary" data-product-id="${product.id}">Deactivate</button></article>`).join("") || "<p>No products yet.</p>";
    document.querySelector("#vendor-stats").innerHTML = `<article class="stat-card"><span>Store status</span><strong>${escapeHTML(vendor.status)}</strong></article><article class="stat-card"><span>Products</span><strong>${products.length}</strong></article>`;
  };
  const loadOrders = async () => {
    const orders = await API.request("/api/vendor/orders");
    const render = items => items.map(order => { const status = order.fulfillment_status || order.status; const next = { confirmed: "processing", processing: "shipped", shipped: "delivered" }[status]; return `<article class="dashboard-row"><div><strong>${escapeHTML(order.order_number)}</strong><span>${escapeHTML(status)} · ${order.items.map(item => `${item.quantity} × ${escapeHTML(item.name || item.product?.name || "item")}`).join(", ")}</span></div>${next ? `<button class="button button-secondary" data-order-id="${order.id}" data-next-status="${next}">Mark ${next}</button>` : `<strong>${money(order.total)}</strong>`}</article>`; }).join("") || "<p>No incoming orders.</p>";
    document.querySelector("#vendor-order-list").innerHTML = render(orders);
    document.querySelector("#vendor-order-preview").innerHTML = render(orders.slice(0, 3));
  };
  const categories = await API.request("/api/categories");
  document.querySelector("#vendor-category").innerHTML = categories.map(category => `<option value="${category.id}">${escapeHTML(category.name)}</option>`).join("");
  const profileForm = document.querySelector("#vendor-store-form");
  for (const [key, value] of Object.entries(vendor)) { if (profileForm.elements[key]) profileForm.elements[key].value = value ?? ""; }
  document.querySelectorAll("[data-vendor-tab]").forEach(button => button.addEventListener("click", () => {
    document.querySelectorAll("[data-vendor-tab]").forEach(tab => tab.classList.toggle("active", tab === button));
    ["overview", "products", "orders", "store"].forEach(name => { const section = document.querySelector(`#vendor-${name}`); if (section) section.hidden = name !== button.dataset.vendorTab; });
    if (button.dataset.vendorTab === "overview" || button.dataset.vendorTab === "products") run(loadProducts);
    if (button.dataset.vendorTab === "overview" || button.dataset.vendorTab === "orders") run(loadOrders);
  }));
  document.querySelector("#show-product-form")?.addEventListener("click", () => { document.querySelector("#vendor-product-form").hidden = false; });
  document.querySelector("#vendor-product-form")?.addEventListener("submit", event => run(async () => {
    event.preventDefault(); const form = new FormData(event.currentTarget); const payload = Object.fromEntries(form);
    payload.category_id = Number(payload.category_id); payload.price = Number(payload.price); payload.stock_quantity = Number(payload.stock_quantity);
    await API.request("/api/products", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    event.currentTarget.reset(); notify("Product added"); await loadProducts();
  }));
  document.querySelector("#vendor-product-list")?.addEventListener("click", event => run(async () => {
    const button = event.target.closest("[data-product-id]"); if (!button) return;
    await API.request(`/api/products/${button.dataset.productId}`, { method: "DELETE" }); await loadProducts();
  }));
  document.querySelector("#vendor-order-list")?.addEventListener("click", event => run(async () => {
    const button = event.target.closest("[data-order-id]"); if (!button) return;
    await API.request(`/api/orders/${button.dataset.orderId}/status`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: button.dataset.nextStatus }) });
    await loadOrders();
  }));
  profileForm?.addEventListener("submit", event => run(async () => {
    event.preventDefault(); const payload = Object.fromEntries(new FormData(event.currentTarget));
    await API.request("/api/vendors/me", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    notify("Store profile saved");
  }));
  if (vendor.status !== "approved") { document.querySelector("#show-product-form").disabled = true; notify("Your store application is awaiting approval", "error"); }
  await loadProducts(); await loadOrders();
}

if (document.querySelector("[data-admin-tab]")) initializeAdminDashboard().catch(error => notify(error.message, "error"));
if (document.querySelector("[data-vendor-tab]")) initializeVendorDashboard().catch(error => notify(error.message, "error"));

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

document.querySelector("#logout-button")?.addEventListener("click", async () => {
  try { await API.request("/api/auth/logout", { method: "POST" }); } catch (_) {}
  localStorage.removeItem("oj_token");
  window.location.href = "/";
});
