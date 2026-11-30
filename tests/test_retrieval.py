from copy import deepcopy
import cv2
import numpy as np
import pytest
from fish_features.config import Config
from fish_features.database import GROUPS
from fish_features.evaluation import automatic_metrics, candidate_profiles, split_records
from fish_features.extractor import extract_array
from fish_features.query import prepare_image
from fish_features.retrieval import Index, hellinger, read_profile


def records(count=7):
    c = Config()
    rows = []
    for i in range(count):
        f = {k: np.zeros(d).tolist() for k, d in c.dimensions.items()}
        f['hsv'][i % 192] = 1
        f['ulbp'][i % 59] = 1
        f['spatial_hsv'] = np.tile(f['hsv'], 6).tolist()
        f['geometry'] = [float(i+1), .5, .4]
        f['fourier'] = [i*.1]*10
        f['glcm'] = [i*.1]*20
        rows.append(dict(image_id=i, path=f'{i:02}.png', species_code=i//3,
            species_name='test', pixel_sha256=str(i), sha256=str(i), features=f, metadata={}))
    return rows, c


def test_hellinger_identical_and_disjoint():
    assert hellinger(np.array([1., 0]), np.array([1., 0])) == 0
    assert hellinger(np.array([1., 0]), np.array([0., 1])) == 1
    assert 0 < hellinger(np.array([.5, .5]), np.array([1., 0])) < 1


def test_color_moment_distance_uses_three_rms_groups_from_report():
    rows, config = records()
    rows[1]['features']['color_moments'] = [.3]*3+[.1]*3+[-.2]*3
    index = Index(rows, config)
    ds,raw = index.distances(rows[0])
    location = next(i for i,r in enumerate(index.records) if r['image_id']==1)
    assert np.isclose(ds['color_moments'][location], (.3+.1+.2)/3)
    assert 'color_moments' not in index.scalers and 'color_moments' not in raw


def test_self_is_zero_and_query_does_not_change_scalers():
    rows, config = records()
    index = Index(rows, config)
    previous = deepcopy(index.scalers)
    distances, _ = index.distances(rows[0])
    assert all(d[0] == 0 for d in distances.values())
    outlier = deepcopy(rows[0]); outlier['features']['geometry'][0] = 1e6
    index.distances(outlier)
    assert index.scalers == previous
    assert index.scalers['geometry']['std'][1] == 1


def test_rank_excludes_same_pixels_and_contributions_sum():
    rows, config = records()
    index = Index(rows, config)
    output = index.rank(rows[0], read_profile())
    assert len(output['results']) == 5
    assert output['excluded_identical'] == 1
    assert all(r['image_id'] != 0 for r in output['results'])
    distances = [r['distance'] for r in output['results']]
    assert distances == sorted(distances)
    for r in output['results']:
        assert np.isclose(sum(v['contribution'] for v in r['components'].values()), r['distance'])
        assert np.isclose(r['similarity'], 1-r['distance'])


def test_ranking_does_not_use_species_labels():
    rows, config = records()
    original = Index(rows, config).rank(rows[0], read_profile())
    for r in rows:
        r['species_code'] = 999
    changed = Index(rows, config).rank(rows[0], read_profile())
    assert [r['path'] for r in original['results']] == [r['path'] for r in changed['results']]


def test_tied_ranking_ignores_filenames_and_input_order():
    rows, config = records()
    for row in rows:
        row['features'] = deepcopy(rows[0]['features'])
    first = Index(rows, config).rank(rows[0], read_profile())
    for i, row in enumerate(rows):
        row['path'] = f'{999-i}.png'
        row.pop('species_code'); row.pop('species_name')
    second = Index(rows[::-1], config).rank(rows[0], read_profile())
    assert [r['image_id'] for r in first['results']] == [r['image_id'] for r in second['results']]


def test_spatial_empty_regions_skip_both_empty_and_penalize_one_empty():
    rows, config = records()
    # Chi vung dau co pixel trong gallery; query chi vung thu 2 co pixel.
    rows[0]['features']['spatial_hsv'] = [0.]*1152
    rows[0]['features']['spatial_hsv'][0] = 1
    query = deepcopy(rows[0])
    query['features']['spatial_hsv'] = [0.]*1152
    query['features']['spatial_hsv'][192] = 1
    ds, _ = Index(rows, config).distances(query)
    assert ds['spatial_hsv'][0] == 1
    query['features']['spatial_hsv'] = rows[0]['features']['spatial_hsv']
    ds, _ = Index(rows, config).distances(query)
    assert ds['spatial_hsv'][0] == 0


def test_holdout_split_uses_only_content_and_groups_duplicates():
    rows, _ = records(20)
    a = split_records(rows)
    hashes = lambda split: [[r['pixel_sha256'] for r in part] for part in split]
    changed = deepcopy(rows)
    for i, r in enumerate(changed):
        r['path'] = f'renamed_{100-i}.png'
        r.pop('species_code'); r.pop('species_name')
    changed.append(deepcopy(changed[0]))
    assert hashes(a) == hashes(split_records(changed[::-1]))
    sets = [{r['pixel_sha256'] for r in subset} for subset in a]
    assert not sets[0] & sets[1]
    assert len(set.union(*sets)) == 20


