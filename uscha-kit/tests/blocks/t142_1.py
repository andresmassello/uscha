import io, json, os, sys
d = sys.argv[1]
recs = [
    {"timestamp": "2026-08-18T10:00:00Z",
     "message": {"model": "model-a", "usage": {"input_tokens": 100,
                                               "cache_read_input_tokens": 10,
                                               "cache_creation_input_tokens": 5,
                                               "output_tokens": 20}}},
    {"timestamp": "2026-08-18T10:00:30Z", "message": {"model": "model-a",
                                                      "usage": {"input_tokens": 1,
                                                                "output_tokens": 2}}},
    {"timestamp": "2026-08-18T10:01:00Z", "message": {"model": "model-b",
                                                      "usage": {"input_tokens": 7,
                                                                "output_tokens": 3}}},
    # ignored, each for its own reason: no usage, zero usage, an unparseable timestamp
    {"timestamp": "2026-08-18T10:00:10Z", "message": {"model": "model-a", "text": "hi"}},
    {"timestamp": "2026-08-18T10:00:20Z", "message": {"model": "model-a",
                                                      "usage": {"input_tokens": 0,
                                                                "output_tokens": 0}}},
    {"timestamp": "not-a-timestamp", "message": {"model": "model-b",
                                                 "usage": {"output_tokens": 4}}},
]
with io.open(os.path.join(d, "session.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
    for r in recs:
        fh.write(json.dumps(r) + "\n")
    fh.write("{ this is not json\n")        # best-effort: skipped, never fatal
    fh.write("\n")                          # blank line: skipped too
# and a transcript with no usage anywhere
with io.open(os.path.join(d, "empty.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
    fh.write(json.dumps({"timestamp": "2026-08-18T10:00:00Z", "message": {"text": "no usage"}})
             + "\n")
