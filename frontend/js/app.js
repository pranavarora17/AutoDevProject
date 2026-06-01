// app.js — Main application logic //

const API = 'http://localhost:8000';
let currentJobId = null;
let pollInterval = null;
let allResults = [];
let sortCol = 'feasibility_score';
let sortAsc = false;

//Toast
window.showToast = function(msg, type = 'info') {
  const c = document.getElementById('toast-container');
  const el = document.createElement('div');
  el.className = `toast toast-${type}`;
  el.textContent = msg;
  c.appendChild(el);
  setTimeout(() => {
    el.style.opacity = '0';
    el.style.transform = 'translateY(4px)';
    el.style.transition = '0.2s ease';
    setTimeout(() => el.remove(), 200);
  }, 3500);
};

//Utilities
function showSection(id) {
  const el = document.getElementById(id);
  if (el) { el.style.display = ''; el.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
}

function setApiStatus(text, ok = true) {
  const el = document.getElementById('api-status');
  const dot = document.getElementById('status-dot');
  if (el) el.textContent = text;
  if (dot) dot.style.background = ok ? '#4ade80' : '#f87171';
}

//Health check
async function checkHealth() {
  try {
    const r = await fetch(`${API}/api/health`);
    if (r.ok) {
      const data = await r.json();
      const dockerStr = data.docker_available ? ' · Docker OK' : ' · Docker offline';
      setApiStatus('API Connected' + dockerStr, true);
      return true;
    }
  } catch (_) {}
  setApiStatus('API Offline', false);
  return false;
}

//Upload & start analysis
window.startAnalysis = async function(file) {
  const btn = document.getElementById('analyze-btn');
  btn.disabled = true;
  btn.innerHTML = '<div class="spinner" style="width:14px;height:14px;border-width:2px;border-top-color:#fff"></div> Uploading…';

  const fd = new FormData();
  fd.append('file', file);

  try {
    const res = await fetch(`${API}/api/upload`, { method: 'POST', body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Upload failed');

    currentJobId = data.job_id;
    window.showToast(`Analysis started — ${data.total_repos} repos queued`, 'success');
    startPolling(data.job_id, data.total_repos);
  } catch (e) {
    window.showToast(`Error: ${e.message}`, 'error');
    btn.disabled = false;
    btn.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/></svg> Start Analysis';
  }
};

//Polling
function startPolling(jobId, total) {
  showSection('progress-section');
  updateProgress(0, total);

  if (pollInterval) clearInterval(pollInterval);
  pollInterval = setInterval(async () => {
    try {
      const r = await fetch(`${API}/api/job/${jobId}/status`);
      if (!r.ok) return;
      const status = await r.json();
      updateProgress(status.processed_repos, status.total_repos);

      if (status.status === 'completed') {
        clearInterval(pollInterval);
        await loadJobResults(jobId);
      } else if (status.status === 'failed') {
        clearInterval(pollInterval);
        window.showToast('Analysis job failed', 'error');
      }
    } catch (_) {}
  }, 2000);
}

function updateProgress(done, total) {
  const pct = total ? Math.round((done / total) * 100) : 0;
  document.getElementById('progress-bar').style.width = pct + '%';
  document.getElementById('progress-meta').textContent = `${done} / ${total} repos`;
  const label = document.getElementById('progress-label');
  if (label) label.textContent = done < total ? `Analyzing repositories… (${pct}%)` : 'Finishing up…';
}

//Load results
async function loadJobResults(jobId) {
  try {
    const r = await fetch(`${API}/api/job/${jobId}/results`);
    const data = await r.json();
    allResults = data.results || [];
    window.showToast(`Analysis complete — ${allResults.length} repos processed`, 'success');
    document.getElementById('progress-section').style.display = 'none';
    renderDashboard();
    renderTable();
    showSection('dashboard-section');
    showSection('results-section');
  } catch (e) {
    window.showToast('Failed to load results', 'error');
  }
}

//Dashboard
function renderDashboard() {
  const buildable = allResults.filter(r => r.feasibility_status === 'Buildable').length;
  const fixable   = allResults.filter(r => r.feasibility_status === 'Buildable with Fixes').length;
  const failed    = allResults.filter(r => r.feasibility_status === 'Non-Buildable').length;
  const total     = allResults.length;
  const avgScore  = total ? (allResults.reduce((s, r) => s + r.feasibility_score, 0) / total).toFixed(1) : 0;

  document.getElementById('kpi-total').textContent = total;
  document.getElementById('kpi-buildable').textContent = buildable;
  document.getElementById('kpi-fixable').textContent = fixable;
  document.getElementById('kpi-failed').textContent = failed;
  document.getElementById('kpi-score').textContent = avgScore;

  const langCounts = {}, fwCounts = {}, catCounts = {}, btCounts = {};
  for (const r of allResults) {
    const cat = r.category || 'Unknown';
    catCounts[cat] = (catCounts[cat] || 0) + 1;
    if (r.build_type) btCounts[r.build_type] = (btCounts[r.build_type] || 0) + 1;
    for (const lang of Object.keys(r.tech_stack?.languages || {}))
      langCounts[lang] = (langCounts[lang] || 0) + 1;
    for (const fw of [...(r.tech_stack?.frontend||[]), ...(r.tech_stack?.backend||[])])
      fwCounts[fw] = (fwCounts[fw] || 0) + 1;
  }

  const topLangs = Object.fromEntries(Object.entries(langCounts).sort(([,a],[,b])=>b-a).slice(0,8));
  const topFw    = Object.fromEntries(Object.entries(fwCounts).sort(([,a],[,b])=>b-a).slice(0,10));

  renderAllCharts({
    buildable, buildable_with_fixes: fixable, non_buildable: failed,
    errors: allResults.filter(r => r.feasibility_status === 'Error').length,
    category_distribution: catCounts,
    build_type_distribution: btCounts,
    top_languages: topLangs,
    top_frameworks: topFw,
  });
}

//Results Table
function getFilteredResults() {
  const search  = (document.getElementById('search-input')?.value || '').toLowerCase();
  const statusF = document.getElementById('filter-status')?.value || '';
  const catF    = document.getElementById('filter-category')?.value || '';
  return allResults.filter(r => {
    const name = (r.repo_name + ' ' + r.owner + ' ' + r.full_name).toLowerCase();
    if (search && !name.includes(search)) return false;
    if (statusF && r.feasibility_status !== statusF) return false;
    if (catF && r.category !== catF) return false;
    return true;
  }).sort((a, b) => {
    const va = a[sortCol], vb = b[sortCol];
    if (typeof va === 'number') return sortAsc ? va - vb : vb - va;
    return sortAsc ? String(va||'').localeCompare(String(vb||'')) : String(vb||'').localeCompare(String(va||''));
  });
}

function statusBadge(status) {
  const map = {
    'Buildable':            ['badge-buildable', 'Buildable'],
    'Buildable with Fixes': ['badge-fixable',   'Needs Fixes'],
    'Non-Buildable':        ['badge-failed',    'Non-Buildable'],
    'Error':                ['badge-error',     'Error'],
  };
  const [cls, label] = map[status] || ['badge-error', status];
  return `<span class="status-badge ${cls}">${label}</span>`;
}

function scorePill(score) {
  const cls = score >= 70 ? 'score-high' : score >= 40 ? 'score-mid' : 'score-low';
  return `<span class="score-pill ${cls}">${score}</span>`;
}

function dockerBadge(r) {
  if (!r.docker_attempted) return `<span class="docker-badge docker-skip">—</span>`;
  if (r.docker_timed_out)  return `<span class="docker-badge docker-skip">Timeout</span>`;
  if (r.docker_build_success) return `<span class="docker-badge docker-ok">Pass</span>`;
  return `<span class="docker-badge docker-fail">Fail</span>`;
}

function techTags(r) {
  const tags = [...(r.tech_stack?.frontend||[]).slice(0,2), ...(r.tech_stack?.backend||[]).slice(0,1)];
  return tags.map(t => `<span class="tech-tag">${t}</span>`).join('') || '—';
}

function effortBadge(e) {
  const cls = { Low:'effort-low', Medium:'effort-medium', High:'effort-high' }[e] || '';
  return `<span class="effort-badge ${cls}">${e||'—'}</span>`;
}

function renderTable() {
  const tbody  = document.getElementById('results-tbody');
  const empty  = document.getElementById('empty-state');
  const footer = document.getElementById('table-footer');
  const rows   = getFilteredResults();

  if (!rows.length) {
    tbody.innerHTML = '';
    empty.style.display = '';
    footer.textContent = '';
    return;
  }
  empty.style.display = 'none';
  footer.textContent = `Showing ${rows.length} of ${allResults.length} repositories`;

  tbody.innerHTML = rows.map(r => `
    <tr>
      <td>
        <a class="repo-link" href="${r.repo_url}" target="_blank" rel="noopener">${r.repo_name || r.full_name}</a>
        <div class="repo-owner">${r.owner}</div>
      </td>
      <td>${statusBadge(r.feasibility_status)}</td>
      <td>${scorePill(r.feasibility_score)}</td>
      <td><span class="tech-tag-cat">${r.category||'Unknown'}</span></td>
      <td><div class="tech-tags">${techTags(r)}</div></td>
      <td>${(r.stars||0).toLocaleString()}</td>
      <td>${dockerBadge(r)}</td>
      <td>${effortBadge(r.estimated_effort)}</td>
      <td><button class="btn-detail" onclick="openModal(${allResults.indexOf(r)})">View →</button></td>
    </tr>`).join('');
}

//Sorting
document.querySelectorAll('th.sortable').forEach(th => {
  th.addEventListener('click', () => {
    const col = th.dataset.col;
    if (sortCol === col) sortAsc = !sortAsc;
    else { sortCol = col; sortAsc = false; }
    renderTable();
  });
});

//Filters
document.getElementById('search-input')?.addEventListener('input', renderTable);
document.getElementById('filter-status')?.addEventListener('change', renderTable);
document.getElementById('filter-category')?.addEventListener('change', renderTable);

//Modal
window.openModal = function(idx) {
  const r = allResults[idx];
  if (!r) return;
  document.getElementById('modal-repo-name').textContent = r.full_name || r.repo_name;
  document.getElementById('modal-repo-url').href = r.repo_url;

  const body = document.getElementById('modal-body');

  //Build checks
  const checks = (r.build_checks || []).map(c => {
    const cls  = c.passed ? 'check-pass' : (c.severity === 'error' ? 'check-fail' : 'check-warn');
    const icon = c.passed ? '✓' : (c.severity === 'error' ? '✗' : '!');
    return `<div class="check-item"><span class="check-icon ${cls}">${icon}</span><span><b>${c.name}</b> — ${c.message}</span></div>`;
  }).join('');

  //Recommendations
  const recs = (r.recommendations || []).map(rec =>
    `<div class="rec-item">
      <div class="rec-item-title">${rec.title}</div>
      <div class="rec-item-desc">${rec.description}</div>
      ${rec.command ? `<code class="rec-command">$ ${rec.command}</code>` : ''}
    </div>`).join('');

  //Gaps & strengths
  const gaps = (r.gaps || []).map(g => `<div class="gap-item"><span>!</span>${g}</div>`).join('');
  const strengths = (r.strengths || []).map(s => `<div class="strength-item"><span>✓</span>${s}</div>`).join('');

  //Tech stack
  const stack = r.tech_stack || {};
  const allTechs = [...(stack.frontend||[]), ...(stack.backend||[]), ...(stack.database||[]), ...(stack.devops||[])];

  //Docker section
  let dockerSection = '';
  if (r.docker_attempted) {
    const dockerStatus = r.docker_timed_out ? 'Timed Out'
      : r.docker_build_success ? 'Build Passed' : 'Build Failed';
    const dockerClass = r.docker_build_success ? 'badge-buildable'
      : r.docker_timed_out ? 'badge-error' : 'badge-failed';
    const duration = r.docker_build_duration ? ` in ${r.docker_build_duration}s` : '';

    // Missing items
    const missingItems = (r.missing_items || []).map(item => `
      <div class="missing-item">
        <div>
          <div class="missing-name">${item.name}</div>
          <div class="missing-desc">${item.description}</div>
        </div>
        ${item.fix_command ? `<code class="missing-fix">$ ${item.fix_command}</code>` : ''}
      </div>`).join('');

    dockerSection = `
      <div class="modal-section">
        <h4>Docker Sandbox Result</h4>
        <div class="modal-meta-item">
          <span class="label">Build Status</span>
          <span class="value"><span class="status-badge ${dockerClass}">${dockerStatus}</span>${duration}</span>
        </div>
        ${r.docker_exit_code != null ? `<div class="modal-meta-item"><span class="label">Exit Code</span><span class="value">${r.docker_exit_code}</span></div>` : ''}
        ${missingItems ? `<div style="margin-top:0.75rem"><div style="font-size:0.72rem;font-weight:600;color:var(--text-muted);text-transform:uppercase;letter-spacing:0.5px;margin-bottom:0.5rem">Missing / Broken Items</div>${missingItems}</div>` : ''}
        ${r.docker_log_snippet ? `<div style="margin-top:0.75rem;font-size:0.72rem;font-weight:600;color:var(--text-muted);text-transform:uppercase;letter-spacing:0.5px;margin-bottom:0.375rem">Build Log (tail)</div><pre class="docker-log">${escHtml(r.docker_log_snippet)}</pre>` : ''}
      </div>`;
  }

  body.innerHTML = `
    <div class="modal-grid">
      <div>
        <div class="modal-section">
          <h4>Repository Info</h4>
          ${[
            ['Status',          statusBadge(r.feasibility_status)],
            ['Score',           scorePill(r.feasibility_score)],
            ['Category',        r.category || '—'],
            ['Build System',    r.build_type || '—'],
            ['Stars',           (r.stars||0).toLocaleString()],
            ['Forks',           (r.forks||0).toLocaleString()],
            ['Last Commit',     (r.last_commit||'—').slice(0,10)],
            ['License',         r.license || '—'],
            ['Effort Estimate', effortBadge(r.estimated_effort)],
          ].map(([l,v])=>`<div class="modal-meta-item"><span class="label">${l}</span><span class="value">${v}</span></div>`).join('')}
        </div>
        <div class="modal-section">
          <h4>Tech Stack</h4>
          <div class="tech-tags" style="flex-wrap:wrap;gap:5px">${allTechs.map(t=>`<span class="tech-tag">${t}</span>`).join('')||'<span style="color:var(--text-muted);font-size:0.8rem">Not detected</span>'}</div>
        </div>
      </div>
      <div>
        <div class="modal-section">
          <h4>Strengths</h4>
          ${strengths || '<p style="color:var(--text-muted);font-size:0.8rem">None identified</p>'}
        </div>
        <div class="modal-section">
          <h4>Gaps</h4>
          ${gaps || '<p style="color:var(--text-muted);font-size:0.8rem">None identified</p>'}
        </div>
      </div>
    </div>
    <div class="modal-section">
      <h4>Build Checks</h4>
      ${checks || '<p style="color:var(--text-muted);font-size:0.8rem">No checks available</p>'}
    </div>
    ${dockerSection}
    <div class="modal-section">
      <h4>Recommendations</h4>
      ${recs || '<p style="color:var(--text-muted);font-size:0.8rem">No recommendations</p>'}
    </div>
    ${r.description ? `<div class="modal-section"><h4>Description</h4><p style="font-size:.825rem;color:var(--text-secondary);line-height:1.6">${escHtml(r.description)}</p></div>` : ''}`;

  document.getElementById('modal-overlay').style.display = 'flex';
  document.body.style.overflow = 'hidden';
};

function escHtml(str) {
  return String(str).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

document.getElementById('modal-close').addEventListener('click', closeModal);
document.getElementById('modal-overlay').addEventListener('click', e => {
  if (e.target === document.getElementById('modal-overlay')) closeModal();
});
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeModal(); });
function closeModal() {
  document.getElementById('modal-overlay').style.display = 'none';
  document.body.style.overflow = '';
}

//Exports
document.getElementById('export-excel-btn')?.addEventListener('click', () => {
  if (!currentJobId) return window.showToast('No analysis job to export', 'error');
  window.open(`${API}/api/job/${currentJobId}/export/excel`, '_blank');
});
document.getElementById('export-json-btn')?.addEventListener('click', () => {
  if (!currentJobId) return window.showToast('No analysis job to export', 'error');
  window.open(`${API}/api/job/${currentJobId}/export/json`, '_blank');
});

//Refresh 
document.getElementById('refresh-btn')?.addEventListener('click', async () => {
  if (!currentJobId) return;
  await loadJobResults(currentJobId);
});

//Demo mode
document.getElementById('demo-btn')?.addEventListener('click', () => {
  window.showToast('Loading demo data…', 'info');
  allResults = generateDemoData();
  renderDashboard();
  renderTable();
  showSection('dashboard-section');
  showSection('results-section');
  window.showToast('Demo loaded — 20 sample repositories', 'success');
});

function generateDemoData() {
  const statuses = ['Buildable','Buildable with Fixes','Non-Buildable','Buildable','Buildable with Fixes'];
  const cats     = ['Frontend','Backend','Fullstack','ML/AI','Library','DevOps'];
  const fronts   = [['React','Vite'],['Vue.js'],['Angular'],['Next.js','Tailwind CSS'],[],[]];
  const backs    = [['Django','Celery'],['FastAPI'],['Express.js'],['TensorFlow','Pandas'],['Flask'],['GitHub Actions']];
  const names    = ['react-dashboard','ml-pipeline','api-gateway','vue-storefront','django-rest-api',
                    'nextjs-blog','spring-microservice','flutter-app','golang-api','pytorch-trainer',
                    'angular-cms','fastapi-starter','nodejs-auth','laravel-ecommerce','rust-webserver',
                    'data-visualizer','k8s-operator','cli-tool','graphql-server','svelte-components'];
  const owners   = ['google','microsoft','meta','vercel','pallets','django','spring-projects','flutter','labstack','pytorch'];

  return names.map((name, i) => {
    const si    = i % statuses.length;
    const score = si === 0 ? 75 + Math.random()*20 : si === 1 ? 45 + Math.random()*24 : 10 + Math.random()*29;
    const dockerOk = si === 0;
    return {
      repo_url: `https://github.com/${owners[i%owners.length]}/${name}`,
      owner: owners[i%owners.length], repo_name: name,
      full_name: `${owners[i%owners.length]}/${name}`,
      description: `A sample ${cats[i%cats.length].toLowerCase()} project for demonstration purposes.`,
      stars: Math.floor(Math.random()*8000),
      forks: Math.floor(Math.random()*800),
      feasibility_status: statuses[si],
      feasibility_score: Math.round(score),
      category: cats[i%cats.length],
      tech_stack: {
        frontend: fronts[i%fronts.length], backend: backs[i%backs.length],
        database: ['PostgreSQL'], devops: ['Docker'],
        languages: { Python:50, JavaScript:30, TypeScript:20 }, primary_language:'Python'
      },
      build_type: ['npm','pip','maven','go','cargo'][i%5],
      estimated_effort: ['Low','Medium','High'][si % 3],
      has_dockerfile: Math.random() > 0.4,
      has_readme: Math.random() > 0.2,
      ci_configs: Math.random() > 0.5 ? ['.github/workflows/ci.yml'] : [],
      dependency_files: ['requirements.txt'],
      build_files: ['setup.py'],
      docker_attempted: true,
      docker_build_success: dockerOk,
      docker_build_duration: Math.round(20 + Math.random()*80),
      docker_timed_out: false,
      docker_exit_code: dockerOk ? 0 : 1,
      docker_log_snippet: dockerOk ? 'Successfully built image.' : 'ERROR: ModuleNotFoundError: No module named \'flask\'',
      missing_items: dockerOk ? [] : [{ type:'package', name:'flask', description:'Missing Python package: flask', fix_command:'pip install flask' }],
      build_checks: [
        { name:'README Present',   passed: true,  message:'README found',                severity:'info' },
        { name:'Dependency Files', passed: true,  message:'requirements.txt found',       severity:'info' },
        { name:'CI/CD Config',     passed: Math.random()>0.5, message:'GitHub Actions', severity:'info' },
      ],
      gaps: si > 0 ? ['Missing .env.example','No lockfile found'] : [],
      strengths: ['Dependency files found','Build system detected: ' + ['npm','pip','maven','go','cargo'][i%5]],
      recommendations: si > 0 ? [{
        type:'add_file', title:'Add .env.example',
        description:'Document required environment variables.', command:null, effort:'Low'
      }] : [],
      analyzed_at: new Date().toISOString(),
    };
  });
}

//Init
(async () => {
  await checkHealth();
  setInterval(checkHealth, 30000);
})();
