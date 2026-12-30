"""Keyboard UI. All terminal output is clipped by display columns."""
import curses as c
import unicodedata as ud
import subprocess
from . import system


def fit(text,n):
    out=''
    n=max(0,n)
    for ch in str(text):
        if ud.category(ch).startswith('C'):
            ch=' '
        w=0 if ud.combining(ch) else 2 if ud.east_asian_width(ch) in 'FW' else 1
        if w>n:
            break
        out+=ch
        n-=w
    return out+' '*n


class Screen:
    def __init__(self,win,m):
        self.win,self.m=win,m
        self.page=self.index=0
        self.filter=self.note=''
        self.pending=None
        self.log=None
        self.refresh()

    def refresh(self):
        self.m.reload()
        if self.page in (0, 1):
            self.m.discover()
        if self.page == 0:
            self.checks=system.check(self.m)
        elif self.page == 2:
            self.faults={key:system.audit.inspect(key) for key in system.policy.P2}
            self.states=system.status(self.faults)

    def rows(self):
        if self.log is not None:
            return self.log
        if self.page==0:
            return self.checks
        if self.page==1:
            return sorted((k for k,v in self.m.entries.items()
                           if self.filter.casefold() in (k+' '+v['name']+' '+v['family']+' '+self.m.label(k)).casefold()),
                          key=lambda k:(k not in self.m.data['pending'],k not in self.m.data['owned'],k.lower()))
        if self.page==2:
            return list(system.TASKS)
        return list(reversed(self.m.data['events']))

    def draw(self):
        h,w=self.win.getmaxyx()
        self.win.erase()
        def text(y,x,value,width=None,color=0,bold=False):
            if not 0<=y<h or x>=w-1:return
            width=min(w-x-1,width if width is not None else w)
            attr=(c.color_pair(color) if c.has_colors() else c.A_REVERSE if color==2 else 0)
            try:self.win.addstr(y,x,fit(value,width),attr|(c.A_BOLD if bold else 0))
            except c.error:pass
        if h<15 or w<59:
            text(0,0,'请将终端调整至 60 × 15 以上，Q 退出')
            self.win.refresh()
            return None
        text(0,1,'  COSMIC    /    Desktop Appearance Manager',w-2,2,True)
        tabs=['1  总览','2  应用','3  维护','4  记录']
        for i,t in enumerate(tabs):
            text(2,3+i*13,t,11,1 if self.page==i else 0,self.page==i)
        rows=self.rows()
        self.index=max(0,min(self.index,len(rows)-1))
        selected=rows[self.index] if rows else None
        total=len(rows)
        desc=''
        hints='↑↓ 选择    Tab 切换    R 刷新    S 扫描    B 备份    Q 退出'
        if self.log is not None:
            heading='应用详情' if self.page==1 else '服务日志'
            hints='↑↓ 滚动    PgUp / PgDn 翻页    Esc 返回'
        elif self.page==0:
            heading=f"配置检查   {sum(v==t for _,v,t in rows)}/{total} 匹配     应用 {len(self.m.entries)}    待确认 {len(self.m.data['pending'])}"
            desc='主题、字体、触摸板与快捷键      维护页可查看任务日志'
        elif self.page==1:
            heading='应用名称  /  框架  /  状态'+('    搜索 '+self.filter if self.filter else '')
            hints='Enter 详情   / 搜索   A 适配   W Wayland   X X11   U 撤销   I 忽略/恢复'
            if selected:
                a=self.m.entries[selected]
                desc=selected+'  ·  '+(a['reason'] or self.m.data['owned'].get(selected,{}).get('mode','保留默认后端'))
        elif self.page==2:
            heading='维护任务   '+str(sum(v=='已启用' for v in self.states.values()))+' 个已启用'
            desc=system.TASKS[selected][2]
            hints='Enter 检查    L 日志    T 暂停 / 启用    R 刷新    Q 退出'
            if selected in system.policy.P2:
                hints='Enter 巡检   F 确认修复   L 日志   T 暂停 / 启用   Q 退出'
                faults=self.faults[selected]
                if faults:desc='待确认 · '+'、'.join(faults)
        else:
            heading='最近变更   ·   自动扫描与应用规则'
            desc='维护脚本的输出可在「维护」页面按 L 查看'
        text(4,3,heading,w-18,1,True)
        text(4,w-14,f'{self.index+1 if total else 0:>4} / {total}',12,1)
        count=h-10
        start=max(0,min(self.index-count//2,total-count))
        if not rows:text(6,4,'没有符合条件的记录')
        for i,row in enumerate(rows[start:start+count],start):
            if self.log is not None or self.page==3:
                line=str(row)
            elif self.page==0:
                k,v,t=row
                line=fit(k,17)+fit(v,23)+('✓  一致' if v==t else '目标  '+t)
            elif self.page==1:
                item=self.m.entries[row]
                line=fit(item['name'],w-38)+fit(item['family'],15)+self.m.label(row)
            else:
                name,unit,_=system.TASKS[row]
                line=fit(name,24)+fit(self.states[row],14)+unit
            text(5+i-start,2,(' › ' if i==self.index else '   ')+line,w-4,2 if i==self.index else 0)
        text(h-4,3,desc,w-6,1)
        text(h-3,3,self.pending[0]+'  [Y 确认 / 其他键取消]' if self.pending else self.note,w-5,3)
        text(h-2,3,hints,w-5,0)
        text(h-1,3,'1–4 切换页面  ·  ↑↓ 选择  ·  Esc 返回  ·  Q 退出',w-5,1)
        self.win.refresh()
        return selected

    def search(self):
        self.filter=''
        self.index=0
        while True:
            self.note='输入应用名或 ID，然后回车    '+self.filter+'▏'
            self.draw()
            k=self.win.get_wch()
            if k in ('\n','\r',c.KEY_ENTER):break
            if k=='\x1b':
                self.filter=''
                break
            if k in ('\x7f','\b',c.KEY_BACKSPACE):self.filter=self.filter[:-1]
            elif isinstance(k,str) and k.isprintable():self.filter+=k
        self.note=''

    def key(self,k,row):
        self.note=''
        if self.pending:
            _,fn=self.pending
            self.pending=None
            if k=='y':
                self.note=fn() or '已更新，下次启动应用生效'
                self.refresh()
            return
        if k in (c.KEY_UP,'k',c.KEY_DOWN,'j',c.KEY_NPAGE,c.KEY_PPAGE,c.KEY_HOME,c.KEY_END):
            step=max(1,self.win.getmaxyx()[0]-10)
            self.index+={c.KEY_UP:-1,'k':-1,c.KEY_DOWN:1,'j':1,c.KEY_PPAGE:-step,c.KEY_NPAGE:step,c.KEY_HOME:-self.index,c.KEY_END:len(self.rows())}[k]
        elif self.log is not None:
            if k in ('q','\x1b'):
                self.log=None
                self.index=self.return_index
        elif k=='q':return True
        elif k in ('1','2','3','4','\t',c.KEY_RIGHT,c.KEY_LEFT,'\x1b'):
            self.page=(int(k)-1 if k in ('1','2','3','4') else 0 if k=='\x1b' else (self.page+(-1 if k==c.KEY_LEFT else 1))%4)
            self.index=0
            self.refresh()
        elif k=='r':self.refresh()
        elif k=='s':
            self.note=self.m.scan()
            self.refresh()
        elif k=='b':
            self.note='备份  '+system.backup(self.m)
        elif self.page==1 and k=='/':self.search()
        elif self.page==1 and row and k in ('\r','\n',c.KEY_ENTER):
            self.return_index=self.index
            self.log=self.m.describe(row)
            self.index=0
        elif row and self.page==1 and k in ('a','w','x','u','i'):
            mode={'a':'auto','x':'x11','w':'wayland','u':'undo','i':'resume' if row in self.m.data['skip'] else 'ignore'}[k]
            if mode in ('auto','wayland','x11'):
                self.m.render(row,mode)
            if mode=='undo' and row not in self.m.data['owned']:
                raise ValueError('此应用未由管理器适配')
            self.pending=(row+'  '+mode,lambda:self.m.change(row,mode))
        elif self.page==2 and row:
            if k=='f' and row in system.policy.P2:
                if system.audit.inspect(row):
                    self.pending=(system.audit.confirm_text(row),lambda:system.audit.repair(row))
                else:self.note='巡检正常，无需修复'
            elif k=='l':
                self.return_index=self.index
                self.log=system.control('logs',row).splitlines()
                self.index=len(self.log)-1
            elif k in ('\n','\r',c.KEY_ENTER,'t'):
                op='run' if k!='t' else 'disable' if self.states[row] in ('已启用','异常待确认') else 'enable'
                self.pending=(system.TASKS[row][0]+'  '+{'run':'检查','enable':'启用','disable':'暂停'}[op],lambda:system.control(op,row))

    def loop(self):
        try:c.curs_set(0)
        except c.error:pass
        c.set_escdelay(40)
        if c.has_colors():
            c.use_default_colors()
            c.init_pair(1,c.COLOR_CYAN,-1)
            c.init_pair(2,c.COLOR_BLACK,c.COLOR_CYAN)
            c.init_pair(3,c.COLOR_YELLOW,-1)
        while True:
            row=self.draw()
            k=self.win.get_wch()
            try:
                if self.key(k.lower() if isinstance(k,str) else k,row):break
            except (ValueError,KeyError,OSError,subprocess.SubprocessError) as e:self.note=str(e)


def open_ui(manager):
    c.wrapper(lambda win:Screen(win,manager).loop())
