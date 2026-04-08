/* Fonet Research Data Extractor - Frontend Logic */

let uploadSummary = null;
let icdSearchTimeout = null;

// --- Upload ---

const uploadArea = document.getElementById('uploadArea');
const fileInput = document.getElementById('fileInput');

uploadArea.addEventListener('click', () => fileInput.click());

uploadArea.addEventListener('dragover', (e) => {
  e.preventDefault();
  uploadArea.classList.add('dragover');
});

uploadArea.addEventListener('dragleave', () => {
  uploadArea.classList.remove('dragover');
});

uploadArea.addEventListener('drop', (e) => {
  e.preventDefault();
  uploadArea.classList.remove('dragover');
  if (e.dataTransfer.files.length > 0) {
    fileInput.files = e.dataTransfer.files;
    handleUpload(e.dataTransfer.files);
  }
});

fileInput.addEventListener('change', () => {
  if (fileInput.files.length > 0) {
    handleUpload(fileInput.files);
  }
});

async function handleUpload(files) {
  showLoading(true);
  const formData = new FormData();
  for (const f of files) {
    formData.append('files', f);
  }

  try {
    const resp = await fetch('/upload', { method: 'POST', body: formData });
    const data = await resp.json();

    if (!resp.ok) {
      showToast(data.error || 'Yükleme hatası', true);
      return;
    }

    uploadSummary = data;
    onUploadSuccess(data);
    showToast(`${data.file_count} dosya yüklendi, ${data.total_rows} satır`);
  } catch (err) {
    showToast('Yükleme hatası: ' + err.message, true);
  } finally {
    showLoading(false);
  }
}

function onUploadSuccess(data) {
  // Update header
  document.getElementById('headerInfo').textContent =
    `${data.file_count} dosya | ${data.total_rows} satır | ${data.date_min} - ${data.date_max}`;

  // Show summary bar
  document.getElementById('summaryBar').classList.remove('hidden');
  document.getElementById('sumRows').textContent = data.total_rows;
  document.getElementById('sumFiles').textContent = data.file_count;
  document.getElementById('sumDates').textContent = `${data.date_min} - ${data.date_max}`;
  document.getElementById('sumDupes').textContent = data.duplicates_removed;
  document.getElementById('sumFiltered').textContent = '-';

  // Populate department multi-select
  const deptSelect = document.getElementById('deptSelect');
  deptSelect.innerHTML = '';
  data.departments.forEach(dept => {
    const label = document.createElement('label');
    label.innerHTML = `<input type="checkbox" class="dept-cb" value="${escapeHtml(dept)}"> ${escapeHtml(dept)}`;
    deptSelect.appendChild(label);
  });

  // Auto-apply filters to show initial preview
  applyFilters();
}

// --- Filters ---

function gatherFilters() {
  const filters = {};

  const dateStart = document.getElementById('dateStart').value;
  const dateEnd = document.getElementById('dateEnd').value;
  if (dateStart) filters.date_start = dateStart;
  if (dateEnd) filters.date_end = dateEnd;

  // Departments
  const deptCbs = document.querySelectorAll('.dept-cb:checked');
  if (deptCbs.length > 0) {
    filters.departments = Array.from(deptCbs).map(cb => cb.value);
  }

  // ICD codes
  const icdVal = document.getElementById('icdFilter').value.trim();
  if (icdVal) {
    filters.icd_codes = icdVal.split(',').map(s => s.trim()).filter(Boolean);
  }

  // Age
  const ageMin = document.getElementById('ageMin').value;
  const ageMax = document.getElementById('ageMax').value;
  if (ageMin !== '') filters.age_min = parseInt(ageMin);
  if (ageMax !== '') filters.age_max = parseInt(ageMax);

  // Sex
  const sexCbs = document.querySelectorAll('.sex-cb:checked');
  if (sexCbs.length > 0) {
    filters.sex = Array.from(sexCbs).map(cb => cb.value);
  }

  // Triage
  const triageCbs = document.querySelectorAll('.triage-cb:checked');
  if (triageCbs.length > 0) {
    filters.triage = Array.from(triageCbs).map(cb => cb.value);
  }

  // Patient type
  const ptypeCbs = document.querySelectorAll('.ptype-cb:checked');
  if (ptypeCbs.length > 0) {
    filters.patient_type = Array.from(ptypeCbs).map(cb => cb.value);
  }

  // Case type
  const ctypeCbs = document.querySelectorAll('.ctype-cb:checked');
  if (ctypeCbs.length > 0) {
    filters.case_type = Array.from(ctypeCbs).map(cb => cb.value);
  }

  return filters;
}

