// Relate 1.6.0's undocumented MDBOPF01 catalog layout, verified by the browser spike.
// Keep the WASM version pinned; the catalog is not a public compatibility contract.
type SyncHandle = { truncate(size: number): void; write(bytes: Uint8Array, options: { at: number }): number; flush(): void; close(): void };
type SyncFile = FileSystemFileHandle & { createSyncAccessHandle(): Promise<SyncHandle> };
export class OpfsUnavailable extends Error {}

const CRC = (() => {
  const table = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    table[n] = c >>> 0;
  }
  return table;
})();
function crc32(bytes: Uint8Array) {
  let c = 0xffffffff;
  for (const x of bytes) c = CRC[(c ^ x) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}
export function buildCatalog(entries: { slot: number; name: string }[]) {
  const enc = new TextEncoder();
  const head = new Uint8Array(16);
  head.set(enc.encode("MDBOPF01"));
  const dv = new DataView(head.buffer);
  dv.setUint32(8, 1, true);
  dv.setUint32(12, entries.length, true);
  const parts = [head];
  for (const e of entries) {
    const name = enc.encode(e.name), h = new Uint8Array(8), d = new DataView(h.buffer);
    d.setUint32(0, e.slot, true);
    d.setUint32(4, name.length, true);
    parts.push(h, name);
  }
  const len = parts.reduce((n, p) => n + p.length, 0), out = new Uint8Array(len + 4);
  let offset = 0;
  for (const p of parts) { out.set(p, offset); offset += p.length; }
  new DataView(out.buffer).setUint32(len, crc32(out.subarray(0, len)), true);
  return out;
}
async function writeWhole(dir: FileSystemDirectoryHandle, name: string, bytes: Uint8Array) {
  const file = await dir.getFileHandle(name, { create: true }) as SyncFile;
  if (typeof file.createSyncAccessHandle !== "function") throw new OpfsUnavailable("OPFS sync access handles are unavailable");
  let h: SyncHandle;
  try { h = await file.createSyncAccessHandle(); }
  catch (e) {
    if (["SecurityError", "NotAllowedError", "NotSupportedError"].includes((e as Error).name)) throw new OpfsUnavailable((e as Error).message);
    throw e;
  }
  try {
    h.truncate(0);
    if (h.write(bytes, { at: 0 }) !== bytes.length) throw new Error("Incomplete OPFS write");
    h.flush();
  } finally { h.close(); }
}
export async function seedOpfsStore(name: string, files: { path: string; bytes: Uint8Array }[]) {
  if (!navigator.storage?.getDirectory) throw new OpfsUnavailable("OPFS is unavailable");
  let root: FileSystemDirectoryHandle;
  try { root = await navigator.storage.getDirectory(); }
  catch (e) {
    if (["SecurityError", "NotAllowedError", "NotSupportedError"].includes((e as Error).name)) throw new OpfsUnavailable((e as Error).message);
    throw e;
  }
  const base = await root.getDirectoryHandle("relate", { create: true });
  // Best effort only: an open store in another tab remains protected by its engine lock.
  for await (const key of (base as unknown as { keys(): AsyncIterable<string> }).keys()) {
    if (key.startsWith("golmok-")) try { await base.removeEntry(key, { recursive: true }); } catch { /* active store */ }
  }
  const dir = await base.getDirectoryHandle(name, { create: true });
  if (files.length > 64) throw new Error("OPFS catalog exceeds its 64 slots");
  const entries = files.map((f, i) => ({ slot: 63 - i, name: f.path }));
  for (const [i, f] of files.entries()) await writeWhole(dir, `slot-${String(entries[i].slot).padStart(2, "0")}`, f.bytes);
  await writeWhole(dir, "catalog", buildCatalog(entries));
}
