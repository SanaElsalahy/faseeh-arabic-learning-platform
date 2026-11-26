// Browser Arabic-only rules, checked against the same cases as the backend (tests/test_arabic_input.py).
// Run: npm test   (Node's built-in test runner; Node strips the TypeScript types itself)
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import {
  findDisallowed, hasFormatting, keepAllowed, parseFormatted, requiresArabicAnswer, stripFormatting, validateArabicAnswer,
} from '../src/lib/arabicInput.ts';

const cases = JSON.parse(readFileSync(new URL('../../tests/fixtures/arabic_input_cases.json', import.meta.url), 'utf8'));

for (const c of cases.validate) {
  test(`validate: ${c.name}`, () => {
    const result = validateArabicAnswer(c.text);
    assert.equal(result.ok, c.ok);
    if (!c.ok) assert.equal(result.reason, c.reason);
  });
}

for (const c of cases.disallowed) {
  test(`disallowed characters: ${c.text}`, () => assert.deepEqual(findDisallowed(c.text), c.chars));
}

for (const c of cases.strip) {
  test(`strip formatting: ${JSON.stringify(c.text).slice(0, 24)}`, () => assert.equal(stripFormatting(c.text), c.plain));
}

test('pasted mixed text keeps the Arabic and reports what was removed', () => {
  assert.deepEqual(keepAllowed('أذهب to المدرسة'), { text: 'أذهب  المدرسة', removed: 2 });
  assert.deepEqual(keepAllowed('مرحبا 😀'), { text: 'مرحبا ', removed: 1 });
  assert.deepEqual(keepAllowed('سلام'), { text: 'سلام', removed: 0 });
});

test('formatting is parsed into data, never HTML', () => {
  const blocks = parseFormatted('**عنوان**\n- أ\n- ب\n1. واحد\n<b>نص</b>');
  assert.equal(blocks[0].kind, 'paragraph');
  assert.deepEqual(blocks[1], { kind: 'bullets', items: [[{ text: 'أ', bold: false }], [{ text: 'ب', bold: false }]] });
  assert.equal(blocks[2].kind, 'numbers');
  // Markup-looking text stays literal text for React to escape.
  assert.deepEqual(blocks[3], { kind: 'paragraph', spans: [{ text: '<b>نص</b>', bold: false }] });
  assert.ok(hasFormatting('- بند'));
  assert.ok(!hasFormatting('نص عادي'));
});

test('which answers are Arabic-only', () => {
  assert.ok(requiresArabicAnswer({ skill: 'writing', task: 'free_writing', choices: [] }));
  assert.ok(requiresArabicAnswer({ skill: 'writing', task: 'dictation', choices: [] }));
  assert.ok(requiresArabicAnswer({ skill: 'vocabulary', task: 'en_to_ar', choices: [] }));
  assert.ok(requiresArabicAnswer({ skill: 'speaking', task: 'read_aloud', choices: [] }));
  assert.ok(!requiresArabicAnswer({ skill: 'writing', task: 'ar_to_en', choices: [] }));
  assert.ok(!requiresArabicAnswer({ skill: 'writing', task: 'free_writing', choices: ['أ', 'ب'] }));
  assert.ok(!requiresArabicAnswer({ skill: 'reading', task: 'word_meaning', choices: [] }));
  assert.ok(!requiresArabicAnswer({ skill: 'grammar', task: 'grammar_topic', choices: [] }));
});
