#!/usr/bin/env python3
"""
夜航灯 · Frontier Daily — 全维度多源情报 + API 驱动每日自动更新脚本
- 每天北京时间 22:45 (UTC 14:45) 由 GitHub Actions 自动运行
- 多源实时采集（零第三方依赖，仅用 Python 标准库）：
  1. 前沿开源产品与工具：GitHub Search API（近期高星活跃项目）
  2. 商业落地与产品新闻：Hacker News Algolia API + Google News RSS（产品发布、量产、融资、商业化 ROI）
  3. 岗位与薪资趋势：结合 2026 中美韩薪酬基线与行业招聘动态
  4. 学术前沿：arXiv cs.AR / cs.RO / cs.AI 最新论文
- 调用 GEMINI_API_KEY 或 OPENAI_API_KEY（配合 OPENAI_BASE_URL / LLM_MODEL）
  生成严格控制在 36 分钟阅读预算内的独立 JSON 刊物（data/daily_edition.json）
"""

import json
import time
import os
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

BJT = timezone(timedelta(hours=8))
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ROTATION_TOPICS = [
    {
        "topic": "AI内存系统与存算一体：前沿硬件产品、商业化与系统岗位",
        "track": "1A",
        "salary": "memory",
        "arxiv_q": "cat:cs.AR+AND+(HBM+OR+CXL+OR+memory+OR+PIM)",
        "gh_q": "vllm OR kv-cache OR cxl OR inference-engine",
        "hn_q": "HBM4 OR CXL OR inference memory OR vLLM",
        "news_q": "HBM4 OR CXL memory AI infrastructure NVIDIA SK Hynix",
    },
    {
        "topic": "物理AI与世界模型：前沿机器人产品、商业落地与高薪算法岗",
        "track": "2A",
        "salary": "world_model",
        "arxiv_q": "cat:cs.RO+AND+(world+model+OR+VLA+OR+humanoid+OR+manipulation)",
        "gh_q": "lerobot OR isaac-lab OR embodied-ai OR vla-robot",
        "hn_q": "humanoid robot OR world model OR Figure AI OR Unitree",
        "news_q": "humanoid robot commercialization Figure AI Unitree AgiBot Physical AI",
    },
    {
        "topic": "工业与特种物理AI闭环：产线 ROI、灵巧手产品与控制全栈薪资",
        "track": "2B",
        "salary": "embodied_fleet",
        "arxiv_q": "cat:cs.RO+AND+(dexterous+OR+tactile+OR+locomotion+OR+sim2real)",
        "gh_q": "ros2 OR mujoco OR dexterous-hand OR tactile-robot",
        "hn_q": "industrial robotics OR tactile sensor OR dexterous hand",
        "news_q": "industrial robot dexterous hand tactile factory automation ROI",
    },
    {
        "topic": "多智能体研发协作与 Agent Infra：商业产品、MCP 生态与百万年薪架构岗",
        "track": "3A",
        "salary": "agent_infra",
        "arxiv_q": "cat:cs.AI+AND+(multi-agent+OR+MCP+OR+agentic+RL)",
        "gh_q": "model-context-protocol OR langgraph OR multi-agent OR agent-sandbox",
        "hn_q": "MCP agent OR multi-agent production OR AI engineer salary",
        "news_q": "enterprise AI agents MCP production deployment AI engineer compensation",
    },
    {
        "topic": "AI4MBSE 与认知数字孪生：低空/航空商业落地与零显卡焦虑科研岗",
        "track": "4",
        "salary": "embodied_fleet",
        "arxiv_q": "cat:cs.AI+AND+(digital+twin+OR+ontology+OR+knowledge+graph)",
        "gh_q": "graphrag OR digital-twin OR sysml OR knowledge-graph",
        "hn_q": "GraphRAG OR digital twin OR industrial software AI",
        "news_q": "digital twin manufacturing eVTOL industrial AI GraphRAG",
    },
]