function setFilters(filters) {
  // Date
  document.getElementById('dateStart').value = filters.date_start || '';
  document.getElementById('dateEnd').value = filters.date_end || '';

  // Departments
  document.querySelectorAll('.dept-cb').forEach(cb => {
    cb.checked = filters.departments ? filters.departments.includes(cb.value) : false;
  });

  // ICD
  document.getElementById('icdFilter').value = filters.icd_codes ? filters.icd_codes.join(', ') : '';

  // Age
  document.getElementById('ageMin').value = filters.age_min != null ? filters.age_min : '';
  document.getElementById('ageMax').value = filters.age_max != null ? filters.age_max : '';

  // Sex
  document.querySelectorAll('.sex-cb').forEach(cb => {
    cb.checked = filters.sex ? filters.sex.includes(cb.value) : false;
  });

  // Triage
  document.querySelectorAll('.triage-cb').forEach(cb => {
    cb.checked = filters.triage ? filters.triage.includes(cb.value) : false;
  });

  // Patient type
  document.querySelectorAll('.ptype-cb').forEach(cb => {
    cb.checked = filters.patient_type ? filters.patient_type.includes(cb.value) : false;
  });

  // Case type
  document.querySelectorAll('.ctype-cb').forEach(cb => {
    cb.checked = filters.case_type ? filters.case_type.includes(cb.value) : false;
  });
}

async function applyFilters() {
  if (!uploadSummary) {
    showToast('Önce dosya yükleyin', true);
    return;
  }

  showLoading(true);
  const filters = gatherFilters();

  try {
    const resp = await fetch('/filter', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(filters)
    });
    const data = await resp.json();

    if (!resp.ok) {
      showToast(data.error || 'Filtreleme hatası', true);
      return;
    }

    updatePreview(data);
  } catch (err) {
    showToast('Filtreleme hatası: ' + err.message, true);
  } finally {
    showLoading(false);
  }
}

function resetFilters() {
  document.getElementById('dateStart').value = '';
  document.getElementById('dateEnd').value = '';
  document.getElementById('icdFilter').value = '';
  document.getElementById('icdSearch').value = '';
  document.getElementById('ageMin').value = '';
  document.getElementById('ageMax').value = '';
  document.querySelectorAll('.dept-cb, .sex-cb, .triage-cb, .ptype-cb, .ctype-cb')
    .forEach(cb => cb.checked = false);
  document.getElementById('icdSearchResults').classList.remove('active');
  if (uploadSummary) applyFilters();
}

// Quick department buttons
function selectOnlyED() {
  document.querySelectorAll('.dept-cb').forEach(cb => {
    cb.checked = cb.value.toLowerCase().includes('acil');
  });
}

function selectAllDepts() {
  document.querySelectorAll('.dept-cb').forEach(cb => cb.checked = true);
}

function clearDepts() {
  document.querySelectorAll('.dept-cb').forEach(cb => cb.checked = false);
}

// --- Preview / Stats ---

function updatePreview(data) {
  document.getElementById('sumFiltered').textContent = data.total;

  if (data.total === 0) {
    document.getElementById('previewSection').classList.add('hidden');
    document.getElementById('statsSection').classList.add('hidden');
    showToast('Filtrelere uyan veri bulunamadı', true);
    return;
  }

  // Stats
  const statsSection = document.getElementById('statsSection');
  statsSection.classList.remove('hidden');

  document.getElementById('statAgeMean').textContent = data.stats.age_mean;
  document.getElementById('statAgeMedian').textContent = data.stats.age_median;

  // Sex distribution
  const sexDiv = document.getElementById('statSex');
  const sexDist = data.stats.sex_distribution || {};
  sexDiv.innerHTML = Object.entries(sexDist)
    .map(([k, v]) => `${k}: <strong>${v}</strong>`)
    .join(' &nbsp;|&nbsp; ');

  // Top diagnoses
  const diagList = document.getElementById('statDiagnoses');
  diagList.innerHTML = '';
  const topDiags = data.stats.top_diagnoses || {};
  Object.entries(topDiags).forEach(([diag, count]) => {
    const li = document.createElement('li');
    li.innerHTML = `<span>${escapeHtml(diag)}</span><span class="count">${count}</span>`;
    diagList.appendChild(li);
  });

  // Preview table
  const previewSection = document.getElementById('previewSection');
  previewSection.classList.remove('hidden');

  const thead = document.getElementById('previewHead');
  thead.innerHTML = '<tr>' + (data.columns || []).map(c => `<th>${escapeHtml(c)}</th>`).join('') + '</tr>';

  const tbody = document.getElementById('previewBody');
  tbody.innerHTML = '';
  (data.preview || []).forEach(row => {
    const tr = document.createElement('tr');
    tr.innerHTML = row.map(cell => `<td title="${escapeHtml(String(cell))}">${escapeHtml(String(cell))}</td>`).join('');
    tbody.appendChild(tr);
  });
}

// --- Export ---

