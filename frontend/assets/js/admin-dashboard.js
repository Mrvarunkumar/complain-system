const ADMIN_NAV_ITEMS = [
  { id: 'overview', label: 'Overview', icon: 'layout-dashboard' },
  { id: 'complaints', label: 'Complaints', icon: 'list' },
  { id: 'departments', label: 'Departments', icon: 'building' },
  { id: 'staff', label: 'Staff', icon: 'users' },
  { id: 'sla', label: 'SLA Management', icon: 'clock' },
  { id: 'reports', label: 'Reports', icon: 'bar-chart' },
];

let adminUser = null;
let departmentsCache = [];
let charts = {};
let adminComplaintsPage = 1;
let overviewMap = null;

/* ----------------------------------------------------------------- shell */
function renderSidebar() {
  const nav = document.getElementById('sidebarNav');
  nav.innerHTML = ADMIN_NAV_ITEMS.map(
    (item) => `<button class="nav-item" data-section="${item.id}">${icon(item.icon, 'icon-sm')}<span>${item.label}</span></button>`
  ).join('');
  nav.querySelectorAll('.nav-item').forEach((btn) => btn.addEventListener('click', () => goToSection(btn.dataset.section)));

  document.getElementById('logoutBtn').innerHTML = `${icon('log-out', 'icon-sm')}<span>Log Out</span>`;
  document.getElementById('logoutBtn').addEventListener('click', logout);
  document.getElementById('sidebarToggle').innerHTML = icon('menu');
  document.getElementById('searchIconSlot').innerHTML = icon('search');
  document.getElementById('detailsCloseBtn').innerHTML = icon('x');
  document.getElementById('deptModalClose').innerHTML = icon('x');
  document.getElementById('staffModalClose').innerHTML = icon('x');
  document.getElementById('downloadReportBtn').innerHTML = `${icon('file-down', 'icon-sm')} Download CSV`;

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
  const active = ADMIN_NAV_ITEMS.find((i) => i.id === sectionId);
  document.getElementById('pageTitle').textContent = active ? active.label : 'Overview';
  document.getElementById('sidebar').classList.remove('open');
  document.getElementById('sidebarOverlay').classList.remove('open');

  if (sectionId === 'overview') loadOverview();
  if (sectionId === 'complaints') loadAdminComplaints();
  if (sectionId === 'departments') loadDepartments();
  if (sectionId === 'staff') loadStaff();
  if (sectionId === 'sla') loadSlaConfig();
}

function paintUserChip() {
  document.getElementById('userNameChip').textContent = adminUser.full_name.split(' ')[0];
  document.getElementById('avatarInitials').textContent = adminUser.full_name.charAt(0).toUpperCase();
}

/* ----------------------------------------------------------------- overview */
function statCard(iconName, value, label) {
  return `<div class="stat-card"><div class="stat-icon">${icon(iconName)}</div><div><div class="stat-value">${value}</div><div class="stat-label">${label}</div></div></div>`;
}

