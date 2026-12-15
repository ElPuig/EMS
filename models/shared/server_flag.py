# -*- coding: utf-8 -*-

"""Context flags that lift a guard, unforgeable from outside.

Any RPC call chooses its own context, so a guard lifted by `context.get('flag')` is lifted for whoever
sends it. `env.su` cannot be sent, and is the Odoo way for server code; a flow that must keep the
user's own access rules instead puts SERVER_FLAG, a value no client knows, in the flag."""

import secrets

SERVER_FLAG = secrets.token_hex(16)


def server_flag(env, key):
    """Whether the context flag `key` is on and was put there by server code."""
    value = env.context.get(key)
    return bool(value) and (env.su or value == SERVER_FLAG)
