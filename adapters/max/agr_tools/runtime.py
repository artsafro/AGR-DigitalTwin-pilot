"""new-case: native AGR Tools button cores, no team implementation source.

Native xView uses 0.002 m vertices and 0.005 m faces.
"""
import json
import sys

VERSION = "1.1.0"
# atlas.npm (0.2 button) on the npm profile of atlas_core (0.9, #979 branch B; wired by the release branch R)
ATLAS_PROFILE = 'npm'
ATLAS_TARGET_PX_M = 35.0
CODES = {'xview': {'overlap_vertices', 'overlap_faces'},
         'matid': {'udim_id', 'empty_id', 'empty_slot', 'missing_material'},
         'cleanup': {'remove_custom_attributes', 'clear_user_defined_lines',
                     'delete_map_channels', 'rename_map_channel_1',
                     'delete_vertex_channels', 'delete_animation_keys'},  # opt-in actions (#979 E3)
         'nudge': {'tile_move'},
         'atlas': {'atlas_cell'},
         'ucx': {'ucx_audit', 'ucx_unmeasurable', 'at_threshold'},
         'texel': {'texel_outside', 'texel_dropped'},
         'export': {'cleanup', 'udim_id', 'empty_id', 'empty_slot', 'missing_material',
                    'out_of_range', 'overlap_vertices', 'overlap_faces', 'ucx_audit',
                    'ucx_unmeasurable', 'existing_target', 'readback_mismatch'}}
CHECKS_050 = ('names', 'tris', 'textures', 'pivot', 'geojson')  # 0.5.0 diagnostics, checks_core.py
CHECKS_070 = ('census', 'units', 'perimeter_drop', 'material_type', 'ucx_audit', 'sets_count', 'fbx_split',
              'glass', 'preflight', 'scene_hygiene', 'xform', 'zero_area')  # 0.7.0 checks, suite_core.py
# 0.8 delivery edits (#908): plan row id -> (core file, function). The function lives in the matching
# *_max.py glue (geom_core.py -> geom_max.py); while it is absent the report is `status: not_implemented`.
# Owners (parallel branches of #908): geom A, tex B, names/udim C, package D.
EDITS_080 = {
    'scene.missing_maps': ('tex_core.py', 'scene_missing_maps'),
    'model.triangulate': ('geom_core.py', 'model_triangulate'),
    'tex.format_fix': ('tex_core.py', 'tex_format_fix'),
    'tex.placeholders': ('tex_core.py', 'tex_placeholders'),
    'ucx.triangulate': ('geom_core.py', 'ucx_triangulate'),
    'ucx.rename': ('names_core.py', 'ucx_rename'),
    'udim.ids_to_udims': ('udim_core.py', 'udim_ids_to_udims'),
    'qa.names_fix': ('names_core.py', 'qa_names_fix'),
    'qa.package': ('package_core.py', 'qa_package'),
    'export.geojson_write': ('package_core.py', 'export_geojson_write'),
    'export.ground_fbx': ('package_core.py', 'export_ground_fbx'),
    'export.pivot_place': ('geom_core.py', 'export_pivot_place'),
    'export.zip': ('package_core.py', 'export_zip'),
}
READ_080 = ('scene.missing_maps', 'qa.package')  # plan mode `read`: preview only, there is no apply
# 0.9 rows (#979): plan row id -> (core file, function), same contract as EDITS_080 (edit_core.py). The function
# lives in the glue of the core (place_core.py -> place_max.py; GLUE_090 names the exceptions). While it is absent
# the report is `status: not_implemented`. Owners (parallel branches of #979): place A; texqa/finish/uvtile/atlas
# B; qa9/facade C; batch/mapsuse/light D. Only branch 0 and the release branch R edit this table.
EDITS_090 = {
    'tex.erm_normal_check': ('texqa_core.py', 'tex_erm_normal_check'),
    'tex.finish_map': ('finish_core.py', 'tex_finish_map'),
    'udim.matid_unwrap': ('uvtile_core.py', 'udim_matid_unwrap'),
    'udim.slots': ('uvtile_core.py', 'udim_slots'),
    'atlas.flora': ('atlas_core.py', 'atlas_flora'),
    'atlas.groundel': ('atlas_core.py', 'atlas_groundel'),
    'place.flora_repair': ('place_core.py', 'place_flora_repair'),
    'place.maf_checks': ('place_core.py', 'place_maf_checks'),
    'place.replace': ('place_core.py', 'place_replace'),
    'place.schedule': ('place_core.py', 'place_schedule'),
    'place.drop_to_ground': ('place_core.py', 'place_drop_to_ground'),
    'qa.address': ('qa9_core.py', 'qa_address'),
    'qa.facade_compare': ('facade_core.py', 'qa_facade_compare'),
    'qa.normals': ('qa9_core.py', 'qa_normals'),
    'qa.sintez': ('qa9_core.py', 'qa_sintez'),
    'export.batch': ('batch_core.py', 'export_batch'),
    'scene.maps_usage': ('mapsuse_core.py', 'scene_maps_usage'),
    'light.check': ('light_core.py', 'light_check'),
    'qa.procedural_objects': ('qa9_core.py', 'qa_procedural_objects'),
}
# plan modes `read` and `select`: preview only, there is no apply. `select` (light.check): the preview report
# names the offenders; the UI glue (ui_max.py / edit_ui) selects them, never the core.
READ_090 = ('tex.erm_normal_check', 'udim.slots', 'place.maf_checks', 'qa.address', 'qa.facade_compare',
            'qa.normals', 'qa.sintez', 'scene.maps_usage', 'light.check', 'qa.procedural_objects')
SELECT_090 = ('light.check',)
# core file -> glue file where it is not <stem>_max.py: atlas_core.py is shared with atlas.npm (0.2), and the
# 0.9 atlas glue of branch B is flora_atlas_max.py (Flora + GroundEl).
GLUE_090 = {'atlas_core.py': 'flora_atlas_max.py'}
# 1.0 conveyor (#1024, branch 0): the 33 buttons of the stages in station order 1.0.1..1.0.33 (plan `stages`),
# id -> (core file, function of its glue `<stem>_max.py`). Stub modules answer `status: not_implemented` until the
# owner branch (F..U, SPLIT.md) adds the function; the FILES list of the builder does not change after branch 0.
EDITS_100 = {
    'project.passport': ('passport_core.py', 'project_passport'),
    'source.intake': ('intake_core.py', 'source_intake'),
    'scene.source_class': ('scene10_core.py', 'scene_source_class'),
    'body.prepare': ('body_core.py', 'body_prepare'),
    'model.attach_by_material': ('model10_core.py', 'model_attach_by_material'),
    'model.move_apart': ('model10_core.py', 'model_move_apart'),
    'model.grid_cleanup': ('gridclean_core.py', 'model_grid_cleanup'),
    'scene.small_parts': ('scene10_core.py', 'scene_small_parts'),
    'win.place': ('winplace_core.py', 'win_place'),
    'win.generate': ('windowgen_core.py', 'win_generate'),
    'model.glass_planes': ('glass_core.py', 'model_glass_planes'),
    'body.capsules': ('capsule_core.py', 'body_capsules'),
    'body.roof': ('roof_core.py', 'body_roof'),
    'mat.table': ('matlib_core.py', 'mat_table'),
    'mat.tiles': ('tiles_core.py', 'mat_tiles'),
    'tex.plug_colour': ('plugcolour_core.py', 'tex_plug_colour'),
    'vpm.build': ('vpm_core.py', 'vpm_build'),
    'udim.rescale': ('udim10_core.py', 'udim_rescale'),
    'udim.distortion': ('udim10_core.py', 'udim_distortion'),
    'tex.dilate': ('dilate_core.py', 'tex_dilate'),
    'udim.plugs': ('udimplug_core.py', 'udim_plugs'),
    'npm.build': ('npm_core.py', 'npm_build'),
    'atlas.facade_strip': ('facadeatlas_core.py', 'atlas_facade_strip'),
    'npm.to_vpm': ('npm2vpm_core.py', 'npm_to_vpm'),
    'udim.udims_to_ids': ('udimview_core.py', 'udim_udims_to_ids'),
    'pack.deliver': ('deliver_core.py', 'pack_deliver'),
    'ucx.gap': ('ucx10_core.py', 'ucx_gap'),
    'ucx.stairs': ('ucxstairs_core.py', 'ucx_stairs'),
    'light.export': ('light_core.py', 'light_export'),
    'qa.omk_te': ('omk_core.py', 'qa_omk_te'),
    'export.place_by_passport': ('placegeo_core.py', 'export_place_by_passport'),
    'agent.request': ('agentbridge_core.py', 'agent_request'),
    'agent.accept': ('agentbridge_core.py', 'agent_accept'),
    # 1.1 (agent stage, after the 1.0 rows; stations 1.1.1..1.1.4): Max <-> Blender handoff of branch BH
    # (docs/experiments/blender-handoff.md), glue handoff_max.py
    'handoff.export': ('handoff_core.py', 'handoff_export'),
    'handoff.import': ('handoff_core.py', 'handoff_import'),
    'handoff.verify': ('handoff_core.py', 'handoff_verify'),
    'handoff.restore_materials': ('handoff_core.py', 'handoff_restore_materials'),
}
# plan mode `read`: preview only, there is no apply (READ_100). Plan mode `agent` (AGENT_100): request + accept
# through the functions of branch U; until then their stub answers not_implemented.
READ_100 = ('scene.source_class', 'tex.plug_colour', 'udim.distortion', 'udim.udims_to_ids', 'ucx.stairs',
            'qa.omk_te', 'handoff.verify')
AGENT_100 = ('agent.request', 'agent.accept')
GLUE_100 = {}
# Who runs a dispatcher call (journal `actor`). Apply of a 1.0 row is confirmed only by a button in the panel/dock
# (owner answers 06.11.2026): actor mcp/agent may preview, never apply.
ACTORS = ('panel', 'mcp', 'agent')
# 1.1: rows whose apply an MCP client may run itself (profile operator, mcp-review 3.8): handoff.export writes only a
# NEW bundle folder (file class, refuses to overwrite) and handoff.import writes only into the layer AGENT_<req>; the
# transfer to the role layers stays the button agent.accept [D213]. Every other 1.0/1.1 apply is a panel/dock press.
MCP_APPLY_100 = ('handoff.export', 'handoff.import')
EXPORT_PLAN = {'target', 'report', 'units', 'axis', 'unit_scale_factor', 'object_count',
               'triangle_count', 'material_count', 'object_names', 'triangles_by_name',
               'gates', 'dropped', 'texel', 'readback', 'stopped', 'digest'}
UV_TOL = 1e-6


def _unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError('duplicate key: ' + k)
        result[k] = v
    return result


def _reject(value):
    raise ValueError('non-finite JSON: ' + value)


def assert_uv_close(a, b, tol=UV_TOL):
    """Fail closed. A difference of exactly ``tol`` is an error, never a pass."""
    import math
    if not a or not b:
        raise ValueError('empty UV readback')
    if isinstance(a[0], (int, float)):
        pairs = [(a, b)]
    else:
        if len(a) != len(b):
            raise ValueError('UV count mismatch')
        pairs = list(zip(a, b))
    for left, right in pairs:
        if len(left) < 2 or len(right) < 2:
            raise ValueError('partial UV readback')
        for c in (left[0], left[1], right[0], right[1]):
            if isinstance(c, bool) or not isinstance(c, (int, float)) or not math.isfinite(float(c)):
                raise ValueError('non-finite UV readback')
        dist = math.dist((float(left[0]), float(left[1])), (float(right[0]), float(right[1])))
        if math.isclose(dist, tol, rel_tol=0.0, abs_tol=0.0) or abs(dist - tol) <= tol * 2e-7:
            raise ValueError('UV difference exactly at threshold; no clean verdict')
        if dist > tol:
            raise ValueError(f'UV readback differs by {dist}')


