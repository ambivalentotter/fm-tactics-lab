"""Bounded desktop native sessions with streamed, independently validated results.

An engine that crashes, stands still or ends by itself is replaced after a short wait, and its unfinished
matches are played again with the same seeds. So is a match whose result cannot be read or verified. One
that failed every try with its seed is set aside, and a match with another seed is played in its place:
every tactic keeps its number of matches against each opponent. The run ends only when that fails as
well, or when one worker's engines keep ending while no match of the run is finished.
"""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import ctypes
import hashlib
import json
import math
import os
from pathlib import Path
import queue
import re
import subprocess
import threading
import time
import uuid

from fm27_batch import BatchRunner, MatchCancellation, own_child_processes
from fm27_simulator import inspect_log
import fm27_match_events
import fm27_event_telemetry
import fm27_player_state
from desktop_engine import CHECK_LIMIT, activation_failure, crashed, readable_rows
import desktop_match_files as match_files
from desktop_engine_work import EngineWork
from desktop_storage import require_space, write_json_atomic as save
from desktop_execution import verify_execution_player, execution_receipts


def sha(path):
    with Path(path).open('rb')as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


EXCEPTION_ROW='{"event":"exception",'


def read_rows(path,live=False,mended=None):return parse_rows(path.read_text(encoding='utf8'),live,mended)


def parse_rows(text,live=False,mended=None):
    """Every row of an engine's log; ValueError when something in the file is not readable.

    The host's crash handler writes its row without waiting for the row being written, so that one can be
    interrupted: {"event":"state","players":[1{"event":"exception",...}, and the rest on the next line.
    Both rows are still whole and are read; ``mended`` is a list that gets each interrupted row.
    ``live`` leaves out a last line that is still being written."""
    lines=text.splitlines(keepends=True)
    rows=[];index=0
    while index<len(lines):
        line=lines[index];index+=1
        if not line.strip() or (live and index==len(lines) and not line.endswith('\n')):continue
        try:rows.append(json.loads(line))
        except json.JSONDecodeError:
            found=mended_rows(line,lines[index:],live)
            if found is None:raise
            exceptions,row,used=found;index+=used;rows+=exceptions
            if row is not None:
                rows.append(row)
                if mended is not None:mended.append(row)
    return rows


def mended_rows(line,following,live=False):
    """(exception rows, the row they interrupted, following lines used) of an unreadable line, or None.

    The row is None when its end has not been written yet, which only a ``live`` file may have."""
    exceptions=[];used=0;text=line.rstrip('\r\n')
    while True:
        at=text.find(EXCEPTION_ROW)
        if at>=0:
            try:row,end=json.JSONDecoder().raw_decode(text,at)
            except ValueError:return None
            if row.get('event')!='exception':return None
            exceptions.append(row);text=text[:at]+text[end:]
            continue
        try:row=json.loads(text)
        except ValueError:row=None
        if exceptions and isinstance(row,dict)and'event'in row:return exceptions,row,used
        # Each exception row ends one line, so it can move the rest of the row by one line only.
        if used==len(exceptions):return None
        if used==len(following):return (exceptions,None,used)if live else None
        if live and used+1==len(following)and not following[used].endswith('\n'):return exceptions,None,used+1
        text+=following[used].rstrip('\r\n');used+=1


class BrokenSession(Exception):
    """What an engine wrote makes no sense; another one can play the same matches."""


def session_rows(path,mended=None):
    """The rows of a session's log. An engine that crashed can leave a broken line in it."""
    try:return read_rows(path,live=True,mended=mended)
    except ValueError:return readable_rows(path)


def ended_because(returncode,rows,hung):
    """Why an engine ended by itself, in a few words."""
    if hung:return '引擎长时间没有进展'
    module=next((row.get('module')for row in reversed(rows)if row.get('event')=='native_av_diagnostic'),None)
    code=f'0x{returncode&0xffffffff:08X}'if returncode>255 or returncode<0 else str(returncode)
    return f'引擎意外结束，代码 {code}'+(f' ({module})'if module else'')


def original_name(path):
    """The name of a match's file without the numbers of further tries."""
    return re.sub(r'(\.resume\d+)+$','',path.stem)+path.suffix


def replacement_seed(seed):return int(hashlib.sha256(f'replacement:{seed}'.encode()).hexdigest()[:8],16)


def read_marker(path,timeout=5):
    """Read a match's completion marker.

    The host holds the new file exclusively until it is written, so a reader
    that sees it appear can briefly be denied access.
    """
    deadline=time.monotonic()+timeout
    while True:
        try:return json.loads(path.read_text(encoding='utf8'))
        except PermissionError:
            if time.monotonic()>=deadline:raise
            time.sleep(.01)


def prepare(task):
    """Make a match's input, if that was left until an engine is ready for it."""
    if 'prepare'in task:task['prepare'](task);del task['prepare']


def merged_rows(receipt,rows):
    events={row['event']for row in rows}
    return receipt['session_rows']+[row for row in receipt['original_bootstrap_rows']if row['event']not in events]+rows


def match_importance_receipt(rows, scenario):
    expected = scenario.get('match_importance')
    if expected is None:
        return None
    receipts = [row for row in rows if row.get('event') == 'native_match_importance_readback']
    if len(receipts) != 1:
        raise ValueError('比赛重要性缺少唯一的原生回读')
    receipt = receipts[0]
    if (receipt.get('verified') is not True or receipt.get('requested') != expected
            or receipt.get('starters') != [[expected] * 11, [expected] * 11]):
        raise ValueError('比赛重要性与双方首发的原生回读不一致')
    return expected


def inspect_saved_run(directory,run,scenario=None):
    log=directory/run['log'];text=match_files.read_text(directory,run['log'])
    if not run.get('startup_receipt'):return inspect_log(log,rows=[json.loads(line)for line in text.splitlines()if line])
    path=(directory/run['startup_receipt']).resolve()
    if directory.resolve()not in path.parents or sha(path)!=run['startup_receipt_sha256']:
        raise ValueError('复用宿主启动回执已改变，无法接续此实验')
    receipt=json.loads(path.read_text(encoding='utf8'))
    rows=merged_rows(receipt,parse_rows(text))
    if scenario is not None:
        execution_receipts(rows,scenario)
        match_importance_receipt(rows, scenario)
        fm27_player_state.collect(rows,scenario)
    return inspect_log(log,rows=rows)


