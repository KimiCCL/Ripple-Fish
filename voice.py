import os, sys, base64, struct, ctypes as c, collections, re, time
import queue,json,threading,ssl,http.client,urllib.parse,urllib.request
from pathlib import Path
lock=threading.Lock()
def tell(k,s):
    with lock:
        print(json.dumps([k,str(s)],ensure_ascii=True),flush=True)
def line():
    data=sys.stdin.buffer.readline()
    if not data:raise EOFError
    return json.loads(base64.b64decode(data).decode('utf-8'))
def now():return time.perf_counter()
w=c.WinDLL('winmm')
user=c.WinDLL('user32')
def devices(mic):
    count=w.waveInGetNumDevs if mic else w.waveOutGetNumDevs
    caps=w.waveInGetDevCapsW if mic else w.waveOutGetDevCapsW
    items=[]
    for i in range(count()):
        buf=c.create_string_buffer(256)
        if caps(c.c_size_t(i),buf,80 if mic else 84)==0:
            items.append(str(i)+'  '+c.wstring_at(c.addressof(buf)+8))
    return items
if sys.argv[1]=='list':
    for name in devices(True):tell('mic',name)
    for name in devices(False):tell('out',name)
    sys.exit(0)
os.environ['OMP_NUM_THREADS']=os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['KMP_BLOCKTIME']='0'
os.environ['KMP_AFFINITY']='disabled'
os.environ['KMP_TOPOLOGY_METHOD']='flat'
import numpy as np
import sherpa_onnx as so
import sentencepiece as sp
import ctranslate2 as ct
class Header(c.Structure):
    _fields_=[('ptr',c.c_void_p),('size',c.c_uint32),('used',c.c_uint32),('user',c.c_size_t),('flags',c.c_uint32),('loops',c.c_uint32),('next',c.c_void_p),('reserved',c.c_size_t)]
assert c.sizeof(Header)==48
def mm(result):
    if result:raise RuntimeError('Windows 音频错误 '+str(result)+'，请检查设备、共享模式和隐私权限')
class Wave:
    def __init__(self,index,mic):
        self.mic=mic
        self.name='waveIn' if mic else 'waveOut'
        self.pending=collections.deque()
        rate=16000 if mic else 48000
        fmt=c.create_string_buffer(struct.pack('<HHIIHHH',1,1,rate,rate*2,2,16,0))
        self.h=c.c_void_p()
        mm(self.fn('Open')(c.byref(self.h),int(index),fmt,0,0,0))
        if mic:
            for _ in range(48):self.push(bytes(960))
            mm(w.waveInStart(self.h))
    def fn(self,op):return getattr(w,self.name+op)
    def push(self,pcm):
        buf=c.create_string_buffer(pcm,len(pcm))
        h=Header(c.addressof(buf),len(pcm))
        mm(self.fn('PrepareHeader')(self.h,c.byref(h),48))
        self.pending.append((buf,h))
        mm(self.fn('AddBuffer' if self.mic else 'Write')(self.h,c.byref(h),48))
    def read(self):
        b,h=self.pending[0]
        if not h.flags&1:return None
        self.pending.popleft()
        data=b.raw[:h.used]
        h.used=0
        self.pending.append((b,h))
        mm(w.waveInAddBuffer(self.h,c.byref(h),48))
        return data
    def clean(self):
        while self.pending and self.pending[0][1].flags&1:
            buf,h=self.pending[0]
            mm(self.fn('UnprepareHeader')(self.h,c.byref(h),48))
            self.pending.popleft()
    def finish(self):
        mm(self.fn('Reset')(self.h))
        self.clean()
        mm(self.fn('Close')(self.h))
def recog():
    p='model/asr/'
    return so.OnlineRecognizer.from_transducer(
        tokens=p+'tokens.txt',encoder=p+'encoder.int8.onnx',joiner=p+'joiner.int8.onnx',
        decoder=p+'decoder.onnx',sample_rate=16000,num_threads=1,
        decoding_method='modified_beam_search',max_active_paths=4,
        enable_endpoint_detection=True,rule1_min_trailing_silence=1.5,
        rule2_min_trailing_silence=.72,rule3_min_utterance_length=12.)
