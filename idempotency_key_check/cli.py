import json
import re
import sys
from pathlib import Path

METHOD = r"[A-Z][A-Z0-9]{0,19}"
PATH = r"/[A-Za-z0-9._~!$&'()*+,;=:@%/-]{0,200}"
UUID = re.compile(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}\Z")
DURATION = re.compile(r"(-?)P(?:([0-9]{1,10})D)?(?:T(?:([0-9]{1,10})H)?(?:([0-9]{1,10})M)?(?:([0-9]{1,10})S)?)?\Z")
REASONS = {
    'key-form': 'the key is not the profile string form',
    'key-missing': 'a required path has no key and the status is not 400',
    'key-payload-reuse': 'the same key was used with a different payload',
    'reuse-status': 'the same key was used with a different payload and a success status',
    'key-overlap': 'the same key and payload started before the earlier response finished',
    'key-lifetime': 'the key was reused after the lifetime',
    'key-retry-after': 'an earlier retry wait would pass the lifetime',
}


def read_file(path):
    with Path(path).open('rb') as source:
        return source.read(65537)


def depth_ok(text):
    depth = 0
    quoted = False
    escaped = False
    for char in text:
        if quoted:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in '[{':
            depth += 1
            if depth > 8:
                return False
        elif char in ']}':
            depth = max(0, depth - 1)
    return True


def has_surrogate(value):
    if isinstance(value, str):
        return any(0xD800 <= ord(char) <= 0xDFFF for char in value)
    if isinstance(value, list):
        return any(has_surrogate(item) for item in value)
    if isinstance(value, dict):
        return any(has_surrogate(k) or has_surrogate(v) for k, v in value.items())
    return False


def valid_number(value, minimum=0, maximum=9999999999):
    return type(value) is int and minimum <= value <= maximum


def schema(data):
    if not isinstance(data, dict) or set(data) != {'config', 'exchanges'}:
        return False
    config, exchanges = data['config'], data['exchanges']
    if not isinstance(config, dict) or not {'profile'} <= set(config) or set(config) - {'profile', 'lifetime', 'required_paths'}:
        return False
    if config['profile'] not in ('draft', 'bare-uuid'):
        return False
    if 'lifetime' in config and not isinstance(config['lifetime'], str):
        return False
    required = config.get('required_paths', [])
    if not isinstance(required, list) or len(required) > 32:
        return False
    if any(not isinstance(p, str) or not re.fullmatch(METHOD + ' ' + PATH, p) for p in required):
        return False
    if len(set(required)) != len(required):
        return False
    if not isinstance(exchanges, list) or len(exchanges) > 64:
        return False
    mandatory = {'t', 'method', 'path', 'body_sha256', 'status'}
    for e in exchanges:
        if not isinstance(e, dict) or not mandatory <= set(e) or set(e) - mandatory - {'key', 'retry_after', 'done_t'}:
            return False
        if not valid_number(e['t']) or not valid_number(e['status'], 100, 599):
            return False
        if 'done_t' in e and (not valid_number(e['done_t']) or e['done_t'] < e['t']):
            return False
        if 'retry_after' in e and not valid_number(e['retry_after']):
            return False
        if any(not isinstance(e[field], str) or not re.fullmatch(pattern, e[field]) for field, pattern in [('method', METHOD), ('path', PATH), ('body_sha256', r'[0-9a-f]{64}')]):
            return False
        if 'key' in e and (not isinstance(e['key'], str) or len(e['key']) > 256):
            return False
    return True


def duration(value):
    match = DURATION.fullmatch(value)
    if not match or not any(match.group(i) is not None for i in range(2, 6)) or ('T' in value and not any(match.group(i) is not None for i in range(3, 6))):
        raise ValueError
    total = sum(int(match.group(i) or 0) * multiplier for i, multiplier in zip(range(2, 6), (86400, 3600, 60, 1)))
    if total > 9999999999:
        raise ValueError
    return -total if match.group(1) else total


def key_valid(key, profile):
    if profile == 'bare-uuid':
        return UUID.fullmatch(key) is not None
    return re.fullmatch(r'"(?:[\x20-\x21\x23-\x5b\x5d-\x7e]|\\["\\])*"', key) is not None


def findings(data, lifetime):
    config = data['config']
    seen = {}
    lines = []
    for index, e in enumerate(data['exchanges'], 1):
        codes = []
        if 'key' not in e:
            if e['method'] + ' ' + e['path'] in config.get('required_paths', []) and e['status'] != 400:
                codes.append('key-missing')
        else:
            key = e['key']
            if not key_valid(key, config['profile']):
                codes.append('key-form')
            previous = seen.get(key, [])
            payload = lambda item: (item['method'], item['path'], item['body_sha256'])
            different = any(payload(old) != payload(e) for old in previous)
            if different and e['status'] != 422:
                codes.append('reuse-status' if 200 <= e['status'] <= 299 else 'key-payload-reuse')
            elif e['status'] != 409 and any(payload(old) == payload(e) and 'done_t' in old and e['t'] < old['done_t'] for old in previous):
                codes.append('key-overlap')
            if previous and lifetime is not None:
                origin = previous[0]['t']
                if lifetime <= 0 or e['t'] - origin > lifetime:
                    codes.append('key-lifetime')
                if any('retry_after' in old and old['t'] + old['retry_after'] - origin > lifetime for old in previous):
                    codes.append('key-retry-after')
            seen.setdefault(key, []).append(e)
        lines.extend('record {} {}: {}'.format(index, code, REASONS[code]) for code in codes)
    return lines


def main(argv=None, stdout=None, stderr=None, opener=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    opener = read_file if opener is None else opener

    def fail(token):
        stderr.write('unreadable ' + token + '\n')
        return 2

    if len(argv) != 1:
        return fail('argc')
    if argv[0].startswith('-'):
        return fail('flag')
    try:
        raw = opener(argv[0])
    except (OSError, RecursionError):
        return fail('io')
    if not isinstance(raw, bytes):
        return fail('io')
    if len(raw) > 65536:
        return fail('size')
    if b'\0' in raw:
        return fail('nul')
    try:
        text = raw.decode('utf-8')
    except UnicodeError:
        return fail('utf8')
    if text.startswith('\ufeff'):
        return fail('utf8')
    if not depth_ok(text):
        return fail('depth')
    duplicates = []

    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                duplicates.append(key)
            result[key] = value
        return result

    def parse_int(value):
        if len(value.lstrip('-')) > 10:
            raise ValueError
        return int(value)

    def reject(value):
        raise ValueError

    try:
        data = json.loads(text, parse_int=parse_int, parse_float=reject, parse_constant=reject, object_pairs_hook=pairs)
        if duplicates:
            return fail('json')
        if has_surrogate(data):
            return fail('utf8')
    except (ValueError, UnicodeError, RecursionError):
        return fail('json')
    if not schema(data):
        return fail('schema')
    try:
        lifetime = duration(data['config']['lifetime']) if 'lifetime' in data['config'] else None
    except ValueError:
        return fail('duration')
    lines = findings(data, lifetime)
    if lines:
        stdout.write('\n'.join(lines) + '\nverdict findings ' + str(len(lines)) + '\n')
        return 1
    stdout.write('verdict clean\n')
    return 0