class ManifestPipe:
    """A manifest that stays open, so that an engine takes one match after another.

    The host reads its manifest line by line while it plays, and waits where nothing is written yet.
    Both of its processes open it: the outer one at once, for the first line only, and the engine's
    own process when it has started and can take a match.
    """
    def __init__(self,first_lines):
        from ctypes import wintypes
        self.kernel=kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.CreateNamedPipeW.argtypes=[wintypes.LPCWSTR]+[wintypes.DWORD]*6+[ctypes.c_void_p]
        kernel.CreateNamedPipeW.restype=wintypes.HANDLE
        kernel.ConnectNamedPipe.argtypes=[wintypes.HANDLE,ctypes.c_void_p]
        kernel.GetNamedPipeClientProcessId.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.ULONG)]
        kernel.WriteFile.argtypes=[wintypes.HANDLE,ctypes.c_char_p,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD),ctypes.c_void_p]
        kernel.CloseHandle.argtypes=[wintypes.HANDLE]
        self.name=f'\\\\.\\pipe\\FM27Manifest_{os.getpid()}_{uuid.uuid4().hex}'
        self.first_lines=first_lines;self.engine=None;self.ends=[]
        for first in (0x80000,0):
            # Outgoing, bytes, never blocking, this computer only; two ends, one for each process.
            end=kernel.CreateNamedPipeW(self.name,2|first,1|8,2,1<<16,0,0,None)
            if end in (None,wintypes.HANDLE(-1).value):
                error=ctypes.WinError(ctypes.get_last_error());self.close();raise error
            self.ends.append(end)
        self.unread=list(self.ends)

    @property
    def connected(self):return self.engine is not None

    def connect(self,host_pid):
        """Greet whoever has opened the manifest. True once that includes the engine."""
        for end in list(self.unread):
            pid=ctypes.c_ulong()
            if self.kernel.ConnectNamedPipe(end,None)or ctypes.get_last_error()!=535:continue
            if not self.kernel.GetNamedPipeClientProcessId(end,ctypes.byref(pid)):continue
            self.unread.remove(end)
            if pid.value!=host_pid:self.engine=end
            self._write(end,self.first_lines)
        return self.connected

    def send(self,lines):self._write(self.engine,lines)

    def _write(self,end,text):
        data=text.encode('utf8');written=ctypes.c_ulong()
        if not self.kernel.WriteFile(end,data,len(data),ctypes.byref(written),None):
            # The process has closed; its session notices that by itself.
            if ctypes.get_last_error()in (109,232,233):return
            raise ctypes.WinError(ctypes.get_last_error())
        if written.value!=len(data):raise OSError('比赛引擎没有读取任务清单')

    def close(self):
        for end in self.ends:self.kernel.CloseHandle(end)
        self.ends=[];self.unread=[]


