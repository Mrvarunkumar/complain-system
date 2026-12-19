const API_BASE_URL_HOME = (() => {
  if (window.SCM_API_BASE_URL) return window.SCM_API_BASE_URL;
  const { protocol, hostname, port } = window.location;
  if (port === '5000') return '/api';
  if (hostname === 'localhost' || hostname === '127.0.0.1') {
    return `${protocol}//${hostname}:5000/api`;
  }
  return '/api';
})();

const CATEGORIES = [
  { name: 'Road Damage', icon: 'map-pin', desc: 'Potholes, cracked pavement, broken footpaths.' },
  { name: 'Garbage Accumulation', icon: 'trash', desc: 'Overflowing bins, uncollected waste, illegal dumping.' },
  { name: 'Water Leakage', icon: 'refresh-ccw', desc: 'Burst pipes, leaking mains, wasted drinking water.' },
  { name: 'Drainage Issues', icon: 'alert-triangle', desc: 'Blocked drains, sewage overflow, waterlogging.' },
  { name: 'Streetlight Failure', icon: 'bell', desc: 'Non-functional or flickering street lighting.' },
  { name: 'Electrical Problems', icon: 'siren', desc: 'Exposed wires, sparking transformers, damaged poles.' },
  { name: 'Public Sanitation', icon: 'shield-check', desc: 'Unclean public toilets and sanitation facilities.' },
  { name: 'Other Civic Issues', icon: 'list', desc: 'Anything else affecting your neighborhood.' },
];

function renderCategories() {
  const grid = document.getElementById('categoryGrid');
  if (!grid) return;
  grid.innerHTML = CATEGORIES.map(
    (c) => `
    <div class="feature-card">
      <div class="feature-icon">${icon(c.icon)}</div>
      <h3 style="font-size:var(--fs-base);">${c.name}</h3>
      <p class="text-sm text-muted">${c.desc}</p>
    </div>`
  ).join('');
}

function fillIconSlots() {
  document.querySelectorAll('.feature-icon:empty').forEach((el) => (el.innerHTML = icon('check-circle')));
  const heroIconSlot = document.querySelector('.hero-art .stat-icon');
  if (heroIconSlot) heroIconSlot.innerHTML = icon('file-text');
}

function setupNavToggle() {
  const toggle = document.getElementById('navToggle');
  const nav = document.getElementById('mainNav');
  const toggleIcon = document.getElementById('navToggleIcon');
  if (!toggle || !nav) return;
  toggleIcon.innerHTML = icon('menu');
  toggle.addEventListener('click', () => {
    const isOpen = nav.classList.toggle('open');
    toggle.setAttribute('aria-expanded', String(isOpen));
    toggleIcon.innerHTML = icon(isOpen ? 'x' : 'menu');
  });
}

async function loadPlatformStats() {
  try {
    const res = await fetch(`${API_BASE_URL_HOME}/public/stats`);
    if (!res.ok) return;
    const data = await res.json();
    if (!data.success) return;
    const s = data.stats;
    const elTotal = document.getElementById('statComplaints');
    const elResolved = document.getElementById('statResolved');
    const elDept = document.getElementById('statDepartments');
    const elSla = document.getElementById('statSLA');
    if (elTotal) elTotal.textContent = s.total_complaints.toLocaleString();
    if (elResolved) elResolved.textContent = s.resolved_complaints.toLocaleString();
    if (elDept) elDept.textContent = s.departments;
    if (elSla) elSla.textContent = s.sla_percentage != null ? `${s.sla_percentage}%` : '—';
  } catch (err) {
    // Backend not reachable (e.g. viewing the static page without the API
    // running) -- leave the illustrative placeholder numbers in the HTML.
    console.info('Live platform stats unavailable; showing placeholder figures.');
  }
}

document.addEventListener('DOMContentLoaded', () => {
  renderCategories();
  fillIconSlots();
  setupNavToggle();
  loadPlatformStats();
});
