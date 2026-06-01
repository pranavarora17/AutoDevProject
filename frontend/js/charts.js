// For Charts 
const CHART_COLORS = {
  buildable: '#22c55e',
  fixable:   '#f59e0b',
  failed:    '#ef4444',
  error:     '#94a3b8',
  accent:    '#6366f1',
  cyan:      '#22d3ee',
  purple:    '#a78bfa',
  pink:      '#f472b6',
  orange:    '#fb923c',
  palette:   ['#6366f1','#22d3ee','#f59e0b','#22c55e','#f472b6','#a78bfa','#fb923c','#ef4444','#34d399','#60a5fa'],
};

const CHART_DEFAULTS = {
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: { labels: { color: '#94a3b8', font: { family: 'Inter', size: 12 }, boxWidth: 12, padding: 14 } },
    tooltip: {
      backgroundColor: '#162040',
      titleColor: '#f1f5f9',
      bodyColor: '#94a3b8',
      borderColor: 'rgba(255,255,255,0.08)',
      borderWidth: 1,
      cornerRadius: 8,
      padding: 12,
    },
  },
};

let charts = {};

function destroyChart(id) {
  if (charts[id]) { charts[id].destroy(); delete charts[id]; }
}

function renderFeasibilityChart(data) {
  destroyChart('feasibility');
  const ctx = document.getElementById('chart-feasibility');
  if (!ctx) return;
  const { buildable = 0, buildable_with_fixes = 0, non_buildable = 0, errors = 0 } = data;
  charts.feasibility = new Chart(ctx, {
    type: 'doughnut',
    data: {
      labels: ['Buildable', 'Needs Fixes', 'Non-Buildable', 'Errors'],
      datasets: [{
        data: [buildable, buildable_with_fixes, non_buildable, errors],
        backgroundColor: [CHART_COLORS.buildable, CHART_COLORS.fixable, CHART_COLORS.failed, CHART_COLORS.error],
        borderColor: '#0d1526',
        borderWidth: 3,
        hoverOffset: 6,
      }],
    },
    options: {
      ...CHART_DEFAULTS,
      cutout: '65%',
      plugins: {
        ...CHART_DEFAULTS.plugins,
        legend: { ...CHART_DEFAULTS.plugins.legend, position: 'bottom' },
      },
    },
  });
}

function renderCategoryChart(data) {
  destroyChart('category');
  const ctx = document.getElementById('chart-category');
  if (!ctx) return;
  const labels = Object.keys(data.category_distribution || {});
  const values = labels.map(l => data.category_distribution[l]);
  charts.category = new Chart(ctx, {
    type: 'pie',
    data: {
      labels,
      datasets: [{
        data: values,
        backgroundColor: CHART_COLORS.palette,
        borderColor: '#0d1526',
        borderWidth: 2,
        hoverOffset: 6,
      }],
    },
    options: {
      ...CHART_DEFAULTS,
      plugins: { ...CHART_DEFAULTS.plugins, legend: { ...CHART_DEFAULTS.plugins.legend, position: 'bottom' } },
    },
  });
}

function renderLanguagesChart(data) {
  destroyChart('languages');
  const ctx = document.getElementById('chart-languages');
  if (!ctx) return;
  const langs = Object.entries(data.top_languages || {}).slice(0, 8);
  charts.languages = new Chart(ctx, {
    type: 'bar',
    data: {
      labels: langs.map(([l]) => l),
      datasets: [{
        label: 'Repos',
        data: langs.map(([, v]) => v),
        backgroundColor: CHART_COLORS.palette,
        borderRadius: 6,
        borderSkipped: false,
      }],
    },
    options: {
      ...CHART_DEFAULTS,
      indexAxis: 'y',
      plugins: { ...CHART_DEFAULTS.plugins, legend: { display: false } },
      scales: {
        x: { ticks: { color: '#64748b' }, grid: { color: 'rgba(255,255,255,0.04)' } },
        y: { ticks: { color: '#94a3b8' }, grid: { display: false } },
      },
    },
  });
}

function renderFrameworksChart(data) {
  destroyChart('frameworks');
  const ctx = document.getElementById('chart-frameworks');
  if (!ctx) return;
  const fw = Object.entries(data.top_frameworks || {}).slice(0, 10);
  charts.frameworks = new Chart(ctx, {
    type: 'bar',
    data: {
      labels: fw.map(([l]) => l),
      datasets: [{
        label: 'Count',
        data: fw.map(([, v]) => v),
        backgroundColor: fw.map((_, i) => CHART_COLORS.palette[i % CHART_COLORS.palette.length]),
        borderRadius: 6,
        borderSkipped: false,
      }],
    },
    options: {
      ...CHART_DEFAULTS,
      plugins: { ...CHART_DEFAULTS.plugins, legend: { display: false } },
      scales: {
        x: { ticks: { color: '#94a3b8' }, grid: { display: false } },
        y: { ticks: { color: '#64748b', stepSize: 1 }, grid: { color: 'rgba(255,255,255,0.04)' } },
      },
    },
  });
}

function renderBuildTypeChart(data) {
  destroyChart('buildtype');
  const ctx = document.getElementById('chart-buildtype');
  if (!ctx) return;
  const bt = Object.entries(data.build_type_distribution || {});
  charts.buildtype = new Chart(ctx, {
    type: 'doughnut',
    data: {
      labels: bt.map(([l]) => l),
      datasets: [{
        data: bt.map(([, v]) => v),
        backgroundColor: CHART_COLORS.palette,
        borderColor: '#0d1526',
        borderWidth: 2,
        hoverOffset: 4,
      }],
    },
    options: {
      ...CHART_DEFAULTS,
      cutout: '55%',
      plugins: { ...CHART_DEFAULTS.plugins, legend: { ...CHART_DEFAULTS.plugins.legend, position: 'bottom' } },
    },
  });
}

function renderAllCharts(statsData) {
  renderFeasibilityChart(statsData);
  renderCategoryChart(statsData);
  renderLanguagesChart(statsData);
  renderFrameworksChart(statsData);
  renderBuildTypeChart(statsData);
}
