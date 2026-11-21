# smoke_test.py -> checks that the service works.
# Run:  python smoke_test.py http://localhost:8001 YOUR_API_KEY
import base64, csv, json, sys, time, urllib.error, urllib.request

base = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8001").rstrip("/")
key = sys.argv[2] if len(sys.argv) > 2 else ""


def post(body, api_key=key):
    req = urllib.request.Request(base + "/api/verify-id", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "x-api-key": api_key})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, {}
    except urllib.error.URLError:
        print(f"Cannot reach {base}. Is the service running and the address right?")
        sys.exit(2)


print(f"Waking the service ({base}/health). On free hosting the first call can take up to a minute...")
try:
    urllib.request.urlopen(base + "/health", timeout=150).read()
except Exception:
    print(f"Cannot reach {base}. Is the service running and the address right?")
    sys.exit(2)

passed = failed = 0
print(f"Testing {base}/api/verify-id\n")
for row in csv.DictReader(open("samples/samples.csv")):
    b64 = base64.b64encode(open("samples/" + row["file"], "rb").read()).decode()
    t0 = time.time()
    status, out = post({"image_base64": b64, "id_type": row["id_type"], "guest_name": row["guest_name"]})
    secs = time.time() - t0
    got = (out.get("result"), out.get("failure_reason") or "")
    want = (row["expected_result"], row["expected_reason"])
    ok = status == 200 and got == want
    passed += ok
    failed += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {row['case']:34s} got {got[0]} / {got[1] or '-'}   ({secs:.1f}s)"
          + ("" if ok else f"   expected {want[0]} / {want[1] or '-'}  http {status}"))

for label, body, api_key, want in [
        ("bad Base64 is refused (422)", {"image_base64": "!!!", "id_type": "NIN", "guest_name": "A B"}, key, 422),
        ("wrong API key is refused (401)", {"image_base64": "AAAA", "id_type": "NIN", "guest_name": "A B"}, "wrong-key", 401)]:
    status, _ = post(body, api_key)
    ok = status == want
    passed += ok
    failed += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {label:34s} http {status}")

print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
