#!/usr/bin/env python3
"""
夜航灯 · Frontier Daily — 季度中长期基线自动更新脚本
- 每季度首日（1/4/7/10 月 1 日）北京时间 22:00 由 GitHub Actions 自动触发，亦可随时手动触发
- 读取现有 data/baseline.json 作为量化锚点，防止大模型凭空漂移
- 采集近期产业商业化、产品量产、薪酬趋势与高校动态新闻，调用通义千问 (DASHSCOPE_API_KEY)
  刷新：七大赛道叙事与指标、6 大前沿产品商业标杆、中美韩薪酬与岗位卡、12 所美韩欧新名校实验室亮点
- 严格校验 JSON 结构后写入 data/baseline.json、归档至 data/baseline_archive/YYYY-QN.json，
  并同步刷新 data/research_context_2026.json 供每晚 22:45 日更脚本引用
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


def fetch_quarterly_news():
    queries = [
        "HBM4 CXL AI memory market share SK Hynix NVIDIA",
        "humanoid robot shipments commercialization Figure Unitree AgiBot",
        "AI engineer robotics salary compensation 2026 2027",
        "enterprise multi-agent MCP adoption digital twin",
    ]
    headlines = []
    for q in queries:
        try:
            url = f"https://news.google.com/rss/search?q={urllib.parse.quote(q)}&hl=en-US&gl=US&ceid=US:en"
            req = urllib.request.Request(url, headers={"User-Agent": "FrontierBaselineBot/1.0"})
            with urllib.request.urlopen(req, timeout=12) as resp:
                root = ET.fromstring(resp.read())
            for item in root.findall("./channel/item")[:2]:
                title = (item.findtext("title") or "").strip()
                if title:
                    headlines.append(title)
        except Exception as e:
            print(f"[warn] News fetch skipped for {q}: {e}")
    return headlines[:10]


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


def call_llm(prompt: str) -> tuple[dict, str]:
    dashscope_key = os.environ.get("DASHSCOPE_API_KEY", "").strip()
    dashscope_base = os.environ.get("DASHSCOPE_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1").strip() or "https://dashscope.aliyuncs.com/compatible-mode/v1"
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    openai_base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").strip() or "https://api.openai.com/v1"
    llm_model = os.environ.get("LLM_MODEL", "").strip()

    if dashscope_key or openai_key:
        api_key = dashscope_key or openai_key
        base_url = dashscope_base if dashscope_key else openai_base
        model = llm_model or ("qwen-plus" if dashscope_key else "gpt-4o-mini")
        body = {
            "model": model,
            "temperature": 0.35,
            "messages": [
                {"role": "system", "content": "你是严谨的前沿产业与全球高校基线研究员，只输出合法 JSON，严格保持原有字段名与数据类型。"},
                {"role": "user", "content": prompt},
            ],
        }
        if dashscope_key or ("aliyuncs.com" in base_url.lower()) or ("qwen" in model.lower()):
            body["enable_thinking"] = False
        payload_bytes = json.dumps(body).encode("utf-8")
        last_err = None
        for attempt in range(1, 4):
            try:
                req = urllib.request.Request(
                    base_url.rstrip("/") + "/chat/completions",
                    data=payload_bytes,
                    headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=180) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                engine = f"Quarterly Actions · {'通义千问' if dashscope_key else 'OpenAI-API'} ({model})"
                return extract_json(data["choices"][0]["message"]["content"]), engine
            except Exception as e:
                last_err = e
                print(f"[warn] Quarterly API attempt {attempt}/3 failed: {e}")
                if attempt < 3:
                    time.sleep(5 * attempt)
        raise last_err

    if gemini_key:
        model = llm_model or "gemini-2.5-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
        payload = json.dumps({
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.35},
        }).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return extract_json(data["candidates"][0]["content"]["parts"][0]["text"]), f"Quarterly Actions · Gemini ({model})"

    raise RuntimeError("未检测到 DASHSCOPE_API_KEY / GEMINI_API_KEY / OPENAI_API_KEY。")


def main():
    now_bjt = datetime.now(BJT)
    quarter_num = (now_bjt.month - 1) // 3 + 1
    quarter_str = f"{now_bjt.year}-Q{quarter_num}"

    base_path = os.path.join(BASE_DIR, "data", "baseline.json")
    with open(base_path, "r", encoding="utf-8") as f:
        current = json.load(f)

    news = fetch_quarterly_news()
    news_block = "\n".join([f"- {h}" for h in news]) or "（基于最新季度产业演进进行稳健修订）"

    prompt = f"""请为「夜航灯 · Frontier Daily」执行 **{quarter_str}** 季度中长期基线更新。

