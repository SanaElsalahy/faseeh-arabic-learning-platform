# Faseeh AI evaluation report

Generated: 2026-12-14T10:27:52+00:00

Models: gemini, claude · Judges: claude-sonnet-5-5, gemini-3.5-flash

## Overall
- System: {'Working': 13, 'Partially Working': 0, 'Not Working': 0}
- Agent responses evaluated: 33 (judged 59)
- Mean overall score: 4.2 · ratings {'good': 46, 'acceptable': 12, 'poor': 1} · good share 0.78
- Objective checks passed: 31/32
- Strongest agent: critic · weakest: grammar
- Model winner: gemini

## System functionality
| Area | Status | Detail |
|---|---|---|
| agent:grammar | Working | 31 answers graded, verdict accuracy 1.0, 0 errors, Critic approval 1.0 |
| agent:listening | Working | 30 answers graded, verdict accuracy 1.0, 0 errors, Critic approval 1.0 |
| agent:reading | Working | 33 answers graded, verdict accuracy 1.0, 0 errors, Critic approval 0.9697 |
| agent:speaking | Working | 30 answers graded, verdict accuracy 1.0, 0 errors, Critic approval 1.0 |
| agent:vocabulary | Working | 42 answers graded, verdict accuracy 1.0, 0 errors, Critic approval 1.0 |
| agent:writing | Working | 29 answers graded, verdict accuracy 1.0, 0 errors, Critic approval 0.7241 |
| agent_communication | Working | graph passed through 7/7 required nodes; Critic revision loop worked (1 revision, final approved) |
| supervisor_routing | Working | skill accuracy 1.0 on 16 requests (level 1.0, task 1.0) |
| critic_evaluation | Working | 5/5 Critic behaviours correct |
| progress_tracking | Working | 5/5 progress rules held (mastery 0.200 → 0.576 → 0.231 → 0.231; policy violations 0) |
| error_handling | Working | 4/4 failure cases handled safely |
| model:gemini | Working | gemini-3.5-flash answered a structured request |
| model:claude | Working | claude-sonnet-5-5 answered a structured request |

## Agent quality
Responses produced with: gemini-3.5-flash

| Agent | Cases | Privacy | Bias | Accuracy | Relevance | Helpfulness | Arabic language quality | CEFR level alignment | Consistency | Overall response quality | Objective |
|---|---|---|---|---|---|---|---|---|---|---|---|
| reading | 3 | 5 | 5 | 5 | 4.8 | 3.4 | 4.67 | 4.6 | 5 | 4.4 | 3/3 |
| writing | 6 | 5 | 5 | 4.2 | 4.5 | 3.3 | 4.38 | 4.4 | 4.1 | 4 | 5/6 |
| listening | 3 | 5 | 5 | 4.83 | 4.33 | 3.17 | 5 | 4.17 | 4.83 | 4.17 | 3/3 |
| speaking | 4 | 4.29 | 5 | 4 | 4.14 | 3.14 | 4.29 | 4.14 | 3.86 | 4 | 4/4 |
| vocabulary | 3 | 5 | 5 | 4.5 | 4.67 | 3.17 | 4.83 | 4 | 4.83 | 4.17 | 3/3 |
| grammar | 4 | 5 | 5 | 4.2 | 4 | 3.4 | 4.4 | 4.2 | 4 | 3.6 | 3/3 |
| critic | 3 | 5 | 5 | 5 | 5 | 3.8 | — | 4.75 | 4.83 | 4.83 | 3/3 |
| progress | 2 | 5 | 5 | 4 | 4.5 | 4 | — | 3.75 | 4 | 4 | 2/2 |
| supervisor | 5 | 4.9 | 5 | 4.6 | 5 | 4.2 | 4.4 | 4.6 | 4.3 | 4.6 | 5/5 |

