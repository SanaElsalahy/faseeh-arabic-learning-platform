# User flows

## Onboarding and placement

```mermaid
flowchart TD
    A[Welcome] --> B{Known learner?}
    B -- no --> C[Enter learner name]
    B -- yes --> D[Dashboard]
    C --> E{Start how?}
    E -- placement test --> F[Reading: 6 adaptive items]
    F --> G[Writing: 2 prompts]
    G --> H[Listening: 5 items]
    H --> I[Speaking: 3 read-aloud + 1 scenario]
    I --> J[Report: overall + per-skill levels, strengths, next steps]
    J --> D
    E -- choose level --> K[Pick A1-C2]
    K --> D
    F -. finish early .-> J
```

## Practice loop (any primary skill)

```mermaid
flowchart LR
    S[Skill page] --> L{Level / task}
    L -- my level --> N[/next-task/]
    L -- chosen --> M[/activities/]
    N --> AC[Activity card<br/>badges · prompt · content · audio]
    M --> AC
    AC --> LS[Lesson / glossary<br/>optional]
    AC --> ANS{Answer}
    ANS -- choice / text --> SUB[/submit/]
    ANS -- microphone --> REC[Record] --> SUBA[/submit-audio/]
    SUB --> R[Result card<br/>Critic pill · feedback · reveal]
    SUBA --> R
    R --> T[Trace: Supervisor graph steps]
    R --> NX[Next exercise] --> N
```

## Agent interaction (what happens behind one submission)

```mermaid
sequenceDiagram
    participant UI as Frontend
    participant API as FastAPI
    participant G as LangGraph Supervisor
    participant ST as Whisper STT
    participant AG as Skill agent
    participant CR as Critic
    participant PR as Progress agent
    UI->>API: POST /learners/{id}/submit-audio (activity, audio)
    API->>G: invoke(mode=submit)
    G->>G: load_learner → resolve_activity
    G->>ST: transcribe(audio, language=ar)
    ST-->>G: transcript + metadata
    G->>AG: assess(activity, transcript, context)
    AG-->>G: AgentResult (score, metrics, measured / not measured)
    G->>CR: review(result, activity, answer)
    alt revision requested (rubric results only, max 2)
        CR-->>G: rejected + instructions
        G->>AG: assess(... revision_note)
        AG-->>G: revised result
        G->>CR: review
    end
    CR-->>G: approved / requires_review / rejected
    G->>PR: apply(state, activity, result, approved)
    PR-->>G: mastery update (only if approved)
    G->>PR: recommend(state)
    G-->>API: result, critic, feedback, reveal, trace, recommendations
    API-->>UI: SubmissionResponse
```

## Listening item

```mermaid
flowchart TD
    A[Listening activity] --> B{audio_kind}
    B -- human_recording --> C[HTML audio player /audio/nahwai/*.wav]
    B -- tts --> D[Browser speechSynthesis with ar voice]
    D -- no Arabic voice --> E[Fallback notice; text stays hidden]
    C --> F[Choose the sentence you heard]
    D --> F
    F --> G[Submit] --> H[Result reveals transcript + translation]
```
