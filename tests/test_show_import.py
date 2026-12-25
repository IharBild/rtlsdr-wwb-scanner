"""Own frequencies from WWB and WSM files (25.12.2026).

The files here are small hand-written copies of the structure of real ones
(WWB 7.8.2.63 and WSM 4.9.0.13, as published with the MIT projects
stoatworks-labs/wsm-wwb-bridge and RFutils); nothing is copied from them."""
import pytest

from wwb_scanner import show_import as si


def entry(khz, role, zone='Default', name='', prof='p1'):
    return ('<freq_entry><compat_key><zone>%s</zone><series>AD</series><band>G56</band></compat_key>'
            '<compat_prof_id>%s</compat_prof_id><value>%s</value><context_role>%s</context_role>'
            '<source_name>%s</source_name></freq_entry>' % (zone, prof, khz, role, name))


def spacing(series, ch, a, b, c, d, e):
    return ('<profile><band>G56</band><series>%s</series><zone>Default</zone><compat_profile name="Standard">'
            '<spacing freq_units="KHz"><ch_ch>%s</ch_ch><imd_2t3o>%s</imd_2t3o><imd_2t5o>%s</imd_2t5o>'
            '<imd_2t7o>%s</imd_2t7o><imd_2t9o>%s</imd_2t9o><imd_3t3o>%s</imd_3t3o></spacing>'
            '</compat_profile></profile>' % (series, ch, a, b, c, d, e))


def device(*channels):
    body = ''.join('<channel number="%d"><channel_name>%s</channel_name><frequency>%s</frequency></channel>'
                   % (i + 1, n, f) for i, (f, n) in enumerate(channels))
    return '<device><model>AD4Q-A</model><band>G56</band>%s</device>' % body


def coordination(entries, profiles=''):
    return ('<coordinated_data_root><mic_channels>%s</mic_channels>'
            '<compatibility_profile_settings>%s</compatibility_profile_settings></coordinated_data_root>'
            % (entries, profiles))


def shw(devices, entries='', profiles=''):
    return ('<show appl_version="7.8.2.63"><inventory>%s</inventory>%s</show>'
            % (devices, coordination(entries, profiles)))


def write(tmp_path, name, text, encoding='utf-8'):
    p = tmp_path / name
    p.write_bytes(text.encode(encoding))
    return str(p)


def groups(got):
    return [(g['kind'], g['zone'], g['checked'], g['items']) for g in got['groups']]


def test_show_offers_devices_first_and_keeps_coordination_apart(tmp_path):
    p = write(tmp_path, 'a.shw', shw(device((471475, 'Vocal'), (518200, 'Bass')),
                                     entry(471475, 7) + entry(530000, 9)))
    assert groups(si.read_show(p)) == [
        ('devices', '', True, [(471.475, 'Vocal'), (518.2, 'Bass')]),
        ('coordinated', 'Default', False, [(471.475, '')]),
        ('backup', 'Default', False, [(530.0, '')])]


def test_devices_on_one_frequency_look_not_set_and_are_not_taken(tmp_path):
    p = write(tmp_path, 'a.shw', shw(device((470125, 'A'), (470125, 'B')),
                                     entry(471475, 7) + entry(472000, 7, 'Zone 1')))
    got = si.read_show(p)
    assert [(g['kind'], g['zone'], g['checked']) for g in got['groups']] == [
        ('devices', '', False), ('coordinated', 'Default', True), ('coordinated', 'Zone 1', True)]
    assert got['devices_not_set']


def test_workspace_splits_coordinated_from_backup(tmp_path):
    text = '<coord_workspace_ex_root>%s</coord_workspace_ex_root>' % coordination(
        entry(600100, 7, name='Vox') + entry(601000, 9) + entry(602000, 3))
    got = si.read_show(write(tmp_path, 'a.cws', text))
    assert groups(got) == [('coordinated', 'Default', True, [(600.1, 'Vox')]),
                           ('backup', 'Default', False, [(601.0, '')]),
                           ('other', 'Default', False, [(602.0, '')])]


def test_spacings_of_the_file_are_read_and_the_strictest_is_offered(tmp_path):
    p = write(tmp_path, 'a.shw', shw(device((471475, 'V')), '', spacing('AD', 350, 75, 0, 0, 0, 0)
                                     + spacing('EW IEM G4', 400, 200, 0, 0, 0, 100)))
    assert si.read_show(p)['spacing'] == dict(ch_ch=400, imd_2t3o=200, imd_2t5o=0, imd_2t7o=0,
                                              imd_2t9o=0, imd_3t3o=100)


