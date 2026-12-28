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
    def start(self):mm(w.waveInStart(self.h))
    def stop(self):mm(w.waveInStop(self.h))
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
        rule2_min_trailing_silence=.44,rule3_min_utterance_length=12.)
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
dictpath=Path(os.environ.get('RIPPLE_DICTIONARY','phrases.txt'))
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
sys.path.insert(0,str(Path(__file__).resolve().parent))
from phrases import Comms
from dialogue import Decoder, Dialogue, speech_parts
from functools import lru_cache

@lru_cache(maxsize=2)
def conversation(arc):
    return Comms(arc,['common.txt'] if arc else ['common.txt','work.txt'])

general.update(pairs("""等我一下哈|等我一会儿|稍等一会儿|等我一下啊=Give me a sec.
我刚没听清|刚才没听清|我刚才没听清=Sorry, I missed that.
你刚才说什么|刚说啥|你说啥=Sorry, what was that?
我刚掉线了|我这边刚掉线了=I got disconnected.
我这边有点卡|我有点卡=I'm lagging a bit.
你那边声音有点小|你声音有点小=You're a little quiet.
我这边没问题|我这边可以=Works for me.
没事不着急|没事你慢慢来|不用急=No rush.
我都可以|我都行|都行=I'm good either way.
你看着办吧|你决定吧=Up to you.
我没听懂你能换个说法吗=I didn't catch that. Can you put it another way?
是我搞错了|我搞错了=My bad.
我不是这个意思|我不是那个意思=That's not what I meant.
我知道你什么意思了|我明白你的意思了=I get what you mean.
我想一下|让我想想=Let me think.
我先看看|我看一下=Let me take a look.
你方便的时候发我就行=Just send it over when you get a chance.
方便的话发我一下|能发给我吗=Can you send it over?
我等会儿发你|我一会发给你=I'll send it over in a bit.
我确认下再回你|我查一下再回复你|我确认一下再回你=Let me check and get back to you.
我现在有点忙晚点聊=I'm a bit busy. Let's talk later.
咱们回头聊|回头聊|晚点聊=Talk to you later.
行啊|可以啊|没问题啊=Sounds good.
那就这么定了=It's a deal.
我先走了|我得走了=I've gotta go.
下次再聊=Catch you later."""))
game.update(pairs("""我来拉你|我去拉你=I'll get you up.
掩护我一下|帮我架一下=Cover me for a sec.
先别冲|先别上=Don't push yet.
等我打个药|我打个药=Let me heal up.
我没子弹了|我没弹药了=I'm out of ammo.
咱们撤吧|咱们走吧=Let's get out of here.
你拿吧|你拿走吧=It's yours.
这个给你|这个你拿着=Here, take this.
我这有多的|我有多的=I've got extras.
要不要一起玩|一起玩吗=Wanna play together?
我就想做个任务|我只是做个任务=Just here for a quest.
我来找你|我过去找你=I'm coming to you.
我没看到他=I didn't see him."""))

# Match whole words only. Keep numbers, proper names and quoted custom translations intact.
spoken_forms={
    'I will not':"I won't",'I am not':"I'm not",'I am':"I'm",'I will':"I'll",'I would like to':"I'd like to",'I do not':"I don't",
    'We are':"We're",'We will':"We'll",'You are':"You're",'They are':"They're",
    'It is':"It's",'That is':"That's",'There is':"There's",
    'Do not':"Don't",'do not':"don't",'does not':"doesn't",'did not':"didn't",
    'cannot':"can't",'will not':"won't",'would not':"wouldn't",'could not':"couldn't",
    'should not':"shouldn't",'have not':"haven't",'has not':"hasn't",
    'is not':"isn't",'are not':"aren't",'was not':"wasn't",'were not':"weren't",
    'at the present time':'right now','in order to':'to',
}
spoken_re=re.compile(r"\b(?:"+ "|".join(map(re.escape,spoken_forms))+r")\b(?=\s+[A-Za-z])")
def spoken(s):
    return spoken_re.sub(lambda m:spoken_forms[m[0]],s)