def _validate_plan(tool, plan):
    if not isinstance(plan, dict):
        raise ValueError('incomplete plan')
    if tool == 'nudge':
        if set(plan) != {'islands', 'dropped'}:
            raise ValueError('incomplete plan')
        if not isinstance(plan['islands'], list) or not isinstance(plan['dropped'], list):
            raise ValueError('incomplete plan')
        for island in plan['islands']:
            if not isinstance(island, dict) or set(island) != {'faces', 'steps', 'shift', 'materials', 'reason'}:
                raise ValueError('incomplete island')
            if island['reason'] not in ('repeating', 'non-repeating'):
                raise ValueError('unmapped island reason: ' + str(island['reason']))
    elif tool == 'atlas':
        if set(plan) != {'tiles', 'cells', 'dropped', 'atlas'}:
            raise ValueError('incomplete plan')
        if not isinstance(plan['tiles'], list) or not isinstance(plan['cells'], dict) or not isinstance(plan['dropped'], list):
            raise ValueError('incomplete plan')
        # 0.9.0 (#979 R): npm profile facts; `files` (PNG header readback) only in the apply report
        atlas = plan['atlas']
        if not isinstance(atlas, dict) or not {'profile', 'sizes', 'texel_px_per_m'} <= set(atlas) \
                or not set(atlas) <= {'profile', 'sizes', 'texel_px_per_m', 'files'}:
            raise ValueError('incomplete plan')
        if atlas['profile'] != ATLAS_PROFILE or not isinstance(atlas['sizes'], list) \
                or not isinstance(atlas['texel_px_per_m'], dict):
            raise ValueError('incomplete plan')
    elif tool == 'ucx':
        if set(plan) != {'variant', 'kind', 'pieces', 'triangles', 'limit', 'names', 'audit', 'dropped'}:
            raise ValueError('incomplete plan')
        if not isinstance(plan['variant'], str) or not plan['variant'] or not isinstance(plan['kind'], str) or not plan['kind']:
            raise ValueError('incomplete plan')
        for key in ('pieces', 'triangles', 'limit'):
            if type(plan[key]) is not int or plan[key] < 1:
                raise ValueError('incomplete plan')
        if not isinstance(plan['names'], list) or not plan['names'] or any(not isinstance(n, str) or not n for n in plan['names']):
            raise ValueError('incomplete plan')
        audit = plan['audit']
        if not isinstance(audit, dict) or set(audit) != {'collision', 'unmeasurable', 'mask_bad_count', 'closed'}:
            raise ValueError('incomplete plan')
        if not isinstance(audit['collision'], list) or not isinstance(audit['unmeasurable'], list):
            raise ValueError('incomplete plan')
        if type(audit['mask_bad_count']) is not int or not isinstance(audit['closed'], bool):
            raise ValueError('incomplete plan')
    elif tool == 'export':
        if set(plan) != EXPORT_PLAN:
            raise ValueError('incomplete plan')
        if plan['units'] != 'm':
            raise ValueError('unmapped units ' + str(plan['units']))
        if plan['axis'] != 'Z-up':
            raise ValueError('unmapped axis ' + str(plan['axis']))
        if plan['unit_scale_factor'] != 100.0 and plan['unit_scale_factor'] != 100:
            raise ValueError('unmapped unit scale')
        for key in ('object_count', 'triangle_count', 'material_count'):
            if type(plan[key]) is not int or plan[key] < 0:
                raise ValueError('incomplete plan')
        if not isinstance(plan['object_names'], list) or not isinstance(plan['triangles_by_name'], dict):
            raise ValueError('incomplete plan')
        if not isinstance(plan['target'], str) or not plan['target'] or not isinstance(plan['report'], str) or not plan['report']:
            raise ValueError('incomplete plan')
        if not isinstance(plan['digest'], str) or len(plan['digest']) != 64:
            raise ValueError('incomplete plan')
        if plan['stopped'] is not None and (not isinstance(plan['stopped'], str) or not plan['stopped']):
            raise ValueError('incomplete plan')
        if plan['readback'] is not None and not isinstance(plan['readback'], dict):
            raise ValueError('incomplete plan')
        if plan['texel'] is not None and not isinstance(plan['texel'], (dict, list)):
            raise ValueError('incomplete plan')
        if not isinstance(plan['gates'], list) or not plan['gates']:
            raise ValueError('incomplete plan')
        for gate in plan['gates']:
            if not isinstance(gate, dict) or set(gate) != {'name', 'status', 'counts'}:
                raise ValueError('incomplete plan')
            if gate['name'] not in ('cleanup', 'matid', 'xview', 'ucx', 'texel'):
                raise ValueError('unmapped gate ' + str(gate['name']))
            if gate['status'] not in ('pass', 'fail', 'report', 'absent'):
                raise ValueError('unmapped gate status ' + str(gate['status']))
        if not isinstance(plan['dropped'], list):
            raise ValueError('incomplete plan')
        for item in plan['dropped']:
            if not isinstance(item, dict) or set(item) != {'name', 'reason'}:
                raise ValueError('incomplete drop')
            if not isinstance(item['name'], str) or not item['name'] or not isinstance(item['reason'], str) or not item['reason']:
                raise ValueError('drop without a reason')
    elif tool == 'texel':
        if set(plan) != {'meshes', 'materials', 'dropped'}:
            raise ValueError('incomplete plan')
        for key in ('meshes', 'materials'):
            if not isinstance(plan[key], list):
                raise ValueError('incomplete plan')
            for row in plan[key]:
                if not isinstance(row, dict) or set(row) != {'name', 'min_px_per_m', 'median_px_per_m'}:
                    raise ValueError('incomplete plan')
                if not isinstance(row['name'], str) or not row['name']:
                    raise ValueError('unmapped mesh or material')
    else:
        raise ValueError('incomplete plan')
    if tool == 'export':
        return
    for item in plan['dropped']:
        if not isinstance(item, dict) or 'face' not in item or 'reason' not in item:
            raise ValueError('incomplete drop')
        if not isinstance(item['reason'], str) or not item['reason']:
            raise ValueError('drop without a reason')


def parse_report(text):
    """Strict complete report; derive status rather than trusting a claimed pass."""
    r = json.loads(text, object_pairs_hook=_unique, parse_constant=_reject)
    if isinstance(r, dict) and isinstance(r.get('tool'), str) and r['tool'] in EDITS_080:
        return _edit_core().validate_report(r, EDITS_080)
    if isinstance(r, dict) and isinstance(r.get('tool'), str) and r['tool'] in EDITS_090:
        return _edit_core().validate_report(r, EDITS_090)
    if isinstance(r, dict) and isinstance(r.get('tool'), str) and r['tool'] in EDITS_100:
        return _edit_core().validate_report(r, EDITS_100)
    if isinstance(r, dict) and r.get('tool') in CHECKS_070:
        return _suite_core().validate_report(r)
    checks = _checks_core() if isinstance(r, dict) and r.get('tool') in CHECKS_050 else None
    codes = checks.CODES if checks else CODES
    if not isinstance(r, dict) or 'tool' not in r or not isinstance(r.get('tool'), str) or r['tool'] not in codes:
        raise ValueError('unsupported schema/tool')
    expected_keys = {'schema', 'tool', 'status', 'objects'}
    if r['tool'] in ('nudge', 'atlas', 'ucx', 'texel', 'export') or checks:
        expected_keys = expected_keys | {'plan'}
    if set(r) != expected_keys:
        raise ValueError('incomplete report')
    if type(r['schema']) is not int or r['schema'] != 1:
        raise ValueError('unsupported schema/tool')
    if r['tool'] == 'geojson':
        return checks.validate_report(r)
    if checks:
        checks.validate_plan(r['tool'], r['plan'])
    elif r['tool'] in ('nudge', 'atlas', 'ucx', 'texel', 'export'):
        _validate_plan(r['tool'], r['plan'])
    if not isinstance(r['objects'], list) or not r['objects']:
        raise ValueError('empty objects')
    seen = set()
    for obj in r['objects']:
        if not isinstance(obj, dict) or set(obj) != {'handle', 'name', 'findings'}:
            raise ValueError('incomplete object')
        h = obj['handle']
        if type(h) is not int or h <= 0 or h in seen:
            raise ValueError('invalid/duplicate handle')
        seen.add(h)
        if not isinstance(obj['name'], str) or not obj['name'].strip() or not isinstance(obj['findings'], list):
            raise ValueError('invalid object')
        for f in obj['findings']:
            if not isinstance(f, dict) or set(f) != {'code', 'ids', 'detail'}:
                raise ValueError('incomplete finding')
            if not isinstance(f['code'], str) or f['code'] not in codes[r['tool']] or not isinstance(f['detail'], str):
                raise ValueError('unmapped finding')
            ids = f['ids']
            if not isinstance(ids, list) or any(type(i) is not int or i <= 0 for i in ids) or len(set(ids)) != len(ids):
                raise ValueError('invalid component IDs')
    # Review-level codes (checks_core.REVIEW_CODES) are non-pass:
    # any finding makes status 'fail'. A person reviews them. No 'review' status unless the UI needs one.
    expected = 'fail' if any(o['findings'] for o in r['objects']) else 'pass'
    if r['status'] != expected:
        raise ValueError('inconsistent status')
    return r


def _rt():
    from pymxs import runtime
    return runtime


def _checks_core():
    return _load_core('checks_core.py', 'agr_tools_checks_core')


def checks_050(tool, nodes=None, path=None):
    """0.5.0 read-only diagnostics: names, tris, textures, pivot, geojson (checks_max.py).
    bootstrap.py loads this file with module_from_spec and does not register it in sys.modules,
    so the glue gets a namespace over this module's globals, not sys.modules[__name__]."""
    import types
    glue = _load_core('checks_max.py', 'agr_tools_checks_max')
    return glue.run(types.SimpleNamespace(**globals()), _checks_core(), tool, nodes, path)


def _suite_core():
    _checks_core()  # suite_core imports it as agr_tools_checks_core
    return _load_core('suite_core.py', 'agr_tools_suite_core')


def checks_070(tool, nodes=None, select=True, ucx_export=None):
    """0.7.0 read-only pre-delivery checks (suite_max.py reads the scene, suite_core.py judges)."""
    import types
    glue = _load_core('checks_max.py', 'agr_tools_checks_max')
    suite_max = _load_core('suite_max.py', 'agr_tools_suite_max')
    kw = {'ucx_export': ucx_export} if ucx_export is not None else {}
    return suite_max.run(types.SimpleNamespace(**globals()), glue, _suite_core(), tool, nodes, select, **kw)


_edit = None


def _edit_core():
    """Loaded once per session: callers catch edit_core.StalePreview, so its class must stay the same."""
    global _edit
    if _edit is None:
        _edit = _load_core('edit_core.py', 'agr_tools_edit_core')
    return _edit


def edits_080(tool, mode, preview=None, nodes=None, options=None, actor='panel'):
    """0.8 delivery edits (#908): preview -> apply through the glue of EDITS_080, contract of edit_core.py.

    apply accepts only the unaltered preview report of the last answer for the same tool (hash checked here;
    the glue re-checks the scene state with edit_core.require_current). Read-only rows have no apply.
    `options` (JSON object: paths, profile) belong to the preview; the glue records them in the preview plan,
    so apply takes none. An empty stub module answers `status: not_implemented`, so the base ships before A–D.
    Glue call: `<function>(ctx, mode, nodes, preview)`, ctx = agr, core, edit, emax, options."""
    return _journaled(tool, mode, actor, lambda: _dispatch_edit(EDITS_080, READ_080, {}, '#908', tool, mode,
                                                               preview, nodes, options))


def edits_090(tool, mode, preview=None, nodes=None, options=None, actor='panel'):
    """0.9 rows (#979) on the contract of edits_080 / edit_core.py: preview -> apply through the glue of EDITS_090.

    Read rows (READ_090, plan modes `read` and `select`) answer only a preview; `light.check` (`select`) lists the
    offenders in the report and the UI glue selects them. An empty stub module answers `status: not_implemented`
    (issue #979), so the base ships before branches A–D. Glue call and ctx exactly as in edits_080."""
    return _journaled(tool, mode, actor, lambda: _dispatch_edit(EDITS_090, READ_090, GLUE_090, '#979', tool, mode,
                                                               preview, nodes, options))


def edits_100(tool, mode, preview=None, nodes=None, options=None, actor='panel'):
    """1.0 conveyor rows (#1024) on the contract of edits_080 / edit_core.py, glue of EDITS_100.

    Read rows (READ_100) answer only a preview. Apply is a panel/dock press only: actor `mcp` / `agent` gets
    `needs_human` (owner answers 06.11.2026). Agent rows (AGENT_100): request + accept by branch U's glue.
    ctx of the glue as in edits_080 plus `host` (host_max.MaxHost: ObjRef, user props, one undo record).
    An empty stub module answers `status: not_implemented` (issue #1024), so the base ships before F..U."""
    if actor not in ACTORS:
        raise ValueError('unknown actor: ' + repr(actor))

    def run():
        if mode == 'apply' and actor != 'panel' and tool in EDITS_100 and not (actor == 'mcp' and
                                                                                 tool in MCP_APPLY_100):
            raise ValueError('needs_human: apply of ' + tool + ' is confirmed only by a button in the panel/dock')
        return _dispatch_edit(EDITS_100, READ_100, GLUE_100, '#1024', tool, mode, preview, nodes, options)
    return _journaled(tool, mode, actor, run)  # a refused apply is journaled too (native job 20261106-040337)


def _journal_core():
    return _load_core('journal_core.py', 'agr_tools_journal_core')


def _scene_doc():
    try:
        import os
        rt = _rt()
        return os.path.join(str(rt.maxFilePath), str(rt.maxFileName)) if str(rt.maxFileName) else 'untitled'
    except Exception:  # noqa: BLE001 - no Max (unit tests): the journal still gets a line
        return 'untitled'


def journal_counts(report):
    """Counts of a journal line from an edit report (pure)."""
    if not isinstance(report, dict):
        return {}
    plan = report.get('plan') or {}
    return {'objects': len(report.get('objects') or ()),
            'findings': sum(len(o.get('findings') or ()) for o in report.get('objects') or ()),
            'done': len(plan.get('done') or ()), 'skipped': len(plan.get('skipped') or ()),
            'ambiguous': len(plan.get('ambiguous') or ())}


def _journaled(tool, mode, actor, run):
    """Journal hook of branch 0 (#1024, K1): every dispatcher call of edits_080/090/100 (panel, MCP or agent)
    appends ONE line through journal_core.append, also when it fails. A journal write error never hides the tool's
    own result or error; it is printed and the call goes on."""
    import time
    t0 = time.time()
    report, status = None, 'error'
    try:
        report = run()
        status = report.get('status', 'error') if isinstance(report, dict) else 'error'
        return report
    finally:
        try:
            jc = _journal_core()
            doc = _scene_doc()
            plan = (report or {}).get('plan') or {} if isinstance(report, dict) else {}
            jc.append(jc.record(tool, mode, status, journal_counts(report), plan.get('hash'),
                                time.time() - t0, actor, doc), doc)
        except Exception as exc:  # noqa: BLE001
            print('AGR Tools: journal line not written: ' + str(exc)[:200])


def glue_file(core_file, glue=None):
    """Glue file of a core file: <stem>_max.py unless the table names an exception (GLUE_090)."""
    if not core_file.endswith('_core.py'):
        raise ValueError('core file must end with _core.py: ' + repr(core_file))
    return (glue or {}).get(core_file) or core_file[:-len('_core.py')] + '_max.py'


def _dispatch_edit(table, read, glue_map, issue, tool, mode, preview, nodes, options):
    import types
    if not isinstance(tool, str) or tool not in table:
        raise ValueError('unsupported edit tool: ' + repr(tool))
    edit = _edit_core()
    if mode not in edit.MODES:
        raise ValueError('unsupported edit mode: ' + repr(mode))
    if options is not None:
        if not isinstance(options, dict):
            raise ValueError('options must be a JSON object')
        edit.canonical(options)
    if mode == 'apply':
        if tool in read:
            raise ValueError(tool + ' is read-only: there is no apply')
        if preview is None:
            raise ValueError('apply needs the preview report of the last answer')
        if options is not None:
            raise ValueError('apply takes only the preview; options belong to the preview')
        edit.check_preview(tool, preview)
    elif preview is not None:
        raise ValueError('preview mode takes no preview argument')
    core_file, fn_name = table[tool]
    stem = core_file[:-len('_core.py')]
    glue_name = glue_file(core_file, glue_map)
    glue = _load_core(glue_name, 'agr_tools_' + glue_name[:-len('.py')])
    fn = getattr(glue, fn_name, None)
    if fn is None:
        return edit.not_implemented(tool, mode, issue)
    if mode == 'apply':
        _require_stage_gate1(preview)
    ctx = types.SimpleNamespace(agr=types.SimpleNamespace(**globals()), edit=edit,
                                core=_load_core(core_file, 'agr_tools_' + stem + '_core'),
                                emax=_load_core('edit_max.py', 'agr_tools_edit_max'), options=dict(options or {}))
    if table is EDITS_100:
        ctx.host = _load_core('host_max.py', 'agr_tools_host_max').MaxHost()
    report = fn(ctx, mode, nodes, preview)
    edit.validate_report(report, table)
    if report['tool'] != tool or (report['status'] != 'not_implemented' and report['plan']['mode'] != mode):
        raise ValueError('edit glue answered another tool/mode: ' + repr((report['tool'], report['plan']['mode'])))
    return report


