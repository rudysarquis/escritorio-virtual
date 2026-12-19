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
test('a chat opens in the terminal for the owner only, and not while it works', async () => {
  const make = ({ level = 'manage', terminal = true, runs = [] } = {}) => {
    const { self, calls } = chat({}, { level });
    Object.assign(self, { need: () => ({ a: { id: 1, key: 'desk', nativeId: 'desk' }, s: { id: 7, key: ID } }), runs: new Map(runs.entries()),
      registry: { manifest: () => ({}) }, capsOf: () => ({ terminal }) });
    return { self, calls };
  };
  const ok = make();
  assert.deepEqual(await ok.self.openTerminal(P, 1, 7), { opened: true });
  assert.deepEqual(ok.calls, [['terminal', { agentKey: 'desk', sessionKey: ID }]]);
  for (const [o, why] of [[{ level: 'chat' }, /owner/], [{ terminal: false }, /can't be opened/], [{ runs: [{ sessionId: 7 }] }, /Stop the running/]]) {
    const no = make(o);
    await assert.rejects(no.self.openTerminal(P, 1, 7), why);
    assert.equal(no.calls.length, 0);
  }
});
test('the desk bubble says when its chat was last used', () => {
  const src = fs.readFileSync(new URL('../app/game.js', import.meta.url), 'utf8');
  const take = name => new RegExp(`function ${name}\\([\\s\\S]*?\\n}`).exec(src)[0];
  const label = new Function('window', `${take('_friendlySessionLabel')}\n${take('_datedSessionLabel')}\nreturn _datedSessionLabel;`)({ VOI18n: { language: 'pt-BR' } });
  const at = new Date(new Date().getFullYear(), 11, 18, 21, 56).getTime();
  assert.equal(label({ title: 'Claude Code 0a1b2c3d' }, at), '18/12 21:56 · Current chat');
  assert.match(label({ title: 'Claude Code 0a1b2c3d' }, new Date(2020, 0, 2, 3, 4).getTime()), /^02\/01\/20 03:04 · /);
  assert.equal(label({ title: 'Plan' }, 0), 'Plan');
});
