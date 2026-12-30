#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
九分手自检校验.py —— 提示词结构硬指标初筛工具（零第三方依赖，Python 3.8+）

【它是什么】
把提示词结构里的“硬指标”做成可机械复跑的命令行检查：
- research 模式（默认）：研究分析 / 行业调研 / 策略判断类提示词的「8 模块 + 3 灵魂」9 分自检卡。
- general 模式：通用指令型 / 交互协议型 / 简洁提示词的结构初筛（5 项），不查头衔、不硬要反共识和仪表盘。

【它不是什么（重要边界）】
- 它只查“结构上有没有写”，查不了“内容是不是真知灼见”。9/9 通过不等于提示词业务判断正确。
- 严禁拿 research 模式去硬扣简洁提示词的分（例如要求客服话术提示词必须有“反共识卖点”），
  这正是本仓库《提示词体检与压测员》强调的“标准分流”原则。非研究类提示词请用 --preset general。

【用法示例】
  python 工具脚本/九分手自检校验.py 提示词成品/Linux新手老师·系统提示词.md
  python 工具脚本/九分手自检校验.py --preset general 提示词成品/需求对齐顾问·系统提示词.md
  python 工具脚本/九分手自检校验.py --json 提示词成品/*.md
  python 工具脚本/九分手自检校验.py --pass-score 8 你的提示词.md

【退出码】
  0 = 所有文件均达到通过线
  1 = 至少一个文件未达到通过线（可用于 CI 卡关）
  2 = 文件不存在、读取失败等参数/IO 错误
"""

import argparse
import glob
import json
import os
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


def normalize(text: str) -> str:
    """统一中英文引号、破折号与冒号，避免标点差异造成误报。"""
    table = str.maketrans({
        "“": '"', "”": '"', "„": '"', "‟": '"',
        "‘": "'", "’": "'", "＇": "'",
        "：": ":",
    })
    return text.translate(table)


def extract_skeleton_section(text: str) -> str:
    m = re.search(r"(?m)^##+ .*输出骨架.*$", text)
    if not m:
        return ""
    rest = text[m.end():]
    nxt = re.search(r"(?m)^## ", rest)
    return rest[:nxt.start()] if nxt else rest


def find_missing_example_blocks(section: str) -> list:
    """检查输出骨架中每个三级/四级标题块（含其子块正文）是否带范式例句。"""
    if not section:
        return ["未找到标题含“输出骨架”的二级章节"]
    headings = list(re.finditer(r"(?m)^(#{3,4}) (.*)$", section))
    if not headings:
        return ["输出骨架章节下未找到三级或四级小节标题"]
    missing = []
    for i, h in enumerate(headings):
        lvl = len(h.group(1))
        end = len(section)
        for h2 in headings[i + 1:]:
            if len(h2.group(1)) <= lvl:
                end = h2.start()
                break
        body = section[h.end():end]
        # 支持 “例：” “例（” “例(” 三种写法
        if not re.search(r"例\s*[:(（：]", body):
            missing.append(h.group(2).strip())
    return missing


def check_research(text: str) -> dict:
    n = normalize(text)
    items = []

    # 1. 角色封装：N>=10 年 + 机构/平台背景 + 调性/拒绝平庸
    years = [y for y in (int(x) for x in re.findall(r"(\d+)\s*年", n)) if 5 <= y <= 50]
    has_senior_years = any(y >= 10 for y in years)
    has_org = bool(re.search(r"麦肯锡|BCG|贝恩|IBM|埃森哲|德勤|波士顿|微软|谷歌|顶级|头部|知名|研究院|智库|实验室", n))
    has_tone = "拒绝" in n or "调性" in n
    ok1 = has_senior_years and has_org and has_tone
    items.append({
        "id": 1,
        "name": "模块1 角色封装（≥10年年限 + 机构背景 + 鲜明调性）",
        "passed": ok1,
        "detail": f"年限检出={sorted(set(y for y in years if y >= 5))[:5]}，机构背景={has_org}，调性约束={has_tone}",
    })

    # 2. 使命差异化：使命说明 + 至少 2 条反共识句式
    anti_count = n.count("不是偶然,而是") + n.count("不是偶然，而是")
    ok2 = "使命" in n and anti_count >= 2
    items.append({
        "id": 2,
        "name": "模块2 使命差异化（使命章节 + ≥2 条“不是偶然，而是…”反共识判断）",
        "passed": ok2,
        "detail": f"反共识句式命中 {anti_count} 处（要求 ≥2），含使命说明={'使命' in n}",
    })

    # 3. 输入接口：{变量} + 对标对象 + 核心诉求 + 自动匹配/默认规则
    has_var = bool(re.search(r"\{[^{}\n]{1,40}\}", text))
    has_bench = "对标" in n
    has_goal = "核心诉求" in n
    has_rule = "自动匹配" in n
    ok3 = has_var and has_bench and has_goal and has_rule
    items.append({
        "id": 3,
        "name": "模块3 输入接口（{变量}占位 + 对标对象 + 核心诉求 + 自动匹配规则）",
        "passed": ok3,
        "detail": f"{{变量}}={has_var}，对标={has_bench}，核心诉求={has_goal}，自动匹配={has_rule}",
    })

    # 4. 输出骨架：有骨架章节且各小节带“例：”
    sec = extract_skeleton_section(text)
    missing_ex = find_missing_example_blocks(sec)
    ok4 = len(missing_ex) == 0
    items.append({
        "id": 4,
        "name": "模块4 输出骨架（分章/分模式，且每个小节配“例：”锁死信息密度）",
        "passed": ok4,
        "detail": "全部小节含例句" if ok4 else f"缺少例句的小节: {missing_ex}",
    })

    # 5. 语言风格：拒绝“正确但平庸” + 人物传记式类比
    has_refuse = '拒绝"正确但平庸"' in n or "拒绝正确但平庸" in n
    has_bio = "像人物传记" in n or "人物传记式" in n
    ok5 = has_refuse and has_bio
    items.append({
        "id": 5,
        "name": "模块5 语言风格（拒绝“正确但平庸” + 人物传记式类比）",
        "passed": ok5,
        "detail": f"拒绝平庸={has_refuse}，人物传记类比={has_bio}",
    })

    # 6. 指标规范：仪表盘 + 7–9 指标口径 + 趋势/状态 + 毒辣解读
    has_dash = "仪表盘" in n
    has_79 = bool(re.search(r"7\s*[–—\-~～]\s*9", n))
    has_trend = ("趋势" in n or "状态" in n) and ("↑" in n and "↓" in n)
    has_sharp = "毒辣解读" in n
    ok6 = has_dash and has_79 and has_trend and has_sharp
    items.append({
        "id": 6,
        "name": "模块6 指标规范（7–9 指标仪表盘 + 趋势/状态箭头 + 毒辣解读）",
        "passed": ok6,
        "detail": f"仪表盘={has_dash}，7–9口径={has_79}，趋势/箭头={has_trend}，毒辣解读={has_sharp}",
    })

    # 7. 决策框架：Buy/Hold/Sell + 触发条件 + 动作
    bhs = all(k in n for k in ("Buy", "Hold", "Sell"))
    ok7 = bhs and "触发条件" in n and "动作" in n
    items.append({
        "id": 7,
        "name": "模块7 决策框架（Buy / Hold / Sell 三级判断 + 触发条件 + 明确动作）",
        "passed": ok7,
        "detail": f"三级判断={bhs}，触发条件={'触发条件' in n}，动作={'动作' in n}",
    })

    # 8. 量级边界：明确字数区间（含弹性区间写法）
    ranges = re.findall(r"\d{3,5}\s*[–—\-~～]\s*\d{3,5}\s*字", n)
    ok8 = len(ranges) >= 1 and ("字数" in n or "量级" in n or "边界" in n)
    items.append({
        "id": 8,
        "name": "模块8 量级边界（明确字数区间与弹性）",
        "passed": ok8,
        "detail": f"检出字数区间示例={ranges[:4]}",
    })

    # 9. 三大灵魂：反共识、指标化、决策化同时落地
    s_anti = anti_count >= 2 and ("反共识" in n or "非共识" in n)
    s_metric = has_dash and has_sharp and bool(re.search(r"率|占比|比例|数量|数值", n))
    s_decide = bhs and "触发条件" in n
    ok9 = s_anti and s_metric and s_decide
    items.append({
        "id": 9,
        "name": "3 灵魂齐备（反共识敢下判断 / 指标化绑证据 / 决策化给裁决）",
        "passed": ok9,
        "detail": f"反共识={s_anti}，指标化={s_metric}，决策化={s_decide}",
    })

    score = sum(1 for it in items if it["passed"])
    return {"preset": "research", "full_score": 9, "score": score, "items": items}


def check_general(text: str) -> dict:
    """通用结构初筛（5 项）：适用于指令型、客服型、教学型、代码型、交互协议型提示词。"""
    n = normalize(text)
    items = []

    # G1 角色或核心任务一句话可定位
    ok1 = ("角色" in n or "你是" in n or "你的职责" in n or "核心使命" in n) and ("任务" in n or "使命" in n or "职责" in n or "目标" in n)
    items.append({
        "id": 1,
        "name": "G1 角色/任务锚点（有清晰角色或一句话核心任务）",
        "passed": ok1,
        "detail": "已检出角色/任务表述" if ok1 else "未检出明确“你是…”角色或核心任务表述",
    })

    # G2 输入边界：要么用 {变量}/明确占位说明输入，要么明确写清用户直接输入什么
    has_var = bool(re.search(r"\{[^{}\n]{1,40}\}", text)) or any(k in n for k in ("输入", "用户需求", "用户给你", "用户提供", "用户发来"))
    has_default = any(k in n for k in ("默认", "未提供", "未填", "缺省", "占位"))
    ok2 = has_var and has_default
    items.append({
        "id": 2,
        "name": "G2 输入接口与缺省规则（说明接收什么输入 + 用户没给全时怎么处理）",
        "passed": ok2,
        "detail": f"输入说明={has_var}，默认/未填处理={has_default}",
    })

    # G3 输出格式可控（明确结构/章节/字段/表格/模板之一）
    ok3 = any(k in n for k in ("输出格式", "输出骨架", "固定", "表格", "结构", "章节", "模板")) and ("列" in n or "章" in n or "格式" in n or "结构" in n)
    items.append({
        "id": 3,
        "name": "G3 输出格式可控（指定章节、字段、表格列名或结构模板）",
        "passed": ok3,
        "detail": "已检出结构约束" if ok3 else "未检出明确的输出结构/字段约束",
    })

    # G4 边界与防幻觉/异常兜底（禁区、不做、异常处理、不确定标注至少两类）
    b1 = any(k in n for k in ("禁止", "严禁", "不得", "不做什么", "排除项", "红线", "铁律"))
    b2 = any(k in n for k in ("异常", "报错", "失败", "兜底", "不确定", "无法", "不知道", "待确认", "风险"))
    ok4 = b1 and b2
    items.append({
        "id": 4,
        "name": "G4 禁区与异常兜底（有明确禁止项 + 不确定/异常场景的处理口径）",
        "passed": ok4,
        "detail": f"禁止项/红线={b1}，异常/不确定性处理={b2}",
    })

    # G5 量级或节奏边界（字数、条数、步骤数、单轮数量上限之一）
    ok5 = bool(re.search(r"\d+\s*[–—\-~～]\s*\d+\s*(字|条|个|题|步|项)", n)) or bool(re.search(r"(最多|不超过|上限|≤|<)\s*\d+", n))
    items.append({
        "id": 5,
        "name": "G5 量级/节奏边界（规定字数、条数、题数或单轮上限）",
        "passed": ok5,
        "detail": "已检出量化上限或区间" if ok5 else "未检出明确量级或单轮数量边界",
    })

    score = sum(1 for it in items if it["passed"])
    return {"preset": "general", "full_score": 5, "score": score, "items": items}


def check_file(path: str, preset: str, pass_score: int) -> dict:
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            text = f.read()
    except Exception as e:
        return {"file": path, "error": str(e)}

    if not text.strip():
        return {"file": path, "error": "文件为空"}

    res = check_general(text) if preset == "general" else check_research(text)
    res["file"] = path
    res["pass_score"] = pass_score
    res["passed_gate"] = res["score"] >= pass_score
    res["char_count"] = len(text)
    return res


def print_human(r: dict) -> None:
    print("=" * 78)
    print(f"文件: {r['file']}")
    if "error" in r:
        print(f"读取失败: {r['error']}")
        return
    label = "研究类 8模块+3灵魂 9分自检卡" if r["preset"] == "research" else "通用提示词结构初筛（5 项）"
    print(f"模式: {label} | 得分: {r['score']}/{r['full_score']} | 通过线: {r['pass_score']} | 字数: {r['char_count']}")
    for it in r["items"]:
        mark = "[PASS]" if it["passed"] else "[MISS]"
        print(f"  {mark} {it['name']}")
        print(f"         -> {it['detail']}")
    gate = "通过（结构硬指标达标）" if r["passed_gate"] else "未通过（建议补齐缺项后再交付/上线）"
    print(f"结论: {gate}")
    print("提醒: 本脚本只查结构有无，不替代人工或体检 Agent 对内容质量与业务正确性的判断。")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="提示词结构硬指标自检工具（研究类 9 分卡 / 通用结构初筛双模式）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("files", nargs="+", help="待检查的 .md 提示词文件路径，支持通配符 *.md")
    parser.add_argument(
        "--preset",
        choices=["research", "general"],
        default="research",
        help="research=研究分析类严格 9 分卡（默认）；general=通用提示词 5 项结构初筛（不查反共识/头衔/仪表盘）",
    )
    parser.add_argument(
        "--pass-score",
        type=int,
        default=None,
        help="通过分数线。默认 research=9（研究类建议满分再交付），general=4",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 结果（适合接 CI / GitHub Actions）")
    args = parser.parse_args()

    pass_score = args.pass_score if args.pass_score is not None else (9 if args.preset == "research" else 4)
    full_score = 9 if args.preset == "research" else 5
    if not (1 <= pass_score <= full_score):
        print(f"参数错误: --pass-score 应在 1–{full_score} 之间", file=sys.stderr)
        return 2

    expanded = []
    for pattern in args.files:
        matches = sorted(glob.glob(pattern))
        if matches:
            expanded.extend(matches)
        else:
            expanded.append(pattern)  # 保留原样以便报“文件不存在”

    results = []
    has_error = False
    all_pass = True
    for f in expanded:
        if not os.path.isfile(f):
            r = {"file": f, "error": "文件不存在或不是普通文件"}
        else:
            r = check_file(f, args.preset, pass_score)
        if "error" in r:
            has_error = True
        elif not r["passed_gate"]:
            all_pass = False
        results.append(r)

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for r in results:
            print_human(r)
        print("=" * 78)
        ok_cnt = sum(1 for r in results if r.get("passed_gate"))
        print(f"汇总: 共检查 {len(results)} 个文件，达标 {ok_cnt} 个。")

    if has_error:
        return 2
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