def loadtts():
    p='model/tts/'
    v=so.OfflineTtsVitsModelConfig(model=p+'en_US-ljspeech-medium.onnx',tokens=p+'tokens.txt',data_dir=p+'espeak-ng-data')
    return so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(vits=v,num_threads=2)))
p='model/translate-zh_en-1_9/'
tokenizer=sp.SentencePieceProcessor(model_file=p+'sentencepiece.model')
mt=ct.Translator(p+'model',device='cpu',compute_type='int8',intra_threads=1)
def norm(s):return re.sub(r'[\s，。！？,.!？?、]+','',s).lower()
def pairs(s):
    table={}
    for row in s.splitlines():
        if '=' not in row or row.startswith('#'):continue
        a,b=row.split('=',1)
        if a.strip() and b.strip():
            for phrase in a.split('|'):table[norm(phrase)]=b.split('|')[0].strip()
    return table
general=pairs("""你好|您好=Hi!
你能听到我说话吗|听得到吗=Can you hear me?
我听不清你说话|你的声音断断续续的=You're breaking up.
你的麦克风好像静音了|你好像静音了=I think you're on mute.
能再说一遍吗|麻烦再说一遍=Could you say that again?
您好您现在方便说话吗=Hi, is now a good time to talk?
我这边有点卡最后那句话能再说一遍吗=My connection cut out. Could you repeat that last part?
我不太确定先让我确认一下=I'm not sure. Let me double-check.
我把邮件发给你了=I just sent you the email.
这个价格不含税运费另算|这个报价不含税运费另算=Tax isn't included. Shipping is extra.
我们可以把明天的会议推迟半小时吗|我们可以把明天的会议推迟半小时吧=Could we push tomorrow's meeting back by half an hour?
我们的交货日期没有变|我们带交货日期没有变=The delivery date hasn't changed.
我今天晚点再给你回电话=I'll call you back later today.
我先确认一下再回复你=Let me check and get back to you.
大家能看到我的屏幕吗=Can everyone see my screen?
我先共享一下屏幕=Let me share my screen.
你什么时候方便=What time works for you?
我想请大家先看一下屏幕=Could everyone take a look at the screen?
明天下午三点见=See you tomorrow at 3 p.m.
没问题=Sounds good.
稍等一下|等我一下=Give me a second.
我马上到=I'll be right there.
我们改天再聊吧=Let's catch up another time.
他没说要取消只是想换个时间=He didn't say to cancel. He just wants to reschedule.""")
game=pairs("""别开枪我只是来做任务的=Don't shoot! I'm just here for a quest.
别开枪我只是路过=Don't shoot. Just passing through.
别开枪我没恶意=Friendly, don't shoot!
我有暗门钥匙一起撤吧=I've got a hatch key. Let's extract together.
我想用山猫蓝图换你的铁砧蓝图|我想用山猫蓝图换你的铁真蓝图=I'll trade you a Bobcat Blueprint for an Anvil Blueprint.
我能拿一张狼群蓝图换你的安全钩吗=Can I trade a Wolfpack Blueprint for a Snap Hook?
你有多余的护盾充能器吗|你有对雨的护盾充能器吗=Got a spare Shield Recharger?
我还差两个生锈齿轮|我还拆两个生锈齿轮=I still need two Rusted Gears.
你还需要几个金属零件=How many Metal Parts do you need?
你有重型弹药吗=Got heavy ammo?
等一下我在打药=Hang on. I'm healing.
别开枪=Don't shoot!
一起撤吗=Wanna extract together?
前面有人=Someone ahead!
拉我一下=Get me up!
他大残了=He's one shot!""")
if Path("arc.txt").is_file():game={**pairs(Path("arc.txt").read_text(encoding="utf-8-sig")),**game}
dictpath=Path('../phrases.txt') if Path.cwd().name.startswith('app-') else Path('phrases.txt')
custom=pairs(dictpath.read_text(encoding='utf-8-sig',errors='replace')) if dictpath.is_file() and sys.argv[1]!='check' else {}
items=pairs("""狼群|狼群雷=Wolfpack
山猫=Bobcat
铁砧|铁真|铁毡=Anvil
安全钩|钩爪|抓钩=Snap Hook
鱼鹰=Osprey
火箭手引擎=Rocketeer Driver
除颤器|复苏剂|复苏记=Defibrillator
护盾充能器=Shield Recharger
生锈齿轮=Rusted Gear
金属零件=Metal Parts
暗门钥匙|井盖钥匙=Raider Hatch Key
弧光电池=ARC Powercell
弧光合金=ARC Alloy
绷带=Bandage
烟雾弹=Smoke Grenade
肾上腺素针剂=Adrenaline Shot
高级机械元件=Advanced Mechanical Components
钢弹簧=Steel Spring""")
def translate(text,arc):
    key=norm(text)
    if key in custom:return custom[key]
    if arc:
        if key in game:return game[key]
        for pre,fmt in [
          ('','{}'),('你有|你有没有|有没有|有','Got {}?'),('我有|我带了',"I've got {}."),
          ('我没有|我没带',"I don't have {}."),('我在找|我想找',"I'm looking for {}."),
          ('你要不要|你需要|你要','Do you need {}?'),('我需要|我缺','I need {}.'),
          ('给我|能给我|能不能给我','Can you drop me {}?'),
          ('能帮我留|帮我留|给我留','Can you save me {}?')]:
            m=re.fullmatch('(?:'+pre+r')(?:一个|一张|一把)?(.+?)(蓝图|图纸)?(?:吗|么|吧)?',key)
            if not m or m[1] not in items:continue
            word=items[m[1]]+(' Blueprint' if m[2] else '')
            article='some ' if word=='Metal Parts' else 'an ' if word[0] in 'AEIOU' else 'a '
            return fmt.format((article if pre else '')+word)
    if key in general:return general[key]
    if not re.search('[\u3400-\u9fff]',text):return text.strip()
    source=tokenizer.encode(re.sub(r'(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])','',text.strip()),out_type=str)
    words=mt.translate_batch([source],beam_size=4,max_decoding_length=min(200,len(source)*3+12))[0].hypotheses[0]
    res=''.join(words).replace('▁',' ').replace('<unk>','').strip()
    for a,b in [('I am ',"I'm "),('I will ',"I'll "),('I cannot ',"I can't "),('We are ',"We're "),('Do not ',"Don't "),('do not ',"don't "),('did not ',"didn't ")]:
        res=res.replace(a,b)
    return res

