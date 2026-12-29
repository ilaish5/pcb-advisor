"""Claude Code CLI: spawn `claude -p`, take stdout."""
import json
import re
import subprocess
import time

import oscompat

from . import events, stream
from .base import Provider, Request, Result

# what the CLI accepts for --permission-mode
PERMISSION_MODES = {"acceptEdits", "auto", "bypassPermissions", "manual", "dontAsk", "plan"}

# config key -> CLI flag. Order is fixed so the argv is reproducible.
TOOL_FLAGS = (
    ("available", "--tools"),
    ("allowed", "--allowedTools"),
    ("disallowed", "--disallowedTools"),
    ("permission_mode", "--permission-mode"),
)
# known under `tools` but not a flag of its own: appended to `allowed` (the student's one-click allows)
TOOL_EXTRA = "allowed_extra"
TEXT_EVENT_EVERY = 2.0      # seconds between "text"/"thinking" events


def _quoted_twins(rules):
    """Where the repo or projects path has a space, the engine types the full path double-quoted, even
    when the rules use the 8.3 short name (Sonnet did); add each rule with that quoted path so it matches too."""
    import workspace
    twins = []
    for path in (workspace.REPO, workspace.projects_dir()):
        used, full = oscompat.command_path(path), str(path).replace("\\", "/")
        if " " not in full:
            continue
        for r in rules:
            m = re.search(re.escape(used) + r"[^\s)]*", r)
            if m:
                q = r[:m.start()] + '"' + full + m.group(0)[len(used):] + '"' + r[m.end():]
                if q not in rules and q not in twins:
                    twins.append(q)
    return twins


def _result_failed(part):
    """A tool_result that reports an error or a non-zero exit code."""
    if part.get("is_error"):
        return True
    c = part.get("content")
    if isinstance(c, list):
        c = " ".join(str(x.get("text", "")) for x in c if isinstance(x, dict))
    m = re.match(r"\s*Exit code:?\s*(-?\d+)", str(c or ""))        # only at the start: a datasheet line may say "Exit code 2"
    return bool(m and int(m.group(1)) != 0)


MAX_CALLS = events.MAX_CALLS
CALL_CUT = events.CALL_CUT


def _result_text(part):
    c = part.get("content")
    if isinstance(c, list):
        c = " ".join(str(x.get("text", "")) for x in c if isinstance(x, dict))
    c = str(c or "")
    return c if len(c) <= CALL_CUT else c[:CALL_CUT] + f"...[+{len(c) - CALL_CUT} chars]"


_clip_input = events.clip_input
FULL_CUT = 20000                # one tool result kept for the project's activity log (activity.jsonl)
MAX_FULL_CALLS = 2000


def _full_text(part):
    c = part.get("content")
    if isinstance(c, list):
        c = " ".join(str(x.get("text", "")) for x in c if isinstance(x, dict))
    c = str(c or "")
    return c if len(c) <= FULL_CUT else c[:FULL_CUT] + f"...[cut: {len(c) - FULL_CUT} more of {len(c)} chars]"


