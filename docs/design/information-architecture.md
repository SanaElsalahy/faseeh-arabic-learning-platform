# Information architecture

## Navigation model

```
Faseeh
├── Your space
│   ├── Overview (dashboard)            /                      DashboardPage
│   ├── Welcome / onboarding            first visit            OnboardingPage
│   └── Placement test                  /placement             PlacementPage
├── Four skills (primary)
│   ├── Reading      القراءة            /reading               LearningPage(skill=reading)
│   ├── Writing      الكتابة            /writing               LearningPage(skill=writing)
│   ├── Listening    الاستماع           /listening             LearningPage(skill=listening)
│   └── Speaking     المحادثة           /speaking              LearningPage(skill=speaking)
├── Support skills
│   ├── Vocabulary   المفردات           /vocabulary            VocabularyPage
│   └── Grammar      القواعد            /grammar               GrammarPage
└── Guidance
    ├── Progress & mastery              /progress              ProgressPage
    ├── Next steps (recommendations)    /recommendations       RecommendationsPage
    ├── Learning guide (agent chat)     /agent                 AgentPage
    ├── My profile                      /profile               ProfilePage
    └── Settings                        /settings              SettingsPage
```

The prototype keeps page state in React (no router); the paths above are the intended URL
scheme for a router-based build.

## Screen inventory (14 screens)

| # | Screen | Purpose | Backend endpoints |
|---|---|---|---|
| 1 | Landing / welcome | Brand, value proposition, continue or start | `/health`, `/learners/{id}/profile` |
| 2 | Learner onboarding | Name the learner, choose placement test or self-selected level | `PUT /learners/{id}/level` |
| 3 | Level selection | Six CEFR chips with descriptions (inside onboarding) | `PUT /learners/{id}/level` |
| 4 | Learner dashboard | Four skill launch cards with per-skill level, CEFR journey, support skills, recent activity, next steps | `/profile`, `/progress`, `/recommendations` |
| 5 | Reading | Level/task controls, activity card, lesson, glossary, answer, result | `/next-task`, `/activities`, `/activities/{id}/lesson`, `/submit` |
| 6 | Writing | Translation, dictation (audio), free writing with rubric scores and corrections | same + `/audio/...` |
| 7 | Listening | Human recording player or browser TTS, choices, transcript revealed after answer | `/audio/...`, `/speech/tts` |
| 8 | Speaking | Microphone recorder, typed transcript fallback, WER result, not-measured notice | `/submit-audio`, `/speech/transcribe` |
| 9 | Vocabulary | Search, three practice forms, study card, known/learning/due counters | `/vocabulary/search`, `/learners/{id}/vocabulary` |
| 10 | Grammar | Topic list by level, lesson (rules, examples), exercises with explanations | `/grammar/topics`, `/activities/{id}/lesson` |
| 11 | Progress & mastery | CEFR journey, per-skill levels and accuracy, support skills, attempts, focus areas, placement | `/progress`, `/placement/latest` |
| 12 | Learning recommendations | Prioritised cards (review → weakness → practice → stretch) | `/recommendations` |
| 13 | Agent interaction | Free-text request → intent → routed activity → trace → result | `/request`, `/submit` |
| 14 | Settings | API address, learner name, TTS rate, live service status | `/system/status` |
| + | Placement test | Adaptive 4-section test with progress rail and report | `/placement/*` |

## Content labelling

| Label | Meaning | Where |
|---|---|---|
| `approved dataset content` (green) | licensed source, importer validation passed | activity badges |
| `team draft` (amber) | written by the Faseeh team, awaiting teacher review | grammar, prompts, A1-B1 passages |
| `demonstration item` (grey) | synthetic catalog fallback (never used when approved content exists) | only if content is missing |
| `AI-generated` | lesson text, rubric feedback (always Critic-reviewed) | lesson and result cards |
