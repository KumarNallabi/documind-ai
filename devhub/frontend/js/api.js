const API_BASE = window.DEVHUB_CONFIG.API_BASE;

const DevHubAPI = {
  token() {
    return localStorage.getItem('devhub_token');
  },

  requireAuth() {
    if (!this.token()) {
      window.location.href = 'login.html';
    }
  },

  async _fetch(path, options = {}) {
    const res = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${this.token()}`,
        ...(options.headers || {}),
      },
    });

    if (res.status === 401) {
      localStorage.removeItem('devhub_token');
      window.location.href = 'login.html';
      return null;
    }

    if (!res.ok) throw new Error(`Request failed: ${res.status}`);

    return res.json();
  },

  // Existing APIs
  getIntegrations() {
    return this._fetch('/api/integrations');
  },

  disconnectIntegration(provider) {
    return this._fetch(`/api/integrations/${provider}`, {
      method: 'DELETE'
    });
  },

  getEvents(source, limit) {
    const params = [];
    if (source) params.push(`source=${encodeURIComponent(source)}`);
    if (limit) params.push(`limit=${encodeURIComponent(limit)}`);
    const qs = params.length ? `?${params.join('&')}` : '';
    return this._fetch(`/api/events${qs}`);
  },

  getStats() {
    return this._fetch('/api/events/stats');
  },

  // ---------------- GitHub ----------------

  getGithubRepos() {
    return this._fetch('/api/github/repos');
  },

  syncGithubRepos() {
    return this._fetch('/api/github/sync', {
      method: 'POST'
    });
  },

  // ---------------- Jira ----------------

  getJiraProjects() {
    return this._fetch('/api/jira/projects');
  },

  syncJira() {
    return this._fetch('/api/jira/sync', {
      method: 'POST'
    });
  },

  // ---------------- Slack ----------------

  syncSlack() {
    return this._fetch('/api/slack/sync', {
      method: 'POST'
    });
  },

  // ---------------- Confluence ----------------

  getConfluencePages() {
    return this._fetch('/api/confluence/pages');
  },

  syncConfluence() {
    return this._fetch('/api/confluence/sync', {
      method: 'POST'
    });
  },

  // ---------------- Chat ----------------

  sendChat(message) {
    return this._fetch('/api/chat', {
      method: 'POST',
      body: JSON.stringify({ message })
    });
  },

  getChatHistory() {
    return this._fetch('/api/chat/history');
  },

  wsURL() {
    return `${API_BASE.replace('http', 'ws')}/api/events/ws?token=${encodeURIComponent(this.token())}`;
  },
};