// Handles file uploads and drops

(function () {
  const zone = document.getElementById('upload-zone');
  const fileInput = document.getElementById('file-input');
  const analyzeBtn = document.getElementById('analyze-btn');
  const fileInfo = document.getElementById('upload-file-info');
  const fileNameEl = document.getElementById('upload-filename');

  let selectedFile = null;

  function setFile(file) {
    if (!file) return;
    const allowed = ['.xlsx', '.xls', '.csv'];
    const ext = '.' + file.name.split('.').pop().toLowerCase();
    if (!allowed.includes(ext)) {
      showToast('Please upload an .xlsx, .xls or .csv file', 'error');
      return;
    }
    selectedFile = file;
    fileNameEl.textContent = file.name;
    fileInfo.style.display = 'flex';
    analyzeBtn.disabled = false;
    analyzeBtn.textContent = '';
    analyzeBtn.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/></svg> Start Analysis';
    showToast(`File ready: ${file.name}`, 'success');
  }

  zone.addEventListener('click', () => fileInput.click());
  fileInput.addEventListener('change', () => {
    if (fileInput.files.length) setFile(fileInput.files[0]);
  });

  zone.addEventListener('dragover', e => { e.preventDefault(); zone.classList.add('drag-over'); });
  zone.addEventListener('dragleave', () => zone.classList.remove('drag-over'));
  zone.addEventListener('drop', e => {
    e.preventDefault();
    zone.classList.remove('drag-over');
    const f = e.dataTransfer.files[0];
    if (f) setFile(f);
  });

  analyzeBtn.addEventListener('click', async () => {
    if (!selectedFile) return;
    await window.startAnalysis(selectedFile);
  });

  window.getSelectedFile = () => selectedFile;
})();