def suite_path():
    """The plan master table shipped in the package (agr-tools-suite.json), else the repo copy."""
    from pathlib import Path
    here = Path(__file__).resolve().parent
    for p in (here / 'agr-tools-suite.json', here.parents[2] / 'docs' / 'plans' / 'agr-tools-suite.json'):
        if p.is_file():
            return str(p)
    raise ValueError('agr-tools-suite.json not found next to runtime.py')


def reports_dir(scene=None):
    """Per-scene folder of the last reports (for the «Путь» live status); outside the scene folder."""
    import hashlib
    import os
    if scene is None:
        rt = _rt()
        scene = os.path.join(str(rt.maxFilePath), str(rt.maxFileName)) if str(rt.maxFileName) else '<untitled>'
    base = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~')
    key = hashlib.sha1(os.path.normcase(os.path.abspath(scene)).encode('utf-8')).hexdigest()[:16]         if scene != '<untitled>' else 'untitled'
    return os.path.join(base, 'AGRTools', 'reports', key)


def remember(report, folder=None):
    """Keep the last report of each tool for this scene; the write goes to a .partial then replaces."""
    import os
    folder = folder or reports_dir()
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, report['tool'] + '.json')
    tmp = target + '.partial'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, allow_nan=False)
    os.replace(tmp, target)
    return target


def last_reports(folder=None):
    """{tool: report} of this scene; unreadable or invalid files are skipped (they count as not run)."""
    import os
    folder = folder or reports_dir()
    out = {}
    if not os.path.isdir(folder):
        return out
    for name in sorted(os.listdir(folder)):
        if not name.endswith('.json'):
            continue
        try:
            with open(os.path.join(folder, name), encoding='utf-8') as f:
                rep_ = parse_report(f.read())
        except Exception:  # noqa: BLE001 - a broken file is not a pass
            continue
        out[rep_['tool']] = rep_
    return out


def _targets(nodes):
    rt = _rt()
    if nodes is None:
        nodes = list(rt.selection) or list(rt.geometry)
    nodes = list(nodes)
    if not nodes:
        raise ValueError('empty target set')
    handles = []
    for n in nodes:
        if not rt.isValidNode(n) or not rt.canConvertTo(n, rt.Editable_Poly):
            raise ValueError('unsupported geometry: ' + str(n))
        handles.append(int(rt.getHandleByAnim(n)))
    if len(set(handles)) != len(handles):
        raise ValueError('duplicate target handle')
    return nodes


def _entry(n, findings):
    return {'handle': int(_rt().getHandleByAnim(n)), 'name': str(n.name), 'findings': findings}


def _finding(code, ids=(), detail=''):
    return {'code': code, 'ids': sorted(set(int(i) for i in ids)), 'detail': detail}


def _report(tool, entries, nodes, select=True, extra=None):
    # Same rule as parse_report: a review-level code is still a finding, so the status is 'fail'.
    report = {'schema': 1, 'tool': tool,
              'status': 'fail' if any(o['findings'] for o in entries) else 'pass', 'objects': entries}
    if extra:
        report.update(extra)
    parse_report(json.dumps(report, allow_nan=False))
    if select:
        _rt().select([n for n, o in zip(nodes, entries) if o['findings']])
    return report


def _poly_copy(n):
    import math
    rt = _rt()
    copy = rt.copy(n)
    try:
        rt.convertToPoly(copy)
        nv, nf = int(rt.polyop.getNumVerts(copy)), int(rt.polyop.getNumFaces(copy))
        if not nv or not nf:
            raise ValueError('empty mesh: ' + str(n.name))
        for i in range(1, nv + 1):
            p = rt.polyop.getVert(copy, i)
            if not all(math.isfinite(float(v)) for v in (p.x, p.y, p.z)):
                raise ValueError('non-finite vertex: ' + str(n.name))
        return copy
    except Exception:
        rt.delete(copy)
        raise


def _reject_vertex_boundary(points, tolerance):
    """Reject the native float32 ambiguity band, without changing checker tolerance."""
    import itertools
    import math
    cells = {}
    width = tolerance * (1 + 2e-7)
    for p in points:
        key = tuple(math.floor(x / width) for x in p)
        for offset in itertools.product((-1, 0, 1), repeat=3):
            for q in cells.get(tuple(k + d for k, d in zip(key, offset)), ()):
                if math.isclose(math.dist(p, q), tolerance, rel_tol=2e-7, abs_tol=0):
                    raise ValueError('vertex exactly at threshold (float32 ambiguity); no clean verdict')
        cells.setdefault(key, []).append(p)


def master_topology(nodes=None):
    """Read polygon degrees on evaluated Poly copies BEFORE any export triangulation.

    Callable from the AGR Tools Python listener; never changes source geometry or
    selection. Full per-object triangle counts/shares remain visible in the result.
    """
    rt = _rt()
    inventory, source_ids, dropped = [], [], []
    for n in _targets(nodes):
        copy = _poly_copy(n)
        try:
            # pymxs BitArray iterates boolean flags, NOT selected face IDs.
            dead = {i for i, flag in enumerate(rt.polyop.getDeadFaces(copy), 1) if flag}
            live = [i for i in range(1, int(rt.polyop.getNumFaces(copy)) + 1) if i not in dead]
            inventory.append({'name': str(n.name), 'face_degrees': [
                len(rt.polyop.getFaceVerts(copy, i)) for i in live]})
            source_ids.append(live)
            if dead:
                dropped.append({'name': str(n.name), 'face_ids': sorted(dead),
                                'reason': 'native dead polygon slots'})
        finally:
            rt.delete(copy)
    report = _load_core('master_topology_core.py', 'agr_tools_master_topology').check(inventory)
    for row, ids in zip(report['objects'], source_ids):
        row['ngon_face_ids'] = [ids[i - 1] for i in row['ngon_face_ids']]
    report['dropped'] = dropped
    return report


def xview(nodes=None, on_item=None):
    """Native checker on evaluated temporary copies; original geometry is untouched."""
    rt = _rt()
    nodes = _targets(nodes)
    scale = float(rt.units.decodeValue('1m'))
    import math
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError('invalid system units')
    rt.execute('''fn agrNativeXView n vt ft = (
        local rv = #(); local rf = #()
        OverlappingVertices.tolerance = vt
        OverlappingFaces.tolerance = ft
        local tv = OverlappingVertices.Check currentTime n &rv
        local tf = OverlappingFaces.Check currentTime n &rf
        if tv != #vertices do throw ("OverlappingVertices failed: " + tv as string)
        if tf != #faces do throw ("OverlappingFaces failed: " + tf as string)
        -- A wider float32 ambiguity probe may reject, never supply findings.
        -- The reported findings above always use the unchanged 5 mm threshold.
        local guard = #()
        OverlappingFaces.tolerance = ft * (1 + 2e-7)
        local tg = OverlappingFaces.Check currentTime n &guard
        if tg != #faces do throw ("OverlappingFaces guard failed: " + tg as string)
        for id in guard where findItem rf id == 0 do
            throw "face exactly at threshold (float32 ambiguity); no clean verdict"
        #(rv, rf)
    )''')
    previous = (rt.OverlappingVertices.tolerance, rt.OverlappingFaces.tolerance)
    entries = []
    try:
        for n in nodes:
            copy = _poly_copy(n)
            try:
                # Native xView reads object-space vertices. Detach the disposable
                # copy (Max preserves its world transform), then bake scale/shear
                # into its mesh. Both native checkers and the boundary guard now
                # measure physical system-unit distances, including parent scale.
                # Never reset transforms on the original or its shared base.
                copy.parent = None
                rt.resetXForm(copy)
                rt.collapseStack(copy)
                rt.convertToPoly(copy)
                _reject_vertex_boundary([tuple(float(v) for v in rt.polyop.getVert(copy, i))
                                         for i in range(1, int(rt.polyop.getNumVerts(copy)) + 1)], 0.002 * scale)
                result = rt.agrNativeXView(copy, 0.002 * scale, 0.005 * scale)
                findings = []
                for ids, code in zip(result, ('overlap_vertices', 'overlap_faces')):
                    if len(ids):
                        findings.append(_finding(code, ids))
                entries.append(_entry(n, findings))
            finally:
                rt.delete(copy)
            if on_item is not None:
                on_item()
    finally:
        rt.OverlappingVertices.tolerance, rt.OverlappingFaces.tolerance = previous
    return _report('xview', entries, nodes)


def matid(nodes=None, on_item=None):
    """Native per-face IDs, no remapping; a Multimaterial slot must be listed exactly once and filled
    (_max_submaterial wrap=False): a matID outside materialIDList is empty_slot although the FBX export wraps it (#844)."""
    rt = _rt()
    nodes = _targets(nodes)
    entries = []
    for n in nodes:
        copy = _poly_copy(n)
        try:
            bad, empty, slots = [], [], []
            material = n.material
            for face in range(1, int(rt.polyop.getNumFaces(copy)) + 1):
                mid = int(rt.polyop.getFaceMatID(copy, face))
                if mid >= 1001:  # same working-ID ceiling as geometry.checks [D030]
                    bad.append(face)
                if mid <= 0:
                    empty.append(face)
                if material is not None and rt.classOf(material) == rt.MultiMaterial:
                    if _max_submaterial(material, mid, wrap=False) is None:
                        slots.append(face)
            fs = []
            for code, ids in (('udim_id', bad), ('empty_id', empty), ('empty_slot', slots)):
                if ids:
                    fs.append(_finding(code, ids))
            if material is None:
                fs.append(_finding('missing_material', range(1, int(rt.polyop.getNumFaces(copy)) + 1)))
            entries.append(_entry(n, fs))
        finally:
            rt.delete(copy)
        if on_item is not None:
            on_item()
    return _report('matid', entries, nodes)


def _owners(n):
    rt = _rt()
    materials, seen = [], set()

    def visit(m):
        if m is None:
            return
        handle = int(rt.getHandleByAnim(m))
        if handle in seen:
            return
        seen.add(handle)
        materials.append(m)
        for i in range(1, int(rt.getNumSubMtls(m)) + 1):
            visit(rt.getSubMtl(m, i))
    visit(n.material)
    return {'base': [n.baseObject], 'node': [n], 'modifiers': list(n.modifiers), 'materials': materials}


def _attributes(owner):
    rt = _rt()
    return [rt.custAttributes.get(owner, i, baseObject=False)
            for i in range(1, int(rt.custAttributes.count(owner, baseObject=False)) + 1)]


def snapshot(nodes=None):
    """Read-only scene fingerprint and the exact existing hygiene checker schema."""
    rt = _rt()
    nodes = _targets(nodes)
    result = []
    for n in nodes:
        if rt.classOf(n.baseObject) not in (rt.Editable_Poly, rt.Editable_Mesh):
            raise ValueError('unsupported cleanup base class: ' + str(n.name))
        mesh = rt.snapshotAsMesh(n)
        if not int(mesh.numfaces) or not int(mesh.numverts):
            raise ValueError('empty mesh: ' + str(n.name))
        owners = _owners(n)
        attributes = {k: [str(rt.classOf(a)) for owner in values for a in _attributes(owner)]
                      for k, values in owners.items()}
        values = {k: [[str(rt.getProperty(a, p)) for p in rt.getPropNames(a)]
                      for owner in group for a in _attributes(owner)] for k, group in owners.items()}
        channels = [ch for ch in range(1, 100) if rt.meshop.getMapSupport(mesh, ch)]
        geometry = {'vertices': [[float(v) for v in rt.getVert(mesh, i)] for i in range(1, int(mesh.numverts) + 1)],
                    'faces': [str(rt.getFace(mesh, i)) for i in range(1, int(mesh.numfaces) + 1)],
                    'ids': [int(rt.getFaceMatID(mesh, i)) for i in range(1, int(mesh.numfaces) + 1)],
                    'maps': {str(ch): {'vertices': [str(rt.meshop.getMapVert(mesh, ch, i))
                              for i in range(1, int(rt.meshop.getNumMapVerts(mesh, ch)) + 1)],
                              'faces': [str(rt.meshop.getMapFace(mesh, ch, i))
                              for i in range(1, int(rt.meshop.getNumMapFaces(mesh, ch)) + 1)]} for ch in channels}}
        # Numeric coordinates must not serialize as NaN/Infinity.
        json.dumps(geometry, allow_nan=False)
        result.append({'handle': int(rt.getHandleByAnim(n)), 'name': str(n.name),
                       'geometry': geometry, 'attribute_values': values,
                       'material': str(n.material),
                       'hygiene': {'name': str(rt.getHandleByAnim(n)), 'custom_attributes': attributes,
                                   'user_props': str(rt.getUserPropBuffer(n)), 'map_channels': channels}})
    return result


def cleanup_preview(nodes=None, options=None):
    """No mutation; use our already-tested repair planner, shipped as an AST slice.

    `options` (0.9 base, #979): opt-in passes `channels` / `keys`, both off by default, validated by
    export_core.cleanup_options and handed to export_core._cleanup_channels; recorded in the preview so apply
    re-plans with exactly them. What an option does is branch E3's work."""
    import importlib.util
    from pathlib import Path
    export = _load_core('export_core.py', 'agr_tools_export')
    opts = export.cleanup_options(options)
    spec = importlib.util.spec_from_file_location('agr_tools_hygiene', Path(__file__).with_name('hygiene_core.py'))
    core = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(core)
    repair_plan = core.repair_plan
    nodes = _targets(nodes)
    state = snapshot(nodes)
    facts = [_cleanup_facts(n) for n in nodes]
    plan = export.cleanup_plan(repair_plan([o['hygiene'] for o in state]), facts, opts)
    channels = [export._cleanup_channels(item['actions'], opts) for item in plan['objects']]
    entries = []
    for n, item in zip(nodes, plan['objects']):
        if item['unrepairable']:
            raise ValueError(str(n.name) + ': ' + '; '.join(item['unrepairable']))
        entries.append(_entry(n, [_finding(a['action'], detail=json.dumps(a, sort_keys=True))
                                  for a in item['actions']]))
    return {'state': state, 'facts': facts, 'plan': plan, 'options': opts, 'channels': channels,
            'report': _report('cleanup', entries, nodes, select=False)}


