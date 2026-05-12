/* app.js — CV Parser UI */
'use strict';

// ── Utilities ────────────────────────────────────────────────────────────────

function fmt_size(bytes) {
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1048576) return (bytes / 1024).toFixed(1) + ' KB';
  return (bytes / 1048576).toFixed(1) + ' MB';
}

function fmt_date(ts) {
  return new Date(ts * 1000).toLocaleDateString('en-GB', {
    day: '2-digit', month: 'short', year: 'numeric',
    hour: '2-digit', minute: '2-digit'
  });
}

let _toast_timer;
function toast(msg, type = '') {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className = 'toast show' + (type ? ' ' + type : '');
  clearTimeout(_toast_timer);
  _toast_timer = setTimeout(() => { el.className = 'toast'; }, 3000);
}

async function api(url, opts = {}) {
  const r = await fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    ...opts
  });
  return r.json();
}

// ── Navigation ───────────────────────────────────────────────────────────────

document.querySelectorAll('.nav-item').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.nav-item').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById(btn.dataset.panel).classList.add('active');

    // Refresh data when switching panels
    if (btn.dataset.panel === 'panel-run')     refresh_run_panel();
    if (btn.dataset.panel === 'panel-reports') load_reports();
  });
});

// ── Config Status ────────────────────────────────────────────────────────────

async function check_config() {
  try {
    const d = await api('/config-status');
    dot('dot-groq', d.groq_key_set);
    dot('dot-smtp', d.smtp_set);
    document.getElementById('threshold-label').textContent = `Threshold: ${d.threshold}/100`;
  } catch {}
}

function dot(id, ok) {
  const el = document.getElementById(id);
  el.className = 'status-dot ' + (ok ? 'ok' : 'err');
}

// ── Tabs (upload panel) ──────────────────────────────────────────────────────

document.querySelectorAll('.tab').forEach(tab => {
  tab.addEventListener('click', () => {
    const card = tab.closest('.card');
    card.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    card.querySelectorAll('.tab-content').forEach(tc => tc.classList.remove('active'));
    tab.classList.add('active');
    document.getElementById(tab.dataset.tab).classList.add('active');
  });
});

// ── CV Upload ────────────────────────────────────────────────────────────────

const cv_input = document.getElementById('cv-input');
const cv_drop  = document.getElementById('cv-drop');

cv_input.addEventListener('change', () => upload_cvs(cv_input.files));
cv_drop.addEventListener('click', () => cv_input.click());
setup_drop(cv_drop, files => upload_cvs(files));

async function upload_cvs(files) {
  if (!files || !files.length) return;
  const form = new FormData();
  Array.from(files).forEach(f => form.append('files', f));
  try {
    const r = await fetch('/upload/cvs', { method: 'POST', body: form });
    const d = await r.json();
    if (d.saved && d.saved.length) {
      toast(`Uploaded ${d.saved.length} CV(s)`, 'success');
      load_cv_list();
    }
    if (d.skipped && d.skipped.length) {
      toast(`Skipped: ${d.skipped.join(', ')}`, 'error');
    }
  } catch {
    toast('Upload failed', 'error');
  }
}

async function load_cv_list() {
  const list = document.getElementById('cv-file-list');
  const badge = document.getElementById('cv-count');
  try {
    const files = await api('/files/cvs');
    badge.textContent = `${files.length} file${files.length !== 1 ? 's' : ''}`;
    if (!files.length) {
      list.innerHTML = '<li class="empty-hint">No CVs uploaded yet.</li>';
      return;
    }
    list.innerHTML = files.map(f => `
      <li class="file-item">
        <span class="file-item-name" title="${f.name}">${f.name}</span>
        <span class="file-item-size">${fmt_size(f.size)}</span>
        <button class="file-delete" title="Remove" onclick="delete_cv('${f.name}')">×</button>
      </li>`).join('');
  } catch {}
}

async function delete_cv(name) {
  await api(`/files/cvs/${encodeURIComponent(name)}`, { method: 'DELETE' });
  load_cv_list();
  toast(`Removed ${name}`);
}

// ── Job Upload ───────────────────────────────────────────────────────────────

const job_input = document.getElementById('job-input');
const job_drop  = document.getElementById('job-drop');

job_input.addEventListener('change', () => upload_job_file(job_input.files[0]));
job_drop.addEventListener('click', () => job_input.click());
setup_drop(job_drop, files => upload_job_file(files[0]));

