"""Entry point of the packaged ursoDATA desktop app (PyInstaller): the Qt app."""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from ursodata.qt.app import main
    sys.exit(main([a for a in sys.argv[1:] if not a.startswith("-psn_")]))
