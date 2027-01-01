import os
import sys


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    selftest = "--selftest" in argv
    if "--version" in argv:
        from . import __version__
        print("KeCut", __version__)
        return 0
    from .ui.app import KeCutApp
    app = KeCutApp(selftest=selftest)
    app.run()
    if selftest:
        return 0 if app.selftest_ok else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