async function upload_job_file(file) {
  if (!file) return;
  const form = new FormData();
  form.append('file', file);
  try {
    const r = await fetch('/upload/job', { method: 'POST', body: form });
    const d = await r.json();
    if (d.error) { toast(d.error, 'error'); return; }
    toast(`Saved: ${d.saved}`, 'success');
    load_job_list();
  } catch {
    toast('Upload failed', 'error');
  }
}

document.getElementById('save-job-text').addEventListener('click', async () => {
  const title = document.getElementById('job-title').value.trim();
  const body  = document.getElementById('job-body').value.trim();
  if (!title || !body) { toast('Title and description are required', 'error'); return; }
  const d = await api('/upload/job-text', {
    method: 'POST',
    body: JSON.stringify({ title, body })
  });
  if (d.error) { toast(d.error, 'error'); return; }
  toast(`Saved: ${d.saved}`, 'success');
  document.getElementById('job-title').value = '';
  document.getElementById('job-body').value  = '';
  load_job_list();
});

async function load_job_list() {
  const list  = document.getElementById('job-file-list');
  const badge = document.getElementById('job-count');
  try {
    const files = await api('/files/jobs');
    badge.textContent = `${files.length} file${files.length !== 1 ? 's' : ''}`;
    if (!files.length) {
      list.innerHTML = '<li class="empty-hint">No job descriptions uploaded yet.</li>';
      return;
    }
    list.innerHTML = files.map(f => `
      <li class="file-item">
        <span class="file-item-name" title="${f.name}">${f.title || f.name}</span>
        <span class="file-item-size">${fmt_size(f.size)}</span>
        <button class="file-delete" title="Remove" onclick="delete_job('${f.name}')">×</button>
      </li>`).join('');
  } catch {}
}

async function delete_job(name) {
  await api(`/files/jobs/${encodeURIComponent(name)}`, { method: 'DELETE' });
  load_job_list();
  toast(`Removed ${name}`);
}

// ── Run Panel ─────────────────────────────────────────────────────────────────

async function refresh_run_panel() {
  const [cvs, jobs] = await Promise.all([api('/files/cvs'), api('/files/jobs')]);
  render_select_list('run-cv-list', cvs, 'cv');
  render_select_list('run-job-list', jobs, 'job');
  update_run_summary();
}

function render_select_list(list_id, files, type) {
  const list = document.getElementById(list_id);
  if (!files.length) {
    list.innerHTML = '<li class="empty-hint">No files uploaded yet.</li>';
    return;
  }
  list.innerHTML = files.map(f => {
    const label = type === 'job' && f.title ? f.title : f.name;
    return `
    <li class="select-item" onclick="toggle_select(this)">
      <input type="checkbox" value="${f.name}" onchange="update_run_summary()" />
      <span class="select-item-label" title="${f.name}">${label}</span>
    </li>`;
  }).join('');
}

function toggle_select(li) {
  const cb = li.querySelector('input[type=checkbox]');
  cb.checked = !cb.checked;
  li.classList.toggle('selected', cb.checked);
  update_run_summary();
}

function update_run_summary() {
  const cvs  = checked_values('run-cv-list');
  const jobs = checked_values('run-job-list');
  document.getElementById('sum-cvs').textContent  = cvs.length;
  document.getElementById('sum-jobs').textContent = jobs.length;
  document.getElementById('btn-run').disabled     = !(cvs.length && jobs.length);
}

function checked_values(list_id) {
  return Array.from(
    document.querySelectorAll(`#${list_id} input[type=checkbox]:checked`)
  ).map(cb => cb.value);
}

document.getElementById('select-all-cvs').addEventListener('click', () => {
  select_all('run-cv-list'); update_run_summary();
});
document.getElementById('select-all-jobs').addEventListener('click', () => {
  select_all('run-job-list'); update_run_summary();
});

function select_all(list_id) {
  document.querySelectorAll(`#${list_id} .select-item`).forEach(li => {
    const cb = li.querySelector('input[type=checkbox]');
    cb.checked = true;
    li.classList.add('selected');
  });
}

// ── Run Execution ─────────────────────────────────────────────────────────────

let _poll_interval;

