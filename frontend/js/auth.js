import { api } from './api.js?v=20261129d';

function _getCookie(name) {
  try {
    const match = document.cookie.match(new RegExp('(?:^|; )' + name + '=([^;]*)'));
    return match ? decodeURIComponent(match[1]) : null;
  } catch (_) {
    return null;
  }
}

function setAuthInlineBanner(message = '', type = 'error') {
  const banner = document.getElementById('auth-error-banner');
  if (!banner) return;
  if (!message) {
    banner.style.display = 'none';
    banner.textContent = '';
    return;
  }
  banner.style.display = 'block';
  banner.textContent = message;
  if (type === 'success') {
    banner.style.background = 'rgba(16, 185, 129, 0.16)';
    banner.style.borderColor = 'rgba(16, 185, 129, 0.5)';
    banner.style.color = '#6EE7B7';
  } else {
    banner.style.background = 'rgba(239, 68, 68, 0.16)';
    banner.style.borderColor = 'rgba(239, 68, 68, 0.55)';
    banner.style.color = '#FCA5A5';
  }
}

export function showToast(message, type = 'info') {
  // Top-layer <dialog open> renders above document.body backdrop; mount toasts inside open dialog when present
  const openDialog = document.querySelector('dialog[open]');
  const targetParent = openDialog || document.body;

  let container = document.getElementById('toast-container');
  if (!container) {
    container = document.createElement('div');
    container.id = 'toast-container';
    container.className = 'toast-container';
    targetParent.appendChild(container);
  } else if (container.parentElement !== targetParent) {
    targetParent.appendChild(container);
  }

  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;
  toast.innerHTML = `<span>${message}</span>`;
  container.appendChild(toast);

  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateX(100%)';
    toast.style.transition = 'all 0.3s ease';
    setTimeout(() => toast.remove(), 300);
  }, 4000);
}

export function checkAuth() {
  let token = api.getToken();
  if (!token) {
    const cookieToken = _getCookie('access_token');
    if (cookieToken) {
      localStorage.setItem('token', cookieToken);
      token = cookieToken;
    }
  } else {
    try {
      document.cookie = `access_token=${encodeURIComponent(token)}; path=/; max-age=1209600; samesite=lax`;
    } catch (_) {}
  }

  const path = window.location.pathname;
  const isShowcase = path === '/showcase' || path.endsWith('showcase.html');
  const isLoginPage = path.endsWith('login.html') || path.endsWith('login.htm') || path === '/login' || isShowcase;

  if (!token && !isLoginPage) {
    window.location.href = '/login.html';
  } else if (token && isLoginPage && !isShowcase) {
    window.location.href = '/index.html';
  }
}

