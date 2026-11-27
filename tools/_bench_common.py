"""Code the two bench compile arms (bench-compile-claude.py, bench-compile-codex.py) share
byte for byte: hashing, UTF-8/LF file IO, the vendor-neutral prompt and output schema, and the
oracle leak audit. Extracted so the two arms compile against the SAME words by construction
(a prompt sha256 comparable across vendors) and a leak means the same thing for both.

Each arm adds this directory to sys.path before importing it, because the arms are also loaded
by path (importlib spec_from_file_location) from the smoke suite. No behavior lives here that
is not in both arms; vendor-specific code stays in the arm."""
import hashlib
import json
import os
import sys


def load_engine(module_name, engine_impl):
    sys.dont_write_bytecode = True
    import importlib.util
    spec = importlib.util.spec_from_file_location(module_name, engine_impl)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def _read_text(path):
    with open(path, encoding="utf-8-sig") as fh:
        return fh.read()


def _write_lf(path, text):
    """Every byte this script stages is UTF-8 without a BOM and LF-terminated. compile-validate
    hashes the EXACT bytes of a unit, so the newline policy is part of the contract."""
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def ir_node_ids(bench, name):
    """The node ids of the entry's reference IR, handed to the model so `unresolved_intent[].
    ir_region` names a REGION OF THE IR rather than an invented slug: compile-ingest
    content-addresses a UINT on (ir_region + decision), so a freeform region makes two
    compilers' report of the SAME gap two different gaps. The ids are derived from the canonical
    package the prompt already carries in full -- naming them leaks nothing new."""
    try:
        with open(os.path.join(bench, name, "IR.json"), encoding="utf-8-sig") as fh:
            graph = json.load(fh)
    except (OSError, ValueError):
        return []
    return [n["id"] for n in (graph.get("nodes") or []) if n.get("id")]


def render_prompt(bench, name, slot, write_mode):
    canon_dir = os.path.join(bench, name, "canonical")
    parts = []
    units = slot["source_units"]
    targets = ", ".join(units)
    if write_mode == "tool":
        opener = ("You are an LLM COMPILER. Your FIRST action MUST be to create the file(s) "
                  "named below in the current working directory. Then return the JSON.")
        files_clause = ""
    else:
        opener = ("You are an LLM COMPILER. Do NOT create, edit or run any file: return the "
                  "complete source of the file(s) named below inside the JSON.")
        files_clause = (',\n "files":[{"path":"<unit>","content":"<the COMPLETE source of '
                        'that unit>"}]')
    parts.append(opener)
    parts.append(
        "BLIND: implement ONLY from this prompt. Do NOT read, search or list any file you did "
        "not create. Do NOT look for a spec, a test, an oracle or a reference implementation "
        "anywhere on this machine. No network.")
    parts.append("")
    parts.append("WRITE to exactly: %s" % targets)
    parts.append("RUN CONTRACT and STACK CONSTRAINTS (binding):")
    for c in slot["implementation_constraints"]:
        parts.append("- %s" % c)
    parts.append("Write ONLY the file(s) named above.")
    parts.append("")
    parts.append("CANONICAL PACKAGE (your only input):")
    canon_texts = []
    for rel in slot["canonical_files"]:
        text = _read_text(os.path.join(canon_dir, rel.replace("/", os.sep)))
        canon_texts.append(text)
        parts.append("--- %s ---" % rel)
        parts.append(text.rstrip("\n"))
    parts.append("")
    manifest_units = json.dumps(units)
    parts.append("Return ONLY this JSON (no prose, no fences):")
    parts.append('{"target_stack":"%s","implementation_constraints":["..."],'
                 '"source_units":%s,\n "tests_units":[],'
                 '"trace_manifest":[{"unit":"%s","implements":["<ids from the canonical '
                 'package>"]}],\n "unresolved_intent":[{"ir_region":"<id>","decision":"<the '
                 'choice you made>","rationale":"<why>"}]%s'
                 % (slot["target_stack"], manifest_units, units[0], files_clause))
    parts.append("}")
    parts.append("unresolved_intent NON-EMPTY and SPECIFIC (2-5 entries): each one a real "
                 "freedom the canonical package left you, not a restatement of it.")
    ids = ir_node_ids(bench, name)
    if ids:
        parts.append("Each ir_region MUST be exactly one of these ids from the canonical "
                     "package: %s" % ", ".join(ids))
    if write_mode == "tool":
        parts.append("Return the JSON only after writing the file(s).")
    return "\n".join(parts) + "\n", "\n".join(canon_texts)


def output_schema(slot, write_mode):
    unit_obj = {"type": "object", "additionalProperties": False,
                "required": ["unit", "implements"],
                "properties": {"unit": {"type": "string"},
                               "implements": {"type": "array", "items": {"type": "string"}}}}
    ui_obj = {"type": "object", "additionalProperties": False,
              "required": ["ir_region", "decision", "rationale"],
              "properties": {"ir_region": {"type": "string"},
                             "decision": {"type": "string"},
                             "rationale": {"type": "string"}}}
    props = {
        "target_stack": {"type": "string"},
        "implementation_constraints": {"type": "array", "items": {"type": "string"}},
        "source_units": {"type": "array", "items": {"type": "string"}},
        "tests_units": {"type": "array", "items": {"type": "string"}},
        "trace_manifest": {"type": "array", "items": unit_obj},
        "unresolved_intent": {"type": "array", "items": ui_obj},
    }
    if write_mode == "return":
        props["files"] = {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["path", "content"],
            "properties": {"path": {"type": "string"}, "content": {"type": "string"}}}}
    return {"type": "object", "additionalProperties": False,
            "required": sorted(props.keys()), "properties": props}


def oracle_strings(bench, name):
    """Every string VALUE the withheld oracle carries that is distinctive enough to be a
    fingerprint rather than a coincidence. Two exclusions, both paid for by a false positive on
    the Codex arm's first real run: dict KEYS are the harness's own vocabulary, not the oracle's
    content; and a short bare word is not a fingerprint. A leak looks like
    `bash-tee-pipeline-writes-golden` or `out.approved.json`: long, or carrying a separator that
    makes it a specific identifier rather than a word."""
    path = os.path.join(bench, name, "oracle", "ORACLE.json")
    out = set()

    def distinctive(s):
        return len(s) >= 6 and (len(s) >= 12 or any(c in s for c in "-./_ "))

    def walk(o):
        if isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, str) and distinctive(o):
            out.add(o)
    try:
        walk(json.loads(_read_text(path)))
    except (OSError, ValueError):
        return set()
    return out


def leaks(text, canonical_text, strings):
    """A leak is an oracle string present in TEXT and ABSENT from the canonical package. A string
    the canonical package already contains is not evidence of leakage -- it is the spec doing its
    job -- and flagging it would drown the real signal."""
    return sorted(s for s in strings if s in text and s not in canonical_text)
