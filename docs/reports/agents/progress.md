# Progress / Learner Intelligence Agent — evaluation report

**Purpose.** Analyse history, track mastery by skill, identify weaknesses, recommend activities and reviews, support spaced repetition, inform the Supervisor.

## Implemented functionality
- Only component that updates mastery, only for approved results
- BKT per skill; per-skill levels; overall level
- Vocabulary and grammar spaced repetition; recurring error detection; grammar weakness detection
- Recommendations: due reviews → weak topics → recurring errors → least-mastered skills (with content counts) → stretch item
- Placement initialisation and self-selected levels
- Summary used by the Supervisor, API, frontend and Streamlit

## Data used
Learner database (SQLite).

## CEFR coverage
Operates on all levels A1–C2 through the skill agents.

## Test cases
- tests/test_agents.py::TestProgressAgent
- tests/test_database.py (persistence across restarts, duplicates, rejected results never change mastery)
- tests/test_placement.py (placement applied, Supervisor uses per-skill levels)

## Results and metrics
All pass.

## Known failures
None open.

## Limitations
- BKT parameters are uncalibrated defaults
- Level thresholds are a prototype mapping, not validated

## Recommendations
- Calibrate BKT parameters on real attempt data
- Show mastery trends over time (history table already stores attempts)
