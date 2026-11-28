/** Thin fetch wrapper around the FastAPI backend. */

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function request(path, { method = 'GET', body } = {}) {
  const options = { method, headers: {} };
  if (body !== undefined) {
    options.headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(path, options);
  } catch (err) {
    throw new ApiError('Cannot reach the game server.', 0);
  }
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const data = await response.json();
      if (typeof data.detail === 'string') message = data.detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(message, response.status);
  }
  return response.json();
}

export const api = {
  deal: (seed) => request('/api/deal', { method: 'POST', body: seed === undefined ? {} : { seed } }),
  move: (move) => request('/api/move', { method: 'POST', body: move }),
  undo: () => request('/api/undo', { method: 'POST' }),
  redo: () => request('/api/redo', { method: 'POST' }),
  reset: () => request('/api/reset', { method: 'POST' }),
  hint: () => request('/api/hint'),
  state: () => request('/api/state'),
  restore: (state) => request('/api/restore', { method: 'POST', body: state }),
};
