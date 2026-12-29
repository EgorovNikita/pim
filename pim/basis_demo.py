"""Synthetic checkout and issuer data. No repository access or writes to Git."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from . import basis, core, task


def main():
    scope = dict(space="lab", project="press", task="layout")
    card = dict(rev=1, goal="wrap", owner="ada", stage="approved",
                source="decision.1", since=1, seen=2)
    cut = dict(actor="ada", read=True, act=True, hidden=[], now=5, until=8,
               as_of=5, known_at=5, journal={})
    trust = dict(test="ci", review="bob")
    old = dict(project="press", head="1" * 40, tree="2" * 40, clean=True)
    new = dict(project="press", head="3" * 40, tree="4" * 40, clean=True)

    def assertion(state, kind):
        raw = basis.encode(dict(profile=basis.PROFILE, history=pin, scope=scope, card=card,
                                head=state["head"], tree=state["tree"], kind=kind,
                                issuer=trust[kind], passed=True, at=4, until=7))
        # Simulate the issuer's external pin only at issuance.
        return raw, sha256(raw).hexdigest()

    with TemporaryDirectory() as work:
        path = Path(work) / "history.json"
        pin = task.export(dict(profile=task.CARDS_11, scope=scope, records=[card]), path)
        test, review = assertion(old, "test"), assertion(old, "review")
        retest, renewed = assertion(new, "test"), assertion(new, "review")
        cases = [
            (old, [test, review]),
            (new, [test, review]),
            (new, [retest, review]),
            (new, [retest, renewed]),
            (dict(new, clean=False), [retest, renewed]),
        ]
        for state, evidence in cases:
            print(core.dumps(basis.reopen(path, pin, scope, cut, state, trust, evidence)))


if __name__ == "__main__":
    main()
