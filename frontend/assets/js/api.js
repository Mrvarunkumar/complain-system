/* =======================================================================
   Core API client shared by every page.
   - All requests go through apiFetch(), which attaches the JWT, parses
     JSON, and redirects to /login.html on a 401.
   - Auth state (token + basic user info) lives in localStorage so the
     frontend can be hosted on a different origin/port than the Flask API
     (e.g. a static host + a separate backend deployment) without relying
     on cross-site cookies.
   ======================================================================= */

// Point this at your running Flask backend. Override by adding
// `window.SCM_API_BASE_URL = "https://your-api.example.com/api";`
// in a <script> tag before this file loads, if you don't want to edit it here.
const API_BASE_URL = (() => {
  if (window.SCM_API_BASE_URL) return window.SCM_API_BASE_URL;
  const { protocol, hostname, port } = window.location;
  // When the frontend is served by the Flask backend itself (same origin/port),
  // use a relative API path.
  if (port === '5000') return '/api';
  // Local dev: frontend on 5500/3000/etc, backend on 5000.
  if (hostname === 'localhost' || hostname === '127.0.0.1') {
    return `${protocol}//${hostname}:5000/api`;
  }
  // Production fallback: same origin.
  return '/api';
})();

const AUTH_TOKEN_KEY = 'scm_token';
const AUTH_USER_KEY = 'scm_user';

/* ------------------------------------------------------------- auth state */
function getToken() {
  return localStorage.getItem(AUTH_TOKEN_KEY);
}

function getCurrentUser() {
  const raw = localStorage.getItem(AUTH_USER_KEY);
  return raw ? JSON.parse(raw) : null;
}

function setSession(token, user) {
  localStorage.setItem(AUTH_TOKEN_KEY, token);
  localStorage.setItem(AUTH_USER_KEY, JSON.stringify(user));
}

function clearSession() {
  localStorage.removeItem(AUTH_TOKEN_KEY);
  localStorage.removeItem(AUTH_USER_KEY);
}

function isInDashboardSubfolder() {
  const path = location.pathname.replace(/\\/g, '/');
  return /\/(citizen|admin|department)\//.test(path);
}

function frontendBasePrefix() {
  // Returns '../' from dashboard subfolders, '' from frontend root pages.
  return isInDashboardSubfolder() ? '../' : '';
}

function logout() {
  clearSession();
  window.location.href = frontendBasePrefix() + 'login.html';
}

/* Call at the top of every protected page. Redirects to login if there is
   no session, or to the correct dashboard if the role doesn't match. */
function requireAuth(allowedRoles) {
  const user = getCurrentUser();
  if (!user || !getToken()) {
    window.location.href = frontendBasePrefix() + 'login.html';
    return null;
  }
  if (allowedRoles && !allowedRoles.includes(user.role)) {
    window.location.href = roleHomePage(user.role);
    return null;
  }
  return user;
}

function roleHomePage(role) {
  const base = frontendBasePrefix();
  if (role === 'admin') return base + 'admin/dashboard.html';
  if (role === 'staff') return base + 'department/dashboard.html';
  return base + 'citizen/dashboard.html';
}

/* ------------------------------------------------------------- fetch wrapper */
async function apiFetch(path, options = {}) {
  const url = path.startsWith('http') ? path : `${API_BASE_URL}${path}`;
  const headers = Object.assign({}, options.headers || {});
  const token = getToken();
  if (token) headers['Authorization'] = `Bearer ${token}`;

  const isFormData = options.body instanceof FormData;
  if (!isFormData && options.body && typeof options.body !== 'string') {
    headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(options.body);
  }

  let response;
  try {
    response = await fetch(url, { ...options, headers });
  } catch (err) {
    throw new ApiError(
      'Could not reach the server. Check that the backend is running and ' +
        'CORS_ORIGINS includes this page\'s origin.',
      0,
      null
    );
  }

  const contentType = response.headers.get('content-type') || '';
  const data = contentType.includes('application/json') ? await response.json().catch(() => null) : null;

  if (response.status === 401) {
    clearSession();
    if (!location.pathname.endsWith('login.html') && !location.pathname.endsWith('index.html') && location.pathname !== '/') {
      window.location.href = computeLoginRedirect();
    }
  }

  if (!response.ok) {
    throw new ApiError((data && data.message) || `Request failed (${response.status})`, response.status, data);
  }
  return data;
}

