import json, sys, pathlib
sys.path.insert(0, "scripts")
import runlog
secrets = {
 "sk-ant": "sk-ant-api03-AbCdEfGhIjKlMnOp",
 "sk-": "sk-proj1234567890abcdefXYZ",
 "AIza": "AIzaSyA1234567890abcdefghijklmnopqrstuv",
 "ghp": "ghp_abcdefghijklmnopqrstuvwx1234",
 "gho": "gho_abcdefghijklmnopqrstuvwx1234",
 "ghu": "ghu_abcdefghijklmnopqrstuvwx1234",
 "ghs": "ghs_abcdefghijklmnopqrstuvwx1234",
 "ghr": "ghr_abcdefghijklmnopqrstuvwx1234",
 "github_pat": "github_pat_11ABCDEFG0abcdefghijkl_mnop",
 "xoxb": "xoxb-1234567890-abcdefgh",
 "xoxp": "xoxp-1234567890-abcdefgh",
 "xoxa": "xoxa-1234567890-abcdefgh",
 "bearer": "Bearer eyJhbGciOiJIUzI1NiJ9.abc-def_ghi",
 "bearer-lower": "authorization: bearer abcdefghijkl1234",
}
templates = ["{s}", "key is {s} ok", "line1\n{s}\nline3", "x={s};y", "[{s}]", "\"{s}\""]
named = []
for name in ["token", "api_key", "api-key", "apikey", "password", "passwd", "secret", "TOKEN", "API_KEY", "Password",
             "AWS_SECRET_ACCESS_KEY", "db.password", "$token", "my:secret", "github-token", "client_secret", "access_token", "x-api-key"]:
    for sep in ["=", ": ", ":", " = ", "="]:
        for val in ['"p@ss w0rd"', "'p@ss w0rd'", "hunter2", "abc123XYZ,rest", "v}tail"]:
            named.append(f"{name}{sep}{val}")
    named.append(f'{{"{name}": "json-secret-value", "other": 1}}')
    named.append(f"{name}\"=\"x1\"")
plain = ["hello world", "the keyboard layout is fine", "tokenizer is a word", "passwords are hidden by name", "sk-short", "AIza123",
         "ghp_short", "bearer x", "monkey", "key: ", "secret", "תקליטור סיסמה = שלום", "token:", "a=b, c=d"]
long = ["a" * 5000, "token" * 2000, ("word " * 3000)]
cases = []
for k, s in secrets.items():
    for t in templates:
        cases.append(t.format(s=s))
cases += named + plain
out = [{"text": c, "cleaned": runlog.SECRET_TEXT.sub("[hidden]", c)} for c in cases]
pathlib.Path("tests/fixtures/runlog_secret_cases.json").write_text(json.dumps({"secrets": secrets, "cases": out}, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(out), "cases; hidden in:", sum("[hidden]" in o["cleaned"] for o in out))
import time
for L in (2000, 5000, 10000):
    t=time.time(); runlog.SECRET_TEXT.sub("[hidden]", "a"*L); print(L, round(time.time()-t,2))