def trade(key):
    # Request first, offer second. Preserve the speaker's role and trade direction.
    m=re.fullmatch(r'(?:你|你能|能不能|能)?帮我留(?:一?[个张把])?(.+?)(?:吧|呗|吗)?我(?:用|拿)(?:一?[个张把])?(.+?)(?:跟你|和你)换(?:吧|行吗)?',key)
    if not m:return ''
    def name(s):
        base=re.sub('蓝图$|图纸$','',s)
        if base not in items:return ''
        word=items[base]+(' Blueprint' if base!=s else '')
        return ('some ' if word=='Metal Parts' else 'an ' if word[0] in 'AEIOU' else 'a ')+word
    request,offer=map(name,m.groups())
    if request and offer:return f"Can you save me {request}? I'll trade you {offer} for it."
    return ''

def direct(text,arc,enhanced=False):
    key=norm(text)
    if key in custom:return custom[key]
    if arc:
        if key in game:return game[key]
        if deal:=trade(key):return deal
        for pre,fmt in [
          ('','{}'),('你有|你有没有|有没有|有','Got {}?'),('我有|我带了',"I've got {}."),
          ('我没有|我没带',"I don't have {}."),('我在找|我想找|正在找|正在着|我在着',"I'm looking for {}."),
          ('你要不要|你需要|你要','Need {}?'),('谁有|有没有人有','Anyone got {}?'),('你有多余的|有多余的','Got a spare {}?'),('我需要|我缺','I need {}.'),
          ('给我|能给我|能不能给我','Can you drop me {}?'),
          ('能帮我留|帮我留|给我留','Can you save me {}?')]:
            m=re.fullmatch('(?:'+pre+r')(?:一个|一张|一把)?(.+?)(蓝图|图纸)?(?:吗|么|吧)?',key)
            if not m or m[1] not in items:continue
            word=items[m[1]]+(' Blueprint' if m[2] else '')
            article='some ' if word=='Metal Parts' else 'an ' if word[0] in 'AEIOU' else 'a '
            return fmt.format((article if pre and 'spare' not in fmt else '')+word)
    if key in general:return general[key]
    table=conversation(arc)
    if enhanced:return table.zh.get(key,'')
    matched=table.match(text,True)
    if matched:return matched
    return ''

def translate(text,arc):
    return direct(text,arc) or fast(text)

def fast(text):
    if not re.search('[㐀-鿿]',text):return text.strip()
    source=tokenizer.encode(re.sub(r'(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])','',text.strip()),out_type=str)
    words=mt.translate_batch([source],beam_size=4,max_decoding_length=min(200,len(source)*3+12))[0].hypotheses[0]
    res=''.join(words).replace('▁',' ').replace('<unk>','').strip()
    return spoken(res)