def test_automatic_metrics_hand_calculation():
    mask = np.array([True]+[False]*7)
    reference = np.array([[0, 1, 2, 3, 4, 5, 6, 7.]])
    scores = np.array([[2, 0, 1, 3, 4, 5, 6, 7.]])
    m = automatic_metrics(scores, reference, mask)
    assert m['source_mrr'][0] == 1/3
    assert m['source_hit_at_1'][0] == 0
    assert m['source_hit_at_5'][0] == 1
    assert m['neighbor_jaccard_at_5'][0] == 1
    assert np.isclose(m['objective'][0], .5/3+.25+.25)
    candidates = candidate_profiles()
    assert len(candidates) == 36
    assert all(np.isclose(sum(w.values()), 1) and min(w.values()) > 0 for w in candidates.values())
    for w in candidates.values():
        assert sum(w[k] for k in ('hsv','spatial_hsv','color_moments')) >= .1-1e-12
        assert sum(w[k] for k in ('geometry','fourier','contour_profile')) >= .1-1e-12
        assert w['glcm']+w['ulbp'] >= .1-1e-12


def test_v2_normalizes_object_scale_and_ignores_filename_labels():
    c = Config(algorithm_version='2.0.0')
    def fish(axes):
        image = np.full((320, 640, 3), 255, np.uint8)
        cv2.ellipse(image, (320, 160), axes, 0, 0, 360, (50, 80, 130), -1)
        return extract_array(image, b'bytes', 'species_99_fake_1.png', c)
    large, small = fish((200, 80)), fish((100, 40))
    assert large['species_code'] is None and large['species_name'] is None
    assert abs(large['metadata']['occupancy']-small['metadata']['occupancy']) < .02
    assert abs(large['features']['geometry'][0]-small['features']['geometry'][0]) < .03


def test_official_profile_rejects_zero_or_underweight_family(tmp_path):
    import json
    profile = read_profile()
    profile.update(version='retrieval-2.1.0', weights=candidate_profiles()['c08_s01_t01'])
    path = tmp_path/'profile.json'
    path.write_text(json.dumps(profile), encoding='utf-8')
    assert min(read_profile(path)['weights'].values()) > 0
    profile['weights']['hsv'] += profile['weights']['glcm']
    profile['weights']['glcm'] = 0
    path.write_text(json.dumps(profile), encoding='utf-8')
    with pytest.raises(ValueError, match='10%'):
        read_profile(path)
    profile['weights'] = candidate_profiles()['c08_s01_t01']
    profile['weights'].update(glcm=.02, ulbp=.02)
    profile['weights']['hsv'] += .06
    path.write_text(json.dumps(profile), encoding='utf-8')
    with pytest.raises(ValueError, match='10%'):
        read_profile(path)


def test_prepare_query_preserves_aspect_alpha_and_flip():
    c = Config()
    rgba = np.zeros((100, 100, 4), np.uint8)
    rgba[:, :50] = [0, 0, 255, 255]
    raw = cv2.imencode('.png', rgba)[1].tobytes()
    image, prep = prepare_image(raw, c)
    assert image.shape == (320, 640, 3) and prep['letterboxed']
    assert np.all(image[:, :160] == 255)
    assert np.all(image[:, 322:] == 255)  # Bo qua 2 cot noi suy sat bien do/trang.
    flipped, _ = prepare_image(raw, c, True)
    np.testing.assert_array_equal(flipped, image[:, ::-1])
    with pytest.raises(ValueError):
        prepare_image(b'not an image', c)


def test_extract_query_array_matches_dataset_contract():
    c = Config()
    image = np.full((320, 640, 3), 255, np.uint8)
    cv2.ellipse(image, (320, 160), (200, 80), 0, 0, 360, (50, 80, 130), -1)
    r = extract_array(image, b'bytes', 'query.png', c)
    assert r['config_id'] == c.config_id
    assert all(len(r['features'][k]) == c.dimensions[k] for k in GROUPS)


def test_dataset_search_uses_stored_features_without_extraction(monkeypatch, tmp_path):
    from fish_features import query
    rows, config = records()
    index = Index(rows, config)
    image = np.full((320, 640, 3), 255, np.uint8)
    cv2.ellipse(image, (320, 160), (180, 70), 0, 0, 360, (50, 80, 130), -1)
    (tmp_path/rows[0]['path']).write_bytes(cv2.imencode('.png', image)[1].tobytes())
    monkeypatch.setattr(query, 'database_index', lambda config_id: index)
    def forbidden(*args, **kwargs):
        raise AssertionError('Dataset queries must not re-extract features')
    monkeypatch.setattr(query, 'extract_array', forbidden)
    result = query.search_dataset(rows[0]['image_id'], tmp_path)
    assert result['preparation']['stored_vectors'] is True
    assert result['query']['features'] is rows[0]['features']
    assert result['excluded_identical'] == 1 and len(result['results']) == 5