【上一期基线 JSON（作为结构与数值锚点，请严格保留所有字段名、赛道 ID、地区代码 US/KR/EU/SG/CN 与数组长度）】
{json.dumps(current, ensure_ascii=False)}

【本季度最新产业与商业化参考标题】
{news_block}

【更新原则】
1. 稳健校准，不做夸张虚构：若无确切颠覆性变化，保留原合理量化锚点并重点更新 `techTrend`、`marketShift`、`frontier_products` 中的商业化进展/出货阶段、`salary_data` 中的岗位技能栈说明，以及 `global_labs` 中的代表项目动态。
2. `tracks` 必须保留 7 个对象（id 保持 1A, 1B, 2A, 2B, 3A, 3B, 4），`tam2026`、`tam2035`、`moat` 必须为数字。
3. `frontier_products` 必须保留 6 个对象（cat 仅限 memory / physical / agent）。
4. `salary_data` 必须保留 memory / agent_rl / agent_infra / world_model / embodied_fleet 五个键，每组 us/cn/kr 为 3 个数字数组。
5. `global_labs` 必须覆盖 US / KR / EU / SG / CN 五大地区（共 12 个对象），scores 每项 v 为 0-10 数字。
6. 仅输出更新后的完整 JSON 对象（顶层包含 tracks, frontier_products, salary_data, global_labs）。"""

    updated_fields, engine = call_llm(prompt)

    # Strict schema validation before overwriting
    if not (isinstance(updated_fields.get("tracks"), list) and len(updated_fields["tracks"]) >= 7):
        raise ValueError("Invalid tracks array in quarterly update")
    if not (isinstance(updated_fields.get("frontier_products"), list) and len(updated_fields["frontier_products"]) >= 6):
        raise ValueError("Invalid frontier_products array in quarterly update")
    if not (isinstance(updated_fields.get("salary_data"), dict) and "memory" in updated_fields["salary_data"]):
        raise ValueError("Invalid salary_data object in quarterly update")
    if not (isinstance(updated_fields.get("global_labs"), list) and len(updated_fields["global_labs"]) >= 10):
        raise ValueError("Invalid global_labs array in quarterly update")

    new_baseline = {
        "quarter": quarter_str,
        "updated_at_bjt": now_bjt.strftime("%Y-%m-%d %H:%M:%S +08:00"),
        "generatedBy": engine,
        "tracks": updated_fields["tracks"],
        "frontier_products": updated_fields["frontier_products"],
        "salary_data": updated_fields["salary_data"],
        "global_labs": updated_fields["global_labs"],
    }

    with open(base_path, "w", encoding="utf-8") as f:
        json.dump(new_baseline, f, ensure_ascii=False, indent=2)

    arch_dir = os.path.join(BASE_DIR, "data", "baseline_archive")
    os.makedirs(arch_dir, exist_ok=True)
    with open(os.path.join(arch_dir, f"{quarter_str}.json"), "w", encoding="utf-8") as f:
        json.dump(new_baseline, f, ensure_ascii=False, indent=2)

    # Sync concise summary into data/research_context_2026.json for nightly updates
    ctx_path = os.path.join(BASE_DIR, "data", "research_context_2026.json")
    if os.path.exists(ctx_path):
        with open(ctx_path, "r", encoding="utf-8") as f:
            ctx = json.load(f)
        ctx["baseline_quarter"] = quarter_str
        ctx["domains_and_tracks"] = [
            {
                "id": t["id"],
                "name": t["name"],
                "tam_2026_b": t["tam2026"],
                "tam_2035_b": t["tam2035"],
                "cagr": t["cagr"],
                "moat": t["moat"],
                "highlights": f"{t.get('techTrend', '')} {t.get('marketShift', '')}".strip(),
            }
            for t in new_baseline["tracks"]
        ]
        with open(ctx_path, "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=2)

    print(f"[ok] Quarterly baseline {quarter_str} updated and archived successfully.")


if __name__ == "__main__":
    main()