class LiveClauses:
    """Each decoder tick is about 160 ms. Commit stable prefixes once per stream."""
    def __init__(self,arc):
        self.arc=arc
        self.previous=''
        self.offset=0
        self.ticks=0

    def update(self,text,final=False):
        self.ticks+=1
        tail=text[self.offset:]
        stable=os.path.commonprefix([self.previous,text])[self.offset:]
        self.previous=text
        if final:
            self.offset=max(self.offset,len(text))
            return tail.strip()
        if self.ticks<3 or len(stable)<3:return ''
        cut=0
        # Commit a complete thought, not a familiar beginning of a longer sentence.
        for m in re.finditer(r'[。！？；]|(?=然后|但是|所以|不过|接下来|另外|要不然|要不我们|麻烦你|要不咱们|顺便|还有就是)',tail):
            pos=m.end()
            if 6<=pos<=len(stable) and not tail[:pos].endswith(('因为','如果','不是','不是说')):
                cut=pos
                break
        if not cut and self.arc:
            # Short time-critical calls can go out without waiting for the next clause.
            for call in ('别开枪','不要开枪','拉我一下','快跑','前面有人','掩护我一下'):
                if stable.startswith(call) and not tail[len(call):].startswith(('吗','不','的')):
                    cut=len(call)
                    break
        if not cut and self.ticks>=15 and len(stable)>=13:
            # Prefer the next subject after a complete predicate. Give short
            # self-corrections and modifiers a chance to arrive before speaking.
            for m in re.finditer(r'[，,]|(?<=[了吧吗呢啊呀的过])[ ]*(?=你|我|他|她|咱们|大家|明天|今天)',tail):
                if 7<=m.end()<=len(stable) and not tail[m.end():].startswith(('我说错了','我刚说错')):
                    cut=m.end()
                    break
        if not cut and self.ticks>=22 and len(stable)>=22:
            for pos in range(len(stable)-2,11,-1):
                if stable[pos-1] in '没不别未有是把在的和跟给从要会去到很还就再只也想让能得':continue
                if re.search(r'[a-zA-Z0-9一两三四五六七八九十百千万点月周第零]',tail[pos-1]):continue
                if self.arc and any(m.start()<pos<m.end() for m in re.finditer(item_pattern,tail)):continue
                cut=pos
                break
        if not cut:return ''
        self.offset+=cut
        self.ticks=0
        return tail[:cut].strip()

item_pattern=re.compile('(?:'+'|'.join(map(re.escape,sorted(items,key=len,reverse=True)))+')(?:蓝图|图纸)?')

if sys.argv[1]=='check':
    assert translate('我确认一下再回复你',False)=='Let me check and get back to you.'
    assert translate('兄弟别开枪',True)=="Don't shoot, man!"
    assert translate('我这边有两个',True)=='Two on me!'
    assert spoken('I will not pay 20 dollars.')=="I won't pay 20 dollars."
    clauses=LiveClauses(True)
    assert translate('正在着火箭手引擎',True)=="I'm looking for a Rocketeer Driver."
    parts=[clauses.update(x) for x in ['别开枪','别开枪','别开枪','别开枪我只是路过']]
    assert parts.count('别开枪')==1
    assert clauses.update('别开枪我只是路过',True)=='我只是路过'
    assert not clauses.update('别开枪我只是路过',True)
    assert translate('你帮我留个狼群蓝图我拿安全钩跟你换',True)=="Can you save me a Wolfpack Blueprint? I'll trade you a Snap Hook for it."
    trial=LiveClauses(False)
    sentence='我不是不想去就是这两天实在太忙了'
    assert not any(trial.update(sentence[:i]) for i in range(1,len(sentence)+1))
    assert trial.update(sentence,True)==sentence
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
    for phrase in speech_parts(text):
        yield from render_part(phrase)

def render_part(text):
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
    playing=False
    while True:
        out.clean()
        if playing and not out.pending:
            playing=False
            tell('stage','已播完')
        try:source,stamp,label=jobs.get(timeout=.04)
        except queue.Empty:continue
        began=False
        try:
            if label in ('试听','手动'):text=source
            else:
                tell('stage','正在翻译…')
                text=dialogue.translate(source,stamp,
                    lambda t:direct(t,cfg['game'],bool(dialogue.decoder and dialogue.decoder.ready)),fast)
                label+=' · '+dialogue.method+' '
            if not text or re.search('[\u3400-\u9fff]',text):raise ValueError('译文含中文，未发送。请调整说法或手动输入英文。')
            if label not in ('试听','手动'):
                tell('source',source)
                tell('draft' if cfg['review'] else 'english',text)
                if cfg['review']:continue
            while sum(h.size for _,h in out.pending)>96000*3:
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
            playing=True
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
            if msg.get('reset'):
                dialogue.history.reset()
                tell('stage','已清空上下文')
            if msg.get('heard') and dialogue.decoder:
                dialogue.history.add('对方',msg['heard'])
            if msg.get('say'):submit(msg['say'],now(),'手动')
        except EOFError:os._exit(0)
def newstream():
    st=asr.create_stream()
    st.accept_waveform(16000,np.zeros(7680,dtype=np.float32))
    while asr.is_ready(st):asr.decode_stream(st)
    return st