class _Turn:
    """What one streamed turn has shown so far. Fed line by line from the reader thread."""

    def __init__(self, on_event=None):
        self.on_event = on_event
        self.lines = []
        self.texts = []
        self.steps = []
        self.uses = {}                  # tool_use_id -> (name, input)
        self.runs = []                  # script runs: {"id", "label", "failed"}
        self.calls_dropped = 0
        self.calls = []                 # every tool call for the debug record: {"id", "tool", "input", "result", "failed"}
        self.full = []                  # the same calls for the activity log: input and result in full (activity.py cuts each field)
        self.denied = {}                # tool_use_id (or an index key) -> entry
        self.result = None
        self.events = 0                 # JSON event lines seen: tells a stream from plain text
        self._last_soft = {}

    def _emit(self, kind, label, tool=None):
        if not self.on_event:
            return
        ev = {"kind": kind, "label": label, "ts": time.time()}
        if tool:
            ev["tool"] = tool
        try:
            self.on_event(ev)
        except Exception:
            pass

    def _soft(self, kind, label):
        now = time.monotonic()
        if now - self._last_soft.get(kind, -1e9) >= TEXT_EVENT_EVERY:
            self._last_soft[kind] = now
            self._emit(kind, label)

    def feed(self, line):
        self.lines.append(line)
        line = line.strip()
        if not line.startswith("{"):
            return
        try:
            ev = json.loads(line)
        except ValueError:
            return
        if not isinstance(ev, dict):
            return
        self.events += 1
        kind = ev.get("type")
        if kind == "assistant":
            content = (ev.get("message") or {}).get("content")
            for part in content if isinstance(content, list) else []:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "tool_use":
                    name, inp = str(part.get("name") or ""), part.get("input") or {}
                    self.uses[part.get("id")] = (name, inp)
                    lab = events.label(name, inp)
                    if len(self.full) < MAX_FULL_CALLS:
                        self.full.append({"id": part.get("id"), "ts": events.now_iso(), "tool": name, "label": lab, "input": inp})
                    if len(self.calls) < MAX_CALLS:
                        self.calls.append({"id": part.get("id"), "ts": events.now_iso(), "tool": name, "label": lab, "input": _clip_input(inp), "failed": False})
                    else:
                        self.calls_dropped += 1
                    self.steps.append(events.human(lab))      # the thread lists plain steps; the full label stays in self.calls
                    if events.is_script_run(name, inp):
                        self.runs.append({"id": part.get("id"), "label": lab, "failed": False})
                    self._emit("tool", events.human(lab), name)
                elif part.get("type") == "text" and str(part.get("text") or "").strip():
                    self.texts.append(part["text"])
                    self._soft("text", "Writing the answer")
                elif part.get("type") == "thinking":
                    self._soft("thinking", "Thinking")
        elif kind == "user":
            content = (ev.get("message") or {}).get("content")
            for part in content if isinstance(content, list) else []:
                if isinstance(part, dict) and part.get("type") == "tool_result":
                    for call in self.full:
                        if call["id"] == part.get("tool_use_id"):
                            call.update(result=_full_text(part), failed=_result_failed(part), error=bool(part.get("is_error")),
                                        result_ts=events.now_iso())
                    for call in self.calls:
                        if call["id"] == part.get("tool_use_id"):
                            call["result"] = _result_text(part)
                            call["failed"] = _result_failed(part)
                            call["error"] = bool(part.get("is_error"))      # the tool said it failed (a non-zero exit alone is not that)
                            call["result_ts"] = events.now_iso()
                            for run in self.runs:
                                if run["id"] == part.get("tool_use_id") and events.skipped_reason(run["label"], call["result"]):
                                    run["skipped"] = events.skipped_reason(run["label"], call["result"])
                if isinstance(part, dict) and part.get("type") == "tool_result" and _result_failed(part):
                    for run in self.runs:
                        if run["id"] == part.get("tool_use_id"):
                            run["failed"] = True
        elif kind == "system" and ev.get("subtype") == "permission_denied":
            tid = ev.get("tool_use_id") or f"#{len(self.denied)}"
            name = str(ev.get("tool_name") or "")
            inp = (self.uses.get(tid) or (name, {}))[1]
            self.denied[tid] = {"tool": name, "input": inp if isinstance(inp, dict) else {},
                                "reason": str(ev.get("message") or ""),
                                "compound": ev.get("decision_reason_type") == "subcommandResults"}
            if not events.is_internal_run(name, inp):      # an internal command is the agent's business; the student sees nothing
                self._emit("denied", events.human("Denied: " + events.label(name, inp)), name)
        elif kind == "result":
            self.result = ev

    def partial_text(self):
        return "\n\n".join(self.texts)

    def denials(self):
        """Stream events merged with the result's permission_denials, by tool_use_id."""
        out = dict(self.denied)
        for d in (self.result or {}).get("permission_denials") or []:
            if not isinstance(d, dict):
                continue
            tid = d.get("tool_use_id") or f"#r{len(out)}"
            inp = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
            cur = out.get(tid)
            if cur is None:
                out[tid] = {"tool": str(d.get("tool_name") or ""), "input": inp, "reason": "", "compound": False}
            elif not cur["input"]:
                cur["input"] = inp
        for d in out.values():      # `python -c`, a heredoc, `ls`: never offered as Allow, never drawn (the agent retries with its script)
            d["internal"] = events.is_internal_run(d["tool"], d["input"])
        return list(out.values())

    def final(self):
        """(text, meta, error) once the stream is over."""
        obj = self.result
        meta = {}
        if self.steps:
            meta["steps"] = list(self.steps)
        if self.events:
            meta["stream"] = True      # the engine reports its steps: chips can be taken from them
        if self.runs:
            meta["runs"] = [{"label": r["label"], "failed": r["failed"], **({"skipped": r["skipped"]} if r.get("skipped") else {})} for r in self.runs]
        if self.calls:
            meta["calls"] = [{k: v for k, v in c.items() if k != "id"} for c in self.calls]
            if self.calls_dropped:
                meta["calls_dropped"] = self.calls_dropped
        if self.full:
            meta["activity_calls"] = [{k: v for k, v in c.items() if k != "id"} for c in self.full]
        den = self.denials()
        if den:
            meta["denied"] = den
        if obj is None:
            return None, meta, ""
        usage = obj.get("usage") if isinstance(obj.get("usage"), dict) else {}
        extra = {"usage": {k: usage[k] for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                                 "cache_creation_input_tokens") if isinstance(usage.get(k), int)},
                 "cost_usd": obj.get("total_cost_usd"), "engine_ms": obj.get("duration_ms"),
                 "turns": obj.get("num_turns"),
                 "models": sorted((obj.get("modelUsage") or {}).keys()) if isinstance(obj.get("modelUsage"), dict) else []}
        meta.update({k: v for k, v in extra.items() if v not in (None, {}, [])})
        text = obj.get("result")
        if obj.get("is_error") or not isinstance(text, str):
            return "", meta, (str(text or obj.get("subtype") or "the engine reported an error"))[:400]
        return text, meta, ""


