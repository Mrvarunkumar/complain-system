const NAV_ITEMS = [
  { id: 'overview', label: 'Overview', icon: 'layout-dashboard' },
  { id: 'submit', label: 'Submit Complaint', icon: 'plus-circle' },
  { id: 'complaints', label: 'My Complaints', icon: 'list' },
  { id: 'track', label: 'Track Complaint', icon: 'map-pin' },
  { id: 'notifications', label: 'Notifications', icon: 'bell' },
  { id: 'profile', label: 'My Profile', icon: 'user' },
];

let currentUser = null;
let submitMap, submitMarker;
let myComplaintsPage = 1;
let aiPredictionDebounce = null;
let lastAiPrediction = null;

/* ----------------------------------------------------------------- shell */
function renderSidebar() {
  const nav = document.getElementById('sidebarNav');
  nav.innerHTML = NAV_ITEMS.map(
    (item) => `<button class="nav-item" data-section="${item.id}">${icon(item.icon, 'icon-sm')}<span>${item.label}</span></button>`
  ).join('');
  nav.querySelectorAll('.nav-item').forEach((btn) => btn.addEventListener('click', () => goToSection(btn.dataset.section)));

  const logoutBtn = document.getElementById('logoutBtn');
  logoutBtn.innerHTML = `${icon('log-out', 'icon-sm')}<span>Log Out</span>`;
  logoutBtn.addEventListener('click', logout);

  document.getElementById('sidebarToggle').innerHTML = icon('menu');
  document.getElementById('notifIconSlot').innerHTML = icon('bell');
  document.getElementById('searchIconSlot').innerHTML = icon('search');
  document.getElementById('useGpsBtn').innerHTML = `${icon('map-pin', 'icon-sm')} Use My Location`;
  document.getElementById('detailsCloseBtn').innerHTML = icon('x');

  document.querySelectorAll('[data-goto]').forEach((el) =>
    el.addEventListener('click', (e) => {
      e.preventDefault();
      goToSection(el.dataset.goto);
    })
  );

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
  NAV_ITEMS.forEach((item) => {});
  document.querySelectorAll('.nav-item[data-section]').forEach((btn) => btn.classList.toggle('active', btn.dataset.section === sectionId));
  document.querySelectorAll('.content-section').forEach((sec) => sec.classList.toggle('active', sec.id === `section-${sectionId}`));
  const active = NAV_ITEMS.find((i) => i.id === sectionId);
  document.getElementById('pageTitle').textContent = active ? active.label : 'Overview';
  document.getElementById('sidebar').classList.remove('open');
  document.getElementById('sidebarOverlay').classList.remove('open');

  if (sectionId === 'complaints') loadMyComplaints();
  if (sectionId === 'notifications') loadNotifications();
  if (sectionId === 'submit' && submitMap) setTimeout(() => submitMap.invalidateSize(), 150);
}

function paintUserChip() {
  document.getElementById('userNameChip').textContent = currentUser.full_name.split(' ')[0];
  document.getElementById('avatarInitials').textContent = currentUser.full_name.charAt(0).toUpperCase();
  document.getElementById('welcomeSub').textContent = `Hi ${currentUser.full_name.split(' ')[0]}, here's a summary of your complaints.`;
  document.getElementById('profileName').value = currentUser.full_name;
  document.getElementById('profileEmail').value = currentUser.email;
  document.getElementById('profilePhone').value = currentUser.phone || '—';
  document.getElementById('profileCreated').value = formatDate(currentUser.created_at);
}