# Sequential, non-jumping 4-Phase Curriculum (Auto-levels up only after completing prior phases!)
SEQUENTIAL_PHASES = [
    {
        "phase_code": "Phase 1 · Lv.1 零基础起步体系",
        "level": "Lv1",
        "level_desc": "Lv.1 零基础破冰（初入专业小白：通俗生活类比 + 零门槛手把手工具教学，难度平缓、中英双语）",
        "series_title": "自动化小白启蒙：工程基建 × 物理直觉 × 跨产业多语言初探",
        "total_days": 10,
        "final_goal": "零压力打通工程环境、控制直觉与 5 种前沿产业语言，完成后自动解锁 Phase 2 微项目实战",
        "day_plan": [
            ("Shell / Git", "终端导航与 Git 版本控制起手式 (Terminal & Git Basics)"),
            ("Python / PID", "闭环反馈与 PID 物理手感 (Closed-Loop Feedback & PID)"),
            ("MJCF XML · MuJoCo", "物理仿真建模语言 MJCF 与运动学树 (Kinematic Tree)"),
            ("SQL · DuckDB", "用 DuckDB SQL 秒查机器人 Parquet 传感日志 (Columnar Analytics)"),
            ("SystemVerilog · Verilator", "AI 芯片时钟上升沿与乘加单元启蒙 (Clock & MAC Unit)"),
            ("Roofline · AI Memory", "用小学算术读懂 HBM 内存墙与 KV Cache (Memory-Bound Intuition)"),
            ("TypeScript · MCP", "用 TypeScript 定义防幻觉工具接口契约 (Typed Tool Contract)"),
            ("SysML v2 & Cypher", "零显卡焦虑科研：工业本体与因果图谱初探 (Ontology & Graph)"),
            ("Rust · Safety Basics", "认识新一代系统语言 Rust 与编译期安全护栏 (Memory Safety)"),
            ("Phase 1 Review", "Phase 1 收官复盘：串联你的四大产业跨界能力地图 (Phase 1 Graduation)"),
        ],
    },
    {
        "phase_code": "Phase 2 · Lv.2 基础实战体系",
        "level": "Lv2",
        "level_desc": "Lv.2 基础实战（具备入门基础，顺次完成首个跨语言工业数字孪生与多智能体完整微项目，中英双语）",
        "series_title": "微项目实战：从零搭建「工业机器人 × 多智能体」数字孪生监控原型",
        "total_days": 10,
        "final_goal": "独立跑通并开源 1 个融合仿真建模、SQL 分析、图谱溯源、MCP 网关与 Rust 安全护栏的简历级项目",
        "day_plan": [
            ("Mermaid · Architecture", "四层解耦架构设计 (4-Layer Decoupled System Architecture)"),
            ("MJCF XML · Sensors", "为机械臂添加力矩传感器与执行器 (Actuators & Torque Sensors)"),
            ("JSON Schema", "跨语言遥测数据契约定义 (Cross-Language Telemetry Schema)"),
            ("SQL · DuckDB Window", "窗口函数 LAG() 实时检测力矩碰撞尖峰 (Spike Detection)"),
            ("Cypher · Neo4j", "构建 5 节点工业故障因果知识图谱 (Fault Causal Graph)"),
            ("TypeScript · MCP Server", "编写标准 MCP Tool 暴露诊断接口 (MCP Tool Server)"),
            ("Rust · Guardrail", "零 GC 抖动安全力控护栏过滤器 (Real-Time Safety Filter)"),
            ("YAML · GitHub Actions", "搭建自动化 CI 质量门禁 (Automated CI Quality Gate)"),
            ("Markdown · Portfolio", "编写技术选型对比表与架构 README (Engineering Documentation)"),
            ("Git Release · v1.0", "打标开源发布 v1.0 与项目复盘 (Phase 2 Graduation)"),
        ],
    },
    {
        "phase_code": "Phase 3 · Lv.3 系统进阶体系",
        "level": "Lv3",
        "level_desc": "Lv.3 系统进阶（深入顶流开源内核、延迟与内存瓶颈评测、Sim2Real 工程调优，中英双语）",
        "series_title": "顶流开源内核与产业系统进阶（vLLM × Triton × LeRobot × Firecracker）",
        "total_days": 10,
        "final_goal": "吃透四大前沿产业代表性开源项目核心源码，具备提交高质量开源 PR 与工程调优能力",
        "day_plan": [
            ("Triton DSL", "GPU 算子融合与片上 SRAM 利用 (Kernel Fusion & SRAM)"),
            ("vLLM · PagedAttention", "虚拟内存分页消除 KV Cache 碎片 (PagedAttention)"),
            ("CXL / KV Storage", "分离式推理存储与 Mooncake 架构剖析 (Disaggregated KV Cache)"),
            ("LeRobot · Parquet/MP4", "具身多模态数据集时间对齐机制 (Delta Timestamps)"),
            ("LeRobot · ACT Policy", "动作块预测与时间集成消除抖动 (Action Chunking)"),
            ("YAML · Sim2Real", "域随机化与课程学习缩小虚实鸿沟 (Domain Randomization)"),
            ("MATLAB / Julia · Force", "1kHz 阻抗力控与临界阻尼调参 (Impedance Force Control)"),
            ("Rust · Firecracker", "125ms MicroVM 多智能体安全沙箱剖析 (MicroVM Isolation)"),
            ("OWL / SPARQL", "IOF-Core 工业本体逻辑推理与防幻觉 (Semantic Reasoning)"),
            ("Open-Source PR", "定位 Good First Issue 并产出深度源码笔记 (Phase 3 Graduation)"),
        ],
    },
    {
        "phase_code": "Phase 4 · Lv.4 顶级精通体系",
        "level": "Lv4",
        "level_desc": "Lv.4 顶级精通（对标顶会论文、美韩欧新顶级实验室架构权衡与科研/高薪岗冲刺，中英双语）",
        "series_title": "前沿架构攻坚与顶级科研/高附加值岗位闭环冲刺",
        "total_days": 10,
        "final_goal": "形成独立复现前沿工作、撰写英文技术报告与高含金量套磁/面试的核心竞争力",
        "day_plan": [
            ("CUDA / Triton", "自定义融合算子带宽基准压测 (Bandwidth Benchmarking)"),
            ("SystemVerilog · CIM", "存算一体流水线时序与能耗权衡 (PIM Energy-Latency Tradeoff)"),
            ("Isaac Lab / MJX", "GPU 大规模并行强化学习收敛分析 (Massively Parallel RL)"),
            ("VLA / World Model", "通用具身策略评测与失败归因 (VLA Failure Diagnosis)"),
            ("Agentic RL · Eval", "多智能体长程任务评测集与奖励设计 (Agentic Eval Suite)"),
            ("SysML v2 · Digital Thread", "复杂装备全生命周期数字主线设计 (End-to-End Digital Thread)"),
            ("English Paper Reading", "精读 CoRL/OSDI/ASPLOS 顶会论文方法与消融实验 (Ablation Study)"),
            ("System Design", "白板推演高并发 AI 系统架构权衡 (System Design Tradeoffs)"),
            ("Cold Email · 3s Hook", "打磨美/韩/欧/新加坡顶级实验室英文套磁信 (Academic Outreach)"),
            ("Capstone · Mastery", "阶段总复盘与下一轮定制长期目标规划 (Phase 4 Graduation)"),
        ],
    },
]