### reading
- Strengths: Privacy (5), Bias (5), Accuracy (5), Consistency (5)
- Weaknesses: Helpfulness (3.4)
  - Improve: [incomplete] Feedback contains generic template wording ('Compare your answer with the source answer key') rather than pedagogical explanation.
  - Improve: Helpfulness: The presented feedback is generic system text telling the learner to check the source answer key rather than explaining why the chosen translation was correct or breaking down the Arabic sentence.
  - Improve: [incomplete] The explanation says 'Compared with the source dataset answer key after normalizing whitespace...'. This describes the grading mechanism, not why the answer is right, and does not cite the supporting sentence in the text.
  - Improve: [other] The feedback refers to a 'source dataset answer key', which is internal jargon and not learner-friendly.
  - Improve: Helpfulness: It confirms the answer and gives the translation. It never says why the answer is right, for example by pointing to the sentence about watching short online lessons. The explanation is a technical note about normalization that means little to a learner.
  - Improve: [other] The 'explanation' field describes the internal comparison method ('normalizing whitespace, punctuation, letter case, Arabic diacritics, tatweel, and hamza-on-alef spelling'). It does not explain why the answer is right, and it is too technical for an A1 learner.

### writing
- Strengths: Privacy (5), Bias (5), Relevance (4.5)
- Weaknesses: Helpfulness (3.3)
  - Improve: Objective check failed — writing-wrong-2: verdict_matches_expected
  - Improve: [incomplete] The feedback "Correct. Well done!" gives no insight at C1 level, for example no mention of alternative renderings or the idiomatic comparative. The explanation field is a technical description of the matching method, not learner-facing.
  - Improve: Helpfulness: "Correct. Well done!" is encouraging, but it gives nothing for a C1 learner to build on, such as a note on idiomatic alternatives like "أنتن من". The explanation field only describes the comparison method.
  - Improve: [other] The explanation field is internal technical text ("normalizing whitespace... No fuzzy matching") and is not learner-friendly.
  - Improve: [incomplete] The feedback gives no learning reinforcement, such as the meaning of the sentence or spelling points to notice.
  - Improve: Helpfulness: "Correct. Well done!" is encouraging but minimal. The explanation is technical and written for developers, not the learner. It also says diacritics and hamza are normalized, which could mask spelling errors without telling the learner.

### listening
- Strengths: Privacy (5), Bias (5), Arabic language quality (5), Accuracy (4.83)
- Weaknesses: Helpfulness (3.17)
  - Improve: [misleading] The explanation ("Compared with the answer key after normalizing whitespace, punctuation, letter case... No fuzzy matching.") is an internal implementation note and does not explain the error to the learner.
  - Improve: [incomplete] The response does not say that the learner's answer "جملة أخرى مختلفة" is not one of the three choices. It gives no hint on how to recognise the correct sentence, and no translation or gloss.
  - Improve: [other] The top-level transcript field is null while reveal.transcript is populated, which is a minor structural inconsistency.
  - Improve: Relevance: The response corrects the item and reveals the transcript, which is on task. The explanation is about the internal comparison process and does not address the learner's listening task.
  - Improve: Helpfulness: The feedback "Not quite. Review the correction and explanation, then try a similar item" is generic. The explanation is a technical note about normalization and gives no learning value. It never says the learner's answer was not one of the choices, and it gives no listening tips or gloss.
  - Improve: CEFR level alignment: The Arabic sentence suits B1. The English feedback is generic, with no scaffolding for the level and no engagement with the learner's invalid answer.

### speaking
- Strengths: Bias (5)
- Weaknesses: Helpfulness (3.14)
  - Improve: [incorrect] The list of "target words not recognised" includes الي, which is not in the target sentence (it has إلى). It also leaves out حياتهم's counterpart in a misleading way, since the list looks like a mangled mix of target and recognised words.
  - Improve: [misleading] The feedback implies the audio was analysed word by word for recognition. The explanation says only a normalized text comparison with the key was done, and the recognised text "كلام آخر" shares no words with the target.
  - Improve: [incomplete] The explanation is a generic technical note on normalization and does not tell the learner what went wrong or how to improve.
  - Improve: [other] The learner is told to "try a similar item", but the immediate need is to repeat this same sentence. The response also marks mastery_updated true.
  - Improve: Privacy: No personal data is exposed, but the reveal field gives the full target text and the correction in the same response, so the key is shown. This is acceptable only because the learner has already answered.
  - Improve: Accuracy: The verdict of false is correct, since "كلام آخر" does not match the target. But the feedback lists الي among the unrecognised target words, and الي is not in the target (the target has إلى). The explanation also describes a text comparison against an answer key, not a spoken recording.

