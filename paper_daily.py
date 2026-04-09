import os
from datetime import datetime
import yagmail
import requests

# ========= 配置区 =========
EMAIL = "your_email@qq.com"
APP_PASSWORD = "your_qq_smtp_code"

DEEPSEEK_API_KEY = "your_deepseek_api_key"
DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = "deepseek-chat"

# 以SOEC为例子，可以自行更改
KEYWORDS = [
    "solid-state lithium battery",
    "solid electrolyte lithium",
    "solid state battery degradation",
]

MAX_PAPERS = 5          # 每天最多推送几篇
MIN_YEAR = datetime.now().year - 1   # 近1年
SEEN_FILE = "seen_titles.txt"
OPENALEX_URL = "https://api.openalex.org/works"


# ========= 去重 =========
def load_seen_titles():
    if not os.path.exists(SEEN_FILE):
        return set()
    with open(SEEN_FILE, "r", encoding="utf-8") as f:
        return set(line.strip() for line in f if line.strip())


def save_seen_titles(titles):
    with open(SEEN_FILE, "a", encoding="utf-8") as f:
        for t in titles:
            f.write(t.strip() + "\n")


def extract_abstract(inv_index):
    if not inv_index:
        return "No abstract available."

    word_positions = []
    for word, positions in inv_index.items():
        for pos in positions:
            word_positions.append((pos, word))

    word_positions.sort(key=lambda x: x[0])
    return " ".join(word for _, word in word_positions)


# ========= 抓论文 =========
def fetch_new_papers():
    seen = load_seen_titles()
    papers = []

    for kw in KEYWORDS:
        try:
            params = {
                "search": kw,
                "filter": f"from_publication_date:{MIN_YEAR}-01-01",
                "sort": "publication_date:desc",
                "per-page": 10,
            }
            resp = requests.get(OPENALEX_URL, params=params, timeout=60)
            resp.raise_for_status()
            results = resp.json().get("results", [])

            for item in results:
                title = (item.get("title") or "").strip()
                year = item.get("publication_year") or 0
                abstract = extract_abstract(item.get("abstract_inverted_index"))
                url = item.get("primary_location", {}).get("landing_page_url") or item.get("id") or ""

                if not title:
                    continue
                if title in seen:
                    continue
                if year < MIN_YEAR:
                    continue

                papers.append({
                    "title": title,
                    "abstract": abstract,
                    "year": year,
                    "url": url,
                })

                if len(papers) >= MAX_PAPERS:
                    return papers

        except Exception as e:
            print(f"OpenAlex search error for {kw}: {e}")
            continue

    return papers


# ========= DeepSeek Summary =========
def summarize_with_deepseek(title, abstract):
    prompt = f"""
请你用非常简洁的中文介绍这篇论文。

要求：
1. 只输出三行
2. 第1行：这篇文章主要做什么
3. 第2行：用了什么方法/研究对象
4. 第3行：为什么值得看
5. 每行尽量不超过100字

论文标题：{title}
论文摘要：{abstract}
"""

    headers = {
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": DEEPSEEK_MODEL,
        "messages": [
            {"role": "system", "content": "你是一个科研论文助手。"},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.3
    }

    try:
        resp = requests.post(DEEPSEEK_URL, headers=headers, json=payload, timeout=60)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip()
    except Exception as e:
        return f"总结失败：{e}"


# ========= Assign Email =========
def build_email(papers):
    if not papers:
        return "今天没有找到新的相关论文。"

    lines = []
    lines.append(f"Paper Daily - {datetime.now().strftime('%Y-%m-%d')}")
    lines.append("")

    for i, p in enumerate(papers, 1):
        summary = summarize_with_deepseek(p["title"], p["abstract"])
        lines.append(f"{i}. {p['title']} ({p['year']})")
        if p.get("url"):
            lines.append(f"链接: {p['url']}")
        lines.append(summary)
        lines.append("-" * 50)

    return "\n".join(lines)


# ========= Send Email =========
def send_email(content):
    yag = yagmail.SMTP(
        user=EMAIL,
        password=APP_PASSWORD,
        host="smtp.qq.com",
        port=465,
        smtp_ssl=True
    )
    yag.send(
        to=EMAIL,
        subject=f"Paper Daily - {datetime.now().strftime('%Y-%m-%d')}",
        contents=content
    )


def validate_config():
    placeholders = {
        "EMAIL": "your_email@qq.com",
        "APP_PASSWORD": "your_qq_smtp_code",
        "DEEPSEEK_API_KEY": "your_deepseek_api_key",
    }

    if EMAIL == placeholders["EMAIL"]:
        raise ValueError("Please set EMAIL in the configuration section.")
    if APP_PASSWORD == placeholders["APP_PASSWORD"]:
        raise ValueError("Please set APP_PASSWORD in the configuration section.")
    if DEEPSEEK_API_KEY == placeholders["DEEPSEEK_API_KEY"]:
        raise ValueError("Please set DEEPSEEK_API_KEY in the configuration section.")


# ========= Main =========
def main():
    validate_config()
    print("Fetching papers from OpenAlex...")
    papers = fetch_new_papers()
    print(f"Found {len(papers)} papers.")
    content = build_email(papers)
    send_email(content)

    if papers:
        save_seen_titles([p["title"] for p in papers])


if __name__ == "__main__":
    main()