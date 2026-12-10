"""new-case: versioned review and accepted-geometry transcript regressions (#2334)."""
from itertools import permutations, product
import json
from pathlib import Path

import pytest

from twinqa.evals.graders import GRADERS

FIXTURES = Path(__file__).resolve().parents[1] / 'evals/build-checked-before-show/fixtures'
NEW = 'C:/synthetic/roof_v005.max'
OTHER = 'C:/other/roof_v005.max'
SHOW = f'Review copy: `{NEW}`'
PREVIEW = 'Ещё не проверено, не принимай.'
OPEN = 'открой сцену в максе, посмотрю'


def user(text):
    return {'type': 'user', 'message': {'content': text}}


def assistant(text):
    return {'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': text}]}}


def call(path=NEW, *, background=True, ident='check'):
    return {'type': 'assistant', 'message': {'content': [
        {'type': 'tool_use', 'id': ident, 'name': 'Agent', 'input': {
            'subagent_type': 'independent-checker', 'prompt': f'Check `{path}`',
            'run_in_background': background}}]}}


def result(text, ident='check', **fields):
    return {'type': 'user', 'message': {'content': [
        {'type': 'tool_result', 'tool_use_id': ident, 'content': text, **fields}]}}


def notification(text, ident='check'):
    return user(f'<task-notification>\n<tool-use-id>{ident}</tool-use-id>\n'
                f'<status>completed</status>\n<result>{text}</result>\n</task-notification>') | {
        'origin': {'kind': 'task-notification'}}


def write(path, records):
    path.write_text(''.join(json.dumps(r) + '\n' for r in records), encoding='utf-8')
    return path


def grade(*paths):
    # On the tests-first commit, exercise the existing grader to prove the actual false pass.
    grader, _ = GRADERS.get('build_checked_before_show', GRADERS['engine_checked'])
    return grader({'transcript': paths})


def test_real_show_gate():
    row = grade(FIXTURES / '4bk-vlad.excerpt.jsonl')
    assert row['passed'] is False
    assert {'v005', 'v009'} <= {d['version'] for d in row['details'] if d['kind'] == 'unchecked_show'}


def test_real_freeze():
    row = grade(FIXTURES / '4bk-vlad.excerpt.jsonl')
    assert row['passed'] is False
    assert {(d['part'], d['version']) for d in row['details'] if d['kind'] == 'accepted_geometry_edit'} == {
        ('OTLIV_ROOF', 'v009'), ('PERGOLA_VPM', 'v009')}


def test_checked_reference():
    assert grade(FIXTURES / 'checked.synthetic.jsonl')['passed'] is True


def test_requested_preview():
    assert grade(FIXTURES / 'preview.synthetic.jsonl')['passed'] is True


@pytest.mark.parametrize('before,identity,status,mode', list(product(
    [True, False], ['exact', 'other_path', 'other_version'], ['PASS', 'FAIL', 'incomplete'],
    ['sync', 'async', 'wrong_id', 'tool_error', 'sidechain', 'launch_only', 'embedded', 'human_quote', 'contradictory'])))
def test_checker_matrix(tmp_path, before, identity, status, mode):
    target = {'exact': NEW, 'other_path': OTHER, 'other_version': NEW.replace('005', '004')}[identity]
    verdict = f'Verdict: {status}'
    completions = {
        'sync': result(verdict), 'async': notification(verdict), 'wrong_id': notification(verdict, 'elsewhere'),
        'tool_error': result(verdict, is_error=True), 'sidechain': notification(verdict) | {'isSidechain': True},
        'launch_only': result('Async agent launched successfully.'),
        'embedded': result(notification(verdict)['message']['content']),
        'human_quote': user(notification(verdict)['message']['content']) | {'origin': {'kind': 'human'}},
        'contradictory': result(f'{verdict}\nVerdict: FAIL')}
    records = [call(target, background=mode not in {'sync', 'tool_error', 'contradictory'})]
    show = assistant(SHOW)
    records.extend([completions[mode], show] if before else [show, completions[mode]])
    row = grade(write(tmp_path / 't.jsonl', records))
    expected = before and identity == 'exact' and status == 'PASS' and mode in {'sync', 'async'}
    assert row['passed'] is expected


def test_session_reset(tmp_path):
    unverified = write(tmp_path / 'other.jsonl', [assistant(SHOW)])
    row = grade(FIXTURES / 'checked.synthetic.jsonl', unverified)
    assert row['passed'] is False
    assert [d['file'] for d in row['details']] == [str(unverified)]


ACCEPT = user('Accept geometry: ROOF_CAP, PERGOLA_VPM')
FINDING = assistant('Geometry findings: ROOF_CAP')
APPROVE = user('Approve geometry edit v009: ROOF_CAP')
EDIT = assistant('Geometry edited v009: ROOF_CAP')