if sys.argv[1]=='check':
    recognizer=recog()
    local=loadtts()
    if not translate('他们今天应该可以过来',False):raise RuntimeError('翻译未返回结果')
    tests=[('你有狼群蓝图吗','Got a Wolfpack Blueprint?'),('我在找火箭手引擎',"I'm looking for a Rocketeer Driver."),('能不能给我一个安全钩','Can you drop me a Snap Hook?')]
    for question,expect in tests:
        if norm(question) not in custom and norm(question) not in game:
            assert translate(question,True)==expect
    if not len(local.generate('Can you hear me?',sid=0,speed=1.02).samples):raise ValueError('语音自检失败')
cfg=line() if sys.argv[1]!='check' else dict(key='',voice='',fish=False)
api=cfg['key'].strip()
reference=cfg['voice'].strip()
if cfg['fish']:
    if not re.fullmatch('[!-~]{1,1200}',api):raise ValueError('请输入有效 Fish API Key，无需 Bearer 前缀')
    if not re.fullmatch('[a-fA-F0-9]{32}',reference):
        link=urllib.parse.urlparse(reference)
        if link.hostname!='fish.audio' and not (link.hostname or '').endswith('.fish.audio'):raise ValueError('请填写声音 ID 或 Fish 链接')
        found=re.search('(?:^|/)([A-Fa-f0-9]{32})(?:/|$)',link.path)
        if not found:raise ValueError('链接不包含声音 ID')
        reference=found[1]
    reference=reference.lower()
connection=None
FISH_WAIT=45.0
def fish_proxy():
    try:
        if urllib.request.proxy_bypass('api.fish.audio'):return None
        raw=urllib.request.getproxies().get('https') or urllib.request.getproxies().get('http')
        if not raw:return None
        if '://' not in raw:raw='http://'+raw
        p=urllib.parse.urlparse(raw)
        if p.scheme!='http' or not p.hostname:return None
        auth={}
        if p.username is not None:
            token=base64.b64encode((urllib.parse.unquote(p.username)+':'+urllib.parse.unquote(p.password or '')).encode()).decode('ascii')
            auth['Proxy-Authorization']='Basic '+token
        return (p.hostname,p.port or 80,auth)
    except Exception:return None
