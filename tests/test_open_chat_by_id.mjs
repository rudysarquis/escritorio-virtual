// Opening a chat by its provider's own id: what may be pasted, whose chat it is, and Codex's exact read.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { Chat } from '../app/provider-layer/server/chat/chat.js';
import { CodexChat } from '../app/provider-layer/server/providers/codex/chat.js';

const P = { account: { id: 1 } }, ID = 'aaaaaaaa-0000-4000-8000-000000000001';
function chat(answer, { level = 'manage', kind = 'office' } = {}) {
  const calls = [], rows = new Map(), c = { id: 9, kind };
  const self = Object.create(Chat.prototype);
  Object.assign(self, {
    now: () => 5, need: () => ({ a: { id: 1, key: 'desk', nativeId: 'desk', connectionId: 9 }, s: null }), linkOf: () => c,
    connections: { level: () => level }, agents: { list: () => [{ id: 2, name: 'Other', connectionId: 9, nativeId: 'other' }] },
    call: async (_c, method, p) => { calls.push([method, p]); return answer; },
    sessions: { byKey: (_a, _b, key) => rows.get(key) || null, adopt: (_a, _b, key, label, updated) => { const s = { id: 7, key, label, updated }; rows.set(key, s); return s; } },
  });
  return { self, calls };
}

test('an id beyond the list is asked for exactly, then kept', async () => {
  const { self, calls } = chat({ sessions: [{ key: ID, title: 'Old chat', updatedAt: 3 }] });
  assert.deepEqual(await self.openSession(P, 1, { key: ID }), { session: { id: 7, key: ID, label: 'Old chat', updated: 3 } });
  assert.equal(calls[0][1].sessionKey, ID);
  await self.openSession(P, 1, { key: ID });
  assert.equal(calls.length, 1);
});
test("another agent's chat says whose it is; unknown ids and members are refused", async () => {
  assert.deepEqual(await chat({ sessions: [], elsewhere: { agentKey: 'other', folder: '/x' } }).self.openSession(P, 1, { key: ID }), { elsewhere: { agentId: 2, name: 'Other' } });
  await assert.rejects(chat({ sessions: [], elsewhere: { agentKey: null, folder: '/x' } }).self.openSession(P, 1, { key: ID }), /\/x/);
  await assert.rejects(chat({ sessions: [{ key: 'not-it' }] }).self.openSession(P, 1, { key: ID }), /No chat with this ID/);
  const member = chat({ sessions: [{ key: ID }] }, { level: 'chat' });
  await assert.rejects(member.self.openSession(P, 1, { key: ID }), /No such chat/);
  assert.equal(member.calls.length, 0);
});
test("Codex reads one thread, only of the agent's own project", async () => {
  const thread = { id: ID, projectId: 'p1', name: 'T', source: 'cli' };
  const self = Object.create(CodexChat.prototype);
  Object.assign(self, { agentOf: async () => ({ projectId: 'p2' }), link: { request: async () => ({ thread }) } });
  assert.deepEqual(await self.sessions({ agentKey: 'a', sessionKey: ID }), { sessions: [] });
  self.agentOf = async () => ({ projectId: 'p1' });
  assert.equal((await self.sessions({ agentKey: 'a', sessionKey: ID })).sessions[0]?.key, ID);
});
test('a known chat that went on elsewhere moves up, never down', async () => {
  const { self } = chat({ sessions: [{ key: ID, title: 'T', updatedAt: 50 }] });
  const moved = [];
  Object.assign(self, { capsOf: () => ({ sessions: true }), agentOk: () => true,
    registry: { manifest: () => ({ live: true, capabilities: {} }), implemented: () => true } });
  self.connections.get = () => ({ id: 9, kind: 'office', enabled: true });
  Object.assign(self.sessions, { byKey: () => ({ id: 7, label: 'T', updated: 10 }), wentOn: (id, at) => moved.push([id, at]) });
  await self.syncProvider(P, { id: 1, key: 'desk', nativeId: 'desk', connectionId: 9 });
  assert.deepEqual(moved, [[7, 50]]);
});
test('what may be pasted', () => {
  const src = fs.readFileSync(new URL('../app/provider-layer/client/js/ui/chat-window.js', import.meta.url), 'utf8');
  const nativeIdOf = new Function(`${/export (function nativeIdOf[\s\S]*?\n})/.exec(src)[1]}; return nativeIdOf;`)();
  for (const t of [ID, ` "${ID}" `, `claude --resume ${ID}`, `codex resume ${ID}`, `claude-code:my-project:${ID}`]) assert.equal(nativeIdOf(t), ID, t);
  assert.equal(nativeIdOf('agent:main:main'), 'agent:main:main');
  assert.equal(nativeIdOf(null), '');
});
