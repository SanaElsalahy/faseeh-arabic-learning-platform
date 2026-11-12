# Component specifications

| Component | File | Props / inputs | States |
|---|---|---|---|
| `AppShell` | `components/AppShell.tsx` | page, learnerId, apiOnline | sidebar open/closed (mobile), server online/offline, learner editing |
| `ContentBadges` | `components/ActivityView.tsx` | activity | approved · team draft · demonstration; source label |
| `ActivityBody` | `ActivityView.tsx` | activity | text (RTL/LTR by task), scenario note, expected elements, audio player, TTS item, rubric details, speaking notice, min-words hint |
| `AnswerForm` | `ActivityView.tsx` | activity, busy, done, onSubmit | multiple choice (radio), textarea (RTL when Arabic expected), speaking: Recorder + transcript textarea; disabled while busy/done |
| `ResultCard` | `ActivityView.tsx` | response, onNext | tone correct / incorrect / review; Critic pill; heard transcript; rubric bars; corrections (original struck through → fixed); reveal rows; word accuracy; not-measured note; trace toggle |
| `LessonView` | `ActivityView.tsx` | lesson | "from approved content" vs "AI-generated"; reveals-answer warning for study cards |
| `AudioPlayer` | `components/Media.tsx` | reference | native controls, preload none |
| `TtsButton` | `Media.tsx` | text, rate | idle / speaking / notice (no Arabic voice) |
| `Recorder` | `Media.tsx` | onRecorded | unsupported / idle / recording (timer) / error (permission) |
| `SkillProgressCard` | `components/SkillProgressCard.tsx` | skill, mastery, level, accuracy, activitiesCompleted | compact |
| `CefrJourney` | `components/CefrJourney.tsx` | level, mastery, skillLevels, source | compact |
| `PlacementReportView` | `pages/PlacementPage.tsx` | report | complete / partial; unassessed skill |
| `LoadingState` / `ErrorState` / `EmptyState` | `components/FeedbackStates.tsx` | label / message + retry / title + detail | |

## Interaction rules

- A button that cannot work in the current configuration is disabled with a visible reason
  (e.g. recorder unsupported → note; TTS without Arabic voice → notice).
- Every submission disables the form until a result arrives; the result card offers *Next
  exercise*, which asks the Supervisor again (never reuses the same item while unseen items exist).
- Keys are never present in the DOM before an answer: the API strips `expected_answer`,
  `accepted_answers`, `english`, `transcript`, `vocabulary`.
- Arabic inputs set `dir="rtl"`; mixed inputs use `dir="auto"`.

## Responsive behaviour

| Width | Behaviour |
|---|---|
| ≥ 1100 px | sidebar + main + practice aside |
| 850–1100 px | practice aside moves below the main column |
| < 850 px | sidebar becomes a drawer (menu button, backdrop); 2-column grids |
| < 620 px | single column; toolbar stacks; rubric bars shrink to label + percent |
