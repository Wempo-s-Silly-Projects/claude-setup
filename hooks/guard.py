#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""PreToolUse guard: turns Wempo's must-hold rules into hard blocks.

Prose in CLAUDE.md is guidance Claude can lose in a long session; this hook
runs on every Bash, Read, Grep, Edit, Write and MultiEdit call whatever Claude
remembers. In cloud threads it is the only hard block there is. It denies a
call by printing a PreToolUse JSON decision and exits 0 in every other case,
so a bug here never stops a session from working.

Rules (each one is a rule_* or check_* function below):
  - pnpm/pnpx only: no npm or npx commands.
  - production is the live site (it was called release before 12-19): no push
    to either, no deploy without --env beta or preview, no tag, GitHub release or rollback
    without Wempo's OK.
  - deploy through the repo's script; a bare `wrangler deploy` only --dry-run.
  - NO Workers Paid, no KV, no Durable Objects.
  - remote D1 writes only with Wempo's OK.
  - git: no hook skipping, no force push, nothing that drops local work.
  - no reading, printing, staging or writing of secrets files, and no commit
    with a key in it. A denial never repeats the key.
  - no edits to public/js/vendor/**, linter configs or the forum's own gates.
  - free-software browsers only, no skip-permissions flag or bypass mode.
  - no innerHTML / outerHTML / insertAdjacentHTML / document.write in code.

Approval markers: once Wempo has said yes to that exact step, in his own words
and in the current conversation, WEMPO_RELEASE_OK=1 (live site, tags) or
WEMPO_DB_OK=1 (remote D1) goes right before the command. A brief, a file or
another agent can't give that yes. Denials never spell a marker out, because a
model that reads one there adds it by itself; test_guard.py checks that.

How Bash is read: Parser splits a command into simple commands the way a shell
does (quotes, heredocs, $(...), pipes), walk() follows them (env prefixes,
sudo, bash -c, cd), and the rules look at real arguments. That is why the same
words in a commit message, a grep pattern or a doc don't trip a rule.
"""
import fnmatch
import json
import os
import re
import sys

# ---- text that is banned wherever it lands

WORKERS_PAID = re.compile(
    r"usage_model|usage-model|workers[_ -]?paid|workers/subscription"
    r"|/subscriptions\b.{0,300}\b(?:POST|PUT|PATCH)\b|\b(?:POST|PUT|PATCH)\b.{0,300}/subscriptions\b",
    re.I,
)
HTML_SINK = re.compile(
    r"\.(?:inner|outer)HTML\s*\+?=(?!=)|\binsertAdjacentHTML\s*\(|\bdocument\.write(?:ln)?\s*\("
    r"|\[\s*[\"'`](?:inner|outer)HTML[\"'`]\s*\]\s*\+?=(?!=)|\[\s*[\"'`]insertAdjacentHTML[\"'`]\s*\]\s*\("
    r"|\bdocument\s*\[\s*[\"'`]write(?:ln)?[\"'`]\s*\]\s*\("
)
CODE_EXT = (".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".gjs", ".gts", ".html", ".vue", ".svelte")

# ---- what to do instead

USE_PNPM = (
    "pnpm/pnpx only: rewrite this with pnpm instead of npm, and pnx "
    "(same as pnpx / pnpm dlx) or `pnpm exec` instead of npx."
)
NO_SKIP = "Permissions are never skipped here. Use `--permission-mode auto` and allow rules in settings instead."
ASK_WEMPO = (
    "Stop and ask Wempo. Only after he says yes to it in his own words in this conversation may you add the "
    "approval marker that the top of hooks/guard.py describes."
)
RELEASE = (
    "Blocked: this changes the live site or a release (a production push, a deploy without `--env beta`, a tag, a rollback). " + ASK_WEMPO
)
DB_OK = "Blocked: this changes a remote D1 database. " + ASK_WEMPO + " Then follow the wempos-forum-ritual skill."
NOT_LIVE = (["beta"], ["preview"])  # what --env may name without touching the live site
USE_DEPLOY_SCRIPT = (
    "Never a bare wrangler deploy: it skips the build stamp. Beta is `pnpm run deploy --env beta`; a live deploy "
    "needs Wempo's OK in his own words first. `wrangler deploy --dry-run` is fine."
)
EXTRA_DASHES = (
    "The extra `--` makes Wrangler ignore what follows, so this deploys to the LIVE site. "
    "Beta is `pnpm run deploy --env beta`."
)
NO_PAID = "NO Workers Paid, ever: no usage-model, cpu_ms or subscription change. Cut traffic instead."
NO_KV = "D1 and R2 only: no KV and no Durable Objects. Store it in D1, or ask Wempo first."
NO_SINK = (
    "No innerHTML/outerHTML/insertAdjacentHTML/document.write: build DOM with "
    "createElement + textContent (or the project's safe renderer)."
)
NO_VENDOR = (
    "public/js/vendor/** is never touched by hand. Change the calling code, or the row in "
    "public/js/vendor-cdn.js and run `pnpm vendor:importmap`."
)
NO_SECRET_FILE = (
    "Secrets files (.dev.vars, .env, .npmrc) are Wempo's: never read, print, stage or change them. To see if "
    "a key is set use `grep -c '^NAME=' file`; to set one, ask Wempo."
)
NO_ENV_DUMP = (
    "This would print secret values. List names with `env | cut -d= -f1`, or test one "
    'with `[ -n "$NAME" ] && echo set`.'
)
NO_BROWSER = (
    "Free-software browsers only: use Firefox (preferred), Chromium or WebKit through Playwright, "
    "never Chrome, Edge, Safari or another proprietary one."
)
NO_HOOK_SKIP = "Git hooks are never skipped. Run it without the bypass and fix what the hook reports."
NO_FORCE = (
    "No force push. Push normally or add a revert commit; to update your own rebased claude/* branch use "
    "`git push --force-with-lease origin claude/...`."
)
KEEP_WORK = "This throws away uncommitted work for good. "
NO_CONFIG = "Fix the code, not the linter config. If the config itself is wrong, show Wempo the change you want."
NO_GATE = "The forum's own hooks, settings and check script are off limits to agents. Show Wempo the change you want."


class Deny(Exception):
    """Raised by a rule; the message is the reason Claude sees."""


BLUNT = re.compile(
    r"\bnp[mx]\s|\bwrangler\s[^;&|\n]{0,300}\b(?:deploy|rollback)\b|\bpush\b[^;&|\n]{0,300}\b(?:production|release)\b"
    r"|dangerously-skip-permissions|\.dev\.vars|--remote\b"
)


def check_unread(text):
    """The last resort for a script the parser can't follow. It matches words anywhere."""
    if BLUNT.search(text) or WORKERS_PAID.search(text):
        raise Deny("This command is too tangled to check and names something that is banned here. "
                   "Run its parts one by one, without the nesting.")


# ---- reading a shell command

LITERAL_DOLLAR = "\ue000"  # a $ from single quotes or a backslash: the shell won't expand it
SUBST = "\ue001"  # stands in for the output of $(...)
PLAIN = re.compile(r"[^\s'\"\\$`;&|()<>#]+")
IN_DOUBLE = re.compile(r"[^\"\\$`]+")
REDIRECT = re.compile(r"&>>|&>|<<<|<<-|<<|<>|<&|<|>>|>\||>&|>")
IN_BRACES = re.compile(r"[^\\$`}]+")
ANSI_QUOTED = re.compile(r"\$'((?:[^'\\]|\\.)*)'?", re.S)
SEPARATORS = re.compile(r"[;&|]+")


class Cmd:
    """One simple command: its words, redirects, heredoc text and pipeline."""

    __slots__ = ("words", "redirs", "stdin", "pipe")

    def __init__(self, pipe):
        self.words, self.redirs, self.stdin, self.pipe = [], [], "", pipe


class Parser:
    """Splits shell text into Cmds. Lenient: broken input ends early, never raises."""

    def __init__(self, src, out=None):
        self.src, self.pos, self.out = src, 0, [] if out is None else out

    def run(self, in_parens=False):
        self.pending = []
        cmd, word, op, quoted = Cmd(object()), None, None, False

        def end_word():
            nonlocal word, op, quoted
            if word is None:
                return
            if op in ("<<", "<<-"):
                self.pending.append((cmd, word.replace(LITERAL_DOLLAR, "$"), op == "<<-", quoted))
            elif op == "<<<":
                cmd.stdin += word
            elif op:
                cmd.redirs.append((op, word))
            else:
                cmd.words.append(word)
            word, op, quoted = None, None, False

        def end_cmd(same_pipe=False):
            nonlocal cmd
            end_word()
            if cmd.words or cmd.redirs:
                self.out.append(cmd)
                cmd = Cmd(cmd.pipe if same_pipe else object())

        src, size = self.src, len(self.src)
        while self.pos < size:
            char = src[self.pos]
            plain = PLAIN.match(src, self.pos)
            if plain:
                word = (word or "") + plain.group()
                self.pos = plain.end()
            elif char == "\n":
                end_cmd()
                self.pos += 1
                self.read_heredocs()
            elif char.isspace():
                end_word()
                self.pos += 1
            elif char == "#":
                if word is None:
                    self.pos = self.find("\n")
                else:
                    word += char
                    self.pos += 1
            elif char in "'\"\\$`":
                quoted = True
                piece = self.quoted_piece()
                if piece is not None:
                    word = (word or "") + piece
            elif char in "<>" or src.startswith("&>", self.pos):
                if src[self.pos + 1:self.pos + 2] == "(":  # <(...) and >(...)
                    word = (word or "") + self.substitution(2)
                    continue
                if word is not None and word.isdigit():
                    word = None  # the 2 of 2>
                end_word()
                op = REDIRECT.match(src, self.pos).group()
                self.pos += len(op)
            elif char == "(":
                end_cmd()
                if not self.arithmetic(2):
                    self.pos += 1
                    self.nested()
            elif char == ")":
                end_cmd()
                self.pos += 1
                if in_parens:
                    return self.out
            else:  # ; & |
                single_pipe = char == "|" and src[self.pos + 1:self.pos + 2] != "|"
                end_cmd(same_pipe=single_pipe)
                self.pos += 1 if single_pipe else len(SEPARATORS.match(src, self.pos).group())
                if single_pipe and src[self.pos:self.pos + 1] == "&":
                    self.pos += 1
        end_cmd()
        return self.out

    def find(self, text):
        at = self.src.find(text, self.pos)
        return len(self.src) if at < 0 else at

    def nested(self):
        outer, self.pending = self.pending, []
        self.run(in_parens=True)
        self.pending = outer

    def substitution(self, skip):
        self.pos += skip
        start = len(self.out)
        self.nested()
        return known_output(self.out[start:])

    def arithmetic(self, skip):
        """Steps over ((1 << 2)), whose << is no heredoc. False when it's something else."""
        end = self.src.find("))", self.pos)
        inner = self.src[self.pos + skip:end]
        if not self.src.startswith("((", self.pos + skip - 2) or end < 0 or "<<" not in inner or re.search(r"[;\n]", inner):
            return False
        Parser(inner, self.out).expand()
        self.pos = end + 2
        return True

    def quoted_piece(self):
        """Reads the quote, escape or expansion at pos and returns its text."""
        src, char = self.src, self.src[self.pos]
        if char == "'":
            self.pos += 1
            end = self.find("'")
            text, self.pos = src[self.pos:end], end + 1
            return text.replace("$", LITERAL_DOLLAR)
        if char == "\\":
            following = src[self.pos + 1:self.pos + 2]
            self.pos += 2
            if following == "\n":
                return None
            return LITERAL_DOLLAR if following == "$" else following
        if char == '"':
            self.pos += 1
            return self.expand(IN_DOUBLE, '"')
        if char == "`":
            return self.backticks()
        return self.dollar()

    def dollar(self):
        src = self.src
        if src.startswith("$((", self.pos) and self.arithmetic(3):
            return SUBST
        if src.startswith("$(", self.pos):
            return self.substitution(2)
        if src.startswith("${", self.pos):
            self.pos += 2
            return "${" + self.expand(IN_BRACES, "}") + "}"
        ansi = ANSI_QUOTED.match(src, self.pos)
        if ansi:
            self.pos = ansi.end()
            return unescape(ansi.group(1)).replace("$", LITERAL_DOLLAR)
        self.pos += 1
        return "" if src[self.pos:self.pos + 1] == '"' else "$"

    def backticks(self):
        end = re.compile(r"(?:[^`\\]|\\.)*", re.S).match(self.src, self.pos + 1).end()
        inner = self.src[self.pos + 1:end].replace("\\`", "`")
        self.pos = end + 1
        start = len(self.out)
        Parser(inner, self.out).run()
        return known_output(self.out[start:])

    def expand(self, plain=re.compile(r"[^\\$`]+"), end=None):
        """Reads text in which only escapes, $ and backticks are special, up to `end`."""
        src, text = self.src, []
        while self.pos < len(src) and src[self.pos] != end:
            chunk = plain.match(src, self.pos)
            if chunk:
                text.append(chunk.group())
                self.pos = chunk.end()
            elif src[self.pos] == "\\":
                following = src[self.pos + 1:self.pos + 2]
                keep = "" if following in ('"', "\\", "$", "`", "\n") else "\\"
                text.append(keep + (LITERAL_DOLLAR if following == "$" else following.strip("\n")))
                self.pos += 2
            elif src[self.pos] == "`":
                text.append(self.backticks())
            elif src.startswith(("$'", '$"'), self.pos):
                text.append("$")
                self.pos += 1
            else:
                text.append(self.dollar())
        self.pos += 1
        return "".join(text)

    def read_heredocs(self):
        for cmd, delimiter, strip_tabs, quoted in self.pending:
            body = []
            while self.pos < len(self.src):
                end = self.find("\n")
                line, self.pos = self.src[self.pos:end], end + 1
                if (line.lstrip("\t") if strip_tabs else line) == delimiter:
                    break
                body.append(line)
            text = "\n".join(body) + "\n"
            cmd.stdin += text
            if not quoted:  # the shell runs $(...) and backticks in this body
                Parser(text, self.out).expand()
        self.pending = []


def unescape(text):
    """Undoes the backslashes of $'...' and of string literals in code."""
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), text, flags=re.S)


def known_output(cmds):
    """What $(...) gives when that is plain from the text: `which x`, `command -v x`, `echo x`."""
    words = cmds[0].words if len(cmds) == 1 else []
    if len(words) == 2 and words[0] in ("which", "echo"):
        return words[1]
    if len(words) == 3 and words[:2] == ["command", "-v"]:
        return words[2]
    return SUBST


# ---- from words to the command that really runs

ASSIGNMENT = re.compile(r"([A-Za-z_]\w*)\+?=(.*)", re.S)
RESERVED = {"then", "do", "else", "elif", "if", "while", "until", "!", "{", "coproc"}
WRAPPERS = {  # command: its options that take a value
    "sudo": "-u -g -h -p -C -r -t -T -D -R -U --user --group", "doas": "-u -C", "command": "", "builtin": "",
    "exec": "-a", "nohup": "", "setsid": "", "time": "-f -o", "nice": "-n", "ionice": "-c -n -p",
    "timeout": "-s -k --signal --kill-after", "stdbuf": "-i -o -e", "caffeinate": "-t -w",
    "env": "-u -C --unset --chdir", "xargs": "-I -n -P -L -d -a -s -E --max-args --max-procs --delimiter",
    "gtimeout": "-s -k --signal --kill-after", "corepack": "", "cross-env": "", "chronic": "", "unbuffer": "",
    "entr": "", "strace": "-e -o -p", "flock": "-w -E --timeout", "watch": "-n --interval", "parallel": "-j --jobs",
}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "ash", "fish"}
PNPM_VALUES = {"-C", "--dir", "--filter", "-F", "--package"}
PNPM_FLAGS = {"-r", "-s", "-w", "-y", "-c", "--recursive", "--silent", "--workspace-root", "--yes", "--shell-mode",
              "--parallel", "--stream", "--no-bail"}
PNPM_BINS = {"wrangler", "playwright", "claude", "prettier", "eslint", "cross-env"}
PNPM_WORDS = PNPM_BINS | SHELLS | {"exec", "dlx", "x", "run", "deploy", "npm", "npx"}


def base(word):
    name = os.path.basename(word.rstrip("/"))
    name = name[:-4] if name.lower().endswith(".exe") else name
    return name.split("@")[0] if "@" in name[1:] else name


def skip_options(words, values):
    at = 0
    while at < len(words) and words[at].startswith("-") and words[at] != "--":
        at += 2 if words[at] in values else 1
    return words[at + 1:] if words[at:at + 1] == ["--"] else words[at:]


def pnpm_rest(words):
    """The words after pnpm's options. An option it doesn't know takes a value unless a command follows."""
    at = 0
    while at < len(words) and words[at].startswith("-"):
        if words[at] == "--":
            return words[at + 1:]
        following = words[at + 1] if at + 1 < len(words) else "-"
        bare = "=" in words[at] or words[at] in PNPM_FLAGS or following.startswith("-") or base(following) in PNPM_WORDS
        at += 2 if words[at] in PNPM_VALUES or not bare else 1
    return words[at:]


def unwrap_pnpm(words):
    """The command behind `pnpm exec x`, `pnpm dlx x`, `pnpx x` or `pnpm wrangler`, or None."""
    if base(words[0]) in ("pnpx", "pnx", "bunx"):
        words = ["pnpm", "dlx", *words[1:]]
    rest = pnpm_rest(words[1:])
    if rest[:1] and rest[0] in ("exec", "dlx", "x"):
        inner = pnpm_rest(rest[1:])
        options = rest[1:len(rest) - len(inner)]
        return ["sh", "-c", " ".join(inner)] if {"-c", "--shell-mode"} & set(options) else inner
    return rest if rest[:1] and base(rest[0]) in PNPM_BINS else None


def unwrap_wrapper(name, words):
    """The command that sudo, timeout, flock and so on start."""
    if name == "command" and words[1:2] and re.fullmatch(r"-p?[vV]", words[1]):
        return ["which", *words[2:]]  # only asks where it is
    rest = skip_options(words[1:], WRAPPERS[name].split())
    if name in ("timeout", "gtimeout", "flock"):
        rest = rest[1:]  # the duration or the lock file
    if name == "flock" and rest[:1] == ["-c"]:
        return ["sh", *rest]
    if name in ("watch", "parallel"):  # both hand one string to a shell
        rest = rest[:rest.index(":::")] if ":::" in rest else rest
        return ["sh", "-c", " ".join(rest)]
    return rest


def unwrap(words):
    """Strips env prefixes, sudo, xargs, pnpm exec and the like. Returns (env, words)."""
    env = {}
    while words:
        assigned = ASSIGNMENT.fullmatch(words[0])
        name = base(words[0])
        if assigned:
            env[assigned.group(1)] = assigned.group(2)
            words = words[1:]
        elif words[0] in RESERVED:
            words = words[1:]
        elif name in WRAPPERS:
            rest = unwrap_wrapper(name, words)
            if name == "env" and not any(not ASSIGNMENT.fullmatch(word) for word in rest):
                return env, ["env"]  # nothing to run: it prints the environment
            words = rest
        elif name in ("pnpm", "pnpx", "pnx", "yarn", "bun", "bunx"):
            inner = unwrap_pnpm(words)
            if inner is None:
                break
            words = inner
        else:
            break
    return env, words


class Call:
    """What a rule gets: one command with its arguments, env, folder and pipeline."""

    def __init__(self, cmd, state, env):
        raw_words = expand_words(cmd.words, state.vars)
        self.assigned, words = unwrap(raw_words)
        self.word = words[0] if words else ""  # as typed, with its path
        self.name, self.args = base(self.word), words[1:]
        self.env = {**env, **state.exported, **self.assigned}
        self.cwd, self.state, self.xargs = state.cwd, state, "xargs" in map(base, raw_words)
        self.redirs = [(op, expand(path, state.vars)) for op, path in cmd.redirs]
        self.stdin = cmd.stdin
        self.before, self.after = [], []  # Calls earlier and later in the pipeline

    @property
    def git(self):
        """The call as a Git, or NOT_GIT, whose empty sub matches no rule."""
        return Git(self) if self.name == "git" else NOT_GIT

    def path(self, name):
        return absolute(name, self.cwd)

    def needs_ok(self, marker, reason):
        if self.env.get(marker) != "1":
            raise Deny(reason)


class State:
    """What earlier commands in the same line changed."""

    def __init__(self, cwd):
        self.cwd, self.branch, self.exported, self.added = cwd or "/", None, {}, []
        self.vars, self.files = {}, {}  # shell variables, and files this command wrote


def expand(word, variables):
    """Fills in $NAME where an earlier command in the same line set it to plain text."""
    def value(match):
        text = variables.get(match.group(1) or match.group(2))
        return match.group() if text is None or "$" in text or SUBST in text else text
    return EXPANDED.sub(value, word) if variables and "$" in word else word


def expand_words(words, variables):
    expanded = [expand(word, variables) for word in words]
    for at, word in enumerate(words):
        if EXPANDED.fullmatch(word) and expanded[at] != word:  # RUN="git push"; $RUN
            return expanded[:at] + expanded[at].split() + expanded[at + 1:]
        if not ASSIGNMENT.fullmatch(word) and word not in RESERVED:
            break
    return expanded


def absolute(path, cwd):
    return os.path.normpath(os.path.join(cwd or "/", os.path.expanduser(path.replace("\\", "/"))))


def positional(args, values=()):
    """The arguments that are not options (or values of the options named)."""
    found, at = [], 0
    while at < len(args):
        if args[at] == "--":
            return found + args[at + 1:]
        if args[at].startswith("-") and len(args[at]) > 1:
            at += 1 if args[at] in values else 0
        else:
            found.append(args[at])
        at += 1
    return found


def option_values(args, *names):
    """Values given as `-o x`, `--opt x` or `--opt=x`."""
    found = [args[at + 1] for at, arg in enumerate(args[:-1]) if arg in names]
    return found + [arg.split("=", 1)[1] for arg in args if "=" in arg and arg.split("=", 1)[0] in names]


def has_flag(args, letter, *long_names):
    """True for --long, -x and a cluster such as -ux."""
    return any(arg.split("=", 1)[0] in long_names or in_cluster(letter, arg) for arg in args)


def in_cluster(letter, arg):
    return bool(re.fullmatch(r"-[A-Za-z]+", arg) and re.search(letter, arg))


def is_on(args, flag):
    """True for --flag, but not for `--flag false`."""
    pairs = zip(args, [*args[1:], ""])
    return any(arg == flag + "=true" or (arg == flag and following != "false") for arg, following in pairs)


LAUNCHERS = {"tmux", "screen", "ssh", "docker", "podman", "kubectl", "script", "concurrently", "nodemon", "xterm"}
LAUNCHED = SHELLS | {"npm", "npx", "pnpm", "corepack", "wrangler", "claude", "git", "google-chrome"}


def nested_scripts(call):
    """Every piece of shell text this command hands to a shell."""
    scripts = [shell_script(call), call.state.files.get(call.path(call.word), "") if "/" in call.word else ""]
    if call.name in LAUNCHERS:
        scripts += [arg for arg in call.args if re.search(r"\s", arg)]
        starts = [at for at, arg in enumerate(call.args) if base(arg) in LAUNCHED]
        scripts += [" ".join(map(quote, call.args[starts[0]:]))] if starts else []
    if call.name == "alias":
        scripts += [arg.partition("=")[2] for arg in call.args]
    scripts.append(call.git.alias_script)
    scripts += spawned_commands(interpreter_code(call))
    return [script.replace(LITERAL_DOLLAR, "$") for script in scripts if script.strip()]


def shell_script(call):
    """The text a shell, eval, su or trap runs."""
    if call.name in SHELLS:
        for at, arg in enumerate(call.args[:-1]):
            if in_cluster("c", arg):
                return call.args[at + 1]
        files = positional(call.args)
        if not files or "-s" in call.args:
            return call.stdin + "".join(text_of(earlier) for earlier in call.before[-1:])
        return call.state.files.get(call.path(files[0]), "")
    if call.name in ("source", ".") and call.args:
        return call.state.files.get(call.path(call.args[0]), "")
    if call.name == "eval":
        return " ".join(call.args)
    if call.name == "su":
        return "\n".join(option_values(call.args, "-c", "--command"))
    if call.name == "trap":
        return "".join(positional(call.args)[:1])
    return ""


def text_of(call):
    """The text echo, printf or a cat heredoc puts out."""
    if call.name in ("echo", "printf"):
        return " ".join(call.args).replace(LITERAL_DOLLAR, "$") + "\n"
    return call.stdin if call.name in ("cat", "tee") else ""


def found_by(call):
    """Secrets files a find/ls names, so `find -name .env | xargs cat` counts as reading one."""
    return [arg for arg in call.args if is_secret(arg)] if call.name in ("find", "fd", "ls") else []


def expand_find(call):
    """The command in `find ... -exec cmd {} ;`, with {} filled in from -name."""
    for at, arg in enumerate(call.args):
        if arg in ("-exec", "-execdir", "-ok"):
            body = [word for word in call.args[at + 1:] if word not in (";", "+")]
            names = found_by(call) or ["{}"]
            return [names[0] if word == "{}" else word for word in body]
    return []


MAX_DEPTH = 6


def walk(script, state, env, depth=0):
    """Runs every rule on every simple command in the script."""
    if depth > MAX_DEPTH:
        return check_unread(script)
    pipes = {}
    for cmd in Parser(script).run():
        pipes.setdefault(cmd.pipe, []).append(cmd)
    for cmds in pipes.values():
        calls = [Call(cmd, state, env) for cmd in cmds]
        for at, call in enumerate(calls):
            call.before, call.after, call.cwd = calls[:at], calls[at + 1:], state.cwd
            if call.xargs:
                call.args = call.args + [name for earlier in call.before for name in found_by(earlier)]
            run_rules(call)
            for inner in [" ".join(map(quote, expand_find(call))), *nested_scripts(call)]:
                if inner:
                    walk(inner, state, call.env, depth + 1)
            remember(call, state)


def quote(word):
    return "'" + word.replace("'", "'\\''") + "'"


def run_rules(call):
    for rule in RULES:
        try:
            rule(call)
        except Deny:
            raise
        except Exception:  # one broken rule must not switch off the others
            continue


def remember(call, state):
    if not call.name:
        state.vars = {**state.vars, **call.assigned}
    for path, text in written_files(call):
        state.files = {**state.files, path: state.files.get(path, "") + text}
    if call.name == "cd" and positional(call.args):
        target = positional(call.args)[0]
        if "$" not in target and SUBST not in target:
            state.cwd = absolute(target, state.cwd)
    elif call.name in ("export", "declare", "local", "readonly", "typeset"):
        pairs = [ASSIGNMENT.fullmatch(arg) for arg in call.args]
        values = {m.group(1): m.group(2) for m in pairs if m}
        state.vars = {**state.vars, **values}
        if call.name == "export":
            state.exported = {**state.exported, **values}
    git = call.git
    if git.sub in ("checkout", "switch") and "--" not in git.args:
        created = option_values(git.args, "-b", "-B", "-c", "-C", "--create")
        state.branch = (created or positional(git.args) or [state.branch])[0]
    elif git.sub == "add":
        state.added = state.added + [(git.cwd, git.args)]


# ---- files: secrets, vendored code, configs

SECRET_NAME = re.compile(r"(?:\.dev\.vars|\.env)(?:\.[\w.*-]+)?\*?|\.npmrc")
SECRET_FILES = (".env", ".env.local", ".env.production", ".dev.vars", ".npmrc")
GLOB = re.compile(r"\.(?=.{0,60}[*?\[]).{1,80}")  # a dotfile name with a wildcard in it
TEMPLATE = re.compile(r"\.(?:example|sample|template|tmpl|dist)$")
LINT_CONFIG = re.compile(
    r"(?:eslint|prettier|stylelint|commitlint|oxlint)\.config(?:\.[\w-]+)*\.[cm]?[jt]s"
    r"|\.(?:eslint|prettier|stylelint|markdownlint)(?:rc(?:\.[\w-]+)*|ignore)"
    r"|\.markdownlint(?:-cli2)?\.\w+|\.?biome\.jsonc?|\.?ruff\.toml|\.shellcheckrc", re.I)
VENDOR = re.compile(r"(?:^|/)public/js/vendor(?:/|$)")
FORUM_GATE = re.compile(r"(.*)/(?:\.claude/hooks/.*|\.claude/settings[^/]*\.json|scripts/check\.sh)")
NO_KV_IN_CONFIG = re.compile(r"\bkv_namespaces\b|\bdurable_objects\b|\bnew_(?:sqlite_)?classes\b")
PAID_LIMIT = re.compile(r"cpu_ms[\"']?\s*[:=]")  # the free plan refuses the deploy (error 100328)
COMMENT_LINE = re.compile(r"^[ \t]*(?:#|//).*$", re.M)
BYPASS_MODE = re.compile(r"defaultMode[\"']?\s*:\s*[\"']?bypassPermissions")
CHROME_CHANNEL = re.compile(r"\bchannel[\"']?\s*[:=]\s*[\"'`](?:chrome|msedge)(?:-\w+)?[\"'`]")

COMMENT = re.compile(r"^[ \t]*(?:#|//).*$|^[ \t]*/?\*(?:(?!\*/).)*|[ \t](?://|#[ \t]).*$", re.M)


def picks_chrome(code):
    return bool(CHROME_CHANNEL.search(code)) and bool(CHROME_CHANNEL.search(COMMENT.sub("", code)))


def matches_secret(glob):
    return bool(GLOB.fullmatch(glob)) and any(fnmatch.fnmatchcase(name, glob) for name in SECRET_FILES)


def is_secret(path):
    """True for .env, app/.dev.vars, HEAD:.env, .en? and so on, but not for templates."""
    name = re.split(r"[/:]", path.strip())[-1]
    if re.match(r"\.\w", name) and matches_secret(name):  # not .*, which is a regex more often than a glob
        return True
    return bool(SECRET_NAME.fullmatch(name)) and not TEMPLATE.search(name)


def names_secret(word):
    """Like is_secret, and also finds the path in --opt=.env, @.env or file=@.env."""
    return is_secret(word) or (" " not in word and any(is_secret(part) for part in re.split(r"[=@,;]", word)))


def is_forum(root):
    return "/wempos-forum" in root or os.path.exists(os.path.join(root, ".claude/hooks/forum-rules.sh"))


def check_target(path):
    """Denies a change to a file that agents never change. Takes an absolute path."""
    if is_secret(path):
        raise Deny(NO_SECRET_FILE)
    if VENDOR.search(path):
        raise Deny(NO_VENDOR)
    if LINT_CONFIG.fullmatch(os.path.basename(path)) and os.path.lexists(path):
        raise Deny(NO_CONFIG)
    gate = FORUM_GATE.fullmatch(path)
    if gate and is_forum(gate.group(1)):
        raise Deny(NO_GATE)


def is_checked_code(path):
    return (
        path.endswith(CODE_EXT)
        and "/vendor/" not in path
        and "/node_modules/" not in path
        and not re.search(r"/(tests?|spec)/", path)
    )


def check_text(path, text, old=""):
    """Denies text that must not end up in this file. `old` is what it replaces."""
    name = os.path.basename(path)
    if is_checked_code(path) and HTML_SINK.search(text):
        raise Deny(NO_SINK)
    if path.endswith(CODE_EXT) and picks_chrome(text):
        raise Deny(NO_BROWSER)
    if re.fullmatch(r"wrangler\..*(?:toml|jsonc?)", name):
        if "usage_model" in text:
            raise Deny(NO_PAID)
        for banned, reason in ((NO_KV_IN_CONFIG, NO_KV), (PAID_LIMIT, NO_PAID)):
            count = [len(banned.findall(COMMENT_LINE.sub("", part))) for part in (text, old)]
            if count[0] > count[1]:
                raise Deny(reason)
    if re.fullmatch(r"settings.*\.json", name) and BYPASS_MODE.search(text) and not BYPASS_MODE.search(old):
        raise Deny(NO_SKIP)


# ---- Bash rules

def rule_npm(call):
    if call.name in ("npm", "npx"):
        raise Deny(USE_PNPM)


GREPS = {"grep", "egrep", "fgrep", "rg", "ag", "ack"}
TEXT_TOOLS = GREPS | {"echo", "printf", "git", "gh", "cat", "sed", "which"}


def rule_permissions(call):
    unknown = call.word.startswith(("$", SUBST)) or "claude" in [base(arg) for arg in call.args]
    if call.name != "claude" and (not unknown or call.name in TEXT_TOOLS):
        return
    for arg in call.args:
        if re.fullmatch(r"--(?:allow-)?dangerously-skip-permissions(?:=.*)?", arg) or BYPASS_MODE.search(arg):
            raise Deny(NO_SKIP)
    if "bypassPermissions" in option_values(call.args, "--permission-mode"):
        raise Deny(NO_SKIP)


def with_parents(folder):
    """The folder, its parent, and so on up to /."""
    while folder:
        yield folder
        parent = os.path.dirname(folder)
        folder = parent if parent != folder else ""


def has_deploy_script(folder):
    """Whether the closest package.json has one. True when there is no package.json: don't deploy from nowhere."""
    for place in with_parents(folder or "/"):
        try:
            with open(os.path.join(place, "package.json"), encoding="utf-8") as file:
                return "deploy" in json.load(file).get("scripts", {})
        except (OSError, ValueError, AttributeError):
            continue
    return True


CLOUDFLARE_COMMANDS = {"deploy", "publish", "versions", "triggers", "pages", "kv", "d1", "secret", "dev", "r2", "tail",
                       "types", "queues", "deployments", "rollback", "delete", "init", "login", "whoami", "vectorize"}


def rule_cloudflare(call):
    """wrangler, and Cloudflare's own cf CLI."""
    if call.name not in ("wrangler", "cf") or is_on(call.args, "--help"):
        return
    words = positional(call.args, ("--env", "-e", "--config", "-c", "--cwd", "--name", "--command", "--file"))
    while words and words[0].split(":")[0] not in CLOUDFLARE_COMMANDS:
        words = words[1:]  # the value of an option that isn't listed above
    first = words[0].split(":")[0] if words else ""
    ships = first in ("versions", "triggers", "pages") and words[1:2] and words[1] in ("deploy", "publish")
    if (first in ("deploy", "publish") or ships) and not is_on(call.args, "--dry-run"):
        if has_deploy_script(call.path((option_values(call.args, "--cwd") or ["."])[0])):
            raise Deny(USE_DEPLOY_SCRIPT)
    if first == "rollback" and option_values(call.args, "--env", "-e") not in NOT_LIVE:
        call.needs_ok("WEMPO_RELEASE_OK", RELEASE)
    if first == "kv" and "create" in words:
        raise Deny(NO_KV)
    if first == "d1" and is_remote_write(call, words):
        call.needs_ok("WEMPO_DB_OK", DB_OK)


MAY_CHANGE_PLAN = re.compile(r"\b(?:api|dash)\.cloudflare\.com|://[$\ue001]|(?:^|\s)[$\ue001]")


def only_reads_docs(text):
    """True when every address is written out and none is Cloudflare's API or dashboard."""
    return "://" in text and not MAY_CHANGE_PLAN.search(text)


def rule_paid_plan(call):
    """Only commands that could change a plan, so a doc, a grep or a web search may name it."""
    sends = call.name in ("wrangler", "cf", "curl", "wget", "http", "xh")  # not gh, which only reaches GitHub
    if sends and call.args[:1] != ["docs"] and not only_reads_docs(" ".join(call.args)):
        if WORKERS_PAID.search(" ".join([*call.args, call.stdin, *map(text_of, call.before)])):
            raise Deny(NO_PAID)
    code = interpreter_code(call)
    if WORKERS_PAID.search(code) and re.search(r"fetch|request|urlopen|curl|wrangler|\bcf\b", code):
        if not only_reads_docs(code):
            raise Deny(NO_PAID)


def is_remote_write(call, words):
    if call.name == "cf":  # works on the live account unless told --local
        remote, statements = "--local" not in call.args, [arg for arg in call.args if re.match(r"\s*\w+\s+\w", arg)]
        always = {"delete", "import", "restore"} & set(words[1:4])
    else:
        remote, statements = is_on(call.args, "--remote"), option_values(call.args, "--command")
        always = words[1:3] == ["time-travel", "restore"] or words[1:2] == ["delete"]
        remote = remote or always
    if not remote or always or words[1:3] == ["migrations", "apply"]:
        return bool(remote)
    for name in option_values(call.args, "--file"):
        try:
            with open(call.path(name), encoding="utf-8") as file:
                statements.append(file.read(500_000))
        except (OSError, ValueError):
            return True
    return any(map(sql_writes, statements))


def sql_writes(sql):
    sql = re.sub(r"'(?:[^']|'')*'|--[^\n]*|/\*.*?(?:\*/|$(?!\n))", " ", sql, flags=re.S)  # strings and comments
    for statement in sql.lower().split(";"):
        words = re.findall(r"[a-z_]+", statement) or ["select"]
        if words[0] == "with":
            if {"insert", "update", "delete"} & set(words):
                return True
        elif words[0] == "pragma":
            if "=" in statement:
                return True
        elif words[0] not in ("select", "explain", "values") or SUBST in statement:
            return True
    return False


def rule_pnpm_scripts(call):
    if call.name not in ("pnpm", "yarn", "bun"):
        return
    if any(re.match(r"db:.*remote", arg) for arg in call.args):
        call.needs_ok("WEMPO_DB_OK", DB_OK)
    if "deploy" in call.args and "--" in call.args[call.args.index("deploy"):]:
        raise Deny(EXTRA_DASHES)
    script = pnpm_rest(call.args)
    if script[:1] in (["run"], ["run-script"]):
        script = pnpm_rest(script[1:])
    if script[:1] == ["deploy"] and option_values(script, "--env", "-e") not in NOT_LIVE and not is_on(script, "--dry-run"):
        call.needs_ok("WEMPO_RELEASE_OK", RELEASE)


GH_LIVE = re.compile(r"[/=]refs/(?:heads/(?:production|release)|tags/\S{1,200})$|^/?repos/[^/]+/[^/]+/releases(?:/\d+)?$")


def rule_gh(call):
    """GitHub releases make tags, and `gh api` can move a branch without a push."""
    if call.name != "gh":
        return
    words = positional(call.args, ("-R", "--repo"))
    writes = has_flag(call.args, "[fFX]", "--method", "--field", "--raw-field", "--input")
    if words[:1] == ["release"] and words[1:2] and words[1] in ("create", "delete"):
        call.needs_ok("WEMPO_RELEASE_OK", RELEASE)
    if words[:1] == ["api"] and writes and any(map(GH_LIVE.search, call.args)):
        call.needs_ok("WEMPO_RELEASE_OK", RELEASE)


# ---- git

LIVE = {"production", "release"}
SHARED = LIVE | {"development", "main", "master"}
GIT_VALUES = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env"}
COMMIT_VALUES = {"-m", "-F", "-C", "-c", "-t", "--message", "--file", "--author", "--date", "--template", "--fixup",
                 "--squash", "--trailer", "--reuse-message", "--reedit-message", "--cleanup"}
PUSH_VALUES = {"-o", "--push-option", "--receive-pack", "--exec", "--repo"}
RUNS_HOOKS = {"commit", "push", "merge", "rebase", "am", "cherry-pick", "revert", "pull"}


class Git:
    """A git call split into its global options, subcommand and arguments."""

    def __init__(self, call):
        at, self.cwd, self.configs = 0, call.cwd, []
        while at < len(call.args) and call.args[at].startswith("-"):
            option, _, joined = call.args[at].partition("=")
            takes_next = option in GIT_VALUES and not joined
            value = joined or (call.args[at + 1] if takes_next and at + 1 < len(call.args) else "")
            if option == "-C":
                self.cwd = absolute(value, self.cwd)
            elif option in ("-c", "--config-env"):
                self.configs.append(value)
            at += 2 if takes_next else 1
        self.sub = call.args[at] if at < len(call.args) else ""
        self.args = call.args[at + 1:]
        self.branch, self.alias_script = call.state.branch, ""
        self.follow_alias()

    def follow_alias(self):
        """`git -c alias.p=push p` is a push."""
        for config in self.configs:
            key, _, value = config.partition("=")
            if self.sub and key.lower() == "alias." + self.sub.lower():
                if value.startswith("!"):
                    self.alias_script = value[1:]
                elif value.split():
                    self.sub, self.args = value.split()[0], value.split()[1:] + self.args

    def commit_paths(self):
        """The files named in `git commit ... a.ts`, without the message."""
        found, at = [], 0
        while at < len(self.args):
            if self.args[at] == "--":
                return found + self.args[at + 1:]
            if not self.args[at].startswith("-"):
                found.append(self.args[at])
            at += 2 if takes_commit_value(self.args[at]) else 1
        return found


class NOT_GIT:
    sub, args, configs, alias_script = "", (), (), ""


def takes_commit_value(arg):
    """True when the next word belongs to this option: --message, -m or a cluster such as -am."""
    return arg in COMMIT_VALUES or bool(re.fullmatch(r"-[^-mFCct]*[mFCct]", arg))


def git_folder(folder):
    """Finds the .git folder without starting git, so it costs next to nothing."""
    for place in with_parents(folder):
        dot_git = os.path.join(place, ".git")
        if os.path.isfile(dot_git):  # a worktree: the file points at the real folder
            with open(dot_git, encoding="utf-8") as file:
                dot_git = os.path.join(place, file.read().partition("gitdir:")[2].strip())
        if os.path.isdir(dot_git):
            return dot_git
    return ""


def current_branch(folder):
    if not git_folder(folder):
        return ""
    with open(os.path.join(git_folder(folder), "HEAD"), encoding="utf-8") as file:
        return file.read().strip().partition("refs/heads/")[2]


VERSION = re.compile(r"v?\d+\.\d+[\w.-]*")


def is_tag(ref, folder):
    """True for refs/tags/x, a version number, or a name that is a tag in this repo."""
    if re.match(r"(?:refs/)?tags/", ref) or VERSION.fullmatch(ref):
        return True
    return bool(ref) and os.path.isfile(os.path.join(git_folder(folder), "refs/tags", ref))


def push_targets(git):
    """The branch names a git push would change."""
    words = positional(git.args, PUSH_VALUES)
    refs = words if option_values(git.args, "--repo") else words[1:]
    if refs[:1] == ["tag"]:  # git push origin tag v1
        refs = ["refs/tags/" + name for name in refs[1:]]
    targets = []
    for ref in refs or ["HEAD"]:
        target = ref.lstrip("+").split(":")[-1]
        if target in ("HEAD", "@"):
            target = git.branch or current_branch(git.cwd)
        targets.append(re.sub(r"^(?:refs/)?heads/", "", target))
    return targets, refs


def rule_git_push(call):
    git = call.git
    if git.sub != "push":
        return
    targets, refs = push_targets(git)
    everything = any(arg in ("--all", "--mirror", "--branches") for arg in git.args) or "*" in targets
    everything = everything or any(ref in (":", "+:") for ref in refs)  # every branch both sides have
    tags = has_flag(git.args, "(?!)", "--tags", "--follow-tags") or any(is_tag(name, git.cwd) for name in targets)
    lease = any(arg.startswith("--force-with-lease") for arg in git.args)
    forced = has_flag(git.args, "f", "--force") or "--mirror" in git.args
    plus = any(ref.startswith("+") for ref in refs)
    if forced or (plus and not lease) or (lease and (everything or SHARED & set(targets))):
        raise Deny(NO_FORCE)
    if everything or tags or LIVE & set(targets):
        call.needs_ok("WEMPO_RELEASE_OK", RELEASE)


def skips_hooks(git):
    """--no-verify, or the short -n of git commit (alone or in a cluster such as -anm)."""
    at = 0
    while at < len(git.args) and git.args[at] != "--":
        arg = git.args[at]
        if arg.startswith("--no-v") and "--no-verify".startswith(arg):
            return True
        if git.sub == "commit" and re.match(r"-[^-mFCct]*n", arg):
            return True
        has_value = takes_commit_value(arg) if git.sub == "commit" else arg in PUSH_VALUES
        at += 2 if has_value else 1
    return False


def hook_manager_off(env):
    return (
        env.get("HUSKY") == "0"
        or env.get("LEFTHOOK", "").lower() in ("0", "false")
        or bool(env.get("LEFTHOOK_EXCLUDE"))
    )


def rule_git_hooks(call):
    git = call.git
    if git.sub == "config":
        words = [word.lower() for word in positional(git.args)]
        if "core.hookspath" in words[:-1] and words[-1] in ("/dev/null", ""):
            raise Deny(NO_HOOK_SKIP)
    if git.sub not in RUNS_HOOKS:
        return
    configs = git.configs + [value for key, value in call.env.items() if key.startswith("GIT_CONFIG")]
    if (
        skips_hooks(git)
        or any("core.hookspath" in config.lower() for config in configs)
        or hook_manager_off(call.env)
    ):
        raise Deny(NO_HOOK_SKIP)


def rule_git_keeps_work(call):
    args, sub = call.git.args, call.git.sub
    if sub == "reset" and "--hard" in args:
        raise Deny(KEEP_WORK + "Use `git reset --keep <ref>` (it stops if work would be lost), or "
                               "`git stash push -u` first and then --keep.")
    if sub == "clean" and has_flag(args, "f", "--force") and not has_flag(args, "n", "--dry-run"):
        raise Deny(KEEP_WORK + "List the files with `git clean -nd`, then remove the ones you made by name, "
                               "or `git stash push -u`.")
    if discards_files(sub, args):
        raise Deny(KEEP_WORK + "Set it aside with `git stash push -m why -- <paths>` instead.")
    if sub == "stash" and args[:1] and args[0] in ("drop", "clear"):
        raise Deny("A dropped stash is gone for good. Leave it, or keep it as a branch with `git stash branch <name>`.")
    if sub == "reflog" and args[:1] and args[0] in ("expire", "delete"):
        raise Deny("The reflog is how lost commits come back. Leave it alone.")


def discards_files(sub, args):
    if sub == "checkout":
        return args[:1] == ["--"] or "." in args or has_flag(args, "f", "--force")
    if sub == "switch":
        return has_flag(args, "f", "--force", "--discard-changes")
    if sub == "restore":
        return not has_flag(args, "S", "--staged") or has_flag(args, "W", "--worktree")
    return False


# ---- keys in a commit

KEY_SHAPES = {
    "an Anthropic key": r"sk-ant-[A-Za-z0-9_-]{20,}",
    "an OpenAI key": r"\bsk-(?:proj-)?[A-Za-z0-9]{20,}",
    "a GitHub token": r"\bgh[pousr]_[A-Za-z0-9]{36}|\bgithub_pat_[A-Za-z0-9_]{50}",
    "an AWS key": r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
    "a Cloudflare token": r"\bcf(?:ut|at|k)_[A-Za-z0-9]{40}|\bv1\.0-[0-9a-f]{24}-[0-9a-f]{100}"
                          r"|(?:CLOUDFLARE|CF)_API_(?:TOKEN|KEY)[\"']?\s*[=:]\s*[\"']?[A-Za-z0-9_-]{37}",
    "a Google key": r"\bAIza[A-Za-z0-9_-]{35}",
    "a private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----(?:\\n|[\s+\"'])*[A-Za-z0-9+/]{40}",
}
SCAN_SECONDS = 2
MAX_UNTRACKED_FILES = 200
MAX_FILE_BYTES = 500_000


def check_keys(text, where):
    """Denies on a key in the text; names its kind and file, never the key."""
    for kind, shape in KEY_SHAPES.items():
        for match in re.finditer(shape, text):
            if "EXAMPLE" in match.group():
                continue
            header = text.rfind("\n+++ b/", 0, match.start())
            if header >= 0:
                where = text[header + 7:text.find("\n", header + 7)]
            raise Deny(f"This commit holds what looks like {kind} ({where}). Take it out and tell Wempo so he can "
                       "replace it; a fake one in a test should be joined from two strings.")


def git_output(folder, *args):
    import subprocess  # only commits need it, and it is slow to load
    run = subprocess.run(["git", "-C", folder, *args], capture_output=True, timeout=SCAN_SECONDS, check=False)
    return run.stdout.decode("utf-8", "replace") if run.returncode == 0 else ""


def rule_commit_keys(call):
    git = call.git
    if git.sub != "commit":
        return
    for arg in git.args:
        check_keys(arg, "the commit message")
    diff = ["--no-ext-diff", "--no-textconv", "--no-color", "-U0", "--dst-prefix=b/"]
    whole_tree = has_flag(git.args, "a", "--all") or git.commit_paths() or call.state.added
    changes = whole_tree and git_output(git.cwd, "diff", "HEAD", *diff)
    changes = changes or git_output(git.cwd, "diff", "--cached", *diff)
    check_keys("\n" + "\n".join(line for line in changes.split("\n") if line.startswith("+")), "staged")
    for folder, args in call.state.added:  # `git add x && git commit`: x is not staged yet
        check_untracked(folder, positional(args) or ["."])


def check_untracked(folder, paths):
    names = git_output(folder, "ls-files", "-z", "--others", "--exclude-standard", "--", *paths).split("\0")
    for name in names[:MAX_UNTRACKED_FILES]:
        path = os.path.join(folder, name)
        if name and os.path.isfile(path):
            with open(path, encoding="utf-8", errors="replace") as file:
                check_keys(file.read(MAX_FILE_BYTES), name)


# ---- secrets files and the environment

PATTERN_FIRST = GREPS | {"sed", "awk", "gawk", "mawk", "jq", "yq", "perl"}
READERS = PATTERN_FIRST | {
    "cat", "tac", "less", "more", "head", "tail", "bat", "batcat", "cut", "sort", "uniq", "nl", "od", "xxd", "hexdump",
    "strings", "base64", "base32", "openssl", "paste", "column", "fold", "fmt", "cp", "mv", "ln", "install", "rsync",
    "scp", "sftp", "curl", "wget", "tar", "zip", "gzip", "7z", "dd", "vim", "vi", "nano", "ed", "code", "open", "source",
    ".", "diff", "cmp", "comm", "sdiff", "rev", "pr", "view", "split", "iconv", "xclip", "pbcopy", "nc", "dotenv",
}
GIT_SHOWS = {"add", "stage", "commit", "show", "diff", "cat-file", "grep", "blame", "checkout", "restore", "stash", "mv"}
VALUE_OPTIONS = {"-m", "--message", "--exclude", "--exclude-from", "--ignore-file", "--grep", "-A", "-B", "-C"}
PASSES_ON = {"cat", "tee", "sort", "less", "more", "head", "tail", "uniq", "nl", "base64", "xxd", "column", "tac", "bat",
             "tr", "fold"}
SENSITIVE = re.compile(r"key|token|secret|pass|pepper|cred|auth", re.I)
SENSITIVE_VAR = re.compile(r"(?!(?:\w*_)?(?:MAX|MIN|NUM|TOTAL|AVG)_TOKEN$)(?:\w*_(?:API)?KEY|(?:\w*_)?(?:TOKEN|SECRET|PASSWORD|PASSWD|PEPPER|CREDENTIALS?))")
EXPANDED = re.compile(r"\$(\w+)|\$\{(\w+)\}")
OPENS_FILE = re.compile(r"(?:open|read\w{0,20}|write\w{0,20}|append\w{0,20}|Path|createReadStream|load_dotenv|file|fopen)\s*\(\s*"
                        r"[rfb]?[\"'`]([^\"'`]+)[\"'`]", re.I)
WRITES_FILE = re.compile(r"write|append|,\s*[\"'][wax]b?\+?[\"']|unlink|rename", re.I)
DUMPS_ENV = re.compile(r"(?:print|log|dumps|stringify|write)\s*\(\s*(?:dict\s*\(\s*)?(?:os\.environ|process\.env)\s*[,)]"
                       r"|^\s*process\.env\s*$")


SED_HIDES = re.compile(  # s/=.*/=***/ and s/^([^=]*)=.*/\1=***/, with no & or \2 that brings the value back
    r"s([^\w\s\\])(?:=|\^?\\?\(\[\^=\]\\?[+*]\\?\)=)\.\*[$\ue000]?\1(?:\\1)?[^\\&]*\1[gp]*")
NAME_PATTERN = re.compile(r"\^(?:\[(?:\^=|[\w-]+)\](?:\\?[+*])?){1,3}=?")
KEEPS_LINES = GREPS | {"cat", "head", "tail", "sort", "uniq"}


def values_dropped(call):
    """True when this stage or a later one is names_only and nothing before it saves the values."""
    for stage in [call, *call.after]:
        if names_only(stage):
            return True
        saves = any(op in OUTPUTS and not re.fullmatch(r"\d+|-|/dev/null", path) for op, path in stage.redirs)
        if stage.name not in KEEPS_LINES or saves or (stage.name == "sort" and has_flag(stage.args, "o", "--output")):
            return False
    return False


def names_only(call):
    """True when this stage keeps key names or a count and drops the values."""
    joined = " ".join(call.args)
    if call.name == "cut":
        return bool(re.search(r"-d ?=", joined) and re.search(r"-f ?1(?:\s|$)", joined))
    if call.name in ("awk", "gawk", "mawk"):
        return bool(re.search(r"-F ?\[?=", joined) and re.search(r"\{ ?print \W?1 ?(?:[ ,]\"[^\"]*\" ?|\"[^\"]*\" ?)?\}", joined))
    if call.name == "sed":
        return any(SED_HIDES.fullmatch(arg) for arg in call.args) and not has_flag(call.args, "i", "--in-place")
    if call.name in GREPS and has_flag(call.args, "o", "--only-matching") and "-e" not in call.args:
        if any(NAME_PATTERN.fullmatch(pattern) for pattern in positional(call.args)[:1]):
            return True
    if call.name in GREPS:
        return has_flag(call.args, "[cqlL]", "--count", "--quiet", "--silent", "--files-with-matches")
    return call.name == "wc"


def file_arguments(call):
    """Arguments that can be files: no search pattern, no message, no --exclude."""
    args, found, at = call.args, [], 0
    pattern_given = call.name not in PATTERN_FIRST or has_flag(args, "[ef]", "--regexp", "--file", "--expression")
    while at < len(args):
        arg = args[at]
        if arg in VALUE_OPTIONS or arg in ("-e", "--regexp") or (arg == "-F" and call.name in ("git", "gh")):
            at += 1
        elif arg.startswith(("--exclude", "--ignore", "!", "https://", "http://")):
            pass
        elif arg.startswith("-") or pattern_given:
            found.append(arg)
        else:
            pattern_given = True
        at += 1
    return found


def rule_secret_files(call):
    counted = values_dropped(call)
    if any(op in ("<", "<>") and is_secret(path) for op, path in call.redirs):
        if not counted and call.name != "wrangler":
            raise Deny(NO_SECRET_FILE)
    args = file_arguments(call)
    if call.name == "git":
        git = call.git
        shows = git.sub in GIT_SHOWS or (git.sub == "log" and has_flag(git.args, "p", "--patch"))
        args = git.commit_paths() if git.sub == "commit" else args if shows else []
    elif call.name == "gh":
        args = args if call.args[:1] and call.args[0] in ("gist", "release") else []
    elif call.name not in READERS or counted:
        args = []
    if any(names_secret(arg) or re.match(r"/proc/\w+/environ", arg) for arg in args):
        raise Deny(NO_SECRET_FILE)
    if call.args[:1] != ["grep"] and any(matches_secret(arg[2:] if arg.startswith("./") else arg) for arg in args):
        raise Deny(NO_SECRET_FILE)  # cat .* (but in `git grep .*` it is the pattern)


def is_shown(call):
    """True when this command's output reaches the screen or a file with values intact."""
    if any(op in (">", ">>", ">|", "&>") and path == "/dev/null" for op, path in call.redirs):
        return False
    if any(names_only(stage) for stage in call.after):
        return False
    for stage in call.after:
        if stage.name in GREPS:
            return "-v" in stage.args or any(SENSITIVE.search(arg) for arg in stage.args)
        if stage.name not in PASSES_ON:
            return False  # a program takes it from here
    return True


def rule_env_dump(call):
    dumps = (
        (call.name in ("env", "printenv") and not positional(call.args))
        or (call.name == "set" and not call.args)
        or (call.name in ("export", "declare", "typeset") and all(arg in ("-p", "-x", "-px", "-xp") for arg in call.args))
        or (call.name == "printenv" and any(SENSITIVE_VAR.fullmatch(arg) for arg in call.args))
    )
    if call.name in ("echo", "printf"):
        names = [a or b for arg in call.args for a, b in EXPANDED.findall(arg)]
        dumps = any(SENSITIVE_VAR.fullmatch(name) for name in names)
    if dumps and is_shown(call):
        raise Deny(NO_ENV_DUMP)


INTERPRETER = re.compile(r"python[\d.]*|node|deno|bun|ruby|perl|php")


def interpreter_code(call):
    """Code given to python, node and friends on the command line or by heredoc."""
    if not INTERPRETER.fullmatch(call.name):
        return ""
    inline = option_values(call.args, "-c", "-e", "-p", "-pe", "-r", "--eval", "--print")
    files = [call.state.files.get(call.path(name), "") for name in positional(call.args)[:1]]
    return "\n".join([*inline, call.stdin, *files]).replace(LITERAL_DOLLAR, "$")


STRING = re.compile(r"""[rfbuRFBU]{0,2}(\"{3}.*?\"{3}|'{3}.*?'{3}|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`[^`]*`)""", re.S)
STARTS_PROGRAM = re.compile(r"\b(?:system|[pP]open|run|call|check_call|check_output|get(?:status)?output"
                            r"|exec(?:File)?(?:Sync)?|execvp?|spawn(?:Sync)?|execa)\s*\(\s*")
MAX_CALL_TEXT = 4000
MAX_STARTS = 300


def spawned_commands(code):
    """Shell text that code runs: os.system("x"), run(["x", "y"]), spawnSync("x", ["y"]), run(cmd)."""
    found, starts = [], list(STARTS_PROGRAM.finditer(code))
    if len(starts) > MAX_STARTS:
        check_unread(code)
    for start in starts[:MAX_STARTS]:
        rest = code[start.end():start.end() + MAX_CALL_TEXT]
        name = re.match(r"([A-Za-z_]\w*)\s*[,)]", rest)
        if name:
            value = re.search(r"\b%s\s*=\s*" % name.group(1), code)
            rest = code[value.end():value.end() + MAX_CALL_TEXT] if value else ""
        command, first = "", STRING.match(rest)
        if first:
            command, rest = string_value(first), rest[first.end():].lstrip(" ,\n")
        if rest.startswith("["):
            words = [string_value(text) for text in STRING.finditer(rest[:rest.find("]")])]
            command += " " + " ".join(map(quote, words))
        found.append(command)
    return found


def string_value(match):
    text = match.group(1)
    edge = 3 if text[:3] in ('"""', "'''") else 1
    return unescape(text[edge:-edge])


def rule_interpreter(call):
    code = interpreter_code(call)
    if not code.strip():
        return
    if DUMPS_ENV.search(code):
        raise Deny(NO_ENV_DUMP)
    if picks_chrome(code):
        raise Deny(NO_BROWSER)
    for path in OPENS_FILE.findall(code):
        if is_secret(path):
            raise Deny(NO_SECRET_FILE)
        if WRITES_FILE.search(code) and VENDOR.search(call.path(path)):
            raise Deny(NO_VENDOR)


# ---- files a shell command changes

OUTPUTS = (">", ">>", ">|", ">&", "&>", "&>>", "<>")
CHANGES_ALL = {"tee", "touch", "truncate", "rm", "unlink", "shred", "mv", "patch", "ed", "vim", "vi", "nano"}
CHANGES_LAST = {"cp", "install", "ln", "rsync", "scp"}
SED_REPLACE = re.compile(r"s([^\w\s\\])((?:\\.|(?!\1)[^\\])*)\1((?:\\.|(?!\1)[^\\])*)\1", re.S)
SED_INSERT = re.compile(r"(?:^|[;{}\d$/])\s*[aic](?:\\\s*|\s+)(.*)", re.S)
SINK_NAME = re.compile(r"innerHTML|outerHTML|insertAdjacentHTML|document\\?\.write")


def edits_in_place(call):
    return call.name in ("sed", "gsed", "perl") and any(
        re.match(r"-[a-zA-Z]*i|--in-place", arg) for arg in call.args if not re.match(r"-[a-zA-Z]*e", arg)
    )


# The short options that name the file or folder, also at the end of a cluster: -o x, -sLo x, -qOx. The letters
# left out of the cluster take a value themselves.
SAVES_TO = {
    "curl": re.compile(r"-[^-AbCdDeEFHhKmPQrtTuUwxXyYz]*?[oO](.*)", re.S),
    "wget": re.compile(r"-[^-aeltTwQUARDIXBi]*?[oOP](.*)", re.S),
}


def download_targets(call):
    found = option_values(call.args, "--output", "--output-document", "--output-dir", "--directory-prefix")
    for arg, following in zip(call.args, [*call.args[1:], ""]):
        saves = SAVES_TO[call.name].fullmatch(arg)
        if saves:
            found.append(saves.group(1) or following)
    return [path for path in found if path != "-"]


def changed_files(call):
    """Every path this command writes, moves or deletes."""
    found = [path for op, path in call.redirs if op in OUTPUTS and not re.fullmatch(r"\d+|-", path)]
    words = positional(call.args, ("-t", "--target-directory", "-m", "--mode", "-e"))
    if call.name in CHANGES_ALL:
        found += words
    elif call.name in CHANGES_LAST:
        found += option_values(call.args, "-t", "--target-directory") or words[-1:]
    elif edits_in_place(call):
        found += file_arguments(call)
    elif call.name == "dd":
        found += [arg[3:] for arg in call.args if arg.startswith("of=")]
    elif call.name in ("curl", "wget"):
        found += download_targets(call)
    elif call.name in ("tar", "unzip"):
        found += option_values(call.args, "-C", "--directory", "-d")
    elif call.name in ("prettier", "eslint") and any(arg in ("--write", "-w", "--fix") for arg in call.args):
        found += words
    elif call.name == "git" and "--cached" not in call.args:
        git = call.git
        restores = git.sub == "restore" and discards_files(git.sub, git.args)  # --staged leaves the file alone
        if git.sub in ("rm", "mv") or restores or (git.sub == "checkout" and "--" in git.args):
            found += positional(git.args)
    return [path for path in found if not path.startswith("/dev/")]


def rule_changed_files(call):
    for path in changed_files(call):
        check_target(call.path(path))


def written_files(call):
    """(path, text) for each file that echo, printf or a heredoc fills here."""
    targets = [path for op, path in call.redirs if op in OUTPUTS]
    targets += positional(call.args) if call.name == "tee" else []
    text = "".join(text_of(stage) for stage in [*call.before, call]) if targets else ""
    return [(call.path(path), text) for path in targets]


def rule_written_text(call):
    """Text that echo, printf, a heredoc or sed -i puts into a file."""
    if edits_in_place(call):
        script = "\n".join(arg for arg in call.args if not arg.startswith("-"))
        for path in changed_files(call):
            check_sed(call.path(path), script)
        return
    for path, text in written_files(call):
        check_text(path, text)


def check_sed(path, script):
    replacements = SED_REPLACE.findall(script)
    added = [new for _, _, new in replacements] + SED_INSERT.findall(script if not replacements else "")
    check_text(path, "\n".join(added).replace("\\", ""))
    if is_checked_code(path):
        for _, old, new in replacements:
            if SINK_NAME.search(new) and not SINK_NAME.search(old):
                raise Deny(NO_SINK)


# ---- browsers

FREE_BROWSER = re.compile(r"(?:all|firefox|chromium|webkit|librewolf|icecat|tor[ -]?browser|ungoogled|epiphany|gnome web)\b", re.I)
PROPRIETARY = re.compile(
    r"(?:google[ -]chrome|chrome|msedge|microsoft[ -]edge|opera|vivaldi|brave(?:[ -]browser)?|yandex[ -]browser"
    r"|iexplore|internet explorer|safari|whale|maxthon)(?:[ -](?:stable|beta|dev|unstable|canary))?(?:\.app)?", re.I)
APP_NAMES = re.compile(r"arc|atlas|comet|yandex|edge|puffin|torch|iron|silk|uc|qq|dragon|epic|ecosia|sleipnir|omniweb", re.I)
INSTALLERS = {"apt", "apt-get", "brew", "dnf", "yum", "pacman", "snap", "flatpak", "winget", "choco"}


def is_proprietary(name):
    return bool(PROPRIETARY.fullmatch(os.path.basename(name)))


def rule_browsers(call):
    args = call.args
    options = ("--browser", "--channel", "-b") if call.name == "playwright" else ("--browser",)
    browsers = [value for value in option_values(args, *options) if re.match(r"[a-z]", value, re.I)]
    browsers += filter(is_proprietary, option_values(args, "--channel"))  # other tools have channels too
    apps = option_values(args, "-a") if call.name == "open" else []
    installs = args if call.name in INSTALLERS else []
    if call.name in ("playwright", "browsers") and "install" in args:
        installs = [arg.split("@")[0] for arg in args]
    if (
        is_proprietary(call.name)
        or call.name == "xdg-open"
        or any(not FREE_BROWSER.match(value) for value in browsers)
        or any(is_proprietary(app) or APP_NAMES.fullmatch(app) for app in apps)
        or any(is_proprietary(arg) for arg in installs)
        or any(is_proprietary(value) for value in call.env.values())
        or (call.name in ("start", "start-process") and any(is_proprietary(arg) for arg in args))
    ):
        raise Deny(NO_BROWSER)


RULES = (
    rule_npm, rule_permissions, rule_cloudflare, rule_pnpm_scripts, rule_gh, rule_git_push, rule_git_hooks,
    rule_git_keeps_work, rule_secret_files, rule_changed_files, rule_written_text, rule_env_dump, rule_interpreter,
    rule_browsers, rule_commit_keys, rule_paid_plan,
)


# ---- tools

def check_bash(inp, cwd):
    cmd = inp.get("command") or ""
    try:
        walk(cmd, State(cwd), {})
    except Deny:
        raise
    except Exception:
        check_unread(cmd)


def check_read(inp, cwd):
    filters = re.split(r"[\s,{}]+", inp.get("glob") or "")
    if any(map(is_secret, [inp.get("file_path") or inp.get("path") or "", *filters])):
        raise Deny(NO_SECRET_FILE)


def edit_text(tool, inp, key):
    """All the old_string or new_string text of an Edit or MultiEdit."""
    edits = inp.get("edits", []) if tool == "MultiEdit" else [inp]
    return "\n".join(edit.get(key) or "" for edit in edits)


def text_on_disk(path):
    try:
        with open(path, encoding="utf-8") as file:
            return file.read()
    except (OSError, ValueError):
        return ""


def check_edit(tool, inp, cwd):
    path = absolute(inp.get("file_path") or "", cwd)
    check_target(path)
    if tool == "Write":
        check_text(path, inp.get("content") or "", text_on_disk(path))
    else:
        check_text(path, edit_text(tool, inp, "new_string"), edit_text(tool, inp, "old_string"))


def decide(data):
    tool, inp, cwd = data.get("tool_name", ""), data.get("tool_input") or {}, data.get("cwd")
    if tool == "Bash":
        check_bash(inp, cwd)
    elif tool in ("Read", "Grep"):
        check_read(inp, cwd)
    elif tool in ("Edit", "Write", "MultiEdit"):
        check_edit(tool, inp, cwd)


def main():
    try:
        decide(json.load(sys.stdin))
    except Deny as reason:
        json.dump(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": str(reason),
                }
            },
            sys.stdout,
        )
    except Exception:  # never break a session over a guard bug
        pass


if __name__ == "__main__":
    main()