class EngineSessions:
    """The engine processes of a runner, and the matches they play.

    Hosts that read their manifest while they play are fed: a free engine takes the next match that no
    other has started, and while the runner holds its engines they wait for the next run's matches.
    Older hosts get a fixed list of matches each.
    """
    ahead=6  # the most matches a fed engine holds behind the one it plays
    ahead_shared=2  # the same while several experiments may play, so that a worker can change hands soon

    def __init__(self,runner,details,telemetry,limit=None):
        self.runner,self.details,self.telemetry,self.limit=runner,details,telemetry,limit
        self.fed=limit is not None
        self.messages=queue.Queue(maxsize=6)
        # With other experiments beside this one the workers are shared, and each engine takes one first.
        self.slots=runner.slots;self.leaving=set();self.idle_since={};self.unplayed=0
        most=max(1,min(runner.startup_workers,(os.cpu_count()or 2)//4))
        self.startup_slot=self.slots.share.starts(most)if self.slots else threading.BoundedSemaphore(most)
        self.waiting=deque();self.changed=threading.Condition();self.closing=False;self.threads=[];self.paths={};self.left=0

    def add(self,tasks):
        """Matches for a fed runner. Engines still running take them at once; missing ones are started."""
        with self.changed:
            self.root=Path(tasks[0]['path']).parent;self.submitted=time.perf_counter()
            self.paths={id(task):task['path']for task in tasks}
            self.waiting.extend(tasks);self.changed.notify_all()
        self.staff(len(tasks))

    def take_back(self):
        """Withdraw the matches that no engine holds yet: how many."""
        with self.changed:count=len(self.waiting);self.waiting.clear();return count

    def staff(self,matches=None):
        """Start the engines that are missing for this many matches, or for those that wait while others are played."""
        with self.changed:
            if self.closing:return
            self.threads=[thread for thread in self.threads if thread.is_alive()]
            if matches is None:matches=len(self.threads)+len(self.waiting)
            for _ in range(min(self.runner.workers,matches)-len(self.threads)):
                thread=threading.Thread(target=self.lane,name='fm27-desktop-session',daemon=True)
                self.threads.append(thread);thread.start()

    def busy(self):return any(thread.is_alive()for thread in self.threads)

    def close(self):
        """Let every engine finish and close; returns when none is left."""
        with self.changed:self.closing=True;self.changed.notify_all()
        for thread in self.threads:thread.join()

    def lane(self):
        try:
            while not self.over()and not self.runner.stop.is_set():
                if self.next_match()is None:self.rest()
                elif self.take_slot():
                    try:self.launch([],None)
                    finally:self.give_slot()
        except BaseException as error:
            # Unreported, its match would be missing and the run would wait for it for ever.
            self.publish(('error',error))

    def demand(self):
        """How many engines this experiment has a use for now."""
        if not self.fed:return self.unplayed
        rested=time.monotonic()-self.slots.share.patience
        idle=sum(since<rested for since in list(self.idle_since.values()))
        held=self.slots.used-self.slots.leaving
        return held-idle+min(len(self.waiting),self.slots.limit-held)

    def take_slot(self):
        """True when this engine may run. Otherwise waits a moment: other experiments have the workers."""
        if self.slots is None or self.slots.take():return True
        self.runner.stop.wait(.05)
        return False

    def give_slot(self):
        if self.slots is None:return
        lane=threading.get_ident();leaving=lane in self.leaving
        self.leaving.discard(lane);self.slots.give(leaving)

    def gives_way(self,held):
        """True if this engine takes no further match: there are fewer workers now, or another experiment is owed its one.

        The engines first play what they hold. The first one without a match closes.
        """
        if self.slots is None:return False
        if threading.get_ident()in self.leaving:return True
        if not self.slots.excess():return False
        if held==0 and self.slots.claim():self.leaving.add(threading.get_ident());return True
        return held>0

    def over(self):
        """No match can still come for this engine."""
        return self.fed and(self.closing or not self.runner.holding and not self.waiting)

    def rest(self):
        with self.changed:
            if not self.waiting and not self.closing:self.changed.wait(.25)

    def next_match(self):
        with self.changed:return self.waiting[0]if self.waiting else None

    def revive(self):
        """Whether engines play, or were started again for matches put back after the last one had closed."""
        if not self.busy()and self.waiting:self.staff()
        return self.busy()

    def put_back(self,*tasks):
        # A replay gets a new file beside the first one, which stays as it is.
        with self.changed:
            for task in reversed(tasks):task['path']=self.paths[id(task)];self.waiting.appendleft(task)
            self.changed.notify_all()

    def fault(self,task,cause):
        """An engine ended by itself. None if another one is to be started, else why the run ends.

        ``task`` is the match it was playing, if any. Faults count as being in a row for one worker, and
        only as long as no engine of the run finishes a match."""
        runner=self.runner;lane=threading.get_ident()
        stop=runner.failed_try(task,'native_session',cause)if task else None
        with runner.lock:
            row=runner.faults[lane]=runner.faults.get(lane,0)+1
            if stop is None and row>=runner.fault_limit:
                stop=f'比赛引擎连续 {row} 次意外结束，其间没有完成任何比赛。原因：{cause}。已完成的比赛已保留，可继续此实验'
            if stop is None:runner.engine_restarts+=1
        return stop

    def feed(self,pipe,process,manifest,chunk,done):
        """Give the engine its next match, and while many are waiting more ahead of it.

        It plays those even when this process is slow to get its turn. Each one beyond the first takes
        two more waiting per engine, so the last matches are still dealt out one at a time.
        """
        given=False
        if not pipe.connected and not pipe.connect(process.pid):return given
        ahead=self.ahead_shared if self.slots and self.slots.share.several else self.ahead
        while len(chunk)<self.limit and not self.runner.stop.is_set()and not self.gives_way(len(chunk)-done):
            with self.changed:
                held=len(chunk)-done
                enough=(2*held-1)*self.runner.workers
                if not(self.waiting and(held==0 or held<=ahead and len(self.waiting)>=enough)):break
                task=self.waiting.popleft()
            chunk.append(task);prepare(task);lines='\n'.join(self.manifest_fields(task))+'\n'
            # The file is the record that ties each finished match to its input; a resumed run reads it.
            with manifest.open('a',encoding='utf8',newline='\n')as stream:stream.write(lines)
            pipe.send(lines);given=True
        return given

    def wait_to_retry(self,delay):
        """True if the start need not be tried again."""
        until=time.monotonic()+delay
        while not self.over():
            left=until-time.monotonic()
            if left<=0:return self.runner.stop.is_set()
            if self.runner.stop.wait(min(left,.25)):return True
        return True

    def manifest_fields(self,task):
        path=Path(task['path'])
        if match_files.exists(path.parent,path.name):
            # Only an explicitly resumed batch can reach an existing
            # path. Keep cancelled/failed attempts and their seeds.
            for attempt in range(1,10000):
                other=path.with_name(path.stem+f'.resume{attempt}'+path.suffix)
                if not match_files.exists(path.parent,other.name)and not match_files.exists(path.parent,other.name+'.worker_done'):break
            else:raise ValueError('过多已有尝试记录，须检查现场')
            task['path']=other
        path=Path(task['path']);path.parent.mkdir(parents=True,exist_ok=True)
        values=[str(Path(task.get('fixture')or self.runner.root/'fm27_native/fixtures/match.pkm').resolve()),
                str(Path(task['config']).resolve()),str(path.resolve()),str(task.get('played_seed',task['seed'])),str(Path(task['dump']).resolve())if task.get('dump')else'-']
        if any('\n'in x or '\r'in x for x in values):raise ValueError('任务路径包含换行符')
        return values

    def publish(self,message):
        while not self.runner._abort and not self.closing:
            try:self.messages.put(message,timeout=.1);return
            except queue.Full:pass

    def session(self,chunk):
        while not self.take_slot():
            if self.runner.stop.is_set():return
        try:
            # A replay gets a new file beside the damaged one, which stays as it is.
            paths={id(task):task['path']for task in chunk}
            while chunk:
                damaged=[]
                self.launch(chunk,damaged)
                for task in damaged:task['path']=paths[id(task)]
                chunk=damaged
        finally:
            with self.changed:self.unplayed-=1
            self.give_slot()

    def launch(self,chunk,damaged):
        runner=self.runner;delay=runner.start_backoff
        for attempt in range(1,runner.start_attempts+1):
            again=self.start(chunk,attempt<runner.start_attempts,damaged)
            if again=='fault':
                with runner.lock:row=runner.faults.get(threading.get_ident(),1)
                self.wait_to_retry(runner.start_backoff*2**(row-1));return
            if not again:return
            with runner.lock:runner.start_retries+=1
            # Wait without holding a start-up slot; a cancelled run stops waiting at once.
            if self.wait_to_retry(delay):return
            delay*=2

    def start(self,chunk,may_retry,damaged):
        """Run one session. True if its engine never started and it should be started again;
        'fault' if the engine ended by itself and another one is to play its unfinished matches.

        Matches to be played again are added to ``damaged``, or put back for any engine of a fed runner.
        A fed session begins without matches: ``chunk`` grows as the engine takes them.
        """
        runner=self.runner
        if runner.stop.is_set()or self.over():return
        root=Path(chunk[0]['path']).parent if chunk else self.root
        bytes_per_match=(5 if self.telemetry else 3)*1024**2
        require_space(root,additional_bytes=min(len(chunk)or 1,64)*bytes_per_match)
        folder=root/'worker_sessions'/uuid.uuid4().hex;folder.mkdir(parents=True)
        startup=folder/'session.jsonl';manifest=folder/'manifest.txt'
        fields=['FM27DW2',str(self.limit if self.fed else len(chunk))]if runner.counted_sessions else ['FM27DW1']
        for task in chunk:fields.extend(self.manifest_fields(task))
        manifest.write_text('\n'.join(fields)+'\n',encoding='utf8',newline='\n')
        cancellation=MatchCancellation();process=pipe=None;key=folder.name;completed=0;receipt=None;failure=None
        cancel_started=None;starting=False;slow_start=False;ended=closing=hung=False;mended=[];forced=False;checked_space=64
        try:
            if self.fed:pipe=ManifestPipe('\n'.join(fields)+'\n')
            env=os.environ.copy()
            env.pop('FM27_SKIP_EVENT_DETAILS',None)
            env.pop('FM27_MICRO_TELEMETRY',None)
            if self.telemetry:env['FM27_MICRO_TELEMETRY']='1'
            if not self.details:
                env['FM27_SKIP_EVENT_DETAILS']='1'
                env.pop('FM27_DESKTOP_EVENTS_AUDIT',None)
            for name in list(env):
                if name.startswith(('FM27_IMPORT_','FM27_EXPORT_','FM27_EPISODE_','FM27_SAVE_SECTION_','FM27_SAVED_CORE_','FM27_AI_'))or name=='FM27_DESKTOP_STATS_AUDIT':env.pop(name)
            command=[str(runner.host),'--worker-manifest',pipe.name if pipe else str(manifest),
                     '--output',str(startup),'--tick-step','1','--cancel-event',cancellation.name]
            # Limit simultaneous DLL activation. Workers release this slot
            # before simulating, so the configured match concurrency remains available.
            while not runner.stop.is_set()and not self.over()and not(self.fed and self.gives_way(0)):
                if self.startup_slot.acquire(timeout=.1):
                    starting=True
                    break
            if not starting:return
            with runner.lock:
                if runner.stop.is_set():return
                process=subprocess.Popen(command,cwd=runner.root,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
                runner.processes[key]=process;runner.cancellations[key]=cancellation
            began=last_progress=time.perf_counter();work=EngineWork(process.pid)
            while True:
                if starting and startup.is_file() and any(
                    row.get('event')=='native_interface_created' for row in session_rows(startup)
                ):
                    self.startup_slot.release();runner.begun=True
                    starting=False;last_progress=time.perf_counter()
                if pipe and not ended:
                    if self.feed(pipe,process,manifest,chunk,completed):last_progress=time.perf_counter()
                    if len(chunk)>=checked_space:
                        checked_space+=64;require_space(root,additional_bytes=64*bytes_per_match)
                while completed<len(chunk)and Path(str(chunk[completed]['path'])+'.worker_done').exists():
                    # The engine need not wait for its next match while this one is read.
                    if pipe and not ended:self.feed(pipe,process,manifest,chunk,completed+1)
                    task=chunk[completed];path=Path(task['path']);unreadable=None
                    try:rows=read_rows(path,mended=mended)
                    except ValueError as error:unreadable=error;rows=readable_rows(path)
                    try:
                        ack=read_marker(Path(str(path)+'.worker_done'))
                        if not(ack['released']and ack['exit_code']==0 and ack['index']==completed+1):raise ValueError('原生逐场释放标记无效')
                        found=receipt or self.start_receipt(startup,rows,ack)
                    except (ValueError,KeyError,TypeError,StopIteration)as error:raise BrokenSession(str(error)or repr(error))from error
                    if receipt is None:
                        receipt=found
                        save(folder/'startup_receipt.json',receipt)
                        receipt['_path']=folder/'startup_receipt.json';receipt['_sha256']=sha(receipt['_path'])
                    if unreadable is None:
                        with runner.lock:runner.faults.clear()
                        self.publish(('match',(task,rows,receipt,path,ack,self.submitted if pipe else began,time.perf_counter())))
                    else:
                        if stop:=runner.failed_try(task,'damaged_file',f'比赛记录无法读取：{unreadable}'):raise RuntimeError(stop)
                        if pipe:self.put_back(task)
                        else:damaged.append(task)
                    completed+=1;last_progress=time.perf_counter()
                    if completed%64==0 and completed<len(chunk):require_space(root,additional_bytes=min(len(chunk)-completed,64)*bytes_per_match)
                if process.poll()is not None:
                    if completed<len(chunk)and Path(str(chunk[completed]['path'])+'.worker_done').exists():continue
                    break
                now=time.perf_counter()
                idle=pipe is not None and completed==len(chunk)
                if idle:self.idle_since.setdefault(key,time.monotonic())
                else:self.idle_since.pop(key,None)
                if idle and not ended and (runner.stop.is_set()or self.over()or len(chunk)==self.limit or threading.get_ident()in self.leaving):
                    # The engine finds the end of its manifest and closes.
                    ended=True;last_progress=now;pipe.close()
                if idle:
                    with runner.lock:runner.active.pop(key,None)
                else:
                    current=chunk[min(completed,len(chunk)-1)]
                    with runner.lock:runner.active[key]={'variant':current['variant'],'seed':current['seed'],
                        'worker_completed':completed,'worker_total':len(chunk)}
                waiting=idle and not ended and pipe.connected
                if waiting:timed_out=False
                elif ended or not pipe and completed==len(chunk):timed_out=now-last_progress>runner.cleanup_timeout
                else:timed_out=work.stuck(runner.start_timeout if starting else runner.timeout,last_progress,now)
                if runner.stop.is_set()or timed_out:
                    if cancel_started is None:
                        cancellation.signal();cancel_started=now;closing=ended
                        if pipe:ended=True;pipe.close()
                        if timed_out and not runner.stop.is_set():hung=True;failure='原生宿主无进展，已请求取消并保留现场'
                    elif now-cancel_started>runner.cleanup_timeout:
                        process.kill();process.wait();forced=True
                        # A run that was stopped has not failed because an engine was slow to close.
                        if failure:failure='原生宿主清理超时，强制终止并保留现场'
                if waiting:self.rest()
                else:time.sleep(.02)
            output=process.communicate()[0].decode(errors='replace')
            final=session_rows(startup,mended)if startup.exists()else[]
            cleanup=next((r for r in final if r['event']=='steam_session_cleanup'),None)
            blocked=None if failure else activation_failure(process.returncode,final)
            if blocked:
                failure=blocked[1]+'已完成场次已保留，可继续未完成场次。'
                # Only a platform that had not answered yet can answer a second start.
                slow_start=blocked[0]=='pending'and(not chunk if pipe else completed==0)
            record={'returncode':process.returncode,'completed':completed,'expected':len(chunk),'failure':failure,
                    'stdout':output,'wall_seconds':time.perf_counter()-began,'manifest_sha256':sha(manifest),
                    'steam_session_cleanup':cleanup,'session_log':str(startup.relative_to(root))}
            if forced:record['forced_stop']=True
            if mended:record['repaired_lines']=len(mended)
            again=slow_start and may_retry and not runner.stop.is_set()
            if again:record['start_retried']=True
            # A fed engine that found its manifest at an end before the count in its first lines reports 184.
            finished=completed==len(chunk)and(not pipe or completed>0 or closing or ended and not failure)
            closed=finished and(process.returncode in[0,180]or ended or not pipe)
            stop=unfinished=None
            if not again and not closed and not runner.stop.is_set():
                unfinished=chunk[completed:]
                # Matches handed over ahead have no file yet; only the one it was playing can be at fault.
                playing=unfinished[0]if unfinished and Path(unfinished[0]['path']).exists()else None
                cause=blocked[1].rstrip('。')if blocked else ended_because(
                    process.returncode,final+(readable_rows(playing['path'])if playing else[]),hung)
                # Without a platform there is no use in another start, unless one of this run has worked.
                stop=failure if blocked and not runner.begun else self.fault(playing,cause)
                record['fault']={'cause':cause,'playing':playing and Path(playing['path']).name,'restarted':stop is None}
            save(folder/'lifetime.json',record)
            with runner.lock:runner.session_diagnostics.append(record)
            if again:return True
            if unfinished is not None and stop is None:
                if pipe:self.put_back(*unfinished)
                else:damaged.extend(unfinished)
                return'fault'
            if finished and(process.returncode in[0,180]or pipe and ended and process.returncode==184):
                if process.returncode==180 or not cleanup or not cleanup.get('ok'):
                    record['warning']='比赛已逐场完整释放；会话的 Steam 清理未确认，原始诊断已保留'
                    save(folder/'lifetime.json',record)
            elif closed:
                # Every match was finished and released; only the engine's own shutdown was slow.
                record['warning']='比赛已逐场完整释放；宿主关闭超时，原始诊断已保留'
                save(folder/'lifetime.json',record)
            elif stop:self.give_up(chunk,completed,stop,folder/'lifetime.json',root)
            # Otherwise the run was stopped; the unfinished log is not taken for a match.
        except BaseException as error:
            if pipe:pipe.close()
            if process is not None and process.poll()is None:
                cancellation.signal()
                try:process.wait(timeout=runner.cleanup_timeout)
                except subprocess.TimeoutExpired:process.kill();process.wait()
            save(folder/'failure.json',{'error':repr(error),'completed':completed,'expected':len(chunk),'entered_logs_and_seeds_retained':True})
            if not isinstance(error,BrokenSession):self.publish(('error',error));return
            if runner.stop.is_set():return
            if stop:=self.fault(chunk[completed],str(error)):self.give_up(chunk,completed,stop,folder/'failure.json',root);return
            if pipe:self.put_back(*chunk[completed:])
            else:damaged.extend(chunk[completed:])
            return'fault'
        finally:
            if starting:self.startup_slot.release()
            if pipe:pipe.close()
            self.idle_since.pop(key,None)
            with runner.lock:runner.processes.pop(key,None);runner.cancellations.pop(key,None);runner.active.pop(key,None)
            cancellation.close()
            if process is not None:
                if process.stdout:process.stdout.close()
                handle=getattr(process,'_handle',None)
                if handle is not None and hasattr(handle,'Close'):handle.Close()


    def start_receipt(self,startup,rows,ack):
        """What an engine said at its start, and with its first match."""
        header=read_rows(startup,live=True)
        compatibility=next(r for r in header if r['event']=='native_engine_compatibility')
        if not (compatibility.get('compatible')or compatibility.get('trial_allowed')):raise ValueError('原生关键接口检查失败')
        bootstrap=[r for r in rows if r['event']in['host_icu_data_initialized','native_engine_bootstrap_returned']]
        if len(bootstrap)!=2:raise ValueError('首场缺少真实初始化回执')
        return {'session_rows':header,'original_bootstrap_rows':bootstrap,'host_sha256':self.runner.host_sha256,
                'dll_sha256':next(r['sha256']for r in header if r['event']=='native_image_fingerprint'),
                'compatibility':compatibility,'worker_pid':ack['pid']}

    def give_up(self,chunk,completed,reason,receipt,root):
        """End the run, naming the match that could not be played."""
        current=chunk[min(completed,len(chunk)-1)]if chunk else self.next_match()
        if current:self.publish(('failure',{'variant':current['variant'],'seed':current['seed'],'failed':True,
            'failure_phase':'native_session','errors':[reason],'attempts':1,'log':Path(current['path']).name,
            'session_receipt':str(receipt.relative_to(root))}))
        self.publish(('error',RuntimeError(reason)))


class DesktopWarmRunner(BatchRunner):
    jobs_per_session=64
    _capabilities_cache={}
    postprocess_workers=2
    # Activation is mostly waiting on the DLL; four at once were measured to
    # activate reliably and cut the ramp-up of a 32-worker batch to about 14 s.
    startup_workers=4
    # On a busy computer the engine can give up activating before it has started any match.
    # Nothing has been played then, so the same matches are simply started again: up to this
    # many starts per session, waiting 2, 4, 8... seconds in between. The other sessions go on.
    start_attempts=6
    start_backoff=2.
    # Limits that only an engine at fault reaches: for the answer to what it can do, and for reading the
    # game library and activating, which takes longer than any match may while others read it too.
    answer_timeout=CHECK_LIMIT//2
    start_timeout=CHECK_LIMIT
    # A match that an engine broke off, or whose file cannot be read or verified, is played again: this
    # many tries with its seed, then as many with another one, which is the same for every run.
    match_tries=3
    # The run ends when one worker's engines ended by themselves this many times in a row, waiting
    # 2, 4, 8... seconds in between, and no match of the run was finished meanwhile.
    fault_limit=5

    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.session_diagnostics=[]
        self.start_retries=0
        self.replays={};self.troubles=[];self.set_aside=0
        self.engine_restarts=0;self.faults={};self.begun=False
        self._abort=False
        self.holding=False;self._engines=self._lists=None
        self.host_sha256=sha(self.host)
        if self.host_sha256 not in self._capabilities_cache:
            result=self.ask_host()
            try:value=json.loads(result.stdout)if result.returncode==0 else {}
            except (ValueError,UnicodeError):value={}
            self._capabilities_cache[self.host_sha256]=value
        self.capabilities=self._capabilities_cache[self.host_sha256]
        maximum=self.capabilities.get('max_jobs')
        valid_limit=type(maximum)is int and 1<=maximum<=1000000
        self.counted_sessions=(valid_limit and self.capabilities.get('protocol')==2 and
            self.capabilities.get('execution_context_reset')is True and
            self.capabilities.get('per_match_resource_release')is True)
        # These hosts are known to read their manifest while they play; the one before them may not.
        self.feeds=(os.name=='nt'and self.counted_sessions and
            self.capabilities.get('event_telemetry_version')==fm27_event_telemetry.VERSION)

    def ask_host(self):
        """What the host can do. On a busy computer even this answer can take long: it is asked for twice."""
        answer=None
        for _ in range(2):
            try:answer=subprocess.run([str(self.host),'--worker-capabilities'],
                capture_output=True,timeout=self.answer_timeout,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            except subprocess.TimeoutExpired:continue
            if not crashed(answer.returncode):return answer
        if answer:raise RuntimeError(f'{ended_because(answer.returncode,[],False)}。已完成的比赛已保留，可继续此实验')
        raise RuntimeError(f'引擎两次都没有在 {self.answer_timeout//60} 分钟内回应。已完成的比赛已保留，可继续此实验')

    def failed_try(self,task,phase,cause):
        """Note that a match failed. None if it is to be played again, else why the run ends."""
        name=original_name(Path(task['path']))
        with self.lock:
            tries=self.replays[name]=self.replays.get(name,0)+1
            self.troubles.append({'variant':task['variant'],'seed':task['seed'],'failed':True,'failure_phase':phase,
                                  'errors':[cause],'attempts':tries,'log':Path(task['path']).name})
            if tries>=2*self.match_tries:
                return f"种子 {task['seed']} 的比赛试了 {tries} 次都未能完成，换用其他种子也是如此。原因：{cause}。已完成的比赛已保留，可继续此实验"
            if tries==self.match_tries:task['played_seed']=replacement_seed(task['seed']);self.set_aside+=1

    def resize(self,workers):
        """Another number of workers. Engines too many finish the matches they hold and close; missing ones start."""
        self.workers=workers
        if engines:=self._engines:engines.staff()

    def wanted(self):
        engines=self._engines or self._lists
        return engines.demand()if engines else 0

    def take_back(self):
        """Called from on_progress: the run ends with the matches the engines hold now, and they stay for the next one.
        False while the run has not begun to hand out its matches."""
        engines=self._engines
        if not engines or engines.left<=0:return False
        engines.left-=engines.take_back();return True

    def session_size(self, lanes, execution):
        if self.counted_sessions:return min(max(map(len,lanes)),self.capabilities['max_jobs'])
        return 1 if execution else self.jobs_per_session

    def postprocess(self,task,rows,receipt,path,ack,submitted,queued):
        began=time.perf_counter()
        checked=inspect_log(path,rows=merged_rows(receipt,rows))
        for event in ['native_scenario_readback_verified','native_player_tactic_bindings_verified','native_opposition_effective_verified','native_event_observer_stopped','original_match_release_completed']:
            if not any(r['event']==event for r in rows):raise ValueError('缺少原生校验：'+event)
        if 'native_generation'in task['scenario']:
            generated=[r for r in rows if r.get('event')=='source_generation_readback']
            if len(generated)!=2 or not all(r.get('staff_player_identity_and_attributes_verified')and r.get('native_adaptation_verified')for r in generated):raise ValueError('电脑生成战术或源身份未通过回读')
            if not any(r.get('event')=='native_fresh_duel_competition_context'and r.get('carrier_competition_discarded')for r in rows):raise ValueError('新对战赛事上下文未通过核实')
            if task.get('event_details',True)and not any(r.get('event')=='native_player_statistics_identity_verified'and r.get('verified')for r in rows):raise ValueError('球员统计未通过原生身份核对')
        if self.counted_sessions and not any(r.get('event')=='native_execution_context_cleared'and r.get('team_bindings_cleared')for r in rows):raise ValueError('逐场执行力上下文未清除')
        released=next(r for r in rows if r['event']=='original_match_release_completed')
        if not released['tls_context_cleared']:raise ValueError('上一场原生线程上下文未清除')
        execution = execution_receipts(rows, task['scenario'])
        importance = match_importance_receipt(rows, task['scenario'])
        states = fm27_player_state.collect(rows, task['scenario'])
        statistics=next((r for r in rows if r['event']=='native_match_statistics'),None)
        if not statistics or len(statistics['teams'])!=2:raise ValueError('缺少原生球队统计')
        for team in statistics['teams']:
            if not(0<=team['completed_passes']<=team['passes']and 0<=team['shots_on_target']<=team['shots']and math.isfinite(team['xg'])and team['xg']>=0):raise ValueError('原生球队统计范围异常')
        score=checked['result']['score']
        if len(score)!=2 or any(type(value)is not int or value<0 for value in score):raise ValueError('原生终场比分无效')
        if checked['score_changes']and checked['score_changes'][-1]['score']!=score:raise ValueError('原生比分变化与终场比分不一致')
        event_details=task.get('event_details',True)
        disabled=any(r.get('event')=='native_event_details_disabled'for r in rows)
        if not event_details:
            if not disabled:raise ValueError('快速模式缺少原生事件采集关闭回执')
            if any(r.get('event')in ['native_goal_event','native_card_event','native_player_match_totals','native_final_incident_registry']for r in rows):raise ValueError('快速模式意外产生球员事件明细')
            events={'collected':False,'disabled':True,'source':'disabled_by_user','goals':[],'cards':[],
                    'reason':'快速模式仅保留原生终场比分和球队统计，未采集或校验球员事件明细'}
        else:
            if disabled:raise ValueError('完整模式的原生事件采集被意外关闭')
            events=fm27_match_events.collect(rows,task['scenario'],task['position_names'])
            if not events.get('collected')or not events.get('scorers_verified_against_native_totals')or not events.get('cards_verified_against_native_totals'):
                detail=json.dumps(events.get('integrity',{'collected':events.get('collected')}),ensure_ascii=False,separators=(',',':'))
                raise ValueError('进球或红黄牌未通过原生计数核对；诊断：'+detail)
            if [sum(g['side']==side for g in events['goals'])for side in range(2)]!=score:
                raise ValueError('进球事件与原生比分不一致')
        telemetry={}
        if task.get('event_telemetry',False):
            if receipt['dll_sha256'] not in fm27_event_telemetry.SUPPORTED_DLLS:
                raise ValueError('此游戏构建未验证逐事件导出')
            match_id=f"{path.parent.name}/{task['key']}"
            telemetry['event_telemetry']=fm27_event_telemetry.write_match(rows,path,match_id,task['position_names'])
        timings=next(r for r in rows if r['event']=='native_timings')
        # Its place in the plan keeps its seed, also when a match with another one had to take it.
        return {'variant':task['variant'],'seed':task['seed'],**({'played_seed':task['played_seed']}if'played_seed'in task else{}),'result':checked['result'],'episode':None,
                **({'experimental_execution':execution} if execution is not None else {}),
                **({'match_importance':importance} if importance is not None else {}),
                **({'player_states':states} if states is not None else {}),
                'generated_plans':[r for r in rows if r.get('event')=='source_generation_readback'],
                'statistics':statistics,'events':events,'score_changes':checked['score_changes'],'log':path.name,**telemetry,
                'verified':True,'attempts':1,'retry_errors':[],'timings':timings,
                'elapsed_seconds':round(time.perf_counter()-submitted,3),
                'elapsed_scope':'session_submission_through_postprocess_including_queue',
                'postprocess_seconds':time.perf_counter()-began,'postprocess_queue_seconds':began-queued,
                'native_elapsed_seconds':timings['total_ms']/1000,'native_elapsed_scope':'job_pipeline_excludes_session_DLL_load_and_activation','engine_compatibility':receipt['compatibility'],
                'engine_dll_sha256':receipt['dll_sha256'],'collector_sha256':self.host_sha256,
                'runtime_mode':'reused_execution_worker' if execution is not None and self.counted_sessions else 'isolated_execution_experiment' if execution is not None else 'reused_native_worker','event_details':event_details,
                'validation_scope':'native_match_score_team_statistics_and_player_events'if event_details else'native_match_score_and_team_statistics',
                'worker_pid':ack['pid'],'worker_job_index':ack['index'],
                'startup_receipt':str(receipt['_path'].relative_to(path.parent)),
                'startup_receipt_sha256':receipt['_sha256']}

    def adopt_finished(self,tasks,on_result,on_progress):
        """Accept matches an interrupted app simulated but never recorded.

        Each log is tied by its session manifest to the exact input, config and
        seed, and passes the same validation as a live match. Anything that does
        not qualify is returned and simulated again.
        """
        finished={}
        for task in tasks:
            path=Path(task['path'])
            if match_files.exists(path.parent,path.name+'.worker_done')and match_files.exists(path.parent,path.name):finished[str(path.resolve())]=task
        if not finished:return tasks
        for task in finished.values():prepare(task)
        adopted=set()
        root=Path(tasks[0]['path']).parent
        for manifest in match_files.manifests(root):
            startup=(root/manifest).with_name('startup_receipt.json')
            try:
                fields=match_files.read_text(root,manifest).splitlines()
                if fields[0]!='FM27DW2'or not startup.is_file():continue
                receipt=json.loads(startup.read_text(encoding='utf8'))
                if receipt['host_sha256']!=self.host_sha256 or receipt['dll_sha256']!=os.environ.get('FM27_EXPECTED_DLL_SHA256',receipt['dll_sha256']):continue
                receipt['_path']=startup;receipt['_sha256']=sha(startup)
            except (OSError,ValueError,KeyError,IndexError):continue
            for index in range((len(fields)-2)//5):
                fixture,config,output,seed,_=fields[2+index*5:7+index*5]
                task=finished.get(output)
                if task is None or output in adopted:continue
                if self.stop.is_set():return [t for t in tasks if str(Path(t['path']).resolve())not in adopted]
                if seed!=str(task['seed'])or config!=str(Path(task['config']).resolve()):continue
                if fixture!=str(Path(task.get('fixture')or self.root/'fm27_native/fixtures/match.pkm').resolve())and not self.same_fixture(fixture,task):continue
                path=Path(output);now=time.perf_counter()
                try:
                    marker=Path(output+'.worker_done')
                    ack=read_marker(marker)if marker.is_file()else json.loads(match_files.read_text(root,marker.name))
                    if not(ack['released']and ack['exit_code']==0 and ack['index']==index+1 and ack['pid']==receipt['worker_pid']):continue
                    run=self.postprocess(task,parse_rows(match_files.read_text(root,path.name)),receipt,path,ack,now,now)
                except (OSError,ValueError,KeyError,StopIteration,TypeError):continue
                run.update(elapsed_scope='recovered_from_disk',recovered_from_disk=True)
                on_result(run);adopted.add(output);on_progress([])
        return [task for task in tasks if str(Path(task['path']).resolve())not in adopted]

    def same_fixture(self,recorded,task):
        # A new app release unpacks the same bundled fixture to another folder.
        current=Path(task.get('fixture')or self.root/'fm27_native/fixtures/match.pkm')
        try:return sha(recorded)==sha(current)
        except OSError:return False

    def run(self,tasks,on_result,on_progress=lambda active:None):
        tasks=list(tasks)
        if not tasks:return
        if any(type(t.get('event_details',True))is not bool for t in tasks):raise ValueError('事件明细开关必须为布尔值')
        if len({t.get('event_details',True)for t in tasks})!=1:raise ValueError('同一批次不能混合快速与完整模式')
        if any(type(t.get('event_telemetry',False))is not bool for t in tasks):raise ValueError('逐事件导出开关必须为布尔值')
        telemetry={t.get('event_telemetry',False) for t in tasks}
        if len(telemetry)!=1:raise ValueError('同一批次必须使用统一的逐事件导出模式')
        has_telemetry=telemetry.pop()
        if has_telemetry and (self.capabilities.get('event_telemetry_version')!=fm27_event_telemetry.VERSION or not tasks[0].get('event_details',True)):
            raise ValueError('逐事件导出需要支持该功能的原生宿主及完整比赛模式')
        own_child_processes()
        if any(t.get('episode')for t in tasks):raise ValueError('定位球片段须使用独立片段入口')
        tasks=self.adopt_finished(tasks,on_result,on_progress)
        if not tasks or self.stop.is_set():return
        details=tasks[0].get('event_details',True);single=any('save_player_state'in task.get('scenario',())for task in tasks)
        if self.feeds:
            limit=1 if single else self.capabilities['max_jobs'];engines=self._engines
            if engines and(engines.details,engines.telemetry,engines.limit)!=(details,has_telemetry,limit):self.close_engines()
            if self._engines is None:self._engines=EngineSessions(self,details,has_telemetry,limit)
            engines=self._engines;engines.left=len(tasks)
            def delivered(run):engines.left-=1;on_result(run)
            try:
                engines.add(tasks)
                error=self._collect(engines,lambda:engines.busy()if self.stop.is_set()else engines.left>0 and engines.revive(),
                                    delivered,on_progress,engines.put_back)
            except BaseException:
                self._abort=True;self.cancel();self.close_engines()
                raise
            if error is not None or self.stop.is_set()or not self.holding:self.close_engines()
            if error is not None:raise error
            if engines.left>0 and not self.stop.is_set():raise RuntimeError('原生会话异常；已完成场次和失败现场均保留')
            return
        again=[];names={id(task):task['path']for task in tasks}
        def later(task):task['path']=names[id(task)];again.append(task)
        while tasks:
            self._run_lists(tasks,details,has_telemetry,single,on_result,on_progress,later)
            tasks=[]if self.stop.is_set()else again[:];again.clear()

    def _run_lists(self,tasks,details,has_telemetry,single,on_result,on_progress,again):
        """Hosts that get fixed lists of matches."""
        lanes=[tasks[i::self.workers]for i in range(min(self.workers,len(tasks)))]
        # New hosts reset per-match execution state; old hosts retain isolation.
        session_size=(1 if single else
                      self.session_size(lanes,any('experimental_execution'in task['scenario']for task in tasks)))
        if self.slots and self.slots.share.several:session_size=min(session_size,self.jobs_per_session)
        chunks=[lane[offset:offset+session_size]for offset in range(0,max(map(len,lanes)),session_size)for lane in lanes if lane[offset:offset+session_size]]
        engines=self._lists=EngineSessions(self,details,has_telemetry);engines.unplayed=len(chunks)
        with ThreadPoolExecutor(max_workers=self.workers,thread_name_prefix='fm27-desktop-session')as native:
            sessions=[native.submit(engines.session,chunk)for chunk in chunks]
            try:
                error=self._collect(engines,lambda:any(not future.done()for future in sessions),on_result,on_progress,again)
                for future in sessions:
                    try:future.result()
                    except BaseException as caught:
                        if error is None:error=caught
            except BaseException:
                self._abort=True;self.cancel()
                for future in sessions:future.cancel()
                raise
        if error is not None:raise error

    def _collect(self,engines,busy,on_result,on_progress,again):
        """Check finished matches and hand them on until none is left. Returns the first error.

        ``again`` takes a match that failed its checks and is to be played once more."""
        error=None;messages=engines.messages;pending={}
        with ThreadPoolExecutor(max_workers=self.postprocess_workers,thread_name_prefix='fm27-desktop-post')as post:
            while busy()or pending or not messages.empty():
                try:
                    if len(pending)<6:
                        kind,value=messages.get(timeout=.02)
                        if kind=='match':pending[post.submit(self.postprocess,*value)]=value[0]
                        elif kind=='failure':on_result(value)
                        elif kind=='error':
                            if error is None:error=value
                            self.cancel()
                except queue.Empty:pass
                for future in list(pending):
                    if not future.done():continue
                    task=pending.pop(future);log=Path(task['path']).name;caught=future.exception()
                    if caught:
                        cause=str(caught)if isinstance(caught,ValueError)else repr(caught)
                        if self.stop.is_set():continue  # a resumed run plays it again
                        stop=self.failed_try(task,'postprocessing',f'比赛记录未通过核对：{cause}')
                        if stop is None:again(task);continue
                        caught=RuntimeError(stop)
                    else:
                        try:on_result(future.result());continue
                        except BaseException as refused:caught=refused
                    if error is None:error=caught
                    self.cancel()
                    on_result({'variant':task['variant'],'seed':task['seed'],'failed':True,'failure_phase':'postprocessing',
                               'errors':[str(caught)if isinstance(caught,RuntimeError)else repr(caught)],'attempts':1,'log':log})
                with self.lock:active=list(self.active.values())
                on_progress(active)
        return error

    @contextmanager
    def hold_engines(self):
        """Keep the engines running between the runs made inside this block; none is left after it."""
        self.holding=True
        try:yield
        finally:self.holding=False;self.close_engines()

    def close_engines(self):
        engines,self._engines=self._engines,None
        if engines:engines.close()
