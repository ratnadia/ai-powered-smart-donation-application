export class AuthApiError extends Error {
  constructor(message, fieldErrors = {}) {
    super(message);
    this.name = 'AuthApiError';
    this.fieldErrors = fieldErrors;
  }
}

function extractErrors(payload) {
  const fieldErrors = {};
  let message = '';

  function addError(key, val) {
    if (val == null) return;
    if (typeof val === 'string' && val.trim()) {
      if (key === 'detail' || key === 'non_field_errors') {
        message = message ? `${message} ${val.trim()}` : val.trim();
      } else {
        fieldErrors[key] = fieldErrors[key] ? `${fieldErrors[key]} ${val.trim()}` : val.trim();
      }
    } else if (Array.isArray(val)) {
      val.forEach((item) => addError(key, item));
    } else if (typeof val === 'object') {
      for (const [subKey, subVal] of Object.entries(val)) {
        addError(key ? `${key}.${subKey}` : subKey, subVal);
      }
    }
  }

  if (payload && typeof payload === 'object') {
    for (const [field, value] of Object.entries(payload)) {
      addError(field, value);
    }
  }
  return { fieldErrors, message };
}

async function readResponse(response) {
  if (response.status === 204) return {};

  const text = await response.text();
  if (!text) return {};
  try {
    return JSON.parse(text);
  } catch {
    throw new AuthApiError(
      `The authentication service returned an unexpected response (${response.status}).`,
    );
  }
}

async function getCsrfToken() {
  let response;
  try {
    response = await fetch('/api/auth/csrf/', {
      credentials: 'same-origin',
    });
  } catch {
    throw new AuthApiError('Unable to reach the authentication service. Check that the backend is running.');
  }

  const payload = await readResponse(response);
  if (!response.ok || typeof payload.csrfToken !== 'string') {
    throw new AuthApiError('Unable to initialize secure form submission. Please try again.');
  }
  return payload.csrfToken;
}

async function request(path, { method = 'GET', data, headers: extraHeaders = {} } = {}) {
  const headers = { ...extraHeaders };
  const isFormData = typeof FormData !== 'undefined' && data instanceof FormData;
  if (data !== undefined && !isFormData) headers['Content-Type'] = 'application/json';
  if (method !== 'GET') headers['X-CSRFToken'] = await getCsrfToken();

  let response;
  try {
    response = await fetch(path, {
      method,
      credentials: 'same-origin',
      headers,
      body: data === undefined ? undefined : isFormData ? data : JSON.stringify(data),
    });
  } catch {
    throw new AuthApiError('Unable to reach the authentication service. Check that the backend is running.');
  }

  const payload = await readResponse(response);
  if (!response.ok) {
    const { fieldErrors, message } = extractErrors(payload);
    throw new AuthApiError(
      message || 'The request could not be completed. Review the form and try again.',
      fieldErrors,
    );
  }

  return payload;
}

export function registerDonor(values) {
  return request('/api/auth/donors/register/', {
    method: 'POST',
    data: values,
  });
}

export function registerNgo(values) {
  return request('/api/auth/ngos/register/', {
    method: 'POST',
    data: values,
  });
}

export function loginDonor(values) {
  return request('/api/auth/donors/login/', {
    method: 'POST',
    data: { email: values.email, password: values.password },
  });
}

export function loginNgo(values) {
  return request('/api/auth/ngos/login/', {
    method: 'POST',
    data: { email: values.email, password: values.password },
  });
}

export function loginAdmin(values) {
  return request('/api/auth/admin/login/', {
    method: 'POST',
    data: { email: values.email, password: values.password },
  });
}

export function getCurrentSession() {
  return request('/api/auth/session/');
}

export function logout() {
  return request('/api/auth/logout/', {
    method: 'POST',
    data: {},
  });
}

export function apiRequest(path, options = {}) {
  return request(path, options);
}

export function getAdminOverview() {
  return request('/api/admin/overview/');
}

export function getAdminUsers(filters = {}) {
  const query = new URLSearchParams(filters).toString();
  return request(`/api/admin/users/${query ? `?${query}` : ''}`);
}

export function adminUserAction(userId, action, data = {}) {
  return request(`/api/admin/users/${userId}/${action}/`, { method: 'POST', data });
}

export function getAdminNotifications() {
  return request('/api/admin/notifications/');
}

export function markAdminNotificationRead(notificationId) {
  return request(`/api/admin/notifications/${notificationId}/read/`, { method: 'POST', data: {} });
}

export function getPortalNotifications(role) {
  const path = role === 'ADMIN' ? '/api/admin/notifications/' : '/api/notifications/';
  return request(path);
}

export function getPortalUnreadCount(role) {
  const path = role === 'ADMIN'
    ? '/api/admin/notifications/unread-count/'
    : '/api/notifications/unread-count/';
  return request(path);
}

export function markPortalNotificationRead(role, notificationId) {
  const path = role === 'ADMIN' ? '/api/admin/notifications/' : '/api/notifications/';
  return request(`${path}${notificationId}/read/`, { method: 'POST', data: {} });
}

export function markAllPortalNotificationsRead(role) {
  const path = role === 'ADMIN' ? '/api/admin/notifications/' : '/api/notifications/';
  return request(`${path}read-all/`, { method: 'POST', data: {} });
}
