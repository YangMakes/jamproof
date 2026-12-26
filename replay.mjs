// Run the published CLI and MCP binaries locally. Only the eight named cards
// cross the boundary from this directory into the disposable publisher home.
import { spawn, execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import assert from 'node:assert/strict';

const root = dirname(fileURLToPath(import.meta.url));
const python = process.platform === 'win32' ? 'python' : 'python3';
const work = mkdtempSync(join(tmpdir(), 'jamproof-'));
const publisher = join(work, 'publisher');
const reader = join(work, 'reader');
const snapshot = join(root, 'proof');
const read = name => JSON.parse(readFileSync(name, 'utf8'));
const sum = file => createHash('sha256').update(readFileSync(file)).digest('hex');
const save = (p, v) => writeFileSync(p, JSON.stringify(v, null, 2) + '\n');
const binaries = {
  cli: 'cli/bin/knolo.mjs', mcp: 'mcp/bin/knolo-mcp.mjs', box: 'box/bin/knolo-box.mjs'
};
const bin = tool => join(root, 'node_modules/@knolo', binaries[tool]);
function options(home) {
  const env = { HOME: home, USERPROFILE: home, PATH: process.env.PATH, LANG: 'en_US.UTF-8' };
  if (process.env.SystemRoot) env.SystemRoot = process.env.SystemRoot;
  return { env, cwd: home };
}
function run(tool, home, ...args) {
  return execFileSync(process.execPath, [bin(tool), ...args], {
    ...options(home), encoding: 'utf8', timeout: 30000, stdio: ['ignore', 'pipe', 'pipe']
  }).trim();
}
const cli = (...args) => run('cli', reader, ...args);
const cases = [
  ['01-archive', 'zip entry missing'],
  ['02-paths', 'case mismatch'],
  ['03-budget', 'archive budget'],
  ['04-remote', 'remote asset review'],
  ['05-binding', 'stale smoke evidence'],
  ['06-embed', 'mobile iframe input'],
  ['07-audio', 'audio after gesture'],
  ['08-decision', 'decision precedence']
];
function build(dest) {
  const skills = join(publisher, 'skills');
  const managed = join(publisher, 'managed');
  const config = join(publisher, 'config.json');
  mkdirSync(managed);
  for (const [name] of cases) {
    mkdirSync(join(skills, name), { recursive: true });
    copyFileSync(join(root, 'pack', name, 'SKILL.md'), join(skills, name, 'SKILL.md'));
  }
  run('box', publisher, 'init', '--config', config, '--skills', skills, '--managed-skills', managed, '--agent', 'publisher');
  run('box', publisher, 'build', '--config', config);
  const out = join(publisher, '.knolo/box');
  const index = read(join(out, 'pins.json'));
  assert.deepEqual(Object.keys(index.scopes), ['skills']);
  assert.deepEqual(index.skipped, []);
  const { sha256, stateRoot } = index.scopes.skills;
  mkdirSync(dest);
  copyFileSync(join(out, 'skills.v5'), join(dest, 'playbook.v5'));
  copyFileSync(join(out, 'policy.json'), join(dest, 'policy.json'));
  save(join(dest, 'pin.json'), { sha256, stateRoot });
}
async function search(config, stateRoot) {
  const child = spawn(process.execPath, [bin('mcp'), '--config', config], {
    ...options(reader), stdio: ['pipe', 'pipe', 'inherit']
  });
  const responses = createInterface({ input: child.stdout })[Symbol.asyncIterator]();
  const send = msg => child.stdin.write(JSON.stringify({ jsonrpc: '2.0', ...msg }) + '\n');
  const call = async (id, method, params) => {
    send({ id, method, params });
    for (;;) {
      const line = await responses.next();
      assert(!line.done, 'MCP closed before returning a response');
      const msg = JSON.parse(line.value);
      if (!('id' in msg)) continue;
      assert.equal(msg.id, id);
      assert(!msg.error && !msg.result?.isError, JSON.stringify(msg));
      return msg.result;
    }
  };
  const timer = setTimeout(() => child.kill(), 30000);
  let demo, other;
  try {
    await call(1, 'initialize', { protocolVersion: '2025-11-25', capabilities: {}, clientInfo: {name:'jamproof',version:'1.0.0'} });
    send({ method: 'notifications/initialized' });
    let id = 2;
    for (const [name, query] of cases) {
      const result = await call(id++, 'tools/call', { name:'knolo_search', arguments:{ query, limit:1 } });
      const [hit] = result.structuredContent.hits;
      assert.equal(hit?.stateRoot, stateRoot);
      assert.equal(hit.imageId, 'playbook');
      assert.equal(hit.match, 'all', query);
      assert(hit.excerpt.includes('skills/' + name + '/SKILL.md'), query + ' returned ' + hit.excerpt.slice(0,80));
      assert.match(hit.receiptId, /^qr_[0-9a-f]+$/);
      if (name === '02-paths') other = hit.receiptId;
      if (name === '05-binding') {
        const example = JSON.parse(execFileSync(python, ['-B', join(root, 'demo.py')], {
          ...options(reader), encoding: 'utf8', timeout: 10000
        }));
        assert.equal(example.knolo_search, query);
        assert.equal(example.A_checks_on_B.decision, 'RETEST');
        assert(hit.excerpt.includes(example.A_checks_on_B.decision));
        demo = { query, hit };
      }
      console.log(query + ' -> ' + name);
    }
    return { demo, other };
  } finally {
    clearTimeout(timer);
    child.stdin.end();
    child.kill();
  }
}
function verify(dir, image) {
  const bundle = join(dir, 'query.json');
  const check = cli('receipt', 'verify', bundle, '--pack', image);
  const cite = cli('receipt', 'cite', bundle, '--pack', image);
  assert.equal(JSON.parse(check).ok, true);
  assert.equal(JSON.parse(cite).bundleSha256, 'sha256-' + sum(bundle));
  return { check, cite };
}
// A valid receipt can answer a different question about the same image.
function matchDemo(dir, { query, hit }) {
  const { receipt } = read(join(dir, 'query.json'));
  assert.equal(receipt.query, query, 'Wrong demo question');
  assert.equal(receipt.queryResult.resultRoot, hit.resultRoot, 'Wrong retrieval result');
  const { objectId, start, end } = hit;
  assert.deepEqual(receipt.returned, [{ objectId, start, end }], 'Wrong evidence span');
}
try {
  const mode = process.argv[2] ?? '--replay';
  assert(['--replay','--rebuild','--record'].includes(mode));
  mkdirSync(publisher); mkdirSync(reader);
  const dir = mode === '--rebuild' ? join(work, 'rebuilt') : snapshot;
  if (mode !== '--replay') build(dir); // --record refuses to overwrite an existing snapshot
  const { sha256, stateRoot } = read(join(dir, 'pin.json'));
  const image = join(dir, 'playbook.v5');
  assert.equal(sum(image), sha256);
  if (mode === '--rebuild') {
    assert.deepEqual({sha256, stateRoot}, read(join(snapshot, 'pin.json')), 'Rebuilt pin differs from the published snapshot');
  }
  cli('verify', image);
  if (mode === '--replay') {
    const original = verify(snapshot, image);
    assert.deepEqual(JSON.parse(original.check), read(join(dir, 'verify.json')));
    assert.deepEqual(JSON.parse(original.cite), read(join(dir, 'cite.json')));
    assert.equal(JSON.parse(original.cite).pack.stateRoot, stateRoot);
  }
  const config = join(reader, 'mount.json');
  cli('mount', 'add', 'sha256:' + sha256, '--path', image, '--policy', join(dir, 'policy.json'),
      '--config', config, '--id', 'playbook', '--agent', 'reviewer', '--audit-dir', join(reader, 'audit'));
  const { demo, other } = await search(config, stateRoot);
  if (mode === '--replay') matchDemo(snapshot, demo);
  const control = join(reader, 'other-query');
  mkdirSync(control);
  cli('receipt', 'export', other, '--config', config, '--out', join(control, 'query.json'));
  verify(control, image);
  assert.throws(() => matchDemo(control, demo), /Wrong demo question/);
  console.log('The asset-path receipt verified but was rejected for the stale-build question.');
  const out = mode === '--record' ? dir : reader;
  cli('receipt', 'export', demo.hit.receiptId, '--config', config, '--out', join(out, 'query.json'));
  const { check, cite } = verify(out, image);
  matchDemo(out, demo);
  assert.equal(JSON.parse(cite).pack.stateRoot, stateRoot);
  if (mode === '--record') {
    writeFileSync(join(dir, 'verify.json'), check + '\n');
    writeFileSync(join(dir, 'cite.json'), cite + '\n');
  }
  console.log('8/8 retrievals, local receipt export, verify and cite passed.');
  console.log('Image SHA-256', sha256, '\nState root', stateRoot);
  if (process.argv.includes('--tests')) {
    execFileSync(python, ['-B', '-m', 'unittest', 'discover'], { cwd: root, stdio: 'inherit' });
  }
} finally {
  rmSync(work, { recursive: true, force: true });
}