document.getElementById('btn-run').addEventListener('click', async () => {
  const cvs     = checked_values('run-cv-list');
  const jobs    = checked_values('run-job-list');
  const no_email = document.getElementById('opt-no-email').checked;

  if (!cvs.length || !jobs.length) return;

  const log_box = document.getElementById('log-box');
  const log_lines = document.getElementById('log-lines');
  const log_status = document.getElementById('log-status-label');
  const spinner = document.getElementById('log-spinner');
  const result_box = document.getElementById('result-summary');

  log_box.style.display = 'block';
  log_lines.innerHTML   = '';
  result_box.style.display = 'none';
  log_status.textContent = 'Running…';
  spinner.className = 'log-spinner';
  document.getElementById('btn-run').disabled = true;

  const d = await api('/run', {
    method: 'POST',
    body: JSON.stringify({ cvs, jobs, no_email })
  });

  if (d.error) {
    add_log(d.error, 'err');
    log_status.textContent = 'Failed';
    spinner.className = 'log-spinner done';
    document.getElementById('btn-run').disabled = false;
    return;
  }

  const run_id = d.run_id;
  let seen_logs = 0;

  clearInterval(_poll_interval);
  _poll_interval = setInterval(async () => {
    const status = await api(`/run/${run_id}/status`);
    const new_logs = status.log.slice(seen_logs);
    new_logs.forEach(m => add_log(m));
    seen_logs = status.log.length;

    if (status.status === 'done') {
      clearInterval(_poll_interval);
      spinner.className = 'log-spinner done';
      log_status.textContent = 'Complete';
      render_result_summary(status.result, result_box);
      result_box.style.display = 'block';
      document.getElementById('btn-run').disabled = false;
      load_reports();
      toast('Analysis complete', 'success');
    } else if (status.status === 'error') {
      clearInterval(_poll_interval);
      spinner.className = 'log-spinner done';
      log_status.textContent = 'Error';
      add_log(status.error || 'Unknown error', 'err');
      document.getElementById('btn-run').disabled = false;
    }
  }, 1200);
});

function add_log(msg, cls = '') {
  const li = document.createElement('li');
  if (cls) li.className = cls;
  li.textContent = msg;
  const lines = document.getElementById('log-lines');
  lines.appendChild(li);
  lines.scrollTop = lines.scrollHeight;
}

function render_result_summary(results, container) {
  if (!results || !results.length) return;
  container.innerHTML = results.map(r => {
    const report_link = r.html_report
      ? `<a href="/results/${encodeURIComponent(r.html_report.split('/').pop())}" 
             target="_blank" class="result-open">Open Report →</a>`
      : '';
    return `
    <div class="result-job">
      <div class="result-job-title">${r.job_title || 'Unknown'}</div>
      <div class="result-stats">
        <span class="result-stat">CVs: <strong>${r.cv_count || 0}</strong></span>
        <span class="result-stat">Shortlisted: <strong>${r.shortlisted || 0}</strong></span>
        <span class="result-stat">Ranked: <strong>${(r.ranked || []).length}</strong></span>
      </div>
      ${report_link}
    </div>`;
  }).join('');
}

// ── Reports ──────────────────────────────────────────────────────────────────

async function load_reports() {
  const list = document.getElementById('reports-list');
  try {
    const reports = await api('/results');
    if (!reports.length) {
      list.innerHTML = '<li class="empty-hint">No reports generated yet.</li>';
      return;
    }
    list.innerHTML = reports.map(r => `
      <li class="report-item">
        <div>
          <div class="report-name">${r.name}</div>
          <div class="report-meta">${fmt_date(r.modified)} · ${fmt_size(r.size)}</div>
        </div>
        <a href="/results/${encodeURIComponent(r.name)}" target="_blank" class="report-open">
          Open →
        </a>
      </li>`).join('');
  } catch {}
}

// ── Drop Zone Helper ─────────────────────────────────────────────────────────

function setup_drop(zone, callback) {
  zone.addEventListener('dragover', e => {
    e.preventDefault();
    zone.classList.add('drag-over');
  });
  zone.addEventListener('dragleave', () => zone.classList.remove('drag-over'));
  zone.addEventListener('drop', e => {
    e.preventDefault();
    zone.classList.remove('drag-over');
    callback(e.dataTransfer.files);
  });
}

// ── Init ─────────────────────────────────────────────────────────────────────

check_config();
load_cv_list();
load_job_list();