# Animation keys under an animatable (node, its stack, its material), counted or deleted (#979 export.cleanup keys).
# Leaf controllers only, each once: Position XYZ repeats the keys of X/Y/Z, a material parameter can be reached by
# two subAnim paths (jobs 20261105-144144-6b9bc700, 20261105-144414-41248262).
_KEYS_FN = '''fn agrCleanupKeys a del seen = (
    local n = 0
    if a != undefined do (
        for i = 1 to a.numSubs do (
            local s = a[i]
            if s != undefined do (
                local c = s.controller
                if c != undefined and isController c and c.numSubs == 0 do (  -- leaves only: no double count
                    local h = getHandleByAnim c
                    if findItem seen h == 0 do (
                        append seen h
                        local k = numKeys c
                        if k > 0 do (n += k; if del do deleteKeys c #allKeys)
                    )
                )
                n += agrCleanupKeys s del seen
            )
        )
    )
    n
)'''


def _cleanup_keys(n, delete=False):
    rt = _rt()
    fn = rt.execute(_KEYS_FN)
    seen = rt.Array()  # a controller reached twice (material params) counts once
    count = int(fn(n, delete, seen))
    if n.material is not None:
        count += int(fn(n.material, delete, seen))
    return count


def _cleanup_facts(n):
    """Vertex channels 0/-1/-2 present on the node's mesh and its animation key count (export_core.cleanup_facts)."""
    rt = _rt()
    mesh = rt.snapshotAsMesh(n)
    try:
        chans = [ch for ch in (0, -1, -2) if rt.meshop.getMapSupport(mesh, ch)]
    finally:
        rt.delete(mesh)
    return {'vertex_channels': chans, 'keys': _cleanup_keys(n)}


def cleanup_apply(nodes, preview):
    """Apply only a current, unaltered preview to fresh deep export-copy nodes (options come from the preview)."""
    _require_gate1(live_scene=True)
    rt = _rt()
    nodes = _targets(nodes)
    if not isinstance(preview, dict):
        raise ValueError('stale or altered cleanup preview; run dry-run again')
    current = cleanup_preview(nodes, preview.get('options'))
    if preview != current:
        raise ValueError('stale or altered cleanup preview; run dry-run again')
    copies = []
    try:
        for n, item in zip(nodes, current['plan']['objects']):
            c = rt.copy(n)
            copies.append(c)
            c.name = rt.uniqueName(str(n.name) + '_AGR_export_')
            if n.material is not None:
                c.material = rt.copy(n.material)
            for group in _owners(c).values():
                for owner in group:
                    for i in range(len(_attributes(owner)), 0, -1):
                        rt.custAttributes.delete(owner, i, baseObject=False)
            for ch in item['cleaned']['map_channels']:
                if ch != 1:
                    raise ValueError('unmapped cleaned map channel: ' + str(ch))
            for ch in current['state'][len(copies) - 1]['hygiene']['map_channels']:
                if ch > 1:
                    api = rt.polyop if rt.classOf(c.baseObject) == rt.Editable_Poly else rt.meshop
                    api.setMapSupport(c.baseObject, ch, False)
            rt.setUserPropBuffer(c, item['cleaned']['user_props'])
            export = _load_core('export_core.py', 'agr_tools_export')
            for op in export.cleanup_scene_ops(item, current['options']):  # opt-in only (#979)
                if op[0] == 'vertex_channel':
                    api = rt.polyop if rt.classOf(c.baseObject) == rt.Editable_Poly else rt.meshop
                    api.setMapSupport(c.baseObject, op[1], False)
                elif op[0] == 'keys':
                    _cleanup_keys(c, delete=True)
        after = cleanup_preview(copies, current['options'])['report']
        if after['status'] != 'pass':
            raise RuntimeError('cleanup verification failed: ' + json.dumps(after))
        if snapshot(nodes) != current['state'] or [_cleanup_facts(n) for n in nodes] != current['facts']:
            raise RuntimeError('originals changed during cleanup')
        rt.select(copies)
        return copies, after
    except Exception:
        if copies:
            rt.delete(copies)
        raise


def _load_core(filename, module_name):
    import importlib.util
    import sys
    from pathlib import Path
    path = Path(__file__).with_name(filename)
    if not path.is_file():
        raise ValueError('missing bundled core: ' + filename)
    spec = importlib.util.spec_from_file_location(module_name, path)
    core = importlib.util.module_from_spec(spec)
    # dataclasses resolve the class module through sys.modules during class creation.
    sys.modules[module_name] = core
    spec.loader.exec_module(core)
    return core


def _max_array(values):
    return _rt().execute('#(' + ','.join(str(int(v)) for v in values) + ')')


def _as_indices(face):
    if hasattr(face, 'count'):
        return [int(face[i]) for i in range(int(face.count))]
    return [int(face.x), int(face.y), int(face.z)]


def _edit_target(n):
    """(api, target, is_mesh) for base-object channel-1 edits; other classes are named errors."""
    rt = _rt()
    kind = rt.classOf(n.baseObject)
    if kind == rt.Editable_Poly:
        return rt.polyop, n, False
    if kind == rt.Editable_Mesh:
        # meshop has no getFaceVerts/getFaceMatID: triangles come from the global
        # getFace/getFaceMatID, map faces are Point3 triangles.
        return rt.meshop, n.baseObject, True
    raise ValueError('unsupported geometry: {} ({})'.format(n.name, kind))


def _read_channel(n):
    """Base-object channel 1. Missing, empty and non-finite data are errors."""
    import math
    rt = _rt()
    api, target, is_mesh = _edit_target(n)
    if not api.getMapSupport(target, 1):
        raise ValueError('missing UV channel 1: ' + str(n.name))
    nv = int(api.getNumVerts(target))
    nf = int(api.getNumFaces(target))
    nu = int(api.getNumMapVerts(target, 1))
    if not nv or not nf or not nu:
        raise ValueError('empty mesh: ' + str(n.name))
    vertices, uvs, faces, fuv, ids = [], [], [], [], []
    for i in range(1, nv + 1):
        # polyop.getVert(node) is world space; meshop.getVert(base) needs node: for world space.
        p = api.getVert(target, i, node=n) if is_mesh else api.getVert(target, i)
        point = (float(p.x), float(p.y), float(p.z))
        if not all(math.isfinite(c) for c in point):
            raise ValueError('non-finite vertex: ' + str(n.name))
        vertices.append(point)
    for i in range(1, nu + 1):
        p = api.getMapVert(target, 1, i)
        point = (float(p.x), float(p.y))
        if not all(math.isfinite(c) for c in point):
            raise ValueError('non-finite UV: ' + str(n.name))
        uvs.append(point)
    for i in range(1, nf + 1):
        if is_mesh:
            # getFace/getFaceMatID take a TriMesh, not the Editable_Mesh base object.
            face = _as_indices(rt.getFace(target.mesh, i))
            mid = rt.getFaceMatID(target.mesh, i)
        else:
            face = _as_indices(api.getFaceVerts(target, i))
            mid = api.getFaceMatID(target, i)
        faces.append([int(v) - 1 for v in face])
        fuv.append([int(v) - 1 for v in _as_indices(api.getMapFace(target, 1, i))])
        ids.append(int(mid))
    return {'vertices': vertices, 'uvs': uvs, 'faces': faces, 'face_uvs': fuv, 'ids': ids}


def _write_channel(n, uvs, face_uvs):
    rt = _rt()
    api, target, is_mesh = _edit_target(n)
    if is_mesh and any(len(indices) != 3 for indices in face_uvs):
        raise ValueError('non-triangle UV face: ' + str(n.name))
    api.setMapSupport(target, 1, True)
    api.setNumMapVerts(target, 1, len(uvs))
    for i, (u, v) in enumerate(uvs, 1):
        api.setMapVert(target, 1, i, rt.point3(float(u), float(v), 0.0))
    for face, indices in enumerate(face_uvs, 1):
        if is_mesh:
            a, b, c = (float(i + 1) for i in indices)
            api.setMapFace(target, 1, face, rt.point3(a, b, c))
        else:
            api.setMapFace(target, 1, face, _max_array([i + 1 for i in indices]))
    if is_mesh:
        rt.update(n)


def _prop(n, key):
    raw = _rt().getUserProp(n, key)
    if raw is None:
        return None
    text = str(raw).strip()
    if text in ('', 'undefined', 'None'):
        return None
    return text


_SUBMATERIAL_INDEX = None
_LISTED_INDEX = None


def _max_submaterial(material, mid, wrap=True):
    """Sub-material a face with matID `mid` gets in the 3ds Max FBX export (the ID wraps by the highest
    listed ID, checks_core.max_submaterial_index), or None when that slot is absent or empty.
    wrap=False: `mid` itself must be listed (checks_core.listed_submaterial_index) - the MatID check
    and the export empty_slot block a wrapped matID (#844)."""
    global _SUBMATERIAL_INDEX, _LISTED_INDEX
    if _SUBMATERIAL_INDEX is None:  # load the core once, not once per face
        core = _checks_core()
        _SUBMATERIAL_INDEX, _LISTED_INDEX = core.max_submaterial_index, core.listed_submaterial_index
    ids = [int(material.materialIDList[i]) for i in range(len(material.materialIDList))]
    i = (_SUBMATERIAL_INDEX if wrap else _LISTED_INDEX)(mid, ids)
    return None if i is None else material.materialList[i]


def _material_names(n, face_ids):
    rt = _rt()
    mat = n.material
    if mat is None:
        raise ValueError('missing material: ' + str(n.name))
    if rt.classOf(mat) == rt.MultiMaterial:
        names = []
        for mid in face_ids:
            sub = _max_submaterial(mat, int(mid))
            if sub is None:
                raise ValueError(f'material slot {mid} has no definition')
            names.append(str(sub.name))
        return names
    return [str(mat.name)] * len(face_ids)


def _submaterials(n):
    rt = _rt()
    mat = n.material
    if mat is None:
        raise ValueError('missing material: ' + str(n.name))
    if rt.classOf(mat) == rt.MultiMaterial:
        found = {}
        for i in range(len(mat.materialIDList)):
            sub = mat.materialList[i]
            if sub is None:
                raise ValueError(f"material slot {int(mat.materialIDList[i])} has no definition")
            name = str(sub.name)
            if name in found and found[name] is not sub:
                raise ValueError('duplicate material name: ' + name)
            found[name] = sub
        return found
    return {str(mat.name): mat}


def _period_map(n, names):
    text = _prop(n, 'AGR_UV_PERIODS')
    if text is None:
        raise ValueError(f"material {next(iter(dict.fromkeys(names)))!r} has no period entry (repeating or None)")
    mapping = {}
    for part in text.split(';'):
        part = part.strip()
        if not part:
            continue
        if '=' not in part:
            raise ValueError('partial UV period entry: ' + part)
        name, val = (piece.strip() for piece in part.split('=', 1))
        if name in mapping:
            raise ValueError('duplicate key: ' + name)
        if val.lower() == 'none':
            mapping[name] = None
            continue
        bits = [b.strip() for b in val.split(',')]
        if len(bits) != 2:
            raise ValueError(f"material {name!r}: period must be (pu, pv) or None, got {val!r}")
        try:
            mapping[name] = (float(bits[0]), float(bits[1]))
        except ValueError:
            raise ValueError(f"material {name!r}: period must be (pu, pv) or None, got {val!r}") from None
    return mapping


def _target_tile(n):
    text = _prop(n, 'AGR_UV_TARGET')
    if text is None:
        return 1001
    try:
        value = float(text)
    except ValueError:
        raise ValueError('unmapped target tile: ' + text) from None
    if not value.is_integer():
        raise ValueError('unmapped target tile: ' + text)
    return int(value)


def _nudge_plan(result):
    islands, findings = [], []
    for island in result.islands:
        entry = {'faces': [f + 1 for f in island['faces']],
                 'steps': [int(island['steps'][0]), int(island['steps'][1])],
                 'shift': [float(island['shift'][0]), float(island['shift'][1])],
                 'materials': [str(m) for m in island['materials']],
                 'reason': island['reason']}
        islands.append(entry)
        if entry['steps'] != [0, 0]:
            findings.append(_finding('tile_move', entry['faces'], json.dumps(
                {'materials': entry['materials'], 'reason': entry['reason'],
                 'shift': entry['shift'], 'steps': entry['steps']}, sort_keys=True)))
    return islands, findings


def nudge_preview(nodes=None):
    """Dry-run. Channel-1 islands move by the bundled uv_nudge slice; the scene is unchanged."""
    core = _load_core('uv_nudge_core.py', 'agr_tools_uv_nudge')
    nodes = _targets(nodes)
    state, plans, entries = [], [], []
    for n in nodes:
        mesh = _read_channel(n)
        names = _material_names(n, mesh['ids'])
        result = core.nudge_repeating_islands(
            mesh['uvs'], mesh['face_uvs'], names, _period_map(n, names), target_tile=_target_tile(n))
        islands, findings = _nudge_plan(result)
        covered = sorted(f for island in islands for f in island['faces'])
        if covered != list(range(1, len(mesh['faces']) + 1)):
            raise ValueError('nudge dropped a face without a reason')
        state.append(mesh)
        plans.append({'uvs': result.uv, 'face_uvs': mesh['face_uvs'], 'islands': islands})
        entries.append(_entry(n, findings))
    report = _report('nudge', entries, nodes, select=False, extra={
        'plan': {'islands': [i for plan in plans for i in plan['islands']], 'dropped': []}})
    return {'state': state, 'plans': plans, 'report': report}


