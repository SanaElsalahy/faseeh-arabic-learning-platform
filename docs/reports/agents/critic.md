# Critic Agent — evaluation report

**Purpose.** Independently review generated answers: linguistic accuracy, CEFR alignment, relevance, assessment consistency, hallucination detection; approve, reject or request revision; prevent unapproved results from updating mastery.

## Implemented functionality
- Deterministic checks on every result: relevance, completeness, approved feedback / correction / explanation, independent answer-key recomputation, confidence, verdict–feedback consistency, CEFR alignment
- Rubric checks: criteria coverage, overall = mean ±0.15, verdict follows from scores, feedback present, MSA-only (dialect markers), grounded corrections (hallucination check)
- Independent LLM second opinion that does not see the first evaluation; disagreement > 0.3 or on task completion → revision or review
- Every check is returned with its result; `reviewed_by` names the reviewer

## Data used
Activity answer keys and rubrics; learner text.

## CEFR coverage
Operates on all levels A1–C2 through the skill agents.

## Test cases
- tests/test_critic_graph.py::TestCriticDeterministic (5) and TestCriticRubric (4)
- Benchmark critic_logic (5 checks) and graph_revision_loop

## Results and metrics
All pass; benchmark Critic logic 5/5; 0 mastery-policy violations in 351 keyed cases.

## Known failures
None open.

## Limitations
- The second opinion uses the same model family as the assessor
- Linguistic accuracy of LLM feedback is checked only for dialect and grounding, not full grammaticality

## Recommendations
- Use a different model for the second opinion
- Add a CAMeL-based check that Arabic in feedback is morphologically valid
