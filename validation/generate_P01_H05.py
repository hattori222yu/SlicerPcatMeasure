from pathlib import Path
import numpy as np, csv, json, zipfile
from generate_pcat_phantoms import make, save_nii
import gzip
out=Path(__file__).resolve().parent/'P01_H05'
spacing=[.3]*3
make(out,'P01','H01',spacing,3,.5,2026)
meta=json.loads((out/'metadata.json').read_text()); n=meta['dimensions_xyz']; origin=meta['origin_ras_mm']
def read(name,dtype):
    with gzip.open(out/(name+'.nii.gz'),'rb') as f: return np.frombuffer(f.read()[352:],dtype=dtype).reshape(n[::-1]).copy()
ct=read('ct','<f4'); lumen=read('lumen','u1').astype(bool); outer=read('outer_wall','u1').astype(bool)
z=origin[2]+np.arange(n[2])*.3; s=z[:,None,None]+30
fat=ct==-100
ct[fat]=np.broadcast_to(-60-np.clip(s,0,60),ct.shape)[fat]
save_nii(out/'ct.nii.gz',ct,spacing,origin)
meta['hu']='H05'; meta['fat_hu_formula']='-60 - clip(s_mm,0,60), s_mm=z_RAS+30'; meta['results']=[]
rows=[]
for boundary in ['lumen','outer_wall']:
    for segment in ['RCA_like','LAD_like']:
        mask=read(f'ref_fat_{boundary}_{segment}','u1').astype(bool)
        roi=read(f'ref_roi_{boundary}_{segment}','u1').astype(bool)
        meta['results'].append(dict(boundary=boundary,segment=segment,pcat_hu=float(ct[mask].mean(dtype=np.float64)),fat_mm3=float(mask.sum()*.027),roi_mm3=float(roi.sum()*.027)))
    x=origin[0]+np.arange(n[0])*.3;y=origin[1]+np.arange(n[1])*.3
    radial=(x[None,:]**2+y[:,None]**2)<= (4.5 if boundary=='lumen' else 6)**2
    for shift in [-5,-2,-1,0,1,2,5]:
        mask=radial[None,:,:]&(s>=10+shift)&(s<50+shift)&fat
        rows.append(dict(boundary=boundary,shift_mm=shift,start_mm=10+shift,end_mm=50+shift,reference_hu=float(ct[mask].mean(dtype=np.float64)),fat_volume_mm3=float(mask.sum()*.027),fat_voxels=int(mask.sum())))
for row in rows:
    base=next(r for r in rows if r['boundary']==row['boundary'] and r['shift_mm']==0)
    row['delta_hu']=row['reference_hu']-base['reference_hu'];row['theoretical_delta_hu']=-row['shift_mm']
(out/'metadata.json').write_text(json.dumps(meta,indent=2))
with (out/'origin_reference.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
with zipfile.ZipFile(out.with_suffix('.zip'),'w',zipfile.ZIP_DEFLATED) as f:
    for p in sorted(out.iterdir()):f.write(p,arcname='P01_H05/'+p.name)
print(*rows,sep='\n')
