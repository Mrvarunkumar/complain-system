const DEPT_NAV_ITEMS = [
  { id: 'overview', label: 'Overview', icon: 'layout-dashboard' },
  { id: 'complaints', label: 'Assigned Complaints', icon: 'list' },
];

// Only forward transitions a staff member may apply from a given status
// (mirrors backend VALID_TRANSITIONS so the UI never offers an option the
// server will reject -- the server remains the real enforcement point).
const STAFF_TRANSITIONS = {
  Assigned: ['Acknowledged', 'In Progress'],
  Acknowledged: ['In Progress'],
  'In Progress': ['Resolved'],
  Reopened: ['In Progress'],
};

let staffUser = null;
let complaintsPage = 1;

function renderSidebar() {
  const nav = document.getElementById('sidebarNav');
  nav.innerHTML = DEPT_NAV_ITEMS.map(
    (item) => `<button class="nav-item" data-section="${item.id}">${icon(item.icon, 'icon-sm')}<span>${item.label}</span></button>`
  ).join('');
  nav.querySelectorAll('.nav-item').forEach((btn) => btn.addEventListener('click', () => goToSection(btn.dataset.section)));
  document.getElementById('logoutBtn').innerHTML = `${icon('log-out', 'icon-sm')}<span>Log Out</span>`;
  document.getElementById('logoutBtn').addEventListener('click', logout);
  document.getElementById('sidebarToggle').innerHTML = icon('menu');
  document.getElementById('detailsCloseBtn').innerHTML = icon('x');

  document.getElementById('sidebarToggle').addEventListener('click', () => {
    document.getElementById('sidebar').classList.toggle('open');
    document.getElementById('sidebarOverlay').classList.toggle('open');
  });
  document.getElementById('sidebarOverlay').addEventListener('click', () => {
    document.getElementById('sidebar').classList.remove('open');
    document.getElementById('sidebarOverlay').classList.remove('open');
  });
}

function goToSection(sectionId) {
  document.querySelectorAll('.nav-item[data-section]').forEach((btn) => btn.classList.toggle('active', btn.dataset.section === sectionId));
  document.querySelectorAll('.content-section').forEach((sec) => sec.classList.toggle('active', sec.id === `section-${sectionId}`));
  const active = DEPT_NAV_ITEMS.find((i) => i.id === sectionId);
  document.getElementById('pageTitle').textContent = active ? active.label : 'Overview';
  document.getElementById('sidebar').classList.remove('open');
  document.getElementById('sidebarOverlay').classList.remove('open');
  if (sectionId === 'complaints') loadComplaints();
}

function paintUserChip() {
  document.getElementById('userNameChip').textContent = staffUser.full_name.split(' ')[0];
  document.getElementById('avatarInitials').textContent = staffUser.full_name.charAt(0).toUpperCase();
  document.getElementById('deptNameSub').textContent = staffUser.department_name
    ? `${staffUser.department_name}'s current workload.`
    : 'No department assigned yet -- contact an administrator.';
}

function statCard(iconName, value, label) {
  return `<div class="stat-card"><div class="stat-icon">${icon(iconName)}</div><div><div class="stat-value">${value}</div><div class="stat-label">${label}</div></div></div>`;
}

