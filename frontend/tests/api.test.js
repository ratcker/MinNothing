import { test } from "node:test";
import assert from "node:assert/strict";
import { readRegistry, submissionMessage, submitApplication } from "../src/api.js";

const application = { id: 1, status: "approved", created_at: "2026-01-01T12:00:00Z" };

function fetchMock(t, handler) {
  return t.mock.method(globalThis, "fetch", handler);
}

test("submission is one empty POST and returns the receipt", async t => {
  const request = fetchMock(t, async (path, options) => {
    assert.equal(path, "/api/applications");
    assert.equal(options.method, "POST");
    assert.equal(options.body, undefined);
    return Response.json(application, { status: 201 });
  });
  assert.deepEqual(await submitApplication(), application);
  assert.equal(request.mock.callCount(), 1);
});

test("unknown POST outcome is never retried", async t => {
  const request = fetchMock(t, async () => { throw new TypeError("disconnected"); });
  await assert.rejects(submitApplication(), error => {
    assert.match(submissionMessage(error), /обновите список/);
    return true;
  });
  assert.equal(request.mock.callCount(), 1);
});

test("rejected submission doesn't display server details", async t => {
  const request = fetchMock(t, async () => Response.json({ detail: "private" }, { status: 403 }));
  await assert.rejects(submitApplication(), error => {
    assert.match(submissionMessage(error), /отклонено/);
    assert.doesNotMatch(submissionMessage(error), /private/);
    return true;
  });
  assert.equal(request.mock.callCount(), 1);
});

test("zero and empty list are valid results", async t => {
  fetchMock(t, async url => Response.json(url.endsWith("stats") ? { total: 0 } : []));
  const { signal } = new AbortController();
  assert.deepEqual(await readRegistry("stats", signal), { total: 0 });
  assert.deepEqual(await readRegistry("applications", signal), []);
});

test("GET recovers from one temporary failure", async t => {
  const request = fetchMock(t, async () => Response.json([application]));
  request.mock.mockImplementationOnce(async () => new Response(null, { status: 503 }));
  const rows = await readRegistry("applications", new AbortController().signal);
  assert.deepEqual(rows, [application]);
  assert.equal(request.mock.callCount(), 2);
});

test("bounded retry on network failure", async t => {
  const request = fetchMock(t, async () => { throw new TypeError("offline"); });
  await assert.rejects(readRegistry("stats", new AbortController().signal));
  assert.equal(request.mock.callCount(), 2);
});

test("aborted refresh is not repeated", async t => {
  const controller = new AbortController();
  const request = fetchMock(t, async () => {
    controller.abort();
    throw new TypeError("offline");
  });
  await assert.rejects(readRegistry("stats", controller.signal));
  assert.equal(request.mock.callCount(), 1);
});

test("invalid responses cannot replace good data or open a receipt", async t => {
  const request = fetchMock(t, async () => Response.json([{ ...application, created_at: "bad" }]));
  const { signal } = new AbortController();
  await assert.rejects(readRegistry("applications", signal));
  await assert.rejects(submitApplication());
  request.mock.mockImplementation(async () => Response.json({ total: -1 }));
  await assert.rejects(readRegistry("stats", signal));
  assert.equal(request.mock.callCount(), 3);
});