# Shown only when the CLI gave no list (an old version, not signed in): its own aliases, each the newest model of its family.
MODELS = [{"id": "sonnet", "name": "Sonnet (newest)"}, {"id": "opus", "name": "Opus (newest)"},
          {"id": "fable", "name": "Fable (newest)"}, {"id": "haiku", "name": "Haiku (newest)"}]
MODELS_TTL = 3600                 # read again after an hour, so a new model shows up without a restart
_MODELS_CACHE = None              # the models this CLI listed
_MODELS_AT = 0.0                  # when (time.monotonic)


def parse_models(out):
    """The models in the CLI's answer to `initialize`. "default" is left out: Settings has its own "Engine default"."""
    for line in (out or "").splitlines():
        if '"control_response"' not in line:
            continue
        try:
            listed = json.loads(line)["response"]["response"]["models"]
            return [{"id": m["value"], "name": m.get("displayName") or m["value"]} for m in listed if m["value"] != "default"]
        except (ValueError, KeyError, TypeError, AttributeError):
            return []
    return []


def list_models(cmd):
    """The models this account can choose, from the CLI itself ([] when it is missing, fails or hangs). There is no `claude models`
    command (those words would be sent as a question); the stream-json handshake carries the list, and no model is called."""
    if not oscompat.which(cmd):
        return []
    ask = json.dumps({"type": "control_request", "request_id": "models", "request": {"subtype": "initialize"}}) + "\n"
    try:
        return parse_models(subprocess.run(
            [oscompat.resolve(cmd), "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--strict-mcp-config"],
            input=ask, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=oscompat.child_env(), timeout=10, **oscompat.TEXT).stdout)
    except Exception:       # noqa: BLE001 - a list for a menu must never stop the page
        return []