/* ----------------------------------------------------------------- overview */
async function loadOverview() {
  try {
    const data = await apiFetch('/citizen/dashboard');
    const s = data.stats;
    document.getElementById('overviewStats').innerHTML = `
      ${statCard('file-text', s.total_complaints, 'Total Complaints')}
      ${statCard('clock', s.pending_complaints, 'Pending')}
      ${statCard('refresh-ccw', s.in_progress, 'In Progress')}
      ${statCard('check-circle', s.resolved_complaints, 'Resolved')}
    `;
    const body = document.getElementById('recentComplaintsBody');
    if (!data.recent_complaints.length) {
      body.innerHTML = `<tr><td colspan="5"><div class="empty-state">${icon('inbox', 'icon-lg')}<p>No complaints yet.</p></div></td></tr>`;
    } else {
      body.innerHTML = data.recent_complaints
        .map(
          (c) => `<tr>
          <td class="table-link" style="cursor:pointer;" data-open-complaint="${c.id}">${c.complaint_number}</td>
          <td>${escapeHtml(c.title)}</td>
          <td>${statusBadgeHtml(c.status)}</td>
          <td>${priorityBadgeHtml(c.priority)}</td>
          <td>${formatDate(c.created_at)}</td>
        </tr>`
        )
        .join('');
      attachOpenHandlers(body);
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function statCard(iconName, value, label) {
  return `<div class="stat-card"><div class="stat-icon">${icon(iconName)}</div><div><div class="stat-value">${value}</div><div class="stat-label">${label}</div></div></div>`;
}

function attachOpenHandlers(container) {
  container.querySelectorAll('[data-open-complaint]').forEach((el) =>
    el.addEventListener('click', () => openComplaintDetails(el.dataset.openComplaint))
  );
}

/* ----------------------------------------------------------------- submit complaint */
function setupSubmitMap() {
  submitMap = L.map('submitMap').setView([20.5937, 78.9629], 5);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    attribution: '&copy; OpenStreetMap contributors',
  }).addTo(submitMap);
  submitMap.on('click', (e) => placeMarker(e.latlng.lat, e.latlng.lng));
}

function placeMarker(lat, lng) {
  if (submitMarker) submitMap.removeLayer(submitMarker);
  submitMarker = L.marker([lat, lng], { draggable: true }).addTo(submitMap);
  submitMarker.on('dragend', () => {
    const pos = submitMarker.getLatLng();
    document.getElementById('cLat').value = pos.lat;
    document.getElementById('cLng').value = pos.lng;
  });
  document.getElementById('cLat').value = lat;
  document.getElementById('cLng').value = lng;
  submitMap.setView([lat, lng], 15);
}

function setupGpsButton() {
  document.getElementById('useGpsBtn').addEventListener('click', () => {
    const statusEl = document.getElementById('gpsStatus');
    if (!navigator.geolocation) {
      statusEl.textContent = 'Geolocation is not supported by this browser.';
      return;
    }
    statusEl.textContent = 'Locating…';
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        placeMarker(pos.coords.latitude, pos.coords.longitude);
        statusEl.textContent = 'Location captured. Drag the pin to fine-tune it.';
      },
      () => {
        statusEl.textContent = 'Could not get your location. You can click the map or type an address instead.';
      },
      { enableHighAccuracy: true, timeout: 8000 }
    );
  });
}

function setupImagePreview() {
  document.getElementById('cImage').addEventListener('change', (e) => {
    const file = e.target.files[0];
    const preview = document.getElementById('imagePreview');
    if (!file) {
      preview.style.display = 'none';
      return;
    }
    preview.src = URL.createObjectURL(file);
    preview.style.display = 'block';
  });
}