def _apply_uv(nodes, preview, current, label):
    rt = _rt()
    copies = []
    try:
        for n, plan in zip(nodes, current['plans']):
            c = rt.copy(n)
            copies.append(c)
            c.name = rt.uniqueName(str(n.name) + label)
            # Node user properties carry the explicit period and atlas settings.
            rt.setUserPropBuffer(c, rt.getUserPropBuffer(n))
            if n.material is not None:
                c.material = rt.copy(n.material)
            _write_channel(c, plan['uvs'], plan['face_uvs'])
            written = _read_channel(c)
            for got, exp in zip(written['uvs'], plan['uvs']):
                assert_uv_close(got, exp)
            if written['vertices'] != current['state'][len(copies) - 1]['vertices']:
                raise RuntimeError('export copy geometry changed')
        if [ _read_channel(n)['uvs'] for n in nodes ] != [item['uvs'] for item in preview['state']]:
            raise RuntimeError('originals changed during apply')
        rt.select(copies)
        return copies
    except Exception:
        if copies:
            rt.delete(copies)
        raise


def nudge_apply(nodes, preview):
    """Apply a current nudge preview to new export copies only."""
    _require_gate1(live_scene=True)
    nodes = _targets(nodes)
    current = nudge_preview(nodes)
    if preview['report'] != current['report'] or preview['plans'] != current['plans']:
        raise ValueError('stale or altered nudge preview; run dry-run again')
    copies = _apply_uv(nodes, preview, current, '_AGR_nudge_')
    after = nudge_preview(copies)['report']
    return copies, after


def _channels(color):
    if isinstance(color, (tuple, list)):
        if len(color) < 4:
            raise ValueError('partial material bitmap')
        return tuple(int(round(float(c))) for c in color[:4])
    return (int(round(float(color.r))), int(round(float(color.g))), int(round(float(color.b))),
            int(round(float(color.a))))


def bitmap_rows(width, height, read_span):
    """Read one scanline per row. A single ``width * height`` span stops at the first row."""
    if width <= 0 or height <= 0:
        raise ValueError('material bitmap has no pixels')
    rgb, alpha = [], []
    for y in range(height):
        pixels = list(read_span(0, y, width))
        if len(pixels) != width:
            raise ValueError('partial material bitmap')
        row, arow = [], []
        for color in pixels:
            r, g, b, a = _channels(color)
            row.append((r, g, b))
            arow.append(a)
        rgb.append(row)
        alpha.append(arow)
    return rgb, alpha


# Bitmaptexture coordinates the atlas can consume. Anything else is rejected by name
# before a copy, an atlas file or a replacement material exists.
MAP_COORD_TOL = 1e-9
NEUTRAL_MAP_COORDINATES = (
    ('U_Tiling', 1.0, 'float'),
    ('V_Tiling', 1.0, 'float'),
    ('U_Offset', 0.0, 'float'),
    ('V_Offset', 0.0, 'float'),
    ('U_Angle', 0.0, 'float'),
    ('V_Angle', 0.0, 'float'),
    ('W_Angle', 0.0, 'float'),
    ('U_Mirror', False, 'bool'),
    ('V_Mirror', False, 'bool'),
    ('U_Tile', True, 'bool'),
    ('V_Tile', True, 'bool'),
    ('mapChannel', 1, 'int'),
)


def format_map_coordinate_value(value):
    """Stable `<setting>=<value>` text. Non-finite floats stay visible as nan/inf."""
    import math
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value):
            return 'nan'
        if math.isinf(value):
            return 'inf' if value > 0 else '-inf'
        nearest = round(value)
        if abs(value - nearest) <= MAP_COORD_TOL:
            return str(int(nearest))
        return format(value, '.12g')
    return 'unreadable'


def unsupported_map_coordinate(material, slot, setting, value):
    shown = 'unreadable' if value == 'unreadable' else format_map_coordinate_value(value)
    return f'unsupported map coordinate: {material} {slot} {setting}={shown}'


def assert_neutral_map_coordinates(material, slot, values):
    """Accept only the neutral coordinate contract. Missing and non-finite values are errors."""
    import math
    if not isinstance(values, dict):
        raise ValueError(unsupported_map_coordinate(material, slot, 'coords', 'unreadable'))
    for setting, expected, kind in NEUTRAL_MAP_COORDINATES:
        if setting not in values:
            raise ValueError(unsupported_map_coordinate(material, slot, setting, 'unreadable'))
        value = values[setting]
        if kind == 'float':
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(unsupported_map_coordinate(material, slot, setting, 'unreadable'))
            number = float(value)
            if not math.isfinite(number) or abs(number - float(expected)) > MAP_COORD_TOL:
                raise ValueError(unsupported_map_coordinate(material, slot, setting, number))
        elif kind == 'bool':
            if not isinstance(value, bool) or value != expected:
                shown = value if isinstance(value, bool) else 'unreadable'
                raise ValueError(unsupported_map_coordinate(material, slot, setting, shown))
        elif kind == 'int':
            if isinstance(value, bool) or not isinstance(value, int) or int(value) != expected:
                shown = value if isinstance(value, int) and not isinstance(value, bool) else 'unreadable'
                raise ValueError(unsupported_map_coordinate(material, slot, setting, shown))
        else:
            raise ValueError(unsupported_map_coordinate(material, slot, setting, 'unreadable'))


def _coerce_map_coordinate(raw, kind):
    import math
    if kind == 'float':
        if isinstance(raw, bool):
            raise TypeError('coordinate is not a float')
        return float(raw)
    if kind == 'bool':
        if isinstance(raw, bool):
            return bool(raw)
        raise TypeError('coordinate is not a bool')
    if kind == 'int':
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise TypeError('coordinate is not an int')
        return int(raw)
    raise TypeError('unknown coordinate kind')


def _read_map_coordinates(tex):
    """Read supported StandardUVGen fields. A failure is unreadable, never neutral."""
    rt = _rt()
    try:
        coords = tex.coords
        coords_class = str(rt.classOf(coords))
    except Exception:
        raise ValueError('unreadable:coords')
    if coords is None or coords_class in ('undefined', 'UndefinedClass', 'None', ''):
        raise ValueError('unreadable:coords')
    values = {}
    for setting, _expected, kind in NEUTRAL_MAP_COORDINATES:
        try:
            raw = getattr(coords, setting)
        except Exception:
            raise ValueError('unreadable:' + setting)
        try:
            values[setting] = _coerce_map_coordinate(raw, kind)
        except (TypeError, ValueError):
            raise ValueError('unreadable:' + setting)
    return values


def _require_neutral_bitmap_coordinates(material, slot, tex):
    try:
        values = _read_map_coordinates(tex)
    except ValueError as exc:
        text = str(exc)
        if text.startswith('unreadable:'):
            raise ValueError(unsupported_map_coordinate(material, slot, text.split(':', 1)[1], 'unreadable')) from exc
        raise
    assert_neutral_map_coordinates(material, slot, values)


def _bitmap_texture(tex):
    return _map_assigned(tex) and _rt().classOf(tex) == _rt().Bitmaptexture


def _live_bitmap(tex):
    rt = _rt()
    try:
        live = tex.bitmap
    except Exception:
        live = None
    if live is None:
        return None, False
    try:
        width = int(live.width)
    except Exception:
        return None, False
    if width <= 0:
        return None, False
    return live, False


def _bitmap_rgb(tex, material=None, slot=None):
    rt = _rt()
    if rt.classOf(tex) != rt.Bitmaptexture:
        raise ValueError('unmapped material map class: ' + str(rt.classOf(tex)))
    # Coordinate rejection happens before any pixel read, copy or atlas file.
    if material is not None and slot is not None:
        _require_neutral_bitmap_coordinates(material, slot, tex)
    bm, opened = _live_bitmap(tex)
    filename = str(getattr(tex, 'filename', '') or '')
    if filename not in ('', 'undefined', 'None'):
        from pathlib import Path
        if Path(filename).is_file():
            bm = rt.openBitMap(filename)
            opened = True
            if bm is None:
                raise ValueError('material bitmap cannot be opened: ' + filename)
    if bm is None:
        raise ValueError('material bitmap cannot be opened: ' + filename)
    try:
        w, h = int(bm.width), int(bm.height)
        if w <= 0 or h <= 0:
            raise ValueError('material bitmap has no pixels: ' + filename)

        def read_span(x, y, count, bm=bm):
            return rt.getPixels(bm, rt.point2(x, y), count)

        try:
            return bitmap_rows(w, h, read_span)
        except ValueError as exc:
            if str(exc) == 'partial material bitmap':
                raise ValueError('partial material bitmap: ' + filename) from exc
            raise
    finally:
        if opened:
            rt.close(bm)


def _map_assigned(tex):
    if tex is None:
        return False
    kind = str(_rt().classOf(tex))
    return kind not in ('undefined', 'UndefinedClass', 'None')


def _atlas_materials(n):
    import math
    specs = {}
    for name, mat in _submaterials(n).items():
        diffuse_map = mat.diffuseMap if hasattr(mat, 'diffuseMap') else None
        opacity_map = mat.opacityMap if hasattr(mat, 'opacityMap') else None
        has_diffuse = _map_assigned(diffuse_map)
        has_opacity = _map_assigned(opacity_map)
        # Reject before any bitmap read or export copy. Unsupported opacity is not opaque Kd.
        if has_opacity and not has_diffuse:
            raise ValueError(f"material {name!r}: map_d without map_Kd is not supported")
        if has_diffuse and _bitmap_texture(diffuse_map):
            _require_neutral_bitmap_coordinates(name, 'diffuse', diffuse_map)
        if has_opacity and _bitmap_texture(opacity_map):
            _require_neutral_bitmap_coordinates(name, 'opacity', opacity_map)
        dis = float(mat.opacity) / 100.0
        if not math.isfinite(dis):
            raise ValueError(f"material {name!r}: dissolve {dis} outside 0..1")
        if has_diffuse:
            rgb, alpha = _bitmap_rgb(diffuse_map, name, 'diffuse')
            spec = {'rgb': rgb, 'dissolve': dis}
            if any(a < 255 for row in alpha for a in row):
                spec['alpha'] = alpha
            if has_opacity:
                orgb, oalpha = _bitmap_rgb(opacity_map, name, 'opacity')
                if any(a < 255 for row in oalpha for a in row):
                    spec['opacity_alpha'] = True
                spec['opacity'] = [[px[0] for px in row] for row in orgb]
            specs[name] = spec
        else:
            color = mat.diffuse
            specs[name] = {'color': (int(round(float(color.r))), int(round(float(color.g))),
                                     int(round(float(color.b)))),
                           'dissolve': dis}
    return specs


def _atlas_settings(n):
    mode = _prop(n, 'AGR_ATLAS_MODE')
    if mode not in ('ground', 'oks'):
        raise ValueError('unmapped atlas mode: ' + str(mode))
    size_text = _prop(n, 'AGR_ATLAS_SIZE')
    if size_text not in ('1024', '2048'):
        raise ValueError('unmapped atlas size: ' + str(size_text))
    return mode, int(size_text)


def _unit_m():
    import math
    scale = float(_rt().units.decodeValue('1m'))
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError('invalid system units')
    return 1.0 / scale


def atlas_preview(nodes=None):
    """Dry-run the bundled atlas layout. Reports tiles and cells; the scene is unchanged."""
    core = _load_core('atlas_core.py', 'agr_tools_atlas')
    nodes = _targets(nodes)
    state, plans, entries, images = [], [], [], []
    tiles, cells, sizes, texel = [], {}, [], {}
    for n in nodes:
        mesh = _read_channel(n)
        names = _material_names(n, mesh['ids'])
        mode, size = _atlas_settings(n)
        specs = _atlas_materials(n)
        try:
            # 0.9.0 (#979 R): profile 'npm' of branch B. AGR_ATLAS_SIZE is the largest atlas; shrink returns the
            # smallest npm square (256..2048) that holds the same cells at the same texel (Ground 35 px/m).
            laid = core.pack(mesh['vertices'], mesh['uvs'], mesh['faces'], mesh['face_uvs'], names,
                             specs, mode=mode, size=size, pad=8, unit_m=_unit_m(), target=ATLAS_TARGET_PX_M,
                             profile=ATLAS_PROFILE, shrink=True)
        except core.AtlasError as exc:
            raise ValueError(str(exc)) from exc
        if laid['dropped']:
            raise ValueError('atlas dropped a face: ' + json.dumps(laid['dropped']))
        if len(laid['face_uvs']) != len(mesh['faces']):
            raise ValueError('atlas face count differs from the input')
        changed = []
        for face, (old, new) in enumerate(zip(mesh['face_uvs'], laid['face_uvs']), 1):
            old_pts = [mesh['uvs'][i] for i in old]
            new_pts = [laid['uvs'][i] for i in new]
            moved = len(old_pts) != len(new_pts)
            if not moved:
                for a, b in zip(old_pts, new_pts):
                    try:
                        assert_uv_close(a, b)
                    except ValueError:
                        moved = True
                        break
            if moved:
                changed.append(face)
        findings = [_finding('atlas_cell', changed, json.dumps(
            {'tiles': laid['tiles'], 'cells': laid['cells']}, sort_keys=True))] if changed else []
        state.append(mesh)
        plans.append({'uvs': laid['uvs'], 'face_uvs': laid['face_uvs'], 'tiles': laid['tiles'],
                      'cells': laid['cells'], 'size': laid['size']})
        sizes.append(laid['size'])
        texel.update(laid['texel_px_per_m'])
        images.append({'rgb': laid['rgb'], 'alpha': laid['alpha'], 'size': laid['size'],
                       'cells': laid['cells'], 'kinds': laid['kinds'], 'materials': specs})
        tiles.extend(laid['tiles'])
        for name, box in laid['cells'].items():
            if name in cells and cells[name] != box:
                raise ValueError('duplicate material name: ' + name)
            cells[name] = box
        entries.append(_entry(n, findings))
    report = _report('atlas', entries, nodes, select=False, extra={
        'plan': {'tiles': sorted(set(tiles)), 'cells': cells, 'dropped': [],
                 'atlas': {'profile': ATLAS_PROFILE, 'sizes': sizes, 'texel_px_per_m': texel}}})
    return {'state': state, 'plans': plans, 'report': report, 'images': images}


