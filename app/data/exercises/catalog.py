"""Small synthetic activity catalog: one word, sentence, and passage per skill/level."""

from app.schemas.responses import Activity, ActivityType, ProficiencyLevel, Skill

LEVELS = list(ProficiencyLevel)
TYPE_ORDER = [ActivityType.word, ActivityType.sentence, ActivityType.passage]
CONTENT = {
    ProficiencyLevel.a1: ("كتاب", "هذا كتاب جديد.", "قرأ سامي كتابا عن المدينة. أين قرأ سامي؟"),
    ProficiencyLevel.a2: ("نافذة", "فتحت الطالبة النافذة صباحا.", "ذهبت ليلى إلى المكتبة بعد الدرس. إلى أين ذهبت ليلى؟"),
    ProficiencyLevel.b1: ("استدامة", "تساعد القراءة اليومية على توسيع المفردات.", "تغلق القرية بعض الشوارع في العطلة لتشجيع المشي. لماذا أغلقت الشوارع؟"),
    ProficiencyLevel.b2: ("مبادرة", "أطلقت الجامعة مبادرة لدعم القراءة.", "ناقشت اللجنة نتائج البرنامج قبل توسيعه. متى ناقشت اللجنة النتائج؟"),
    ProficiencyLevel.c1: ("استنتاج", "يقتضي التحليل التمييز بين الرأي والدليل.", "على الرغم من محدودية العينة، تشير النتائج إلى تحسن ثابت. ماذا تشير النتائج؟"),
    ProficiencyLevel.c2: ("استدراك", "لا يغني الاتساع المعجمي عن الدقة في السياق.", "خلص الباحث إلى أن الأثر مشروط بطريقة التطبيق، لا بمجرد توفر التقنية. بماذا يرتبط الأثر؟"),
}
ANSWERS = {
    ProficiencyLevel.a1: ("book", "This is a new book.", "في المدينة"),
    ProficiencyLevel.a2: ("window", "The student opened the window in the morning.", "إلى المكتبة"),
    ProficiencyLevel.b1: ("sustainability", "Daily reading helps expand vocabulary.", "لتشجيع المشي"),
    ProficiencyLevel.b2: ("initiative", "The university launched an initiative to support reading.", "قبل توسيعه"),
    ProficiencyLevel.c1: ("inference", "Analysis requires distinguishing between opinion and evidence.", "إلى تحسن ثابت"),
    ProficiencyLevel.c2: ("qualification", "Vocabulary breadth does not replace contextual precision.", "بطريقة التطبيق"),
}
SKILL_CONTENT = {
    Skill.reading: ("Read the Arabic text and answer the question.", "اقرأ النص العربي ثم أجب عن السؤال."),
    Skill.listening: ("Use a configured Arabic audio reference, then answer the question.", "استمع إلى النص العربي ثم أجب عن السؤال."),
    Skill.speaking: ("Say the Arabic target aloud. Submit an audio reference or transcript.", "انطق النص العربي وأرسل مرجع الصوت أو التفريغ."),
    Skill.writing: ("Write the requested Arabic word or response.", "اكتب الكلمة أو الإجابة العربية المطلوبة."),
}
# Vocabulary and grammar have no synthetic items: they are served only from approved content.
CATALOG_SKILLS = [Skill.reading, Skill.listening, Skill.speaking, Skill.writing]
FEEDBACK = ("Correct. Your answer matches the target.", "The expected answer is shown in the activity answer key. Review it and try again.")


def build_catalog() -> list[Activity]:
    catalog = []
    for skill in CATALOG_SKILLS:
        for level in LEVELS:
            words = CONTENT[level]
            answers = ANSWERS[level]
            for index, activity_type in enumerate(TYPE_ORDER):
                content = words[index]
                expected = answers[index]
                comprehension = skill in (Skill.reading, Skill.listening)
                if index == 2 and "؟" in content:
                    content, question = content.split("؟", 1)
                    question = question.strip() + "؟"
                else:
                    question = ""
                if not comprehension:
                    expected = content
                if comprehension and index == 0:
                    prompt = "Choose the English meaning of the Arabic word."
                elif comprehension and index == 1:
                    prompt = "Translate the Arabic sentence into English."
                elif comprehension and index == 2:
                    prompt = question
                elif index == 0:
                    prompt = "Produce the Arabic word."
                elif index == 1:
                    prompt = "Produce the Arabic sentence."
                else:
                    prompt = "Read the Arabic passage aloud or write it from memory."
                choices = []
                if comprehension and index == 0:
                    choices = [expected, "another meaning"]
                elif comprehension and index == 1:
                    choices = [expected, "The sentence says something different."]
                elif comprehension and index == 2:
                    choices = [expected, "The passage does not say."]
                catalog.append(Activity(
                    activity_id=f"{skill.value}_{level.value.lower()}_{activity_type.value}",
                    skill=skill,
                    level=level,
                    activity_type=activity_type,
                    prompt=prompt,
                    instructions=SKILL_CONTENT[skill][0],
                    content=content,
                    choices=choices,
                    expected_answer=expected,
                    audio_reference=None,
                    assessment_criteria=["Compare the answer to this synthetic demonstration item's expected answer."],
                    vocabulary=[words[0]],
                    approved_feedback_correct=FEEDBACK[0],
                    approved_feedback_incorrect=FEEDBACK[1],
                ))
    return catalog


ACTIVITY_CATALOG = build_catalog()
ACTIVITIES_BY_ID = {activity.activity_id: activity for activity in ACTIVITY_CATALOG}
