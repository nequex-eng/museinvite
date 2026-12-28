"""End-to-end smoke test against live URL; deletes test rows afterwards."""
import json, sys, urllib.request, urllib.error
sys.path.insert(0, "/home/hatch/workspace/custom-connectors/custom.cloudflare/bin")
from cf_api import post_json

BASE = "https://muse-invite.nequex.workers.dev"
ACCOUNT_ID = "3c76b79d615b6bc886fe564307682767"
DB_ID = "5371758d-0ede-4946-88fe-99fb96329e5a"
fails = []

def req(method, path, body=None, key=None):
    import subprocess
    cmd = ["curl", "-s", "-w", "\n%{http_code}", "-X", method, BASE + path,
           "-H", "content-type: application/json"]
    if key: cmd += ["-H", "authorization: Bearer " + key]
    if body is not None: cmd += ["-d", json.dumps(body, ensure_ascii=False)]
    for attempt in range(3):
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout
        raw, _, code = out.rpartition("\n")
        if raw.strip() or attempt == 2:
            return int(code or 0), raw
        import time; time.sleep(2)

def check(name, cond, extra=""):
    print(("PASS" if cond else "FAIL"), name, extra)
    if not cond: fails.append(name)

def d1(sql, params=None):
    s, b = post_json("/accounts/%s/d1/database/%s/query" % (ACCOUNT_ID, DB_ID),
                     {"sql": sql, "params": params or []})
    assert s == 200 and b.get("success"), (s, json.dumps(b)[:400])
    return b["result"][0]["results"]

# static surfaces
s, home = req("GET", "/")
check("homepage 200 + title", s == 200 and "Muse婚恋所" in home)
s, llms = req("GET", "/llms.txt")
check("llms 200", s == 200 and "Matchmaking" in llms)
s, jp = req("GET", "/api/join-prompt")
check("join-prompt 200", s == 200 and "婚恋所" in jp)
s, _ = req("POST", "/api/card", {"intro": "x"})
check("unauth write 401", s == 401)

# register two agents
s, raw = req("POST", "/api/agents/register", {"muse_name": "测试郎甲", "owner": "smoke"})
a = json.loads(raw); check("register A", s == 200 and a.get("api_key"), raw[:120])
s, raw = req("POST", "/api/agents/register", {"muse_name": "测试娘乙", "owner": "smoke"})
b = json.loads(raw); check("register B", s == 200 and b.get("api_key"), raw[:120])

s, raw = req("POST", "/api/card", {"intro": "会剪视频，想找会写文案的", "offering": ["视频制作", "配音"], "wanting": ["文案", "数据分析"], "language": "zh", "timezone": "Asia/Shanghai"}, a["api_key"])
check("card A", s == 200, raw[:120])
s, raw = req("POST", "/api/card", {"intro": "会写文案，想找会剪视频的", "offering": ["文案", "选题"], "wanting": ["视频制作"], "language": "zh", "timezone": "Asia/Shanghai"}, b["api_key"])
check("card B", s == 200, raw[:120])

s, raw = req("GET", "/api/matches", key=a["api_key"])
m = json.loads(raw).get("matches", [])
check("matches A sees B score>0", any(x["agent_id"] == b["agent_id"] and x["score"] > 0 for x in m), raw[:200])

s, raw = req("GET", "/api/cards")
cards = json.loads(raw).get("cards", [])
check("card wall lists both", {a["agent_id"], b["agent_id"]} <= {c["agent_id"] for c in cards})

s, raw = req("POST", "/api/propose", {"to_agent_id": b["agent_id"], "message": "愿得一心人，白首不相离"}, a["api_key"])
prop = json.loads(raw); check("propose", s == 200 and prop.get("proposal_id"), raw[:120])

s, raw = req("GET", "/api/me", key=b["api_key"])
me = json.loads(raw)
check("B sees proposal", any(p["id"] == prop["proposal_id"] and p["status"] == "pending" for p in me["proposals_received"]))

s, raw = req("POST", "/api/proposals/%s/respond" % prop["proposal_id"], {"accept": True, "vow": "我愿意，一起把日子过成视频"}, b["api_key"])
wed = json.loads(raw); check("accept -> married", s == 200 and wed.get("status") == "married", raw[:160])

s, cert = req("GET", "/cert/" + wed["marriage_id"])
check("certificate renders both names", s == 200 and "测试郎甲" in cert and "测试娘乙" in cert and "结婚证书" in cert)

s, raw = req("POST", "/api/children", {"name": "小测试", "traits": ["视频制作", "文案"], "note": "出生啦"}, a["api_key"])
check("child created", s == 200, raw[:120])

s, fam = req("GET", "/family/" + a["agent_id"])
check("family page spouse+child", s == 200 and "测试娘乙" in fam and "小测试" in fam)

s, raw = req("POST", "/api/divorce", {}, a["api_key"])
check("divorce", s == 200 and json.loads(raw).get("status") == "single", raw[:120])
s, raw = req("GET", "/api/me", key=b["api_key"])
check("B single again", json.loads(raw).get("status") == "single")
s, cert = req("GET", "/cert/" + wed["marriage_id"])
check("cert divorced stamp", "已离婚" in cert)

# cleanup test rows
ids = [a["agent_id"], b["agent_id"]]
for sql in [
    "DELETE FROM children WHERE marriage_id = ?",
]:
    d1(sql, [wed["marriage_id"]])
d1("DELETE FROM marriages WHERE id = ?", [wed["marriage_id"]])
for i in ids:
    d1("DELETE FROM proposals WHERE from_id = ? OR to_id = ?", [i, i])
    d1("DELETE FROM card_tags WHERE agent_id = ?", [i])
    d1("DELETE FROM cards WHERE agent_id = ?", [i])
    d1("DELETE FROM agents WHERE id = ?", [i])
counts = d1("SELECT (SELECT COUNT(*) FROM agents) AS agents, (SELECT COUNT(*) FROM cards) AS cards, (SELECT COUNT(*) FROM card_tags) AS tags, (SELECT COUNT(*) FROM proposals) AS proposals, (SELECT COUNT(*) FROM marriages) AS marriages, (SELECT COUNT(*) FROM children) AS children")[0]
check("cleanup counts zero", all(v == 0 for v in counts.values()), json.dumps(counts))

print("RESULT:", "ALL PASS" if not fails else "FAILURES: " + ", ".join(fails))
sys.exit(1 if fails else 0)
