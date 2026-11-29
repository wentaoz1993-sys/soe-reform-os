export const CASE_STATUSES = [
  ["active", "进行中"],
  ["pending", "待报"],
  ["closed", "已办结"],
  ["shelved", "搁置"],
] as const;

export const DOC_KINDS = [
  ["request", "请示"],
  ["report", "报告"],
  ["briefing", "汇报"],
  ["speech", "讲话"],
  ["summary", "总结"],
  ["plan", "方案"],
  ["minutes", "纪要"],
  ["other", "其他"],
] as const;

export const MATERIAL_KINDS = [
  ["basis", "依据"],
  ["data", "数据"],
  ["policy", "政策"],
  ["incoming", "来稿"],
  ["other", "其他"],
] as const;

export const REASONS = [
  ["internal", "内部文件"],
  ["business", "经营数据"],
  ["reform", "改革材料"],
  ["other", "其他"],
] as const;

export const SUGGEST: Record<string, string> = { ask: "追问", rehearse: "预演", review: "复盘" };

export function formatDay(iso: string) {
  const [year, month, day] = iso.split("-").map(Number);
  const date = new Date(year, (month || 1) - 1, day || 1);
  return `${month}月${day}日 · 星期${"日一二三四五六"[date.getDay()]}`;
}

export function shortDay(iso: string | null) {
  if (!iso) return "未排期";
  const [, month, day] = iso.split("-");
  return `${Number(month)}月${Number(day)}日`;
}

export function messageOf(error: unknown) {
  return error instanceof Error ? error.message : "没有完成";
}
