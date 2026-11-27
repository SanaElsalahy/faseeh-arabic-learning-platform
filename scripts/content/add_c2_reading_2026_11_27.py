"""Two C2 reading passages (abstract, literary register), 27 Nov 2026. Idempotent; imported as team drafts.

The independent level review moved most former "C2" corpus passages (Wikipedia, news) to C1, so the
C2 reading band needs texts that really are C2: dense argument, figurative language, implicit stance.

    python scripts/content/add_c2_reading_2026_11_27.py
"""
import json
from pathlib import Path

TEAM = Path(__file__).resolve().parents[2] / "app" / "data" / "learning_content" / "raw" / "team"

READING = [
    {"id": "rd_c2_memory", "level": "C2", "title": "الذاكرة والنسيان", "topic": "ideas",
     "arabic": "ليس النسيان عيبًا في الذاكرة كما يتوهّم كثيرون، بل هو شرطٌ من شروط عملها؛ فالعقل الذي يحتفظ بكل شيء يغرق في التفاصيل حتى يعجز عن التمييز بين المهمّ والعابر. ومن هنا ذهب بعض الباحثين إلى أنّ النسيان ضربٌ من الانتقاء الصامت، يُبقي ما يتكرّر استعماله ويطوي ما سواه، لا محوًا نهائيًّا، بل إرجاءً إلى أن تستدعيه حاجةٌ أو رائحةٌ أو لحن قديم. غير أنّ هذا التفسير، على وجاهته، لا يجيب عن سؤال أعمق: إذا كنّا نعيد بناء ذكرياتنا في كل مرّة نستعيدها، فإلى أيّ حدٍّ يبقى ماضينا ملكًا لنا، لا رواية نكتبها من جديد كلّما تذكّرنا؟",
     "english": "Forgetting is not a flaw of memory, as many imagine, but one of the conditions of its working: a mind that kept everything would drown in detail until it could no longer tell the important from the passing. Hence some researchers have argued that forgetting is a kind of silent selection that keeps what is used often and folds away the rest, not as final erasure but as postponement until a need, a smell or an old tune calls it back. Yet this explanation, plausible as it is, does not answer a deeper question: if we rebuild our memories every time we recall them, to what extent does our past remain ours, rather than a story we rewrite each time we remember?",
     "questions": [{"question": "ما الفكرة الرئيسة في الفقرة؟", "answer": "أنّ النسيان جزءٌ من عمل الذاكرة لا خللٌ فيها",
                    "choices": ["أنّ النسيان جزءٌ من عمل الذاكرة لا خللٌ فيها", "أنّ الذاكرة تحتفظ بكل التفاصيل", "أنّ النسيان يمحو الماضي محوًا نهائيًّا"]},
                   {"question": "ماذا يقصد الكاتب بعبارة «إرجاءً إلى أن تستدعيه حاجة»؟", "answer": "أنّ الذكرى تُؤجَّل ويمكن أن تعود",
                    "choices": ["أنّ الذكرى تُؤجَّل ويمكن أن تعود", "أنّ الذكرى تختفي إلى الأبد", "أنّ الإنسان يتعمّد النسيان"]},
                   {"question": "ما موقف الكاتب من تفسير الباحثين؟", "answer": "يراه مقنعًا لكنّه غير كافٍ",
                    "choices": ["يراه مقنعًا لكنّه غير كافٍ", "يرفضه تمامًا", "يراه الجواب النهائي"]}]},
    {"id": "rd_c2_translation", "level": "C2", "title": "في الترجمة", "topic": "language",
     "arabic": "يُقال إنّ الترجمة خيانة، وهي عبارةٌ تختزل قلقًا قديمًا أكثر ممّا تصف حقيقة. فالمترجم لا ينقل كلماتٍ من معجمٍ إلى معجم، وإنّما ينقل عالَمًا بأكمله: إيقاعًا، وظلالًا للمعنى، وإحالاتٍ ثقافيةً قد لا يكون لها في اللغة الأخرى مقابلٌ مباشر. ولعلّ أصدق الترجمات تلك التي تعترف بحدودها، فلا تدّعي التطابق التامّ، بل تفتح بين اللغتين جسرًا يعبر عليه القارئ وهو يدرك أنّ الضفة الأخرى تشبه ضفّته ولا تطابقها. ومن هذا المنظور تصبح الترجمة ضربًا من الحوار لا من النسخ، وتغدو أمانة المترجم في وفائه للأثر الذي يتركه النصّ، لا لحروفه وحدها.",
     "english": "It is said that translation is betrayal, a phrase that sums up an old anxiety more than it describes a truth. The translator does not move words from one dictionary to another but carries a whole world: rhythm, shades of meaning and cultural references that may have no direct equivalent in the other language. Perhaps the most honest translations are those that admit their limits: they do not claim a perfect match but build a bridge between the two languages that the reader crosses knowing that the other bank resembles their own without being identical to it. From this point of view translation becomes a kind of dialogue rather than copying, and the translator's fidelity lies in being faithful to the effect the text leaves, not to its letters alone.",
     "questions": [{"question": "كيف ينظر الكاتب إلى عبارة «الترجمة خيانة»؟", "answer": "يراها تعبيرًا عن قلقٍ أكثر منها وصفًا للحقيقة",
                    "choices": ["يراها تعبيرًا عن قلقٍ أكثر منها وصفًا للحقيقة", "يراها وصفًا دقيقًا للترجمة", "يراها نصيحةً للمترجمين"]},
                   {"question": "ما الذي يجعل الترجمة صادقة في رأي الكاتب؟", "answer": "أن تعترف بحدودها ولا تدّعي التطابق التامّ",
                    "choices": ["أن تعترف بحدودها ولا تدّعي التطابق التامّ", "أن تنقل الكلمات حرفيًّا", "أن تحذف الإحالات الثقافية"]},
                   {"question": "علامَ تقوم أمانة المترجم بحسب الفقرة؟", "answer": "على الوفاء للأثر الذي يتركه النصّ",
                    "choices": ["على الوفاء للأثر الذي يتركه النصّ", "على عدد الكلمات المترجمة", "على سرعة الترجمة"]}]},
]

if __name__ == "__main__":
    path = TEAM / "reading_passages.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    existing = {p["id"] for p in data}
    new = [p for p in READING if p["id"] not in existing]
    data.extend(new)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("C2 reading passages added:", len(new))