def test_a_file_without_profiles_offers_no_spacing(tmp_path):
    assert si.read_show(write(tmp_path, 'a.shw', shw(device((471475, 'V')))))['spacing'] is None


REPORT = '''

demo

Coordination report

RF zone: Stage   
Primary frequencies (2)
Type,Band,Channel name,Group & Channel,Frequency,
Group 1 (1),,,,,
AD/Standard,G56,Wokal Łukasz,G:-- Ch:--,475.025 MHz,
No Inclusion Group (1),,,,,
AD/Standard,G56,Bass,G:-- Ch:--,476.675 MHz,
Backup frequencies (1)
Type,Band,Source,Group & Channel,Frequency,
No Inclusion Group (1),,,,,
AD/Standard,G56,Spare,G:-- Ch:--,480.000 MHz,
Frequency coordination parameters
Inclusions
Inclusion group,Type,Frequency,TV,
,Single,999.000 MHz,,
'''


@pytest.mark.parametrize('encoding', ['utf-8-sig', 'cp1250'])
def test_report_gives_primary_and_backup_and_stops_at_the_parameters(tmp_path, encoding):
    got = si.read_show(write(tmp_path, 'r.csv', REPORT.replace('\n', '\r\n'), encoding))
    assert groups(got) == [
        ('coordinated', 'Stage', True, [(475.025, 'Wokal Łukasz'), (476.675, 'Bass')]),
        ('backup', 'Stage', False, [(480.0, 'Spare')])]


WSM = '''<!DOCTYPE WSM>
<WSM AppVersion="4.9.0.13"><Device><Port><CurrentFrequency>510000</CurrentFrequency></Port></Device>
<FrequencyManager><Devices>
<Device><Name>Lead</Name><AllocatedFrequency>823100</AllocatedFrequency></Device>
<Device><Name>No frequency</Name></Device>
</Devices></FrequencyManager></WSM>'''


def test_wsm_project_gives_the_allocated_frequencies_not_the_current_ones(tmp_path):
    got = si.read_show(write(tmp_path, 'a.wsm', WSM))
    assert groups(got) == [('wsm', '', True, [(823.1, 'Lead')])]


def test_a_plain_list_is_read_like_the_text_box(tmp_path):
    got = si.read_show(write(tmp_path, 'a.txt', '518.2 Vocal\n# note\n823100\n'))
    assert groups(got) == [('list', '', True, [(518.2, 'Vocal'), (823.1, '')])]


@pytest.mark.parametrize('name, text', [
    ('empty.shw', ''),
    ('broken.shw', '<show><inventory>'),
    ('other.shw', '<html/>'),
    ('nothing.shw', '<show><inventory/></show>'),
    ('bomb.shw', '<!DOCTYPE show [<!ENTITY a "b">]><show>&a;</show>'),
    ('table.csv', 'a,b,c\nfoo,bar,baz\n'),
])
def test_a_file_that_is_not_understood_is_an_error_with_a_reason(tmp_path, name, text):
    with pytest.raises(si.ShowImportError) as err:
        si.read_show(write(tmp_path, name, text))
    assert str(err.value)


def test_a_huge_file_is_refused_before_it_is_read(tmp_path, monkeypatch):
    monkeypatch.setattr(si, 'MAX_BYTES', 10)
    with pytest.raises(si.ShowImportError):
        si.read_show(write(tmp_path, 'a.txt', '518.200 Vocal 1\n'))


def test_merge_adds_only_new_frequencies_and_keeps_the_text():
    text, added, known, no_room = si.merge_into('# mine\n518.200 Vocal\n', [(518.2, 'x'), (600.0, 'Gtr'),
                                                                           (600.0, 'again'), (601.0, '')])
    assert text == '# mine\n518.200 Vocal\n600.000 Gtr\n601.000\n'
    assert (added, known, no_room) == (2, 2, 0)


def test_merge_keeps_a_fourth_decimal():
    assert si.merge_into('', [(600.0125, 'a')])[0] == '600.0125 a\n'


def test_merge_does_not_go_past_the_limit_of_the_list():
    items = [(470.0 + i * 0.1, '') for i in range(205)]
    text, added, known, no_room = si.merge_into('', items)
    assert (added, known, no_room) == (200, 0, 5)
