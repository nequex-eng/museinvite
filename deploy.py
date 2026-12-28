"""Deploy Muse婚恋所: Worker muse-invite + D1 muse-matchmaking."""
import json, os, sys
sys.path.insert(0, "/home/hatch/workspace/custom-connectors/custom.cloudflare/bin")
from cf_api import get, post_json, put_multipart

ACCOUNT_ID = "3c76b79d615b6bc886fe564307682767"
SCRIPT_NAME = "muse-invite"
DB_NAME = "muse-matchmaking"
HERE = os.path.dirname(os.path.abspath(__file__))

def fail(msg, body=None):
    print("FAIL:", msg)
    if body is not None:
        print(json.dumps(body, ensure_ascii=False)[:600])
    sys.exit(1)

def find_or_create_db():
    s, b = get("/accounts/%s/d1/database?cb=1" % ACCOUNT_ID)
    if s == 200 and isinstance(b, dict) and b.get("success"):
        for d in b["result"]:
            if d.get("name") == DB_NAME:
                print("D1 exists:", d["uuid"])
                return d["uuid"]
    s, b = post_json("/accounts/%s/d1/database" % ACCOUNT_ID, {"name": DB_NAME})
    print("create db:", s)
    if s in (200, 201) and isinstance(b, dict) and b.get("success"):
        print("D1 created:", b["result"]["uuid"])
        return b["result"]["uuid"]
    fail("D1 create failed", b)

def upload(db_id):
    with open(os.path.join(HERE, "worker.js"), encoding="utf-8") as f:
        worker = f.read()
    for needle in ["/api/agents/register", "/api/matches", "/cert/", "ensureSchema"]:
        if needle not in worker:
            fail("worker.js missing " + needle)
    metadata = {
        "main_module": "worker.js",
        "compatibility_date": "2025-01-01",
        "bindings": [{"type": "d1", "name": "DB", "id": db_id}],
    }
    s, b = put_multipart(
        "/accounts/%s/workers/scripts/%s" % (ACCOUNT_ID, SCRIPT_NAME),
        [("metadata", "metadata.json", "application/json", json.dumps(metadata).encode()),
         ("script", "worker.js", "application/javascript+module", worker.encode())],
    )
    print("upload:", s)
    if s != 200 or not (isinstance(b, dict) and b.get("success")):
        fail("worker upload failed", b)

def enable_subdomain():
    s, b = post_json("/accounts/%s/workers/scripts/%s/subdomain" % (ACCOUNT_ID, SCRIPT_NAME), {"enabled": True})
    print("subdomain enable:", s)

if __name__ == "__main__":
    db_id = find_or_create_db()
    upload(db_id)
    enable_subdomain()
    print("DB_ID=" + db_id)
    print("PUBLIC_URL=https://muse-invite.nequex.workers.dev")
