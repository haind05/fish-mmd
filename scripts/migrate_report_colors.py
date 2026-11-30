"""Recompute color groups under a new config; reuse unchanged shape/texture vectors."""
import hashlib
import json
from pathlib import Path
import cv2
import numpy as np
from fish_features.config import Config
from fish_features.color import color_features
from fish_features.preprocessing import segment
from fish_features.retrieval import fetch_records, read_profile


def main():
    old = Config(algorithm_version='1.0.0')
    records, actual = fetch_records(old.config_id)
    assert actual.config_id == old.config_id
    new = Config()
    assert new.algorithm_version == '1.1.0'
    assert Config(**{**old.as_dict(),'algorithm_version':new.algorithm_version}).config_id == new.config_id
    output = Path('outputs/report-colors')
    output.mkdir(exist_ok=True)
    (output/'config.json').write_text(json.dumps({'config_id':new.config_id,
        'parameters':new.as_dict(),'dimensions':new.dimensions},indent=2),encoding='utf-8')
    temporary = output/'features.jsonl.tmp'
    with temporary.open('w',encoding='utf-8') as stream:
        for i,row in enumerate(records):
            raw = (Path('data/images')/row['path']).read_bytes()
            assert hashlib.sha256(raw).hexdigest() == row['sha256'], 'Source changed: extract all groups again'
            image = cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR)
            assert image.shape == (new.expected_height,new.expected_width,3)
            mask,_,bbox,_,_=segment(image,new.white_threshold)
            assert tuple(row['metadata']['bbox_xywh']) == bbox
            assert row['metadata']['area'] == int(mask.sum())
            hsv,moments,spatial,counts = color_features(image,mask,bbox,new)
            np.testing.assert_array_equal(hsv,row['features']['hsv'])
            np.testing.assert_array_equal(moments,row['features']['color_moments'])
            row['features'].update(hsv=hsv.tolist(),color_moments=moments.tolist(),spatial_hsv=spatial.tolist())
            row.update(config_id=new.config_id,width=image.shape[1],height=image.shape[0],
                       species_code=None,species_name=None,source_image_id=None)
            row['metadata'].update(spatial_pixel_counts=counts,spatial_boundaries='floor(k*size/parts)')
            stream.write(json.dumps(row,allow_nan=False)+'\n')
            if (i+1)%100==0:
                print(f'Updated colors {i+1}/{len(records)}',flush=True)
    temporary.replace(output/'features.jsonl')
    profile=read_profile()
    profile.update(version='retrieval-3.1.0',feature_config_id=new.config_id,
                   normalization='gallery_std_shape_texture_report_color_moments')
    (output/'bootstrap.json').write_text(json.dumps(profile,indent=2),encoding='utf-8')
    print('New config:',new.config_id)


if __name__ == '__main__':
    main()