def load_and_advance_curriculum(today_bjt: str) -> dict:
    """
    严格按北京时间日期推进体系化学习进度：
    - 同一北京时间日期内（无论手动触发多少次工作流），绝不跳天（idempotent）！
    - 仅当进入新的北京时间日期时，才顺次推进到下一天；走完当前体系后自动平滑衔接下一阶段并晋级。
    """
    state_path = os.path.join(BASE_DIR, "data", "curriculum_state.json")
    if os.path.exists(state_path):
        with open(state_path, "r", encoding="utf-8") as f:
            st = json.load(f)
    else:
        st = {
            "current_phase_index": 0,
            "current_day": 1,
            "total_days_in_phase": 10,
            "completed_days_total": 0,
            "level": "Lv1",
            "last_advanced_bjt_date": "",
        }

    last_date = (st.get("last_advanced_bjt_date") or "").strip()
    if not last_date:
        st["last_advanced_bjt_date"] = today_bjt
    elif today_bjt > last_date:
        st["completed_days_total"] = int(st.get("completed_days_total", 0)) + 1
        st["current_day"] = int(st.get("current_day", 1)) + 1
        phase = SEQUENTIAL_PHASES[st["current_phase_index"] % len(SEQUENTIAL_PHASES)]
        if st["current_day"] > phase["total_days"]:
            st["current_phase_index"] = min(len(SEQUENTIAL_PHASES) - 1, st["current_phase_index"] + 1)
            st["current_day"] = 1
        new_phase = SEQUENTIAL_PHASES[st["current_phase_index"]]
        st["total_days_in_phase"] = new_phase["total_days"]
        st["level"] = new_phase["level"]
        st["last_advanced_bjt_date"] = today_bjt
    else:
        print(f"[lock] Same BJT date ({today_bjt}): keeping Phase {st['current_phase_index'] + 1} Day {st['current_day']} unchanged.")

    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=2)

    phase = SEQUENTIAL_PHASES[st["current_phase_index"] % len(SEQUENTIAL_PHASES)]
    day_num = max(1, min(st["current_day"], phase["total_days"]))
    lang, day_focus = phase["day_plan"][day_num - 1]
    prev_focus = phase["day_plan"][day_num - 2][1] if day_num > 1 else "本阶段起点"
    next_focus = phase["day_plan"][day_num][1] if day_num < phase["total_days"] else "完成后自动平滑解锁下一阶段体系"

    return {
        "typeLabel": phase["phase_code"],
        "lang": lang,
        "levelDesc": phase["level_desc"],
        "seriesTitle": phase["series_title"],
        "day": day_num,
        "totalDays": phase["total_days"],
        "finalGoal": phase["final_goal"],
        "dayFocus": day_focus,
        "prevFocus": prev_focus,
        "nextFocus": next_focus,
    }


