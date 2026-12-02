"""Boundary cases: missing observations, coherent evidence, and artifact bytes."""
from copy import deepcopy
import pytest
from sef_medfusion.audit import audit_json, audit_rdf, sha256


@pytest.fixture
def packet():
    model, calibration = b'test model bytes', b'test calibration bytes'
    event = {'id': 'cell-1', 'condition': 'clean', 'run_id': 'run-1', 'dataset': 'fixture',
             'seed': 17, 'model_sha256': sha256(model), 'calibration_sha256': sha256(calibration),
             'source_file_sha256': 'a' * 64, 'input_sha256': 'b' * 64,
             'predicted_class': 'class-1', 'confidence': 0.8, 'gradient_norm': 0.2,
             'score': 0.2, 'flagged': False}
    contract = {k: event[k] for k in ['run_id', 'dataset', 'seed', 'model_sha256', 'calibration_sha256']}
    contract.update(gradient_scale=1.0, alpha=0.5, threshold=0.3, check_groups=False)
    return {'events': [event], 'reference': [deepcopy(event)], 'contract': contract,
            'memberships': [{'source_file_sha256': 'a' * 64, 'split': 'test', 'group': 'g1'}],
            'artifacts': {'checkpoint': {'data': model, 'sha256': sha256(model)},
                          'calibration': {'data': calibration, 'sha256': sha256(calibration)}}}


def test_valid_packet_is_accepted_by_both_contracts(packet):
    assert not audit_json(packet, True)['rejected']
    assert not audit_rdf(packet, True)['rejected']


def test_integer_json_numbers_are_normalized_as_real_valued_fields(packet):
    packet['events'][0]['confidence'] = 1
    packet['events'][0]['score'] = 0.1
    assert not audit_json(packet, True)['rejected']
    assert not audit_rdf(packet, True)['rejected']


def test_lost_unflagged_event_needs_expected_key_coverage(packet):
    packet['events'].clear()
    assert not audit_json(packet, False)['rejected']
    assert not audit_rdf(packet, False)['rejected']
    for function in [audit_json, audit_rdf]:
        assert {i['code'] for i in function(packet, True)['issues']} == {'missing_event'}


def test_existing_digests_are_checked_against_bytes(packet):
    packet['artifacts']['checkpoint']['data'] += b'changed'
    for function in [audit_json, audit_rdf]:
        result = function(packet, True)
        assert any(i['code'] == 'artifact_bytes' and i['target'] == 'checkpoint' for i in result['issues'])


def test_consistent_metadata_cannot_establish_prediction_truth(packet):
    packet['events'][0]['predicted_class'] = 'another-class'
    packet['reference'][0]['predicted_class'] = 'another-class'
    # A fixture has no independent model-execution witness. Matching records
    # and internally valid bytes therefore cannot establish a correct label.
    assert not audit_json(packet, True)['rejected']
    assert not audit_rdf(packet, True)['rejected']


def test_contradictory_split_assertions_have_source_evidence(packet):
    packet['memberships'].append({**packet['memberships'][0], 'split': 'train'})
    for function in [audit_json, audit_rdf]:
        result = function(packet, True)
        assert any(i['code'] == 'split_overlap' and i['target'] == 'a' * 64 for i in result['issues'])
