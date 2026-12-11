"""가상 좌석 데이터와 문서에서만 답을 만드는 읽기 전용 도구."""
from pathlib import Path
from functools import lru_cache
import re
from unicodedata import normalize
import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
TOOLS = {
    'search_docs': 'query: 검색어. 검색된 문단의 ref, text를 확인한다.',
    'find_seats': 'sections: A,B,C 중 하나 이상의 배열. 지정한 구역에서 조건에 맞는 빈 좌석을 찾는다.',
    'price_seats': '인자 없음. 찾은 좌석에 검색한 요금 근거와 입력 조건을 적용한다.',
    'draw_chart': '인자 없음. 계산한 후보 총액과 예산을 비교한다.',
}
def integer(v, lo, hi):
    if type(v) is not int or not lo <= v <= hi:
        raise ValueError('숫자 입력 범위를 확인해 주세요.')
    return v

def bigrams(text):
    terms = re.findall(r'[가-힣]{2,}|[ABC]|\d+', text)
    return {word[i:i+2] for word in terms for i in range(max(1, len(word)-1))}


@lru_cache(maxsize=1)
def document_index():
    entries = []
    for path in sorted((ROOT / 'docs').glob('*.md')):
        document_name = normalize('NFC', path.stem)
        for section in path.read_text(encoding='utf-8').split('\n## ')[1:]:
            title, body = section.strip().split('\n', 1)
            hit = {'ref': document_name + ' § ' + title, 'text': body}
            entries.append((bigrams(title + ' ' + body), hit))
    return entries


def search(query):
    terms = bigrams(query)
    hits = [(len(terms & words), hit) for words, hit in document_index()]
    hits.sort(key=lambda item: -item[0])
    return [hit for score, hit in hits if score > 0][:3]


class Session:
    def __init__(self, form):
        self.n = integer(form['people'],1,6)
        self.budget = integer(form['budget'],0,1000000)
        self.students = integer(form['students'],0,self.n)
        self.pref = form['preference']
        if self.pref not in ('응원','경기 관람','상관없음'): raise ValueError('관람 분위기를 선택해 주세요.')
        if type(form['together']) is not bool: raise ValueError('연석 조건을 확인해 주세요.')
        self.together = form['together']
        self.docs, self.log = {}, []
        self.found, self.quotes, self.chart = None, None, []
        self.data = pd.read_csv(ROOT/'data/seats.csv')
    def call(self,name,args):
        try:
            if name not in TOOLS: raise ValueError('권한 없음 · 등록되지 않은 도구')
            if not isinstance(args,dict): raise ValueError('도구 입력 형식 오류')
            value = getattr(self,name)(**args)
            self.log.append({'tool':name,'args':args,'result':value})
            return value
        except (ValueError,TypeError,KeyError) as e:
            self.log.append({'tool':name,'error':str(e)[:120]})
            return {'error':str(e)[:120]}
    def search_docs(self,query):
        if not isinstance(query,str) or not 1<=len(query)<=180: raise ValueError('검색어 길이 오류')
        hits=search(query)
        self.docs.update({h['ref']:h['text'] for h in hits})
        return hits
    def find_seats(self,sections):
        if not isinstance(sections,list) or not sections or any(s not in ('A','B','C') for s in sections): raise ValueError('구역 입력 오류')
        candidates=[]
        available=self.data.query('available == 1')
        for (s,b,r),group in available[available.section.isin(sections)].groupby(['section','block','row']):
            group=group.sort_values('seat')
            for i in range(len(group)-self.n+1):
                part=group.iloc[i:i+self.n]
                nums=part.seat.tolist()
                if self.together and not np.all(np.diff(nums)==1): continue
                candidates.append(dict(section=s,block=b,row=int(r),seats=nums,base=int(part.price.sum())))
        self.found=candidates
        self.quotes,self.chart=None,[]
        return candidates
    def price_seats(self):
        if self.found is None: raise ValueError('먼저 좌석을 검색하세요.')
        rate_ref='요금과_할인 § 학생 할인'
        general='요금과_할인 § 일반 요금'
        if general not in self.docs: raise ValueError('일반 요금 문서를 검색하세요.')
        discount_section,amount=None,0
        if self.students:
            rule=re.search(r'([ABC])구역에서 본인 좌석 한 장당 (\d+)원',self.docs.get(rate_ref,''))
            if not rule: raise ValueError('학생 할인 문서 근거를 확인하세요.')
            discount_section,amount=rule[1],int(rule[2])
        quotes=[]
        for c in self.found:
            refs=[k for k in self.docs if k.startswith('구역별_관람_안내 § '+c['section']+' ')]
            if not refs: raise ValueError(c['section']+' 구역 안내를 검색하세요.')
            body=self.docs[refs[0]]
            cheering = '응원단상 바로 앞' in body or '응원단상 옆' in body
            preferences = {'응원': cheering, '경기 관람': '경기에 집중' in body, '상관없음': True}
            matches = preferences[self.pref]
            total=c['base']-(amount*self.students if c['section']==discount_section else 0)
            quotes.append(dict(**c,total=total,eligible=matches and total<=self.budget,match=matches,refs=refs+[general]+([rate_ref] if self.students else [])))
        self.quotes=sorted(quotes,key=lambda c:(not c['eligible'],not c['match'],c['total'],c['seats']))
        return self.quotes
    def draw_chart(self):
        if self.quotes is None: raise ValueError('먼저 요금을 계산하세요.')
        self.chart=[{'label':c['block']+' '+','.join(map(str,c['seats']))+'번','total':c['total'],'budget':self.budget} for c in self.quotes]
        return self.chart
    def output(self,note=''):
        return dict(note=note,quotes=self.quotes,chart=self.chart,docs=self.docs,log=self.log)

def preview(s):
    for q in ('일반 요금 학생 할인','응원단상 중앙 관람석'): s.call('search_docs',{'query':q})
    s.call('find_seats',{'sections':['A','B','C']})
    s.call('price_seats',{})
    s.call('draw_chart',{})
    return s.output('입력 조건으로 계산한 좌석 미리보기입니다.')

def agent(s,goal,decide):
    history=[]
    for step in range(10):
        action=decide(goal,history)
        if not isinstance(action,dict): raise ValueError('모델 응답 형식 오류')
        name=action.get('tool','')
        if name=='finish':
            if s.quotes is None and not action.get('question') and s.found!=[] and not (s.docs and action.get('type')=='policy'):
                history.append({'error':'추천 전 좌석과 가격 확인 또는 필요한 확인 질문을 제시하세요.'})
                continue
            return s.output(str(action.get('question') or action.get('summary',''))[:500])
        result=s.call(name,action.get('args',{}))
        history.append({'action':action,'observation':result})
    return s.output('단계 한도에 도달했습니다. 완료된 계산만 표시합니다.')
