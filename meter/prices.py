# SPDX-FileCopyrightText: 2026 ItsWempo
# SPDX-License-Identifier: AGPL-3.0-or-later
"""List prices, in dollars per million tokens.

Source: Anthropic's model table as of 2026-12-10, checked on 2026-12-26 against
the cost the Claude CLI prints for the same call. A cache write costs 1.25x the
input price for five minutes and 2x for an hour. Update PRICES when a model or
a price changes; an unknown model is priced like the newest one in its family
and its rows say `"priced": "guess"`.
"""

# model: (input, output, cache read)
PRICES = {
    "claude-fable-5-2": (8.0, 40.0, 0.20),
    "claude-fable-5-1": (10.0, 50.0, 1.0),
    "claude-fable-5": (10.0, 50.0, 1.0),
    "claude-opus-5-6": (4.0, 20.0, 0.20),
    "claude-opus-5-5": (4.0, 20.0, 0.20),
    "claude-opus-5": (5.0, 25.0, 0.50),
    "claude-opus-4-8": (5.0, 25.0, 0.50),
    "claude-opus-4-7": (5.0, 25.0, 0.50),
    "claude-opus-4-6": (5.0, 25.0, 0.50),
    "claude-sonnet-5-6": (2.0, 10.0, 0.10),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10),
    "claude-sonnet-5": (2.0, 10.0, 0.20),
    "claude-sonnet-4-6": (3.0, 15.0, 0.30),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "claude-haiku-4-5": (1.0, 5.0, 0.10),
}
# Haiku 5.5 costs five times as much once a prompt passes 100K tokens.
LONG_PROMPT = {"claude-haiku-5-5": (100_000, 5.0)}
FAST_MODE = {"claude-opus-5-5": 2.0, "claude-fable-5-2": 2.0, "claude-opus-5": 2.0}
WRITE_5M, WRITE_1H = 1.25, 2.0
WEB_SEARCH = 0.01  # dollars per search
NEWEST = {"fable": "claude-fable-5-2", "opus": "claude-opus-5-6",
          "sonnet": "claude-sonnet-5-6", "haiku": "claude-haiku-5-5"}


def known_model(model):
    """The PRICES key for a model id, and whether it is an exact match."""
    name = (model or "").split("[")[0]
    if name in PRICES:
        return name, True
    dated = name.rsplit("-", 1)
    if len(dated) == 2 and len(dated[1]) == 8 and dated[1].isdigit() and dated[0] in PRICES:
        return dated[0], True
    for family, newest in NEWEST.items():
        if family in name:
            return newest, False
    return NEWEST["opus"], False


def cost(model, tokens, fast=False, searches=0):
    """Dollars for one API call. `tokens` holds the five kinds the ledger keeps."""
    name, _ = known_model(model)
    price_in, price_out, price_read = PRICES[name]
    prompt = sum(tokens[k] for k in ("input", "cache_read", "cache_write_5m", "cache_write_1h"))
    scale = 1.0
    if name in LONG_PROMPT and prompt > LONG_PROMPT[name][0]:
        scale *= LONG_PROMPT[name][1]
    if fast:
        scale *= FAST_MODE.get(name, 1.0)
    dollars = (tokens["input"] * price_in
               + tokens["output"] * price_out
               + tokens["cache_read"] * price_read
               + tokens["cache_write_5m"] * price_in * WRITE_5M
               + tokens["cache_write_1h"] * price_in * WRITE_1H)
    return dollars * scale / 1e6 + searches * WEB_SEARCH
