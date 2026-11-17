"""telegram-raw 원본 수집기 (스펙: 06.개편/01.스펙/telegram-raw 스펙 지시서.md v0.3).

가입한 텔레그램 채널의 새 글을 거르지 않고 원본층(jsonl + 사진)에 쌓는다.
- LLM을 부르지 않는 순수 프로그램이다(R-11).
- 읽기 전용이다: 메시지를 보내거나 읽음 표시를 하지 않는다(R-11).
- 원본 파일은 회차마다 새로 만들고 덮어쓰지 않는다(R-06).
- 비밀값(API 키·세션)은 기존 DPAPI 파일에서 읽기만 하고 어디에도 쓰지 않는다(R-02).
"""
import argparse
import asyncio
import base64
import ctypes
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import time

HERE = Path(__file__).resolve().parent
KST = timezone(timedelta(hours=9))

EXIT_OK, EXIT_PARTIAL, EXIT_AUTH, EXIT_BUSY, EXIT_CONFIG = 0, 1, 2, 3, 4


# ---------------------------------------------------------------- 설정·비밀값

def load_config(path=HERE / 'config.json'):
    cfg = json.loads(Path(path).read_text(encoding='utf-8'))
    base = Path(path).resolve().parent
    cfg['data_root'] = (base / cfg['data_root']).resolve()
    cfg['workbench_root'] = (base / cfg['workbench_root']).resolve()
    return cfg


def dpapi_decrypt(data):
    """Windows 현재 사용자 DPAPI 복호화. 결과는 메모리에만 둔다."""
    class Blob(ctypes.Structure):
        _fields_ = [('size', ctypes.c_ulong), ('data', ctypes.POINTER(ctypes.c_ubyte))]
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    target = Blob()
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    if not crypt.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise ValueError('secret_unreadable')
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        kernel.LocalFree(target.data)


def read_secret(path):
    """기존 워크벤치 암호화 파일(version 1)을 읽기만 한다. 파일을 고치거나 지우지 않는다."""
    envelope = json.loads(Path(path).read_text(encoding='utf-8'))
    if envelope.get('version') != 1:
        raise ValueError('secret_unreadable')
    return json.loads(dpapi_decrypt(base64.b64decode(envelope['protected'], validate=True)))


def load_auth(cfg):
    root = cfg['workbench_root']
    api_path, session_path = root / cfg['api_secret'], root / cfg['session_secret']
    if not api_path.is_file() or not session_path.is_file():
        raise ValueError('local_auth_required')
    try:
        api = read_secret(api_path)
        session = read_secret(session_path)
        api_id, api_hash, value = int(api['api_id']), api['api_hash'], session['session']
        expected = hashlib.sha256(f'{api_id}:{api_hash}'.encode()).hexdigest()
        if session.get('api_fingerprint') != expected or not isinstance(value, str) or not value:
            raise ValueError()
    except Exception:
        raise ValueError('local_auth_required') from None
    return api_id, api_hash, value


