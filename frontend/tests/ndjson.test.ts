// Streamed recording results arrive as NDJSON in arbitrary chunks (see app/main.py _stream_recording_job).
// Run: npm test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createNdjsonReader } from '../src/lib/ndjson.ts';

test('returns each complete line once, in order', () => {
  const reader = createNdjsonReader<{ event: string }>();
  assert.deepEqual(reader.push('{"event":"received"}\n{"event":"transcript","text":"مرحبا"}\n'),
    [{ event: 'received' }, { event: 'transcript', text: 'مرحبا' }]);
  assert.equal(reader.rest(), '');
});

test('waits for the rest of a line split across chunks', () => {
  const reader = createNdjsonReader<{ event: string; text?: string }>();
  assert.deepEqual(reader.push('{"event":"trans'), []);
  assert.deepEqual(reader.push('cript","text":"صباح'), []);
  assert.deepEqual(reader.push(' الخير"}\n{"event":"res'), [{ event: 'transcript', text: 'صباح الخير' }]);
  assert.equal(reader.rest(), '{"event":"res');
  assert.deepEqual(reader.push('ult","data":{"ok":true}}\n'), [{ event: 'result', data: { ok: true } }]);
});

test('ignores blank lines and Windows line endings', () => {
  const reader = createNdjsonReader();
  assert.deepEqual(reader.push('\n{"event":"received"}\r\n\n'), [{ event: 'received' }]);
});
