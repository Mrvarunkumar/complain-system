function showBanner(type, message) {
  const errorEl = document.getElementById('errorBanner');
  const successEl = document.getElementById('successBanner');
  if (errorEl) errorEl.style.display = 'none';
  if (successEl) successEl.style.display = 'none';
  const el = type === 'error' ? errorEl : successEl;
  if (el) {
    el.textContent = message;
    el.style.display = 'block';
    el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }
}

function setButtonLoading(button, loading, loadingText = 'Please wait…') {
  if (!button) return;
  if (loading) {
    button.dataset.originalText = button.textContent;
    button.textContent = loadingText;
    button.disabled = true;
  } else {
    button.textContent = button.dataset.originalText || button.textContent;
    button.disabled = false;
  }
}

/* ---------------------------------------------------------------- Login page */
function setupLoginPage() {
  const form = document.getElementById('loginForm');
  if (!form) return;

  // Already logged in? Go straight to the right dashboard.
  const existing = getCurrentUser();
  if (existing && getToken()) {
    window.location.href = roleHomePage(existing.role);
    return;
  }

  const mailSlot = document.getElementById('mailIconSlot');
  if (mailSlot) mailSlot.innerHTML = icon('mail');

  const toggleBtn = document.getElementById('togglePassword');
  const passwordInput = document.getElementById('password');
  if (toggleBtn) {
    toggleBtn.innerHTML = icon('eye');
    toggleBtn.addEventListener('click', () => {
      const show = passwordInput.type === 'password';
      passwordInput.type = show ? 'text' : 'password';
      toggleBtn.innerHTML = icon(show ? 'eye-off' : 'eye');
      toggleBtn.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
    });
  }

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const email = document.getElementById('email').value.trim();
    const password = document.getElementById('password').value;
    const submitBtn = document.getElementById('loginSubmit');
    setButtonLoading(submitBtn, true, 'Logging in…');
    try {
      const data = await apiFetch('/auth/login', { method: 'POST', body: { email, password } });
      setSession(data.access_token, data.user);
      showToast(`Welcome back, ${data.user.full_name.split(' ')[0]}!`, 'success');
      window.location.href = roleHomePage(data.user.role);
    } catch (err) {
      showBanner('error', err.message || 'Login failed. Please try again.');
    } finally {
      setButtonLoading(submitBtn, false);
    }
  });

  const forgotLink = document.getElementById('forgotLink');
  const forgotForm = document.getElementById('forgotForm');
  const backToLogin = document.getElementById('backToLogin');
  if (forgotLink && forgotForm) {
    forgotLink.addEventListener('click', (e) => {
      e.preventDefault();
      form.style.display = 'none';
      forgotForm.style.display = 'block';
    });
    backToLogin.addEventListener('click', () => {
      forgotForm.style.display = 'none';
      form.style.display = 'block';
    });
    document.getElementById('forgotSubmit').addEventListener('click', async () => {
      const email = document.getElementById('forgotEmail').value.trim();
      if (!email) return;
      try {
        const data = await apiFetch('/auth/forgot-password', { method: 'POST', body: { email } });
        showBanner('success', data.message);
      } catch (err) {
        showBanner('error', err.message);
      }
    });
  }
}

/* ------------------------------------------------------------- Register page */
function setupRegisterPage() {
  const form = document.getElementById('registerForm');
  if (!form) return;

  const existing = getCurrentUser();
  if (existing && getToken()) {
    window.location.href = roleHomePage(existing.role);
    return;
  }

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const fullName = document.getElementById('fullName').value.trim();
    const email = document.getElementById('email').value.trim();
    const phone = document.getElementById('phone').value.trim();
    const password = document.getElementById('password').value;
    const confirmPassword = document.getElementById('confirmPassword').value;
    const acceptTerms = document.getElementById('acceptTerms').checked;

    if (!acceptTerms) {
      showBanner('error', 'You must accept the Terms and Conditions to continue.');
      return;
    }
    if (password !== confirmPassword) {
      showBanner('error', 'Passwords do not match.');
      return;
    }
    if (password.length < 8 || !/[A-Za-z]/.test(password) || !/\d/.test(password)) {
      showBanner('error', 'Password must be at least 8 characters and include a letter and a number.');
      return;
    }

    const submitBtn = document.getElementById('registerSubmit');
    setButtonLoading(submitBtn, true, 'Creating account…');
    try {
      await apiFetch('/auth/register', {
        method: 'POST',
        body: {
          full_name: fullName,
          email,
          phone: phone || null,
          password,
          confirm_password: confirmPassword,
          accept_terms: acceptTerms,
        },
      });
      showBanner('success', 'Account created! Redirecting to login…');
      setTimeout(() => (window.location.href = 'login.html'), 1400);
    } catch (err) {
      showBanner('error', err.message || 'Registration failed. Please try again.');
    } finally {
      setButtonLoading(submitBtn, false);
    }
  });
}

document.addEventListener('DOMContentLoaded', () => {
  setupLoginPage();
  setupRegisterPage();
});
