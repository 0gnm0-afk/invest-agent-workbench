"""합성 시험: 실제 텔레그램에 붙지 않는다. 실행: python -B test_collector.py"""
import asyncio
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import tempfile
import unittest

import collector as c

KST = c.KST
NOW = datetime(2026, 11, 29, 9, 0, tzinfo=KST)


class Ent:  # 채널 엔티티
    def __init__(self, id, broadcast=True, username=None):
        self.id, self.broadcast, self.username = id, broadcast, username


class Dialog:
    def __init__(self, entity, title, is_channel=True):
        self.entity, self.title, self.is_channel = entity, title, is_channel


class Photo:
    sizes = [type('S', (), {'size': 1200})()]


class MessageMediaPhoto:
    photo = Photo()


class Attr:
    def __init__(self, name):
        self.file_name = name


class MessageMediaDocument:
    def __init__(self):
        self.document = type('D', (), {'mime_type': 'application/pdf', 'size': 999, 'attributes': [Attr('r.pdf')]})()


class Msg:
    def __init__(self, id, date, text='', media=None):
        self.id, self.date, self.message, self.media = id, date, text, media
        self.edit_date = self.fwd_from = self.reply_to = self.grouped_id = None
        self.entities, self.views, self.forwards = [], 10, 0


class FloodWaitError(Exception):
    def __init__(self, seconds):
        self.seconds = seconds


class FakeClient:
    def __init__(self, store, dialogs, flood=None):
        self.store, self.dialogs, self.flood, self.calls = store, dialogs, flood or {}, []
        self.read_marks = []

    async def iter_dialogs(self, **kw):
        for d in self.dialogs:
            yield d

    async def iter_messages(self, entity, min_id=None, offset_date=None, reverse=False, wait_time=None):
        self.calls.append((entity.id, min_id, offset_date))
        if entity.id in self.flood:
            raise FloodWaitError(self.flood[entity.id])
        rows = sorted(self.store.get(entity.id, []), key=lambda m: m.id)
        for m in rows:
            if min_id is not None and m.id <= min_id:
                continue
            if offset_date is not None and m.date <= offset_date:
                continue
            yield m

    async def send_read_acknowledge(self, entity, max_id=None):
        self.read_marks.append((entity.id, max_id))

    async def download_media(self, message, file=None):
        return b'\xff\xd8jpegbytes'


def cfg_for(root):
    return {'data_root': Path(root), 'backfill_days': 30, 'photo_max_bytes': 10_000_000,
            'flood_wait_max_seconds': 60, 'pause_between_channels_seconds': 0, 'exclude_channel_ids': []}


def run(client, cfg, **kw):
    summary, log = asyncio.run(c.run_collection(client, cfg, now=kw.pop('now', NOW), **kw))
    if not kw.get('dry_run'):
        c.save_run_log(summary, log, {})
    return summary