async function loadOverview() {
  try {
    const dash = await apiFetch('/admin/dashboard');
    const s = dash.stats;
    document.getElementById('overviewStats').innerHTML = `
      ${statCard('file-text', s.total_complaints, 'Total Complaints')}
      ${statCard('clock', s.today_complaints, "Today's Complaints")}
      ${statCard('inbox', s.pending_complaints, 'Pending')}
      ${statCard('refresh-ccw', s.in_progress, 'In Progress')}
      ${statCard('check-circle', s.resolved_complaints, 'Resolved')}
      ${statCard('alert-triangle', s.overdue_complaints, 'Overdue')}
      ${statCard('users', s.total_citizens, 'Total Citizens')}
      ${statCard('building', s.total_departments, 'Departments')}
    `;

    const analytics = await apiFetch('/admin/analytics');
    renderChart('chartCategory', 'bar', analytics.by_category.map((r) => r.label), analytics.by_category.map((r) => r.count), '#318CE7');
    renderChart('chartDepartment', 'bar', analytics.by_department.map((r) => r.label), analytics.by_department.map((r) => r.count), '#173B67');
    renderChart('chartTrend', 'line', analytics.monthly_trend.map((r) => r.month), analytics.monthly_trend.map((r) => r.count), '#16A34A');
    renderChart('chartPriority', 'bar', analytics.by_priority.map((r) => r.label), analytics.by_priority.map((r) => r.count), '#F59E0B');

    loadOverviewMap();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function renderChart(canvasId, type, labels, data, color) {
  const ctx = document.getElementById(canvasId);
  if (charts[canvasId]) charts[canvasId].destroy();
  charts[canvasId] = new Chart(ctx, {
    type,
    data: {
      labels,
      datasets: [
        {
          label: 'Complaints',
          data,
          backgroundColor: type === 'line' ? 'rgba(49,140,231,0.15)' : color,
          borderColor: color,
          borderWidth: type === 'line' ? 2 : 0,
          borderRadius: type === 'bar' ? 6 : 0,
          fill: type === 'line',
          tension: 0.3,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
    },
  });
}

let overviewMapMarkers = [];

async function loadOverviewMap() {
  try {
    const data = await apiFetch('/complaints?per_page=100');
    if (!overviewMap) {
      overviewMap = L.map('overviewMap').setView([20.5937, 78.9629], 5);
      L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { attribution: '&copy; OpenStreetMap' }).addTo(overviewMap);
    }
    overviewMapMarkers.forEach((m) => overviewMap.removeLayer(m));
    overviewMapMarkers = [];

    const withCoords = data.complaints.filter((c) => c.latitude && c.longitude);
    withCoords.forEach((c) => {
      const marker = L.marker([c.latitude, c.longitude]).addTo(overviewMap);
      marker.bindPopup(
        `<strong>${escapeHtml(c.complaint_number)}</strong><br>${escapeHtml(c.title)}<br>${escapeHtml(c.status)}`
      );
      overviewMapMarkers.push(marker);
    });
    if (withCoords.length) {
      const group = L.featureGroup(overviewMapMarkers);
      overviewMap.fitBounds(group.getBounds().pad(0.2));
    }
    setTimeout(() => overviewMap.invalidateSize(), 150);
  } catch (err) {
    /* non-fatal -- the map is a convenience view, not required functionality */
  }
}

/* ----------------------------------------------------------------- complaint management */
function setupAdminFilters() {
  const statusSelect = document.getElementById('filterStatus');
  ['Submitted', 'Categorized', 'Assigned', 'Acknowledged', 'In Progress', 'Resolved', 'Reopened', 'Closed'].forEach((s) => {
    statusSelect.insertAdjacentHTML('beforeend', `<option value="${s}">${s}</option>`);
  });
  const prioritySelect = document.getElementById('filterPriority');
  ['Low', 'Medium', 'High', 'Critical'].forEach((p) => prioritySelect.insertAdjacentHTML('beforeend', `<option value="${p}">${p}</option>`));

  let debounceTimer;
  document.getElementById('filterSearch').addEventListener('input', () => {
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => loadAdminComplaints(1), 400);
  });
  [statusSelect, prioritySelect, document.getElementById('filterDepartment')].forEach((el) =>
    el.addEventListener('change', () => loadAdminComplaints(1))
  );
}

async function loadAdminComplaints(page = 1) {
  adminComplaintsPage = page;
  const body = document.getElementById('adminComplaintsBody');
  body.innerHTML = `<tr><td colspan="8"><div class="skeleton skeleton-row"></div></td></tr>`;

  const params = new URLSearchParams({ page, per_page: 10 });
  const search = document.getElementById('filterSearch').value.trim();
  const status = document.getElementById('filterStatus').value;
  const priority = document.getElementById('filterPriority').value;
  const departmentId = document.getElementById('filterDepartment').value;
  if (search) params.set('search', search);
  if (status) params.set('status', status);
  if (priority) params.set('priority', priority);
  if (departmentId) params.set('department_id', departmentId);

  try {
    const data = await apiFetch(`/complaints?${params.toString()}`);
    if (!data.complaints.length) {
      body.innerHTML = `<tr><td colspan="8"><div class="empty-state">${icon('inbox', 'icon-lg')}<h3>No complaints match these filters</h3></div></td></tr>`;
    } else {
      body.innerHTML = data.complaints
        .map(
          (c) => `<tr>
          <td class="table-link" style="cursor:pointer;" data-open-complaint="${c.id}">${c.complaint_number}</td>
          <td>${escapeHtml(c.title)}</td>
          <td>${escapeHtml(c.final_category || c.predicted_category || '—')}</td>
          <td>${escapeHtml(c.department_name || '—')}</td>
          <td>${priorityBadgeHtml(c.priority)}</td>
          <td>${statusBadgeHtml(c.status)} ${overdueBadgeHtml(c.is_overdue)}</td>
          <td>${formatDate(c.created_at)}</td>
          <td><button class="btn btn-outline btn-sm" data-open-complaint="${c.id}">Manage</button></td>
        </tr>`
        )
        .join('');
      body.querySelectorAll('[data-open-complaint]').forEach((el) => el.addEventListener('click', () => openComplaintDetails(el.dataset.openComplaint)));
    }
    renderPagination(document.getElementById('adminComplaintsPagination'), data.page, data.pages, loadAdminComplaints);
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
    const data = await apiFetch(`/complaints/${id}`);
    const c = data.complaint;
    document.getElementById('detailsTitle').textContent = c.complaint_number;

    const deptOptions = departmentsCache.map((d) => `<option value="${d.id}" ${d.id === c.department_id ? 'selected' : ''}>${escapeHtml(d.department_name)}</option>`).join('');
    const historyHtml = c.history.map((h) => `<li><div class="t-status">${escapeHtml(h.new_status)}</div><div class="t-meta">${formatDateTime(h.created_at)} ${h.remarks ? '— ' + escapeHtml(h.remarks) : ''}</div></li>`).join('');

    body.innerHTML = `
      <div class="flex items-center gap-3" style="margin-bottom:var(--space-4);">${statusBadgeHtml(c.status)} ${priorityBadgeHtml(c.priority)} ${overdueBadgeHtml(c.is_overdue)}</div>
      <h3 style="font-size:var(--fs-base);">${escapeHtml(c.title)}</h3>
      <p class="text-sm">${escapeHtml(c.description)}</p>
      <p class="text-xs text-muted">Filed by ${escapeHtml(c.citizen_name || 'Unknown')} on ${formatDate(c.created_at)}${c.address ? ' • ' + escapeHtml(c.address) : ''}</p>
      ${c.prediction_confidence != null ? `<p class="text-xs text-muted">AI predicted: ${escapeHtml(c.predicted_category || '—')} (${(c.prediction_confidence * 100).toFixed(0)}% confidence)</p>` : ''}

      <div class="panel" style="margin-top:var(--space-4);">
        <h3 style="font-size:var(--fs-base);">Assign / Reassign</h3>
        <div class="form-row">
          <div class="field"><label>Final category</label>
            <select id="assignCategory">
              <option value="">Keep as-is</option>
              ${['Road Damage','Garbage Accumulation','Water Leakage','Drainage Issues','Streetlight Failure','Electrical Problems','Public Sanitation','Other Civic Issues'].map((cat) => `<option value="${cat}" ${cat === c.final_category ? 'selected' : ''}>${cat}</option>`).join('')}
            </select>
          </div>
          <div class="field"><label>Department</label><select id="assignDepartment"><option value="">Unassigned</option>${deptOptions}</select></div>
        </div>
        <button class="btn btn-primary btn-sm" id="assignBtn">Save Assignment</button>
      </div>

      <div class="panel" style="margin-top:var(--space-4);">
        <h3 style="font-size:var(--fs-base);">Update Status</h3>
        <div class="form-row">
          <div class="field"><label>New status</label>
            <select id="newStatus">${['Submitted','Categorized','Assigned','Acknowledged','In Progress','Resolved','Reopened','Closed'].map((s) => `<option value="${s}">${s}</option>`).join('')}</select>
          </div>
        </div>
        <textarea id="statusRemarks" placeholder="Remarks (required to resolve)"></textarea>
        <button class="btn btn-outline btn-sm mt-2" id="updateStatusBtn">Update Status</button>
      </div>

      <h3 class="mt-4" style="font-size:var(--fs-base);">Status timeline</h3>
      <ul class="timeline">${historyHtml}</ul>
    `;

    document.getElementById('assignBtn').addEventListener('click', async () => {
      try {
        await apiFetch(`/complaints/${id}/assign`, {
          method: 'POST',
          body: {
            department_id: document.getElementById('assignDepartment').value || null,
            final_category: document.getElementById('assignCategory').value || null,
          },
        });
        showToast('Complaint assignment updated.', 'success');
        openComplaintDetails(id);
        loadAdminComplaints(adminComplaintsPage);
      } catch (err) {
        showToast(err.message, 'error');
      }
    });

    document.getElementById('updateStatusBtn').addEventListener('click', async () => {
      try {
        await apiFetch(`/complaints/${id}/status`, {
          method: 'PATCH',
          body: { status: document.getElementById('newStatus').value, remarks: document.getElementById('statusRemarks').value.trim() },
        });
        showToast('Status updated.', 'success');
        openComplaintDetails(id);
        loadAdminComplaints(adminComplaintsPage);
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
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

/* ----------------------------------------------------------------- departments */
async function loadDepartments() {
  const grid = document.getElementById('departmentsGrid');
  grid.innerHTML = `<div class="skeleton skeleton-row" style="height:120px;"></div>`;
  try {
    const data = await apiFetch('/admin/departments?with_stats=true');
    departmentsCache = data.departments;
    populateDeptFilterAndSelects();
    grid.innerHTML = data.departments
      .map(
        (d) => `
        <div class="card card-pad">
          <div class="flex items-center justify-between">
            <h3 style="font-size:var(--fs-base);margin:0;">${escapeHtml(d.department_name)}</h3>
            <span class="badge ${d.is_active ? 'badge-success' : 'badge-danger'}">${d.is_active ? 'Active' : 'Inactive'}</span>
          </div>
          <p class="text-sm text-muted mt-2">${escapeHtml(d.description || 'No description provided.')}</p>
          <div class="flex gap-4 mt-2 text-sm">
            <span><strong>${d.stats.total_complaints}</strong> complaints</span>
            <span><strong>${d.stats.resolved_complaints}</strong> resolved</span>
            <span><strong>${d.stats.staff_count}</strong> staff</span>
          </div>
          <button class="btn btn-outline btn-sm mt-4" data-toggle-dept="${d.id}" data-active="${d.is_active}">${d.is_active ? 'Deactivate' : 'Activate'}</button>
        </div>`
      )
      .join('');
    grid.querySelectorAll('[data-toggle-dept]').forEach((btn) =>
      btn.addEventListener('click', async () => {
        try {
          await apiFetch(`/admin/departments/${btn.dataset.toggleDept}`, {
            method: 'PATCH',
            body: { is_active: btn.dataset.active !== 'true' },
          });
          loadDepartments();
        } catch (err) {
          showToast(err.message, 'error');
        }
      })
    );
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function populateDeptFilterAndSelects() {
  const filterSelect = document.getElementById('filterDepartment');
  const staffSelect = document.getElementById('staffDept');
  const currentFilter = filterSelect.value;
  filterSelect.innerHTML = '<option value="">All departments</option>' + departmentsCache.map((d) => `<option value="${d.id}">${escapeHtml(d.department_name)}</option>`).join('');
  filterSelect.value = currentFilter;
  staffSelect.innerHTML = departmentsCache.map((d) => `<option value="${d.id}">${escapeHtml(d.department_name)}</option>`).join('');
}

function setupDepartmentModal() {
  const overlay = document.getElementById('deptModalOverlay');
  document.getElementById('newDepartmentBtn').addEventListener('click', () => overlay.classList.add('open'));
  document.getElementById('deptModalClose').addEventListener('click', () => overlay.classList.remove('open'));
  document.getElementById('deptCancelBtn').addEventListener('click', () => overlay.classList.remove('open'));
  document.getElementById('deptForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      await apiFetch('/admin/departments', {
        method: 'POST',
        body: {
          department_name: document.getElementById('deptName').value.trim(),
          description: document.getElementById('deptDesc').value.trim(),
          email: document.getElementById('deptEmail').value.trim(),
        },
      });
      showToast('Department created.', 'success');
      document.getElementById('deptForm').reset();
      overlay.classList.remove('open');
      loadDepartments();
    } catch (err) {
      showToast(err.message, 'error');
    }
  });
}

/* ----------------------------------------------------------------- staff */
async function loadStaff() {
  const body = document.getElementById('staffBody');
  body.innerHTML = `<tr><td colspan="7"><div class="skeleton skeleton-row"></div></td></tr>`;
  if (!departmentsCache.length) await loadDepartments();
  try {
    const data = await apiFetch('/admin/staff');
    if (!data.staff.length) {
      body.innerHTML = `<tr><td colspan="7"><div class="empty-state">${icon('users', 'icon-lg')}<h3>No staff accounts yet</h3></div></td></tr>`;
      return;
    }
    body.innerHTML = data.staff
      .map(
        (s) => `<tr>
        <td>${escapeHtml(s.full_name)}</td>
        <td>${escapeHtml(s.email)}</td>
        <td>${escapeHtml(s.department_name || '—')}</td>
        <td>${s.performance.assigned}</td>
        <td>${s.performance.resolved}</td>
        <td><span class="badge ${s.is_active ? 'badge-success' : 'badge-danger'}">${s.is_active ? 'Active' : 'Inactive'}</span></td>
        <td><button class="btn btn-outline btn-sm" data-toggle-staff="${s.id}" data-active="${s.is_active}">${s.is_active ? 'Deactivate' : 'Activate'}</button></td>
      </tr>`
      )
      .join('');
    body.querySelectorAll('[data-toggle-staff]').forEach((btn) =>
      btn.addEventListener('click', async () => {
        try {
          await apiFetch(`/admin/staff/${btn.dataset.toggleStaff}`, { method: 'PATCH', body: { is_active: btn.dataset.active !== 'true' } });
          loadStaff();
        } catch (err) {
          showToast(err.message, 'error');
        }
      })
    );
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function setupStaffModal() {
  const overlay = document.getElementById('staffModalOverlay');
  document.getElementById('newStaffBtn').addEventListener('click', async () => {
    if (!departmentsCache.length) await loadDepartments();
    overlay.classList.add('open');
  });
  document.getElementById('staffModalClose').addEventListener('click', () => overlay.classList.remove('open'));
  document.getElementById('staffCancelBtn').addEventListener('click', () => overlay.classList.remove('open'));
  document.getElementById('staffForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      await apiFetch('/admin/staff', {
        method: 'POST',
        body: {
          full_name: document.getElementById('staffName').value.trim(),
          email: document.getElementById('staffEmail').value.trim(),
          phone: document.getElementById('staffPhone').value.trim(),
          department_id: document.getElementById('staffDept').value,
          password: document.getElementById('staffPassword').value,
        },
      });
      showToast('Staff account created.', 'success');
      document.getElementById('staffForm').reset();
      overlay.classList.remove('open');
      loadStaff();
    } catch (err) {
      showToast(err.message, 'error');
    }
  });
}

/* ----------------------------------------------------------------- SLA config */
async function loadSlaConfig() {
  const body = document.getElementById('slaBody');
  body.innerHTML = `<tr><td colspan="5"><div class="skeleton skeleton-row"></div></td></tr>`;
  try {
    const data = await apiFetch('/admin/sla-config');
    body.innerHTML = data.sla_configurations
      .map(
        (s) => `<tr>
        <td>${escapeHtml(s.category)}</td>
        <td>${priorityBadgeHtml(s.priority)}</td>
        <td><input type="number" min="1" value="${s.resolution_hours}" data-hours-for="${s.category}|${s.priority}" style="width:100px;min-height:36px;"></td>
        <td><input type="checkbox" ${s.is_active ? 'checked' : ''} data-active-for="${s.category}|${s.priority}" style="width:18px;height:18px;min-height:unset;"></td>
        <td><button class="btn btn-outline btn-sm" data-save-sla="${s.category}|${s.priority}">Save</button></td>
      </tr>`
      )
      .join('');
    body.querySelectorAll('[data-save-sla]').forEach((btn) =>
      btn.addEventListener('click', async () => {
        const [category, priority] = btn.dataset.saveSla.split('|');
        const hours = body.querySelector(`[data-hours-for="${category}|${priority}"]`).value;
        const active = body.querySelector(`[data-active-for="${category}|${priority}"]`).checked;
        try {
          await apiFetch('/admin/sla-config', { method: 'POST', body: { category, priority, resolution_hours: parseInt(hours, 10), is_active: active } });
          showToast('SLA target saved.', 'success');
        } catch (err) {
          showToast(err.message, 'error');
        }
      })
    );
  } catch (err) {
    showToast(err.message, 'error');
  }
}

/* ----------------------------------------------------------------- reports */
function setupReports() {
  document.getElementById('downloadReportBtn').addEventListener('click', async () => {
    const type = document.getElementById('reportType').value;
    const from = document.getElementById('reportFrom').value;
    const to = document.getElementById('reportTo').value;
    const params = new URLSearchParams({ type, format: 'csv' });
    if (from) params.set('date_from', from);
    if (to) params.set('date_to', to);

    try {
      const res = await fetch(`${API_BASE_URL}/admin/reports?${params.toString()}`, {
        headers: { Authorization: `Bearer ${getToken()}` },
      });
      if (!res.ok) throw new Error('Could not generate report.');
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${type}_report.csv`;
      a.click();
      window.URL.revokeObjectURL(url);
      showToast('Report downloaded.', 'success');
    } catch (err) {
      showToast(err.message, 'error');
    }
  });
}

/* ----------------------------------------------------------------- init */
document.addEventListener('DOMContentLoaded', () => {
  adminUser = requireAuth(['admin']);
  if (!adminUser) return;

  renderSidebar();
  paintUserChip();
  loadDepartments().then(() => {
    goToSection('overview');
  });
  setupAdminFilters();
  setupModal();
  setupDepartmentModal();
  setupStaffModal();
  setupReports();
});
