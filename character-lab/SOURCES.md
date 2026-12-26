# 기획과 기술 참고 자료

## 선택형 독서와 콘텐츠 제작

- [작품과 판본](books/README.md)은 두 작품의 각색 범위와 원문 출처, 인용 절차를 설명합니다. [팀 자산 목록](web/art/README.md)은 독서 화면에 반영한 영상과 이미지, 글꼴의 출처입니다.
- [Neo4j의 그래프 개념](https://neo4j.com/docs/getting-started/appendix/graphdb-concepts/)과 [SQLite의 사용 조건](https://www.sqlite.org/whentouse.html)을 참고했습니다. 이 모듈의 제한과 선택 근거는 [저장과 검색의 선택](README.md#저장과-검색의-선택)에 정리했습니다.
- [Ollama 구조화 출력](https://docs.ollama.com/capabilities/structured-outputs)을 참고해 기획, 집필, 검토에서 사용하는 출력 형식을 나누었습니다.

## 이전 기획과 검토 기록 | 2026-12-18

아래 내용은 초기 편집 도구의 설계 기록입니다. 현재 원고와 판본, 화면 자산의 범위는 위 문서를 따릅니다.

기능은 공식 안내를 기준으로 비교했다. 비용은 이 로컬 도구에 적용하는 상대적 개발 부담이다. 직접 비교 실험이나 타사 내부 구현 추정치가 아니다.

## 품질 관리 자료

2026년 12월 26일 확인. 외부 자료에서 참고한 방법과 이 저장소에서 정한 규칙을 구분한다. 점수와 역할, 검토량과 보존 기간은 이 로컬 모듈의 설정이다.

- [AI Hub 데이터 품질관리 가이드 v4.0 발간 안내](https://www.aihub.or.kr/aihubnews/qlityguidance/view.do?currMenu=131&nttSn=10523&pageIndex=1&searchCondition=&searchKeyword=&topMenu=103)와 [Hugging Face 데이터 카드](https://huggingface.co/docs/hub/datasets-cards). 원자료, 용도와 한계를 분리해 기록했다.
- [ACL 중복 데이터 연구](https://aclanthology.org/2022.acl-long.577/). 같은 질문의 변형을 묶고, 다른 질문에 붙은 동일 응답은 원인을 추적할 수 있도록 남겼다.
- [검토자 간 불일치 조정](https://aclanthology.org/2021.humeval-1.15/). 독립 원판정에 이어 별도 조정자와 결정 사유를 기록한다.
- [τ-bench](https://arxiv.org/abs/2406.12045)와 [Anthropic 에이전트 평가 안내](https://www.anthropic.com/research/demystifying-evals-for-ai-agents). 가상 도구의 처리 단계와 실제 저장 상태, 응답을 분리했다. 외부 벤치마크는 실행하지 않았다.
- [GOV.UK 관찰 조사](https://www.gov.uk/service-manual/user-research/using-moderated-usability-testing)와 [OpenTelemetry 민감정보 관리](https://opentelemetry.io/docs/security/handling-sensitive-data/). 참여자의 행동과 해석을 구별하고 운영 기록에서 대화 원문을 제외했다.

## 원작과 권리

[제인 오스틴 원문](https://www.gutenberg.org/files/1342/1342-h/1342-h.htm) HTML SHA256 89d7fe7e4a048b7d3549aa95eb84275d9f55fd4ccc4bb847c443c35eec45fcf8. [작품 정보](https://www.gutenberg.org/ebooks/1342)상 미국 퍼블릭 도메인, 1817년 사망한 작가의 원작은 [한국 저작권법 제39조](https://www.law.go.kr/lsLinkCommonInfo.do?lsJoLnkSeq=1029475235)의 일반 기간도 지났다. 원문 사건에서 한국어로 새로 썼다. 당시 모듈에 현대 번역문, 판본 삽화, 팀 영상과 캐릭터, 타사 코드나 원문 파일은 포함하지 않았다. 단편 인용은 기존 재현 증거다. 팀과 Firstory 공개 저장소에서 별도 재배포 라이선스를 확인하지 못했다.

## 독자와 편집자의 판단

- [byUs 오리지널과 팬](https://help.naver.com/service/5635/contents/25334?lang=ko). 공식 서사와 감정 스탯, 이용자가 인물 성격을 남기고 배경을 바꾸는 팬 스토리. 중간 비용. 공식 사건과 가상 대화 기억을 분리했다. 출시 전 PD에게 원작과 바꾼 부분을 보여 줄 수 있다.
- [Character.AI](https://book.character.ai/character-guide/advanced-creation/dialog-definitions.md). 예시 대화로 행동과 말투를 설명한다. 낮음. 동일한 네 질문에 대한 서로 다른 판단과 반례를 기록했다.
- [AI Dungeon](https://play.aidungeon.com/whats-new/patch/patch%3A241). 추가 맥락에 연관 Story Card를 쓴다. 중간. 독자가 단어를 먼저 말해도 인물과 사건에 허용된 지식만 고른다. 범용 검색은 넣지 않았다.
- [제타](https://zeta-ai.io/ko/announcements/2047). 대화 예시를 프로필에서 확인하는 경험. 낮음. 첫 문장만으로 화자가 드러나는지 이름을 가리고 확인한다.
- [크랙](https://help.crack.wrtn.ai/guide/user/tutorial/story/6). 키워드북과 별도로 [스탯](https://help.crack.wrtn.ai/guide/user/tutorial/story/4)을 설정한다. 중간. 정해진 질문과 감정 변화를 묶고 친밀해져도 결말은 열지 않는다.
- [NovelAI](https://docs.novelai.net/text/lorebook.html/). 키에 따라 컨텍스트에 넣을 자료를 지정한다. 중간. 고유명사보다 현재 장의 관찰과 전언을 우선한다.
- [Inworld](https://docs.inworld.ai/character-studio-deprecation). 기존 Character Studio는 종료되었고 Portal과 Agent Runtime으로 이관됐다. 런타임 교체 비용은 높다. 인물 자료와 생성기만 분리하고 SDK는 도입하지 않았다.
- [ink](https://github.com/inkle/ink/blob/master/Documentation/WritingWithInk.md). 선택과 합류를 구성한다. 중간. 합류 전에 경로마다 다른 한마디를 두고 다음 장에서 선택을 회상한다.
- [Twine](https://twinery.org/cookbook/introduction/passages.html). passage 단위의 구성. 낮음. 편집자는 사건과 합류 사이의 대사를 눌러 바꿀 수 있다. 앞뒤 맥락을 남기고 한 문장만 다시 검토한다.

## Firstory 독해

[고정 버전](https://github.com/FirstoryAI/AI_worker/tree/f8ba67d16d9cbd32a5d3d130c07ae1f8f876ca13). ARCHITECTURE, OVERVIEW, EVIDENCE는 설계와 근거의 강도를 나눈다. 코드 graph.py는 폼과 인터뷰 문답을 반복하고 요약과 확인을 거쳐 설계, 집필, 윤문으로 간다. 독서 가이드에서 삽화와 음성으로 갈라지고 안전 검사까지 기다려 렌더한 뒤 부모가 검토한다. 단순히 순서대로 API를 연결하는 과정으로 보지 않았다.

schemas.py의 설계와 페이지, 수정 스키마 및 state.py의 맥락, 인터뷰 기록, 비용을 참고했다. nodes/story.py는 전략별 추가 지시와 장면 변경을 구분하며 페이지 번호의 중복이나 존재하지 않는 번호를 거부한다. 그림 프롬프트와 등장인물 변경으로 삽화 수정 범위를 판정한다. prompts의 페르소나, 아크, 전략을 확인했다. nodes/safety.py는 완성 원고와 제목을 묶어 판정하고 입력과 출력의 민감도 처리가 다르다. compare_variants.py는 동일 입력과 인터뷰 요약을 사용해 단계를 저장하고 비교한다. story_form_check.py는 예시 이름 잔존, 조사 등을 점검한다. safety_eval.py는 별도 사례를 실행한다. 코드를 복제하거나 이 서비스의 성능을 시험하지 않았다.

이 프로젝트는 부모 인터뷰 대신 근거 장과 관찰 범위를 먼저 고정한다. 인물별 대사 수정은 사건, 인물, 선택 번호를 키로 삼는다. 화자와 앞뒤 대사의 변화, 경로 및 이미지 표정을 검토한다. 단일 수정 이후 모든 시점의 정적 그래프를 재검사한다. 긴 동화 전체 재생성이나 에이전트 오케스트레이션은 불필요했다.

## 논문에서 가져온 질문

- [TimeChara](https://aclanthology.org/2024.findings-acl.197/)와 [RoleFact](https://aclanthology.org/2024.findings-emnlp.846/). 누가 언제 무엇을 알 수 있는지 분리한다. 주체가 잘못된 답과 미래 사실의 노출을 각각 기록한다.
- [CharacterEval](https://aclanthology.org/2024.acl-long.638/). 역할 수행의 여러 차원을 나눈다. 한국어 말투 평가는 자체 기준이고 논문 점수와 교환할 수 없다.
- [STORY2GAME](https://arxiv.org/abs/2505.03547), [DOC](https://aclanthology.org/2023.acl-long.190/), [Re3](https://aclanthology.org/2022.emnlp-main.296/). 계획, 상태, 문장, 재검토를 분리한다. 공간을 만들기보다 사건의 순서와 합류를 제약한다.
- [Generative Agents](https://arxiv.org/abs/2304.03442). 인물별 기억을 분리하고 선택적으로 불러온다. 여기서는 최근 기록과 신뢰 합계를 사용하며 유사도 검색이나 반성 에이전트는 구현하지 않았다.

## 출시 전 전달물 제안

기획자는 근거 장과 허용한 각색, 상대에 따른 말투와 금지선을 적는다. PD와 논의할 때는 바로 앞 대사, 이용자 질문, 생성 결과, 기대와 사유, 수정 후 다음 대사까지 한 묶음으로 본다. 개발자는 인물 ID, 시점, 버전, 당시 경로와 재현 여부를 확인한다. 이미지 담당자는 표정과 공개 시점, 권리 범위를 확인한다. 실제 회사 내부 절차가 아닌 협업 제안이다.

## 편집 및 독서 흐름 보강에 참고한 자료

- [Anthropic, Building effective agents](https://www.anthropic.com/research/building-effective-agents)와 [LangGraph 워크플로](https://docs.langchain.com/oss/python/langgraph/workflows-agents)에서 단계별 분기와 평가 후 재작성 패턴을 참고했다. 구현은 Python 표준 라이브러리를 사용한다.
- [Ollama 구조화 출력](https://docs.ollama.com/capabilities/structured-outputs)과 [로컬 모델 목록](https://docs.ollama.com/api/tags)을 기준으로 역할별 반환 형식과 모델 식별값을 다룬다.
- [TimeChara](https://aclanthology.org/2024.findings-acl.197/)와 [RoleLLM](https://aclanthology.org/2024.findings-acl.878/)에서 캐릭터가 특정 시점에 아는 범위와 발화 방식을 구분하는 관점을 참고했다.
- [SQLite 트랜잭션](https://www.sqlite.org/lang_transaction.html)과 [Unicode 정규화](https://www.unicode.org/reports/tr15/)를 저장과 한글 비교에 참고했다.
