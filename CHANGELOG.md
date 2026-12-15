# \# Changelog

# 

# \## \[1.0.0-revised]

# 

# SoftwareX revision update focusing on measurement traceability and CSV export reliability.

# 

# \### Added

# 

# \- Automatic recording of the extension version in PCAT measurement CSV files.

# \- Recording of the 3D Slicer version and extension version in sensitivity analysis outputs.

# 

# \### Changed

# 

# \- Extended CSV export to include measurement parameters and available CT acquisition metadata.

# \- Introduced a versioned CSV output filename to maintain compatibility with previously exported results.

# \- Standardized the representation of unavailable acquisition metadata.

# 

# \### Fixed

# 

# \- Improved handling of empty HU-filtered PCAT masks.

# \- Added CSV header validation to prevent appending data to incompatible CSV formats.

# 

# \### Validation

# 

# \- Local functional testing of the revised CSV export in 3D Slicer.

# \- The underlying PCAT quantification algorithm remains unchanged.

# 

# \## \[1.0.0]

# 

# First versioned release accompanying the SoftwareX manuscript revision.

# 

# \### Added

# 

# \- Synthetic vascular phantom examples and validation scripts.

# \- Sensitivity analysis for local radius, centerline position,

# &#x20; and measurement interval.

# \- Export of HU-filtered PCAT masks.

# \- Additional acquisition metadata in CSV output.

# \- Research reproducibility documentation.

# \- Automated Python syntax and file structure checks.

# \- Citation metadata and third-party license notices.

# 

# \### Changed

# 

# \- Improved output directory handling.

# \- Updated module utility script packaging.

# \- Improved documentation of the PCAT quantification workflow

# &#x20; and its limitations.

# 

# \### Validation

# 

# \- Synthetic phantom-based technical verification.

# \- Local functional and regression checks in 3D Slicer.

# \- Automated source-code checks using GitHub Actions.

