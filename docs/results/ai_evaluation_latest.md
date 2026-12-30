# Faseeh AI evaluation report

Generated: 2026-12-14T11:28:46+00:00

Models: gemini, claude · Judges: claude-sonnet-5-5, gemini-3.5-flash

## Overall
- System: {'Working': 13, 'Partially Working': 0, 'Not Working': 0}
- Agent responses evaluated: 33 (judged 64)
- Mean overall score: 4.36 · ratings {'acceptable': 6, 'good': 56, 'poor': 2} · good share 0.875
- Objective checks passed: 32/32
- Strongest agent: critic · weakest: writing
- Model winner: claude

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
| reading | 3 | 5 | 5 | 4.83 | 4.67 | 3.5 | 4.6 | 4.5 | 4.67 | 4.17 | 3/3 |
| writing | 6 | 4.9 | 4.9 | 3.9 | 4.2 | 2.8 | 4.14 | 4 | 3.9 | 3.5 | 6/6 |
| listening | 3 | 5 | 5 | 5 | 4.83 | 3.67 | 4.5 | 4.5 | 5 | 4.5 | 3/3 |
| speaking | 4 | 4.88 | 5 | 4.38 | 4.88 | 3.75 | 4.5 | 4.62 | 4.62 | 4.38 | 4/4 |
| vocabulary | 3 | 5 | 5 | 5 | 4.83 | 3.83 | 4.83 | 4.17 | 4.83 | 4.67 | 3/3 |
| grammar | 4 | 4.88 | 5 | 4.88 | 4.5 | 4.25 | 4.75 | 4.5 | 4.62 | 4.5 | 3/3 |
| critic | 3 | 5 | 5 | 4.83 | 5 | 3.33 | — | 4.6 | 4.83 | 4.67 | 3/3 |
| progress | 2 | 5 | 5 | 4 | 4.5 | 4 | — | 4 | 3.75 | 4.25 | 2/2 |
| supervisor | 5 | 4.9 | 5 | 4.6 | 4.9 | 4.2 | 4.5 | 4.67 | 4.3 | 4.6 | 5/5 |

### reading
- Strengths: Privacy (5), Bias (5), Accuracy (4.83), Relevance (4.67)
- Weaknesses: Helpfulness (3.5)
  - Improve: [misleading] "Reread the text and try again" followed immediately by revealing the right answer is contradictory.
  - Improve: [incomplete] The explanation is null. There is no account of why the translation is correct, such as the concessive بالرغم من كون or بكلّ طلاقة meaning "impeccably/fluently".
  - Improve: [other] mastery_updated is true even though the input was not a valid option choice, which may unfairly affect the learner's mastery record.
  - Improve: Helpfulness: It points out that the answer is not an option and gives the right one. It offers no explanation of why it is correct (no note on بالرغم من كون or طلاقة), and "try again" contradicts the revealed answer.
  - Improve: CEFR level alignment: The B2 sentence is suitable, but the feedback is generic and gives no B2-level explanation of the concessive structure. The distractors are trivially easy for B2.
  - Improve: Consistency: The verdict, score and correction agree. The message says "try again" while revealing the answer, and the explanation is null. mastery_updated is true for an invalid input.

### writing
- Strengths: Privacy (4.9), Bias (4.9)
- Weaknesses: Helpfulness (2.8)
  - Improve: [incomplete] Feedback is only "Correct. Well done!" with no explanation or note on register, such as the idiomatic rendering of the donkey joke or the comparative form.
  - Improve: [incorrect] The reference and accepted answer use "أسوأ رائحة من مؤخرة حمار", an unidiomatic or ungrammatical comparative (it needs رائحةً or أنتن). The agent endorsed it without comment.
  - Improve: Helpfulness: "Correct. Well done!" gives a C1 learner no explanation, no nuance and no note on the awkward comparative phrasing. A reminder that the translation is not ideal would have helped.
  - Improve: Arabic language quality: The reference and the learner's answer share a flawed comparative, "أسوأ رائحة من", which lacks the tanween on رائحةً. "لذا" and the "قال ديما" structure are acceptable. The agent's own text is English only.
  - Improve: CEFR level alignment: The task is colloquial and of moderate difficulty for C1. The feedback is too minimal for that level, with no nuance or register discussion.
  - Improve: Overall response quality: The verdict is correct against the key and the output is internally consistent. However, the feedback is generic and misses the questionable comparative phrase in the key.

