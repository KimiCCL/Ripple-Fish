import time
import unittest
from dialogue import Context, Dialogue, clean, valid, glossary, speech_parts

class FakeDecoder:
    ready=True
    result="I'll go with coffee."
    def ask(self,text,terms,previous,seconds):
        self.previous=previous
        self.seconds=seconds
        return self.result

class ConversationTests(unittest.TestCase):
    def test_context(self):
        m=FakeDecoder()
        d=Dialogue('casual',m,{}, {})
        d.history.add('对方','Would you like tea or coffee?')
        out=d.translate('那就第二个吧',time.monotonic(),lambda x:'',lambda x:'fallback')
        self.assertIn('tea or coffee',m.previous)
        self.assertEqual(out,m.result)
        self.assertTrue(0<m.seconds<=3.3)
        self.assertIn('第二个',d.history.previous(time.monotonic()))
        d.history.reset()
        self.assertEqual('',d.history.previous(time.monotonic()))

    def test_expiry(self):
        h=Context()
        for n in range(5):h.add('我',str(n),n)
        self.assertEqual(h.previous(3),'我：2\n我：3')
        self.assertEqual(h.previous(80),'')
        h.reset()
        h.add('我','old',5)
        self.assertEqual(h.previous(6),'')

    def test_precedence(self):
        d=Dialogue('casual',None,{}, {})
        self.assertEqual('custom',d.translate('hello',time.monotonic(),lambda x:'custom',lambda x:'fallback'))
        self.assertEqual('fallback',d.translate('今天天气不错',time.monotonic(),lambda x:'',lambda x:'fallback'))

    def test_invalid_results(self):
        for output in ['','中文','Translation: yes','It costs 30 dollars.',"It's not 40."]:
            self.assertFalse(valid('不是30美元',output,[]))
        self.assertTrue(valid('不是30美元',"It's not $30.",[]))
        m=FakeDecoder()
        m.result="Send it to him."
        d=Dialogue('work',m,{}, {})
        self.assertEqual('fallback',d.translate('别发给他',time.monotonic(),lambda x:'',lambda x:'fallback'))

    def test_terminology(self):
        self.assertEqual(glossary('他的狼群蓝图',{},dict(狼群='Wolfpack')),[('狼群蓝图','Wolfpack Blueprint')])
        self.assertFalse(valid('他想要狼群蓝图','He wants it.',[('狼群蓝图','Wolfpack Blueprint')]))

    def test_delivery(self):
        line="I just wanted to take a nap, but I slept until noon."
        parts=list(speech_parts(line))
        self.assertEqual(len(parts),2)
        self.assertEqual(' '.join(parts),line)
        self.assertEqual(clean('本来指小米一会没想到睡着了'),'本来只想眯一会没想到睡着了')
        self.assertEqual(clean('只想抿会儿结果睡着了'),'只想眯会儿结果睡着了')
        self.assertEqual(clean('我说的是指小米手机'),'我说的是指小米手机')

    def test_repairs(self):
        self.assertEqual(clean('嗯我觉得我觉得有点贵'),'我觉得有点贵')
        self.assertEqual(clean('我不是不想去就是没空'),'我其实想去，只是没空')
        self.assertEqual(clean('我刚说错了是明天'),'抱歉我说错了，是明天')
        self.assertEqual(clean('嗯'),'嗯')
        self.assertEqual(clean('不是明天'),'不是明天')

if __name__=='__main__':unittest.main()
