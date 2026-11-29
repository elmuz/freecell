import assert from 'node:assert/strict';
import { test } from 'node:test';

import { ApiError, api } from '../core/api.js';

/** Run `body` with `fetch` stubbed, then restore the real one. */
async function withFetch(impl, body) {
  const original = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (path, options = {}) => {
    calls.push({ path, options });
    return impl(path, options);
  };
  try {
    await body(calls);
  } finally {
    globalThis.fetch = original;
  }
}

const json = (status, body) => ({
  ok: status >= 200 && status < 300,
  status,
  json: async () => body,
});

test('a move carries the reference, the move and the auto-play preference', async () => {
  await withFetch(
    () => json(200, { steps: [] }),
    async (calls) => {
      const ref = { seed: 42, steps: [{ move: {}, auto: [] }] };
      await api.move(ref, { source_type: 'tableau', source_idx: 0, target_type: 'freecell', target_idx: 1 }, false);
      const { path, options } = calls[0];
      assert.equal(path, '/api/move');
      assert.equal(options.method, 'POST');
      const body = JSON.parse(options.body);
      assert.equal(body.seed, 42);
      assert.deepEqual(body.steps, ref.steps);
      assert.equal(body.auto_play, false);
      assert.equal(body.move.target_idx, 1);
    },
  );
});

test('a deal without a seed sends an empty body', async () => {
  await withFetch(
    () => json(200, { steps: [] }),
    async (calls) => {
      await api.deal();
      assert.deepEqual(JSON.parse(calls[0].options.body), {});
    },
  );
});

test('the hint is a POST because it needs the position', async () => {
  await withFetch(
    () => json(200, { move: null, message: '' }),
    async (calls) => {
      await api.hint({ seed: 7, steps: [] });
      assert.equal(calls[0].options.method, 'POST');
      assert.equal(JSON.parse(calls[0].options.body).seed, 7);
    },
  );
});

test('a 422 tells the player to reload instead of calling the move illegal', async () => {
  await withFetch(
    () => json(422, { detail: [{ loc: ['body', 'seed'], msg: 'Field required' }] }),
    async () => {
      await assert.rejects(
        () => api.move({ seed: 1, steps: [] }, { source_type: 'tableau' }),
        (err) => {
          assert.ok(err instanceof ApiError);
          assert.equal(err.status, 422);
          assert.match(err.message, /out of date/i);
          return true;
        },
      );
    },
  );
});

test('a string detail from the server is surfaced as-is', async () => {
  await withFetch(
    () => json(400, { detail: 'Illegal move tableau:0 -> foundation:0' }),
    async () => {
      await assert.rejects(
        () => api.move({ seed: 1, steps: [] }, {}),
        (err) => err.status === 400 && /Illegal move/.test(err.message),
      );
    },
  );
});

test('an unreachable server is reported as unreachable', async () => {
  await withFetch(
    () => {
      throw new TypeError('fetch failed');
    },
    async () => {
      await assert.rejects(
        () => api.deal(1),
        (err) => err instanceof ApiError && err.status === 0 && /Cannot reach/.test(err.message),
      );
    },
  );
});
