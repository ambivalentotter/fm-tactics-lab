"""Nothing in the program changes the priority or the processors of a process or a thread, its own or another's."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
# The names of Windows, of the C runtime, of Python, .NET, PowerShell and Rust. The lists of names that an engine
# build imports, native/*_metadata.json, are data about the game and call nothing.
CALLS = re.compile(r'''Set\w*Priority\w*|PriorityClass|\w*PRIORITY_CLASS\w*|THREAD_PRIORITY\w*|ThreadPriority\w*|thread_priority
    |Set\w*Affinity\w*|ProcessorAffinity|IdealProcessor\w*|sched_set\w+|cpu_affinity|setpriority|\bos\.nice\b|\.nice\(
    |Set\w*CpuSet\w*|(?:Set|NtSet)\w*(?:Process|Thread)Information|NtSetInformation\w+|\w+_MODE_BACKGROUND\w*
    |LIMIT_AFFINITY|LIMIT_SCHEDULING_CLASS|\bstart\b[^\n]*\s/(?:low|belownormal|abovenormal|high|realtime|affinity)\b''', re.VERBOSE)
FOLDERS = ('src', 'scripts', 'native', 'tauri')
ENDINGS = ('.py', '.js', '.html', '.rs', '.cpp', '.h', '.cs', '.ps1', '.bat', '.cmd', '.toml', '.manifest')


def sources():
    files = [path for path in ROOT.iterdir() if path.suffix in ENDINGS]
    for folder in FOLDERS:
        files += [path for path in (ROOT/folder).rglob('*')
                  if path.suffix in ENDINGS and not {'target', 'vendor', 'node_modules'} & set(path.relative_to(ROOT).parts)]
    return files


class NoPriority(unittest.TestCase):
    def test_no_source_file_sets_a_priority_or_an_affinity(self):
        files = sources()
        self.assertTrue({'.py', '.rs', '.cpp', '.js'} <= {path.suffix for path in files})
        found = [f'{path.relative_to(ROOT)}: {name}' for path in files
                 for name in CALLS.findall(path.read_text(encoding='utf8', errors='replace'))]
        self.assertEqual(found, [])

    def test_the_search_knows_the_usual_ways(self):
        for call in ('kernel32.SetThreadPriority(thread, -2)', 'SetPriorityClass(process, 0x4000)', 'SetProcessAffinityMask(p, 1)',
                     'subprocess.BELOW_NORMAL_PRIORITY_CLASS', 'os.nice(10)', 'psutil.Process().nice(5)', 'process.cpu_affinity([0])',
                     '$p.PriorityClass = "Idle"', 'Thread.CurrentThread.Priority = ThreadPriority.Lowest', '$p.ProcessorAffinity = 3',
                     'SetThreadInformation(t, 3, x, 4)', 'JOB_OBJECT_LIMIT_PRIORITY_CLASS', 'cmd /c start /low fm.exe',
                     'SetThreadIdealProcessorEx(t, p, q)', 'SetProcessDefaultCpuSets(p, a, 1)'):
            self.assertTrue(CALLS.search(call), call)

    def test_the_job_of_the_engines_only_ends_them_with_the_app(self):
        # A job object can carry a priority and an affinity; the flags say which of its fields count.
        text = (ROOT/'src/fm27_batch.py').read_text(encoding='utf8')
        self.assertEqual(re.findall(r'\.flags\s*=\s*(\w+)', text), ['0x2000'])  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        for name in ('desktop_host.cpp', 'xgp_diagnostic.cpp'):
            text = (ROOT/'native'/name).read_text(encoding='utf8')
            flags = {flag for found in re.findall(r'LimitFlags\s*=\s*([\w |]+)', text) for flag in found.split('|')}
            self.assertIn('JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE', flags, name)
            self.assertLessEqual(flags, {'JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE', 'JOB_OBJECT_LIMIT_ACTIVE_PROCESS'}, name)


if __name__ == '__main__':
    unittest.main()