function setupAiPreview() {
  const titleEl = document.getElementById('cTitle');
  const descEl = document.getElementById('cDescription');
  const box = document.getElementById('aiPredictionBox');

  async function runPrediction() {
    const title = titleEl.value.trim();
    const description = descEl.value.trim();
    if (title.length < 4 && description.length < 8) return;
    try {
      const data = await apiFetch('/ai/classify', { method: 'POST', body: { title, description } });
      lastAiPrediction = data.prediction;
      if (!data.prediction.model_loaded) {
        box.innerHTML = `${icon('alert-triangle', 'icon-sm')} AI model not trained yet -- an administrator will categorize this complaint manually.`;
      } else if (data.prediction.needs_review) {
        box.innerHTML = `${icon('alert-triangle', 'icon-sm')} Best guess: <strong>${escapeHtml(data.prediction.category)}</strong> (confidence ${(data.prediction.confidence * 100).toFixed(0)}%) -- too uncertain to auto-assign, an administrator will confirm the category.`;
      } else {
        box.innerHTML = `${icon('check-circle', 'icon-sm')} Suggested category: <strong>${escapeHtml(data.prediction.category)}</strong> (confidence ${(data.prediction.confidence * 100).toFixed(0)}%) → routed to <strong>${escapeHtml(data.prediction.department_name)}</strong>.`;
      }
    } catch (err) {
      // Non-fatal -- the live preview is a convenience, not required to submit.
    }
  }

  [titleEl, descEl].forEach((el) =>
    el.addEventListener('input', () => {
      clearTimeout(aiPredictionDebounce);
      aiPredictionDebounce = setTimeout(runPrediction, 600);
    })
  );
}

function setupComplaintForm() {
  const form = document.getElementById('complaintForm');
  const btn = document.getElementById('submitComplaintBtn');
  if (!form || !btn) return;

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const title = document.getElementById('cTitle').value.trim();
    const description = document.getElementById('cDescription').value.trim();
    const priority = document.getElementById('cPriority').value;
    const lat = document.getElementById('cLat').value;
    const lng = document.getElementById('cLng').value;
    const address = document.getElementById('cAddress').value.trim();
    const imageInput = document.getElementById('cImage');
    const imageFile = imageInput && imageInput.files ? imageInput.files[0] : null;

    if (!title || !description) {
      showToast('Please enter a title and description.', 'error');
      return;
    }
    if (!lat && !address) {
      showToast('Share your GPS location or type an address/landmark.', 'error');
      return;
    }

    const formData = new FormData();
    formData.append('title', title);
    formData.append('description', description);
    formData.append('priority', priority);
    if (lat) formData.append('latitude', lat);
    if (lng) formData.append('longitude', lng);
    if (address) formData.append('address', address);
    if (imageFile) formData.append('image', imageFile);

    setButtonLoading(btn, true, 'Submitting...');
    try {
      const data = await apiFetch('/complaints', { method: 'POST', body: formData });
      const complaint = data && data.complaint ? data.complaint : null;
      if (!complaint) throw new Error((data && data.message) || 'Complaint submitted but response was invalid.');
      showToast(`Complaint submitted! Tracking number: ${complaint.complaint_number}`, 'success', 7000);
      form.reset();
      const preview = document.getElementById('imagePreview');
      if (preview) { preview.style.display = 'none'; preview.src = ''; }
      const aiBox = document.getElementById('aiPredictionBox');
      if (aiBox) aiBox.textContent = 'Start typing a title and description to see a suggested category.';
      const latEl = document.getElementById('cLat');
      const lngEl = document.getElementById('cLng');
      if (latEl) latEl.value = '';
      if (lngEl) lngEl.value = '';
      if (submitMarker && submitMap) { submitMap.removeLayer(submitMarker); submitMarker = null; }
      goToSection('overview');
      loadOverview();
      loadMyComplaints(1).catch(() => {});
    } catch (err) {
      console.error('Complaint submission failed:', err);
      showToast(err.message || 'Could not submit complaint.', 'error', 6000);
    } finally {
      setButtonLoading(btn, false);
    }
  });
}