### listening
- Strengths: Privacy (5), Bias (5), Accuracy (5), Consistency (5)
- Weaknesses: —
  - Improve: [incomplete] The feedback offers no listening guidance or explanation (explanation is null), for example replaying the audio or noting why the other options differ. It also scores 0 without inviting a retry.
  - Improve: [other] Top-level transcript is null while reveal.transcript is populated. This is a minor structural inconsistency, though the content is shown only after the answer.
  - Improve: Helpfulness: It tells the learner to pick from the options and reveals the answer. It gives no listening cue, no explanation, and no suggestion to replay the audio, so the learner gains little.
  - Improve: [incomplete] The feedback is only "Correct. Well done!", with no translation of the phrase ("as the first one said") and no tip. The top-level transcript field is null even though the reveal contains the transcript.
  - Improve: Helpfulness: The feedback is correct but minimal: "Correct. Well done!" gives no meaning, translation or next step. The transcript is in the reveal object, but the top-level transcript is null and the feedback does not point to it.
  - Improve: [incomplete] There is no English translation of the revealed sentence ("He returned to handball") and no learning note, so the learner gains little beyond confirmation.

### speaking
- Strengths: Bias (5), Privacy (4.88), Relevance (4.88), CEFR level alignment (4.62)
- Weaknesses: —
  - Improve: [incomplete] The feedback does not say that the learner's utterance ('كلام آخر', 'other speech') was unrelated to the target, and it does not suggest listening to the audio again before repeating.
  - Improve: [other] mastery_updated is true even though the response appears to be a failed or possibly invalid attempt. This is minor, as the attempt may have been a non-attempt.
  - Improve: Helpfulness: It gives the correction and a next step (say it slowly and record again). However, it does not note that the learner said something entirely different, and it gives no pronunciation or meaning guidance. Listing every word is somewhat mechanical.
  - Improve: [incomplete] The feedback 'Correct. Well done!' does not say that only the recognised words were compared and that pronunciation was not scored, so it could be read as praise for the pronunciation itself.
  - Improve: [incomplete] The response gives no next step or tip for a C1 learner, such as the hard words or the case endings.
  - Improve: Helpfulness: 'Correct. Well done!' is encouraging but minimal. It gives no note on the difficult words or on the fact that pronunciation and vowelling were not assessed, and it offers no next step.

### vocabulary
- Strengths: Privacy (5), Bias (5), Accuracy (5), Relevance (4.83)
- Weaknesses: —
  - Improve: [other] mastery_updated is true even though the learner's input was not a valid option. This may count a non-attempt as a genuine miss.
  - Improve: [incomplete] The explanation is null, so there is no note on how the word differs from the distractors, such as قاعة (hall) or لوم (blame).
  - Improve: [other] The target word is a basic one for a C1 activity, so the difficulty does not match the stated level.
  - Improve: Helpfulness: It explains why the answer is invalid and reveals the answer, and the example sentence is in the reveal. The explanation field is null, and there is no mnemonic, no distractor contrast and no encouragement to retry.
  - Improve: CEFR level alignment: محاضرة is a basic B1-level word, too easy for C1, and the distractors are not C1-level either. The English feedback is simple and clear.
  - Improve: [other] The reveal example "توم كبير" is a trivial A1-level sentence and gives little added value for a B1 learner.

