/**
 * Centralized API Client with Bearer JWT Injection & Error Handling
 */
const API_BASE = '/api';

class ApiClient {
  getToken() {
    return localStorage.getItem('token');
  }

  setToken(token) {
    localStorage.setItem('token', token);
    try {
      document.cookie = `access_token=${encodeURIComponent(token)}; path=/; max-age=1209600; samesite=lax`;
    } catch (_) {}
  }

  clearAuth() {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    try {
      document.cookie = 'access_token=; path=/; max-age=0;';
    } catch (_) {}
  }

  async request(endpoint, options = {}) {
    const headers = options.headers || {};
    const token = this.getToken();

    if (token && !headers['Authorization']) {
      headers['Authorization'] = `Bearer ${token}`;
    }

    if (!(options.body instanceof FormData) && !headers['Content-Type']) {
      headers['Content-Type'] = 'application/json';
    }

    const config = {
      ...options,
      headers
    };

    try {
      const response = await fetch(`${API_BASE}${endpoint}`, config);

      if (
        response.status === 401 &&
        !endpoint.includes('/auth/login') &&
        !endpoint.includes('/auth/register') &&
        !endpoint.includes('/auth/reset-password')
      ) {
        this.clearAuth();
        window.location.href = '/login.html';
        throw new Error('Session expired. Please log in again.');
      }

      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || 'An unexpected error occurred.');
      }
      return data;
    } catch (err) {
      console.error(`API Error on ${endpoint}:`, err);
      throw err;
    }
  }

  // Auth & Currency Endpoints
  async register(userData) {
    return this.request('/auth/register', {
      method: 'POST',
      body: JSON.stringify(userData)
    });
  }

  async login(email, password) {
    return this.request('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password })
    });
  }

  async resetPassword(email, newPassword) {
    return this.request('/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify({ email, new_password: newPassword })
    });
  }

  async getMe() {
    return this.request('/auth/me');
  }

  async getCurrencies() {
    return this.request('/auth/currencies');
  }

  async updateCurrency(currency, convertExisting = true) {
    return this.request('/auth/currency', {
      method: 'PUT',
      body: JSON.stringify({ currency, convert_existing: convertExisting })
    });
  }

  // Analytics Endpoints
  async getSummary() {
    return this.request('/analytics/summary');
  }

  async getCategoryBreakdown(monthYear = null) {
    const q = monthYear ? `?month_year=${encodeURIComponent(monthYear)}` : '';
    return this.request(`/analytics/categories${q}`);
  }

  async getMonthlyCashflow(months = 12) {
    return this.request(`/analytics/monthly-cashflow?months=${months}`);
  }

  async getDailyTrend(days = 30) {
    return this.request(`/analytics/daily-trend?days=${days}`);
  }

  async getSubscriptions() {
    return this.request('/analytics/subscriptions');
  }

  async getTaxSummary() {
    return this.request('/analytics/tax-summary');
  }

  getPdfExportUrl() {
    return `${API_BASE}/analytics/export/pdf`;
  }

  getExcelExportUrl() {
    return `${API_BASE}/analytics/export/excel`;
  }

  getHtmlReportUrl(autoprint = false) {
    return `${API_BASE}/analytics/report/html${autoprint ? '?autoprint=true' : ''}`;
  }

  getTaxReportUrl() {
    return `${API_BASE}/analytics/export/tax-report`;
  }

  // Transactions Endpoints
  async getCategories() {
    return this.request('/transactions/categories/list');
  }

  async listTransactions(params = {}) {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') {
        query.append(k, v);
      }
    });
    return this.request(`/transactions?${query.toString()}`);
  }

  getTransactionsCsvExportUrl(params = {}) {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') {
        query.append(k, v);
      }
    });
    const token = this.getToken();
    if (token) query.append('token', token);
    return `${API_BASE}/transactions/export/csv?${query.toString()}`;
  }

  async createTransaction(txData) {
    return this.request('/transactions', {
      method: 'POST',
      body: JSON.stringify(txData)
    });
  }

  async updateTransaction(id, txData) {
    return this.request(`/transactions/${id}`, {
      method: 'PUT',
      body: JSON.stringify(txData)
    });
  }

  async deleteTransaction(id) {
    return this.request(`/transactions/${id}`, {
      method: 'DELETE'
    });
  }

  async uploadCSV(file, allowDuplicates = false) {
    const formData = new FormData();
    formData.append('file', file);
    const q = allowDuplicates ? '?allow_duplicates=true' : '';
    return this.request(`/transactions/upload-csv${q}`, {
      method: 'POST',
      body: formData
    });
  }

  async scanReceipt(file) {
    const formData = new FormData();
    formData.append('file', file);
    return this.request('/transactions/scan-receipt', {
      method: 'POST',
      body: formData
    });
  }

  // Budgets Endpoints
  async getBudgets() {
    return this.request('/budgets');
  }

  async upsertBudget(data) {
    return this.request('/budgets', {
      method: 'POST',
      body: JSON.stringify(data)
    });
  }

  async deleteBudget(id) {
    return this.request(`/budgets/${id}`, {
      method: 'DELETE'
    });
  }

  // Dedicated Subscriptions Manager Endpoints
  async getSubscriptionsManager() {
    return this.request('/subscriptions');
  }

  async toggleSubscription(payload) {
    return this.request('/subscriptions/toggle', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  }

  async addCustomSubscription(payload) {
    return this.request('/subscriptions/custom', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  }

  // Wealth & Debt Payoff Endpoints
  async getWealthSummary(extraPayment = 200) {
    return this.request(`/wealth/summary?extra_payment=${encodeURIComponent(extraPayment)}`);
  }

  async createWealthItem(payload) {
    return this.request('/wealth/items', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  }

  async deleteWealthItem(id) {
    return this.request(`/wealth/items/${id}`, {
      method: 'DELETE'
    });
  }

  // Machine Learning Endpoints
  async getPrediction() {
    return this.request('/ml/predict-expense');
  }

  async getAnomalies() {
    return this.request('/ml/anomalies');
  }

  async getClusters() {
    return this.request('/ml/clusters');
  }

  async simulateScenario(params) {
    return this.request('/ml/simulate', {
      method: 'POST',
      body: JSON.stringify(params)
    });
  }

  // Goals Endpoints
  async getGoals() {
    return this.request('/goals');
  }

  async createGoal(goalData) {
    return this.request('/goals', {
      method: 'POST',
      body: JSON.stringify(goalData)
    });
  }

  async updateGoal(id, goalData) {
    return this.request(`/goals/${id}`, {
      method: 'PUT',
      body: JSON.stringify(goalData)
    });
  }

  async deleteGoal(id) {
    return this.request(`/goals/${id}`, {
      method: 'DELETE'
    });
  }

  // Insights & Chatbot Endpoints
  async getInsights() {
    return this.request('/insights');
  }

  async sendChatMessage(message) {
    return this.request('/chat', {
      method: 'POST',
      body: JSON.stringify({ message })
    });
  }
}

export const api = new ApiClient();