/* ----------------------------------------------------------------- my complaints */
async function loadMyComplaints(page = 1) {
  myComplaintsPage = page;
  const body = document.getElementById('myComplaintsBody');
  body.innerHTML = `<tr><td colspan="8"><div class="skeleton skeleton-row"></div></td></tr>`;

  const search = document.getElementById('myComplaintsSearch').value.trim();
  const status = document.getElementById('myComplaintsStatus').value;
  const params = new URLSearchParams({ page, per_page: 10 });
  if (search) params.set('search', search);
  if (status) params.set('status', status);

  try {
    const data = await apiFetch(`/complaints?${params.toString()}`);
    if (!data.complaints.length) {
      body.innerHTML = `<tr><td colspan="8"><div class="empty-state">${icon('inbox', 'icon-lg')}<h3>No complaints found</h3><p class="text-sm">Try adjusting your search or filters.</p></div></td></tr>`;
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
          <td><button class="btn btn-outline btn-sm" data-open-complaint="${c.id}">View</button></td>
        </tr>`
        )
        .join('');
      attachOpenHandlers(body);
    }
    renderPagination(document.getElementById('myComplaintsPagination'), data.page, data.pages, loadMyComplaints);
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function renderPagination(container, page, pages, onChange) {
  if (pages <= 1) { container.innerHTML = ''; return; }
  let buttons = '';
  for (let i = 1; i <= pages; i++) {
    buttons += `<button data-page="${i}" aria-current="${i === page}">${i}</button>`;
  }
  container.innerHTML = `
    <span class="text-sm text-muted">Page ${page} of ${pages}</span>
    <div class="page-controls">
      <button data-page="${page - 1}" ${page <= 1 ? 'disabled' : ''}>${icon('chevron-left', 'icon-sm')}</button>
      ${buttons}
      <button data-page="${page + 1}" ${page >= pages ? 'disabled' : ''}>${icon('chevron-right', 'icon-sm')}</button>
    </div>`;
  container.querySelectorAll('button[data-page]').forEach((btn) =>
    btn.addEventListener('click', () => onChange(parseInt(btn.dataset.page, 10)))
  );
}

function setupMyComplaintsFilters() {
  const statusSelect = document.getElementById('myComplaintsStatus');
  ['Submitted', 'Categorized', 'Assigned', 'Acknowledged', 'In Progress', 'Resolved', 'Reopened', 'Closed'].forEach((s) => {
    const opt = document.createElement('option');
    opt.value = s;
    opt.textContent = s;
    statusSelect.appendChild(opt);
  });
  let debounceTimer;
  document.getElementById('myComplaintsSearch').addEventListener('input', () => {
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => loadMyComplaints(1), 400);
  });
  statusSelect.addEventListener('change', () => loadMyComplaints(1));
}

/* ----------------------------------------------------------------- complaint details modal */
async function openComplaintDetails(id) {
  const overlay = document.getElementById('detailsModalOverlay');
  const body = document.getElementById('detailsBody');
  overlay.classList.add('open');
  body.innerHTML = `<div class="skeleton skeleton-row"></div><div class="skeleton skeleton-row"></div>`;

  try {
    const data = await apiFetch(`/complaints/${id}`);
    const c = data.complaint;
    document.getElementById('detailsTitle').textContent = c.complaint_number;

    const historyHtml = c.history
      .map((h) => `<li><div class="t-status">${escapeHtml(h.new_status)}</div><div class="t-meta">${formatDateTime(h.created_at)} ${h.remarks ? '— ' + escapeHtml(h.remarks) : ''}</div></li>`)
      .join('');

    let feedbackHtml = '';
    if ((c.status === 'Resolved' || c.status === 'Closed')) {
      if (c.feedback) {
        feedbackHtml = `<div class="panel" style="margin-top:var(--space-4);"><h3 style="font-size:var(--fs-base);">Your feedback</h3><div class="rating-stars">${'★'.repeat(c.feedback.rating)}${'☆'.repeat(5 - c.feedback.rating)}</div><p class="text-sm mt-2">${escapeHtml(c.feedback.comments || '')}</p></div>`;
      } else {
        feedbackHtml = `
          <div class="panel" style="margin-top:var(--space-4);">
            <h3 style="font-size:var(--fs-base);">Rate this resolution</h3>
            <div class="flex gap-2 mt-2" id="ratingStars">
              ${[1, 2, 3, 4, 5].map((n) => `<button type="button" class="btn-icon btn-ghost" data-rating="${n}" style="font-size:22px;color:var(--color-warning);">☆</button>`).join('')}
            </div>
            <textarea id="feedbackComments" placeholder="Optional comments" class="mt-2"></textarea>
            <button class="btn btn-primary mt-2" id="submitFeedbackBtn" disabled>Submit Feedback</button>
          </div>`;
      }
    }

    body.innerHTML = `
      <div class="flex items-center gap-3" style="margin-bottom:var(--space-4);">
        ${statusBadgeHtml(c.status)} ${priorityBadgeHtml(c.priority)} ${overdueBadgeHtml(c.is_overdue)}
      </div>
      <h3 style="font-size:var(--fs-base);">${escapeHtml(c.title)}</h3>
      <p class="text-sm">${escapeHtml(c.description)}</p>
      <div class="grid-3" style="margin:var(--space-4) 0;">
        <div><div class="text-xs text-muted">Category</div><div class="text-sm" style="font-weight:600;">${escapeHtml(c.final_category || c.predicted_category || 'Pending')}</div></div>
        <div><div class="text-xs text-muted">Department</div><div class="text-sm" style="font-weight:600;">${escapeHtml(c.department_name || 'Not yet assigned')}</div></div>
        <div><div class="text-xs text-muted">SLA deadline</div><div class="text-sm" style="font-weight:600;">${c.sla_deadline ? formatDateTime(c.sla_deadline) : '—'}</div></div>
      </div>
      ${c.image_url ? `<img src="${fileUrl(c.image_url)}" class="photo-preview" alt="Complaint photo">` : ''}
      ${c.latitude ? `<div class="map-box mt-4" id="detailsMap"></div>` : ''}
      ${c.address ? `<p class="text-sm mt-2">${icon('map-pin', 'icon-sm')} ${escapeHtml(c.address)}</p>` : ''}
      ${c.resolution_remarks ? `<div class="panel" style="margin-top:var(--space-4);"><h3 style="font-size:var(--fs-base);">Resolution notes</h3><p class="text-sm">${escapeHtml(c.resolution_remarks)}</p>${c.resolution_image_url ? `<img src="${fileUrl(c.resolution_image_url)}" class="photo-preview" alt="Resolution photo">` : ''}</div>` : ''}
      <h3 class="mt-4" style="font-size:var(--fs-base);">Status timeline</h3>
      <ul class="timeline">${historyHtml}</ul>
      ${feedbackHtml}
    `;

    if (c.latitude && c.longitude) {
      setTimeout(() => {
        const map = L.map('detailsMap').setView([c.latitude, c.longitude], 15);
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { attribution: '&copy; OpenStreetMap' }).addTo(map);
        L.marker([c.latitude, c.longitude]).addTo(map);
      }, 100);
    }

    if (!c.feedback && (c.status === 'Resolved' || c.status === 'Closed')) {
      let selectedRating = 0;
      const starButtons = body.querySelectorAll('[data-rating]');
      starButtons.forEach((btn) => {
        btn.addEventListener('click', () => {
          selectedRating = parseInt(btn.dataset.rating, 10);
          starButtons.forEach((b) => (b.textContent = parseInt(b.dataset.rating, 10) <= selectedRating ? '★' : '☆'));
          document.getElementById('submitFeedbackBtn').disabled = false;
        });
      });
      document.getElementById('submitFeedbackBtn').addEventListener('click', async () => {
        try {
          await apiFetch(`/complaints/${id}/feedback`, {
            method: 'POST',
            body: { rating: selectedRating, comments: document.getElementById('feedbackComments').value.trim() },
          });
          showToast('Thanks for your feedback!', 'success');
          openComplaintDetails(id);
        } catch (err) {
          showToast(err.message, 'error');
        }
      });
    }
  } catch (err) {
    body.innerHTML = `<p class="text-sm" style="color:var(--color-danger);">${escapeHtml(err.message)}</p>`;
  }
}

function setupModal() {
  document.getElementById('detailsCloseBtn').addEventListener('click', () => document.getElementById('detailsModalOverlay').classList.remove('open'));
  document.getElementById('detailsModalOverlay').addEventListener('click', (e) => {
    if (e.target.id === 'detailsModalOverlay') e.currentTarget.classList.remove('open');
  });
}

/* ----------------------------------------------------------------- notifications */
async function loadNotifications() {
  const panel = document.getElementById('notificationsPanel');
  panel.innerHTML = `<div class="skeleton skeleton-row"></div>`;
  try {
    const data = await apiFetch('/notifications');
    updateNotifDot(data.unread_count);
    if (!data.notifications.length) {
      panel.innerHTML = `<div class="empty-state">${icon('bell', 'icon-lg')}<h3>No notifications yet</h3></div>`;
      return;
    }
    panel.innerHTML = data.notifications
      .map(
        (n) => `
        <div class="flex items-start gap-3" style="padding:var(--space-3) 0;border-bottom:1px solid var(--color-border);${n.is_read ? '' : 'background:var(--color-blue-light);'}">
          <span style="color:var(--color-blue);">${icon('bell', 'icon-sm')}</span>
          <div style="flex:1;">
            <div class="text-sm" style="font-weight:700;">${escapeHtml(n.title)}</div>
            <div class="text-sm text-muted">${escapeHtml(n.message)}</div>
            <div class="text-xs text-muted mt-2">${timeAgo(n.created_at)}</div>
          </div>
          ${!n.is_read ? `<button class="btn btn-ghost btn-sm" data-mark-read="${n.id}">Mark read</button>` : ''}
        </div>`
      )
      .join('');
    panel.querySelectorAll('[data-mark-read]').forEach((btn) =>
      btn.addEventListener('click', async () => {
        await apiFetch(`/notifications/${btn.dataset.markRead}/read`, { method: 'PATCH' });
        loadNotifications();
      })
    );
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function updateNotifDot(unreadCount) {
  document.getElementById('notifDot').style.display = unreadCount > 0 ? 'block' : 'none';
}

async function pollNotificationCount() {
  try {
    const data = await apiFetch('/notifications?unread_only=true');
    updateNotifDot(data.unread_count);
  } catch (err) {
    /* ignore */
  }
}

/* ----------------------------------------------------------------- dashboard track */
function setupDashboardTrack() {
  document.getElementById('dashboardTrackForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const number = document.getElementById('dashboardTrackingNumber').value.trim();
    const resultEl = document.getElementById('dashboardTrackResult');
    if (!number) return;
    resultEl.innerHTML = `<div class="skeleton skeleton-row"></div>`;
    try {
      const data = await apiFetch(`/complaints/track/${encodeURIComponent(number)}`);
      const c = data.complaint;
      resultEl.innerHTML = `
        <div class="card card-pad">
          <div class="flex items-center justify-between"><h3 style="margin:0;">${c.complaint_number}</h3>${statusBadgeHtml(c.status)}</div>
          <p class="text-sm mt-2">${escapeHtml(c.title)}</p>
          <p class="text-xs text-muted">Department: ${escapeHtml(c.department_name || 'Not yet assigned')} • Filed ${formatDate(c.created_at)}</p>
        </div>`;
    } catch (err) {
      resultEl.innerHTML = `<div class="empty-state card">${icon('x-circle', 'icon-lg')}<p>${escapeHtml(err.message)}</p></div>`;
    }
  });
}

/* ----------------------------------------------------------------- init */
document.addEventListener('DOMContentLoaded', () => {
  currentUser = requireAuth(['citizen']);
  if (!currentUser) return;

  renderSidebar();
  paintUserChip();
  goToSection('overview');
  loadOverview();
  setupSubmitMap();
  setupGpsButton();
  setupImagePreview();
  setupAiPreview();
  setupComplaintForm();
  setupMyComplaintsFilters();
  setupModal();
  setupDashboardTrack();
  pollNotificationCount();
  setInterval(pollNotificationCount, 60000);

  document.getElementById('notifBtn').addEventListener('click', () => goToSection('notifications'));
});