export function initAuthForms() {
  const loginForm = document.getElementById('login-form');
  const registerForm = document.getElementById('register-form');
  const resetForm = document.getElementById('reset-form');
  const tabLogin = document.getElementById('tab-login');
  const tabRegister = document.getElementById('tab-register');
  const openResetLink = document.getElementById('btn-show-reset');
  const backLoginLink = document.getElementById('btn-back-login');

  // Pre-fill last used account email for frictionless sign-in
  const savedEmail = localStorage.getItem('last_email');
  const loginEmailInput = document.getElementById('login-email');
  if (savedEmail && loginEmailInput && !loginEmailInput.value) {
    loginEmailInput.value = savedEmail;
  }

  const showMode = (mode) => {
    setAuthInlineBanner('');
    if (loginForm) loginForm.style.display = mode === 'login' ? 'block' : 'none';
    if (registerForm) registerForm.style.display = mode === 'register' ? 'block' : 'none';
    if (resetForm) resetForm.style.display = mode === 'reset' ? 'block' : 'none';
    if (tabLogin && tabRegister) {
      tabLogin.classList.toggle('active', mode !== 'register');
      tabRegister.classList.toggle('active', mode === 'register');
    }
  };

  if (tabLogin && tabRegister) {
    tabLogin.addEventListener('click', () => showMode('login'));
    tabRegister.addEventListener('click', () => showMode('register'));
  }

  if (openResetLink) {
    openResetLink.addEventListener('click', (e) => {
      e.preventDefault();
      const resetEmail = document.getElementById('reset-email');
      if (resetEmail && loginEmailInput && loginEmailInput.value.trim()) {
        resetEmail.value = loginEmailInput.value.trim();
      }
      showMode('reset');
    });
  }

  if (backLoginLink) {
    backLoginLink.addEventListener('click', (e) => {
      e.preventDefault();
      showMode('login');
    });
  }

  if (loginForm) {
    loginForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      setAuthInlineBanner('');
      const email = document.getElementById('login-email').value.trim();
      const password = document.getElementById('login-password').value;
      const submitBtn = loginForm.querySelector('button[type="submit"]');

      try {
        submitBtn.disabled = true;
        submitBtn.textContent = 'Signing in...';
        const res = await api.login(email, password);
        api.setToken(res.access_token);
        localStorage.setItem('user', JSON.stringify(res.user));
        localStorage.setItem('last_email', res.user.email);
        setAuthInlineBanner(`Welcome back, ${res.user.full_name}! Opening studio...`, 'success');
        showToast('Login successful! Redirecting...', 'success');
        setTimeout(() => window.location.href = '/index.html', 600);
      } catch (err) {
        setAuthInlineBanner(err.message, 'error');
        showToast(err.message, 'error');
        submitBtn.disabled = false;
        submitBtn.textContent = 'Sign In to Studio';
      }
    });
  }

  if (registerForm) {
    registerForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      setAuthInlineBanner('');
      const fullName = document.getElementById('reg-name').value;
      const email = document.getElementById('reg-email').value.trim();
      const password = document.getElementById('reg-password').value;
      const currency = document.getElementById('reg-currency').value;
      const submitBtn = registerForm.querySelector('button[type="submit"]');

      try {
        submitBtn.disabled = true;
        submitBtn.textContent = 'Creating account...';
        const res = await api.register({ full_name: fullName, email, password, currency });
        api.setToken(res.access_token);
        localStorage.setItem('user', JSON.stringify(res.user));
        localStorage.setItem('last_email', res.user.email);
        setAuthInlineBanner('Account created! Entering studio...', 'success');
        showToast('Account created successfully! Redirecting...', 'success');
        setTimeout(() => window.location.href = '/index.html', 600);
      } catch (err) {
        setAuthInlineBanner(err.message, 'error');
        showToast(err.message, 'error');
        submitBtn.disabled = false;
        submitBtn.textContent = 'Create Account';
      }
    });
  }

  if (resetForm) {
    resetForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      setAuthInlineBanner('');
      const email = document.getElementById('reset-email').value.trim();
      const newPassword = document.getElementById('reset-new-password').value;
      const submitBtn = resetForm.querySelector('button[type="submit"]');

      try {
        submitBtn.disabled = true;
        submitBtn.textContent = 'Resetting password...';
        const res = await api.resetPassword(email, newPassword);
        api.setToken(res.access_token);
        localStorage.setItem('user', JSON.stringify(res.user));
        localStorage.setItem('last_email', res.user.email);
        setAuthInlineBanner(`Password updated for ${res.user.email}! Entering studio...`, 'success');
        showToast('Password reset & signed in!', 'success');
        setTimeout(() => window.location.href = '/index.html', 600);
      } catch (err) {
        setAuthInlineBanner(err.message, 'error');
        showToast(err.message, 'error');
        submitBtn.disabled = false;
        submitBtn.textContent = 'Reset Password & Sign In';
      }
    });
  }
}

export function initLogout() {
  const logoutBtn = document.getElementById('logout-btn');
  if (logoutBtn) {
    logoutBtn.addEventListener('click', () => {
      api.clearAuth();
      showToast('Logged out successfully.', 'info');
      setTimeout(() => window.location.href = '/login.html', 500);
    });
  }
}
