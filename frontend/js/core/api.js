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

/**
 * Every call carries the deal and the actions played so far; the server keeps
 * no game. A reference is `{seed, steps}` and comes straight from the previous
 * response, so the store never builds one by hand.
 */
export const api = {
  deal: (seed) => request('/api/deal', { method: 'POST', body: seed === undefined ? {} : { seed } }),
  restore: (ref) => request('/api/restore', { method: 'POST', body: ref }),
  move: (ref, move, autoPlay = true) =>
    request('/api/move', { method: 'POST', body: { ...ref, move, auto_play: autoPlay } }),
  undo: (ref) => request('/api/undo', { method: 'POST', body: ref }),
  redo: (ref, action) => request('/api/redo', { method: 'POST', body: { ...ref, action } }),
  hint: (ref) => request('/api/hint', { method: 'POST', body: ref }),
  autoResolve: (ref) => request('/api/auto-resolve', { method: 'POST', body: ref }),
  partialResolve: (ref) => request('/api/partial-resolve', { method: 'POST', body: ref }),
  canPartialResolve: (ref) => request('/api/can-partial-resolve', { method: 'POST', body: ref }),
  canAutoResolve: (ref) => request('/api/can-auto-resolve', { method: 'POST', body: ref }),
  health: () => request('/api/health'),
};