def mcp_server_listening(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(('127.0.0.1', port)) == 0


def make_client(cfg, api_id, api_hash, session_value):
    sys.path.insert(0, str(cfg['workbench_root'] / cfg['telethon_path']))
    import logging
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    logger = logging.getLogger('telegram_raw')
    logger.addHandler(logging.NullHandler())
    logger.propagate = False
    # receive_updates=False: 업데이트를 받지 않는다. 세션은 메모리 사본만 쓰고 저장하지 않는다.
    return TelegramClient(StringSession(session_value), api_id, api_hash,
                          receive_updates=False, catch_up=False, request_retries=2,
                          connection_retries=1, flood_sleep_threshold=cfg['flood_wait_max_seconds'],
                          raise_last_call_error=True, base_logger=logger,
                          device_model='Investment news reader', app_version='1.0')


# ---------------------------------------------------------------- 파일 쓰기(덮어쓰기 금지)

class FileExistsRefused(Exception):
    pass


def write_new(path, data):
    """임시 이름으로 쓴 뒤 이름을 바꾼다. 같은 이름 파일이 있으면 쓰지 않는다."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsRefused(path.name)
    temp = path.with_name(path.name + '.partial')
    with open(temp, 'wb') as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        os.rename(temp, path)  # Windows의 rename은 대상이 있으면 실패한다(덮어쓰지 않음).
    except FileExistsError:
        temp.unlink(missing_ok=True)
        raise FileExistsRefused(path.name) from None


def write_state(path, value):
    """커서 상태 파일은 원본이 아니므로 원자적으로 교체한다."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.partial')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(temp, path)


# ---------------------------------------------------------------- 메시지 → 원본 줄

def text_hash(text):
    normal = ' '.join((text or '').split())
    return hashlib.sha256(normal.encode('utf-8')).hexdigest() if normal else None


def iso(value):
    return value.astimezone(timezone.utc).isoformat() if value else None


def peer_id(peer):
    if peer is None:
        return None
    for name in ('channel_id', 'chat_id', 'user_id'):
        value = getattr(peer, name, None)
        if value is not None:
            return {'type': name[:-3], 'id': value}
    return None


def entities(message):
    rows = []
    for entity in getattr(message, 'entities', None) or []:
        row = {'type': type(entity).__name__.removeprefix('MessageEntity'),
               'offset': entity.offset, 'length': entity.length}
        if getattr(entity, 'url', None):
            row['url'] = entity.url
        rows.append(row)
    return rows


def photo_size(photo):
    best = 0
    for size in getattr(photo, 'sizes', None) or []:
        value = getattr(size, 'size', None)
        if value is None and getattr(size, 'sizes', None):
            value = max(size.sizes)
        if isinstance(value, int):
            best = max(best, value)
    return best or None


def media_info(message):
    media = getattr(message, 'media', None)
    if media is None:
        return None
    kind = type(media).__name__.removeprefix('MessageMedia')
    info = {'kind': kind}
    if kind == 'Photo' and getattr(media, 'photo', None) is not None:
        info['kind'] = 'photo'
        info['size'] = photo_size(media.photo)
    elif kind == 'Document' and getattr(media, 'document', None) is not None:
        document = media.document
        info.update(kind='document', mime_type=getattr(document, 'mime_type', None),
                    size=getattr(document, 'size', None))
        for attribute in getattr(document, 'attributes', None) or []:
            if getattr(attribute, 'file_name', None):
                info['file_name'] = attribute.file_name
            name = type(attribute).__name__
            if name in ('DocumentAttributeVideo', 'DocumentAttributeAudio', 'DocumentAttributeSticker',
                        'DocumentAttributeAnimated'):
                info['subtype'] = name.removeprefix('DocumentAttribute').lower()
    elif kind == 'WebPage':
        page = getattr(media, 'webpage', None)
        info.update(kind='webpage', url=getattr(page, 'url', None), title=getattr(page, 'title', None))
    return info


def message_row(message, channel, collected_at):
    fwd = getattr(message, 'fwd_from', None)
    reply = getattr(message, 'reply_to', None)
    text = getattr(message, 'message', None) or ''
    return {
        'channel_id': channel['id'], 'channel_title': channel['title'],
        'message_id': message.id, 'grouped_id': getattr(message, 'grouped_id', None),
        'posted_at': iso(message.date), 'edited_at': iso(getattr(message, 'edit_date', None)),
        'text': text, 'text_sha256': text_hash(text), 'entities': entities(message),
        'forward': None if fwd is None else {
            'from': peer_id(getattr(fwd, 'from_id', None)), 'from_name': getattr(fwd, 'from_name', None),
            'channel_post': getattr(fwd, 'channel_post', None), 'date': iso(getattr(fwd, 'date', None))},
        'reply_to_message_id': getattr(reply, 'reply_to_msg_id', None) if reply else None,
        'views': getattr(message, 'views', None), 'forwards': getattr(message, 'forwards', None),
        'media': media_info(message), 'photo_path': None, 'photo_error': None,
        'collected_at': collected_at,
    }


# ---------------------------------------------------------------- 수집

class LongFloodWait(Exception):
    def __init__(self, seconds):
        super().__init__(seconds)
        self.seconds = seconds


def is_flood(exc):
    return type(exc).__name__ in ('FloodWaitError', 'FloodPremiumWaitError')


ACCESS_ERRORS = {'ChannelPrivateError', 'ChannelInvalidError', 'ChatAdminRequiredError',
                 'ChannelBannedError', 'UserBannedInChannelError'}


async def list_channels(client, exclude):
    channels = []
    async for dialog in client.iter_dialogs(ignore_migrated=True):
        entity = dialog.entity
        if not getattr(dialog, 'is_channel', False) or not getattr(entity, 'broadcast', False):
            continue  # 그룹·개인 대화 제외(R-03)
        if entity.id in exclude:
            continue
        channels.append({'id': entity.id, 'title': str(dialog.title), 'entity': entity,
                         'username': getattr(entity, 'username', None)})
    return channels


async def fetch_messages(client, channel, cursor, start_date):
    """커서 뒤의 글, 커서가 없으면 백필 시작일 이후 글을 오래된 순으로 가져온다."""
    rows = []
    if cursor is not None:
        iterator = client.iter_messages(channel['entity'], min_id=cursor, reverse=True, wait_time=1)
    else:
        iterator = client.iter_messages(channel['entity'], offset_date=start_date, reverse=True, wait_time=1)
    async for message in iterator:
        if type(message).__name__ == 'MessageService':
            continue  # 채널 생성·고정 같은 서비스 메시지
        if cursor is None and message.date < start_date:
            continue
        rows.append(message)
    return rows


async def collect_channel(client, channel, state, cfg, run, dry_run):
    key = str(channel['id'])
    cursor = state.get(key, {}).get('last_message_id')
    started = time.monotonic()
    report = {'channel_id': channel['id'], 'title': channel['title'], 'cursor_before': cursor,
              'cursor_after': cursor, 'new_messages': 0, 'photos_saved': 0, 'photo_errors': 0,
              'file': None, 'skipped': None}
    try:
        messages = await fetch_messages(client, channel, cursor, run['backfill_start'])
    except Exception as exc:
        name = type(exc).__name__
        if is_flood(exc):
            raise LongFloodWait(int(getattr(exc, 'seconds', 0))) from None
        report['skipped'] = 'access_denied' if name in ACCESS_ERRORS else f'error:{name}'
        report['seconds'] = round(time.monotonic() - started, 2)
        return report
    report['new_messages'] = len(messages)
    if not messages or dry_run:
        report['seconds'] = round(time.monotonic() - started, 2)
        return report

    folder = cfg['data_root'] / key
    rows = []
    for message in messages:
        row = message_row(message, channel, run['collected_at'])
        info = row['media']
        if info and info['kind'] == 'photo':
            if info.get('size') and info['size'] > cfg['photo_max_bytes']:
                row['photo_error'] = 'over_size_limit'
            else:
                row['photo_path'], row['photo_error'] = await save_photo(client, message, folder)
                if row['photo_path']:
                    report['photos_saved'] += 1
                else:
                    report['photo_errors'] += 1
        rows.append(row)

    name = f"{run['date']}_{run['hhmm']}.jsonl"
    body = ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows).encode('utf-8')
    write_new(folder / name, body)  # 덮어쓰기 거부 시 예외 → 커서는 그대로
    last = max(message.id for message in messages)
    state[key] = {'last_message_id': last, 'title': channel['title'], 'updated_at': run['collected_at']}
    write_state(cfg['data_root'] / '_state' / 'cursors.json', state)  # 원본 저장 뒤에만 커서 이동(R-04)
    report.update(cursor_after=last, file=f'{key}/{name}', seconds=round(time.monotonic() - started, 2))
    return report


