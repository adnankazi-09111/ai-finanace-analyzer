import { api } from './api.js?v=20261129d';
import { showToast } from './auth.js?v=20261129d';
import { formatCurrency, loadDashboardMetrics } from './dashboard.js?v=20261129d';

function notifyDataChanged() {
  window.dispatchEvent(new CustomEvent('finance:dataChanged'));
}

let currentPage = 1;
let currentFilters = {};
let availableCategories = [];

export async function initTransactions() {
  await loadCategories();
  await loadTransactionsList();
  setupTransactionEventListeners();
  setupCSVUpload();
  setupReceiptScanner();
}

async function loadCategories() {
  try {
    availableCategories = await api.getCategories();
    const selectFilter = document.getElementById('filter-category');
    const modalSelect = document.getElementById('tx-category');

    if (selectFilter) {
      selectFilter.innerHTML = '<option value="">All Categories</option>' +
        availableCategories.map(c => `<option value="${c.id}">${c.name}</option>`).join('');
    }

    if (modalSelect) {
      modalSelect.innerHTML = '<option value="">Select Category</option>' +
        availableCategories.map(c => `<option value="${c.id}">${c.name} (${c.type})</option>`).join('');
    }
  } catch (err) {
    console.error('Failed to load categories:', err);
  }
}

export async function loadTransactionsList(page = 1) {
  currentPage = page;
  const tbody = document.getElementById('transactions-tbody');
  const paginationText = document.getElementById('pagination-info');
  const prevBtn = document.getElementById('btn-prev-page');
  const nextBtn = document.getElementById('btn-next-page');

  if (!tbody) return;
  tbody.innerHTML = '<tr><td colspan="6" style="text-align: center; padding: 24px;">Loading transactions...</td></tr>';

  try {
    const res = await api.listTransactions({
      page: currentPage,
      page_size: 15,
      ...currentFilters
    });

    if (res.items.length === 0) {
      tbody.innerHTML = '<tr><td colspan="6" style="text-align: center; padding: 32px; color: var(--text-muted);">No transactions found. Add a transaction or upload a bank CSV.</td></tr>';
      if (paginationText) paginationText.textContent = 'Showing 0 of 0';
      if (prevBtn) prevBtn.disabled = true;
      if (nextBtn) nextBtn.disabled = true;
      return;
    }

    tbody.innerHTML = res.items.map(t => {
      const isIncome = t.type === 'income';
      const amtClass = isIncome ? 'amount-income' : 'amount-expense';
      const sign = isIncome ? '+' : '-';
      const taxBadge = t.is_tax_deductible
        ? `<span class="badge badge-info" style="margin-left: 6px; font-size: 0.68rem;">🧾 Tax</span>`
        : '';

      return `
        <tr>
          <td><strong style="color: var(--text-primary);">${t.date}</strong></td>
          <td>${t.description}${taxBadge}</td>
          <td>
            <span class="badge" style="background: ${t.category_color}22; color: ${t.category_color};">
              ${t.category_name}
            </span>
          </td>
          <td><span class="badge ${isIncome ? 'badge-income' : 'badge-expense'}">${t.type}</span></td>
          <td class="${amtClass}">${sign} ${formatCurrency(t.amount)}</td>
          <td>
            <button class="btn btn-icon btn-sm btn-toggle-tax" data-id="${t.id}" data-tax="${t.is_tax_deductible}" title="Toggle Tax Deductible">
              ${t.is_tax_deductible ? '🧾' : '🏷️'}
            </button>
            <button class="btn btn-icon btn-sm btn-delete-tx" data-id="${t.id}" title="Delete transaction" style="color: var(--color-danger);">
              🗑️
            </button>
          </td>
        </tr>
      `;
    }).join('');

    const startIdx = (res.page - 1) * res.page_size + 1;
    const endIdx = Math.min(res.page * res.page_size, res.total);
    if (paginationText) paginationText.textContent = `Showing ${startIdx}-${endIdx} of ${res.total}`;

    if (prevBtn) prevBtn.disabled = res.page <= 1;
    if (nextBtn) nextBtn.disabled = res.page >= res.total_pages;

    document.querySelectorAll('.btn-toggle-tax').forEach(btn => {
      btn.addEventListener('click', async () => {
        const id = btn.getAttribute('data-id');
        const currentTax = btn.getAttribute('data-tax') === 'true';
        try {
          await api.updateTransaction(id, { is_tax_deductible: !currentTax });
          showToast(!currentTax ? 'Marked as Tax Deductible' : 'Removed Tax Deductible tag', 'info');
          await loadTransactionsList(currentPage);
          notifyDataChanged();
        } catch (err) {
          showToast(err.message, 'error');
        }
      });
    });

    document.querySelectorAll('.btn-delete-tx').forEach(btn => {
      btn.addEventListener('click', async () => {
        const id = btn.getAttribute('data-id');
        if (confirm('Are you sure you want to delete this transaction?')) {
          try {
            await api.deleteTransaction(id);
            showToast('Transaction deleted.', 'info');
            await loadTransactionsList(currentPage);
            await loadDashboardMetrics();
            notifyDataChanged();
          } catch (err) {
            showToast(`Failed to delete: ${err.message}`, 'error');
          }
        }
      });
    });

  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--color-danger); padding: 24px;">Failed to load transactions: ${err.message}</td></tr>`;
  }
}