def lines(root):
    out = []
    for f in Path(root).glob('[0-9]*/*.jsonl'):
        out += [json.loads(x) for x in f.read_text(encoding='utf-8').splitlines()]
    return out


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cfg = cfg_for(self.root)
        old = NOW - timedelta(days=40)
        recent = NOW - timedelta(days=1)
        long_text = '가' * 5000
        self.store = {
            1: [Msg(1, old, 'old'), Msg(2, recent, long_text), Msg(3, recent, '사진', MessageMediaPhoto()),
                Msg(4, recent, 'pdf', MessageMediaDocument())],
            2: [Msg(10, recent, '같은  글'), Msg(11, recent, '같은 글')],
        }
        self.dialogs = [Dialog(Ent(1), 'A'), Dialog(Ent(2), 'B'),
                        Dialog(Ent(3, broadcast=False), 'group'), Dialog(Ent(4), 'dm', is_channel=False)]

    def tearDown(self):
        self.tmp.cleanup()

    def client(self, **kw):
        return FakeClient(self.store, self.dialogs, **kw)

    def test_backfill_full_text_media_and_hash(self):
        s = run(self.client(), self.cfg)
        self.assertEqual(s['channels'], 2)  # 그룹·DM 제외(R-03)
        rows = lines(self.root)
        ids = sorted(r['message_id'] for r in rows)
        self.assertEqual(ids, [2, 3, 4, 10, 11])  # 30일 이전 글 제외(R-05)
        by = {r['message_id']: r for r in rows}
        self.assertEqual(len(by[2]['text']), 5000)  # 자르지 않음(R-06)
        self.assertEqual(by[3]['photo_path'], 'media/3.jpg')
        self.assertTrue((self.root / '1' / 'media' / '3.jpg').is_file())  # 사진 저장(R-07)
        self.assertEqual(by[4]['media']['kind'], 'document')
        self.assertFalse(list((self.root / '1').glob('media/4*')))  # PDF 받지 않음
        self.assertEqual(by[10]['text_sha256'], by[11]['text_sha256'])  # 공백 정리 해시
        self.assertEqual(s['new_messages'], len(rows))  # 실행 기록 합계 = 줄 수(R-09)
        self.assertFalse(list(self.root.rglob('*.partial')))

    def test_incremental_and_second_run_empty(self):
        run(self.client(), self.cfg)
        s2 = run(self.client(), self.cfg, now=NOW + timedelta(hours=4))
        self.assertEqual(s2['new_messages'], 0)  # R-04
        self.store[1].append(Msg(5, NOW + timedelta(hours=5), 'new'))
        s3 = run(self.client(), self.cfg, now=NOW + timedelta(hours=12))
        self.assertEqual(s3['new_messages'], 1)
        ids = [r['message_id'] for r in lines(self.root) if r['channel_id'] == 1]
        self.assertEqual(sorted(ids), [2, 3, 4, 5])  # 빠짐·겹침 없음
        self.assertEqual(len(list((self.root / '2').glob('*.jsonl'))), 1)  # 새 글 0건이면 빈 파일 없음

    def test_no_overwrite(self):
        run(self.client(), self.cfg)
        f = next((self.root / '1').glob('*.jsonl'))
        before = f.read_bytes()
        with self.assertRaises(c.FileExistsRefused):  # 같은 시각 실행 기록이 있으면 회차 거부
            asyncio.run(c.run_collection(self.client(), self.cfg, now=NOW))
        # 실행 기록을 우회해 같은 이름 파일을 다시 쓰려 하면 채널 단위로 거부되고 커서는 그대로
        state = self.root / '_state' / 'cursors.json'
        state.write_text('{}', encoding='utf-8')
        for log in list((self.root / '_runs').glob('*.json')) + list((self.root / '_runs').glob('*.progress.jsonl')):
            log.rename(log.with_suffix('.moved'))
        summary, _ = asyncio.run(c.run_collection(self.client(), self.cfg, now=NOW + timedelta(seconds=30)))
        self.assertTrue(any(str(r.get('skipped', '')).startswith('file_exists') for r in summary['detail']))
        self.assertEqual(f.read_bytes(), before)
        self.assertEqual(json.loads(state.read_text(encoding='utf-8')).get('1'), None)

    def test_dry_run_makes_no_files(self):
        s = run(self.client(), self.cfg, dry_run=True)
        self.assertEqual(s['new_messages'], 5)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_long_flood_skips_rest(self):
        s = run(self.client(flood={1: 3600}), self.cfg)
        self.assertEqual(s['skipped_channels'], 2)
        self.assertEqual(lines(self.root), [])
        self.assertFalse((self.root / '_state' / 'cursors.json').exists())

    def test_progress_log_per_channel(self):
        s = run(self.client(), self.cfg)
        progress = next((self.root / '_runs').glob('*.progress.jsonl'))
        rows = [json.loads(x) for x in progress.read_text(encoding='utf-8').splitlines()]
        self.assertEqual(len(rows), s['channels'])
        self.assertEqual(sum(r['new_messages'] for r in rows), s['new_messages'])
        self.assertNotIn('text', progress.read_text(encoding='utf-8').replace('"title"', ''))

    def test_interrupted_run_keeps_progress(self):
        class Boom(FakeClient):
            async def iter_messages(self, entity, **kw):
                if entity.id == 2:
                    raise KeyboardInterrupt
                async for m in FakeClient.iter_messages(self, entity, **kw):
                    yield m
        with self.assertRaises(KeyboardInterrupt):
            asyncio.run(c.run_collection(Boom(self.store, self.dialogs), self.cfg, now=NOW))
        progress = next((self.root / '_runs').glob('*.progress.jsonl'))
        rows = [json.loads(x) for x in progress.read_text(encoding='utf-8').splitlines()]
        self.assertEqual([r['channel_id'] for r in rows], [1])  # 끊기기 전 채널 기록은 남음

    def test_collection_never_marks_read(self):
        self.cfg['mark_read_enabled'] = True
        client = self.client()
        run(client, self.cfg)
        self.assertEqual(client.read_marks, [])  # 수집은 설정과 무관하게 읽음 처리 안 함(R-12)

    def test_mark_read_disabled_by_default(self):
        client = self.client()
        run(client, self.cfg)
        with self.assertRaises(c.MarkReadDisabled):
            asyncio.run(c.mark_read(client, self.cfg, now=NOW + timedelta(hours=1)))
        self.assertEqual(client.read_marks, [])

    def test_mark_read_up_to_cursor_only(self):
        client = self.client()
        run(client, self.cfg)
        self.store[1].append(Msg(9, NOW + timedelta(hours=2), '아직 저장 안 된 글'))
        self.cfg['mark_read_enabled'] = True
        s = asyncio.run(c.mark_read(client, self.cfg, now=NOW + timedelta(hours=3)))
        self.assertEqual(sorted(client.read_marks), [(1, 4), (2, 11)])  # 커서까지만, 9번은 안 건드림
        self.assertEqual(s['marked'], 2)
        self.assertTrue(list((self.root / '_runs').glob('*.mark-read.json')))

    def test_only_channel(self):
        s = run(self.client(), self.cfg, only=['2'])
        self.assertEqual(s['channels'], 1)


class ForbiddenCalls(unittest.TestCase):
    def test_source_has_no_write_or_llm_calls(self):
        source = Path(c.__file__).read_text(encoding='utf-8')
        code = '\n'.join(l for l in source.splitlines() if not l.strip().startswith('#'))
        banned = [r'send_message', r'ReadHistoryRequest', r'delete_messages',
                  r'JoinChannel', r'LeaveChannel', r'SendReaction', r'forward_messages', r'edit_message',
                  r'sign_in', r'send_code_request', r'log_out', r'anthropic', r'claude ', r"'claude'", r'subprocess']
        for pattern in banned:
            self.assertIsNone(re.search(pattern, code), pattern)
        # 읽음 처리는 mark_read 함수 안 한 곳에서만(R-12)
        self.assertEqual(code.count('send_read_acknowledge'), 1)
        body = code[code.index('async def mark_read'):code.index('def append_progress')]
        self.assertIn('send_read_acknowledge', body)


if __name__ == '__main__':
    unittest.main()
