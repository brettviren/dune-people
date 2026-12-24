"""What the shell can complete from the local cache and the password store.

Each is the ``shell_complete`` of a parameter in dune_people.__main__.  They run
while a command line is being typed, so whatever goes wrong they say nothing.
"""

import json
import os
import re
import tempfile
from functools import wraps
from pathlib import Path

from click.shell_completion import CompletionItem

MAX_ITEMS = 200
CACHE_VERSION = 1               # raise it if what is cached changes

# Keys that a record may have, some with a known meaning.
KEYS = dict.fromkeys("at cr crby em fn iid ln mn mt num oi oic pi pic po uid un".split())
KEYS.update(fn="first name", ln="last name", em="email address",
            pi="institution", cr="record creation date(?)")


def completer(func):
    @wraps(func)
    def shell_complete(ctx, param, incomplete):
        try:
            return func(ctx, param, incomplete)[:MAX_ITEMS]
        except Exception:  # a traceback would garble the command line being typed
            return []
    return shell_complete


@completer
def complete_log_output(ctx, param, incomplete):
    """A standard stream or a file."""
    given = ctx.params.get(param.name) or ()
    return [CompletionItem(incomplete, type="file"),
            *(CompletionItem(name) for name in ("stderr", "stdout")
              if name.startswith(incomplete) and name not in given)]


@completer
def complete_log_level(ctx, param, incomplete):
    """The names of log levels, in the case being typed."""
    names = ["debug", "info", "warning", "error", "critical"]
    if incomplete.isupper():
        names = [name.upper() for name in names]
    return [CompletionItem(name) for name in names if name.startswith(incomplete)]


@completer
def complete_pass(ctx, param, incomplete):
    """Entry names, from the file names in the password store.  Nothing is decrypted."""
    head, _, tail = incomplete.rpartition("/")
    if incomplete.startswith("/") or ".." in head.split("/"):
        return []               # outside of the store
    store = os.environ.get("PASSWORD_STORE_DIR") or Path.home() / ".password-store"
    top = os.path.join(store, head)
    found = []
    for where, dirs, files in os.walk(top):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".")
                         and (where != top or d.startswith(tail)))
        for name in sorted(files):
            entry = os.path.relpath(os.path.join(where, name), store)
            if not entry.endswith(".gpg") or re.search(r"[\s,]", entry):
                continue        # click's shell code would split the name
            if entry[:-4].startswith(incomplete):
                found.append(CompletionItem(entry[:-4]))
        if len(found) >= MAX_ITEMS:
            break
    return found


def cache_file():
    """Where the values found in the HTML are kept, as parsing it is slow."""
    top = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(top) / "dune-people" / "completions.json"


def known_values(html):
    """The values of each key, as {key: [value, ...]}, from the cache if HTML is unchanged since."""
    path = Path(html).resolve()
    stat = path.stat()
    stamp = [CACHE_VERSION, str(path), stat.st_mtime_ns, stat.st_size]
    cache = cache_file()
    try:
        old = json.loads(cache.read_text())
        if old["stamp"] == stamp:
            return old["values"]
    except (OSError, ValueError, KeyError, TypeError):
        pass

    from dune_people.__main__ import parse_colldb_html
    found = {}
    for rec in parse_colldb_html(path):
        for key, value in rec.items():
            # A value is matched as a regex, so "." can stand for what a shell may mangle.
            found.setdefault(key, set()).add(re.sub(r"[^\w@-]", ".", value))
    values = {key: sorted(vals) for key, vals in found.items()}
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        # mkstemp makes it readable only by me; renaming it, never half written.
        fd, tmp = tempfile.mkstemp(dir=cache.parent)
        with os.fdopen(fd, "w") as fp:
            json.dump({"stamp": stamp, "values": values}, fp)
        os.replace(tmp, cache)
    except OSError:             # just slow again next time
        pass
    return values


@completer
def complete_query(ctx, param, incomplete):
    """The key of a key=val query, and then the values that it has in the HTML."""
    given = ctx.params.get(param.name) or ()
    key, eq, start = incomplete.partition("=")
    if not eq:
        return [CompletionItem(k + "=", help=h) for k, h in KEYS.items()
                if k.startswith(incomplete)]
    return [CompletionItem(key + eq + v) for v in known_values(ctx.params["html"]).get(key, [])
            if v.lower().startswith(start.lower()) and key + eq + v not in given]
