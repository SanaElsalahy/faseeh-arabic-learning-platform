"""Add team-authored items where the content bank was thin (27 Nov 2026).

Adds 6 reading passages (A1-B1, 3 questions each), 5 writing prompts (A1-B1), 6 speaking scenarios
with vowelled model answers (A1-C2) and 6 grammar topics (A1-C2, 4 exercises each). All are
imported as "team_draft" (shown as "Team draft") until a teacher approves them. Idempotent: items
whose id already exists are skipped.

    python scripts/content/add_team_content_2026_11_27.py
"""
import json
from pathlib import Path

TEAM = Path(__file__).resolve().parents[2] / "app" / "data" / "learning_content" / "raw" / "team"

READING = [
    {"id": "rd_a1_breakfast", "level": "A1", "title": "الفطور", "topic": "food",
     "arabic": "أستيقظ في الصباح. أشرب الحليب وآكل الخبز مع الجبن. أمّي تشرب الشاي. الفطور في بيتنا لذيذ.",
     "english": "I wake up in the morning. I drink milk and eat bread with cheese. My mother drinks tea. Breakfast in our house is delicious.",
     "questions": [{"question": "ماذا تشرب الأم؟", "answer": "الشاي", "choices": ["الشاي", "الحليب", "القهوة"]},
                   {"question": "ماذا يأكل الكاتب مع الخبز؟", "answer": "الجبن", "choices": ["الجبن", "العسل", "البيض"]},
                   {"question": "كيف الفطور في البيت؟", "answer": "لذيذ", "choices": ["لذيذ", "بارد", "صغير"]}]},
    {"id": "rd_a1_friend", "level": "A1", "title": "صديقي", "topic": "people",
     "arabic": "هذا صديقي خالد. هو من مصر. خالد طويل وشعره أسود. يحبّ كرة القدم. نلعب معًا يوم السبت.",
     "english": "This is my friend Khalid. He is from Egypt. Khalid is tall and his hair is black. He loves football. We play together on Saturday.",
     "questions": [{"question": "من أين خالد؟", "answer": "من مصر", "choices": ["من مصر", "من المغرب", "من لبنان"]},
                   {"question": "ماذا يحبّ خالد؟", "answer": "كرة القدم", "choices": ["كرة القدم", "الرسم", "السباحة"]},
                   {"question": "متى يلعبان معًا؟", "answer": "يوم السبت", "choices": ["يوم السبت", "يوم الأحد", "كل يوم"]}]},
    {"id": "rd_a2_winter", "level": "A2", "title": "الشتاء في مدينتي", "topic": "weather",
     "arabic": "في الشتاء يكون الجوّ باردًا في مدينتي، وأحيانًا تمطر كثيرًا. ألبس معطفًا ثقيلًا عندما أخرج إلى العمل. في المساء أجلس مع عائلتي ونشرب الشاي الساخن. أحبّ الشتاء لأنّه هادئ.",
     "english": "In winter the weather is cold in my city, and sometimes it rains a lot. I wear a heavy coat when I go out to work. In the evening I sit with my family and we drink hot tea. I love winter because it is calm.",
     "questions": [{"question": "كيف يكون الجوّ في الشتاء؟", "answer": "باردًا", "choices": ["باردًا", "حارًّا", "معتدلًا"]},
                   {"question": "ماذا يلبس الكاتب عندما يخرج إلى العمل؟", "answer": "معطفًا ثقيلًا", "choices": ["معطفًا ثقيلًا", "قميصًا خفيفًا", "قبّعة صغيرة"]},
                   {"question": "لماذا يحبّ الكاتب الشتاء؟", "answer": "لأنّه هادئ", "choices": ["لأنّه هادئ", "لأنّه حارّ", "لأنّه طويل"]}]},
    {"id": "rd_a2_library", "level": "A2", "title": "في المكتبة", "topic": "study",
     "arabic": "ذهبتُ أمس إلى مكتبة الجامعة لأدرس للامتحان. كانت المكتبة هادئة وفيها طلاب كثيرون. استعرتُ كتابين عن التاريخ وقرأتُ ثلاث ساعات. بعد ذلك شربتُ القهوة مع صديقتي هدى.",
     "english": "Yesterday I went to the university library to study for the exam. The library was quiet and there were many students in it. I borrowed two books about history and read for three hours. After that I had coffee with my friend Huda.",
     "questions": [{"question": "لماذا ذهب الكاتب إلى المكتبة؟", "answer": "ليدرس للامتحان", "choices": ["ليدرس للامتحان", "ليقابل أستاذه", "ليشتري كتابًا"]},
                   {"question": "كم كتابًا استعار؟", "answer": "كتابين", "choices": ["كتابين", "كتابًا واحدًا", "ثلاثة كتب"]},
                   {"question": "كم ساعة قرأ؟", "answer": "ثلاث ساعات", "choices": ["ثلاث ساعات", "ساعتين", "خمس ساعات"]}]},
    {"id": "rd_b1_volunteering", "level": "B1", "title": "التطوّع", "topic": "community",
     "arabic": "قرّرت سلمى أن تتطوّع في جمعية تساعد كبار السنّ في حيّها. تزورهم مرّتين في الأسبوع، فتقرأ لهم الصحف وتساعدهم في شراء ما يحتاجون إليه. تقول سلمى إنّ التطوّع علّمها الصبر، وإنّها تشعر بالسعادة عندما ترى ابتسامتهم. وتتمنّى أن يشارك مزيد من الشباب في مثل هذه الأعمال.",
     "english": "Salma decided to volunteer with an association that helps elderly people in her neighbourhood. She visits them twice a week, reads the newspapers to them and helps them buy what they need. Salma says volunteering has taught her patience and that she feels happy when she sees them smile. She hopes more young people will take part in work like this.",
     "questions": [{"question": "من تساعد الجمعية؟", "answer": "كبار السنّ", "choices": ["كبار السنّ", "الأطفال", "الطلاب"]},
                   {"question": "كم مرّة تزورهم سلمى؟", "answer": "مرّتين في الأسبوع", "choices": ["مرّتين في الأسبوع", "كل يوم", "مرّة في الشهر"]},
                   {"question": "ماذا علّم التطوّعُ سلمى؟", "answer": "الصبر", "choices": ["الصبر", "الطبخ", "قيادة السيارة"]}]},
    {"id": "rd_b1_cooking", "level": "B1", "title": "تعلّم الطبخ", "topic": "daily life",
     "arabic": "لم يكن عمر يعرف الطبخ عندما بدأ الدراسة في مدينة بعيدة عن أهله. في البداية كان يأكل في المطاعم كل يوم، لكنّه لاحظ أنّ ذلك مكلف وغير صحّي. لذلك بدأ يشاهد دروسًا قصيرة على الإنترنت، وجرّب أطباقًا بسيطة مثل الأرز بالخضار. واليوم يطبخ لأصدقائه في نهاية كل أسبوع.",
     "english": "Omar did not know how to cook when he started studying in a city far from his family. At first he ate in restaurants every day, but he noticed that this was expensive and unhealthy. So he started watching short lessons online and tried simple dishes such as rice with vegetables. Today he cooks for his friends every weekend.",
     "questions": [{"question": "لماذا توقّف عمر عن الأكل في المطاعم كل يوم؟", "answer": "لأنّ ذلك مكلف وغير صحّي", "choices": ["لأنّ ذلك مكلف وغير صحّي", "لأنّ المطاعم بعيدة", "لأنّ أهله طلبوا ذلك"]},
                   {"question": "كيف تعلّم عمر الطبخ؟", "answer": "من دروس على الإنترنت", "choices": ["من دروس على الإنترنت", "من أمّه", "في مدرسة للطبخ"]},
                   {"question": "متى يطبخ عمر لأصدقائه؟", "answer": "في نهاية كل أسبوع", "choices": ["في نهاية كل أسبوع", "كل يوم", "في الصيف فقط"]}]},
]

