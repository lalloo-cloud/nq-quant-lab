"""Forward-test rule registry. See PREREG_FORWARD.md.

Each rule gets `hist`: valid RTH sessions UP TO AND INCLUDING the signal day
(columns open, close, iid_o, iid_c), last row = the signal day. It must return
1 (long next overnight) or 0 (flat), using only data known at the 15:59 close.

NEVER edit a rule once live. forward_test.py hashes each rule's source and
refuses to run if a live rule changes. New rules: add to PREREG_FORWARD.md first.
"""


def on_long(hist):
    return 1


def on_sma200(hist):
    if len(hist) < 200:
        return 0
    return int(hist["close"].iloc[-1] > hist["close"].iloc[-200:].mean())


RULES = {
    "ON_LONG": on_long,
    "ON_SMA200": on_sma200,
}
