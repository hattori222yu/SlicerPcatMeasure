set(MODULE_NAME PcatMeasure)

slicerMacroBuildScriptedModule(
  NAME ${MODULE_NAME}
  SCRIPTS ${MODULE_NAME}.py
)

# Copy helper modules into the build tree.
file(COPY "${CMAKE_CURRENT_SOURCE_DIR}/utils"
  DESTINATION "${CMAKE_BINARY_DIR}/${Slicer_QTSCRIPTEDMODULES_LIB_DIR}"
  FILES_MATCHING PATTERN "*.py"
)

# Include helper modules in the extension package.
install(DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/utils"
  DESTINATION "${Slicer_INSTALL_QTSCRIPTEDMODULES_LIB_DIR}"
  COMPONENT Runtime
  FILES_MATCHING PATTERN "*.py"
)