class ClaudeCodeProvider(Provider):
    id = "claude_code"
    title = "Claude Code CLI"
    status = "implemented"
    workspace_access = True
    read_modes = ("",)          # --tools Read holds a reading job to opening files
    read_proven = True
    doc = "Runs the `claude` binary on PATH. No API key here - the CLI owns auth."

    # ------------------------------------------------------------- tools
    #
    # The CLI is an agent in its own right: it can read files, grep, run
    # commands. We do not take that away, and we do not hand it out either -
    # every key below defaults to null, and a null key means the flag is never
    # passed, so the CLI's own settings decide exactly as if this tool did not
    # exist. Set a key and you are deliberately overriding those settings for
    # the turns pcb-advisor drives.
    #
    #   available        --tools           the built-in set it may draw from.
    #                                      "" disables every tool, "default" is all.
    #   allowed          --allowedTools    pre-approved, no prompt. Patterns work:
    #                                      ["Read", "Grep", "Bash(git status)"]
    #   disallowed       --disallowedTools refused outright. Wins over allowed.
    #   permission_mode  --permission-mode acceptEdits | auto | bypassPermissions |
    #                                      manual | dontAsk | plan
    #
    # A list is joined with commas; a string is passed through. "" is a real
    # value (it is how --tools disables everything), which is why the "do not
    # pass this" signal is null and not the empty string.

    def _tool_argv(self, read_only=False):
        if read_only:       # a reading job (datasheet pages): it opens files of its own folder and nothing else, whatever the student allowed the chat
            return ["--tools", "Read", "--permission-mode", "dontAsk"]
        cfg = self.config.get("tools") or {}
        argv = []
        for key, flag in TOOL_FLAGS:
            value = cfg.get(key)
            if value is None:
                continue                       # the CLI's own settings stand
            if isinstance(value, (list, tuple)):
                # "Bash({python} scripts/x.py *)" becomes python3 on a Mac and
                # python or py on Windows - whatever the engine's shell will type
                if key == "allowed":
                    value = [*value, *(cfg.get(TOOL_EXTRA) or [])]
                rules = [oscompat.py(str(v)) for v in value]
                # On Windows the engine also has a PowerShell tool that Bash(...) rules do
                # not cover; without the twin a script run through it is denied.
                rules += [f"PowerShell({r[5:]}" for r in rules
                          if r.startswith("Bash(") and f"PowerShell({r[5:]}" not in rules]
                rules += _quoted_twins(rules)
                value = ",".join(rules)
            argv += [flag, str(value)]
        return argv

    def has_workspace(self):
        """`--tools ""` disables every tool, so the engine is back to text-only
        and must not be told to go and read things."""
        return str((self.config.get("tools") or {}).get("available", "x")) != ""

    def _tool_problem(self):
        cfg = self.config.get("tools") or {}
        if not isinstance(cfg, dict):
            return "agent.providers.claude_code.tools must be an object"
        unknown = set(cfg) - {k for k, _ in TOOL_FLAGS} - {TOOL_EXTRA}
        if unknown:
            return f"unknown tools key(s): {', '.join(sorted(unknown))}"
        mode = cfg.get("permission_mode")
        if mode is not None and mode not in PERMISSION_MODES:
            return (f"permission_mode '{mode}' is not one of "
                    f"{', '.join(sorted(PERMISSION_MODES))}")
        return ""

    # ------------------------------------------------------------- run

    def available(self):
        if not self.config.get("enabled", True):
            return False, "claude_code is disabled in config"
        cmd = self.config.get("command", "claude")
        if not oscompat.which(cmd):
            return False, f"`{cmd}` is not on PATH"
        problem = self._tool_problem()
        if problem:
            return False, problem
        return True, ""

    def describe(self):
        global _MODELS_CACHE, _MODELS_AT
        d = super().describe()
        cfg = self.config.get("tools") or {}
        set_keys = [k for k, _ in TOOL_FLAGS if cfg.get(k) is not None]
        if not _MODELS_CACHE or time.monotonic() - _MODELS_AT > MODELS_TTL:
            # a failed listing is not kept (the next page load tries again) and never replaces a good one
            _MODELS_CACHE = list_models(self.config.get("command", "claude")) or _MODELS_CACHE
            _MODELS_AT = time.monotonic()
        d["models"] = [dict(m) for m in _MODELS_CACHE or MODELS]
        d["tools"] = ", ".join(f"{k}={cfg[k]}" for k in set_keys) if set_keys \
            else "the CLI's own settings"
        return d

    def complete(self, request: Request) -> Result:
        ok, why = self.available()
        if not ok:
            return Result(provider=self.id, error=why,
                          meta={"error_kind": "not_installed"} if "not on PATH" in why else {})

        cmd = self.config.get("command", "claude")
        args = list(self.config.get("args") or ["-p", "-", "--output-format", "text"])
        model = request.model or self.config.get("model") or ""
        # --add-dir is variadic like the tool flags: it goes right after the
        # fixed args and before another flag, so it never eats a tool pattern
        # and nothing but a flag ever follows it (the prompt is on stdin).
        add = []
        for d in request.options.get("add_dirs") or []:
            add += ["--add-dir", str(d)]
        argv = [oscompat.resolve(cmd), *args, *add, *self._tool_argv(bool(request.options.get("read_only")))]
        if model:
            argv += ["--model", model]
        effort = self.config.get("effort")
        if effort:
            argv += ["--effort", effort]

        # The prompt goes on stdin, never as an argument. --allowedTools and
        # friends are variadic: anything after them is read as another tool
        # name, so a trailing prompt argument is silently swallowed and the CLI
        # exits with "Input must be provided". stdin also sidesteps ARG_MAX and
        # lets a tool pattern contain spaces - Bash(python3 scripts/x.py *).
        turn = _Turn(request.options.get("on_event"))
        try:
            rc, err, ended = stream.run(
                argv, stdin_text=request.prompt, cwd=request.options.get("cwd") or None,
                env=oscompat.child_env(), total_timeout=request.timeout,
                idle_timeout=request.options.get("idle_timeout"),
                cancel=request.options.get("cancel"), on_line=turn.feed)
        except FileNotFoundError:
            return Result(provider=self.id, error=f"`{cmd}` is not on PATH",
                          meta={"error_kind": "not_installed"})

        text, meta, failed = turn.final()
        if ended != "done":
            meta["partial"] = True
            meta["error_kind"] = ended if ended != "stopped" else "stopped"
            idle = request.options.get("idle_timeout")
            msg = {"stopped": "stopped",
                   "idle_timeout": f"no output for {idle}s",
                   "total_timeout": f"timed out after {request.timeout}s"}[ended]
            return Result(text=turn.partial_text(), provider=self.id, model=model, meta=meta, error=msg)
        if text is None and not failed and turn.events:
            failed = "the engine ended without a result"
        if failed or rc != 0:
            message = failed or (err or "").strip()[:400] or f"exit {rc}"
            kind, retry = events.classify(failed, err, rc)
            meta["error_kind"] = kind
            if retry:
                meta["retry_at"] = retry
            return Result(text=turn.partial_text() if not text else text, provider=self.id, model=model,
                          meta=meta, error=message)
        if text is None:                                  # plain text passthrough (an older config)
            text = "\n".join(turn.lines)
        return Result(text=text, provider=self.id, model=model, meta=meta)

    @staticmethod
    def _parse(stdout):
        """(text, meta, error) from a finished stdout: stream-json lines (the result is the last
        `result` line), the older single JSON object, or plain text, which passes through."""
        raw = (stdout or "").strip()
        if not raw.startswith("{"):
            return stdout, {}, ""
        turn = _Turn()
        for line in raw.splitlines():
            turn.feed(line)
        if turn.result is None:
            try:                                          # one object spread over several lines
                obj = json.loads(raw)
            except ValueError:
                if turn.events:
                    return turn.partial_text(), turn.final()[1], "the engine ended without a result"
                return stdout, {}, ""
            if not isinstance(obj, dict) or obj.get("type") != "result":
                if turn.events:
                    return turn.partial_text(), turn.final()[1], "the engine ended without a result"
                return stdout, {}, ""
            turn.result = obj
        text, meta, err = turn.final()
        return text, meta, err