WRITING = [
    {"id": "wr_a1_food", "level": "A1", "topic": "food", "prompt": "Write three short sentences about the food you like and don't like.",
     "objective": "Express likes and dislikes with simple sentences.", "grammar_targets": ["أحبّ / لا أحبّ + noun"],
     "vocabulary_targets": ["طعام", "أحبّ", "لا"], "min_words": 8, "example": "أحبّ الأرز والسمك. أحبّ الفواكه أيضًا. لا أحبّ الحليب.",
     "ideas": ["A food you love", "A drink you like", "Something you don't like"]},
    {"id": "wr_a1_today", "level": "A1", "topic": "today", "prompt": "Write three short sentences about today: the day, where you are and the weather.",
     "objective": "Give simple information about the present.", "grammar_targets": ["nominal sentences", "في + place"],
     "vocabulary_targets": ["اليوم", "الجوّ", "البيت"], "min_words": 8, "example": "اليوم يوم الأحد. أنا في البيت. الجوّ جميل.",
     "ideas": ["The day of the week", "Where you are", "The weather"]},
    {"id": "wr_a2_friend", "level": "A2", "topic": "friends", "prompt": "Write a short paragraph describing your best friend: what they look like, what they like and what you do together.",
     "objective": "Describe a person with adjectives and present-tense verbs.", "grammar_targets": ["noun-adjective agreement", "present tense"],
     "vocabulary_targets": ["صديق", "طويل", "يحبّ", "معًا"], "min_words": 25,
     "example": "صديقتي المفضّلة اسمها نور. هي طويلة ولها عينان بنّيّتان. تحبّ الرسم والموسيقى. نذهب معًا إلى الحديقة كل أسبوع، ونتكلّم كثيرًا عن الدراسة والكتب.",
     "ideas": ["Their name", "How they look", "What they like", "What you do together"]},
    {"id": "wr_a2_invitation", "level": "A2", "topic": "invitations", "prompt": "Write a short message inviting a friend to dinner at your home: say the day, the time and what you will cook.",
     "objective": "Write a simple invitation with time expressions and the future.", "grammar_targets": ["سـ + present verb", "time expressions"],
     "vocabulary_targets": ["دعوة", "العشاء", "الساعة"], "min_words": 25,
     "example": "مرحبًا يا سامي، أدعوك إلى العشاء في بيتي يوم الخميس الساعة السابعة مساءً. سأطبخ الأرز بالدجاج وسلطة كبيرة. أرجو أن تأتي مع أخيك. أنتظر ردّك!",
     "ideas": ["The day and time", "The food you will cook", "Who else can come"]},
    {"id": "wr_b1_hobby", "level": "B1", "topic": "hobbies", "prompt": "Write about a hobby you enjoy: when you started it, why you like it and how it has helped you.",
     "objective": "Narrate past events and give reasons in a connected paragraph.", "grammar_targets": ["past and present tense", "لأنّ + clause", "connectors"],
     "vocabulary_targets": ["هواية", "بدأتُ", "ساعدني"], "min_words": 50,
     "example": "هوايتي المفضّلة هي التصوير. بدأتُ التصوير قبل ثلاث سنوات عندما أهداني أبي كاميرا صغيرة. أحبّ هذه الهواية لأنّها تجعلني أنتبه إلى التفاصيل الجميلة حولي، مثل الضوء على البيوت القديمة. كما ساعدتني على التعرّف إلى أصدقاء جدد يحبّون التصوير مثلي، فنخرج معًا في نهاية الأسبوع.",
     "ideas": ["When and how you started", "Why you enjoy it", "What you have learned from it"]},
]

