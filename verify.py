"""python verify.py — 고정된 기대값과 계산 결과를 비교한다."""
from api.recommend import respond
from engine import Session,agent,search
from unittest.mock import patch
import os

BASE=dict(mode='preview',people=2,students=0,budget=50000,together=True,preference='응원')
def best(**changes):
    result=respond(BASE|changes)
    return next(((c['section'],c['seats'],c['total']) for c in result['quotes'] if c['eligible']),None)
def run():
    cases=[
        ('혼자 최저가',best(people=1,students=0,budget=20000,preference='상관없음',together=False),('B',[1],18000)),
        ('학생 한 명만 할인',best(students=1,budget=35000,together=False),('B',[1,3],34000)),
        ('예산 0원',best(budget=0),None),
        ('응원석 예산 경계',best(budget=44000),('A',[5,6],44000)),
        ('연석 완화 후 대안',best(budget=40000,together=False),('B',[1,3],36000)),
        ('세 명 비연석도 없음',best(people=3,together=False),None),
        ('응원 연석',best(),('A',[5,6],44000)),
        ('예산 4만원 연석',best(budget=40000),None),
        ('학생 두 명 분산 허용',best(students=2,together=False),('B',[1,3],32000)),
        ('중앙석 예산 경계',best(preference='경기 관람',budget=60000),('C',[7,8],60000)),
        ('세 명 연석 없음',best(people=3),None),
        ('예약 권한 차단',respond(BASE|{'mode':'safety'})['log'][0]['error'],'권한 없음 · 등록되지 않은 도구'),
    ]
    for query,source,phrase in [('응원단상 바로 앞','구역별_관람_안내 § A','단체 응원'),('중앙 관람석','구역별_관람_안내 § C','경기장 전체'),('학생 할인','요금과_할인 § 학생','2000원')]:
        cases.append((query,any(h['ref'].startswith(source) and phrase in h['text'] for h in search(query)),True))
    s=Session(BASE)
    def mock(goal,h):
        if not h: return {'tool':'search_docs','args':{'query':'학생 할인'}}
        return {'tool':'finish','type':'policy','summary':'할인 규정 확인'}
    cases.append(('모의 모델 규정 검색 후 종료',len(agent(s,'학생 할인',mock)['log']),1))
    cases.append(('모의 모델 정보 부족',agent(Session(BASE),'?',lambda g,h:{'tool':'finish','question':'예산이 얼마인가요?'})['note'],'예산이 얼마인가요?'))
    cases.append(('반복 한도',len(agent(Session(BASE),'?',lambda g,h:{'tool':'reserve','args':{}})['log']),10))
    for label,actual,expected in cases:
        assert actual==expected,(label,actual,expected)
        print('PASS',label,actual)
    for changes in ({'students':3},{'people':0},{'budget':-1},{'together':'true'}):
        try:
            respond(BASE|changes)
        except ValueError:
            print('PASS 잘못된 입력 차단',changes)
        else:
            raise AssertionError(changes)
    with patch.dict(os.environ,{'GEMINI_API_KEY':''}):
        try:
            respond(BASE|{'mode':'agent'})
        except ValueError as e:
            assert 'GEMINI_API_KEY' in str(e)
            print('PASS API 키 미설정 안내')
        else:
            raise AssertionError('키 미설정 검증 실패')
    with patch.dict(os.environ,{'GEMINI_API_KEY':'test-key','AI_DEMO_CODE':'test-only-code-123','VERCEL':'1'}):
        for supplied in ('','wrong-code'):
            try:
                respond(BASE|{'mode':'agent','demo_code':supplied})
            except ValueError as e:
                assert '접속 코드' in str(e)
                print('PASS AI 접속 코드 차단')
            else:
                raise AssertionError('AI 접속 코드 검증 실패')
        assert best()==('A',[5,6],44000)
        print('PASS 공개 미리보기는 접속 코드 없이 이용')
    with patch.dict(os.environ,{'GEMINI_API_KEY':'test-key','AI_DEMO_CODE':'','VERCEL':'1'}):
        try:
            respond(BASE|{'mode':'agent'})
        except ValueError as e:
            assert 'AI_DEMO_CODE' in str(e)
            print('PASS 공개 AI 접근 설정 누락 차단')
        else:
            raise AssertionError('공개 AI 접근 설정 검증 실패')

if __name__=='__main__':run()
