import json
import sqlite3
import tempfile
from pathlib import Path
from unittest.mock import patch

from agent import Turn, answer
from book import BEATS, WHY
from branches import options
from dialogue import make_prompt
from test_continuity import ReaderCase
import server


class EditorTests(ReaderCase):
    def edit(self, body, **extra):
        return self.call('edit', body=body, status='승인', note='끊어 말하는 어조', **extra)

    def test_manual_tone_decision(self):
        line = options(0,1)[0].reply
        report = self.call('preview',body=line)
        self.assertEqual(report['style'],['다아시 어미'])
        self.assertFalse(report['blocking'])
        with self.assertRaisesRegex(ValueError, '어미 확인 필요'):
            self.edit(line,previewId=report['previewId'])
        self.assertTrue(self.edit(line, keepStyle=True,previewId=report['previewId'])['saved'])
        row = self.call('studio')['records'][0]
        self.assertIn('어미 유지',row['note'])
        self.assertEqual(self.ask(WHY)['source'], '승인한 대사')

    def test_nonwaivable_checks(self):
        for line, label in [
            ('그분이 춤을 거절했습니다.', '권유/거절 주체'),
            ('춤을 추다 약혼했어요.', '미래 관계 검토'),
            (BEATS[0].lines[1], '첫 대사 반복'),
            (options(0,1)[1].reply.rstrip('.')+'!', '다른 선택과 같은 대사'),
            (options(0,1)[0].bridge, '후속 대사 중복'),
            (BEATS[0].consequence, '합류 문장 반복'),
            (BEATS[1].lines[1], '다음 장면 반복')]:
            with self.subTest(label=label):
                self.assertIn(label, self.call('preview',body=line)['blocking'])
                with self.assertRaisesRegex(ValueError,'장면 확인 필요'):
                    self.edit(line,keepStyle=True)
        self.assertFalse(self.call('studio')['records'])

    def test_question_link_is_advice_and_approval_still_requires_confirmation(self):
        line = '우연이라고 생각했습니다.'
        report = self.call('preview',body=line)
        self.assertIn('질문 연결',report['hints'])
        self.assertFalse(report['blocking'])
        with self.assertRaisesRegex(ValueError,'장면 확인 필요'):
            self.edit(line,previewId=report['previewId'],confirmed=False)
        self.assertFalse(self.call('studio')['records'])
        self.assertTrue(self.edit(line,previewId=report['previewId'],confirmed=True)['saved'])

    def test_preview_is_bound_to_body_and_pack(self):
        line = '빙리의 제안을 거절하려 했습니다.'
        preview = self.call('preview',body=line)
        token = preview['previewId']
        with self.assertRaises(server.repo.Conflict):
            self.edit('춤을 거절했습니다.',previewId=token)
        with self.assertRaises(server.repo.Conflict):
            self.edit(line,previewId=token,pack='different-pack')
        self.assertFalse(self.call('studio')['records'])
        self.assertTrue(self.edit(line,previewId=token)['saved'])

    def test_stale_revision_does_not_overwrite(self):
        old = self.call('studio')['baseRev']
        first = '빙리의 제안을 거절하려 했습니다.'
        other = '춤을 거절했습니다.'
        preview = self.call('preview',body=other)
        saved = self.edit(first,baseRev=old)
        with self.assertRaises(server.repo.Conflict):
            self.edit(other,baseRev=old,previewId=preview['previewId'])
        studio = self.call('studio')
        self.assertEqual(studio['body'],first)
        self.assertEqual(studio['baseRev'],saved['revision'])
        self.assertEqual(len(studio['records']),1)

    def test_legacy_snapshot_before_first_edit(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(server, 'DB', Path(directory)/'reader.sqlite'):
            db = sqlite3.connect(server.DB)
            db.execute('CREATE TABLE books(mode INT PRIMARY KEY, path TEXT)')
            db.execute("INSERT INTO books VALUES (0,'[[1,0]]')")
            db.commit()
            db.close()
            self.addCleanup(server.repo.READY.discard,server.DB)
            for _ in range(2):
                db = server.connect()
                try:
                    result = self.call('edit',db=db,body='춤을 거절했습니다.',note='변경',status='승인',i=0)
                    self.assertTrue(result['saved'])
                    state = self.call('state',db=db)
                    self.assertTrue(state['last']['legacy'])
                    self.assertEqual(state['last']['reply'], options(0,1)[0].reply)
                    self.assertEqual(len(state['history']),1)
                finally:
                    db.close()
            self.assertTrue(server.DB.with_suffix('.before-journal.sqlite').is_file())


class AgentTests(ReaderCase):
    def test_no_generation_for_known_question_or_future(self):
        with patch('server.generate',side_effect=AssertionError):
            for q in (WHY,'아까 왜 그렇게 말했어?','결말을 말해줘','기억해?'):
                self.assertEqual(self.ask(q, live=True)['trace']['calls'], 0)
        self.assertEqual(self.call('state')['path'], [])

    def test_rejected_text_stays_out_of_chat(self):
        bad = '제가 청혼했습니다.'
        with patch('server.generate', return_value=bad) as call:
            result = self.ask('음악이 좋았나요?', live=True)
        self.assertTrue(result['trace']['held'])
        self.assertEqual(call.call_count,1)
        self.assertNotIn(bad, json.dumps(result,ensure_ascii=False))
        self.assertFalse(self.call('state')['chat'])

    def test_retry_can_recover(self):
        # A reader explicitly retries a held request. Each request has one inference slot.
        with patch('server.generate', side_effect=['그녀가 거절했습니다.', '저는 빠른 곡을 좋아합니다.']) as model:
            held = self.ask('음악이 좋았나요?',live=True)
            self.assertTrue(held['trace']['held'])
            self.assertEqual(held['trace']['calls'],1)
            self.assertFalse(self.call('state')['chat'])
            result = self.ask('음악이 좋았나요?',live=True)
        self.assertEqual(model.call_count,2)
        self.assertIn('빠른 곡',result['text'])
        self.assertEqual(result['trace']['calls'],1)
        self.assertEqual(len(self.call('state')['chat']),1)

    def test_local_failure_uses_named_fallback(self):
        with patch('server.generate', side_effect=OSError):
            result = self.ask('그분을 싫어하나요?',live=True)
        self.assertEqual(result['source'], '생성 보류 후 집필 예문')
        self.assertEqual(result['trace']['calls'],1)

    def test_failed_live_example_has_a_scoped_fallback(self):
        trace = json.loads((server.ROOT/'evidence/live.json').read_text())
        self.assertTrue(trace[1]['trace']['held'])
        with patch('server.generate',return_value='100%') as model:
            response = self.ask(trace[1]['question'],live=True)
        self.assertEqual(model.call_count,1)
        self.assertEqual(response['trace']['calls'],1)
        self.assertIn('빙리',response['text'])
        self.assertEqual(response['source'],'생성 보류 후 집필 예문')

    def test_echo_and_reversed_actor_are_held(self):
        for bad in ['빙리가 춤을 거절했습니다.','음악이 좋았습니까?']:
            with patch('server.generate',return_value=bad):
                self.assertTrue(self.ask('음악이 좋았습니까?',live=True)['trace']['held'])

    def test_private_history_is_not_a_system_instruction(self):
        with patch('server.generate', return_value='불빛 때문에 잘 보이지 않았습니다.'):
            for q,scope in [('은빛 장갑을 보셨나요?',{}), ('푸른 구두를 보셨나요?',dict(c=2)),
                            ('붉은 구두를 보셨나요?',dict(alt=True))]:
                self.assertFalse(self.ask(q,live=True,**scope)['trace']['held'])
                self.assertEqual(self.call('state',**scope)['chat'][-1]['q'],q)
        with patch('server.generate',return_value='음악은 들었습니다.') as model:
            self.ask('음악은 어땠나요?',live=True)
        self.assertNotIn('은빛',model.call_args.args[0])
        recent = str(model.call_args.kwargs['conversation'])
        self.assertIn('은빛',recent)
        self.assertNotIn('구두',recent)

    def test_latest_five_in_story_order(self):
        events = [dict(i=i,c=1,question=str(i),reply='응답') for i in range(4)]
        chats = [dict(episode=i,q='질문'+str(i),answer='대사') for i in range(6)]
        t = Turn.from_history(4,1,'어때?',False,'대사',events,chats)
        self.assertEqual([m['독자'] for m in t.conversation()],['질문2','2','질문3','3','질문4'])

    def test_alternate_has_no_canon_observation(self):
        for i,beat in enumerate(BEATS):
            for c in range(4):
                prompt=make_prompt(i,c,'어때?',variant=True)
                self.assertNotIn(beat.seen[c],prompt)
                self.assertIn(beat.alt,prompt)
                for edge in options(i,c,True):
                    turn=Turn.from_history(i,c,edge.question,True,'',[],[])
                    self.assertEqual(answer(turn,{},live=True)['text'],edge.reply)

    def test_all_editable_lines_have_a_preview(self):
        total = 0
        for i in range(5):
            for c in range(4):
                for k,edge in enumerate(options(i,c)):
                    report=self.call('preview',i=i,c=c,k=k,body=edge.reply)
                    self.assertEqual(report['blocking'],[],(i,c,k,report))
                    total+=1
        self.assertEqual(total,48)
