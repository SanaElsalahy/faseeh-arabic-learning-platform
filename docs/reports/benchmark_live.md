# Faseeh benchmark report (live)

Generated: 2026-11-11T15:51:44+00:00
Content: 711 approved records ({"reading": 217, "writing": 94, "listening": 50, "speaking": 128, "vocabulary": 210, "grammar": 12})

## Normalization
- 12/12 cases (accuracy 1.0)

## Supervisor routing (deterministic intent parser)
- skill accuracy 1.0 on 16 requests; level accuracy 1.0; task accuracy 1.0

## Keyed assessment (all skills, all levels with content)
- 351 cases; Critic decisions {"approved": 332, "requires_review": 19}; mastery-policy violations 0

| skill | cases | verdict accuracy | critic approval | median ms | p95 ms |
|---|---|---|---|---|---|
| reading | 59 | 1.0 | 0.9153 | 7.7 | 9.5 |
| listening | 54 | 1.0 | 1.0 | 7.7 | 9.6 |
| speaking | 54 | 1.0 | 1.0 | 8.0 | 12.1 |
| writing | 45 | 1.0 | 0.6889 | 7.4 | 10.3 |
| vocabulary | 78 | 1.0 | 1.0 | 7.6 | 9.6 |
| grammar | 61 | 1.0 | 1.0 | 8.0 | 9.5 |

| level | cases | verdict accuracy |
|---|---|---|
| A1 | 59 | 1.0 |
| A2 | 60 | 1.0 |
| B1 | 59 | 1.0 |
| B2 | 60 | 1.0 |
| C1 | 62 | 1.0 |
| C2 | 51 | 1.0 |

## Answer-key leakage
- 1167 activities checked, 40 leak(s)

## Critic logic
- 5/5 checks: rejects_wrong_verdict=ok, rejects_unapproved_feedback=ok, rejects_ungrounded_correction=ok, requires_review_low_confidence=ok, approves_consistent_result=ok

## LangGraph revision loop
- revisions 1, LLM calls 2, final decision approved, passed=True
- nodes: load_learner -> resolve_activity -> transcribe -> assess -> critic -> assess -> critic -> finalize -> update_progress -> recommend

## CEFR coverage (approved records)
| skill | A1 | A2 | B1 | B2 | C1 | C2 |
|---|---|---|---|---|---|---|
| reading | 34 | 34 | 34 | 45 | 45 | 25 |
| writing | 19 | 23 | 23 | 13 | 13 | 3 |
| listening | 6 | 10 | 10 | 8 | 8 | 8 |
| speaking | 23 | 27 | 27 | 17 | 17 | 17 |
| vocabulary | 40 | 40 | 40 | 40 | 40 | 10 |
| grammar | 2 | 2 | 2 | 2 | 2 | 2 |
- gaps: none

## Live Gemini rubric evaluation
- model gemini-3.8-flash; agreement with expected pass/fail 0.3333; usage {"calls": 3, "failures": 0, "retries": 9, "prompt_tokens": 2296, "output_tokens": 864, "seconds": 418.01}; 418.0s
  - {'case': 'A1', 'overall': 0.8, 'task_completed': False, 'expected_pass': True, 'agrees': False, 'corrections': 0, 'corrections_grounded': True}
  - {'case': 'B1', 'overall': 0.72, 'task_completed': False, 'expected_pass': True, 'agrees': False, 'corrections': 0, 'corrections_grounded': True}
  - {'case': 'A2-off-topic', 'overall': 0.7, 'task_completed': False, 'expected_pass': False, 'agrees': True, 'corrections': 0, 'corrections_grounded': True}

## Live Whisper (faster-whisper) WER
- model small (cpu): 10 clips, mean WER None, mean CER None, real-time factor None, errors 10

## Failures

