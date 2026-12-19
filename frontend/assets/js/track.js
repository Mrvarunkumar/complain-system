function renderTrackResult(complaint) {
  const el = document.getElementById('trackResult');
  const historyHtml = (complaint.history || [])
    .map(
      (h) => `
      <li>
        <div class="t-status">${escapeHtml(h.new_status)}</div>
        <div class="t-meta">${formatDateTime(h.created_at)}</div>
      </li>`
    )
    .join('');

  el.innerHTML = `
    <div class="card card-pad">
      <div class="flex items-center justify-between" style="flex-wrap:wrap;gap:12px;">
        <div>
          <div class="text-sm text-muted">Tracking number</div>
          <h2 style="margin:2px 0 0;">${escapeHtml(complaint.complaint_number)}</h2>
        </div>
        ${statusBadgeHtml(complaint.status)}
      </div>
      <div class="grid-3 mt-4" style="margin-bottom:var(--space-4);">
        <div><div class="text-xs text-muted">Title</div><div class="text-sm" style="font-weight:600;">${escapeHtml(complaint.title)}</div></div>
        <div><div class="text-xs text-muted">Category</div><div class="text-sm" style="font-weight:600;">${escapeHtml(complaint.final_category || 'Pending review')}</div></div>
        <div><div class="text-xs text-muted">Department</div><div class="text-sm" style="font-weight:600;">${escapeHtml(complaint.department_name || 'Not yet assigned')}</div></div>
      </div>
      <div class="grid-3" style="margin-bottom:var(--space-5);">
        <div><div class="text-xs text-muted">Submitted</div><div class="text-sm">${formatDate(complaint.created_at)}</div></div>
        <div><div class="text-xs text-muted">Resolved</div><div class="text-sm">${complaint.resolved_at ? formatDate(complaint.resolved_at) : '—'}</div></div>
      </div>
      <h3 style="font-size:var(--fs-base);">Progress timeline</h3>
      <ul class="timeline">${historyHtml || '<li><div class="t-status">No updates yet</div></li>'}</ul>
    </div>
  `;
}

document.addEventListener('DOMContentLoaded', () => {
  const form = document.getElementById('trackForm');
  if (!form) return;

  const params = new URLSearchParams(window.location.search);
  const prefill = params.get('number');
  if (prefill) document.getElementById('trackingNumber').value = prefill;

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const number = document.getElementById('trackingNumber').value.trim();
    const resultEl = document.getElementById('trackResult');
    const submitBtn = document.getElementById('trackSubmit');
    if (!number) return;

    submitBtn.disabled = true;
    submitBtn.textContent = 'Searching…';
    resultEl.innerHTML = '<div class="skeleton skeleton-row"></div><div class="skeleton skeleton-row"></div>';

    try {
      const data = await apiFetch(`/complaints/track/${encodeURIComponent(number)}`);
      renderTrackResult(data.complaint);
    } catch (err) {
      resultEl.innerHTML = `
        <div class="empty-state card">
          ${icon('x-circle', 'icon-lg')}
          <h3>${escapeHtml(err.message || 'No complaint found with that tracking number.')}</h3>
          <p class="text-sm">Double-check the tracking number and try again.</p>
        </div>`;
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = 'Track';
    }
  });

  if (prefill) form.dispatchEvent(new Event('submit'));
});
