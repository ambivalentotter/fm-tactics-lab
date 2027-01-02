"""Whether an engine still works, measured by its own processor time and not by the clock alone.

On a full computer a match can take many times as long as usual and is no fault. An engine stands still
when it has used next to no processor time for the whole limit, and runs in circles when it has used up
the limit in processor time without finishing anything. One that does a little now and then, as a hanging
engine with a waiting loop does, has ten times the limit by the clock.
"""
import ctypes
import os

LONGEST = 10  # limits by the clock, whatever the engine does
ASLEEP = 30  # seconds without a look: the computer slept, or had no time for this program either
IDLE = .01  # of the clock: waiting threads use less than this, a working engine on a full computer more


class _Entry(ctypes.Structure):
    _fields_ = [('size', ctypes.c_uint32), ('usage', ctypes.c_uint32), ('pid', ctypes.c_uint32),
                ('heap', ctypes.c_size_t), ('module', ctypes.c_uint32), ('threads', ctypes.c_uint32),
                ('parent', ctypes.c_uint32), ('priority', ctypes.c_long), ('flags', ctypes.c_uint32),
                ('name', ctypes.c_wchar * 260)]


def _children():
    """{process: the processes it started}, of everything that runs."""
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    kernel.Process32FirstW.argtypes = kernel.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Entry)]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    snapshot, found, entry = kernel.CreateToolhelp32Snapshot(2, 0), {}, _Entry()
    if snapshot in (None, ctypes.c_void_p(-1).value):
        return found
    try:
        entry.size = ctypes.sizeof(entry)
        more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            found.setdefault(entry.parent, []).append(entry.pid)
            more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    return found


def _times(pid):
    """(processor seconds used, time of its start) of a process, or None."""
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.GetProcessTimes.argtypes = [ctypes.c_void_p] + [ctypes.POINTER(ctypes.c_uint64)] * 4
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(0x1000, False, pid)  # only to ask for its times
    if not handle:
        return None
    try:
        began, ended, system, user = (ctypes.c_uint64() for _ in range(4))
        if not kernel.GetProcessTimes(handle, *map(ctypes.byref, (began, ended, system, user))):
            return None
        return (system.value + user.value) / 1e7, began.value
    finally:
        kernel.CloseHandle(handle)


def used(pid):
    """Processor seconds of a host and of the engine process it started, or None if that cannot be told."""
    if os.name != 'nt' or not (own := _times(pid)):
        return None
    children, total, waiting = _children(), own[0], [(pid, own[1])]
    while waiting:
        parent, began = waiting.pop()
        for child in children.get(parent, ()):
            times = _times(child)
            # Windows gives the number of an ended process to a later one: a child is younger than its parent.
            if times and times[1] >= began:
                total += times[0]
                waiting.append((child, times[1]))
    return total


class EngineWork:
    def __init__(self, pid, measure=used):
        self.pid, self.measure, self.since = pid, measure, None

    def stuck(self, limit, since, now):
        """Whether the engine got nowhere since ``since``, the time of its last progress."""
        pause = limit / 8
        # After a gap the count begins again.
        if since != self.since or now - self.looked > max(ASLEEP, 4 * pause):
            self.slept = 0 if since != self.since else self.slept + now - self.looked
            self.since, self.looked, self.first = since, now, None
            return False
        if now - self.looked < pause:
            return False
        self.looked, total = now, self.measure(self.pid)
        awake = now - since - self.slept
        if total is None or awake > LONGEST * limit:
            return awake > limit
        if self.first is None:
            self.first = self.window = total
            self.opened = now
            return False
        if total - self.first > limit:
            return True
        if now - self.opened < limit:
            return False
        idle = total - self.window < IDLE * (now - self.opened)
        self.window, self.opened = total, now
        return idle