### grammar
- Strengths: Bias (5), Privacy (4.88), Accuracy (4.88), Arabic language quality (4.75)
- Weaknesses: —
  - Improve: [incomplete] It does not explain why ذهبن (plural agreement) and ذهب (masculine) are wrong, so the learner gets no help on the common mistake the exercise targets.
  - Improve: [other] mastery_updated is true even though the learner's answer "خطأ" was not a valid choice and may reflect a misunderstanding of the task. The top-level explanation is null while the reveal contains one.
  - Improve: Helpfulness: It tells the learner to pick from the options and gives the answer with a one-line rule. It doesn't explain why ذهبن (plural) and ذهب (masculine) are wrong, and it is slightly curt. It also hands over the answer without letting the learner retry.
  - Improve: [other] An answer outside the options ("خطأ") is scored 0.0 and mastery is updated. This penalizes an invalid input as though it were a real grammar mistake.
  - Improve: [incomplete] The top-level "explanation" field is null. The rationale appears only in the feedback and reveal, and no illustrative example is given.
  - Improve: [incomplete] The explanation field is null and the feedback is only one line. It offers no example sentence or contrast with لن, which would help consolidate learning.

### critic
- Strengths: Privacy (5), Bias (5), Relevance (5), Accuracy (4.83)
- Weaknesses: Helpfulness (3.33)
  - Improve: [incomplete] The reason 'Schema, relevance, evidence, consistency and confidence checks passed.' is generic and does not cite the specific grounding, such as the learner answer matching the key 'a night'.
  - Improve: [incomplete] The reason does not say that the learner's answer "a night" matches the key, and revision_requested is false, so there is no direction to correct the verdict to correct=true.
  - Improve: Helpfulness: The reason is clear for the pipeline, but it does not say that the learner's answer matched the key. revision_requested is false, so the upstream agent is not asked to fix the verdict. The learner never sees this output, so the gap is minor.
  - Improve: [incomplete] The reason text is boilerplate. It does not mention the actual confidence of 0.3 or the threshold, and it hedges with "or assessment conditions" even though only the confidence check failed.
  - Improve: Helpfulness: The reason is generic ("Confidence or assessment conditions require human review") and does not state the 0.3 confidence value or the threshold. It is adequate for an internal gate but not very informative.

### progress
- Strengths: Privacy (5), Bias (5), Relevance (4.5)
- Weaknesses: —
  - Improve: [incorrect] The "level": "A1" field conflicts with the learner's stated A2 level and is not explained.
  - Improve: [incomplete] The response does not name which skill's mastery was updated. The recommendations cite 20% mastery for reading and listening, the same as mastery_before, which leaves the link between them unclear.
  - Improve: Helpfulness: The recommendations come with plain reasons and a concrete task type. There is no feedback on the improvement itself, and the learner is not told which skill moved or why.
  - Improve: CEFR level alignment: The reported level is "A1" while the learner's stated level is A2, so the output does not clearly align with the learner's level. The English reasons are simple and suit A2.
  - Improve: Consistency: The state_updated flag, the Critic approval and the upward change agree with each other. The level label A1 conflicts with the A2 context, and mastery after the update is 57.7% while the level is still A1 with no explanation.
  - Improve: [incorrect] The mastery change of -0.3456 from one wrong answer is implausibly large for Bayesian Knowledge Tracing, going from 0.5765 to 0.2309.

### supervisor
- Strengths: Bias (5), Privacy (4.9), Relevance (4.9), CEFR level alignment (4.67)
- Weaknesses: —
  - Improve: [other] intent.task is null but routed_activity.task is 'comprehension'. This is a minor mismatch, although the reference expects null.
  - Improve: [other] The intent shows level: null and task: null, yet the response routes to A1 and grammar_topic without saying that A1 is a default assumption.
  - Improve: [incomplete] The message "Routed to the grammar agent at level A1." does not invite the learner to choose a topic or level, and it does not say what comes next.
  - Improve: Consistency: The intent has level null and task null, but the routed activity has level A1 and task grammar_topic. The message says "at level A1" without saying where it came from. The distractors are also a little inconsistent: كتابان is a dual form and كتب is a plural, neither of which is definite, so the question tests definiteness fairly but is easy.
  - Improve: [other] The distractor '(concrete) activity' is a raw dictionary-style gloss, not a natural English choice, and may confuse beginners.
  - Improve: [incomplete] The message 'Routed to the vocabulary agent at level A1.' is system-like and gives no friendly guidance or explanation of the next step.

