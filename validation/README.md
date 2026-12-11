# Research validation

Use Python 3.10+ with numpy, scipy, pandas, nibabel and vtk as required.

```sh
python generate_pcat_phantoms.py --shape P01 --hu H02 --out phantoms
python generate_P01_H05.py
python radius_sensitivity.py PATH_TO_P01_H02 --out radius.csv
python proximal_geometry_v4.py --pcat PATH_TO_PCAT_OUTPUT --mask PATH_TO_MASKS --out geometry
```

The geometry script requires the original GT/nnunet/umamba side-specific mask folders and saved Slicer outputs. Synthetic references are prescribed geometries, not independent clinical measurements. Full manuscript reproduction requires additional experiment archives and audited statistical scripts, not included in this public overlay.