function setupTransactionEventListeners() {
  const searchInput = document.getElementById('search-transactions');
  const typeFilter = document.getElementById('filter-type');
  const catFilter = document.getElementById('filter-category');
  const taxFilter = document.getElementById('filter-tax-only');
  const exportCsvBtn = document.getElementById('btn-export-csv');

  let debounceTimer;
  if (searchInput) {
    searchInput.addEventListener('input', () => {
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(() => {
        currentFilters.search = searchInput.value.trim();
        loadTransactionsList(1);
      }, 350);
    });
  }

  if (typeFilter) {
    typeFilter.addEventListener('change', () => {
      currentFilters.type = typeFilter.value;
      loadTransactionsList(1);
    });
  }

  if (catFilter) {
    catFilter.addEventListener('change', () => {
      currentFilters.category_id = catFilter.value;
      loadTransactionsList(1);
    });
  }

  if (taxFilter) {
    taxFilter.addEventListener('change', () => {
      currentFilters.tax_deductible_only = taxFilter.checked ? 'true' : '';
      loadTransactionsList(1);
    });
  }

  if (exportCsvBtn) {
    exportCsvBtn.addEventListener('click', () => {
      const url = api.getTransactionsCsvExportUrl(currentFilters);
      window.location.href = url;
    });
  }

  const prevBtn = document.getElementById('btn-prev-page');
  const nextBtn = document.getElementById('btn-next-page');

  if (prevBtn) prevBtn.addEventListener('click', () => loadTransactionsList(currentPage - 1));
  if (nextBtn) nextBtn.addEventListener('click', () => loadTransactionsList(currentPage + 1));

  const openModalBtn = document.getElementById('btn-open-add-modal');
  const closeModalBtn = document.getElementById('btn-close-add-modal');
  const modal = document.getElementById('add-tx-modal');
  const form = document.getElementById('add-tx-form');

  if (openModalBtn && modal) {
    openModalBtn.addEventListener('click', () => {
      modal.classList.add('active');
      document.getElementById('tx-date').valueAsDate = new Date();
      const user = JSON.parse(localStorage.getItem('user') || '{}');
      const currSel = document.getElementById('tx-input-currency');
      if (currSel && user.currency) currSel.value = user.currency;
    });
  }

  if (closeModalBtn && modal) {
    closeModalBtn.addEventListener('click', () => modal.classList.remove('active'));
  }

  if (form) {
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const amount = parseFloat(document.getElementById('tx-amount').value);
      const type = document.getElementById('tx-type').value;
      const dateVal = document.getElementById('tx-date').value;
      const categoryId = document.getElementById('tx-category').value ? parseInt(document.getElementById('tx-category').value) : null;
      const description = document.getElementById('tx-desc').value.trim();
      const paymentMethod = document.getElementById('tx-method').value;
      const isTax = Boolean(document.getElementById('tx-tax-deductible')?.checked);
      const inputCurrency = document.getElementById('tx-input-currency')?.value || null;

      try {
        await api.createTransaction({
          amount,
          type,
          date: dateVal,
          category_id: categoryId,
          description,
          payment_method: paymentMethod,
          is_tax_deductible: isTax,
          input_currency: inputCurrency,
        });

        showToast('Transaction recorded successfully!', 'success');
        modal.classList.remove('active');
        form.reset();
        const statusEl = document.getElementById('receipt-scan-status');
        if (statusEl) statusEl.textContent = '';

        await loadTransactionsList(1);
        await loadDashboardMetrics();
        notifyDataChanged();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }
}

function setupReceiptScanner() {
  const fileInput = document.getElementById('receipt-scan-input');
  const statusEl = document.getElementById('receipt-scan-status');
  if (!fileInput) return;

  fileInput.addEventListener('change', async () => {
    if (!fileInput.files || fileInput.files.length === 0) return;
    const file = fileInput.files[0];
    if (statusEl) statusEl.textContent = `Scanning "${file.name}"...`;

    try {
      const res = await api.scanReceipt(file);
      if (res.merchant) document.getElementById('tx-desc').value = res.merchant;
      if (res.amount !== null && res.amount !== undefined) document.getElementById('tx-amount').value = res.amount;
      if (res.date) document.getElementById('tx-date').value = res.date;
      if (res.suggested_category_id) document.getElementById('tx-category').value = String(res.suggested_category_id);
      if (res.detected_currency && document.getElementById('tx-input-currency')) {
        document.getElementById('tx-input-currency').value = res.detected_currency;
      }
      const taxBox = document.getElementById('tx-tax-deductible');
      if (taxBox) taxBox.checked = Boolean(res.is_tax_deductible);

      if (statusEl) statusEl.textContent = `${res.notes} (Confidence: ${res.confidence})`;
      showToast('Receipt fields extracted! Review and save.', 'success');
    } catch (err) {
      if (statusEl) statusEl.textContent = `Scan failed: ${err.message}`;
      showToast(`Receipt scan failed: ${err.message}`, 'error');
    } finally {
      fileInput.value = '';
    }
  });
}

function setupCSVUpload() {
  const openCsvBtn = document.getElementById('btn-open-csv-modal');
  const closeCsvBtn = document.getElementById('btn-close-csv-modal');
  const csvModal = document.getElementById('csv-upload-modal');
  const dropzone = document.getElementById('csv-dropzone');
  const fileInput = document.getElementById('csv-file-input');

  if (openCsvBtn && csvModal) {
    openCsvBtn.addEventListener('click', () => csvModal.classList.add('active'));
  }

  if (closeCsvBtn && csvModal) {
    closeCsvBtn.addEventListener('click', () => csvModal.classList.remove('active'));
  }

  if (dropzone && fileInput) {
    dropzone.addEventListener('click', () => fileInput.click());

    dropzone.addEventListener('dragover', (e) => {
      e.preventDefault();
      dropzone.classList.add('dragover');
    });

    dropzone.addEventListener('dragleave', () => dropzone.classList.remove('dragover'));

    dropzone.addEventListener('drop', (e) => {
      e.preventDefault();
      dropzone.classList.remove('dragover');
      if (e.dataTransfer.files.length > 0) {
        handleFileUpload(e.dataTransfer.files[0], csvModal);
      }
    });

    fileInput.addEventListener('change', () => {
      if (fileInput.files.length > 0) {
        handleFileUpload(fileInput.files[0], csvModal);
      }
    });
  }
}

async function handleFileUpload(file, modal) {
  if (!file.name.toLowerCase().endsWith('.csv')) {
    showToast('Please select a valid .csv file.', 'error');
    return;
  }

  const dropzoneText = document.querySelector('.dropzone-text');
  const originalText = dropzoneText ? dropzoneText.textContent : 'Drop statement here';
  if (dropzoneText) dropzoneText.textContent = 'Parsing & Importing Statement...';

  const allowDuplicates = Boolean(document.getElementById('csv-allow-duplicates')?.checked);

  try {
    const res = await api.uploadCSV(file, allowDuplicates);
    if (res.inserted_count === 0 && res.duplicate_skipped_count > 0) {
      showToast(
        `Already imported: ${res.duplicate_skipped_count} duplicate rows skipped (all tabs are already synced). Enable "Allow duplicates" below to force re-import.`,
        'info'
      );
    } else {
      const dupNote = res.duplicate_skipped_count > 0 ? ` (${res.duplicate_skipped_count} duplicates guarded & skipped)` : '';
      showToast(`Imported ${res.inserted_count} transactions!${dupNote}`, 'success');
    }
    if (res.skipped_count > 0) {
      showToast(`${res.skipped_count} invalid rows skipped.`, 'warning');
    }
    if (modal) modal.classList.remove('active');

    await loadTransactionsList(1);
    await loadDashboardMetrics();
    notifyDataChanged();
  } catch (err) {
    showToast(`Upload failed: ${err.message}`, 'error');
  } finally {
    if (dropzoneText) dropzoneText.textContent = originalText;
    const csvInput = document.getElementById('csv-file-input');
    if (csvInput) csvInput.value = '';
  }
}