def run():
    global out,local,asr,dialogue
    out=Wave(cfg['out'],False)
    local=None if cfg['fish'] else loadtts()
    if cfg['preview']:
        submit('Hey, can you hear me clearly?',now(),'试听')
        threading.Thread(target=voice_thread,daemon=True).start()
        while True:time.sleep(1)
    style=cfg.get('style','game' if cfg['game'] else 'casual')
    decoder=Decoder(cfg['model'],style,lambda msg:tell('model',msg)) if cfg.get('model') else None
    dialogue=Dialogue(style,decoder,custom,items)
    asr=recog()
    st=newstream()
    mic=Wave(cfg['mic'],True)
    threading.Thread(target=voice_thread,daemon=True).start()
    threading.Thread(target=commands,daemon=True).start()
    last=''
    clauses=LiveClauses(cfg["game"])
    tell('ready','就绪，按住 '+('B' if cfg['vk']==66 else 'F'+str(cfg['vk']-111))+' 说中文')
    # GUITHREADINFO for the foreground thread on Windows x64.
    class Focus(c.Structure):
        _fields_=[('size',c.c_uint),('flags',c.c_uint),('active',c.c_void_p),
                  ('focused',c.c_void_p),('other',c.c_byte*48)]
    focus=Focus(c.sizeof(Focus))
    def typing_here():
        return user.GetGUIThreadInfo(0,c.byref(focus)) and focus.focused in cfg['fields']
    held=False
    # After a completed utterance, let the translator use the CPU during quiet
    # gaps. Keep 240 ms of input so soft consonants are restored on speech onset.
    quiet=collections.deque(maxlen=8)
    waiting=False
    while True:
        down=bool(user.GetAsyncKeyState(cfg['vk'])&0x8000)
        if not held:
            if not down or (cfg['vk']==66 and typing_here()):
                time.sleep(.008)
                continue
            mic.start()
            held=True
            tell('micstate','收音中')
        end=not down
        stamp=now()
        if end:
            held=False
            mic.stop()
            if waiting:
                for pcm in quiet:st.accept_waveform(16000,pcm)
                waiting=False
                quiet.clear()
            tell('micstate','松键，正在识别')
            # waveInStop returns the last, partly filled packet.
            for _ in range(len(mic.pending)):
                raw=mic.read()
                if raw is None:break
                if raw:st.accept_waveform(16000,np.frombuffer(raw,dtype='<i2').astype(np.float32)/32768)
            st.accept_waveform(16000,np.zeros(24000,dtype=np.float32))
            st.input_finished()
        else:
            raw=mic.read()
            if not raw:
                time.sleep(.004)
                continue
            pcm=np.frombuffer(raw,dtype='<i2').astype(np.float32)/32768
            if waiting:
                if np.max(np.abs(pcm))<.002:
                    quiet.append(pcm)
                    continue
                for prev in quiet:st.accept_waveform(16000,prev)
                quiet.clear()
                waiting=False
            st.accept_waveform(16000,pcm)
        while asr.is_ready(st):
            asr.decode_stream(st)
            result=asr.get_result(st).strip()
            if end:
                if asr.is_endpoint(st) and result:break
                continue
            if result and last!=result:
                last=result
                tell('source',result)
            endpoint=asr.is_endpoint(st)
            part=clauses.update(result,endpoint)
            if part:submit(part,now(),'实时分句')
            if endpoint:
                waiting=True
                st=newstream()
                clauses=LiveClauses(cfg['game'])
                last=''
                break
        if end:
            tail=clauses.update(asr.get_result(st).strip(),True)
            if tail:submit(tail,stamp,'尾句')
            tell('micstate','等候按键')
            st=newstream()
            clauses=LiveClauses(cfg['game'])
            last=''

try:
    run()
except (RuntimeError,ValueError) as e:
    tell('error',str(e)[:150])
except Exception:
    tell('error','音频引擎启动失败，请检查系统麦克风权限、运行库和设备')