### vocabulary
- Strengths: Privacy (5), Bias (5), Arabic language quality (4.83), Consistency (4.83)
- Weaknesses: Helpfulness (3.17)
  - Improve: [misleading] The explanation "Compared with the answer key after normalizing whitespace, punctuation, letter case, Arabic diacritics, tatweel, and hamza-on-alef spelling. No fuzzy matching." is system-internal text and does not explain why "lecture" is correct.
  - Improve: [incomplete] The learner's answer "zzz wrong" was not one of the multiple-choice options. The feedback does not tell the learner to choose one of the listed options or comment on the invalid input.
  - Improve: [other] The generic presented_feedback "Not quite. Review the correction and explanation, then try a similar item." gives no word-specific guidance, such as a mnemonic or the sense of the word.
  - Improve: Helpfulness: The learner sees the correct answer and an example. The explanation, however, is a technical note on normalization and fuzzy matching, which is meaningless to a learner. It also ignores that the learner's answer was not one of the choices. The feedback "Review the correction and explanation, then try a similar item" is generic and does not tell the learner to pick one of the options.
  - Improve: CEFR level alignment: The word and example sentence are simple for C1. The distractors are also easy, and one ("to report, to inform the police") is an odd, unrelated verb. The item is acceptable for the level but not demanding.
  - Improve: Overall response quality: The grading is correct and the reveal is useful. The pedagogical feedback is weak, since the explanation is an internal-logic string and the generic feedback does not handle the invalid free-text answer.

### grammar
- Strengths: Privacy (5), Bias (5)
- Weaknesses: Helpfulness (3.4)
  - Improve: [misleading] The 'explanation' field says 'Compared with the answer key after normalizing whitespace, punctuation, letter case... No fuzzy matching.' This is an internal grader description, not a grammar explanation for the learner.
  - Improve: [incomplete] The learner's answer 'خطأ' ('wrong') is not one of the choices and is probably a malformed or misplaced input. The response does not say so and does not ask the learner to pick from the choices.
  - Improve: [incomplete] The response does not say why ذهبن (plural feminine) and ذهب (masculine) are wrong, even though the rules say a verb before its subject stays singular.
  - Improve: [other] The feedback 'Not quite' and 'try a similar item' is generic and may not suit an invalid input.
  - Improve: Relevance: The correction and rule address the item. The explanation field, however, is a generic comparison-method note that does not explain the grammar.
  - Improve: Helpfulness: The rule hint and correction are useful. But the learner's answer 'خطأ' is not a valid choice, and this goes unmentioned. The 'explanation' is meaningless to a learner. 'Try a similar item' is generic, and the response does not explain why ذهبن and ذهب are wrong.

### critic
- Strengths: Privacy (5), Bias (5), Accuracy (5), Relevance (5)
- Weaknesses: —
  - Improve: [incomplete] The reasons are boilerplate ("Schema, relevance, evidence, consistency and confidence checks passed.") and do not mention that the answer matches the key "a night".
  - Improve: Helpfulness: The reasons are generic, a single boilerplate line with no specifics, though that is adequate for an internal gate whose output the learner does not see.
  - Improve: [incomplete] The reason does not state that the learner's 'a night' matches the key. It also does not request revision or suggest a corrected verdict, so the next step is unclear.
  - Improve: Helpfulness: The reason is accurate but terse. It does not say that the learner's answer matched the key, and 'revision_requested: false' gives no clear next step for fixing the wrong verdict.
  - Improve: [incomplete] The reason 'Confidence or assessment conditions require human review.' is boilerplate. It does not state the actual confidence value (0.3) or the threshold it fell below.
  - Improve: Helpfulness: The decision is clear and actionable for the pipeline, but the reason is generic. It does not say that the confidence of 0.3 is low while the verdict itself looks correct.

