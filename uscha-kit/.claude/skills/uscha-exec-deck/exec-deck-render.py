#!/usr/bin/env python3
"""exec-deck-render.py -- render the executive acceptance deck from the four `exec-view` datasets (ADR-074).

The skill WIRES, it does not calculate: every figure in the deck is a value read from
`exec-acceptance.json`, `exec-capabilities.json`, `exec-status.json` or `exec-runs.json` (the output of
`qa_ledger.py exec-view`), counted or copied, never estimated. A field a dataset carries as null reads "not
measured". Nothing here reads a clock, an entropy source or the network: the same datasets, the same configuration
and the same template give the same bytes.

  python3 exec-deck-render.py [--data reports/exec] [--out reports/exec/exec-deck.html]
                              [--config uscha.config.json] [--template exec-deck.template.html] [--no-open]

Exit codes: 0 written; 2 a dataset is missing or malformed (nothing is written).
Python 3.8, standard library only.
"""
import argparse
import html
import json
import os
import re
import subprocess
import sys

PER_PAGE = 12                 # open criteria per slide
RUN_CHART = 30                # runs drawn in the history chart
RUN_ROWS = 8                  # runs listed in the history table
DATASETS = ("exec-acceptance.json", "exec-capabilities.json", "exec-status.json", "exec-runs.json")
STATUSES = ("green", "red", "unmeasured", "not-reported", "unlisted")
COPY_RX = re.compile(r"<!--COPY_START(.*?)COPY_END-->", re.S)


class Refusal(Exception):
    """An input the deck cannot be built from: exit 2, nothing written."""


def esc(value):
    return html.escape("" if value is None else str(value), quote=True)


