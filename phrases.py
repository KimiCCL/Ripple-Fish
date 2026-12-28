"""Conversational phrase dictionary with optional ARC vocabulary."""
import os,re
from pathlib import Path
import unicodedata
from functools import lru_cache

BASE = Path(__file__).resolve().parent
HAN = r"[\u3400-\u9fff]"
PUNCT = r"[,.!?;:，。；、：？！…]+"

def norm(text, chinese):
    s = unicodedata.normalize("NFKC",text).lower().replace("’","'").strip()
    s = re.sub(PUNCT," ",s)
    if chinese:
        return re.sub(r"\s+", "", s)
    s = re.sub(r"\b(i'm|im)\b","i am",s)
    s = re.sub(r"\b(he|she|it|that|there|where)'s\b",r"\1 is",s)
    s = re.sub(r"\b(you|we|they)'re\b",r"\1 are",s)
    s = re.sub(r"\b(i|we|you|they)'ve\b",r"\1 have",s)
    s = re.sub(r"\b(do|does|did)n'?t\b",r"\1 not",s)
    s = re.sub(r"\bhes\b","he is",s)
    s = re.sub(r"\b([a-z]+) '(s|m|ll|ve|re|t)\b",r"\1'\2",s)
    return " ".join(s.replace("-"," ").split())