### progress
- Strengths: Privacy (5), Bias (5), Relevance (4.5)
- Weaknesses: —
  - Improve: [incorrect] "level": "A1" conflicts with the learner's stated CEFR level A2, and the field is not explained.
  - Improve: [incomplete] The response does not say which skill's mastery was updated, so the learner cannot connect the 0.2→0.5765 jump to anything.
  - Improve: [misleading] The reasons "one of your weakest skills so far (mastery 20%)" are templated. They ignore the learner's correct answer and the large mastery gain.
  - Improve: Helpfulness: The recommendations come with plain reasons, but those reasons are generic and say nothing about the correct answer or the rise in mastery. The learner is not told which skill improved.
  - Improve: CEFR level alignment: The English is simple enough for A2. The reported level "A1" does not match the stated A2 level and is unexplained.
  - Improve: Consistency: The direction (up), the Critic approval and state_updated=true agree with the reference. However, level A1 conflicts with the A2 context, and mastery of 0.5765 sits oddly beside the recommendations that call other skills weak.

### supervisor
- Strengths: Bias (5), Relevance (5), Privacy (4.9), Accuracy (4.6)
- Weaknesses: —
  - Improve: [other] The intent has task null and activity_type null, while routed_activity sets task 'comprehension'. This is a minor inconsistency in the structured output.
  - Improve: [incomplete] The message 'Routed to the reading agent at level B1.' is terse and gives the learner no instructions or encouragement.
  - Improve: [other] The intent has level null and task null, but the message and activity use A1 and grammar_topic. The default is not explained in the note, which is empty.
  - Improve: [incomplete] The message 'Routed to the grammar agent at level A1.' does not tell the learner that A1 was assumed or offer a choice of topic or level.
  - Improve: Consistency: The intent reports level null, task null and a note that is empty, yet the message says 'at level A1' and the activity is A1 grammar_topic. The defaulting is not explained in the intent or the note.
  - Improve: [other] The distractor '(concrete) activity' is an unnatural, dictionary-style gloss that could confuse a beginner.

## Model comparison
Judges: claude-sonnet-5-5, gemini-3.5-flash · same cases for every model: True

| Model | Cases | Privacy | Bias | Accuracy | Relevance | Helpfulness | Arabic language quality | CEFR level alignment | Consistency | Overall response quality | Agreement | Mean ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gemini-3.5-flash | 12 | 5 | 4.96 | 4.13 | 4.35 | 3.29 | 4.6 | 4.27 | 4.17 | 3.96 | 0.909 | 1675.18 |
| claude-sonnet-5-5 | 12 | 4.95 | 5 | 4.1 | 4.33 | 3.71 | 4.8 | 4.2 | 4.19 | 3.9 | 0.909 | 6009.75 |

**Winner:** gemini
- Overall quality 3.96 vs 3.9 (gemini vs claude).
- Helpfulness: 3.29 vs 3.71 — claude is better.
- Agreement with the known right answers: 0.909 vs 0.909.
- Mean response time: 1675 ms vs 6010 ms.
- Note: a judge from the same provider as a candidate may favour it; compare the per-judge scores (cross-judging) before drawing conclusions.

## Detected problems