async def save_photo(client, message, folder):
    media_dir = folder / 'media'
    media_dir.mkdir(parents=True, exist_ok=True)
    target = media_dir / f'{message.id}.jpg'
    if target.exists():
        return f'media/{target.name}', None  # 이미 있는 원본은 건드리지 않는다
    try:
        data = await client.download_media(message, file=bytes)
        if not data:
            return None, 'empty_download'
        write_new(target, data)
        return f'media/{target.name}', None
    except FileExistsRefused:
        return f'media/{target.name}', None
    except Exception as exc:
        if is_flood(exc):
            return None, 'flood_wait'
        return None, f'error:{type(exc).__name__}'


async def run_collection(client, cfg, only=None, backfill_days=None, dry_run=False, now=None):
    now = now or datetime.now(KST)
    days = backfill_days if backfill_days is not None else cfg['backfill_days']
    run = {'date': now.strftime('%Y-%m-%d'), 'hhmm': now.strftime('%H%M'),
           'collected_at': now.astimezone(timezone.utc).isoformat(),
           'backfill_start': (now - timedelta(days=days)).astimezone(timezone.utc)}
    run_log = cfg['data_root'] / '_runs' / f"{run['date']}_{run['hhmm']}.json"
    progress = run_log.with_name(run_log.stem + '.progress.jsonl')
    if not dry_run and (run_log.exists() or progress.exists()):
        raise FileExistsRefused(run_log.name)
    state_path = cfg['data_root'] / '_state' / 'cursors.json'
    state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.is_file() else {}

    started = time.monotonic()
    channels = await list_channels(client, set(cfg.get('exclude_channel_ids') or []))
    if only:
        wanted = {str(value) for value in only}
        channels = [c for c in channels if str(c['id']) in wanted or (c['username'] or '') in wanted]
    reports, stopped = [], None
    for index, channel in enumerate(channels):
        if stopped:
            reports.append({'channel_id': channel['id'], 'title': channel['title'],
                            'new_messages': 0, 'skipped': stopped})
            if not dry_run:
                append_progress(progress, reports[-1])
            continue
        try:
            reports.append(await collect_channel(client, channel, state, cfg, run, dry_run))
        except LongFloodWait as exc:
            # 긴 대기는 기다리지 않는다. 이 채널과 남은 채널은 다음 회차로 넘긴다(R-08).
            stopped = f'flood_wait_{exc.seconds}s'
            reports.append({'channel_id': channel['id'], 'title': channel['title'],
                            'new_messages': 0, 'skipped': stopped})
        except FileExistsRefused as exc:
            reports.append({'channel_id': channel['id'], 'title': channel['title'],
                            'new_messages': 0, 'skipped': f'file_exists:{exc}'})
        if not dry_run:
            append_progress(progress, reports[-1])  # 끊겨도 끝난 채널까지 기록이 남는다(R-09 v0.4)
        if index + 1 < len(channels):
            await asyncio.sleep(cfg['pause_between_channels_seconds'])

    summary = {'run': f"{run['date']}_{run['hhmm']}", 'collected_at': run['collected_at'],
               'dry_run': dry_run, 'backfill_start': run['backfill_start'].isoformat(),
               'channels': len(channels),
               'new_messages': sum(r.get('new_messages', 0) for r in reports),
               'photos_saved': sum(r.get('photos_saved', 0) for r in reports),
               'skipped_channels': sum(1 for r in reports if r.get('skipped')),
               'seconds': round(time.monotonic() - started, 2),
               'mcp_server_running': run.get('mcp_server_running', False), 'detail': reports}
    return summary, run_log