def http_get(url: str, timeout: int = 12):
    req = urllib.request.Request(url, headers={"User-Agent": "FrontierDailyBot/3.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch_github_products(query: str):
    """Fetch top recently-pushed open-source products/tools on GitHub."""
    items = []
    try:
        since = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d")
        q = urllib.parse.quote(f"({query}) pushed:>{since}")
        url = f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc&per_page=2"
        data = json.loads(http_get(url).decode("utf-8"))
        for r in data.get("items", [])[:2]:
            items.append({
                "type": "前沿产品",
                "title": f"{r['full_name']} (★{r.get('stargazers_count', 0)}): {(r.get('description') or '')[:90]}",
                "url": r.get("html_url", ""),
            })
    except Exception as e:
        print(f"[warn] GitHub fetch skipped: {e}")
    return items


def fetch_hn_commercial(query: str):
    """Fetch recent Hacker News product/industry/salary discussions."""
    items = []
    try:
        q = urllib.parse.quote(query)
        url = f"https://hn.algolia.com/api/v1/search_by_date?query={q}&tags=story&hitsPerPage=2"
        data = json.loads(http_get(url).decode("utf-8"))
        for h in data.get("hits", [])[:2]:
            title = (h.get("title") or "").strip()
            link = h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID', '')}"
            if title:
                items.append({"type": "商业与社区", "title": title, "url": link})
    except Exception as e:
        print(f"[warn] HN fetch skipped: {e}")
    return items


def fetch_google_news(query: str):
    """Fetch recent industry commercialization & hiring news via Google News RSS."""
    items = []
    try:
        q = urllib.parse.quote(query)
        url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
        root = ET.fromstring(http_get(url))
        for item in root.findall("./channel/item")[:2]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            if title:
                items.append({"type": "商业落地", "title": title, "url": link})
    except Exception as e:
        print(f"[warn] Google News RSS skipped: {e}")
    return items


def fetch_latest_arxiv(query: str):
    items = []
    try:
        url = f"https://export.arxiv.org/api/query?search_query={query}&sortBy=submittedDate&sortOrder=descending&max_results=2"
        root = ET.fromstring(http_get(url))
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for entry in root.findall("atom:entry", ns):
            title = " ".join((entry.findtext("atom:title", default="", namespaces=ns)).split())
            link = entry.findtext("atom:id", default="", namespaces=ns).strip()
            if title:
                items.append({"type": "学术论文", "title": title, "url": link})
    except Exception as e:
        print(f"[warn] arXiv fetch skipped: {e}")
    return items


def build_prompt(today_str: str, issue_no: int, cfg: dict, sprint_slot: dict, context: dict, live_signals: list) -> str:
    sig_text = "\n".join([f"- [{s['type']}] {s['title']} ({s['url']})" for s in live_signals]) or "（以 2026 产业调研基线为主）"
    return f"""你是「夜航灯 · Frontier Daily」的总编辑，服务对象是自动化与 AI 方向本科生（零基础友好、拒绝信息焦虑）。
请综合以下【2026 全景产业/薪资/名校调研基线】与【今日多源实时情报（覆盖前沿产品、商业落地、社区趋势、学术论文）】，围绕主题【{cfg['topic']}】，撰写 {today_str}（第 {issue_no:03d} 期）的每日 36 分钟静心深读刊。

【2026 产业、薪资与名校调研基线】
{json.dumps(context, ensure_ascii=False)}

【今日多源实时情报】
{sig_text}

【硬性要求】
1. 视野必须跳出纯论文，重头拆解**前沿产品发布与商业落地（量产、成本、ROI、估值）**、**高附加值岗位与中美韩薪资分析**、**美/韩/欧/新加坡顶级高校项目**以及**小白可落地的上手教程与免费资源**。
2. 阅读时长严格控制在 30–40 分钟（总预算 36 分钟），信息高密度但不制造焦虑。
3. 模块五面向【{sprint_slot['levelDesc']}】，必须严格顺次推进、不跳跃！请围绕今日固定课时【{sprint_slot['typeLabel']}：《{sprint_slot['seriesTitle']}》第 {sprint_slot['day']}/{sprint_slot['totalDays']} 天｜今日主题：{sprint_slot['dayFocus']}｜承接昨日：{sprint_slot['prevFocus']}｜铺垫明日：{sprint_slot['nextFocus']}｜指定工具/语言：{sprint_slot['lang']}】设计 **30–45 分钟（建议 35–40 分钟）中英双语结合** 的扎实体系化微课：包含 3 个中英双语核心术语（terms）、10 分钟大白话双语理论精讲（theory）、10 分钟零门槛手把手工具教学（usageGuide）、15 分钟 3 步实操任务（steps）与精简代码/建模片段（code），以及 5 分钟验收自测（verify），外加一句反焦虑心理锚点。
4. 仅输出合法 JSON（不要附加任何多余文字），格式严格如下：
{{
  "date": "{today_str}",
  "issue": "第 {issue_no:03d} 期",
  "focus": "{cfg['topic'].split('：')[0]} · 36 分钟预算",
  "headline": "不超过 28 字的今日主标题",
  "subtitle": "65-95 字今日导语，自然点明产品商业进展、岗位价值与反焦虑基调",
  "defaultTrack": "{cfg['track']}",
  "defaultSalary": "{cfg['salary']}",
  "signals": [
    {{"label": "核心指标1", "value": "醒目数值", "sub": "简短说明"}},
    {{"label": "核心指标2", "value": "醒目数值", "sub": "简短说明"}},
    {{"label": "核心指标3", "value": "醒目数值", "sub": "简短说明"}},
    {{"label": "核心指标4", "value": "醒目数值", "sub": "简短说明"}}
  ],
  "aiDeepDive": {{
    "productAndCommercial": "130-180字：重点拆解前沿产品形态、商业化落地场景、量产成本/ROI 或头部企业进展",
    "techSummary": "110-160字：底层技术拐点与产业链市场变化",
    "roleInsight": "130-180字：高附加值岗位拆解、中美韩薪资对比（应届/资深/Lead与PPP）及核心能力壁垒",
    "labSpotlight": "110-150字：美/韩/欧洲强国/新加坡或国内顶级高校实验室项目与套磁/全奖切入点",
    "beginnerPath": "110-150字：学生或小白今晚就能开始的零门槛上手步骤与优质开源/公开课资源",
    "studentStrategy": "80-120字：避开低端内卷、用最小算力成本建立长期复利的务实策略"
  }},
  "sprint": {{
    "typeLabel": "{sprint_slot['typeLabel']}",
    "lang": "{sprint_slot['lang']}",
    "seriesTitle": "{sprint_slot['seriesTitle']}",
    "day": {sprint_slot['day']},
    "totalDays": {sprint_slot['totalDays']},
    "finalGoal": "{sprint_slot['finalGoal']}",
    "connectionHint": "简短说明今日如何承接 Day {max(1, sprint_slot['day'] - 1)} 并为下一天铺路",
    "title": "Day {sprint_slot['day']}：{sprint_slot['dayFocus']}（中英双语标题）",
    "duration": "18 分钟极速档 / 28 分钟深度档",
    "desc": "50-80字中英结合概括今日高杠杆能力目标，点明与昨日的顺次衔接",
    "terms": [
      {{"en": "English Core Term 1", "cn": "中文解释1"}},
      {{"en": "English Core Term 2", "cn": "中文解释2"}},
      {{"en": "English Core Term 3", "cn": "中文解释3"}}
    ],
    "essence": "50-75字第一性原理核心机制（一针见血讲透底层逻辑，禁止空话）",
    "theory": "70-100字生动生活类比（5分钟内建立物理/系统直觉，自然嵌入英文术语）",
    "industryLink": "45-70字直连前沿产业（讲清这个原理如何直接映射到AI内存/物理AI/多智能体/数字孪生高薪或科研场景）",
    "challenges": [
      {{
        "q": "【排错实战】一个真实、具体的工程故障或调参场景题（50-80字）",
        "options": ["A. 典型新手误区选项", "B. 正确硬核工程解法", "C. 另一个常见误区选项"],
        "answer": 1,
        "explain": "45-75字一针见血的诊断解析，点明为什么选它以及避坑原则"
      }},
      {{
        "q": "【架构权衡】一个真实系统设计权衡题（50-80字）",
        "options": ["A. 正确高杠杆架构选择", "B. 低效或高风险方案", "C. 过度设计方案"],
        "answer": 0,
        "explain": "45-75字清晰的权衡解析"
      }}
    ],
    "usageGuide": "70-100字可选极简实操指引（28分钟深度档使用：1行本地或免安装在线演练场验证方式）",
    "steps": ["【5 min】读懂第一性原理与产业映射", "【8 min】完成上方 2 道交互式排错与架构权衡闯关", "【5 min】用 1 句大白话完成费曼输出并打卡"],
    "code": "严格采用今日指定工具/语言【{sprint_slot['lang']}】编写 6-14 行高密度关键代码、建模语句或查询片段（禁止千篇一律回退到普通 Python/C++）",
    "feynmanPrompt": "用 1 句自己的大白话向大一同学讲清今日最核心原理的提问句（25-45字）",
    "flashcardQ": "20-40字艾宾浩斯间隔复习闪卡提问（直击核心考点）",
    "flashcardA": "40-70字精准闪卡答案",
    "verify": "与 feynmanPrompt 一致"
  }},
  "microWin": {{
    "title": "与 sprint.title 一致",
    "duration": "约 15 分钟",
    "desc": "与 sprint.desc 一致",
    "code": "与 sprint.code 一致",
    "verify": "与 sprint.verify 一致"
  }},
  "distilledSignals": [
    {{"type": "前沿产品", "shortTitle": "10-16字中文高密度标题（对应第1条实时情报）", "summary": "45-65字中文核心干货提炼：直接讲清它做了什么、解决了什么痛点，让读者不必点进杂乱原文就能高效吸收", "takeaway": "12-20字一句话核心价值", "url": "保留对应原始链接"}},
    {{"type": "商业落地", "shortTitle": "10-16字中文高密度标题（对应第2条实时情报）", "summary": "45-65字中文核心干货提炼", "takeaway": "12-20字一句话核心价值", "url": "保留对应原始链接"}},
    {{"type": "商业与社区", "shortTitle": "10-16字中文高密度标题（对应第3条实时情报）", "summary": "45-65字中文核心干货提炼", "takeaway": "12-20字一句话核心价值", "url": "保留对应原始链接"}},
    {{"type": "岗位薪资", "shortTitle": "10-16字中文高密度标题（对应第4条实时情报或今日赛道岗位信号）", "summary": "45-65字中文核心干货提炼", "takeaway": "12-20字一句话核心价值", "url": "保留对应原始链接"}},
    {{"type": "学术论文", "shortTitle": "10-16字中文高密度标题（对应第5条实时情报）", "summary": "45-65字大白话提炼论文核心方法与启发", "takeaway": "12-20字一句话核心价值", "url": "保留对应原始链接"}},
    {{"type": "生态标准", "shortTitle": "10-16字中文高密度标题（对应第6条实时情报或高校/开源亮点）", "summary": "45-65字中文核心干货提炼", "takeaway": "12-20字一句话核心价值", "url": "保留对应原始链接"}}
  ],
  "dailySpark": {{
    "triviaTitle": "每天不重样的趣味硬核科普标题（15-24字，关联芯片/控制/机器人/AI史上的有趣冷知识）",
    "triviaBody": "90-130字生动有趣的科普故事，讲透背后的工程或科学原理，读起来轻松过瘾",
    "skillTag": "科研习惯 / 排错神技 / 工程思维 / 面试套磁（四选一）",
    "skillTitle": "每天不重样的一招实用核心技能标题（中英双语）",
    "skillBody": "80-110字直接可落地的方法论或工具小技巧",
    "quizQ": "15-28字与上方科普或技能相关的轻量自测小问题",
    "quizA": "30-55字清晰有趣的解析答案"
  }},
  "quote": "一句温暖克制的反信息焦虑金句",
  "tip": "60-90字心理减压与止损休息建议"
}}"""


def extract_json(raw_text: str) -> dict:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("LLM output does not contain JSON object")
    return json.loads(cleaned[start:end + 1])


def call_gemini(api_key: str, model: str, prompt: str) -> dict:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.7}
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    result = extract_json(data["candidates"][0]["content"]["parts"][0]["text"])
    result["generatedBy"] = f"GitHub Actions · Gemini ({model})"
    return result


def call_openai_compatible(api_key: str, base_url: str, model: str, prompt: str) -> dict:
    url = base_url.rstrip("/") + "/chat/completions"
    body_obj = {
        "model": model,
        "temperature": 0.7,
        "messages": [
            {"role": "system", "content": "你是前沿产业、商业产品与职业规划总编辑，严格只输出合法 JSON。"},
            {"role": "user", "content": prompt}
        ]
    }
    # 阿里云百炼上的 qwen / deepseek 混合思考模型关闭思考模式，避免耗时过长触发超时
    is_dashscope = ("aliyuncs.com" in base_url.lower()) or ("qwen" in model.lower())
    if is_dashscope:
        body_obj["enable_thinking"] = False
    payload = json.dumps(body_obj).encode("utf-8")
    last_err = None
    for attempt in range(1, 4):
        try:
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            result = extract_json(data["choices"][0]["message"]["content"])
            result["generatedBy"] = f"GitHub Actions · OpenAI-API ({model})"
            return result
        except Exception as e:
            last_err = e
            print(f"[warn] API attempt {attempt}/3 failed: {e}")
            if attempt < 3:
                time.sleep(5 * attempt)
    raise last_err


def main():
    now_bjt = datetime.now(BJT)
    today_str = now_bjt.strftime("%Y-%m-%d")
    day_idx = now_bjt.timetuple().tm_yday

    cfg = dict(ROTATION_TOPICS[day_idx % len(ROTATION_TOPICS)])
    custom_topic = os.environ.get("TOPIC_FOCUS", "").strip()
    if custom_topic:
        cfg["topic"] = custom_topic

    ctx_path = os.path.join(BASE_DIR, "data", "research_context_2026.json")
    with open(ctx_path, "r", encoding="utf-8") as f:
        context = json.load(f)

    # Multi-source live signals: GitHub products + Commercial News + HN + arXiv
    live_signals = []
    live_signals.extend(fetch_github_products(cfg["gh_q"]))
    live_signals.extend(fetch_google_news(cfg["news_q"]))
    live_signals.extend(fetch_hn_commercial(cfg["hn_q"]))
    live_signals.extend(fetch_latest_arxiv(cfg["arxiv_q"]))
    live_signals = live_signals[:6]

    sprint_slot = load_and_advance_curriculum(today_str)
    prompt = build_prompt(today_str, day_idx, cfg, sprint_slot, context, live_signals)

    dashscope_key = os.environ.get("DASHSCOPE_API_KEY", "").strip()
    dashscope_base = os.environ.get("DASHSCOPE_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1").strip() or "https://dashscope.aliyuncs.com/compatible-mode/v1"
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    openai_base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").strip() or "https://api.openai.com/v1"
    llm_model = os.environ.get("LLM_MODEL", "").strip()

    if dashscope_key:
        model = llm_model or "qwen-plus"
        print(f"[info] Calling Qwen DashScope API ({dashscope_base}, {model}) with {len(live_signals)} multi-source signals...")
        edition = call_openai_compatible(dashscope_key, dashscope_base, model, prompt)
        edition["generatedBy"] = f"GitHub Actions · 通义千问 ({model})"
    elif gemini_key:
        model = llm_model or "gemini-2.5-flash"
        print(f"[info] Calling Gemini API ({model}) with {len(live_signals)} multi-source signals...")
        edition = call_gemini(gemini_key, model, prompt)
    elif openai_key:
        model = llm_model or "gpt-4o-mini"
        print(f"[info] Calling OpenAI-compatible API ({openai_base}, {model}) with {len(live_signals)} multi-source signals...")
        edition = call_openai_compatible(openai_key, openai_base, model, prompt)
    else:
        raise RuntimeError(
            "未检测到 DASHSCOPE_API_KEY（通义千问）、GEMINI_API_KEY 或 OPENAI_API_KEY。请在 GitHub 仓库 Settings -> Secrets -> Actions 中配置。"
        )

    edition["updated_at_bjt"] = now_bjt.strftime("%Y-%m-%d %H:%M:%S +08:00")
    edition["reading_budget_minutes"] = 36
    if live_signals:
        edition["liveSignals"] = live_signals

    latest_path = os.path.join(BASE_DIR, "data", "daily_edition.json")
    archive_dir = os.path.join(BASE_DIR, "data", "archive")
    os.makedirs(archive_dir, exist_ok=True)
    archive_path = os.path.join(archive_dir, f"{today_str}.json")
    for p in (latest_path, archive_path):
        with open(p, "w", encoding="utf-8") as f:
            json.dump(edition, f, ensure_ascii=False, indent=2)

    # 40-day rolling archive retention: prune files older than 40 days & rebuild data/archive_index.json
    cutoff = now_bjt.date() - timedelta(days=40)
    index_entries = []
    for fname in sorted(os.listdir(archive_dir), reverse=True):
        if not fname.endswith(".json"):
            continue
        date_part = fname[:-5]
        fpath = os.path.join(archive_dir, fname)
        try:
            fdate = datetime.strptime(date_part, "%Y-%m-%d").date()
            if fdate < cutoff:
                os.remove(fpath)
                print(f"[prune] Removed expired archive (>40 days): {fname}")
                continue
            with open(fpath, "r", encoding="utf-8") as af:
                aobj = json.load(af)
            index_entries.append({
                "date": date_part,
                "issue": aobj.get("issue", ""),
                "focus": aobj.get("focus", ""),
                "headline": aobj.get("headline", ""),
                "subtitle": aobj.get("subtitle", ""),
                "file": f"data/archive/{fname}",
            })
        except Exception as e:
            print(f"[warn] Skipping archive entry {fname}: {e}")

    index_path = os.path.join(BASE_DIR, "data", "archive_index.json")
    with open(index_path, "w", encoding="utf-8") as idxf:
        json.dump(
            {"retention_days": 40, "updated_at_bjt": edition["updated_at_bjt"], "editions": index_entries},
            idxf,
            ensure_ascii=False,
            indent=2,
        )
    print(f"[ok] Saved edition & updated 40-day archive_index.json ({len(index_entries)} editions)")


if __name__ == "__main__":
    main()
