# Third-party software and acknowledgements

## 3D Slicer

- Project: https://github.com/Slicer/Slicer
- Website: https://www.slicer.org
- License: 3D Slicer Contribution and Software License Agreement
- License text: licenses/3D-Slicer-LICENSE.txt

SlicerPcatMeasure is implemented as an extension of 3D Slicer.

## SlicerVMTK

- Project: https://github.com/vmtk/SlicerExtension-VMTK
- Current upstream license: Apache License 2.0
- License text: licenses/SlicerVMTK-LICENSE.txt

The following file contains adapted upstream code:

- PcatMeasure/utils/extract_centerline_logic.py

Original source:

https://github.com/vmtk/SlicerExtension-VMTK/blob/master/ExtractCenterline/ExtractCenterline.py

Upstream module contributors:

- Andras Lasso (PerkLab)
- Daniel Haehn (Boston Children's Hospital)
- Luca Antiga (Orobix)
- Steve Pieper (Isomics)

The centerline extraction logic was adapted for coronary artery
analysis and PCAT quantification.

We acknowledge the developers and contributors of 3D Slicer,
SlicerVMTK, VMTK, VTK, and their dependencies.