class MarkReadDisabled(Exception):
    pass


async def mark_read(client, cfg, now=None):
    """R-12: 채널마다 커서(저장 끝난 마지막 번호)까지만 읽음 처리한다. 수집과 따로 부른다.

    사서 프로그램이 다이제스트 발송에 성공한 뒤에만 부르는 것이 전제다. 기본은 꺼져 있다.
    """
    if not cfg.get('mark_read_enabled'):
        raise MarkReadDisabled()
    now = now or datetime.now(KST)
    log = cfg['data_root'] / '_runs' / f"{now.strftime('%Y-%m-%d_%H%M')}.mark-read.json"
    if log.exists():
        raise FileExistsRefused(log.name)
    state_path = cfg['data_root'] / '_state' / 'cursors.json'
    state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.is_file() else {}
    channels = {str(c['id']): c for c in await list_channels(client, set(cfg.get('exclude_channel_ids') or []))}
    rows = []
    for key, cursor in state.items():
        channel = channels.get(key)
        last = cursor.get('last_message_id')
        if channel is None or last is None:
            rows.append({'channel_id': key, 'marked_up_to': None, 'error': 'not_joined_or_no_cursor'})
            continue
        try:
            await client.send_read_acknowledge(channel['entity'], max_id=last)
            rows.append({'channel_id': key, 'marked_up_to': last, 'error': None})
        except Exception as exc:
            rows.append({'channel_id': key, 'marked_up_to': None, 'error': type(exc).__name__})
        await asyncio.sleep(cfg['pause_between_channels_seconds'])
    summary = {'run': log.stem, 'marked': sum(1 for r in rows if r['marked_up_to']),
               'failed': sum(1 for r in rows if r['error'] and r['error'] != 'not_joined_or_no_cursor'),
               'detail': rows}
    write_new(log, json.dumps(summary, ensure_ascii=False, indent=1).encode('utf-8'))
    return summary