async function exportData(format) {
  if (!uploadSummary) {
    showToast('Önce dosya yükleyin', true);
    return;
  }

  showLoading(true);
  const filters = gatherFilters();

  try {
    const resp = await fetch('/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ filters, format })
    });

    if (!resp.ok) {
      const data = await resp.json();
      showToast(data.error || 'Dışa aktarma hatası', true);
      return;
    }

    // Download the file
    const blob = await resp.blob();
    const contentDisposition = resp.headers.get('Content-Disposition') || '';
    const match = contentDisposition.match(/filename="?([^";\n]+)"?/);
    const filename = match ? match[1] : `export.${format}`;

    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);

    showToast(`${format.toUpperCase()} dosyası indirildi`);
  } catch (err) {
    showToast('Dışa aktarma hatası: ' + err.message, true);
  } finally {
    showLoading(false);
  }
}

// --- ICD Search ---

document.getElementById('icdSearch').addEventListener('input', (e) => {
  clearTimeout(icdSearchTimeout);
  const query = e.target.value.trim();

  if (query.length < 2) {
    document.getElementById('icdSearchResults').classList.remove('active');
    return;
  }

  icdSearchTimeout = setTimeout(async () => {
    try {
      const resp = await fetch('/search_icd', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query })
      });
      const data = await resp.json();
      const container = document.getElementById('icdSearchResults');
      container.innerHTML = '';

      if (data.results && data.results.length > 0) {
        container.classList.add('active');
        data.results.forEach(r => {
          const div = document.createElement('div');
          div.className = 'icd-result-item';
          div.innerHTML = `<span class="icd-code">${escapeHtml(r.icd)}</span>${escapeHtml(r.description)}`;
          div.addEventListener('click', () => addIcdCode(r.icd));
          container.appendChild(div);
        });
      } else {
        container.classList.remove('active');
      }
    } catch (err) {
      // Silently fail
    }
  }, 300);
});

function addIcdCode(code) {
  const input = document.getElementById('icdFilter');
  const existing = input.value.trim();
  if (existing) {
    const codes = existing.split(',').map(s => s.trim());
    if (!codes.includes(code)) {
      input.value = codes.concat(code).join(', ');
    }
  } else {
    input.value = code;
  }
  document.getElementById('icdSearchResults').classList.remove('active');
  document.getElementById('icdSearch').value = '';
}

// --- Profiles ---

async function loadProfiles() {
  try {
    const resp = await fetch('/profiles');
    const data = await resp.json();
    const container = document.getElementById('profileList');
    container.innerHTML = '';

    (data.profiles || []).forEach(p => {
      const div = document.createElement('div');
      div.className = 'profile-item';
      div.innerHTML = `
        <span onclick="loadProfile('${escapeHtml(p.filename)}')" style="flex:1;cursor:pointer">${escapeHtml(p.name)}</span>
        <button class="delete-btn" onclick="event.stopPropagation();deleteProfile('${escapeHtml(p.filename)}')">&times;</button>
      `;
      container.appendChild(div);
    });
  } catch (err) {
    // Silently fail
  }
}

async function saveProfile() {
  const name = document.getElementById('profileName').value.trim();
  if (!name) {
    showToast('Profil adı girin', true);
    return;
  }

  const filters = gatherFilters();
  try {
    const resp = await fetch('/profiles/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, filters })
    });
    const data = await resp.json();
    if (resp.ok) {
      showToast(data.message);
      document.getElementById('profileName').value = '';
      loadProfiles();
    } else {
      showToast(data.error, true);
    }
  } catch (err) {
    showToast('Profil kaydetme hatası', true);
  }
}

async function loadProfile(filename) {
  try {
    const resp = await fetch(`/profiles/load/${filename}`);
    const data = await resp.json();
    if (resp.ok && data.filters) {
      setFilters(data.filters);
      showToast(`Profil yüklendi: ${data.name}`);
      if (uploadSummary) applyFilters();
    } else {
      showToast(data.error || 'Profil yüklenemedi', true);
    }
  } catch (err) {
    showToast('Profil yükleme hatası', true);
  }
}

async function deleteProfile(filename) {
  try {
    await fetch(`/profiles/delete/${filename}`, { method: 'DELETE' });
    showToast('Profil silindi');
    loadProfiles();
  } catch (err) {
    showToast('Profil silme hatası', true);
  }
}

// --- Keyboard Shortcuts ---

document.addEventListener('keydown', (e) => {
  // Ctrl+E: Export CSV
  if (e.ctrlKey && e.key === 'e') {
    e.preventDefault();
    exportData('csv');
  }
  // Ctrl+R: Reset filters (override browser refresh)
  if (e.ctrlKey && e.key === 'r') {
    e.preventDefault();
    resetFilters();
  }
});

// --- Utility ---

function showLoading(show) {
  document.getElementById('loading').classList.toggle('active', show);
}

function showToast(message, isError = false) {
  const toast = document.createElement('div');
  toast.className = 'toast' + (isError ? ' error' : '');
  toast.textContent = message;
  document.body.appendChild(toast);
  setTimeout(() => toast.remove(), 3000);
}

function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}

// Init
loadProfiles();