- **answer_leak** reading:tydi_ar_381a757f90: expected 'hidden', got 'visible' الولايات المتحدة والغوسبل
- **answer_leak** reading:tydi_ar_39fabcef59: expected 'hidden', got 'visible' أداة أنبوب الأشعة المهبطية المسلية
- **answer_leak** reading:tydi_ar_78e0a7ba04: expected 'hidden', got 'visible' 19 سبتمبر 1926
- **answer_leak** reading:tydi_ar_8de7261974: expected 'hidden', got 'visible' مارتن كوبر
- **answer_leak** reading:tydi_ar_900e1f392b: expected 'hidden', got 'visible' يونيو 2003
- **answer_leak** reading:tydi_ar_9511ffae6d: expected 'hidden', got 'visible' لشبونة
- **answer_leak** reading:tydi_ar_b2465c150c: expected 'hidden', got 'visible' الشيخ مبارك بن صباح الصباح
- **answer_leak** reading:tydi_ar_b5d3481c6a: expected 'hidden', got 'visible' دان كاستلانيتا
- **answer_leak** reading:tydi_ar_dc80bda918: expected 'hidden', got 'visible' 751 ميلادية
- **answer_leak** reading:tydi_ar_f0d7f4e75d: expected 'hidden', got 'visible' 36962 كيلو متراً مربعاً
- **answer_leak** reading:tydi_ar_fe7e7728ec: expected 'hidden', got 'visible' رجب طيب أردوغان
- **answer_leak** reading:tydi_ar_0409d48d5c: expected 'hidden', got 'visible' 18 فيفري
- **answer_leak** reading:tydi_ar_10d4e1a7ea: expected 'hidden', got 'visible' اللغة اللاتينية
- **answer_leak** reading:tydi_ar_4f3af22fea: expected 'hidden', got 'visible' كردية
- **answer_leak** reading:tydi_ar_598773477b: expected 'hidden', got 'visible' 15 مارس 1973
- **answer_leak** reading:tydi_ar_5c8859a4d9: expected 'hidden', got 'visible' 10 ملايين شخص
- **answer_leak** reading:tydi_ar_80814906d8: expected 'hidden', got 'visible' سوفتلي
- **answer_leak** reading:tydi_ar_8d814e57bf: expected 'hidden', got 'visible' ريف دمشق
- **answer_leak** reading:tydi_ar_9a08221994: expected 'hidden', got 'visible' 19 مايو 1973
- **answer_leak** reading:tydi_ar_a7d58649f1: expected 'hidden', got 'visible' 31 ديسمبر 1946
- **answer_leak** reading:tydi_ar_c2a60b9f5b: expected 'hidden', got 'visible' حسن البنا
- **answer_leak** reading:tydi_ar_eb4f7fa82e: expected 'hidden', got 'visible' نيكوس كازانتزاكيس
- **answer_leak** reading:tydi_ar_eded808ae1: expected 'hidden', got 'visible' يستخدم كإمتحان لوظائف الجهاز العصبي
- **answer_leak** reading:tydi_ar_16d58d79ef: expected 'hidden', got 'visible' حليمة خاتون
- **answer_leak** reading:tydi_ar_1fafc6ef66: expected 'hidden', got 'visible' الولايات المتحدة
- **answer_leak** reading:tydi_ar_368b2b308c: expected 'hidden', got 'visible' 22 تشرين الثاني 2005
- **answer_leak** reading:tydi_ar_59a4c40f3c: expected 'hidden', got 'visible' 2 أغسطس 1990
- **answer_leak** reading:tydi_ar_5ccaa00db1: expected 'hidden', got 'visible' الأسقف
- **answer_leak** reading:tydi_ar_c711b8d0bb: expected 'hidden', got 'visible' اليورانيوم
- **answer_leak** reading:tydi_ar_da1648c6d9: expected 'hidden', got 'visible' امتداد لمفهوم الجسيم المضاد للمادة
- **answer_leak** reading:tydi_ar_e55d93b450: expected 'hidden', got 'visible' كهرومغناطيسية
- **answer_leak** reading:tydi_ar_f6fa9cbf1d: expected 'hidden', got 'visible' أربع عشرة
- **answer_leak** reading:tydi_ar_fec7e177dc: expected 'hidden', got 'visible' ناصر الدين حدة
- **answer_leak** vocabulary:kk_1ba745166b#ar_to_en: expected 'hidden', got 'visible' sentence
- **answer_leak** vocabulary:kk_2c2cfd523a#ar_to_en: expected 'hidden', got 'visible' activity
- **answer_leak** vocabulary:kk_a62caa1e09#ar_to_en: expected 'hidden', got 'visible' what?
- **answer_leak** vocabulary:kk_d29a8d2ffe#ar_to_en: expected 'hidden', got 'visible' which
- **answer_leak** vocabulary:kk_56486b8e99#ar_to_en: expected 'hidden', got 'visible' level
- **answer_leak** vocabulary:kk_a794f5a807#ar_to_en: expected 'hidden', got 'visible' meaning
- **answer_leak** vocabulary:kk_1098746b79#ar_to_en: expected 'hidden', got 'visible' after
- **live_llm** A1: expected True, got False You wrote three grammatically flawless Arabic sentences with excellent spelling and punctuation! However, please pay clo
- **live_llm** B1: expected True, got False You wrote a remarkably well-constructed sentence with advanced grammar and correct spelling! However, your text gives ad