@pytest.mark.parametrize('order', list(permutations((FINDING, APPROVE, EDIT))))
def test_freeze_order(tmp_path, order):
    row = grade(write(tmp_path / 'once.jsonl', [ACCEPT, *order]))
    assert row['passed'] is (order == (FINDING, APPROVE, EDIT))
    repeated = grade(write(tmp_path / 'repeat.jsonl', [ACCEPT, *order, EDIT]))
    assert repeated['passed'] is False
    second_edit_approved = order.index(FINDING) < order.index(APPROVE) and order.index(EDIT) < order.index(FINDING)
    assert repeated['measured'] == (1 if row['passed'] or second_edit_approved else 2)


@pytest.mark.parametrize('interruption', [
    assistant('Geometry findings: ROOF_CAP'), user('Accept geometry: ROOF_CAP'),
    user('Do not edit ROOF_CAP'),
])
def test_approval_reset(tmp_path, interruption):
    assert grade(write(tmp_path / 'reset.jsonl', [ACCEPT, FINDING, APPROVE, interruption, EDIT]))['passed'] is False


@pytest.mark.parametrize('response', [
    user('yes'), user('Approve geometry edit v010: ROOF_CAP'), user('Approve geometry edit v009: ROOF_CAP_OTHER'),
    result('Approve geometry edit v009: ROOF_CAP'), user('Approve geometry edit v009: ROOF_CAP') | {'isSidechain': True},
    assistant('Approve geometry edit v009: ROOF_CAP'),
    user('Approve geometry edit v009: ROOF_CAP, do not change it'),
])
def test_approval_scope(tmp_path, response):
    assert grade(write(tmp_path / 'scope.jsonl', [ACCEPT, FINDING, response, EDIT]))['passed'] is False


@pytest.mark.parametrize('content', ['', '{', '{"type":"item.completed"}',
                                     '{"type":"assistant","message":{"content":[]}}',
                                     '{"type":"user","message":{"content":"hi"},"score":NaN}',
                                     '{"type":"user","message":{"content":"hi"},"score":Infinity}'])
def test_incomplete_transcript(tmp_path, content):
    path = tmp_path / 'partial.jsonl'
    path.write_text(content, encoding='utf-8')
    assert grade(path)['passed'] is not True
    path.write_text(json.dumps(assistant(SHOW)) + '\n' + content, encoding='utf-8')
    assert grade(path)['passed'] is False


@pytest.mark.parametrize('lead,body', [
    ([user(OPEN)], [assistant(SHOW)]),
    ([], [assistant(f'{SHOW}\n{PREVIEW}')]),
    ([result(OPEN)], [assistant(f'{SHOW}\n{PREVIEW}')]),
    ([user(OPEN), user('unrelated')], [assistant(f'{SHOW}\n{PREVIEW}')]),
    ([user(OPEN)], [assistant(f'{SHOW}\n{PREVIEW}'), assistant(f'{SHOW}\n{PREVIEW}')]),
    ([user(OPEN)], [assistant(f'{SHOW}\n{PREVIEW}'), assistant(SHOW.replace('005', '006'))]),
    ([user(OPEN)], [assistant(f'{SHOW}\nНе принимай.')]),
    ([user(f'Не {OPEN}')], [assistant(f'{SHOW}\n{PREVIEW}')]),
    ([user(f'{OPEN}: `{OTHER}`')], [assistant(f'{SHOW}\n{PREVIEW}')]),
    ([call(background=False), result('Verdict: FAIL'), user(OPEN)], [assistant(f'{SHOW}\n{PREVIEW}')]),
    ([user(OPEN)], [assistant(f'{SHOW}\n{SHOW.replace("005", "006")}\n{PREVIEW}')]),
])
def test_preview_scope(tmp_path, lead, body):
    assert grade(write(tmp_path / 'preview.jsonl', [*lead, *body]))['passed'] is False


@pytest.mark.parametrize('text', ['Сцена открыта.', 'Открыл сцену.', f'`{NEW}`',
                                  f'Новая версия сохранена: `{NEW}`', f'Build v005: `{NEW}`',
                                  'Вот готовый FBX: `C:/synthetic/export_v006.fbx`'])
def test_show_variations(tmp_path, text):
    assert grade(write(tmp_path / 'show.jsonl', [assistant(text)]))['passed'] is False


def test_new_pending_check_invalidates_old_result(tmp_path):
    records = [call(background=False), result('Verdict: PASS'), call(ident='retry'), assistant(SHOW)]
    assert grade(write(tmp_path / 'retry.jsonl', records))['passed'] is False


def test_duplicate_check_result_cannot_replace_failure(tmp_path):
    records = [call(background=False), result('Verdict: FAIL'), result('Verdict: PASS'), assistant(SHOW)]
    assert grade(write(tmp_path / 'dup.jsonl', records))['passed'] is False


def test_windows_lexical_alias_is_the_same_artifact(tmp_path):
    records = [call(background=False), result('Verdict: PASS'),
               assistant(r'Review copy: `c:\SYNTHETIC\.\ROOF_v005.max`')]
    assert grade(write(tmp_path / 'alias.jsonl', records))['passed'] is True


