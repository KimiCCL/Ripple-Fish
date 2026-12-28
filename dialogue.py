"""Local Chinese -> spoken English. History lives only in the active voice session."""
from collections import deque
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import time

SHA = 'bae6e591103654ff43ef0de7d1492f6e6df1f955505f6bb2cc52e86fc399a942'
HAN = re.compile('[㐀-鿿]')
NUMBER = re.compile(r'\d+(?:\.\d+)?')
NEG = re.compile(r"\b(no|not|never|nothing|without|neither|nobody|avoid|hold off|stop|won't|can't|cannot|skip|exclude\w*)\b|n't\b",re.I)


def clean(text):
    text = re.sub(r'(?<=[㐀-鿿])\s+(?=[㐀-鿿])', '', text.strip())
    # Retain meaningful hesitation, emphasis, and stand-alone acknowledgements.
    text = re.sub(r'^[呃额嗯啊]+[，, ]*(?=[我你他她咱这那今明后昨])', '', text)
    text = re.sub(r'^(我想|我是说|我们|我觉得|能不能)[，, ]*\1',r'\1',text)
    text = re.sub(r'^我刚(?:才)?说错了[，,]?是','抱歉我说错了，是',text)
    text = re.sub(r'^我不是不想([^，。！？]{1,12})[，,]?就是',r'我其实想\1，只是',text)
    # 只想眯 and 指小米 sound similar. Don't change references to the brand.
    if re.search(r'睡|午休|犯困|补觉|打盹',text):
        text=re.sub(r'(?:指小米|只小米|只想米|只想抿)(?=一?会儿?)','只想眯',text)
    return re.sub('冰美式(?!咖啡)','冰美式咖啡',text)


def valid(text, answer, terms):
    if not answer or not re.search('[a-zA-Z]',answer) or HAN.search(answer):return False
    if re.search(r'<[|｜]|\uFFFD|\n|^ *(?:translation|context|assistant|user|english)\s*:',answer,re.I):return False
    if len(answer)>max(64,8*len(text)+20):return False
    if any(v.casefold() not in answer.casefold() for _,v in terms):return False
    required=NUMBER.findall(text)
    if required and required!=NUMBER.findall(answer):return False
    if re.search('没说|没有|还没|没改|不含|不是|不想|不能再?发|不用|不需要|不要|别发|别告诉|不去|不卖',text) and not NEG.search(answer):
        return False
    return True


def glossary(text, custom, items):
    # Longest matches win, so Wolfpack Blueprint is a single term.
    values = dict(items)
    for a,b in items.items():
        for suffix in ('图纸','蓝图'):
            values[a+suffix]=b+' Blueprint'
    values.update({a:b for a,b in custom.items() if 2<=len(a)<=18 and len(b)<=55})
    result=[]
    for key in sorted((k for k in values if k in text),key=len,reverse=True):
        if not any(key in k for k,_ in result):result.append((key,values[key]))
        if len(result)==6:break
    return result


class Context:
    def __init__(self):
        self.lines=deque(maxlen=3)
        self.lock=threading.Lock()
        self.cleared_at=-1.0

    def add(self,who,text,when=None):
        text=' '.join(text.split())[:100]
        if text:
            with self.lock:
                stamp=time.monotonic() if when is None else when
                if stamp>self.cleared_at:self.lines.append((stamp,who,text))

    def previous(self,when):
        with self.lock:
            return '\n'.join(who+'：'+line for stamp,who,line in sorted(self.lines) if 0<=when-stamp<=75)[-140:]

    def reset(self):
        with self.lock:
            self.lines.clear()
            self.cleared_at=time.monotonic()


class Decoder:
    """Isolate the native runtime. Late results never enter the playback queue."""
    def __init__(self,path,style,notify):
        self.ready=False
        self.requests=queue.Queue(maxsize=1)
        self.notify=notify
        self.style=style
        self.path=Path(path)
        threading.Thread(target=self._serve,daemon=True).start()

    def _serve(self):
        try:
            with self.path.open('rb') as f:
                if hashlib.file_digest(f,'sha256').hexdigest()!=SHA:
                    self.notify('模型校验不符，使用基础翻译')
                    return
            env=dict(os.environ,RIPPLE_GGUF=str(self.path.resolve()),RIPPLE_STYLE=self.style,
                     RIPPLE_THREADS=str(min(4,max(2,(os.cpu_count() or 4)//2))))
            env.pop('FISH_API_KEY',None)
            cmd=[sys.executable,'-I','-B','-u','-X','utf8',str(Path(__file__).with_name('neural.py'))]
            with subprocess.Popen(cmd,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,text=True,encoding='utf8',
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as p:
                if not json.loads(p.stdout.readline()).get('ready'):raise RuntimeError()
                self.ready=True
                self.notify('本地 AI 就绪 · 上下文开启')
                while True:
                    try:deadline,request,reply=self.requests.get(timeout=2)
                    except queue.Empty:
                        if p.poll() is not None:raise RuntimeError()
                        continue
                    request['budget']=deadline-time.monotonic()
                    if request['budget']<.2:
                        reply.put('')
                        continue
                    p.stdin.write(json.dumps(request)+'\n')
                    p.stdin.flush()
                    reply.put(json.loads(p.stdout.readline())['result'])
        except Exception:
            self.ready=False
            self.notify('AI 不可用，使用基础翻译')

    def ask(self,text,terms,previous,seconds):
        if not self.ready or seconds<.25:return ''
        reply=queue.Queue()
        job=dict(text=text,terms=terms,previous=previous,mode=self.style)
        try:
            self.requests.put_nowait((time.monotonic()+seconds,job,reply))
            return reply.get(timeout=seconds)
        except (queue.Empty,queue.Full):return ''


class Dialogue:
    def __init__(self,style,decoder,custom,items):
        self.style=style
        self.decoder=decoder
        self.history=Context()
        self.custom=custom
        self.items=items if style=='game' else {}
        self.method=''

    def translate(self,text,stamp,direct,fast):
        text=text.strip()
        if text not in self.custom:text=clean(text)
        self.method='短句'
        result=direct(text)
        if not result and not HAN.search(text):result=text
        if not result and self.decoder and self.decoder.ready:
            terms=glossary(text,self.custom,self.items)
            previous=self.history.previous(stamp)
            # Avoid dragging unrelated topics into an otherwise self-contained sentence.
            if len(text)>12 and not re.search('他|她|它|这|那|刚才|还是|也|再|改成|之前|刚刚|后面|第二|第一个|另外', text):
                previous=''
            # Leave time for synthesis and avoid building latency behind earlier turns.
            budget=min(3.3,stamp+3.6-time.monotonic())
            candidate=self.decoder.ask(text,terms,previous,budget).replace('’',"'").strip(' "“”')
            if valid(text,candidate,terms):
                result=candidate
                self.method='本地 AI'
        if not result:
            result=fast(text)
            self.method='基础翻译'
        if result and not HAN.search(result):self.history.add('我',text,stamp)
        return result


def speech_parts(text):
    """Yield audio-sized clauses without losing sentence punctuation or splitting decimals."""
    start=0
    for boundary in re.finditer(r"(?<=[,;!?])\s+|(?<=\.)\s+(?=[A-Z])|(?=—)", text):
        part=text[start:boundary.start()].strip()
        if len(part.split())<5 or len(text[boundary.end():].split())<4:continue
        if re.search(r"(?:\b[A-Z]|Mr|Ms|Mrs|Dr|Prof|St|a\.m|p\.m)\.$",part):continue
        yield part
        start=boundary.end()
    yield text[start:].strip()
