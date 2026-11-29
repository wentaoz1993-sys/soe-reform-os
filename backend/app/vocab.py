CASE_STATUS = {
    "active": "进行中",
    "pending": "待报",
    "closed": "已办结",
    "shelved": "搁置",
}

ITEM_STATUS = {
    "open": "未完成",
    "done": "已完成",
}

SENSITIVITY = {
    "unset": "未标明",
    "non_sensitive": "非敏感",
    "sensitive": "敏感",
}

SENSITIVITY_REASON = {
    "internal": "内部文件",
    "business": "经营数据",
    "reform": "改革材料",
    "other": "其他",
}

DOC_KIND = {
    "request": "请示",
    "report": "报告",
    "briefing": "汇报",
    "speech": "讲话",
    "summary": "总结",
    "plan": "方案",
    "minutes": "纪要",
    "other": "其他",
}

MATERIAL_KIND = {
    "basis": "依据",
    "data": "数据",
    "policy": "政策",
    "incoming": "来稿",
    "other": "其他",
}

TRAINING_TYPE = {
    "ask": "追问",
    "rehearse": "预演",
    "review": "复盘",
}

TRAINING_STATUS = {
    "open": "进行中",
    "done": "已完成",
}

USAGE_TYPES = (
    "app_open",
    "case_open",
    "draft_open",
    "version_kept",
    "export_done",
    "training_completed",
)

CLIENT_USAGE_TYPES = ("app_open", "case_open", "draft_open")

AI_PURPOSES = ("ask", "rehearse", "review", "draft")
