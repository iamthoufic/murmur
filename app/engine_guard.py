"""Runs GPT-SoVITS's api_v2.py on macOS and Linux, and ends it the moment Murmur goes away.

Murmur holds this process's stdin open. When Murmur exits for any reason, even a crash, the operating
system closes that pipe, the read below returns, and the engine stops, freeing the graphics card.
Windows does the same with a job object (engine.die_with_me).
"""
import os
import runpy
import sys
import threading


def watch():
    try:
        while sys.stdin.buffer.read(1024):
            pass
    finally:
        os._exit(0)


threading.Thread(target=watch, daemon=True).start()
sys.argv = sys.argv[1:]                     # api_v2.py and its own arguments
sys.path.insert(0, os.getcwd())
runpy.run_path(sys.argv[0], run_name="__main__")