def save_bitmap(bm):
    """Write the stored 8-bit pixels. PNG alpha is kept, and OCIO does not re-encode them."""
    rt = _rt()
    previous_alpha = rt.execute('pngio.getAlpha()')
    rt.execute('pngio.setAlpha true')
    try:
        try:
            # Max 2026 OCIO converts on save unless this override is set. Gamma 1 is the
            # 2024 path and the fallback where the keyword is absent.
            rt.save(bm, gamma=1.0, outputColorConversion=rt.name('noConversion'))
        except Exception:
            rt.save(bm, gamma=1.0)
    finally:
        rt.execute('pngio.setAlpha ' + ('true' if previous_alpha else 'false'))


def _publish_png(data, label):
    """Write a NEW PNG file (exclusive create, never overwrite), then bind it on a Bitmaptexture.

    0.9.0 (#979 R): the bytes come from atlas_core.atlas_png (stdlib writer of branch B), not from a Max bitmap
    save: the diffuse is 24-bit RGB (colour type 2) in every Max version, the opacity a separate 8-bit grey PNG."""
    import os
    import uuid
    from pathlib import Path
    rt = _rt()
    root = os.environ.get('AGR_TEST_OUTPUT')
    if root:
        folder = Path(root) / 'atlases'
    else:
        folder = Path(str(rt.getDir(rt.name('temp')))) / 'agr-tools-atlases'
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f'{label}-{uuid.uuid4().hex}.png'
    with open(dest, 'xb') as f:
        f.write(data)
    tex = rt.Bitmaptexture()
    tex.name = label
    tex.filename = str(dest)
    return tex


def _bind_atlas(node, image):
    """Point bitmap materials at the generated atlas. Flat Kd plugs keep their colour."""
    specs = image['materials']
    if not any('rgb' in spec for spec in specs.values()):
        return
    rt = _rt()
    # Re-check the copy before any atlas PNG or Bitmaptexture is created.
    for name, mat in _submaterials(node).items():
        if name not in specs or 'rgb' not in specs[name]:
            continue
        diffuse_map = mat.diffuseMap if hasattr(mat, 'diffuseMap') else None
        opacity_map = mat.opacityMap if hasattr(mat, 'opacityMap') else None
        if _bitmap_texture(diffuse_map):
            _require_neutral_bitmap_coordinates(name, 'diffuse', diffuse_map)
        if _bitmap_texture(opacity_map):
            _require_neutral_bitmap_coordinates(name, 'opacity', opacity_map)
    core = _load_core('atlas_core.py', 'agr_tools_atlas')
    diffuse_png, opacity_png = core.atlas_png(image)
    diffuse = _publish_png(diffuse_png, 'AGR_atlas_diffuse')
    opacity = _publish_png(opacity_png, 'AGR_atlas_opacity') if opacity_png is not None else None
    for name, mat in _submaterials(node).items():
        if name not in specs or 'rgb' not in specs[name]:
            continue
        mat.diffuse = rt.color(255, 255, 255)
        mat.opacity = 100.0
        mat.diffuseMap = diffuse
        if opacity is not None:
            mat.opacityMap = opacity


def _atlas_file_readback(copy, image):
    """Headers of the PNG files bound on the copy: the diffuse must be 24-bit RGB (colour type 2, 8 bit) and the
    opacity, when there is one, 8-bit grey (colour type 0), both of the planned size. Fail closed (#979 R)."""
    files = {}
    want = {'diffuseMap': 2, 'opacityMap': 0}
    for name, mat in _submaterials(copy).items():
        spec = image['materials'].get(name)
        if not spec or 'rgb' not in spec:
            continue
        for slot, ctype in want.items():
            if slot == 'opacityMap' and image['alpha'] is None:
                continue
            tex = getattr(mat, slot, None) if hasattr(mat, slot) else None
            if not _bitmap_texture(tex):
                raise RuntimeError('atlas {} of {} is not bound'.format(slot, name))
            path = str(tex.filename)
            with open(path, 'rb') as f:
                data = f.read()
            w, h, depth, got, has_alpha = _checks_core().png_info(data)
            if (w, h, depth, got, has_alpha) != (image['size'], image['size'], 8, ctype, False):
                raise RuntimeError('atlas {} {} is {}x{} {}-bit colour type {} alpha {}; expected {}x{} 8-bit '
                                   'colour type {}'.format(slot, path, w, h, depth, got, has_alpha,
                                                           image['size'], image['size'], ctype))
            files[slot] = {'size': w, 'bit_depth': depth, 'color_type': got}
    return files


def _applied_atlas_report(copies, current):
    """Read back the written UVs. Flat Kd copies are previewed again; a bound atlas is not repacked, its PNG
    headers are read back (24-bit diffuse, separate grey opacity)."""
    entries = []
    tiles, cells, files = [], {}, []
    for copy, plan, image in zip(copies, current['plans'], current['images']):
        written = _read_channel(copy)
        for got, exp in zip(written['uvs'], plan['uvs']):
            assert_uv_close(got, exp)
        if written['face_uvs'] != [list(face) for face in plan['face_uvs']]:
            raise RuntimeError('atlas face UVs do not match the preview')
        bound = any('rgb' in spec for spec in image['materials'].values())
        if bound:
            files.append(_atlas_file_readback(copy, image))
            entries.append(_entry(copy, []))
        else:
            again = atlas_preview([copy])
            if again['report']['objects'][0]['findings']:
                raise RuntimeError('flat atlas copy is not a fixed point')
            entries.append(again['report']['objects'][0])
        tiles.extend(plan['tiles'])
        for name, box in plan['cells'].items():
            if name in cells and cells[name] != box:
                raise ValueError('duplicate material name: ' + name)
            cells[name] = box
    return _report('atlas', entries, copies, select=False, extra={
        'plan': {'tiles': sorted(set(tiles)), 'cells': cells, 'dropped': [],
                 'atlas': dict(current['report']['plan']['atlas'], files=files)}})


def atlas_apply(nodes, preview):
    """Remap UVs on new export copies and bind the matching atlas. Sources stay unchanged."""
    _require_gate1(live_scene=True)
    rt = _rt()
    nodes = _targets(nodes)
    current = atlas_preview(nodes)
    if preview['report'] != current['report'] or preview['plans'] != current['plans']:
        raise ValueError('stale or altered atlas preview; run dry-run again')
    copies = _apply_uv(nodes, preview, current, '_AGR_atlas_')
    try:
        for copy, image in zip(copies, current['images']):
            _bind_atlas(copy, image)
        after = _applied_atlas_report(copies, current)
    except Exception:
        if copies:
            rt.delete(copies)
        raise
    return copies, after


def _matrix_rows(tm):
    """Max Matrix3 exposes row1..row4. A test double may expose ``rows`` instead."""
    if all(hasattr(tm, name) for name in ('row1', 'row2', 'row3', 'row4')):
        rows = []
        for attr in ('row1', 'row2', 'row3', 'row4'):
            row = getattr(tm, attr)
            rows.append((float(row.x), float(row.y), float(row.z)))
        return tuple(rows)
    if hasattr(tm, 'rows'):
        rows = []
        for row in tm.rows:
            if len(row) != 3:
                raise ValueError('partial transform')
            rows.append(tuple(float(c) for c in row))
        if len(rows) != 4:
            raise ValueError('partial transform')
        return tuple(rows)
    raise ValueError('partial transform')


def _bounds_of(points):
    if not points:
        raise ValueError('empty bounds')
    return (
        tuple(min(point[axis] for point in points) for axis in range(3)),
        tuple(max(point[axis] for point in points) for axis in range(3)),
    )


def _read_world(n):
    """Evaluated world-space triangles in metres. Empty and non-finite geometry are errors.

    ``snapshotAsMesh`` is the world-state mesh (modifiers and the node transform).
    With no modifiers, that result must match object-space vertices times ``objectTransform``.
    """
    import math
    rt = _rt()
    mesh = rt.snapshotAsMesh(n)
    nv = int(mesh.numverts)
    nf = int(mesh.numfaces)
    if not nv or not nf:
        raise ValueError('empty mesh: ' + str(n.name))
    to_m = _unit_m()
    verts = []
    for i in range(1, nv + 1):
        p = rt.getVert(mesh, i)
        point = (float(p.x) * to_m, float(p.y) * to_m, float(p.z) * to_m)
        if not all(math.isfinite(c) for c in point):
            raise ValueError('non-finite vertex: ' + str(n.name))
        verts.append(point)
    tris = []
    for i in range(1, nf + 1):
        raw = rt.getFace(mesh, i)
        face = [int(v) - 1 for v in _as_indices(raw)]
        if len(face) != 3 or any(index < 0 or index >= nv for index in face):
            raise ValueError('partial face: ' + str(n.name))
        tris.append(tuple(face))
    if not list(n.modifiers):
        # Editable Poly's polyop.getVert(node) is already world space on Max 2024.
        # Editable Mesh's meshop.getVert(base) is object space and needs objectTransform.
        core = _load_core('ucx_core.py', 'agr_tools_ucx')
        kind = rt.classOf(n.baseObject)
        predicted = []
        if kind == rt.Editable_Mesh:
            tm = n.objectTransform
            local = []
            count = int(rt.meshop.getNumVerts(n.baseObject))
            for i in range(1, count + 1):
                p = rt.meshop.getVert(n.baseObject, i)
                local.append((float(p.x), float(p.y), float(p.z)))
                world = p * tm
                predicted.append((float(world.x) * to_m, float(world.y) * to_m, float(world.z) * to_m))
            via_rows = core.world_metres(local, _matrix_rows(tm), to_m)
            core.assert_world_bounds(_bounds_of(verts), _bounds_of(via_rows))
        elif kind == rt.Editable_Poly:
            count = int(rt.polyop.getNumVerts(n))
            for i in range(1, count + 1):
                p = rt.polyop.getVert(n, i)
                predicted.append((float(p.x) * to_m, float(p.y) * to_m, float(p.z) * to_m))
        else:
            raise ValueError('unsupported geometry: ' + str(n.name))
        core.assert_world_bounds(_bounds_of(verts), _bounds_of(predicted))
    return verts, tris


def _ucx_record(n, verts, tris):
    rt = _rt()
    parent = n.parent
    material = n.material
    return {
        'handle': int(rt.getHandleByAnim(n)),
        'name': str(n.name),
        'base_class': str(rt.classOf(n.baseObject)),
        'transform': str(n.transform),
        'object_transform': str(n.objectTransform),
        'parent': None if parent is None else int(rt.getHandleByAnim(parent)),
        'properties': str(rt.getUserPropBuffer(n)),
        'material': None if material is None else str(material.name),
        'vertices': [tuple(point) for point in verts],
        'faces': [tuple(face) for face in tris],
    }


def _ucx_kind(n):
    kind = _prop(n, 'AGR_UCX_KIND')
    if kind is None:
        return None
    return kind


def _ucx_plan(results):
    kinds = []
    variants = []
    names = []
    collision = []
    unmeasurable = []
    mask = 0
    closed = True
    for result in results:
        kinds.append(result['kind'])
        variants.append(result['variant'])
        names.extend(result['names'])
        collision.extend(result['audit']['collision'])
        unmeasurable.extend(result['audit']['unmeasurable'])
        mask += result['audit']['mask_bad_count']
        closed = closed and result['audit']['closed']
    return {
        'variant': variants[0] if len(set(variants)) == 1 else ';'.join(variants),
        'kind': kinds[0] if len(set(kinds)) == 1 else ';'.join(kinds),
        'pieces': sum(result['pieces_count'] for result in results),
        'triangles': sum(result['triangles'] for result in results),
        'limit': min(result['limit'] for result in results),
        'names': names,
        'audit': {'collision': collision, 'unmeasurable': unmeasurable,
                  'mask_bad_count': mask, 'closed': closed},
        'dropped': [],
    }


def ucx_preview(nodes=None):
    """Dry-run UCX pieces, triangle budget and the audit verdict. The scene is unchanged."""
    core = _load_core('ucx_core.py', 'agr_tools_ucx')
    nodes = _targets(nodes)
    results, entries, records = [], [], []
    for n in nodes:
        verts, tris = _read_world(n)
        result = core.build(verts, tris, mesh=str(n.name), kind=_ucx_kind(n))
        results.append(result)
        records.append(_ucx_record(n, verts, tris))
        entries.append(_entry(n, [_finding(item['code'], item['ids'], item['detail']) for item in result['findings']]))
    report = _report('ucx', entries, nodes, extra={'plan': _ucx_plan(results)})
    return {'report': report, 'plans': results, 'geometry': records, 'digest': core.geometry_digest(records)}


def _make_ucx_mesh(name, verts_m, tris):
    rt = _rt()
    scale = 1.0 / _unit_m()
    vertices = [rt.point3(*(coord * scale for coord in point)) for point in verts_m]
    faces = [rt.point3(a + 1, b + 1, c + 1) for a, b, c in tris]
    node = rt.mesh(name=name, vertices=vertices, faces=faces)
    rt.convertToPoly(node)
    # 1.0.1 (KPP1 e2e 20261106-075555-c179f5f0): every delivered node has map channel 1 named `UV`
    # (docs/domain/export-import.md); a piece without it was `unrepairable` in the export.checked cleanup gate
    rt.polyop.setMapSupport(node, 1, True)
    rt.polyop.defaultMapFaces(node, 1)
    rt.setUserProp(node, 'MapChannel:1', 'UV')
    try:
        node.material = None
    except Exception:
        pass
    return node


def ucx_apply(nodes, preview):
    """Build UCX on new export copies. Source nodes are not edited.

    The preview is bound to evaluated geometry, transform, identity and properties.
    The export name and every UCX name are reserved, and each piece audit must
    pass, before any node is created. A failed audit creates nothing.
    """
    _require_gate1(live_scene=True)
    rt = _rt()
    nodes = _targets(nodes)
    if not isinstance(preview, dict):
        raise ValueError('partial ucx preview')
    for key in ('geometry', 'digest', 'report'):
        if key not in preview:
            raise ValueError('unmapped key ' + key)
    core = _load_core('ucx_core.py', 'agr_tools_ucx')
    current = ucx_preview(nodes)
    core.assert_preview_current(preview['geometry'], current['geometry'])
    if preview['digest'] != current['digest'] or preview['report'] != current['report']:
        raise ValueError('stale or altered ucx preview; run dry-run again')
    families = []
    for n, result in zip(nodes, current['plans']):
        families.append(core.assert_ucx_names_bound(str(n.name), result['names']))
    # Reserve the whole corrected family, then refuse a failed piece audit,
    # before copy() or mesh() can touch the scene.
    core.reserve_ucx_names([str(node.name) for node in list(rt.objects)], families)
    for result in current['plans']:
        core.assert_emitted_audit(result['audit'])
    created = []
    try:
        for n, result, (export, pieces) in zip(nodes, current['plans'], families):
            copy = rt.copy(n)
            created.append(copy)
            copy.name = export
            if str(copy.name) != export:
                raise ValueError('occupied name ' + export)
            rt.convertToPoly(copy)
            for (verts, tris), name in zip(result['pieces'], pieces):
                node = _make_ucx_mesh(name, verts, tris)
                created.append(node)
                if str(node.name) != name:
                    raise ValueError('occupied name ' + name)
                core.assert_world_bounds(_bounds_of(_read_world(node)[0]), _bounds_of(verts))
        return created, current['report']
    except Exception:
        if created:
            rt.delete(created)
        raise


