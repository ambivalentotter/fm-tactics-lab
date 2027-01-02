"""Continue an interrupted experiment and recover from engine crashes."""
import hashlib
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import desktop_match_files as match_files
import match_packs
from desktop_warm_batch import inspect_saved_run

REPLAYED_FIRST = 24  # tactics whose match is replayed before play goes on; the others are replayed beside it
MAX_ENGINE_CRASHES = 20  # per run; the same match crashing twice also stops it


def validate_saved_run(job,known,planned,run):
    """Full validation of one finished match against the tactic it was planned with."""
    expected=planned.scenario(run['variant']) if planned else known[run['variant']]
    if job.get('_pool_variants'):expected=job['_pool_variants'][run['variant']][job['_pool_draws'][str(run['seed'])]]
    if inspect_saved_run(job['_dir'],run,expected)['result']!=run['result']:
        raise ValueError(f"已完成比赛结果校验失败：{run['variant']} · 种子 {run['seed']}")


def check_finished_runs(job,known,planned,progress):
    """Hash every saved log; replay the full validation once per tactic, or once per simulated season,
    for the first REPLAYED_FIRST of them. In a search nearly every match has a tactic of its own.

    Each log passed full validation when it was recorded, so an unchanged hash
    lets the experiment continue. Returns False if the user cancels, otherwise
    the matches still owed a full validation, as (index in the job's runs, run):
    BackgroundCheck works through them while play goes on. Matches before
    job['validated_runs'] had theirs on an earlier resume, so each match is
    checked in full at least once after the run that recorded it.
    """
    directory=job['_dir'];runs=list(job['runs']);first=set();receipts={}
    for run in runs:
        if run.get('startup_receipt'):receipts.setdefault((run['startup_receipt'],run['startup_receipt_sha256']),run)
    for name,digest in receipts:
        if hashlib.sha256((directory/name).read_bytes()).hexdigest()!=digest:
            raise ValueError('复用宿主启动回执已改变，无法接续此实验')
    for wait in (.2,.5,1,0):
        places,damaged=match_files.packed_in(directory)
        if not damaged:break
        time.sleep(wait)  # another program may hold a pack for a moment
    lost=[]
    def pack_of(name):return places[name].pack if name in places else None
    def check(run,replay,contents=None):
        name=run['log'];content=contents.get(name)if contents is not None else match_files.read(directory,name)
        if hashlib.sha256(content).hexdigest()!=run['log_sha256']:
            raise ValueError(f"已完成比赛日志已改变：{run['variant']} · 种子 {run['seed']}")
        if replay:validate_saved_run(job,known,planned,run)
    def check_pack(items):
        # A pack is read once for all its matches. One that is damaged costs only its own.
        pack=items[0][2]
        try:contents=match_files.contents(pack)if pack else None
        except match_packs.PackDamaged:contents=match_packs.salvage(pack)
        for run,replay,_ in items:
            if contents is not None and run['log']not in contents:lost.append(run)
            else:check(run,replay,contents)
    work=[];later=[];validated=job.get('validated_runs',0)
    for position,run in enumerate(runs):
        index=None
        if job.get('_pool_variants'):
            index=job['_pool_draws'][str(run['seed'])]
            if run.get('tactic_pool_entry',{}).get('index')!=index:
                raise ValueError('已完成比赛的客队战术与原安排不符')
        group=getattr(planned,'group',str)(run['variant'])
        key=(group,index);new=key not in first;now=new and len(first)<REPLAYED_FIRST;work.append((run,now,pack_of(run['log'])))
        if not now and (new or position>=validated):later.append((position,run))
        first.add(key)
    # A log that is still loose counts before its copy in a pack.
    with os.scandir(directory)as entries:loose={entry.name for entry in entries}
    groups={};single=[]
    for run,replay,pack in work:
        if run['log']in loose or pack is None and not damaged:single.append([(run,replay,None)])
        elif pack is None:lost.append(run)
        else:groups.setdefault(pack,[]).append((run,replay,pack))
    with ThreadPoolExecutor(8) as pool:
        done=0;said=0.;progress(0,len(work))
        for parts,size in ((single,200),(list(groups.values()),4)):
            for start in range(0,len(parts),size):
                if job.get('_cancel'):return False
                group=parts[start:start+size]
                for items,_ in zip(group,pool.map(check_pack,group)):
                    done+=len(items)
                    if time.monotonic()-said>.2:said=time.monotonic();progress(done,len(work))
    if lost:
        names='、'.join(f"{run['variant']} · 种子 {run['seed']}"for run in lost[:5])+('…'if len(lost)>5 else'')
        raise ValueError(f'{len(lost)}场已完成比赛的日志已损坏，无法核对：{names}。已保存的结果保持不变，仍可查看；此实验不能继续。')
    return later


class BackgroundCheck:
    """Full validation of the remaining finished matches while the experiment plays on.

    One thread that rests three times as long as it works, so play keeps its speed. job['resume_check'] shows its progress; job['validated_runs']
    records how far it got, so the next resume does not repeat it. A failed check
    stops the experiment through ``stop_run``. finish() must be called before the
    experiment is declared complete: it lets the check run at full speed to its end.
    """
    def __init__(self,job,known,planned,later,lock,stop_run):
        self.job,self.known,self.planned,self.later,self.lock,self.stop_run=job,known,planned,later,lock,stop_run
        self.error=None;self.done=0;self.cancelled=False;self.hurry=threading.Event();self.count=len(job['runs'])
        self.thread=threading.Thread(target=self.run,name='fm27-resume-check',daemon=True)
        with lock:job['resume_check']={'done':0,'total':len(later)}

    def start(self):
        self.thread.start();return self

    def run(self):
        for _,run in self.later:
            if self.cancelled or self.job.get('_cancel'):return
            began=time.perf_counter()
            try:validate_saved_run(self.job,self.known,self.planned,run)
            except Exception as error:
                self.error=str(error) if isinstance(error,ValueError) else f"已完成比赛结果校验失败：{run['variant']} · 种子 {run['seed']}（{error!r}）"
                self.stop_run()
                return
            self.done+=1
            with self.lock:self.job['resume_check']['done']=self.done
            if not self.hurry.is_set():self.hurry.wait(min(1.,3*(time.perf_counter()-began)))
        with self.lock:self.job['validated_runs']=self.count

    def finish(self,cancelled):
        """Wait for the check. Returns its error, or None. A cancelled run keeps what was checked."""
        if cancelled:self.cancelled=True
        self.hurry.set()
        if self.thread.is_alive():self.thread.join()
        with self.lock:
            self.job.pop('resume_check',None)
            if self.error is None:
                complete=self.done==len(self.later)
                # Everything before the first unchecked match is validated; when none is left, so is
                # every match that was finished at the resume. Matches played since are owed next time.
                self.job['validated_runs']=self.count if complete else max(self.job.get('validated_runs',0),self.later[self.done][0])
        return self.error


def restart_after_crash(job,crashes):
    """Whether to restart after an engine crash. The same seed is replayed, so results stay unbiased."""
    failures=job['failures']
    if job.get('_cancel') or not failures or any(f.get('failure_phase')!='native_session' or not f['errors'][0].startswith('原生会话退出') for f in failures):return False
    for failure in failures:
        key=(failure['variant'],failure['seed']);crashes[key]=crashes.get(key,0)+1
    if max(crashes.values())>1 or sum(crashes.values())>MAX_ENGINE_CRASHES:return False
    job.setdefault('failure_history',[]).extend(failures);job['failures']=[]
    return True