def num(v):
    """A figure as text, or None when the dataset does not carry one (a bool is not a number)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return str(v)


def day(stamp):
    """The date part of an ISO timestamp, or None."""
    if isinstance(stamp, str) and re.match(r"\d{4}-\d{2}-\d{2}", stamp):
        return stamp[:10]
    return None


def load_dataset(data_dir, name):
    path = os.path.join(data_dir, name)
    if not os.path.isfile(path):
        raise Refusal("%s is not in %s (run `qa_ledger.py exec-view --out %s` first)" % (name, data_dir, data_dir))
    try:
        with open(path, "r", encoding="utf-8") as fh:
            body = json.load(fh)
    except (OSError, ValueError) as exc:
        raise Refusal("%s is not readable JSON: %s" % (path, exc))
    if not isinstance(body, dict) or not isinstance(body.get("rows"), list):
        raise Refusal("%s has no `rows` list" % path)
    body["rows"] = [r for r in body["rows"] if isinstance(r, dict)]
    meta = body.get("meta")
    body["meta"] = [m for m in meta if isinstance(m, dict)] if isinstance(meta, list) else []
    return body


def read_template(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            tpl = fh.read()
    except OSError as exc:
        raise Refusal("cannot read the template %s: %s" % (path, exc))
    m = COPY_RX.search(tpl)
    if not m:
        raise Refusal("%s carries no COPY_START ... COPY_END copy tables" % path)
    try:
        tables = json.loads(m.group(1))
    except ValueError as exc:
        raise Refusal("the copy tables of %s are not JSON: %s" % (path, exc))
    if not isinstance(tables, dict) or not isinstance(tables.get("en"), dict):
        raise Refusal("the copy tables of %s have no `en` table" % path)
    return tpl[:m.start()] + tpl[m.end():], tables


def pick_language(config_path, tables):
    """(table key, the unknown tag or None, a warning or None). English is the default and the fallback."""
    if not config_path or not os.path.isfile(config_path):
        return "en", None, None
    try:
        with open(config_path, "r", encoding="utf-8-sig") as fh:
            cfg = json.load(fh)
    except (OSError, ValueError) as exc:
        return "en", None, "%s is not readable (%s): English" % (config_path, exc)
    lang = cfg.get("language") if isinstance(cfg, dict) else None
    tag = lang.get("artifacts") if isinstance(lang, dict) else None
    if tag is None:
        return "en", None, None
    if not isinstance(tag, str):
        return "en", str(tag), None
    primary = re.split(r"[-_]", tag.strip().lower())[0]
    if primary in tables and isinstance(tables[primary], dict):
        return primary, None, None
    return "en", tag, None


class Deck(object):
    def __init__(self, copy, fallback, data):
        self.copy = copy
        self.copy_fallback = fallback
        acc, caps, status, runs = data
        self.rows = acc["rows"]
        self.acc_meta = acc["meta"]
        self.caps = caps["rows"]
        self.status = status["rows"][0] if status["rows"] else {}
        self.status_meta = status["meta"]
        self.runs = runs["rows"]
        self.runs_meta = runs["meta"]
        self.n_total = len(self.rows)
        self.n_green = sum(1 for r in self.rows if r.get("status") == "green")
        self.open_rows = [r for r in self.rows if r.get("status") != "green"]

    # -- text helpers ------------------------------------------------------------------------------------------
    def t(self, key, **kw):
        """A copy string (escaped as text), with each {name} replaced by an escaped value."""
        text = esc(self.copy.get(key, self.copy_fallback.get(key, key)))
        return re.sub(r"\{(\w+)\}", lambda m: esc(kw.get(m.group(1), m.group(0))), text)

    def nm(self):
        return '<span class="nm">%s</span>' % self.t("not_measured")

    def val(self, v):
        """a dataset value as escaped text, or 'not measured' when it is null"""
        return self.nm() if v is None else esc(v)

    # -- the evidence band -------------------------------------------------------------------------------------
    def band(self):
        cur = self.status.get("evidenceCurrent")
        if cur is True:
            return ""
        reason = self.status.get("evidenceReason")
        if not isinstance(reason, str) or not reason.strip():
            reason = next((m.get("value") for m in self.status_meta if m.get("label") == "UNMEASURED" and m.get("value")), None)
        if not isinstance(reason, str) or not reason.strip():
            reason = self.t("draft_unknown")
            return '<p class="draft-band" role="note"><b>%s</b> %s</p>' % (self.t("draft"), reason)
        return '<p class="draft-band" role="note"><b>%s</b> %s</p>' % (self.t("draft"), esc(reason))

    # -- the slides ----------------------------------------------------------------------------------------------
    def date(self):
        suite = next((m.get("value") for m in self.acc_meta if m.get("label") == "Suite run"), None)
        return day(suite) or day(self.status.get("lastRunAt")) or day(self.status.get("measuredAt"))

    def cover(self):
        d = self.date()
        when = self.t("cover_date", date=d) if d else self.t("cover_nodate")
        return ('<p class="eyebrow">%s</p><h1>%s</h1><p class="big">%s</p><div class="rule"></div><p class="foot">%s</p>'
                % (self.t("cover_eyebrow"), self.t("cover_line", green=self.n_green, total=self.n_total), self.t("cover_sub"), when))

    def glance(self):
        s = self.status
        n_open = len(self.open_rows)
        run_id = s.get("lastRunId")
        bits = [b for b in (esc(s.get("lastRunStatus")) if s.get("lastRunStatus") else None,
                            ("%s %s" % (esc(num(s.get("lastRunMinutes"))), self.t("min"))) if num(s.get("lastRunMinutes")) else None,
                            esc(day(s.get("lastRunAt"))) if day(s.get("lastRunAt")) else None) if b]
        rel = s.get("lastRelease")
        rel_day = day(s.get("lastReleaseAt"))
        figs = [
            ('ok', esc(self.n_green), self.t("fig_green")),
            ('wait' if n_open else 'ok', esc(n_open), self.t("fig_open")),
            ('', self.val(run_id) if run_id else self.nm(), self.t("fig_run") + (": " + " · ".join(bits) if bits else "")),
            ('', self.val(rel) if rel else self.nm(), self.t("fig_release") + (": " + esc(rel_day) if rel_day else "")),
        ]
        cells = "".join('<div class="fig"><p class="num %s">%s</p><p class="lab">%s</p></div>' % (c, n, l) for c, n, l in figs)
        return '<p class="eyebrow">%s</p><h2>%s</h2><div class="figs">%s</div>' % (self.t("glance_eyebrow"), self.t("glance_h"), cells)

    def capabilities(self):
        out = []
        for cap in self.caps:
            cid = cap.get("capability")
            mine = [r for r in self.rows if r.get("capability") == cid]
            total = len(mine)
            counts = dict((k, sum(1 for r in mine if r.get("status") == k)) for k in STATUSES)
            green = counts["green"]
            red = counts["red"]
            rest = total - green - red

            def pct(n):
                return "%.1f" % (100.0 * n / total) if total else "0.0"
            promise = cap.get("promise")
            out.append('<div class="cap"><div><h3>%s</h3>%s</div><div class="bar"><div class="track">'
                       '<div class="fill" style="width:%s%%"></div><div class="fillred" style="width:%s%%"></div>'
                       '<div class="fillwait" style="width:%s%%"></div></div><p class="count">%d/%d</p></div></div>'
                       % (esc(cap.get("title") or cid), '<p class="what">%s</p>' % esc(promise) if promise else "",
                          pct(green), pct(red), pct(rest), green, total))
        body = "".join(out) if out else '<p class="lede">%s</p>' % self.nm()
        return '<p class="eyebrow">%s</p><h2>%s</h2><div class="caps">%s</div>' % (self.t("caps_eyebrow"), self.t("caps_h"), body)

    def rule(self):
        return '<h2>%s</h2><p class="lede">%s</p>' % (self.t("rule_h"), self.t("rule_p"))

    def open_pages(self):
        if not self.open_rows:
            return ['<p class="eyebrow">%s</p><h2>%s</h2><p class="lede">%s</p>'
                    % (self.t("open_eyebrow"), self.t("open_h_none"), self.t("open_none"))]
        pages = [self.open_rows[i:i + PER_PAGE] for i in range(0, len(self.open_rows), PER_PAGE)]
        out = []
        for n, page in enumerate(pages, 1):
            rows = "".join('<tr class="crit" data-ac="%s"><td class="name">%s<span class="area">%s</span></td>'
                           '<td><span class="chip %s">%s</span></td><td>%s</td></tr>'
                           % (esc(r.get("ac")), esc(r.get("ac")), esc(r.get("area")), esc(re.sub(r"[^a-z-]", "", str(r.get("status")))),
                              self.status_label(r.get("status")), esc(r.get("criterion")))
                           for r in page)
            pager = '<span class="page">%s</span>' % self.t("open_page", i=n, n=len(pages)) if len(pages) > 1 else ""
            out.append('<p class="eyebrow">%s%s</p><h2>%s</h2><table class="status open"><tr><th>%s</th><th>%s</th><th>%s</th></tr>%s</table>'
                       % (self.t("open_eyebrow"), pager, self.t("open_h", n=len(self.open_rows)),
                          self.t("col_id"), self.t("col_status"), self.t("col_criterion"), rows))
        return out

    def status_label(self, status):
        key = "st_" + str(status).replace("-", "_")
        return esc(self.copy.get(key, self.copy_fallback.get(key, status)))

    def runs_slide(self):
        unmeasured = any(m.get("label") == "UNMEASURED" for m in self.runs_meta)
        head = '<p class="eyebrow">%s</p><h2>%s</h2>' % (self.t("runs_eyebrow"), self.t("runs_h"))
        if unmeasured:
            return head + '<p class="lede">%s</p>' % self.nm()
        if not self.runs:
            return head + '<p class="lede">%s</p>' % self.t("runs_none")

        def passed(r):
            return str(r.get("status")).upper() in ("PASSED", "PASS")
        n_pass = sum(1 for r in self.runs if passed(r))
        n_fail = len(self.runs) - n_pass
        recent = self.runs[-RUN_CHART:]
        top = max([r.get("minutes") for r in recent if num(r.get("minutes")) is not None] + [0]) or 1
        bars = "".join('<div class="rbar %s" style="height:%.1f%%"></div>'
                       % ("pass" if passed(r) else "fail", 100.0 * (r.get("minutes") if num(r.get("minutes")) is not None else 0) / top)
                       for r in recent)
        table = "".join('<tr><td class="name">%s</td><td>%s</td><td><span class="chip %s">%s</span></td><td>%s</td></tr>'
                        % (esc(r.get("run")), self.val(day(r.get("at"))), "green" if passed(r) else "red", esc(r.get("status")),
                           ("%s %s" % (esc(num(r.get("minutes"))), self.t("min"))) if num(r.get("minutes")) is not None else self.nm())
                        for r in reversed(self.runs[-RUN_ROWS:]))
        return (head + '<p class="note">%s</p><div class="chart" aria-hidden="true">%s</div>'
                '<table class="status"><tr><th>%s</th><th>%s</th><th>%s</th><th>%s</th></tr>%s</table>'
                % (self.t("runs_sum", n=len(self.runs), p=n_pass, f=n_fail), bars,
                   self.t("col_run"), self.t("col_date"), self.t("col_result"), self.t("col_minutes"), table))

    def readiness(self):
        s = self.status
        done, total = num(s.get("acceptanceDone")), num(s.get("acceptanceTotal"))
        acc = "%s/%s" % (esc(done), esc(total)) if done is not None and total is not None else self.nm()
        score = num(s.get("score"))
        sc = "%s/100" % esc(score) if score is not None else self.nm()
        band = ' <span class="note">%s</span>' % esc(s.get("band")) if s.get("band") else ""
        reasons = s.get("readinessReasons")
        if reasons is None or not isinstance(reasons, list):
            why = '<p class="a">%s</p>' % self.nm()
        elif not reasons:
            why = '<p class="a">%s</p>' % self.t("ready_none")
        else:
            why = '<p class="a">%s</p><ul>%s</ul>' % (self.t("ready_why"), "".join("<li>%s</li>" % esc(x) for x in reasons))
        return ('<p class="eyebrow">%s</p><h2>%s</h2><div class="split">'
                '<div class="card"><p class="num ok">%s</p><p class="q">%s</p><p class="a">%s</p></div>'
                '<div class="card"><p class="num wait">%s%s</p><p class="q">%s</p><p class="a">%s</p>%s</div></div>'
                % (self.t("ready_eyebrow"), self.t("ready_h"), acc, self.t("ready_acc_q"), self.t("ready_acc_a"),
                   sc, band, self.t("ready_score_q"), self.t("ready_score_a"), why))

    def reading(self, lang_note):
        rows = "".join('<tr><td class="name">%s</td><td>%s</td></tr>' % (self.status_label(k), esc(self.copy.get("sd_" + k.replace("-", "_"), self.copy_fallback.get("sd_" + k.replace("-", "_"), ""))))
                       for k in STATUSES)
        note = '<p class="lang-note">%s</p>' % lang_note if lang_note else ""
        return ('<p class="eyebrow">%s</p><h2>%s</h2><table class="status"><tr><th>%s</th><th>%s</th></tr>%s</table>'
                '<p class="note">%s</p>%s' % (self.t("read_eyebrow"), self.t("read_h"), self.t("col_status"), self.t("col_means"),
                                              rows, self.t("read_note"), note))

    def slides(self, lang_note):
        band = self.band()
        plan = [("cover", self.cover(), "dark"), ("glance", self.glance(), ""), ("capabilities", self.capabilities(), ""),
                ("rule", self.rule(), "accent")]
        plan += [("open", p, "") for p in self.open_pages()]
        plan += [("runs", self.runs_slide(), ""), ("readiness", self.readiness(), ""), ("reading", self.reading(lang_note), "dark")]
        out = []
        for n, (kind, body, theme) in enumerate(plan, 1):
            out.append('<section class="slide" data-kind="%s" data-theme="%s" id="slide-%d">%s%s<p class="pos">%d / %d</p></section>'
                       % (kind, theme or "light", n, band, body, n, len(plan)))
        return "\n".join(out)


def build(data_dir, template_path, config_path):
    data = [load_dataset(data_dir, n) for n in DATASETS]
    tpl, tables = read_template(template_path)
    key, unknown, warning = pick_language(config_path, tables)
    deck = Deck(tables[key], tables["en"], data)
    lang_note = None
    if unknown is not None:
        lang_note = deck.t("lang_note", lang=unknown)
        warning = 'language.artifacts "%s" has no copy table: English' % unknown
    values = {"lang": esc(key), "title": deck.t("title"), "prev": deck.t("nav_prev"), "next": deck.t("nav_next"),
              "slides": deck.slides(lang_note)}
    page = re.sub(r"\{\{(\w+)\}\}", lambda m: values.get(m.group(1), m.group(0)), tpl)
    return page, warning


def open_best_effort(path):
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        pass                                    # the path was printed


def main(argv=None):
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description="render the executive acceptance deck from the four exec-view datasets")
    ap.add_argument("--data", default=os.path.join("reports", "exec"), help="directory holding the exec-*.json datasets")
    ap.add_argument("--out", default=None, help="the deck to write (default: exec-deck.html inside --data)")
    ap.add_argument("--config", default="uscha.config.json", help="project config, read for language.artifacts only")
    ap.add_argument("--template", default=os.path.join(here, "exec-deck.template.html"))
    ap.add_argument("--no-open", action="store_true", help="write the file but do not open it")
    args = ap.parse_args(argv)
    out = args.out or os.path.join(args.data, "exec-deck.html")
    try:
        page, warning = build(args.data, args.template, args.config)
    except Refusal as exc:
        print("[exec-deck-render] %s" % exc, file=sys.stderr)
        return 2
    if warning:
        print("[exec-deck-render] %s" % warning, file=sys.stderr)
    out_abs = os.path.abspath(out)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)
    tmp = out_abs + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(page)
    os.replace(tmp, out_abs)
    print("[exec-deck-render] wrote %s" % out_abs)
    print("[exec-deck-render]   OPEN IT:  %s" % out_abs)
    if not args.no_open:
        open_best_effort(out_abs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