def _texel_map(n, names):
    text = _prop(n, 'AGR_TEXEL_MAP')
    if text is None:
        raise ValueError(f"unmapped material {names[0]!r}: no assigned map size")
    mapping = {}
    for part in text.split(';'):
        part = part.strip()
        if not part:
            continue
        if '=' not in part:
            raise ValueError('partial texel map entry: ' + part)
        name, val = (piece.strip() for piece in part.split('=', 1))
        if not name:
            raise ValueError('partial texel map entry: ' + part)
        if name in mapping:
            raise ValueError('duplicate key: ' + name)
        try:
            px = float(val)
        except ValueError:
            raise ValueError(f"unmapped material {name!r}: unsupported map size {val!r}") from None
        mapping[name] = px
    for name in dict.fromkeys(names):
        if name not in mapping:
            raise ValueError(f"unmapped material {name!r}: no assigned map size")
    return mapping


def _texel_payload(n):
    mesh = _read_channel(n)
    names = _material_names(n, mesh['ids'])
    profile = _prop(n, 'AGR_TEXEL_PROFILE')
    if profile not in ('NPM', 'VPM'):
        raise ValueError('unmapped texel profile: ' + str(profile))
    mapping = _texel_map(n, names)
    to_m = _unit_m()
    faces = []
    for index, (face, fuv, material) in enumerate(zip(mesh['faces'], mesh['face_uvs'], names)):
        xyz = [tuple(coord * to_m for coord in mesh['vertices'][i]) for i in face]
        uv = [mesh['uvs'][i] for i in fuv]
        faces.append({'id': str(index + 1), 'mesh': str(n.name), 'material': material, 'xyz': xyz, 'uv': uv})
    materials = [{'name': name, 'map_px': mapping[name]} for name in dict.fromkeys(names)]
    return {'profile': profile, 'materials': materials, 'faces': faces}


def _texel_plan(summaries):
    meshes, materials = [], []
    dropped = []
    for summary in summaries:
        meshes.extend(summary['meshes'])
        materials.extend(summary['materials'])
        dropped.extend(summary['dropped'])
    return {'meshes': meshes, 'materials': materials, 'dropped': dropped}


def texel_preview(nodes=None):
    """Read-only texel min/median. Nothing in the scene is created or edited."""
    core = _load_core('texel_core.py', 'agr_tools_texel')
    nodes = _targets(nodes)
    summaries, entries = [], []
    for n in nodes:
        summary = core.summarize(_texel_payload(n))
        summaries.append(summary)
        findings = []
        outside = [item['face'] + 1 for item in summary['faces'] if item['status'] != 'pass']
        if outside:
            findings.append(_finding('texel_outside', outside, summary['profile']))
        dropped_ids = [item['face'] + 1 for item in summary['dropped']]
        if dropped_ids:
            findings.append(_finding('texel_dropped', dropped_ids, ';'.join(item['reason'] for item in summary['dropped'])))
        entries.append(_entry(n, findings))
    report = _report('texel', entries, nodes, extra={'plan': _texel_plan(summaries)})
    return {'report': report, 'summaries': summaries}


def _tri_mesh(n):
    """Evaluated triangle mesh in metres. The node itself is not edited."""
    rt = _rt()
    mesh = rt.snapshotAsMesh(n)
    to_m = _unit_m()
    count_v, count_f = int(mesh.numverts), int(mesh.numfaces)
    if not count_v or not count_f:
        raise ValueError('empty mesh: ' + str(n.name))
    verts = []
    for index in range(1, count_v + 1):
        point = rt.getVert(mesh, index)
        verts.append([float(point.x) * to_m, float(point.y) * to_m, float(point.z) * to_m])
    faces, ids = [], []
    for index in range(1, count_f + 1):
        face = rt.getFace(mesh, index)
        faces.append([int(face.x) - 1, int(face.y) - 1, int(face.z) - 1])
        ids.append(int(rt.getFaceMatID(mesh, index)))
    json.dumps(verts, allow_nan=False)
    return verts, faces, ids


# Tool instructions, not delivery user-defined properties. They stay on the
# working node and are held off the export copy the hygiene gate reads.
_HELD_OFF = {'AGR_EXPORT_PATH', 'AGR_ZERO_M', 'AGR_TEXEL_PROFILE', 'AGR_TEXEL_MAP', 'AGR_UV_PERIODS',
             'AGR_UV_TARGET', 'AGR_ATLAS_MODE', 'AGR_ATLAS_SIZE', 'AGR_UCX_KIND'}


def _delivery_props(buffer):
    kept = []
    for line in str(buffer).splitlines():
        if not line.strip():
            continue
        key = line.split('=', 1)[0].strip()
        if key in _HELD_OFF or key.startswith('agr_'):   # 1.0.1: working keys of the 1.0 buttons (export_core)
            continue
        kept.append(line)
    return ''.join(line + '\r\n' for line in kept)


def _hygiene_dump(n):
    rt = _rt()
    owners = _owners(n)
    attributes = {key: [str(rt.classOf(attr)) for owner in values for attr in _attributes(owner)]
                  for key, values in owners.items()}
    mesh = rt.snapshotAsMesh(n)
    channels = [ch for ch in range(1, 100) if rt.meshop.getMapSupport(mesh, ch)]
    return {'name': str(n.name), 'custom_attributes': attributes,
            'user_props': _delivery_props(rt.getUserPropBuffer(n)), 'map_channels': channels}


def _slot_gaps(n, ids):
    rt = _rt()
    material = n.material
    if material is None or rt.classOf(material) != rt.MultiMaterial:
        return []
    gaps = []
    for index, mid in enumerate(ids, 1):
        if _max_submaterial(material, int(mid), wrap=False) is None:
            gaps.append(index)
    return gaps


def _repair_blocks(dumps):
    """True when the bundled hygiene slice would refuse the export copy.

    Material evidence stays behind this check: a missing material must not hide
    a cleanup finding. Texel extraction stays behind the later gates and runs
    only after cleanup, MatID, xView and UCX have all passed. The slice matches
    twinqa.export_hygiene.repair_plan.
    """
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location(
        'agr_tools_hygiene_export', Path(__file__).with_name('hygiene_core.py'))
    core = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(core)
    plan = core.repair_plan(dumps)
    return any(item['actions'] or item['unrepairable'] for item in plan['objects'])


def _export_names(nodes, names):
    """Export name of every node: `names` maps a node handle to the name it is exported under (#1582: a ucx.gap
    copy on AGR_export goes out under its original's name). A name for a node outside `nodes` is an error."""
    rt = _rt()
    handles = [int(rt.getHandleByAnim(n)) for n in nodes]
    names = dict(names or {})
    extra = sorted(set(names) - set(handles))
    if extra:
        raise ValueError('export names for nodes not exported: ' + ', '.join(str(h) for h in extra))
    out = [names.get(h, str(n.name)) for h, n in zip(handles, nodes)]
    if len(set(out)) != len(out):
        raise ValueError('duplicate export name: ' + ', '.join(sorted({x for x in out if out.count(x) > 1})))
    return handles, out


def _export_scene(nodes, names=None):
    """Read-only scene description. UCX_* nodes are collision pieces, not render meshes.

    Cleanup evidence is collected for every emitted node. Material name and slot
    gaps are read only when hygiene does not already refuse. Texel stays a
    placeholder; the export caller fills it after MatID, xView and UCX pass.
    names: {handle: export name} (#1582); the description carries the export name.
    """
    rt = _rt()
    if names:
        handles, out = _export_names(nodes, names)
        label = dict(zip(handles, out))
        name_of = lambda n: label[int(rt.getHandleByAnim(n))]  # noqa: E731
    else:
        name_of = lambda n: str(n.name)  # noqa: E731
    render = [n for n in nodes if not name_of(n).startswith('UCX_')]
    pieces = [n for n in nodes if name_of(n).startswith('UCX_')]
    if not render:
        raise ValueError('empty render set')
    topology = master_topology(render)
    if topology['status'] != 'pass':
        raise ValueError('master topology failed before export triangulation: ' + json.dumps(topology))
    objects = []
    for n in render:
        verts, faces, ids = _tri_mesh(n)
        objects.append({
            'name': name_of(n),
            'handle': int(rt.getHandleByAnim(n)),
            'material': None,
            'material_ids': ids,
            'vertices': verts,
            'faces': faces,
            'hygiene': _hygiene_dump(n),
            'slot_gaps': [],
            'texel': {'profile': 'VPM', 'materials': [], 'faces': []},
        })
    ucx = []
    for n in pieces:
        verts, faces, _ids = _tri_mesh(n)
        ucx.append({
            'name': name_of(n),
            'handle': int(rt.getHandleByAnim(n)),
            'verts': verts,
            'tris': faces,
            'hygiene': _hygiene_dump(n),
        })
    if not _repair_blocks([obj['hygiene'] for obj in objects] + [piece['hygiene'] for piece in ucx]):
        for obj, n in zip(objects, render):
            material = n.material
            obj['material'] = None if material is None else str(material.name)
            obj['slot_gaps'] = _slot_gaps(n, obj['material_ids'])
    return {'objects': objects, 'ucx': ucx, 'units': 'm', 'axis': 'Z-up'}


def _max_source():
    rt = _rt()
    name = str(rt.maxFileName)
    if not name:
        return None
    return str(rt.maxFilePath) + name


def _export_target(nodes, target):
    if target is None:
        target = _prop(nodes[0], 'AGR_EXPORT_PATH')
    if not target:
        raise ValueError('unmapped key AGR_EXPORT_PATH')
    return target


def _repo_root():
    import os
    from pathlib import Path
    env = os.environ.get('AGR_TOOLS_REPO')
    if env:
        return Path(env)
    candidate = Path(__file__).resolve().parents[3]
    if (candidate / 'src' / 'twinqa' / 'fbx_header.py').is_file():
        return candidate
    raise ValueError('unmapped key AGR_TOOLS_REPO')


def _require_stage_gate1(preview):
    from pathlib import Path

    plan = preview['plan']
    inputs, outputs = [], []
    for data in (plan, plan.get('options') or {}):
        inputs.extend(data[k] for k in ('job_dir', 'bundle', 'fbx', 'passport') if isinstance(data.get(k), str))
        outputs.extend(data[k] for k in ('target', 'out', 'folder', 'agent_dir', 'materials_next_to_scene')
                       if isinstance(data.get(k), str))
    outputs.extend(p for p in plan.get('done', ()) if isinstance(p, str) and Path(p).is_absolute())
    # A plan can describe one destination in both options and its done summary.
    _require_gate1(*inputs, outputs=tuple(dict.fromkeys(outputs)), live_scene=True)


def _require_gate1(*inputs, outputs=(), live_scene=False):
    """Native Max writes use the same checkout-owned validator as the CLI."""
    import os
    import subprocess
    from pathlib import Path

    stop = 'Gate 1 не подтверждён: предъяви перечень партов и первый фрагмент'
    if not os.environ.get('AGR_JOB'):
        raise ValueError(stop + ' (AGR_JOB)')
    if live_scene:
        doc = _scene_doc()
        if doc != 'untitled':
            inputs = (*inputs, doc)
    try:
        root = _repo_root().resolve(strict=True)
        python = os.environ.get('AGR_PYTHON') or str(root / '.venv' / 'Scripts' / 'python.exe')
        env = {**os.environ, 'PYTHONPATH': str(root / 'src')}
        env.pop('PYTHONHOME', None)
        args = [python, '-X', 'utf8', '-m', 'dt_ai.parts.gate1']
        if outputs:
            args.extend(['--outputs', json.dumps([str(Path(p).absolute()) for p in outputs])])
        args.extend(str(Path(p).absolute()) for p in inputs if p)
        result = subprocess.run(args, cwd=root, env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, encoding='utf-8', errors='replace', timeout=30)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        raise ValueError(stop + f' ({exc})') from exc
    if result.returncode:
        raise ValueError(stop + ': ' + result.stderr.strip())
    if result.stderr:
        print(result.stderr.strip())


def _subprocess_export(payload):
    """Run export helpers in the project interpreter when Max lacks numpy.

    Readback is structural (counts and header only), not a geometry readback.
    Each call is bounded by AGR_EXPORT_TIMEOUT_S (default 600 seconds).
    """
    import os
    import subprocess
    root = _repo_root()
    python = os.environ.get('AGR_PYTHON') or str(root / '.venv' / 'Scripts' / 'python.exe')
    if not os.path.isfile(python):
        raise ValueError('unmapped python ' + python)
    code = (
        'import importlib.util, json, sys\n'
        'from pathlib import Path\n'
        'root = Path(sys.argv[1])\n'
        'sys.path[:0] = [str(root / "src"), str(root)]\n'
        'path = root / "adapters" / "max" / "agr_tools" / "export_core.py"\n'
        'spec = importlib.util.spec_from_file_location("agr_tools_export_sub", path)\n'
        'mod = importlib.util.module_from_spec(spec)\n'
        'spec.loader.exec_module(mod)\n'
        'req = json.loads(sys.stdin.read())\n'
        'method = req["method"]\n'
        'if method == "dry_run":\n'
        '    out = mod.dry_run(req["scene"], req["target"], req.get("source"), defer_texel=bool(req.get("defer_texel")))\n'
        'elif method == "readback":\n'
        '    out = mod.readback(Path(req["target"]).read_bytes())\n'
        'elif method == "finish":\n'
        '    out = mod.finish(req["preview"], req["target"], req.get("report"))\n'
        'else:\n'
        '    raise SystemExit("unmapped method " + str(method))\n'
        'sys.stdout.write(json.dumps(out, allow_nan=False))\n'
    )
    import math
    raw_timeout = os.environ.get('AGR_EXPORT_TIMEOUT_S', '600')
    try:
        timeout = float(raw_timeout)
    except ValueError as exc:
        raise ValueError('invalid AGR_EXPORT_TIMEOUT_S: ' + repr(raw_timeout)) from exc
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('invalid AGR_EXPORT_TIMEOUT_S: ' + repr(raw_timeout))
    try:
        proc = subprocess.run([python, '-c', code, str(root)],
                              input=json.dumps(payload, allow_nan=False).encode('utf-8'),
                              capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f'export {payload["method"]} timed out after {timeout:g} s') from exc
    if proc.returncode != 0:
        detail = proc.stderr.decode('utf-8', errors='replace')[-2000:]
        raise RuntimeError(detail or 'export subprocess failed')
    return json.loads(proc.stdout.decode('utf-8'))


