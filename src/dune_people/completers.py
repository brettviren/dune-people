"""What the shell can complete from the local cache and the password store.

Each is the ``shell_complete`` of a parameter in dune_people.__main__.  They run
while a command line is being typed, so whatever goes wrong they say nothing.
"""

import os
import re
from functools import wraps
from pathlib import Path

from click.shell_completion import CompletionItem

MAX_ITEMS = 200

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


@completer
def complete_query(ctx, param, incomplete):
    """The key of a key=val query, and then the values that it has in the cache."""
    given = ctx.params.get(param.name) or ()
    key, eq, start = incomplete.partition("=")
    before = key + eq
    if not eq:                  # bash makes three words of key=val
        before, start = "", incomplete
        if given and given[-1] in KEYS:
            key = given[-1]
        elif len(given) > 1 and given[-1] == "=":
            key = given[-2]
        else:
            return [CompletionItem(k + "=", help=h) for k, h in KEYS.items()
                    if k.startswith(incomplete)]

    from dune_people.__main__ import parse_colldb_html
    # A value is matched as a regex, so "." can stand for what a shell may mangle.
    values = {re.sub(r"[^\w@-]", ".", rec[key])
              for rec in parse_colldb_html(ctx.params["html"]) if key in rec}
    return [CompletionItem(before + v) for v in sorted(values)
            if v.lower().startswith(start.lower()) and before + v not in given]
