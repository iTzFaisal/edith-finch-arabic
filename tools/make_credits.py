"""text/en.json credits_* -> text/ar_04_credits.json: roles in Arabic, people's names stay as they are

Roles are written as departments, not job titles, so nobody's gender is guessed."""
import json
import re
from pathlib import Path

ROLES = {
    "Creative Director": "الإدارة الإبداعية", "Technical Director": "الإدارة التقنية",
    "Lead Technical Artist": "رئاسة الفن التقني", "Lead Artist": "رئاسة الفن", "Lead Designer": "رئاسة التصميم",
    "Technical Designer": "التصميم التقني", "Technical Designers": "التصميم التقني",
    "Designer / Programmer": "التصميم والبرمجة", "Designer/Programmer": "التصميم والبرمجة",
    "Gameplay Programmer": "برمجة أسلوب اللعب", "Engineer": "الهندسة البرمجية", "Programmer": "البرمجة",
    "Programmers": "البرمجة", "Lead Programmer": "رئاسة البرمجة", "Animator": "التحريك",
    "Environment Artist": "فن البيئات", "Environment Artists": "فن البيئات", "2D Artist": "الرسم ثنائي الأبعاد",
    "Concept Artist": "الفن التصوري", "Character Artist": "فن الشخصيات", "Producer": "الإنتاج",
    "Producers": "الإنتاج", "Lead Sound Designer": "رئاسة تصميم الصوت", "Additional Sound Design": "تصميم صوت إضافي",
    "Additional Sound Recording": "تسجيل صوت إضافي", "Composer": "التأليف الموسيقي",
    "Music Supervisor": "الإشراف الموسيقي", "Voice Casting Services": "اختيار الممثلين الصوتيين",
    "Voice Over Recording": "تسجيل الأصوات", "Voice Actors": "التمثيل الصوتي",
    "Design Consultant": "استشارات التصميم", "Barbara Finch Comic Artist": "رسم قصة باربرا فينش المصورة",
    "Additional VFX": "مؤثرات بصرية إضافية", "Translation Services": "خدمات الترجمة",
    "Clearances": "حقوق الاستخدام", "Additional Art": "فن إضافي", "Additional Rigging": "هيكلة إضافية للشخصيات",
    "Additional Animation": "تحريك إضافي", "Additional Programming": "برمجة إضافية", "Written By": "الكتابة",
    "Additional Writing": "كتابة إضافية", "Story Consultants": "استشارات القصة", "QA Lead": "رئاسة ضمان الجودة",
    "QA Engineers": "ضمان الجودة", "Project Manager": "إدارة المشروع", "Team Managers": "إدارة الفريق",
    "Lead Testers": "رئاسة الاختبار", "Testers": "الاختبار", "Compatibility Lead": "رئاسة اختبار التوافق",
    "Compatibility Testers": "اختبار التوافق", "Playtesters": "تجربة اللعب", "Special Thanks": "شكر خاص",
    "Annapurna Special Thanks": "شكر خاص من Annapurna",
    "Audio + Unlockables Programmer": "برمجة الصوت والمحتوى الإضافي",
    "Everyone at Annapurna Pictures": "كل العاملين في Annapurna Pictures",
    "Milton’s Tower Composed by Joel Corelitz": "تأليف موسيقى برج ميلتون: Joel Corelitz",
    "Arranged by Jeff Russo": "توزيع: Jeff Russo",
    "Unreal® Engine, Copyright 1998 – 2017, Epic Games, Inc. All rights reserved.":
        "Unreal® Engine, Copyright 1998 – 2017, Epic Games, Inc. جميع الحقوق محفوظة.",
}
PARTS = {"Edith": "إديث", "Molly": "مولي", "Young Sam": "سام الصغير", "Barbara": "باربرا", "Rick": "ريك",
         "Old Jack": "جاك العجوز", "Walter": "والتر", "Sam": "سام", "Young Dawn": "داون الصغيرة", "Kay": "كاي",
         "Dawn": "داون", "Dr. Emily Nuth": "د. إميلي نوث", "Edie": "إيدي"}
WHOLE = {
    "credits_giantsparrow": "قصة من Giant Sparrow",
    "credits_dedication": "إلى Shirley Dallas\r(1948-2013)",
    "credits_thanks": "شكر خاص\rKevin Herrera, Dino Patti, Hokyo Lim, Jim Shepard\r\r"
                      "لم تكن هذه اللعبة لتوجد لولا دعم SIEA و Santa Monica Studio، مع شكر خاص إلى:\r"
                      "Shannon Studstill, Yumi Yang, Eric Smolikowski, Josh Hobson, Eric Fong, Chad Cox, "
                      "Monty Mudd, Sam Bird, Chacko Sonny, Ariel Angelotti",
}


def line(s):
    s = s.strip()
    if s in ROLES:
        return ROLES[s]
    m = re.fullmatch(r"(.+?) - (.+)", s)
    if m and m[1] in PARTS:
        return f"{PARTS[m[1]]}: {m[2]}"
    m = re.fullmatch(r"([^,]+), (.+)", s)
    if m and m[2] in ROLES:
        return f"{m[1]}، {ROLES[m[2]]}"
    return s


en = json.loads(Path("text/en.json").read_text(encoding="utf-8"))
out = {}
for k, v in en.items():
    if k in WHOLE:
        out[k] = WHOLE[k]
    elif "credits" in k and k != "maps/menu/credits21_room8studio":
        t = "\r".join(line(x) for x in re.split(r"\r\n|\r", v))
        if re.search("[\u0600-\u06ff]", t):
            out[k] = t
Path("text/ar_04_credits.json").write_text(json.dumps(out, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
print(len(out), "credits texts")
