import pytest
from tide_narrative.first_reply import parse_first_reply

def test_explicit_world_wrapper_and_eof():
    raw='{"version":"r60","scenes":[{"units":[],"time_notes":[],"phases":[],"world":[]}'
    data,audit=parse_first_reply(raw)
    assert data=={'version':'r60','scenes':[{'units':[],'time_notes':[],'phases':[]}],'world':[]}
    assert len(audit)==2

def test_no_guessing_value_or_string():
    for raw in ['{"value":"unfinished','{"value":','{"value":tru','{"value":]}']:
        with pytest.raises(ValueError):parse_first_reply(raw)

def test_valid_text_unchanged():
    data,audit=parse_first_reply('{"version":"r60","scenes":[],"world":[]}')
    assert audit==[] and data['world']==[]
