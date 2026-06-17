"""
Bilingual UI strings (English / Arabic).
Use tr("key") from core.i18n.
"""

STRINGS: dict[str, dict[str, str]] = {
    "app_title": {"en": "ONIX — Desktop Intelligence", "ar": "أونيكس — مركز الاستخبارات"},
    "nota": {"en": "Nota", "ar": "نوتا"},
    "search": {"en": "Search", "ar": "بحث"},
    "agents": {"en": "Agents", "ar": "الوكلاء"},
    "pipeline_composer": {"en": "Pipeline Composer", "ar": "منشئ الأنابيب"},
    "run_pipeline": {"en": "Run Wired Pipeline", "ar": "تشغيل الأنبوب المربوط"},
    "save_pipeline": {"en": "Save Pipeline", "ar": "حفظ الأنبوب"},
    "add_step": {"en": "Add Step", "ar": "إضافة خطوة"},
    "remove_step": {"en": "Remove Step", "ar": "حذف خطوة"},
    "move_up": {"en": "Move Up", "ar": "تحريك لأعلى"},
    "move_down": {"en": "Move Down", "ar": "تحريك لأسفل"},
    "target_query": {"en": "Target / URL / Path", "ar": "الهدف / الرابط / المسار"},
    "input_manual": {"en": "Manual input", "ar": "إدخال يدوي"},
    "input_previous": {"en": "Previous step output", "ar": "مخرجات الخطوة السابقة"},
    "input_nota": {"en": "Pinned Nota item", "ar": "عنصر مثبت في نوتا"},
    "no_auto_run": {
        "en": "Nothing runs until you wire steps and click Run.",
        "ar": "لا يعمل شيء حتى تربط الخطوات وتضغط تشغيل.",
    },
    "local_models_only": {
        "en": "Local / free models only — no paid API required.",
        "ar": "نماذج محلية مجانية فقط — بدون API مدفوع.",
    },
    "video_segments": {"en": "Video segment analysis", "ar": "تحليل قطع الفيديو"},
    "egypt_focus": {"en": "Egypt-focused sources prioritized", "ar": "مصادر مصرية بأولوية"},
}