def _export_texel_fn(nodes):
    """Texel payloads for render meshes. Called only after the earlier gates pass."""
    render = [n for n in nodes if not str(n.name).startswith('UCX_')]

    def texel_fn(_objects):
        return {str(n.name): _texel_payload(n) for n in render}

    return texel_fn


def _dry_run_scene(scene, target, source, texel_fn=None):
    core = _load_core('export_core.py', 'agr_tools_export')
    try:
        return core.dry_run(scene, target, source, texel_fn=texel_fn)
    except (ModuleNotFoundError, ImportError):
        payload = {'method': 'dry_run', 'scene': scene, 'target': str(target), 'source': source}
        if texel_fn is None:
            return _subprocess_export(payload)
        pre = _subprocess_export(dict(payload, defer_texel=True))
        if pre['plan']['stopped'] in core.EARLY_GATES:
            return pre
        produced = texel_fn(scene['objects'])
        if not isinstance(produced, dict):
            raise ValueError('partial texel')
        for obj in scene['objects']:
            item = produced.get(obj['name'])
            if not isinstance(item, dict):
                raise ValueError('partial texel ' + str(obj['name']))
            obj['texel'] = item
        return _subprocess_export(payload)


def export_preview(nodes=None, target=None, names=None):
    """Dry-run the checked export. The scene and the filesystem are unchanged. names: {handle: export name}
    (#1582, pack.deliver: the ucx.gap copies on AGR_export under their originals' names)."""
    nodes = _targets(nodes)
    target = _export_target(nodes, target)
    report = _dry_run_scene(_export_scene(nodes, names), target, _max_source(), texel_fn=_export_texel_fn(nodes))
    parse_report(json.dumps(report, allow_nan=False))
    return report


def _write_max_fbx(nodes, path, names=None):
    """Export detached copies. Original nodes are read back and must be unchanged.
    names (#1582): {handle: export name}; a scene node outside `nodes` that already carries such a name (the
    original of a ucx.gap copy) is parked under a token name for the export and restored, then read back."""
    from pathlib import Path
    rt = _rt()
    path = Path(path)
    if path.exists():
        raise FileExistsError(str(path))
    handles, planned_names = _export_names(nodes, names)
    planned_of = dict(zip(handles, planned_names))
    shadow = []
    if names:
        taken = set(planned_names)
        shadow = [o for o in rt.objects if str(o.name) in taken and int(rt.getHandleByAnim(o)) not in planned_of]
    rt.pluginManager.loadClass(rt.FbxExporter)
    params = {'Animation': False, 'EmbedTextures': False, 'ASCII': False,
              'FileVersion': 'FBX201400', 'UpAxis': 'Z', 'Cameras': False,
              'Lights': False, 'Triangulate': True, 'ConvertUnit': 'm'}
    for key, value in params.items():
        rt.FBXExporterSetParam(key, value)
        got = rt.FBXExporterGetParam(key)
        expected = 'false' if value is False else 'true' if value is True else str(value)
        if str(got).lower() != expected.lower():
            raise ValueError(f'unmapped export setting {key}={got!r}')
    watched = list(nodes) + shadow
    before = snapshot(watched)
    copies = []
    parked = []
    try:
        for o in shadow:
            planned = str(o.name)
            token = '__agr_shadow_' + str(int(rt.getHandleByAnim(o)))
            o.name = token
            if str(o.name) != token:
                raise ValueError(f'parked name {o.name!r} != planned {token!r}')
            parked.append((o, planned))
        for n in nodes:
            planned = str(n.name)
            token = '__agr_src_' + str(int(rt.getHandleByAnim(n)))
            n.name = token
            if str(n.name) != token:
                raise ValueError(f'export copy name {n.name!r} != planned {token!r}')
            parked.append((n, planned))
            copy = rt.copy(n)
            out = planned_of[int(rt.getHandleByAnim(n))]
            copy.name = out
            if str(copy.name) != out:
                raise ValueError(f'export copy name {copy.name!r} != planned {out!r}')
            rt.setUserPropBuffer(copy, _delivery_props(rt.getUserPropBuffer(n)))
            copies.append(copy)
        rt.select(copies)
        if not rt.exportFile(str(path), rt.Name('noPrompt'), selectedOnly=True, using=rt.FBXEXP):
            if path.exists():
                path.unlink()
            raise RuntimeError('FBX export failed')
    finally:
        if copies:
            rt.delete(copies)
        for n, planned in reversed(parked):
            n.name = planned
            if str(n.name) != planned:
                raise RuntimeError(f'original name not restored: {n.name!r} != {planned!r}')
    if snapshot(watched) != before:
        raise RuntimeError('originals changed during export')


def export_commit(nodes, preview, target=None, names=None):
    """Write one FBX and the JSON report beside it. A stale preview writes nothing. names: as export_preview."""
    nodes = _targets(nodes)
    target = _export_target(nodes, target)
    source = _max_source()
    from pathlib import Path

    _require_gate1(source, outputs=(target, Path(target).with_suffix('.report.json')))
    scene = _export_scene(nodes, names)
    texel_fn = _export_texel_fn(nodes)
    core = _load_core('export_core.py', 'agr_tools_export')

    def writer(path, _plan):
        _write_max_fbx(nodes, path, names)

    try:
        report = core.commit(scene, target, source, preview, writer=writer, texel_fn=texel_fn)
    except (ModuleNotFoundError, ImportError):
        current = _dry_run_scene(scene, target, source, texel_fn=texel_fn)
        if current != preview:
            raise ValueError('stale preview')
        if current['status'] != 'pass':
            raise ValueError('gate failed: ' + str(current['plan']['stopped']))
        writer(target, current)
        _load_core('export_meta.py', 'agr_tools_export_meta').record_export(target, source=str(source))
        report = _subprocess_export({'method': 'finish', 'preview': current, 'target': str(target),
                                    'report': current['plan']['report']})
    parse_report(json.dumps(report, allow_nan=False))
    return report


_preview = None
_preview_nodes = None
_nudge = None
_nudge_nodes = None
_atlas = None
_atlas_nodes = None
_ucx = None
_ucx_nodes = None
_export = None
_export_key = None
_edits = {}  # 0.8 tool -> (selection key, preview report) of the last preview press


def _selection_key():
    rt = _rt()
    return tuple(sorted(int(rt.getHandleByAnim(n)) for n in rt.selection))


def _params_core():
    return _load_core('params_core.py', 'agr_tools_params_core')


def _options_key(options):
    return json.dumps(options or {}, sort_keys=True, ensure_ascii=True, allow_nan=False)


def edit_ui(tool, select=True, options=None):
    """Panel/macro press of a 0.8/0.9 edit: first press = preview; the next press on the same selection applies
    that preview. Read-only rows always preview; a `select` row (SELECT_090) then selects its offenders unless
    `select=False` (the panel selects them itself after putting its scope selection back).
    The stored preview is dropped after any apply attempt.
    1.1: `options` (the panel parameter form, params_core) go to the preview; the next press applies the held preview
    only when the selection AND the options are the same. A row with a form whose required field is empty is
    refused with `needs_params: ...` naming the fields (never a silent refusal, never a guessed value)."""
    if isinstance(tool, str) and tool in EDITS_080:
        run, read = edits_080, READ_080
    elif isinstance(tool, str) and tool in EDITS_090:
        run, read = edits_090, READ_090
    elif isinstance(tool, str) and tool in EDITS_100:
        run, read = edits_100, READ_100
    else:
        raise ValueError('unsupported edit tool: ' + repr(tool))
    key = (_selection_key(), _options_key(options))
    held = _edits.pop(tool, None)
    if tool not in read and held is not None and held[0] == key:
        return run(tool, 'apply', held[1])
    if run is edits_100:
        gap = _params_core().needs_params_text(tool, options)
        if gap:
            raise ValueError(gap)
    report = run(tool, 'preview', options=options) if options is not None else run(tool, 'preview')
    if tool not in read and report['status'] != 'not_implemented':
        _edits[tool] = (key, report)
    if select and tool in SELECT_090 and report['status'] != 'not_implemented':
        select_offenders(report)
    return report


def offender_handles(report):
    """Handles of the report objects with at least one finding, in report order (pure; no pymxs)."""
    return [o['handle'] for o in report['objects'] if o['findings']]


def select_offenders(report):
    """Select the offenders of a `select` report as ONE undo record, so Ctrl+Z restores the previous selection.
    No offender: the selection stays as it was. Report handles are anim handles (getHandleByAnim).
    Returns the number of selected nodes."""
    import pymxs
    rt = _rt()
    nodes = [n for n in (rt.getAnimByHandle(int(h)) for h in offender_handles(report))
             if n is not None and rt.isValidNode(n)]
    if nodes:
        with pymxs.undo(True, 'AGR Tools: выделить нарушителей'):
            rt.select(nodes)
    return len(nodes)


def ui(tool):
    """Macro seam: errors propagate and never print a successful report."""
    global _preview, _preview_nodes, _nudge, _nudge_nodes, _atlas, _atlas_nodes, _ucx, _ucx_nodes
    global _export, _export_key
    if tool == 'cleanup':
        _preview_nodes = _targets(None)
        _preview = cleanup_preview(_preview_nodes)
        report = _preview['report']
    elif tool == 'apply':
        if _preview is None:
            raise ValueError('dry-run required before apply')
        _, report = cleanup_apply(_preview_nodes, _preview)
        _preview = None
        _preview_nodes = None
    elif tool == 'nudge':
        _nudge_nodes = _targets(None)
        _nudge = nudge_preview(_nudge_nodes)
        report = _nudge['report']
    elif tool == 'nudge_apply':
        if _nudge is None:
            raise ValueError('dry-run required before apply')
        _, report = nudge_apply(_nudge_nodes, _nudge)
        _nudge = None
        _nudge_nodes = None
    elif tool == 'atlas':
        _atlas_nodes = _targets(None)
        _atlas = atlas_preview(_atlas_nodes)
        report = _atlas['report']
    elif tool == 'atlas_apply':
        if _atlas is None:
            raise ValueError('dry-run required before apply')
        _, report = atlas_apply(_atlas_nodes, _atlas)
        _atlas = None
        _atlas_nodes = None
    elif tool == 'ucx':
        _ucx_nodes = _targets(None)
        _ucx = ucx_preview(_ucx_nodes)
        report = _ucx['report']
    elif tool == 'ucx_apply':
        if _ucx is None:
            raise ValueError('dry-run required before apply')
        _, report = ucx_apply(_ucx_nodes, _ucx)
        _ucx = None
        _ucx_nodes = None
    elif tool == 'texel':
        report = texel_preview()['report']
    elif tool == 'export':
        nodes = _targets(None)
        key = tuple(int(_rt().getHandleByAnim(n)) for n in nodes)
        target = _export_target(nodes, None)
        if _export is None or _export_key != key:
            _export = export_preview(nodes, target)
            _export_key = key
            report = _export
        else:
            try:
                report = export_commit(nodes, _export, target)
            finally:
                _export = None
                _export_key = None
    elif tool in CHECKS_050:
        report = checks_050(tool)
    elif tool in CHECKS_070:
        report = checks_070(tool)
    elif tool in EDITS_080 or tool in EDITS_090:
        report = edit_ui(tool)
    elif tool in ('xview', 'matid'):
        report = {'xview': xview, 'matid': matid}[tool]()
    else:
        raise ValueError('unsupported tool: ' + str(tool))
    print(json.dumps(report, ensure_ascii=True, allow_nan=False))
    try:
        remember(report)
    except Exception as exc:  # noqa: BLE001 - the report is printed; the live status just misses it
        print('AGR_TOOLS_REPORT_NOT_KEPT ' + repr(exc))
    return report


_panel = None


def form_ui(tool):
    """Macro of a stage button with a parameter form (params_core.FIELDS): opens the panel and its form for `tool`
    filled from the passport and the last values; the run itself is the form's «Выполнить» (preview, then apply)."""
    if not _params_core().has_form(tool):
        raise ValueError('no parameter form for ' + repr(tool))
    p = panel()
    p.open_form(tool)
    return p


def agent_dock(profile='modeller'):
    """«Claude-док» (1.1, agent stage): the agent dock of branch U (agentbridge_max.agent_dock: own listener, one
    daemon per host, profile modeller by default, apply only by its «Применить» button [D213])."""
    return _load_core('agentbridge_max.py', 'agr_tools_agentbridge_max').agent_dock(profile=profile)


def panel():
    """0.6.0 dockable Qt panel (one per session). Every action stays callable through ui(tool)."""
    global _panel
    import types
    from pathlib import Path
    if _panel is not None:
        try:
            _panel.show()
            _panel.raise_()
            return _panel
        except RuntimeError:  # the C++ widget was deleted (Max reset)
            _panel = None
    _load_core('ui_qt.py', 'agr_tools_ui_qt')
    _load_core('ui_model.py', 'agr_tools_ui_model')
    _load_core('roadmap.py', 'agr_tools_roadmap')
    _params_core()  # agr_tools_params_core: the parameter form of the stage buttons (1.1)
    ui_panel = _load_core('ui_panel.py', 'agr_tools_ui_panel')
    ui_max = _load_core('ui_max.py', 'agr_tools_ui_max')
    icon_root = str(Path(__file__).resolve().parent / 'icons')
    _panel = ui_max.create(types.SimpleNamespace(**globals()), ui_panel, icon_root)
    return _panel
