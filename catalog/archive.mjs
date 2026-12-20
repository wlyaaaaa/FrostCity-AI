/** Public Pak v11 directory and selected FP2 data readers. All offsets are byte offsets. */
import { createHash } from 'node:crypto';
import { openSync, closeSync, fstatSync, readSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { inflateSync } from 'node:zlib';
import { decompress } from 'ooz-wasm';

export function check(ok, message) {
  if (!ok) throw Error(message);
}

export class Reader {
  constructor(bytes, pos = 0) { this.b = bytes; this.p = pos; }
  take(n) {
    check(n >= 0 && this.p + n <= this.b.length, 'truncated record');
    return this.b.subarray(this.p, this.p += n);
  }
  byte() { return this.b.readUInt8(this.p++); }
  i32() { return this.b.readInt32LE((this.p += 4) - 4); }
  u32() { return this.b.readUInt32LE((this.p += 4) - 4); }
  u64() {
    const v = Number(this.b.readBigUInt64LE((this.p += 8) - 8));
    check(Number.isSafeInteger(v), 'large offset');
    return v;
  }
  string() {
    const n = this.i32();
    if (!n) return '';
    const width = n < 0 ? 2 : 1, size = width * Math.abs(n);
    return this.take(size).toString(width === 2 ? 'utf16le' : 'utf8', 0, size - width);
  }
}

function bytes(fd, pos, n) {
  check(n >= 0 && n <= 128 * 1024 * 1024 && pos >= 0, 'unsupported read size or position');
  const out = Buffer.allocUnsafe(n);
  check(readSync(fd, out, 0, n, pos) === n, 'incomplete read');
  return out;
}

function section(fd, r) {
  const start = r.u64(), length = r.u64(), hash = r.take(20);
  const data = bytes(fd, start, length);
  check(createHash('sha1').update(data).digest().equals(hash), 'index digest mismatch');
  return new Reader(data);
}

function directory(fd, pack) {
  const footer = new Reader(bytes(fd, fstatSync(fd).size - 205, 205));
  check(footer.byte() === 0, 'encrypted directory');
  check(footer.u32() === 0x5a6f12e1 && footer.u32() === 11, 'expected Pak v11');
  const index = section(fd, footer);
  const codecs = ['None', ...Array.from({length:5}, () =>
    footer.take(32).toString('ascii').replace(/\0.*$/, ''))];
  const mount = index.string().replace(/^\.\.\/\.\.\/\.\.\//, '');
  const count = index.u32();
  index.take(8);
  if (index.u32()) index.take(36);
  check(index.u32(), 'public directory missing');
  const folders = section(fd, index);
  const records = new Reader(index.take(index.u32()));
  check(!index.u32(), 'legacy entries unsupported');
  const files = [];
  for (let i = folders.u32(); i; --i) {
    const folder = folders.string().replace(/^\/+/, '');
    for (let j = folders.u32(); j; --j) {
      const path = mount + folder + folders.string();
      records.p = folders.i32();
      check(records.p >= 0, 'deleted or unsupported entry');
      const bits = records.u32();
      if ((bits & 63) === 63) records.take(4);
      const size = bit => (bits >>> bit) & 1 ? records.u32() : records.u64();
      const codec = codecs[(bits >>> 23) & 63], encrypted = (bits >>> 22) & 1;
      const pos = size(31), length = size(30), packed = codec === 'None' ? length : size(29);
      files.push({path, pack, codec, encrypted, pos, length, packed});
    }
  }
  check(files.length === count && folders.p === folders.b.length, 'incomplete directory');
  return files;
}

export function packNames(folder) {
  return readdirSync(folder).filter(n => /^pakchunk\d+-Windows\.pak$/i.test(n)).sort();
}

export class Archive {
  files = new Map();
  handles = new Map();
  constructor(folder, packs = packNames(folder)) {
    try {
      check(packs.length, 'no Windows base game packs found');
      for (const pack of packs) {
        const fd = openSync(join(folder, pack), 'r');
        this.handles.set(pack, fd);
        for (const file of directory(fd, pack)) {
          check(!this.files.has(file.path), 'ambiguous package ' + file.path);
          this.files.set(file.path, file);
        }
      }
    } catch (e) { this.close(); throw e; }
  }
  close() { for (const fd of this.handles.values()) closeSync(fd); this.handles.clear(); }
  read(path) {
    const entry = this.files.get(path);
    check(entry && !entry.encrypted && /\.(uasset|umap|uexp|locres)$/i.test(path), 'unavailable ' + path);
    check(entry.length <= 64 * 1024 * 1024, 'too large to index');
    const output = Buffer.allocUnsafe(entry.length);
    let offset = 0;
    for (const block of this.chunks(entry)) {
      output.set(block,offset);
      offset += block.length;
    }
    return output;
  }
  // The optional local unpacker can stream larger entries without holding the
  // whole decoded file in memory. Both paths enforce the same protection flags.
  *chunks(entry) {
    check(!entry.encrypted, 'encrypted entry');
    const {pos, length, codec, pack} = entry, fd = this.handles.get(pack);
    const h = bytes(fd, pos, 53);
    check(Number(h.readBigUInt64LE(16)) === length, 'size mismatch');
    check(!!h.readUInt32LE(24) === (codec !== 'None'), 'compression mismatch');
    if (codec === 'None') {
      check(!(h[48] & 1), 'encrypted content');
      for (let i = 0; i < length; i += 1024 * 1024)
        yield bytes(fd, pos + 53 + i, Math.min(length - i, 1024 * 1024));
      return;
    }
    const count = h.readUInt32LE(48);
    check(count > 0 && count <= 65536, 'invalid block count');
    const table = bytes(fd, pos + 52, count * 16 + 5);
    check(!(table[count * 16] & 1), 'encrypted content');
    const block = table.readUInt32LE(count * 16 + 1);
    let done = 0;
    for (let i = 0; i < count; ++i) {
      const a = Number(table.readBigUInt64LE(i * 16)), z = Number(table.readBigUInt64LE(i * 16 + 8));
      const data = bytes(fd, pos + a, z - a), want = Math.min(length - done, block);
      check(want > 0 && want <= 128 * 1024 * 1024, 'invalid block size');
      const raw = codec === 'Oodle' ? decompress(data, want)
        : codec === 'Zlib' ? inflateSync(data, {maxOutputLength:want}) : null;
      check(raw?.length === want, 'unsupported codec or block length ' + codec);
      yield raw;
      done += want;
    }
    check(done === length, 'incomplete payload');
  }
}