function computeLoginRedirect() {
  return frontendBasePrefix() + 'login.html';
}

class ApiError extends Error {
  constructor(message, status, data) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

/* ------------------------------------------------------------- ui helpers */
function setButtonLoading(button, loading, loadingText = 'Please wait...') {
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

/* ------------------------------------------------------------- toasts */
function ensureToastStack() {
  let stack = document.querySelector('.toast-stack');
  if (!stack) {
    stack = document.createElement('div');
    stack.className = 'toast-stack';
    stack.setAttribute('role', 'status');
    stack.setAttribute('aria-live', 'polite');
    document.body.appendChild(stack);
  }
  return stack;
}

function showToast(message, type = 'info', duration = 4200) {
  const stack = ensureToastStack();
  const toast = document.createElement('div');
  toast.className = `toast ${type}`;
  const iconName = type === 'success' ? 'check-circle' : type === 'error' ? 'x-circle' : 'bell';
  toast.innerHTML = `${typeof icon === 'function' ? icon(iconName, 'icon-sm') : ''}<span>${escapeHtml(message)}</span>`;
  stack.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transition = 'opacity 200ms ease';
    setTimeout(() => toast.remove(), 220);
  }, duration);
}

function apiOrigin() {
  // API_BASE_URL may be absolute (http://localhost:5000/api) or relative (/api).
  if (API_BASE_URL.startsWith('http')) return API_BASE_URL.replace(/\/api\/?$/, '');
  return window.location.origin;
}

function fileUrl(path) {
  if (!path) return '';
  if (/^https?:\/\//i.test(path)) return path;
  return apiOrigin() + (path.startsWith('/') ? path : '/' + path);
}

/* ------------------------------------------------------------- formatting helpers */
function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str == null ? '' : String(str);
  return div.innerHTML;
}

function formatDate(isoString) {
  if (!isoString) return '—';
  const d = new Date(isoString);
  return d.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
}

function formatDateTime(isoString) {
  if (!isoString) return '—';
  const d = new Date(isoString);
  return d.toLocaleString(undefined, { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

function timeAgo(isoString) {
  if (!isoString) return '—';
  const diffMs = Date.now() - new Date(isoString).getTime();
  const mins = Math.floor(diffMs / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  if (days < 30) return `${days}d ago`;
  return formatDate(isoString);
}

function statusBadgeClass(status) {
  const map = {
    Submitted: 'badge-neutral',
    Categorized: 'badge-neutral',
    Assigned: 'badge-info',
    Acknowledged: 'badge-info',
    'In Progress': 'badge-warning',
    Resolved: 'badge-success',
    Reopened: 'badge-danger',
    Closed: 'badge-neutral',
  };
  return map[status] || 'badge-neutral';
}

function priorityBadgeClass(priority) {
  const map = {
    Critical: 'priority-critical',
    High: 'priority-high',
    Medium: 'priority-medium',
    Low: 'priority-low',
  };
  return map[priority] || 'priority-medium';
}

function statusBadgeHtml(status) {
  return `<span class="badge ${statusBadgeClass(status)}">${escapeHtml(status)}</span>`;
}

function priorityBadgeHtml(priority) {
  return `<span class="badge ${priorityBadgeClass(priority)}">${escapeHtml(priority)}</span>`;
}

function overdueBadgeHtml(isOverdue) {
  return isOverdue ? `<span class="badge badge-danger">${icon('alert-triangle', 'icon-sm')} Overdue</span>` : '';
}

function getQueryParam(name) {
  return new URLSearchParams(window.location.search).get(name);
}
