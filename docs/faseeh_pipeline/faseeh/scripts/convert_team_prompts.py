"""Write the team's Writing prompts to JSONL.

Edit PROMPTS below (or add more) and run again. The six starter prompts come
from the dataset guide and are DRAFTS: have an Arabic-as-a-second-language
teacher review them. The rubric is a simple starter list, change it freely.
"""

import sys

from common import PROCESSED_DIR, make_record, stable_id, write_jsonl

RUBRIC = ["Does what the task asks", "Correct grammar", "Suitable vocabulary", "Spelling"]

PROMPTS = [
    ("A1", "introductions", "Write three simple sentences introducing yourself."),
    ("A2", "daily life", "Describe your daily routine in a short paragraph."),
    ("B1", "problems", "Write an email explaining a problem and requesting help."),
    ("B2", "opinions", "Write an organized argumentative paragraph with reasons and examples."),
    ("C1", "perspectives", "Write a structured essay comparing perspectives on a topic."),
    ("C2", "academic", "Produce a nuanced academic or analytical text for a specified audience."),
]


def main() -> int:
    records = [make_record(id=stable_id("team_prompt", text), type="prompt", level=level,
                           topic=topic, english=text, source="Team prompts",
                           rubric=RUBRIC)
               for level, topic, text in PROMPTS]
    write_jsonl(PROCESSED_DIR / "prompts_team.jsonl", records)
    print(f"Wrote {len(records)} team prompts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