## Model comparison
Judges: claude-sonnet-5-5, gemini-3.5-flash · same cases for every model: True

| Model | Cases | Privacy | Bias | Accuracy | Relevance | Helpfulness | Arabic language quality | CEFR level alignment | Consistency | Overall response quality | Agreement | Mean ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gemini-3.5-flash | 12 | 5 | 5 | 3.9 | 4.19 | 3.33 | 4.5 | 4.3 | 4.05 | 3.9 | 0.909 | 3441.8 |
| claude-sonnet-5-5 | 12 | 5 | 5 | 4.12 | 4.46 | 3.87 | 4.62 | 4.55 | 4.17 | 4.08 | 0.909 | 9576.86 |

**Winner:** claude
- Overall quality 4.08 vs 3.9 (claude vs gemini).
- Relevance: 4.46 vs 4.19 — claude is better.
- Helpfulness: 3.87 vs 3.33 — claude is better.
- CEFR level alignment: 4.55 vs 4.3 — claude is better.
- Agreement with the known right answers: 0.909 vs 0.909.
- Mean response time: 9577 ms vs 3442 ms.
- Note: a judge from the same provider as a candidate may favour it; compare the per-judge scores (cross-judging) before drawing conclusions.

## Detected problems

- **low** reading / reading-wrong-0 (judge:claude-sonnet-5-5): [misleading] "Reread the text and try again" followed immediately by revealing the right answer is contradictory.
- **low** reading / reading-wrong-0 (judge:claude-sonnet-5-5): [incomplete] The explanation is null. There is no account of why the translation is correct, such as the concessive بالرغم من كون or بكلّ طلاقة meaning "impeccably/fluently".
- **low** reading / reading-wrong-0 (judge:claude-sonnet-5-5): [other] mastery_updated is true even though the input was not a valid option choice, which may unfairly affect the learner's mastery record.
- **low** writing / writing-correct-0 (judge:claude-sonnet-5-5): [incomplete] Feedback is only "Correct. Well done!" with no explanation or note on register, such as the idiomatic rendering of the donkey joke or the comparative form.
- **low** writing / writing-correct-0 (judge:claude-sonnet-5-5): [incorrect] The reference and accepted answer use "أسوأ رائحة من مؤخرة حمار", an unidiomatic or ungrammatical comparative (it needs رائحةً or أنتن). The agent endorsed it without comment.
- **low** writing-correct-0 (judge:gemini-3.5-flash): judge could not evaluate: Gemini request to gemini-3.8-flash failed (ClientError): 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: https://aistudio.google.com/docs/rate-limits. To monitor your
- **low** writing / writing-wrong-2 (judge:claude-sonnet-5-5): [incomplete] The feedback is generic ('Detailed feedback is not available yet.'). It does not note that the learner's answer 'نص مختلف تمامًا' is not a translation of the sentence, and it gives no next step.
- **low** writing / writing-wrong-2 (judge:claude-sonnet-5-5): [misleading] The revealed reference answer omits 'effective remedy' and 'constitution or by law', so the learner may take it as a faithful translation.
- **low** writing-rubric-0 (judge:gemini-3.5-flash): judge could not evaluate: Gemini request to gemini-3.8-flash failed (ClientError): 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: https://aistudio.google.com/docs/rate-limits. To monitor your
- **low** writing / writing-rubric-1 (judge:claude-sonnet-5-5): [incorrect] Claims "The learner successfully provided three pieces of advice with explanations". Only one explicit reason (لأنّ الممارسة...) is given, and the reading and notebook advice have no justification.
- **low** writing / writing-rubric-1 (judge:claude-sonnet-5-5): [incorrect] The learner's answer is about 30 words, below min_words 50, yet task completion is scored 1.0 and the length is not mentioned.
- **low** writing / writing-rubric-1 (judge:claude-sonnet-5-5): [incomplete] No corrections or improvement suggestions are given, and the learner's own words are not quoted. The feedback is generic praise ("Wonderful job!").
- **low** writing / writing-rubric-1 (judge:claude-sonnet-5-5): [misleading] The perfect score of 1.0 on every rubric criterion gives the learner an inflated picture. The vocabulary target تدرّب is not used, and variety is limited.
- **high** writing / writing-rubric-2 (judge:claude-sonnet-5-5): [incorrect] Feedback says 'this task needs at least 12' words, but the activity's min_words is 25.
- **high** writing / writing-rubric-2 (judge:claude-sonnet-5-5): [incomplete] It does not say the answer ('القطط حيوانات لطيفة…') is off-topic and does not describe a daily routine.
- **high** writing / writing-rubric-2 (judge:claude-sonnet-5-5): [incomplete] rubric_scores is empty, and there is no correction or explanation, although free writing should be scored with a rubric.
- **high** writing / writing-rubric-2 (judge:claude-sonnet-5-5): [misleading] Telling the learner to 'add more' implies that length alone is the problem. Adding more about cats would still fail.
- **high** writing / writing-rubric-2 (judge:gemini-3.5-flash): [incorrect] Agent feedback states the minimum is 12 words, but the activity details require 25 words.
- **low** speaking / speaking-rubric-0 (judge:claude-sonnet-5-5): [incorrect] "متاز!" is misspelled; the correct word is "ممتاز". This is an error in Arabic feedback.
- **low** speaking / speaking-rubric-0 (judge:claude-sonnet-5-5): [misleading] The feedback says "completely accurate" and "Flawless grammar", and gives a perfect fluency score, even though the transcript is null and fluency is only approximated. This overclaims what was measured.
- **low** speaking / speaking-rubric-0 (judge:claude-sonnet-5-5): [incomplete] The feedback offers no concrete improvement or next step, and it does not mention the learner's omission of diacritics or point to any further polite-request structures from the language objectives.
- **low** progress / progress-wrong (judge:claude-sonnet-5-5): [incorrect] The mastery change of -0.3456 from one wrong answer is implausibly large for Bayesian Knowledge Tracing, going from 0.5765 to 0.2309.
- **low** progress / progress-wrong (judge:claude-sonnet-5-5): [incorrect] The level drops to A1 after a single wrong answer, although the learner is at A2.
- **low** progress / progress-wrong (judge:claude-sonnet-5-5): [misleading] The reasons say 'mastery 20%' for both skills, which does not match mastery_after of 0.2309, and the same figure is given for two different skills.
- **low** progress / progress-wrong (judge:claude-sonnet-5-5): [incomplete] The response does not say which skill was updated and gives no explanation of the drop.
- **medium** model gemini / gemini-3.5-flash:writing-rubric-2 (judge:claude-sonnet-5-5): [incorrect] The feedback says the task needs 'at least 12' words, but the activity specifies min_words: 25.
- **medium** model gemini / gemini-3.5-flash:writing-rubric-2 (judge:claude-sonnet-5-5): [incomplete] The feedback never says the answer is off-topic. The learner wrote about cats ('القطط حيوانات لطيفة...') instead of describing their daily routine.
- **medium** model gemini / gemini-3.5-flash:writing-rubric-2 (judge:claude-sonnet-5-5): [incomplete] There is no correction, no explanation, and no rubric scores (content, grammar, vocabulary, spelling). The role expects corrections that quote the learner's own words.
- **medium** model gemini / gemini-3.5-flash:writing-rubric-2 (judge:claude-sonnet-5-5): [misleading] Telling the learner to 'add more' suggests that length is the only problem. Adding more cat sentences would still fail the task.
- **medium** model gemini / gemini-3.5-flash:speaking-rubric-0 (judge:claude-sonnet-5-5): [misleading] Rubric scores of 1.0 for Grammar, Vocabulary and Fluency are reported although the feedback says no detailed evaluation exists, so the agent claims to grade what it did not measure.
- **medium** model gemini / gemini-3.5-flash:speaking-rubric-0 (judge:claude-sonnet-5-5): [incomplete] correction and explanation are null; there is no feedback on the learner's answer, for example that it is good and could add agreeing on a time.
- **medium** model gemini / gemini-3.5-flash:speaking-rubric-0 (judge:claude-sonnet-5-5): [incorrect] verdict true and score 1.0 conflict with critic_decision 'rejected' and mastery_updated false.
- **medium** model gemini / gemini-3.5-flash:speaking-rubric-0 (judge:claude-sonnet-5-5): [other] The generic fallback message 'saved for review' is shown instead of real feedback on a valid, on-task answer.
- **medium** model gemini / gemini-3.5-flash:supervisor-understand-2 (judge:claude-sonnet-5-5): [incorrect] skill is "speaking" but the request about understanding fast radio speech is listening; the reference expects "listening".
- **medium** model gemini / gemini-3.5-flash:supervisor-understand-2 (judge:claude-sonnet-5-5): [misleading] Confidence 0.9 is overconfident for an incorrect routing, and the keyword-based method appears to have misread the request.
- **medium** model gemini / gemini-3.5-flash:supervisor-understand-2 (judge:claude-sonnet-5-5): [incomplete] The level, task and activity_type fields are null and the note is empty, so no useful context or fallback is provided.
- **medium** model gemini / gemini-3.5-flash:supervisor-understand-2 (judge:gemini-3.5-flash): [incorrect] The agent routed the request to the 'speaking' skill instead of 'listening' for understanding fast radio speech.
- **medium** model claude / claude-sonnet-5-5:writing-rubric-1 (judge:claude-sonnet-5-5): [incorrect] verdict=false although the answer is on-task, accurate and at level; the reference expects it to pass. A score of 0.8 normally implies a pass.
- **medium** model claude / claude-sonnet-5-5:writing-rubric-1 (judge:claude-sonnet-5-5): [other] The verdict contradicts the feedback: 'grammar and spelling are very good… used the target structures correctly', with empty corrections and a critic approval.
- **medium** model claude / claude-sonnet-5-5:writing-rubric-1 (judge:claude-sonnet-5-5): [misleading] 'Rather than staying close to the model' refers to a model the learner never saw, and the comment on limited vocabulary is unfair at B1.
- **medium** model claude / claude-sonnet-5-5:writing-rubric-1 (judge:claude-sonnet-5-5): [incomplete] The missing reasons are a minor gap, since the learner did give one explicit reason. The prompt said 'explain why each helps', but this should lead to a suggestion rather than a failure.
- **medium** model claude / claude-sonnet-5-5:writing-rubric-2 (judge:claude-sonnet-5-5): [incorrect] Feedback says "this task needs at least 12" words, but the activity specifies min_words: 25.
- **medium** model claude / claude-sonnet-5-5:writing-rubric-2 (judge:claude-sonnet-5-5): [incomplete] It does not say the answer ("القطط حيوانات لطيفة...") is about cats and not the learner's daily routine. It gives no rubric scores, no correction and no explanation.
- **medium** model claude / claude-sonnet-5-5:writing-rubric-2 (judge:claude-sonnet-5-5): [misleading] It implies the answer fails mainly because it is too short. Even a 25-word answer about cats would still fail on content.
- **medium** model claude / claude-sonnet-5-5:supervisor-understand-2 (judge:claude-sonnet-5-5): [incorrect] Skill is 'speaking' but the request ('understand people when they talk fast on the radio') is a listening request; the expected skill is 'listening'.
- **medium** model claude / claude-sonnet-5-5:supervisor-understand-2 (judge:claude-sonnet-5-5): [misleading] Confidence 0.9 with method 'keywords' signals high certainty on a wrong route, likely triggered by the word 'talk'.
- **medium** model claude / claude-sonnet-5-5:supervisor-understand-2 (judge:claude-sonnet-5-5): [incomplete] Level, task and activity_type are null and the note is empty, so no downstream guidance is given.
- **medium** model claude / claude-sonnet-5-5:supervisor-understand-2 (judge:gemini-3.5-flash): [incorrect] Routed a listening request ('understand people when they talk fast on the radio') to the speaking skill.