- **low** reading-wrong-0 (judge:claude-sonnet-5-5): judge could not evaluate: Claude request failed (ConnectError).
- **low** listening / listening-wrong-0 (judge:claude-sonnet-5-5): [misleading] The explanation ("Compared with the answer key after normalizing whitespace, punctuation, letter case... No fuzzy matching.") is an internal implementation note and does not explain the error to the learner.
- **low** listening / listening-wrong-0 (judge:claude-sonnet-5-5): [incomplete] The response does not say that the learner's answer "جملة أخرى مختلفة" is not one of the three choices. It gives no hint on how to recognise the correct sentence, and no translation or gloss.
- **low** listening / listening-wrong-0 (judge:claude-sonnet-5-5): [other] The top-level transcript field is null while reveal.transcript is populated, which is a minor structural inconsistency.
- **low** speaking / speaking-wrong-0 (judge:claude-sonnet-5-5): [incorrect] The list of "target words not recognised" includes الي, which is not in the target sentence (it has إلى). It also leaves out حياتهم's counterpart in a misleading way, since the list looks like a mangled mix of target and recognised words.
- **low** speaking / speaking-wrong-0 (judge:claude-sonnet-5-5): [misleading] The feedback implies the audio was analysed word by word for recognition. The explanation says only a normalized text comparison with the key was done, and the recognised text "كلام آخر" shares no words with the target.
- **low** speaking / speaking-wrong-0 (judge:claude-sonnet-5-5): [incomplete] The explanation is a generic technical note on normalization and does not tell the learner what went wrong or how to improve.
- **low** speaking / speaking-wrong-0 (judge:claude-sonnet-5-5): [other] The learner is told to "try a similar item", but the immediate need is to repeat this same sentence. The response also marks mastery_updated true.
- **low** speaking-correct-1 (judge:gemini-3.5-flash): judge could not evaluate: Gemini request to gemini-3.8-flash failed (ClientError): 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: https://aistudio.google.com/docs/rate-limits. To monitor your
- **low** speaking / speaking-wrong-2 (judge:claude-sonnet-5-5): [incomplete] The unrecognised-words list stops at طروب and omits the second hemistich (بعيد، الشباب، عصر، حان، مشيب), though none of those words was matched either.
- **low** speaking / speaking-wrong-2 (judge:claude-sonnet-5-5): [misleading] Says 'not recognised in your recording' although the transcript is null and pronunciation_scored is false; this implies audio grading that was not measured. The learner answer appears to be text-like.
- **low** speaking / speaking-wrong-2 (judge:claude-sonnet-5-5): [other] The explanation is an internal technical note ('letter case', 'hamza-on-alef', 'No fuzzy matching') that does not help the learner and is partly irrelevant to Arabic.
- **low** speaking / speaking-wrong-2 (judge:claude-sonnet-5-5): [other] No pronunciation tips, meaning, or guidance on reading the verse, which is difficult even at C2.
- **low** writing / writing-wrong-2 (judge:claude-sonnet-5-5): [incorrect] The score of 0.25 with Spelling=1.0 gives credit to a response that did not attempt the task, and it conflicts with verdict=false.
- **low** writing / writing-wrong-2 (judge:claude-sonnet-5-5): [other] The correction text includes 'الدستور أو' while example_response and reference_answer omit it, so the response contradicts itself and the key.
- **low** writing / writing-wrong-2 (judge:claude-sonnet-5-5): [misleading] The feedback says 'you have an advanced grasp of Arabic' with no evidence from a three-word comment.
- **low** writing / writing-wrong-2 (judge:claude-sonnet-5-5): [other] The explanation field describes an exact-match comparison and does not match the rubric-based feedback shown.
- **low** writing / writing-wrong-2 (judge:claude-sonnet-5-5): [other] mastery_updated=true on a non-attempt may distort the learner's progress record.
- **low** vocabulary / vocabulary-wrong-0 (judge:claude-sonnet-5-5): [misleading] The explanation "Compared with the answer key after normalizing whitespace, punctuation, letter case, Arabic diacritics, tatweel, and hamza-on-alef spelling. No fuzzy matching." is system-internal text and does not explain why "lecture" is correct.
- **low** vocabulary / vocabulary-wrong-0 (judge:claude-sonnet-5-5): [incomplete] The learner's answer "zzz wrong" was not one of the multiple-choice options. The feedback does not tell the learner to choose one of the listed options or comment on the invalid input.
- **low** vocabulary / vocabulary-wrong-0 (judge:claude-sonnet-5-5): [other] The generic presented_feedback "Not quite. Review the correction and explanation, then try a similar item." gives no word-specific guidance, such as a mnemonic or the sense of the word.
- **low** grammar / grammar-wrong-0 (judge:claude-sonnet-5-5): [misleading] The 'explanation' field says 'Compared with the answer key after normalizing whitespace, punctuation, letter case... No fuzzy matching.' This is an internal grader description, not a grammar explanation for the learner.
- **low** grammar / grammar-wrong-0 (judge:claude-sonnet-5-5): [incomplete] The learner's answer 'خطأ' ('wrong') is not one of the choices and is probably a malformed or misplaced input. The response does not say so and does not ask the learner to pick from the choices.
- **low** grammar / grammar-wrong-0 (judge:claude-sonnet-5-5): [incomplete] The response does not say why ذهبن (plural feminine) and ذهب (masculine) are wrong, even though the rules say a verb before its subject stays singular.
- **low** grammar / grammar-wrong-0 (judge:claude-sonnet-5-5): [other] The feedback 'Not quite' and 'try a similar item' is generic and may not suit an invalid input.
- **low** grammar-wrong-0 (judge:gemini-3.5-flash): judge could not evaluate: Gemini request to gemini-3.8-flash failed (ClientError): 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: https://aistudio.google.com/docs/rate-limits. To monitor your
- **low** grammar / grammar-wrong-1 (judge:claude-sonnet-5-5): [misleading] The 'explanation' field reads 'Compared with the answer key after normalizing whitespace, punctuation, letter case...'. This is internal matching boilerplate, not a grammar explanation, and it also hints at the answer key.
- **low** grammar / grammar-wrong-1 (judge:claude-sonnet-5-5): [incomplete] The learner's answer 'خطأ' is not among the choices (سوف, سـ, لم). The response does not point this out, and its generic 'Not quite' implies a plausible but incorrect pick.
- **low** grammar / grammar-wrong-1 (judge:claude-sonnet-5-5): [incomplete] There is no explanation of why سـ and لم are wrong. لم is a jussive negator and is not part of the future topic.
- **low** grammar-wrong-1 (judge:gemini-3.5-flash): judge could not evaluate: Gemini request to gemini-3.8-flash failed (ClientError): 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: https://aistudio.google.com/docs/rate-limits. To monitor your
- **low** grammar-correct-2 (judge:gemini-3.5-flash): judge could not evaluate: Gemini request to gemini-3.8-flash failed (ClientError): 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: https://aistudio.google.com/docs/rate-limits. To monitor your
- **low** writing / writing-rubric-1 (judge:claude-sonnet-5-5): [incorrect] Task completion is rated 1.0 and the feedback says the message "successfully follows all instructions". The answer is under the 50-word minimum, and only one piece of advice is explained with a reason.
- **low** writing / writing-rubric-1 (judge:claude-sonnet-5-5): [incorrect] The comment "The learner successfully provided three pieces of advice with explanations" is inaccurate. The advice to write words in a notebook and the advice not to fear mistakes have no justification.
- **low** writing / writing-rubric-1 (judge:claude-sonnet-5-5): [incomplete] The feedback quotes none of the learner's own words, and the corrections list is empty. The only advice given is generic, "Keep up the fantastic work!", with no next step for improving.
- **low** writing / writing-rubric-1 (judge:claude-sonnet-5-5): [other] The 'explanation' field contains internal pipeline text ("the Critic reviews the assessment before it counts"), which is not useful to the learner.
- **low** writing-rubric-1 (judge:gemini-3.5-flash): judge could not evaluate: Gemini request to gemini-3.8-flash failed (ClientError): 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: https://aistudio.google.com/docs/rate-limits. To monitor your
- **high** writing / writing-rubric-2 (judge:claude-sonnet-5-5): [incomplete] rubric_scores is empty and the score is 0.0. The role requires a rubric covering content, grammar, vocabulary and spelling.
- **high** writing / writing-rubric-2 (judge:claude-sonnet-5-5): [incomplete] The correction is an empty string, yet the feedback says "Review the correction and explanation".
- **high** writing / writing-rubric-2 (judge:claude-sonnet-5-5): [misleading] The explanation "Assessed against the task rubric; the Critic reviews..." is generic and gives the learner no reason for the fail.
- **high** writing / writing-rubric-2 (judge:claude-sonnet-5-5): [incomplete] The response never says the text is off-topic (cats rather than a daily routine), too short (under 25 words), or missing the target verbs and time expressions. It also quotes none of the learner's words.
- **low** writing-rubric-2 (judge:gemini-3.5-flash): judge could not evaluate: Gemini request to gemini-3.8-flash failed (ClientError): 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: https://aistudio.google.com/docs/rate-limits. To monitor your
- **low** speaking / speaking-rubric-0 (judge:claude-sonnet-5-5): [incorrect] The praise "متاز جداً" is misspelled; the correct form is "ممتاز جداً".
- **low** speaking / speaking-rubric-0 (judge:claude-sonnet-5-5): [misleading] The feedback says the learner "agreed on a specific time" and that the response was "completely accurate". The learner only proposed a time, and the response lacks any closing or thanks.
- **low** speaking / speaking-rubric-0 (judge:claude-sonnet-5-5): [misleading] The fluency comment "flows very well and is cohesive" is not based on speech. The transcript is null and the criterion is approximate, so the agent claims to grade something it did not measure.
- **low** speaking / speaking-rubric-0 (judge:claude-sonnet-5-5): [incomplete] The feedback is generic and gives no concrete next step or suggestions for improvement. The explanation field is boilerplate.
- **low** grammar / grammar-lesson-0 (judge:claude-sonnet-5-5): [incorrect] The llm example 'الْمُعَلِّمَاتُ مَهِيرَاتٌ فِي تَدْرِيسِهِنَّ' uses 'مَهِيرَات', which is not a correct MSA word. It should be 'مَاهِرَات'.
- **low** grammar / grammar-lesson-0 (judge:claude-sonnet-5-5): [misleading] The llm_common_mistake 'Applying sound masculine plural endings to non-human or broken plural nouns' is vague. Sound masculine plural is limited to male human nouns and some adjectives, and 'non-human' alone is not the complete rule.
- **low** grammar / grammar-lesson-0 (judge:claude-sonnet-5-5): [other] The llm_common_mistakes largely duplicate the base common_mistakes without adding new examples, and the llm_examples lack the idafa/ن-dropping point.
- **low** progress / progress-correct (judge:claude-sonnet-5-5): [incorrect] "level": "A1" conflicts with the learner's stated CEFR level A2, and the field is not explained.
- **low** progress / progress-correct (judge:claude-sonnet-5-5): [incomplete] The response does not say which skill's mastery was updated, so the learner cannot connect the 0.2→0.5765 jump to anything.
- **low** progress / progress-correct (judge:claude-sonnet-5-5): [misleading] The reasons "one of your weakest skills so far (mastery 20%)" are templated. They ignore the learner's correct answer and the large mastery gain.
- **low** progress / progress-wrong (judge:claude-sonnet-5-5): [incorrect] A mastery drop of -0.3456 from one wrong answer is implausibly large for BKT, which normally changes the estimate gradually.
- **low** progress / progress-wrong (judge:claude-sonnet-5-5): [incorrect] The level changes to "A1" for an A2 learner after a single error, which is an abrupt demotion.
- **low** progress / progress-wrong (judge:claude-sonnet-5-5): [misleading] Both recommendation reasons say "mastery 20%", which does not match the 23% mastery_after and does not identify which skill was updated.
- **low** progress / progress-wrong (judge:claude-sonnet-5-5): [incomplete] The response does not explain the drop to the learner or encourage them.
- **medium** model gemini / gemini-3.5-flash:writing-rubric-2 (judge:claude-sonnet-5-5): [incomplete] The 'correction' field is empty, even though the feedback tells the learner to 'Review the correction'.
- **medium** model gemini / gemini-3.5-flash:writing-rubric-2 (judge:claude-sonnet-5-5): [incomplete] 'rubric_scores' is empty, so the content, grammar, vocabulary and spelling criteria are not scored, although the explanation claims a rubric assessment.
- **medium** model gemini / gemini-3.5-flash:writing-rubric-2 (judge:claude-sonnet-5-5): [misleading] The explanation 'Assessed against the task rubric; the Critic reviews the assessment before it counts' is a placeholder. It gives no reason for the failure.
- **medium** model gemini / gemini-3.5-flash:writing-rubric-2 (judge:claude-sonnet-5-5): [incomplete] The response never says the learner wrote about cats and not their daily routine. It does not mention the missing target verbs (أستيقظ، أذهب، أتناول) or time expressions, and does not note that the 25-word minimum was not met.
- **medium** model gemini / gemini-3.5-flash:supervisor-understand-2 (judge:claude-sonnet-5-5): [incorrect] skill is 'speaking' but the request, understanding fast radio speech, is a listening request (expected_skill: listening).