class Comms:
    """Only use phrase translations if every token is accounted for."""
    def __init__(self, game=True, files=()):
        self.game=game
        self.zh, self.en = {}, {}
        for row in ((BASE/"arc.txt").read_text(encoding="utf-8-sig").splitlines() if game else []):
            if not row or row.startswith("#"):
                continue
            a,b=row.split("=",1)
            self.pair(a,b)
        for f in files:
            for row in (BASE/"data"/f).read_text(encoding="utf-8-sig").splitlines():
                if row and not row.startswith('#'):
                    self.pair(*row.split('=',1))
        if game:
            self.locations()
            self.items()
            for a,b in [("兄弟","Hey man,"),("哥们","Hey,"),("老哥","Hey man,"),
                        ("兄弟们","Guys,"),("麻烦了","Please."),("谢谢你","Thanks.")]:
                self.zh[a]=b
            for key,value in [("bro","兄弟，"),("man","哥们，"),("dude","哥们，"),
                              ("guys","各位，"),("yo","嘿，"),("hey man","兄弟，"),
                              ("please","拜托了。"),("to on me","我这边有两个！"),
                              ("too on me","我这边有两个！"),("are you friend","能和平吗？"),
                              ("do you have a defi","你有除颤器吗？"),
                              ("i knock one","我打倒一个！"),
                              ("he is one sho","他大残！"), ("do not pee","别露头！")]:
                self.en[key]=value
        # Optional user overrides from LocalAppData.
        self.user=[]
        config=os.environ.get("RIPPLE_PHRASES")
        if config and Path(config).is_file():
            for row in Path(config).read_text(encoding="utf-8-sig",errors="replace").splitlines():
                if row.startswith("#") or row.count("=")!=1 or len(row)>500:continue
                a,b=row.split("=")
                if a.strip() and b.strip():
                    self.pair(a.strip(),b.strip())
                    self.user.append((a.strip().split("|")[0],b.strip().split("|")[0]))
        self.maxlen={True:max(map(len,self.zh)),False:max(map(len,self.en))}

    def pair(self,a,b):
        z,e=a.split("|"),b.split("|")
        for phrase in z:
            if k:=norm(phrase,True):self.zh[k]=e[0]
        for phrase in e:
            if k:=norm(phrase,False):self.en[k]=z[0]

    def locations(self):
        for loc,where in [
                ("左边|左侧","on the left"),("右边|右侧","on the right"),
                ("前面|前方","ahead"),("后面|后方|身后","behind us"),
                ("左前方|左前","up ahead on the left"),("右前方|右前","up ahead on the right"),
                ("楼上","upstairs"),("楼下","downstairs"),("二楼","on the second floor"),
                ("屋顶|楼顶|房顶","on the roof"),("门口","at the door"),("外面","outside"),
                ("里面","inside"),("电梯里|电梯里面","in the elevator"),
                ("撤离点","at extract"),("我这边|我这|我这里","on me"),
                ("你左边","on your left"),("你右边","on your right"),("你身后","behind you")]:
            z=loc.split("|")[0]
            for alias in loc.split("|"):
                for prefix in [alias+"有",alias]:
                    self.zh[prefix+"人"]="Someone "+where+"!"
                    self.zh[prefix+"敌人"]="Enemy "+where+"!"
                    self.zh[prefix+"一队"]="Squad "+where+"!"
                self.zh["有人在"+alias]="Someone "+where+"!"
                self.zh[alias+"有脚步"]="Footsteps "+where+"!"
                self.zh[alias+"有脚步声"]="Footsteps "+where+"!"
                self.zh[alias+"没人"]="No one "+where+"."
                self.zh[alias+"没有人"]="No one "+where+"."
            for what,cn in [("someone","有人"),("there's someone","有人"),("players","有玩家"),
                            ("raiders","有玩家"),("enemy","有敌人"),("enemies","有敌人"),
                            ("footsteps","有脚步声"),("no one","没人"),("a squad","有一队")]:
                self.en[norm(what+" "+where,False)]=z+cn+"！"
            for n,cn,word in [(1,"一","one"),(2,"两","two"),(3,"三","three"),(4,"四","four"),(5,"五","five")]:
                for alias in loc.split("|"):
                    for num in (cn,str(n),"俩" if n==2 else cn):
                        for tail in ("个","个人","个玩家","个敌人","个人在那"):
                            for v in ("有",""):
                                self.zh[alias+v+num+tail]=word.capitalize()+" "+where+"!"
                for a in (word,str(n)):
                    for mid in [""," player" if n==1 else " players"," raider" if n==1 else " raiders"]:
                        for lead in ("","there is " if n==1 else "there are "):
                            self.en[lead+a+mid+" "+where]=z+"有"+cn+"个！"
                self.en["one more "+where]=z+"还有一个！"
        self.pair("在你左边！","On your left!")
        self.pair("在你右边！","On your right!")
        self.pair("我这边有人！|我这里有人","On me!|Someone on me")
        self.pair("我这边有两个！|我这有俩|我这边有俩","Two on me!")
        self.pair("他们在楼顶。|他们在屋顶","They're on the roof.")
        self.pair("右边还有一个！|右边还有个人","One more on the right!")
        self.pair("左边还有一个！|左边还有个人","One more on the left!")

    def items(self):
        for zh,en in [("暗门钥匙|奇袭者暗门钥匙|舱门钥匙|撤离钥匙|井盖钥匙","a hatch key"),
                      ("除颤器|复苏剂|电针|复活针","a defib"),("绷带","bandages"),
                      ("护盾充能器|充盾器","a shield recharger"),("蓝图","a blueprint"),
                      ("轻型弹药|轻弹","light ammo"),("中型弹药|中弹","medium ammo"),
                      ("重型弹药|重弹","heavy ammo"),("子弹|弹药","ammo"),("烟雾弹|烟","a smoke"),
                      ("钥匙","a key"),("药|药品","meds"),("枪","a gun")]:
            z=zh.split("|")[0]
            for template,pattern in [
                ("我需要@。|我缺@|我想要@","I need #.|Need #"),
                ("我有@。|我带了@|我这有@","I've got #.|I got #|I have #"),
                ("我没有@。|我没@|我没带@","I don't have #.|I haven't got #"),
                ("你有@吗？|有@吗|你有没有@|谁有@","Got #?|Do you have #|You got #|Anyone got #|Do you have any #"),
                ("你需要@吗？|要@吗|你要@吗","Need #?|Do you need #|You need #"),
                ("我在找@。|我想找@","I'm looking for #.|I'm trying to find #")]:
                a="|".join(part.replace("@",v) for part in template.split("|") for v in zh.split("|"))
                b=pattern.replace("#",en)
                # Recognized speech usually has no question mark. Avoid guessing
                # the speaker for bare 'need ammo' in the reverse direction.
                if b.startswith("Need "):
                    for key in a.split("|"):self.zh[norm(key,True)]=b.split("|")[0]
                    b="|".join(b.split("|")[1:])
                    for item in b.split("|"):self.en[norm(item,False)]=a.split("|")[0]
                else:self.pair(a,b)
        for name,enemy in [("火箭手|火箭兵","Rocketeer"),("女王|女皇|蜂后","Queen"),
                ("黄蜂","Wasp"),("大黄蜂","Hornet"),("堡垒","Bastion"),("跳跃者|跳跳","Leaper"),
                ("投弹手|轰炸手","Bombardier"),("告密者","Snitch"),("族母","Matriarch"),("粉碎者","Shredder")]:
            z=name.split("|")[0]
            self.en[norm(enemy,False)]=z+"！"
            for alias in name.split("|"):self.zh[alias]=enemy+"!"
            for place,eng in [("前面","ahead"),("外面","outside"),("里面","inside"),("上面","above us"),
                              ("左边","on the left"),("右边","on the right"),("后面","behind us")]:
                for alias in name.split("|"):
                    for word in ("有","有个","有一个"):
                        self.zh[place+word+alias]=enemy+" "+eng+"!"
                for lead in ("","a ","the ","there is a "):
                    self.en[lead+enemy.lower()+" "+eng]=place+"有"+z+"！"

    @lru_cache(maxsize=512)
    def match(self,text,chinese):
        s=norm(text,chinese)
        if not s or len(s)>350:return ""
        table=self.zh if chinese else self.en
        if s in table:return table[s]
        # Avoid interpreting single everyday words as stand-alone commands in free speech.
        if not self.game and len(s) <= 1:return ""
        # Shortest complete phrase cover, preferring longer spans on ties.
        best={len(s):()}
        for i in range(len(s)-1,-1,-1):
            if not chinese and i and s[i-1]!=" ":continue
            for end in range(min(len(s),i+self.maxlen[chinese]),i,-1):
                if not chinese and end<len(s) and s[end]!=" ":continue
                nxt=end+(not chinese and end<len(s))
                if nxt not in best:continue
                hit=table.get(s[i:end])
                if hit and (self.game or len(s[i:end])>= (3 if chinese else 6)) and (i not in best or len(best[i])>1+len(best[nxt])):
                    best[i]=(hit,)+best[nxt]
        result=(" " if chinese else "").join(best.get(0,()))
        if chinese:
            result=re.sub(r", ([A-Z])(?!['A-Z])",lambda m:", "+m[1].lower(),result)
        return result