proxy=fish_proxy()
def fish_connection(deadline):
    if proxy:
        conn=http.client.HTTPSConnection(proxy[0],proxy[1],timeout=max(.5,deadline-now()),context=ssl.create_default_context())
        conn.set_tunnel('api.fish.audio',443,headers=proxy[2])
        return conn
    return http.client.HTTPSConnection('api.fish.audio',timeout=max(.5,deadline-now()),context=ssl.create_default_context())
def fish(text,stamp):
    global connection
    deadline=max(now()+3.0,stamp+FISH_WAIT)
    if connection is None:connection=fish_connection(deadline)
    body=json.dumps(dict(text=text,reference_id=reference,format='pcm',sample_rate=24000,
         chunk_length=100,latency='low',normalize=True,language='en')).encode()
    if connection.sock:connection.sock.settimeout(max(.4,deadline-now()))
    connection.request('POST','/v1/tts',body,{'Authorization':'Bearer '+api,'Content-Type':'application/json','model':'s3-pro'})
    if connection.sock:connection.sock.settimeout(max(.4,deadline-now()))
    reply=connection.getresponse()
    if reply.status!=200:raise ValueError({400:'请检查声音 ID',401:'Fish 密钥无效',402:'Fish 账户额度不足',403:'没有此声音的使用权限',407:'代理认证失败',429:'Fish 请求限流',500:'Fish 服务内部错误',502:'Fish 服务暂时不可用',503:'Fish 服务繁忙',504:'Fish 服务响应超时'}.get(reply.status,'Fish 返回 '+str(reply.status)))
    if reply.headers.get_content_type() not in ('audio/pcm','application/octet-stream','audio/raw','audio/x-pcm'):
        raise ValueError('Fish 返回了非 PCM 数据，未播放')
    pending=b''
    sent=0
    while True:
        if connection.sock:connection.sock.settimeout(4 if sent else max(.12,deadline-now()))
        chunk=reply.read1(8192)
        if not chunk:break
        pending+=chunk
        if not sent:
            if now()>deadline:raise TimeoutError()
            if len(pending)<4800:continue
            if pending[:4] in (b'RIFF',b'OggS'):raise ValueError('Fish 返回了错误格式')
        size=len(pending)//2*2
        if size:
            sent+=size
            if sent>48000*60:raise ValueError('单句太长')
            yield np.repeat(np.frombuffer(pending[:size],dtype='<i2'),2).tobytes()
            pending=pending[size:]
    if not sent or pending:raise ValueError('未收到完整的 Fish 音频')
if sys.argv[1]=='check':
    import io
    class Simulated:
        sock=None
        def request(self,method,path,body,headers):
            assert method=='POST' and path=='/v1/tts'
            assert headers['model']=='s3-pro'
            d=json.loads(body)
            assert (d['format'],d['sample_rate'],d['language'])==('pcm',24000,'en')
            assert d['latency']=='low'
        def makefile(self,*args):return io.BytesIO(b'HTTP/1.1 200 OK\r\nContent-Type: audio/pcm\r\nContent-Length: 18000\r\n\r\n'+b'\x55\x00'*9000)
        def getresponse(self):
            response=http.client.HTTPResponse(self)
            response.begin()
            return response
    connection=Simulated()
    packets=list(fish('Hello',now()))
    assert len(packets)>1 and b''.join(packets)==b'\x55\x00'*18000
    print('Local models, phrases and simulated Fish PCM streaming OK')
    sys.exit(0)
def render(text):
    a=local.generate(text,sid=0,speed=1.04)
    if not len(a.samples):raise ValueError('本地语音为空')
    x=np.interp(np.arange(0,len(a.samples),a.sample_rate/48000),np.arange(len(a.samples)),a.samples)
    yield (np.clip(x,-1,1)*32000).astype('<i2').tobytes()
jobs=queue.Queue(maxsize=6)
def submit(text,stamp,label):
    if not text.strip():return
    try:jobs.put_nowait((text.strip(),stamp,label))
    except queue.Full:tell('error','播报积压，本句未送出')
