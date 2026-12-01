import io, json, os, sys
d, rc1, rc2, rc3, empty_msg = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
side = os.path.join(d, ".uscha", "telemetry.jsonl")
lines = [json.loads(x) for x in io.open(side, encoding="utf-8").read().split("\n") if x.strip()]
bad = []
if (rc1, rc2, rc3) != ("0", "0", "0"):
    bad.append("exit codes %s/%s/%s" % (rc1, rc2, rc3))
if "no usage data found" not in empty_msg:
    bad.append("silent on a transcript with no usage: %r" % empty_msg[:80])
# exactly two lines: the default session (written twice, upserted once) and the named one
if len(lines) != 2:
    bad.append("expected 2 session lines, got %d" % len(lines))
by = dict((r.get("session"), r) for r in lines)
if sorted(by) != ["other", "session.jsonl"]:
    bad.append("sessions %s" % sorted(by))
main = by.get("session.jsonl") or {}
# 100+10+5 + 1 + 7 = 123 in, 20+2+3+4 = 29 out. Both cache counters are part of tokens_in; the
# usage-less and all-zero records contribute nothing; and the record whose TIMESTAMP is
# unparseable still contributes its tokens -- only the stamp is dropped, not the cost.
if (main.get("tokens_in"), main.get("tokens_out")) != (123, 29):
    bad.append("totals %s/%s (upsert inflated them, or the cache counters were dropped)"
               % (main.get("tokens_in"), main.get("tokens_out")))
if main.get("model") != "model-a+model-b":
    bad.append("multi-model label %r" % main.get("model"))
if [b.get("model") for b in main.get("by_model") or []] != ["model-a", "model-b"]:
    bad.append("by_model %s" % main.get("by_model"))
if [b.get("tokens_in") for b in main.get("by_model") or []] != [116, 7]:
    bad.append("per-model split %s" % main.get("by_model"))
# 10:00:00 -> 10:01:00 is 60s of wall time, and the unparseable stamp did not widen it
if main.get("ms") != 60000:
    bad.append("ms %s" % main.get("ms"))
if main.get("at") != "2026-08-18T10:01:00+00:00":
    bad.append("at %s" % main.get("at"))
# the note belonged to the FIRST run; the upsert replaced that line, so it is gone
if "note" in main:
    bad.append("the upsert kept a stale note instead of replacing the line")
if (by.get("other") or {}).get("tokens_in") != 123:
    bad.append("the named session did not get its own line")
print("OK 5 cases" if not bad else "BAD " + " | ".join(bad))