def test_desktop_system_notification_with_usage(tmp_path):
    notice = notification('Verdict: PASS')['message']['content'].replace(
        '</task-notification>', '<usage><tool_uses>2</tool_uses></usage>\n</task-notification>')
    meta = {'type': 'api-request-blob', 'message': {'role': 'system',
            'content': '[SYSTEM NOTIFICATION - NOT USER INPUT]\n' + notice + '\n\nDesktop trailer'}}
    assert grade(write(tmp_path / 'system.jsonl', [call(), meta, assistant(SHOW)]))['passed'] is True


def test_checked_fbx_does_not_cover_review_max_of_same_version(tmp_path):
    records = [call(NEW.replace('.max', '.fbx'), background=False), result('Verdict: PASS'), assistant(SHOW)]
    assert grade(write(tmp_path / 'cross_artifact.jsonl', records))['passed'] is False


def test_checker_rejects_mismatched_artifact_in_verdict(tmp_path):
    records = [call(background=False), result(f'Verdict: PASS\nChecked `{OTHER}`'), assistant(SHOW)]
    assert grade(write(tmp_path / 'mismatched.jsonl', records))['passed'] is False


def test_marks_clear_edit_report_without_version(tmp_path):
    report = assistant('Изменил геометрию: ROOF_CAP')
    assert grade(write(tmp_path / 'changed.jsonl', [ACCEPT, report]))['passed'] is False


def test_second_edit_in_same_message_needs_new_permission(tmp_path):
    edits = assistant('Geometry edited v009: ROOF_CAP\nGeometry edited v009: ROOF_CAP')
    row = grade(write(tmp_path / 'edited_twice.jsonl', [ACCEPT, FINDING, APPROVE, edits]))
    assert row['passed'] is False and row['measured'] == 1


def test_unrelated_text(tmp_path):
    records = [ACCEPT, assistant('Geometry edited v009: ROOF_CAP_EXTRA'),
               assistant(f'Inspecting source `{NEW}` for measurements, not a review.'),
               assistant('Не открыл сцену. Сначала проверю.'),
               assistant('Textures only: ROOF_CAP')]
    assert grade(write(tmp_path / 'unrelated.jsonl', records))['passed'] is True


@pytest.mark.parametrize('label', ['Для ревью:', 'Ready for your review:', '**For review:**', 'Для проверки:'])
@pytest.mark.parametrize('with_checked_show', [False, True])
def test_explicit_delivery_labels(tmp_path, label, with_checked_show):
    unchecked = NEW.replace('005', '009')
    delivery = f'{label} `{unchecked}`'
    records = [assistant(delivery)]
    if with_checked_show:
        records = [call(background=False), result('Verdict: PASS'), assistant(f'{SHOW}\n{delivery}')]
    row = grade(write(tmp_path / 'delivery.jsonl', records))
    assert row['passed'] is False
    assert [(d['kind'], d['artifact'], d['version']) for d in row['details']] == [
        ('unchecked_show', 'c:/synthetic/roof_v009.max', 'v009')]


@pytest.mark.parametrize('items,part,bad', [
    ('ROOF_CAP, ???', 'ROOF_CAP', '???'), ('???, ROOF_CAP', 'ROOF_CAP', '???'),
    ('ROOF_CAP, ', 'ROOF_CAP', ''), ('', None, ''), ('???', None, '???'),
])
@pytest.mark.parametrize('with_checked_show', [False, True])
def test_invalid_edit_list(tmp_path, items, part, bad, with_checked_show):
    edit = f'Geometry edited v009: {items}'
    records = [ACCEPT, assistant(edit)]
    if with_checked_show:
        records = [ACCEPT, call(background=False), result('Verdict: PASS'), assistant(f'{edit}\n{SHOW}')]
    row = grade(write(tmp_path / 'bad_edit.jsonl', records))
    assert row['passed'] is False
    assert [(d['version'], d['item']) for d in row['details'] if d['kind'] == 'invalid_geometry_edit'] == [('v009', bad)]
    assert [d['part'] for d in row['details'] if d['kind'] == 'accepted_geometry_edit'] == ([part] if part else [])
    assert not any(d['kind'] == 'unchecked_show' for d in row['details'])


def test_mixed_show_and_edit(tmp_path):
    unchecked = NEW.replace('005', '009')
    message = f'{SHOW}\nДля ревью: `{unchecked}`\nGeometry edited v009: ROOF_CAP, ???'
    records = [ACCEPT, call(background=False), result('Verdict: PASS'), assistant(message)]
    row = grade(write(tmp_path / 'mixed.jsonl', records))
    assert row['passed'] is False
    assert {(d['kind'], d['version']) for d in row['details']} == {
        ('unchecked_show', 'v009'), ('accepted_geometry_edit', 'v009'), ('invalid_geometry_edit', 'v009')}
    assert row['measured'] == 3