def append_progress(path, report):
    """이 회차 전용 진행 기록에 채널 한 줄을 덧붙인다(본문 없음). 다른 회차 파일은 건드리지 않는다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'a', encoding='utf-8') as handle:
        handle.write(json.dumps(report, ensure_ascii=False) + '\n')
        handle.flush()
        os.fsync(handle.fileno())


def save_run_log(summary, run_log, extra):
    summary.update(extra)
    write_new(run_log, json.dumps(summary, ensure_ascii=False, indent=1).encode('utf-8'))


# ---------------------------------------------------------------- 실행 입구

def parse(argv):
    parser = argparse.ArgumentParser(description='텔레그램 채널 원본 수집기(읽기 전용, LLM 없음)')
    parser.add_argument('--channel', action='append', help='채널 숫자 ID 또는 username(여러 번 가능)')
    parser.add_argument('--backfill-days', type=int, help='커서 없는 채널의 백필 일수(기본 config)')
    parser.add_argument('--dry-run', action='store_true', help='파일을 만들지 않고 건수만 센다')
    parser.add_argument('--allow-with-mcp', action='store_true',
                        help='기존 뉴스 MCP 서버가 켜져 있어도 실행(실행 기록에 남김)')
    parser.add_argument('--mark-read', action='store_true',
                        help='수집하지 않고 커서까지 읽음 처리만 한다(R-12, config mark_read_enabled 필요)')
    parser.add_argument('--config', default=str(HERE / 'config.json'))
    return parser.parse_args(argv)


async def main_async(args):
    cfg = load_config(args.config)
    if args.mark_read and not cfg.get('mark_read_enabled'):
        print(json.dumps({'error': 'mark_read_disabled',
                          'action': 'config.json의 mark_read_enabled가 false입니다. 다이제스트를 받기 시작할 때 켜세요.'},
                         ensure_ascii=False))
        return EXIT_CONFIG
    busy = mcp_server_listening(cfg['mcp_server_port'])
    if busy and not args.allow_with_mcp:
        print(json.dumps({'error': 'mcp_server_running',
                          'action': '기존 텔레그램 뉴스 MCP 서버(127.0.0.1:8769)가 같은 세션으로 붙어 있습니다. '
                                    '서버를 끄고 다시 실행하거나 --allow-with-mcp를 쓰세요.'}, ensure_ascii=False))
        return EXIT_BUSY
    try:
        api_id, api_hash, session_value = load_auth(cfg)
    except ValueError:
        print(json.dumps({'error': 'local_auth_required',
                          'action': '워크벤치 telegram-news.ps1로 로컬 로그인을 먼저 하세요. 이 수집기는 로그인하지 않습니다.'},
                         ensure_ascii=False))
        return EXIT_AUTH
    client = make_client(cfg, api_id, api_hash, session_value)
    del session_value
    try:
        await client.connect()
        if not await client.is_user_authorized():
            print(json.dumps({'error': 'local_auth_required'}, ensure_ascii=False))
            return EXIT_AUTH
        if args.mark_read:
            result = await mark_read(client, cfg)
            print(json.dumps({k: v for k, v in result.items() if k != 'detail'}, ensure_ascii=False))
            return EXIT_PARTIAL if result['failed'] else EXIT_OK
        summary, run_log = await run_collection(client, cfg, args.channel, args.backfill_days, args.dry_run)
    finally:
        await client.disconnect()
    summary['mcp_server_running'] = busy
    if not args.dry_run:
        save_run_log(summary, run_log, {})
    printable = {k: v for k, v in summary.items() if k != 'detail'}
    printable['channels_detail'] = [{k: r.get(k) for k in ('channel_id', 'title', 'new_messages', 'photos_saved', 'skipped')}
                                    for r in summary['detail']]
    print(json.dumps(printable, ensure_ascii=False, indent=1))
    return EXIT_PARTIAL if summary['skipped_channels'] else EXIT_OK


def main(argv=None):
    if sys.platform == 'win32':
        sys.stdout.reconfigure(encoding='utf-8')
    try:
        return asyncio.run(main_async(parse(argv)))
    except FileExistsRefused as exc:
        print(json.dumps({'error': 'file_exists_refused', 'file': str(exc)}, ensure_ascii=False))
        return EXIT_CONFIG


if __name__ == '__main__':
    raise SystemExit(main())