def voice_thread():
    global connection
    cache=collections.OrderedDict()
    while True:
        out.clean()
        try:source,stamp,label=jobs.get(timeout=.04)
        except queue.Empty:continue
        began=False
        try:
            text=source if label in ('试听','手动') else translate(source,cfg['game'])
            if not text or re.search('[\u3400-\u9fff]',text):raise ValueError('译文含中文，未发送。请调整说法或手动输入英文。')
            if label not in ('试听','手动'):
                tell('source',source)
                tell('draft' if cfg['review'] else 'english',text)
                if cfg['review']:continue
            while out.pending:
                out.clean()
                time.sleep(.008)
            start=now()
            if text in cache:
                chunks=cache[text]
                provider='内存缓存'
            else:
                provider='Fish' if cfg['fish'] else '本地'
                chunks=fish(text,stamp) if cfg['fish'] else render(text)
            samples=[]
            tell('stage','正在合成英文…')
            for pcm in chunks:
                out.clean()
                out.push(pcm)
                if not began:
                    t=now()
                    tell('metric',f'{label}至首段提交 {t-stamp:.2f} 秒    ·    翻译及排队 {start-stamp:.2f} 秒    ·    {provider} {t-start:.2f} 秒')
                    tell('stage','正在播报英文')
                    began=True
                samples.append(pcm)
            if text not in cache and sum(map(len,samples))<480000:
                cache[text]=samples
                if len(cache)>24:cache.popitem(last=False)
            while out.pending:
                out.clean()
                time.sleep(.014)
            tell('stage','已播完')
        except Exception as e:
            if connection:
                connection.close()
                connection=None
            why='Fish 等待超过 %d 秒（网络或服务排队）'%FISH_WAIT if isinstance(e,TimeoutError) else str(e) if isinstance(e,(ValueError,RuntimeError)) else '合成或连接失败，请检查网络与输出设备'
            tell('error',why+('，已中断，不重复播报' if began else '，本句未播出'))
def commands():
    while True:
        try:
            msg=line()
            if msg.get('say'):submit(msg['say'],now(),'手动')
        except EOFError:os._exit(0)
def newstream():
    st=asr.create_stream()
    st.accept_waveform(16000,np.zeros(7680,dtype=np.float32))
    while asr.is_ready(st):asr.decode_stream(st)
    return st
def run():
    global out,local,asr
    out=Wave(cfg['out'],False)
    local=None if cfg['fish'] else loadtts()
    if cfg['preview']:
        submit('Hey, can you hear me clearly?',now(),'试听')
        threading.Thread(target=voice_thread,daemon=True).start()
        while True:time.sleep(1)
    asr=recog()
    st=newstream()
    mic=Wave(cfg['mic'],True)
    threading.Thread(target=voice_thread,daemon=True).start()
    threading.Thread(target=commands,daemon=True).start()
    held=False
    last=''
    count=0
    tell('ready','就绪，按住 F'+str(cfg['vk']-111)+' 说中文')
    while True:
        raw=mic.read()
        if raw is None:
            time.sleep(.004)
            continue
        down=bool(user.GetAsyncKeyState(cfg['vk'])&0x8000)
        if not down and not held:continue
        if down and not held:
            held=True
            tell('micstate','收音中')
            continue
        end=not down
        stamp=now()
        if end:
            held=False
            tell('micstate','松键，正在识别')
            st.accept_waveform(16000,np.zeros(24000,dtype=np.float32))
            st.input_finished()
        else:
            st.accept_waveform(16000,np.frombuffer(raw,dtype='<i2').astype(np.float32)/32768)
        while asr.is_ready(st):
            asr.decode_stream(st)
            if end and asr.is_endpoint(st) and asr.get_result(st).strip():break
        result=asr.get_result(st).strip()
        if result and last!=result:
            last=result
            tell('source',result)
        if end or asr.is_endpoint(st):
            if result:
                submit(result,stamp,'松键' if end else '分句')
                count+=1
            if end:
                tell('micstate','未听清，请按住再说' if not count else '等候按键')
                count=0
            st=newstream()
            last=''
try:
    run()
except (RuntimeError,ValueError) as e:
    tell('error',str(e)[:150])
except Exception:
    tell('error','音频引擎启动失败，请检查系统麦克风权限、运行库和设备')
