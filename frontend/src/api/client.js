const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

let onUnauthorizedHandler = null;

export function setUnauthorizedHandler(handler) {
  onUnauthorizedHandler = handler;
}

export function getToken() {
  return localStorage.getItem('hr_rag_token');
}

export function setToken(token) {
  if (token) {
    localStorage.setItem('hr_rag_token', token);
  } else {
    localStorage.removeItem('hr_rag_token');
  }
}

async function request(path, options = {}) {
  const token = getToken();
  const headers = { ...(options.headers || {}) };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (response.status === 401 && onUnauthorizedHandler) {
    onUnauthorizedHandler();
  }

  const text = await response.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }

  if (!response.ok) {
    throw new Error(data?.detail || `Request failed (${response.status})`);
  }
  return data;
}

export async function login(username, password) {
  const body = new URLSearchParams({ username, password });
  return request('/auth/token', {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: body.toString(),
  });
}

export async function fetchMe() {
  return request('/auth/me');
}

export async function fetchChats() {
  return request('/chats');
}

export async function fetchChatDetail(sessionId) {
  return request(`/chats/${sessionId}`);
}

export async function askQuestion(question, sessionId = null, topK = 5) {
  return request('/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, session_id: sessionId, top_k: topK }),
  });
}

export async function fetchDocuments(onlyActive = null) {
  const query = onlyActive === null ? '' : `?only_active=${onlyActive}`;
  return request(`/documents${query}`);
}

export async function ingestDocument(formData) {
  return request('/ingest', {
    method: 'POST',
    body: formData,
  });
}

export async function fetchDepartments() {
  return request('/departments');
}

export async function createDepartment(payload) {
  return request('/departments', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export async function fetchUsers() {
  return request('/users');
}

export async function createUser(payload) {
  return request('/users', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}
