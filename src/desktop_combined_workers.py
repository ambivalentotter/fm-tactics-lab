"""Fingerprinting a large experiment in a few processes.

Working out what the engine was given for one tactic takes tens of milliseconds, and a search has
thousands of tactics. The work runs outside the server, so that the page and a running experiment are
not held up: at most four processes, one while matches are being played. Each does exactly what the
server itself would do (desktop_combined_results._solve). This file is also the program they run.
"""
from collections import deque
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

MOST = 4
CHUNK = 50


def _processes():
    return min(MOST, max(1, (os.cpu_count() or 2) // 2))


def _start(job, provenance):
    process = subprocess.Popen(
        [sys.executable, '-B', '-X', 'utf8', str(Path(__file__).resolve())], stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding='utf8',
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    process.stdin.write(json.dumps({'path': sys.path, 'job': job, 'provenance': provenance}) + '\n')
    return process


def _stop(process):
    try:
        process.stdin.close()
        process.wait(10)
    except (OSError, subprocess.TimeoutExpired):
        process.kill()
    process.stdout.close()


def solve(job, provenance, todo, emit, playing):
    """Call ``emit([[stem, result], ...])`` for the (variant, stem) pairs. Returns the pairs left undone.

    ``job`` holds the experiment's settings, its folder as text and the server's check of the engine.
    ``playing()`` says whether matches are being played.
    """
    chunks = deque(todo[start:start + CHUNK] for start in range(0, len(todo), CHUNK))
    guard = threading.Lock()

    def work(number):
        process = chunk = None
        try:
            while chunks:
                if number and playing():
                    if process:
                        _stop(process)
                        process = None
                    time.sleep(1)
                    continue
                with guard:
                    chunk = chunks.popleft() if chunks else None
                if chunk is None:
                    break
                process = process or _start(job, provenance)
                process.stdin.write(json.dumps(chunk) + '\n')
                process.stdin.flush()
                solved = json.loads(process.stdout.readline())
                with guard:
                    emit(solved)
                chunk = None
        except (OSError, ValueError):
            if chunk:
                chunks.append(chunk)  # Left for the other processes, or for the caller.
        finally:
            if process:
                _stop(process)

    threads = [threading.Thread(target=work, args=(number,), daemon=True)
               for number in range(min(_processes(), len(chunks)))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return [pair for chunk in chunks for pair in chunk]


def _serve():
    replies = os.fdopen(os.dup(1), 'w', encoding='utf8')
    os.dup2(2, 1)  # Anything printed while the app loads must not reach the replies.
    first = json.loads(sys.stdin.readline())
    sys.path[:] = first['path']
    job = first['job']
    # The server has checked the engine already, and nothing here plays a match.
    import desktop_engine
    engine = job.pop('engine')
    desktop_engine.initialize = lambda root, installation=None: engine
    import fm27_tactics_server as app
    import desktop_combined_results as combined
    job['_dir'] = Path(job['_dir'])
    experiment = combined._Experiment(app, job, first['provenance'])
    # The input stream ends when the server closes it, or when the server itself ends.
    for line in sys.stdin:
        replies.write(json.dumps([[stem, combined._solve(experiment, variant, stem)]
                                  for variant, stem in json.loads(line)]) + '\n')
        replies.flush()


if __name__ == '__main__':
    _serve()