async function loadOverview() {
  try {
    const data = await apiFetch('/department/dashboard');
    const s = data.stats;
    document.getElementById('overviewStats').innerHTML = `
      ${statCard('file-text', s.assigned_complaints, 'Assigned Complaints')}
      ${statCard('inbox', s.new_complaints, 'New Complaints')}
      ${statCard('refresh-ccw', s.in_progress, 'In Progress')}
      ${statCard('check-circle', s.resolved, 'Resolved')}
      ${statCard('alert-triangle', s.overdue, 'Overdue')}
    `;
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function setupFilters() {
  const statusSelect = document.getElementById('filterStatus');
  ['Assigned', 'Acknowledged', 'In Progress', 'Resolved', 'Reopened', 'Closed'].forEach((s) =>
    statusSelect.insertAdjacentHTML('beforeend', `<option value="${s}">${s}</option>`)
  );
  statusSelect.addEventListener('change', () => loadComplaints(1));
}

async function loadComplaints(page = 1) {
  complaintsPage = page;
  const body = document.getElementById('complaintsBody');
  body.innerHTML = `<tr><td colspan="7"><div class="skeleton skeleton-row"></div></td></tr>`;

  const status = document.getElementById('filterStatus').value;
  const params = new URLSearchParams({ page, per_page: 10 });
  if (status) params.set('status', status);

  try {
    const data = await apiFetch(`/department/complaints?${params.toString()}`);
    if (!data.complaints.length) {
      body.innerHTML = `<tr><td colspan="7"><div class="empty-state">${icon('inbox', 'icon-lg')}<h3>No complaints assigned here yet</h3></div></td></tr>`;
    } else {
      body.innerHTML = data.complaints
        .map(
          (c) => `<tr>
          <td class="table-link" style="cursor:pointer;" data-open="${c.id}">${c.complaint_number}</td>
          <td>${escapeHtml(c.title)}</td>
          <td>${escapeHtml(c.final_category || c.predicted_category || '—')}</td>
          <td>${priorityBadgeHtml(c.priority)}</td>
          <td>${c.sla_deadline ? formatDateTime(c.sla_deadline) : '—'} ${overdueBadgeHtml(c.is_overdue)}</td>
          <td>${statusBadgeHtml(c.status)}</td>
          <td><button class="btn btn-outline btn-sm" data-open="${c.id}">Open</button></td>
        </tr>`
        )
        .join('');
      body.querySelectorAll('[data-open]').forEach((el) => el.addEventListener('click', () => openComplaintDetails(el.dataset.open)));
    }
    renderPagination(document.getElementById('complaintsPagination'), data.page, data.pages, loadComplaints);
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function renderPagination(container, page, pages, onChange) {
  if (pages <= 1) { container.innerHTML = ''; return; }
  let buttons = '';
  for (let i = 1; i <= pages; i++) buttons += `<button data-page="${i}" aria-current="${i === page}">${i}</button>`;
  container.innerHTML = `
    <span class="text-sm text-muted">Page ${page} of ${pages}</span>
    <div class="page-controls">
      <button data-page="${page - 1}" ${page <= 1 ? 'disabled' : ''}>${icon('chevron-left', 'icon-sm')}</button>
      ${buttons}
      <button data-page="${page + 1}" ${page >= pages ? 'disabled' : ''}>${icon('chevron-right', 'icon-sm')}</button>
    </div>`;
  container.querySelectorAll('button[data-page]').forEach((btn) => btn.addEventListener('click', () => onChange(parseInt(btn.dataset.page, 10))));
}

async function openComplaintDetails(id) {
  const overlay = document.getElementById('detailsModalOverlay');
  const body = document.getElementById('detailsBody');
  overlay.classList.add('open');
  body.innerHTML = `<div class="skeleton skeleton-row"></div>`;

  try {
    const data = await apiFetch(`/department/complaints/${id}`);
    const c = data.complaint;
    document.getElementById('detailsTitle').textContent = c.complaint_number;

    const nextOptions = STAFF_TRANSITIONS[c.status] || [];
    const historyHtml = c.history.map((h) => `<li><div class="t-status">${escapeHtml(h.new_status)}</div><div class="t-meta">${formatDateTime(h.created_at)} ${h.remarks ? '— ' + escapeHtml(h.remarks) : ''}</div></li>`).join('');

    body.innerHTML = `
      <div class="flex items-center gap-3" style="margin-bottom:var(--space-4);">${statusBadgeHtml(c.status)} ${priorityBadgeHtml(c.priority)} ${overdueBadgeHtml(c.is_overdue)}</div>
      <h3 style="font-size:var(--fs-base);">${escapeHtml(c.title)}</h3>
      <p class="text-sm">${escapeHtml(c.description)}</p>
      ${c.image_url ? `<img src="${fileUrl(c.image_url)}" class="photo-preview" alt="Complaint photo">` : ''}
      ${c.latitude ? `<div class="map-box mt-4" id="staffDetailsMap"></div>` : ''}
      ${c.address ? `<p class="text-sm mt-2">${icon('map-pin', 'icon-sm')} ${escapeHtml(c.address)}</p>` : ''}
      <p class="text-xs text-muted mt-2">SLA deadline: ${c.sla_deadline ? formatDateTime(c.sla_deadline) : '—'}</p>

      ${
        nextOptions.length
          ? `<div class="panel" style="margin-top:var(--space-4);">
              <h3 style="font-size:var(--fs-base);">Update status</h3>
              <select id="newStatus">${nextOptions.map((s) => `<option value="${s}">${s}</option>`).join('')}</select>
              <textarea id="statusRemarks" placeholder="Remarks (required)" class="mt-2"></textarea>
              <div id="resolutionImageField" style="display:none;" class="mt-2">
                <label class="text-xs text-muted">Resolution photo (required to mark Resolved)</label>
                <input type="file" id="resolutionImage" accept=".png,.jpg,.jpeg,.webp">
              </div>
              <button class="btn btn-primary btn-sm mt-2" id="updateStatusBtn">Save Update</button>
            </div>`
          : `<p class="text-sm text-muted mt-4">No further status changes available for this complaint.</p>`
      }

      <h3 class="mt-4" style="font-size:var(--fs-base);">Status timeline</h3>
      <ul class="timeline">${historyHtml}</ul>
    `;

    if (c.latitude && c.longitude) {
      setTimeout(() => {
        const map = L.map('staffDetailsMap').setView([c.latitude, c.longitude], 15);
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { attribution: '&copy; OpenStreetMap' }).addTo(map);
        L.marker([c.latitude, c.longitude]).addTo(map);
      }, 100);
    }

    const statusSelect = document.getElementById('newStatus');
    if (statusSelect) {
      const resolutionField = document.getElementById('resolutionImageField');
      statusSelect.addEventListener('change', () => {
        resolutionField.style.display = statusSelect.value === 'Resolved' ? 'block' : 'none';
      });
      document.getElementById('updateStatusBtn').addEventListener('click', async () => {
        const status = statusSelect.value;
        const remarks = document.getElementById('statusRemarks').value.trim();
        if (!remarks) {
          showToast('Remarks are required.', 'error');
          return;
        }
        try {
          if (status === 'Resolved') {
            const file = document.getElementById('resolutionImage').files[0];
            const formData = new FormData();
            formData.append('status', status);
            formData.append('remarks', remarks);
            if (file) formData.append('resolution_image', file);
            await apiFetch(`/complaints/${id}/status`, { method: 'PATCH', body: formData });
          } else {
            await apiFetch(`/complaints/${id}/status`, { method: 'PATCH', body: { status, remarks } });
          }
          showToast('Status updated.', 'success');
          openComplaintDetails(id);
          loadComplaints(complaintsPage);
          loadOverview();
        } catch (err) {
          showToast(err.message, 'error');
        }
      });
    }
  } catch (err) {
    body.innerHTML = `<p style="color:var(--color-danger);">${escapeHtml(err.message)}</p>`;
  }
}

function setupModal() {
  document.getElementById('detailsCloseBtn').addEventListener('click', () => document.getElementById('detailsModalOverlay').classList.remove('open'));
  document.getElementById('detailsModalOverlay').addEventListener('click', (e) => {
    if (e.target.id === 'detailsModalOverlay') e.currentTarget.classList.remove('open');
  });
}

document.addEventListener('DOMContentLoaded', () => {
  staffUser = requireAuth(['staff']);
  if (!staffUser) return;

  renderSidebar();
  paintUserChip();
  goToSection('overview');
  loadOverview();
  setupFilters();
  setupModal();
});