SPEAKING = [
    {"id": "sp_a1_shop", "level": "A1", "scenario": "You are in a small shop.", "prompt": "Ask for a bottle of water, ask the price and say thank you.",
     "expected_elements": ["a request", "a question about the price", "thanks"], "language_objectives": ["أريد ...", "بكم ...؟"],
     "example": "مِنْ فَضْلِكَ، أُرِيدُ زُجَاجَةَ مَاءٍ. بِكَمْ هَذِهِ؟ شُكْرًا جَزِيلًا."},
    {"id": "sp_a2_freetime", "level": "A2", "scenario": "A new friend asks about your free time.", "prompt": "Say what you like doing in your free time and when you do it.",
     "expected_elements": ["one or two activities", "when you do them"], "language_objectives": ["أحبّ + verbal noun", "days and times"],
     "example": "فِي وَقْتِ الفَرَاغِ أُحِبُّ القِرَاءَةَ وَالمَشْيَ. أَقْرَأُ فِي المَسَاءِ، وَأَمْشِي فِي الحَدِيقَةِ يَوْمَ الجُمُعَةِ."},
    {"id": "sp_b1_lost_bag", "level": "B1", "scenario": "You lost your bag at the train station.", "prompt": "Describe the bag, say where and when you lost it, and ask for help.",
     "expected_elements": ["a description of the bag", "where and when", "a request for help"], "language_objectives": ["past tense", "adjectives", "polite requests"],
     "example": "لَوْ سَمَحْتَ، فَقَدْتُ حَقِيبَتِي هُنَا صَبَاحَ اليَوْمِ. هِيَ حَقِيبَةٌ زَرْقَاءُ صَغِيرَةٌ، وَفِيهَا كُتُبِي وَهَاتِفِي. هَلْ يُمْكِنُكَ أَنْ تُسَاعِدَنِي فِي البَحْثِ عَنْهَا؟"},
    {"id": "sp_b2_meeting", "level": "B2", "scenario": "A colleague asks your opinion about moving the weekly meeting online.", "prompt": "Give your opinion with two reasons and suggest a compromise.",
     "expected_elements": ["a clear opinion", "two reasons", "a compromise"], "language_objectives": ["أرى أنّ ...", "connectors", "suggestions"],
     "example": "أَرَى أَنَّ الاِجْتِمَاعَ عَنْ بُعْدٍ فِكْرَةٌ جَيِّدَةٌ، لِأَنَّهُ يُوَفِّرُ وَقْتَ الطَّرِيقِ، وَيُتِيحُ لِلزُّمَلَاءِ فِي الفُرُوعِ الأُخْرَى أَنْ يُشَارِكُوا. لَكِنَّ اللِّقَاءَ وَجْهًا لِوَجْهٍ مُهِمٌّ أَيْضًا، لِذَلِكَ أَقْتَرِحُ أَنْ نَجْتَمِعَ عَنْ بُعْدٍ ثَلَاثَةَ أَسَابِيعَ، وَفِي المَكْتَبِ أُسْبُوعًا وَاحِدًا كُلَّ شَهْرٍ."},
    {"id": "sp_c1_interview", "level": "C1", "scenario": "A job interview.", "prompt": "Describe a challenge you faced at work or university, how you dealt with it and what you learned.",
     "expected_elements": ["the challenge", "the actions you took", "what you learned"], "language_objectives": ["narrative past", "cause and result", "reflection"],
     "example": "فِي السَّنَةِ الأَخِيرَةِ مِنْ دِرَاسَتِي كُلِّفْتُ بِقِيَادَةِ فَرِيقٍ مِنْ خَمْسَةِ طُلَّابٍ لِإِنْجَازِ مَشْرُوعٍ فِي وَقْتٍ قَصِيرٍ، وَكَانَ بَيْنَنَا اخْتِلَافٌ كَبِيرٌ فِي طُرُقِ العَمَلِ. فَاقْتَرَحْتُ أَنْ نُقَسِّمَ المَهَامَّ بِوُضُوحٍ، وَأَنْ نَلْتَقِيَ لِقَاءً قَصِيرًا كُلَّ يَوْمٍ. وَقَدْ أَنْهَيْنَا المَشْرُوعَ فِي مَوْعِدِهِ، وَتَعَلَّمْتُ أَنَّ الاِسْتِمَاعَ إِلَى الآخَرِينَ لَا يَقِلُّ أَهَمِّيَّةً عَنِ التَّخْطِيطِ."},
    {"id": "sp_c2_panel", "level": "C2", "scenario": "You moderate a panel discussion on the future of reading.", "prompt": "Introduce the topic, present two contrasting views fairly and invite the speakers to respond.",
     "expected_elements": ["an introduction", "two contrasting views", "an invitation to respond"], "language_objectives": ["formal register", "balanced argument", "discourse markers"],
     "example": "أَهْلًا بِكُمْ فِي هَذِهِ النَّدْوَةِ الَّتِي نَتَنَاوَلُ فِيهَا مُسْتَقْبَلَ القِرَاءَةِ فِي عَصْرِ الشَّاشَاتِ. يَرَى فَرِيقٌ أَنَّ الكِتَابَ الرَّقْمِيَّ وَسَّعَ دَائِرَةَ القُرَّاءِ وَجَعَلَ المَعْرِفَةَ فِي مُتَنَاوَلِ الجَمِيعِ، فِي حِينِ يَرَى فَرِيقٌ آخَرُ أَنَّ القِرَاءَةَ السَّرِيعَةَ عَلَى الشَّاشَاتِ أَضْعَفَتْ قُدْرَتَنَا عَلَى التَّأَمُّلِ وَالتَّرْكِيزِ. وَأَوَدُّ أَنْ أَبْدَأَ بِضَيْفَتِنَا الأُولَى: إِلَى أَيِّ حَدٍّ تَتَّفِقِينَ مَعَ الرَّأْيِ الثَّانِي؟"},
]

