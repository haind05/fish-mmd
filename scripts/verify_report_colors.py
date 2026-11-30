import json
from pathlib import Path
import math
import cv2
import numpy as np
from fish_features.retrieval import database_index, read_profile, hellinger
from fish_features.preprocessing import segment
from fish_features.color import color_features

idx = database_index(read_profile()['feature_config_id'])
assert idx.config.algorithm_version == '1.1.0'
paths = ['species_9_achoerodus_gouldii_56.png','species_10_achoerodus_viridis_65.png',
         'species_17_aluterus_monoceros_104.png','species_17_aluterus_monoceros_105.png',
         'species_18_aluterus_scriptus_127.png']
rows = [next(r for r in idx.records if r['path']==p) for p in paths]
expected_moments = np.array([
    [.2755,.2524,.2675,.1512,.1555,.1567,.1938,.1996,.1964],
    [.5843,.2661,.2180,.0919,.1354,.1312,.0672,.1723,.1755],
    [.7018,.6698,.6702,.2639,.2530,.2490,-.2607,-.2312,-.2352],
    [.6467,.6071,.5723,.1475,.1643,.1751,-.1160,-.1253,-.1255],
    [.1998,.4182,.5415,.1584,.1552,.1341,.1952,.1084,-.0801]])
assert np.array_equal(np.round([r['features']['color_moments'] for r in rows],4),expected_moments)
assert [r['metadata']['area'] for r in rows] == [55533,56069,56903,56106,56749]
expected_hsv = np.array([[0,.9764,.7949,.8731,.9956],[.9764,0,.8924,.8887,.9995],
    [.7949,.8924,0,.6273,.9778],[.8731,.8887,.6273,0,.9934],[.9956,.9995,.9778,.9934,0]])
expected_spatial = np.array([[0,.9814,.8307,.9103,.9981],[.9814,0,.9193,.9032,.9999],
    [.8307,.9193,0,.7197,.9831],[.9103,.9032,.7197,0,.9977],[.9981,.9999,.9831,.9977,0]])
expected_cm = np.array([[0,.0985,.3186,.2252,.1239],[.0985,0,.2924,.1989,.1708],
    [.3186,.2924,0,.0968,.2597],[.2252,.1989,.0968,0,.1773],[.1239,.1708,.2597,.1773,0]])
report = {'profile': read_profile(), 'samples': [], 'pdf_pages': {'hsv':61,'moments':69,'moment_distance':67,'spatial':77}}
for row in rows:
    bgr = cv2.imdecode(np.frombuffer((Path('data/images')/row['path']).read_bytes(),np.uint8),cv2.IMREAD_COLOR)
    mask, _, bbox, _, _ = segment(bgr,245)
    hsv, cm, spatial, counts = color_features(bgr,mask,bbox,idx.config)
    converted = cv2.cvtColor(bgr,cv2.COLOR_BGR2HSV)
    reference = cv2.calcHist([converted],[0,1,2],mask,[12,4,4],[0,180,0,256,0,256]).ravel()/int(mask.sum())
    # calcHist returns float32; compare integer counts before normalization.
    np.testing.assert_array_equal(np.rint(hsv*mask.sum()),cv2.calcHist([converted],[0,1,2],mask,[12,4,4],[0,180,0,256,0,256]).ravel())
    pixels = bgr[mask>0][:,::-1].astype(float)/255
    n = len(pixels)
    means = [math.fsum(pixels[:,i])/n for i in range(3)]
    sd = [math.sqrt(math.fsum((x-means[i])**2 for x in pixels[:,i])/n) for i in range(3)]
    tau = [float(np.cbrt(math.fsum((x-means[i])**3 for x in pixels[:,i])/n)) for i in range(3)]
    scalar = np.array(means+sd+tau)
    errors = {k:float(np.max(np.abs(v-np.asarray(row['features'][k]))))
              for k,v in [('hsv',hsv),('color_moments',cm),('spatial_hsv',spatial)]}
    report['samples'].append({'path':row['path'],'area':int(mask.sum()),'fresh_vs_stored_max_error':errors,
        'moments_vs_scalar_fsum_max_error':float(np.max(np.abs(cm-scalar))),
        'opencv_calcHist_counts_equal':True,'moments':cm.tolist()})
hsv_matrix = np.array([[hellinger(np.array(b['features']['hsv']),np.array(a['features']['hsv'])) for b in rows] for a in rows])
spatial_matrix = np.array([[np.mean(hellinger(np.array(b['features']['spatial_hsv']).reshape(6,192),
    np.array(a['features']['spatial_hsv']).reshape(6,192))) for b in rows] for a in rows])
cm_matrix = np.array([[np.sqrt(np.mean((np.array(a['features']['color_moments']).reshape(3,3)-
    np.array(b['features']['color_moments']).reshape(3,3))**2,axis=1)).mean() for b in rows] for a in rows])
current_cm = np.array([[idx.distances(a)[0]['color_moments'][idx.records.index(b)] for b in rows] for a in rows])
for name,actual,expected in [('hsv',hsv_matrix,expected_hsv),('spatial',spatial_matrix,expected_spatial),('moment_paper_formula',cm_matrix,expected_cm)]:
    report[name] = {'matrix':actual.tolist(),'matches_pdf_4_decimals':bool(np.array_equal(np.round(actual,4),expected)),
                    'max_difference_from_printed':float(np.max(np.abs(actual-expected)))}
report['current_moment_distance_matrix'] = current_cm.tolist()
for key in ('hsv','spatial','moment_paper_formula'):
    assert report[key]['matches_pdf_4_decimals'], key+' differs from PDF table'
assert np.array_equal(np.round(current_cm,4),expected_cm), 'Live moment distance differs from PDF'
assert all(max(s['fresh_vs_stored_max_error'].values()) == 0 for s in report['samples'])
assert all(s['moments_vs_scalar_fsum_max_error'] < 1e-10 for s in report['samples'])
alternate = []
for row in rows:
    bgr = cv2.imread(str(Path('data/images')/row['path']))
    mask, _, (x,y,w,h), _, _ = segment(bgr,245)
    converted = cv2.cvtColor(bgr,cv2.COLOR_BGR2HSV)
    regions=[]
    for iy in range(2):
        for ix in range(3):
            region=np.zeros_like(mask)
            region[y+iy*h//2:y+(iy+1)*h//2,x+ix*w//3:x+(ix+1)*w//3] = mask[y+iy*h//2:y+(iy+1)*h//2,x+ix*w//3:x+(ix+1)*w//3]
            counts=cv2.calcHist([converted],[0,1,2],region,[12,4,4],[0,180,0,256,0,256]).ravel().astype(float)
            regions.append(counts/counts.sum())
    alternate.append(np.array(regions))
alternate_matrix=np.array([[hellinger(a,b).mean() for b in alternate] for a in alternate])
report['spatial_alternative_floor_k_times_width'] = {
    'matrix':alternate_matrix.tolist(),
    'matches_pdf_4_decimals':bool(np.array_equal(np.round(alternate_matrix,4),expected_spatial)),
    'note':'PDF written boundaries use k*floor(W/3), but printed table matches floor(k*W/3) on all five samples'}
Path('outputs/color_report_audit.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
Path('docs/color-report-verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('PASS: all three distance matrices reproduce PDF tables at four decimals; stored and fresh color vectors identical')
print('Fresh/stored maximum error:',max(max(s['fresh_vs_stored_max_error'].values()) for s in report['samples']))
print('Moments versus scalar fsum maximum error:',max(s['moments_vs_scalar_fsum_max_error'] for s in report['samples']))
