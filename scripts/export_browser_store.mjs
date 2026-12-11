// Shared implementation for the shell and PowerShell entrypoints. Requires Relate 1.6.0.
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const installed = join(process.env.LOCALAPPDATA ?? '', 'Programs', 'relate', 'relate.exe');
const cli = process.env.RELATE_CLI || (existsSync(installed) ? installed : 'relate');
const run = (args, input) => execFileSync(cli, args, { cwd: root, encoding: 'utf8', input, maxBuffer: 32 * 1024 * 1024 });
const sha = (file) => createHash('sha256').update(readFileSync(file)).digest('hex');
const source = join(root, 'data/golmok.rl');
const sourceHash = sha(source);
const version = run(['--version']).trim();
if (!/\bv?1\.6\.0\b/.test(version)) throw new Error(`Expected Relate 1.6.0, got ${version}`);
const info = JSON.parse(run(['info', '--database', source, '--json']));
const temporary = mkdtempSync(join(tmpdir(), 'golmok-browser-'));
try {
  const clone = join(temporary, 'clone');
  run(['clone', '--to-snapshot-format', 'json', source, clone]);
  const manifest = JSON.parse(readFileSync(join(clone, 'manifest.json'), 'utf8'));
  if (manifest.checkpoint_lsn !== info.checkpoint_lsn) throw new Error('Clone checkpoint LSN differs from source');
  const staging = join(temporary, 'published');
  mkdirSync(staging);
  const paths = ['manifest.json', 'graph.json', ...readdirSync(join(clone, 'wal')).filter(n => n.endsWith('.log')).sort().map(n => `wal/${n}`)];
  const files = paths.map(path => {
    const target = join(staging, path);
    mkdirSync(dirname(target), { recursive: true });
    cpSync(join(clone, path), target);
    return { path, bytes: statSync(target).size, sha256: sha(target) };
  });
  // Exact CLI envelopes, not the presentation-shaped answers, make full-row verification possible.
  const params = JSON.parse(readFileSync(join(root, 'queries/params.json'), 'utf8'));
  const queries = Object.entries(params).filter(([name]) => name.endsWith('.cypher')).map(([file, parameters]) => {
    const cypher = readFileSync(join(root, 'queries', file), 'utf8');
    const result = JSON.parse(run(['query', '--database', source, '--read-only', '--mode', 'envelope', '--no-agent-mode',
      ...Object.entries(parameters).flatMap(([k, v]) => ['--param', `${k}=${JSON.stringify(v)}`])], cypher).trim().split('\n').pop());
    if (result.error) throw new Error(`${file}: ${result.error}`);
    return { file, cypher, params: parameters, columns: result.columns, rows: result.rows };
  });
  writeFileSync(join(staging, 'queries.json'), JSON.stringify({ queries }, null, 2) + '\n');
  const lock = { relate_version: '1.6.0', command: 'relate clone --to-snapshot-format json data/golmok.rl <tmp>',
    rl_path: 'data/golmok.rl', rl_sha256: sourceHash, rl_bytes: statSync(source).size,
    checkpoint_lsn: info.checkpoint_lsn, nodes: info.node_count, relationships: info.rel_count, files,
    query_export: { path: 'queries.json', sha256: sha(join(staging, 'queries.json')) } };
  writeFileSync(join(staging, 'store.lock.json'), JSON.stringify(lock, null, 2) + '\n');
  writeFileSync(join(staging, '.gitignore'), '# The empty native WAL is required even though global Git rules ignore logs.\n!wal/\n!wal/*.log\n');
  if (sha(source) !== sourceHash) throw new Error('Source changed during export; retry after the writer closes');
  const destination = join(root, 'web/public/store/golmok');
  // Fixed destination inside this worktree; never delete a computed external path.
  rmSync(destination, { recursive: true, force: true });
  cpSync(staging, destination, { recursive: true });
  console.log(`Exported ${relative(root, destination)}: LSN ${lock.checkpoint_lsn}, ${lock.nodes} nodes, ${lock.relationships} relationships, ${files.reduce((n, f) => n + f.bytes, 0)} native bytes; ${queries.length} query envelopes`);
} finally {
  rmSync(temporary, { recursive: true, force: true });
}