GRAMMAR = [
    {"id": "grammar_a1_demonstratives", "level": "A1", "topic": "demonstratives", "title": "Demonstratives: هذا، هذه، ذلك، تلك",
     "summary": "Use هذا (masculine) and هذه (feminine) for 'this', ذلك and تلك for 'that'.",
     "explanation_en": "Arabic demonstratives agree with the noun in gender. هذا points to something near and masculine, هذه to something near and feminine. ذلك and تلك are the far forms ('that'). Before a noun with ال they mean 'this/that ...': هذا الكتاب 'this book'. Without ال they make a sentence: هذا كتاب 'This is a book'.",
     "explanation_ar": "أسماء الإشارة تطابق الاسم في التذكير والتأنيث: هذا للمذكّر القريب، وهذه للمؤنّث القريب، وذلك للمذكّر البعيد، وتلك للمؤنّث البعيد. «هذا الكتابُ» عبارة، أمّا «هذا كتابٌ» فجملة كاملة.",
     "rules": ["هذا + masculine noun, هذه + feminine noun (most feminine nouns end in ة).", "With ال the demonstrative and noun form a phrase: هذه السيارة 'this car'.", "Without ال they form a complete sentence: هذه سيارة 'This is a car'."],
     "examples": [{"arabic": "هذا بيتٌ كبير.", "english": "This is a big house."}, {"arabic": "هذه المدرسةُ جديدة.", "english": "This school is new."}, {"arabic": "تلك الحديقةُ جميلة.", "english": "That garden is beautiful."}],
     "exceptions": ["Some feminine nouns have no ة, e.g. شمس 'sun': هذه الشمس."],
     "common_mistakes": ["Using هذا with a feminine noun: *هذا السيارة → هذه السيارة.", "Adding ال when the demonstrative should make a sentence: *هذا الكتاب (this book) when you mean هذا كتاب (This is a book)."],
     "exercises": [{"question": "Choose the right word: ___ قلم. (This is a pen.)", "answer": "هذا", "choices": ["هذا", "هذه", "تلك"], "explanation": "قلم is masculine, so it takes هذا."},
                   {"question": "Choose the right word: ___ طاولة. (This is a table.)", "answer": "هذه", "choices": ["هذه", "هذا", "ذلك"], "explanation": "طاولة ends in ة and is feminine, so it takes هذه."},
                   {"question": "Which means 'that car'?", "answer": "تلك السيارة", "choices": ["تلك السيارة", "ذلك السيارة", "هذا السيارة"], "explanation": "سيارة is feminine and far: تلك."},
                   {"question": "Which is a complete sentence ('This is a book')?", "answer": "هذا كتاب", "choices": ["هذا كتاب", "هذا الكتاب", "كتاب هذا الكتاب"], "explanation": "Without ال, هذا + noun is a full sentence."}],
     "cefr_justification": "Pointing at people and things is one of the first communicative needs at A1."},
    {"id": "grammar_a2_adjectives", "level": "A2", "topic": "adjective_agreement", "title": "Noun–adjective agreement (الصفة)",
     "summary": "An adjective comes after its noun and copies its gender, number and definiteness.",
     "explanation_en": "In Arabic the adjective follows the noun and agrees with it in gender (masculine/feminine), number, definiteness (with or without ال) and case. بيت كبير 'a big house', البيت الكبير 'the big house', مدينة كبيرة 'a big city'. Plurals of things (non-human plurals) take a feminine singular adjective: كتب جديدة 'new books'.",
     "explanation_ar": "الصفة تأتي بعد الموصوف وتطابقه في التذكير والتأنيث والإفراد والتثنية والجمع والتعريف والتنكير والإعراب. وجمع غير العاقل يوصف بالمفرد المؤنّث: كتبٌ جديدةٌ.",
     "rules": ["The adjective follows the noun.", "If the noun has ال, the adjective has ال too: الطالب المجتهد.", "Feminine noun → feminine adjective: سيارة سريعة.", "Non-human plurals take a feminine singular adjective: بيوت قديمة."],
     "examples": [{"arabic": "قرأتُ كتابًا مفيدًا.", "english": "I read a useful book."}, {"arabic": "البنتُ الصغيرةُ في الحديقة.", "english": "The little girl is in the garden."}, {"arabic": "في المدينة شوارعُ واسعةٌ.", "english": "The city has wide streets."}],
     "exceptions": ["Some adjectives for colours and defects have special feminine forms: أحمر → حمراء."],
     "common_mistakes": ["Leaving out ال on the adjective: *البيت كبير means 'The house is big' (a sentence), not 'the big house'.", "Using a masculine adjective after a feminine noun: *مدينة كبير → مدينة كبيرة."],
     "exercises": [{"question": "Choose the correct phrase: 'the new car'.", "answer": "السيارة الجديدة", "choices": ["السيارة الجديدة", "السيارة جديدة", "سيارة الجديدة"], "explanation": "Both noun and adjective need ال, and the adjective is feminine."},
                   {"question": "Complete: هذا طالبٌ ___ . (hard-working)", "answer": "مجتهدٌ", "choices": ["مجتهدٌ", "مجتهدةٌ", "المجتهد"], "explanation": "طالب is masculine and indefinite, so the adjective is too."},
                   {"question": "Choose the correct phrase: 'old houses'.", "answer": "بيوت قديمة", "choices": ["بيوت قديمة", "بيوت قديمون", "بيوت قديم"], "explanation": "Non-human plurals take a feminine singular adjective."},
                   {"question": "What does البيت كبير mean?", "answer": "The house is big.", "choices": ["The house is big.", "the big house", "a big house"], "explanation": "Definite noun + indefinite adjective makes a sentence."}],
     "cefr_justification": "Describing people, places and things with agreeing adjectives is expected at A2."},
    {"id": "grammar_b1_future", "level": "B1", "topic": "future", "title": "The future: سـ / سوف, and لن",
     "summary": "Put سـ or سوف before a present verb for the future; use لن + subjunctive to negate it.",
     "explanation_en": "Arabic has no separate future verb form. The future is the present verb with سـ (near future, attached) or سوف (often more distant or emphatic): سأسافر غدًا 'I will travel tomorrow'. To negate the future use لن followed by the subjunctive (the final vowel becomes a fatha, and the ن of -ون / -ين endings drops): لن أسافرَ 'I will not travel', لن يذهبوا 'they will not go'.",
     "explanation_ar": "يدلّ المضارع على المستقبل إذا سبقته السين أو سوف: سأسافرُ غدًا، سوف أزورك. ويُنفى المستقبل بـ«لن» التي تنصب المضارع: لن أسافرَ، لن يذهبوا.",
     "rules": ["سـ is written attached to the verb: سأكتب، ستدرس.", "سوف is a separate word: سوف نرى.", "Negative future: لن + subjunctive (no سـ): لن أكتبَ.", "لن removes the ن of the five verbs: يكتبون → لن يكتبوا."],
     "examples": [{"arabic": "سأزور جدّتي يوم الجمعة.", "english": "I will visit my grandmother on Friday."}, {"arabic": "سوف تتحسّن لغتك مع التدريب.", "english": "Your language will improve with practice."}, {"arabic": "لن نتأخّرَ عن الموعد.", "english": "We will not be late for the appointment."}],
     "exceptions": [],
     "common_mistakes": ["Combining لن with سـ: *لن سأذهب → لن أذهبَ.", "Keeping the ن after لن: *لن يذهبون → لن يذهبوا."],
     "exercises": [{"question": "Choose the correct future: 'I will study tonight.'", "answer": "سأدرس الليلة.", "choices": ["سأدرس الليلة.", "درستُ الليلة.", "لن سأدرس الليلة."], "explanation": "سـ + present verb expresses the future."},
                   {"question": "Negate: سأسافر غدًا.", "answer": "لن أسافرَ غدًا.", "choices": ["لن أسافرَ غدًا.", "لا سأسافر غدًا.", "لن سأسافر غدًا."], "explanation": "لن replaces سـ and puts the verb in the subjunctive."},
                   {"question": "Choose the correct form: الطلاب لن ___ . (go)", "answer": "يذهبوا", "choices": ["يذهبوا", "يذهبون", "ذهبوا"], "explanation": "لن drops the ن of يذهبون."},
                   {"question": "Which word is written as a separate word before the verb?", "answer": "سوف", "choices": ["سوف", "سـ", "لم"], "explanation": "سوف is separate; سـ is attached."}],
     "cefr_justification": "Talking about plans and intentions, including negative ones, is a B1 descriptor."},
    {"id": "grammar_b2_verb_agreement", "level": "B2", "topic": "verb_subject_agreement", "title": "Verb–subject agreement in the verbal sentence",
     "summary": "A verb before its subject stays singular; after the subject it agrees fully.",
     "explanation_en": "In a verbal sentence (verb first), the verb agrees with the subject in gender but stays singular even if the subject is dual or plural: حضر الطلابُ 'the students came', حضرت الطالباتُ 'the female students came'. When the subject comes first (nominal sentence), the verb agrees in number too: الطلابُ حضروا.",
     "explanation_ar": "إذا تقدّم الفعل على الفاعل لزم الإفراد مع المطابقة في التذكير والتأنيث: حضر الطلابُ، حضرت الطالباتُ. وإذا تقدّم الاسم طابقه الفعل في العدد أيضًا: الطلابُ حضروا، الطالباتُ حضرنَ.",
     "rules": ["Verb before a plural subject: singular verb, matching gender (نجح اللاعبون).", "Feminine subject → feminine verb with ت: سافرت المعلّمات.", "Subject before the verb: full agreement (اللاعبون نجحوا)."],
     "examples": [{"arabic": "وصل الضيوفُ مبكّرين.", "english": "The guests arrived early."}, {"arabic": "شاركت الطالباتُ في المسابقة.", "english": "The female students took part in the competition."}, {"arabic": "المهندسون أنهوا المشروع.", "english": "The engineers finished the project."}],
     "exceptions": ["With non-human plurals the verb is usually feminine singular: انتهت الدروسُ."],
     "common_mistakes": ["Plural verb before a plural subject: *حضروا الطلابُ → حضر الطلابُ.", "Forgetting the feminine ت on a verb before a feminine subject: *حضر المعلّمات → حضرت المعلّمات."],
     "exercises": [{"question": "Choose the correct sentence: 'The players won.'", "answer": "فاز اللاعبون.", "choices": ["فاز اللاعبون.", "فازوا اللاعبون.", "فازت اللاعبون."], "explanation": "A verb before its subject stays singular and masculine here."},
                   {"question": "Complete: ___ المعلّمات إلى الرحلة. (went)", "answer": "ذهبت", "choices": ["ذهبت", "ذهبن", "ذهب"], "explanation": "Verb first + feminine subject: feminine singular verb."},
                   {"question": "Complete: الطلاب ___ الامتحان. (passed)", "answer": "نجحوا في", "choices": ["نجحوا في", "نجح في", "نجحت في"], "explanation": "Subject first: the verb agrees in number (plural)."},
                   {"question": "Choose the correct sentence: 'The lessons ended.'", "answer": "انتهت الدروسُ.", "choices": ["انتهت الدروسُ.", "انتهوا الدروسُ.", "انتهين الدروسُ."], "explanation": "Non-human plurals usually take a feminine singular verb."}],
     "cefr_justification": "Accurate agreement in varied word orders is part of B2 grammatical control."},
    {"id": "grammar_c1_masdar", "level": "C1", "topic": "verbal_noun", "title": "The verbal noun (المصدر)",
     "summary": "The masdar names the action itself (كتابة 'writing') and lets you build compact, formal sentences.",
     "explanation_en": "Every verb has a verbal noun (masdar) that names the action: كتب → كتابة 'writing', درس → دراسة 'studying', استخدم → استخدام 'use'. Masdars of the derived verb forms are predictable (تفعيل، مفاعلة، إفعال، تفعّل، افتعال، استفعال). Formal Arabic often replaces أن + verb with a masdar: أريد أن أتعلّم = أريد التعلّم. A masdar can take an object like a verb: استخدامُ الهاتفِ 'using the phone'.",
     "explanation_ar": "المصدر اسم يدلّ على الحدث مجرّدًا من الزمن: كتابة، دراسة، استخدام. ومصادر الأفعال المزيدة قياسية: تفعيل، مفاعلة، إفعال، تفعُّل، افتعال، استفعال. ويحلّ المصدر في الأسلوب الرسمي محلّ «أن والفعل»: يجب أن نحافظ على البيئة ← يجب الحفاظ على البيئة.",
     "rules": ["Form II فعّل → تفعيل (درّب → تدريب).", "Form IV أفعل → إفعال (أعلن → إعلان).", "Form X استفعل → استفعال (استخدم → استخدام).", "أن + verb can often become a masdar: من المهمّ أن نقرأ → من المهمّ القراءة."],
     "examples": [{"arabic": "يساعد التدريبُ المنتظم على التقدّم.", "english": "Regular training helps progress."}, {"arabic": "تمّ إعلانُ النتائج صباح اليوم.", "english": "The results were announced this morning."}, {"arabic": "يجب الحفاظُ على الموارد الطبيعية.", "english": "Natural resources must be preserved."}],
     "exceptions": ["Form I masdars are not predictable and must be learned: ذهب → ذهاب، نام → نوم."],
     "common_mistakes": ["Using a Form I pattern for a derived verb: *استخدامة → استخدام.", "Translating 'to + verb' with a past verb instead of a masdar: *يجب حافظنا على البيئة → يجب الحفاظ على البيئة."],
     "exercises": [{"question": "What is the masdar of استقبل (to receive)?", "answer": "استقبال", "choices": ["استقبال", "تقبيل", "قبول"], "explanation": "Form X استفعل → استفعال."},
                   {"question": "What is the masdar of علّم (to teach)?", "answer": "تعليم", "choices": ["تعليم", "علم", "إعلام"], "explanation": "Form II فعّل → تفعيل."},
                   {"question": "Rewrite with a masdar: من الضروري أن نحمي البيئة.", "answer": "من الضروري حمايةُ البيئة.", "choices": ["من الضروري حمايةُ البيئة.", "من الضروري يحمي البيئة.", "من الضروري محمي البيئة."], "explanation": "أن + verb becomes the masdar حماية followed by its object."},
                   {"question": "What is the masdar of أصلح (to repair)?", "answer": "إصلاح", "choices": ["إصلاح", "صلاح", "تصليح"], "explanation": "Form IV أفعل → إفعال (تصليح is the masdar of Form II صلّح)."}],
     "cefr_justification": "Nominal, masdar-based style is typical of the formal texts C1 learners read and write."},
    {"id": "grammar_c2_tamyiz", "level": "C2", "topic": "specification", "title": "Specification (التمييز)",
     "summary": "The tamyiz is an indefinite accusative noun that clarifies what a number, measure or vague statement refers to.",
     "explanation_en": "The tamyiz removes ambiguity. After numbers 11–99 it is an indefinite singular in the accusative: عشرون طالبًا. After measures and quantities: اشتريتُ كيلو تفاحًا. It also specifies the respect in which something is said, especially after comparatives and verbs of increase: هو أكثرُ منّي خبرةً 'he has more experience than me', ازداد الطالبُ علمًا.",
     "explanation_ar": "التمييز اسم نكرة منصوب يُزيل الإبهام عن ذات أو نسبة. فتمييز الذات يأتي بعد العدد والمقادير: قرأتُ خمسةَ عشرَ كتابًا، اشتريتُ لترًا ماءً. وتمييز النسبة يوضّح جهة الحكم: محمّدٌ أحسنُ منك خُلُقًا، طاب المكانُ هواءً.",
     "rules": ["After 11–99: singular, indefinite, accusative (ثلاثون كتابًا).", "After measures: اشتريتُ مترًا قماشًا، شربتُ كوبًا حليبًا.", "After a comparative to say 'in what respect': أكبرُ سنًّا، أوسعُ علمًا.", "The tamyiz is always indefinite."],
     "examples": [{"arabic": "حضر المؤتمرَ خمسةٌ وعشرون باحثًا.", "english": "Twenty-five researchers attended the conference."}, {"arabic": "هذه المدينة أكثرُ سكّانًا من العاصمة.", "english": "This city has more inhabitants than the capital."}, {"arabic": "امتلأ القلبُ سرورًا.", "english": "The heart filled with joy."}],
     "exceptions": ["After 3–10 and after 100/1000 the counted noun is a genitive (إضافة), not a tamyiz: ثلاثةُ كتبٍ، مئةُ كتابٍ."],
     "common_mistakes": ["Using a plural after 11–99: *عشرون طلابًا → عشرون طالبًا.", "Making the tamyiz definite: *أكثر منّي الخبرةَ → أكثر منّي خبرةً."],
     "exercises": [{"question": "Complete: في القاعة أربعون ___ . (student)", "answer": "طالبًا", "choices": ["طالبًا", "طلابًا", "طالبٍ"], "explanation": "After 11–99 the tamyiz is singular, indefinite and accusative."},
                   {"question": "Complete: أخي أكبرُ منّي ___ . (in age)", "answer": "سنًّا", "choices": ["سنًّا", "السنَّ", "سنٌّ"], "explanation": "After a comparative the tamyiz is indefinite accusative."},
                   {"question": "Which sentence uses a tamyiz?", "answer": "اشتريتُ لترًا حليبًا.", "choices": ["اشتريتُ لترًا حليبًا.", "اشتريتُ الحليبَ.", "شربتُ حليبًا باردًا."], "explanation": "حليبًا specifies the measure لترًا."},
                   {"question": "Why is كتبٍ genitive in ثلاثةُ كتبٍ?", "answer": "After 3–10 the noun is in an إضافة, not a tamyiz.", "choices": ["After 3–10 the noun is in an إضافة, not a tamyiz.", "Because كتب is a tamyiz.", "Because it is the subject."], "explanation": "Numbers 3–10 are followed by a genitive plural."}],
     "cefr_justification": "Fine control of case-marked constructions like the tamyiz is characteristic of C2 written accuracy."},
]


def add(path: Path, items: list, key: str | None = None) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    target = data[key] if key else data
    existing = {item["id"] for item in target}
    new = [item for item in items if item["id"] not in existing]
    target.extend(new)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return len(new)


if __name__ == "__main__":
    print("reading passages:", add(TEAM / "reading_passages.json", READING))
    print("writing prompts:", add(TEAM / "writing_prompts.json", WRITING, "prompts"))
    print("speaking scenarios:", add(TEAM / "speaking_scenarios.json", SPEAKING, "scenarios"))
    print("grammar topics:", add(TEAM / "grammar_topics.json", GRAMMAR))
